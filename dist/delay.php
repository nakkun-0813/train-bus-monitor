<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, max-age=0');

$cacheFile = __DIR__ . '/delay_cache.json';
$trainCacheTtl = 120; // 鉄道：正常時のキャッシュ（秒）
$busCacheTtl   = 180; // バス：正常時のキャッシュ（秒）
$errorRetryTtl = 60;  // 失敗時の再試行間隔（秒）
$staleMaxAge   = 900; // 失敗時に直前の正常データを維持する上限（秒）

$trainSourceUrl   = 'https://www.hankyu.co.jp/railinfo/include/page_railinfo.html';
$trainOfficialUrl = 'https://www.hankyu.co.jp/railinfo/index.html';
$busSourceUrl     = 'https://www.hankyubus.co.jp/rosen/operations/';
$busOfficialUrl   = 'https://www.hankyubus.co.jp/rosen/operations/';

function output_json(array $payload): void {
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function read_cache(string $path): ?array {
    if (!file_exists($path)) {
        return null;
    }
    $raw = @file_get_contents($path);
    if (!is_string($raw) || $raw === '') {
        return null;
    }
    $data = json_decode($raw, true);
    return is_array($data) ? $data : null;
}

function write_cache(string $path, array $data): void {
    @file_put_contents(
        $path,
        json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        LOCK_EX
    );
}

function fetch_html(string $url): array {
    $ch = curl_init($url);
    $opts = [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_FOLLOWLOCATION => true,
        CURLOPT_MAXREDIRS      => 5,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT        => 8,
        CURLOPT_ENCODING       => '',
        CURLOPT_USERAGENT      => 'Mozilla/5.0 (compatible; TrainBusMonitor/1.0)',
        CURLOPT_HTTPHEADER     => ['Accept: text/html,application/xhtml+xml'],
    ];
    if (defined('CURL_IPRESOLVE_V4')) {
        $opts[CURLOPT_IPRESOLVE] = CURL_IPRESOLVE_V4;
    }
    curl_setopt_array($ch, $opts);
    $body = curl_exec($ch);
    $httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);

    if ($httpCode !== 200 || !is_string($body) || $body === '') {
        return ['ok' => false, 'html' => '', 'error' => "HTTP {$httpCode}" . ($err ? " ({$err})" : '')];
    }

    if (function_exists('mb_check_encoding') && !mb_check_encoding($body, 'UTF-8')) {
        $body = mb_convert_encoding($body, 'UTF-8', 'SJIS-win, EUC-JP, UTF-8');
    }
    return ['ok' => true, 'html' => $body, 'error' => ''];
}

function clean_text(string $text): string {
    $text = html_entity_decode($text, ENT_QUOTES | ENT_HTML5, 'UTF-8');
    $text = preg_replace('/\s+/u', ' ', $text) ?? $text;
    return trim($text);
}

function load_dom(string $html): ?DOMDocument {
    $prevErrors = libxml_use_internal_errors(true);
    $dom = new DOMDocument();
    $loaded = $dom->loadHTML('<?xml encoding="utf-8" ?>' . $html, LIBXML_NOERROR | LIBXML_NOWARNING);
    libxml_clear_errors();
    libxml_use_internal_errors($prevErrors);
    return $loaded ? $dom : null;
}

function node_text_with_breaks(DOMDocument $dom, DOMNode $node): string {
    $html = $dom->saveHTML($node);
    if (!is_string($html)) {
        return clean_text($node->textContent);
    }
    $spaced = preg_replace('#</?(?:h[1-6]|p|br|li|div|dt|dd)\b[^>]*>#i', ' ', $html) ?? $html;
    return clean_text(strip_tags($spaced));
}

function truncate_text(string $text, int $limit): string {
    if (mb_strlen($text, 'UTF-8') > $limit) {
        return mb_substr($text, 0, $limit, 'UTF-8') . '…';
    }
    return $text;
}

function parse_takarazuka_status(string $html, string $officialUrl): array {
    $dom = load_dom($html);
    if ($dom === null) {
        return ['ok' => false, 'error' => 'HTML parse failed'];
    }

    $xpath = new DOMXPath($dom);
    $lineNodes = $xpath->query('//*[contains(concat(" ", normalize-space(@class), " "), " sec02_inner_cnt_line ")]');
    $found = false;
    $lineText = '';
    $iconSrc = '';

    if ($lineNodes !== false) {
        foreach ($lineNodes as $node) {
            $h3Nodes = $xpath->query('.//h3', $node);
            $h3Text = ($h3Nodes && $h3Nodes->length > 0) ? clean_text($h3Nodes->item(0)->textContent) : '';
            if (mb_strpos($h3Text, '宝塚線', 0, 'UTF-8') !== false) {
                $found = true;
                $pNodes = $xpath->query('.//p', $node);
                if ($pNodes && $pNodes->length > 0) {
                    $pEl = $pNodes->item(0);
                    $lineText = clean_text($pEl->textContent);
                    $imgNodes = $xpath->query('.//img/@src', $pEl);
                    if ($imgNodes && $imgNodes->length > 0) {
                        $iconSrc = $imgNodes->item(0)->nodeValue ?? '';
                    }
                }
                break;
            }
        }
    }

    if (!$found || $lineText === '') {
        return ['ok' => false, 'error' => 'Takarazuka line status not found'];
    }

    $state = 'unknown';
    if (strpos($iconSrc, 'icon_railinfo_02') !== false || mb_strpos($lineText, '見合わせ', 0, 'UTF-8') !== false) {
        $state = 'suspended';
    } elseif (strpos($iconSrc, 'icon_railinfo_03') !== false || mb_strpos($lineText, '遅延', 0, 'UTF-8') !== false || mb_strpos($lineText, '遅れ', 0, 'UTF-8') !== false) {
        $state = 'delay';
    } elseif (strpos($iconSrc, 'icon_railinfo_01') !== false || mb_strpos($lineText, '平常', 0, 'UTF-8') !== false) {
        $state = 'normal';
    }

    $detail = '';
    if ($state !== 'normal') {
        $sec03Nodes = $xpath->query('//*[contains(concat(" ", normalize-space(@class), " "), " sec03_inner_cnt ")]');
        $allDetails = [];
        $takarazukaDetails = [];

        if ($sec03Nodes !== false) {
            foreach ($sec03Nodes as $secNode) {
                $t = node_text_with_breaks($dom, $secNode);
                if ($t === '' || mb_strpos($t, '20分以上の電車の遅れはございません', 0, 'UTF-8') !== false) {
                    continue;
                }
                $allDetails[] = $t;
                if (mb_strpos($t, '宝塚', 0, 'UTF-8') !== false) {
                    $takarazukaDetails[] = $t;
                }
            }
        }

        if (!empty($takarazukaDetails)) {
            $detail = implode(' ／ ', $takarazukaDetails);
        } elseif (!empty($allDetails)) {
            $detail = implode(' ／ ', $allDetails);
        }
    }

    if ($state === 'normal') {
        $message = '阪急宝塚線：平常運転（20分以上の遅れなし）';
    } elseif ($state === 'suspended') {
        $message = $detail !== ''
            ? "【阪急宝塚線：運転見合わせ】{$detail}"
            : "【阪急宝塚線】現在、運転見合わせが発生しています。（{$lineText}）";
    } elseif ($state === 'delay') {
        $message = $detail !== ''
            ? "【阪急宝塚線：遅延】{$detail}"
            : "【阪急宝塚線】現在、遅延が発生しています。（{$lineText}）";
    } else {
        $message = $detail !== ''
            ? "【阪急宝塚線：{$lineText}】{$detail}"
            : "【阪急宝塚線】{$lineText}";
    }

    $now = time();
    return [
        'ok'           => true,
        'state'        => $state,
        'line_status'  => $lineText,
        'detail'       => truncate_text($detail, 220),
        'message'      => truncate_text($message, 260),
        'source_url'   => $officialUrl,
        'fetched_at'   => $now,
        'fetched_time' => gmdate('H:i', $now + 9 * 3600),
        'stale'        => false,
    ];
}

function parse_hankyu_bus_ikeda(string $html, string $officialUrl): array {
    $dom = load_dom($html);
    if ($dom === null) {
        return ['ok' => false, 'error' => 'HTML parse failed'];
    }

    $xpath = new DOMXPath($dom);
    $h2Nodes = $xpath->query('//h2[contains(concat(" ", normalize-space(@class), " "), " headStyle2 ") and contains(normalize-space(.), "池田市")]');
    if (!$h2Nodes || $h2Nodes->length === 0) {
        return ['ok' => false, 'error' => 'Ikeda heading not found'];
    }

    $opNodes = [];
    $sib = $h2Nodes->item(0)->nextSibling;
    while ($sib !== null) {
        if ($sib instanceof DOMElement) {
            $tag = strtolower($sib->tagName);
            $id = $sib->getAttribute('id');
            if ($tag === 'h2' || in_array($id, ['osaka', 'hyogo', 'kyoto'], true)) {
                break;
            }
            $cls = ' ' . preg_replace('/\s+/', ' ', trim($sib->getAttribute('class'))) . ' ';
            if (strpos($cls, ' operationsMain ') !== false) {
                $opNodes[] = $sib;
            }
            $nested = $xpath->query('.//*[contains(concat(" ", normalize-space(@class), " "), " operationsMain ")]', $sib);
            if ($nested !== false) {
                foreach ($nested as $n) {
                    $opNodes[] = $n;
                }
            }
        }
        $sib = $sib->nextSibling;
    }

    if (empty($opNodes)) {
        return ['ok' => false, 'error' => 'Ikeda operationsMain not found'];
    }

    $activeItems = [];
    $restoredItems = [];
    $otherItems = [];

    foreach ($opNodes as $node) {
        $text = node_text_with_breaks($dom, $node);
        $text = preg_replace('/(?:運休|延着)証明書はこちら/u', '', $text) ?? $text;
        $text = clean_text($text);

        if ($text === '' || mb_strpos($text, '現在、運休情報はございません', 0, 'UTF-8') !== false) {
            continue;
        }

        $hasRestored = (
            mb_strpos($text, '復旧済', 0, 'UTF-8') !== false ||
            mb_strpos($text, '【運行再開】', 0, 'UTF-8') !== false ||
            mb_strpos($text, '通常運行を再開', 0, 'UTF-8') !== false
        );
        $hasDisruption = (
            mb_strpos($text, '運休', 0, 'UTF-8') !== false ||
            mb_strpos($text, '迂回', 0, 'UTF-8') !== false ||
            mb_strpos($text, '見合わせ', 0, 'UTF-8') !== false ||
            mb_strpos($text, '休止', 0, 'UTF-8') !== false
        );

        if ($hasRestored) {
            $restoredItems[] = $text;
        } elseif ($hasDisruption) {
            $activeItems[] = $text;
        } else {
            $otherItems[] = $text;
        }
    }

    if (!empty($activeItems)) {
        $state = 'suspended';
        $lineStatus = '運休・迂回あり';
        $detail = implode(' ／ ', $activeItems);
        $message = "【阪急バス（池田市）：運休・迂回】{$detail}";
    } elseif (!empty($otherItems)) {
        $state = 'unknown';
        $lineStatus = '運行情報あり';
        $detail = implode(' ／ ', $otherItems);
        $message = "【阪急バス（池田市）】{$detail}";
    } elseif (!empty($restoredItems)) {
        $state = 'restored';
        $lineStatus = '復旧情報あり';
        $detail = implode(' ／ ', $restoredItems);
        $message = "【阪急バス（池田市）：復旧情報】{$detail}";
    } else {
        $state = 'normal';
        $lineStatus = '運休情報なし';
        $detail = '';
        $message = '阪急バス（池田市）：運休情報なし';
    }

    $now = time();
    return [
        'ok'           => true,
        'state'        => $state,
        'line_status'  => $lineStatus,
        'detail'       => truncate_text($detail, 160),
        'message'      => truncate_text($message, 200),
        'source_url'   => $officialUrl,
        'fetched_at'   => $now,
        'fetched_time' => gmdate('H:i', $now + 9 * 3600),
        'stale'        => false,
    ];
}

function make_error_entry(string $label, string $officialUrl, int $now): array {
    return [
        'ok'           => false,
        'state'        => 'error',
        'line_status'  => '取得エラー',
        'detail'       => '',
        'message'      => "{$label}：取得エラー",
        'source_url'   => $officialUrl,
        'fetched_at'   => 0,
        'fetched_time' => '',
        'stale'        => true,
        '_checked_at'  => $now,
    ];
}

function refresh_source(
    ?array $cached,
    int $now,
    int $normalTtl,
    int $errorRetryTtl,
    int $staleMaxAge,
    string $sourceUrl,
    string $officialUrl,
    string $label,
    callable $parser
): array {
    if (is_array($cached)) {
        $checkedAt = (int)($cached['_checked_at'] ?? 0);
        $ttl = (!empty($cached['ok']) && empty($cached['stale'])) ? $normalTtl : $errorRetryTtl;
        if (($now - $checkedAt) < $ttl) {
            return $cached;
        }
    }

    $res = fetch_html($sourceUrl);
    if ($res['ok']) {
        $parsed = $parser($res['html'], $officialUrl);
        if (!empty($parsed['ok'])) {
            $parsed['_checked_at'] = $now;
            return $parsed;
        }
    }

    if (is_array($cached) && !empty($cached['ok']) && ($now - (int)($cached['fetched_at'] ?? 0)) <= $staleMaxAge) {
        $stale = $cached;
        $stale['stale'] = true;
        $stale['_checked_at'] = $now;
        return $stale;
    }

    return make_error_entry($label, $officialUrl, $now);
}

function strip_internal(array $entry): array {
    unset($entry['_checked_at']);
    return $entry;
}

function build_combined_response(array $trainRaw, array $busRaw): array {
    $train = strip_internal($trainRaw);
    $bus   = strip_internal($busRaw);

    $severity = [
        'normal'    => 0,
        'restored'  => 1,
        'unknown'   => 2,
        'delay'     => 3,
        'suspended' => 4,
        'error'     => -1,
    ];

    $tOk = !empty($train['ok']);
    $bOk = !empty($bus['ok']);
    $tSev = $tOk ? ($severity[$train['state']] ?? 2) : -1;
    $bSev = $bOk ? ($severity[$bus['state']] ?? 2) : -1;

    if (!$tOk && !$bOk) {
        $state = 'error';
        $title = '取得エラー';
        $message = '運行情報を取得できませんでした。各公式ページをご確認ください。';
    } elseif ($tSev >= 2 || $bSev >= 2) {
        if ($tSev >= $bSev) {
            $state = $train['state'];
            $title = $state === 'suspended' ? '運転見合わせ' : ($state === 'delay' ? '遅延情報' : '運行情報');
            $message = "{$train['message']} ／ {$bus['message']}";
        } else {
            $state = $bus['state'];
            $title = $state === 'suspended' ? 'バス運休等' : 'バス運行情報';
            $message = "{$bus['message']} ／ {$train['message']}";
        }
    } elseif (!$tOk || !$bOk) {
        $state = 'error';
        $title = '一部取得エラー';
        $message = $tOk
            ? "{$train['message']} ／ {$bus['message']}"
            : "{$bus['message']} ／ {$train['message']}";
    } elseif ($tSev === 1 || $bSev === 1) {
        $state = 'restored';
        $title = '復旧情報';
        $message = $bSev === 1
            ? "{$bus['message']} ／ {$train['message']}"
            : "{$train['message']} ／ {$bus['message']}";
    } else {
        $state = 'normal';
        $title = '運行情報';
        $message = "{$train['message']} ／ {$bus['message']}";
    }

    if ($tOk && $bOk) {
        if ($train['fetched_time'] === $bus['fetched_time'] && empty($train['stale']) && empty($bus['stale'])) {
            $timeNote = "（{$train['fetched_time']}取得）";
        } else {
            $tTag = $train['fetched_time'] . (!empty($train['stale']) ? '・待機' : '');
            $bTag = $bus['fetched_time'] . (!empty($bus['stale']) ? '・待機' : '');
            $timeNote = "（鉄道{$tTag}／バス{$bTag}取得）";
        }
    } elseif ($tOk) {
        $timeNote = "（鉄道{$train['fetched_time']}" . (!empty($train['stale']) ? '・再取得待機中' : '取得') . '）';
    } elseif ($bOk) {
        $timeNote = "（バス{$bus['fetched_time']}" . (!empty($bus['stale']) ? '・再取得待機中' : '取得') . '）';
    } else {
        $timeNote = '';
    }

    return [
        'ok'           => ($tOk || $bOk),
        'state'        => $state,
        'title'        => $title,
        'message'      => $message,
        'time_note'    => $timeNote,
        'stale'        => (!empty($train['stale']) || !empty($bus['stale'])),
        'train'        => $train,
        'bus'          => $bus,
    ];
}

// 表示テスト用モック（?mock=delay / suspended / bus_suspend / bus_restored / both / error）
$mock = $_GET['mock'] ?? '';
if ($mock !== '') {
    $now = time();
    $hm = gmdate('H:i', $now + 9 * 3600);
    $okTrain = ['ok' => true, 'state' => 'normal', 'line_status' => '平常運転', 'detail' => '', 'message' => '阪急宝塚線：平常運転（20分以上の遅れなし）', 'source_url' => $trainOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
    $okBus   = ['ok' => true, 'state' => 'normal', 'line_status' => '運休情報なし', 'detail' => '', 'message' => '阪急バス（池田市）：運休情報なし', 'source_url' => $busOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];

    if ($mock === 'delay') {
        $okTrain = ['ok' => true, 'state' => 'delay', 'line_status' => '遅延あり', 'detail' => '（テスト）車両点検の影響により約25分の遅れが発生しています。', 'message' => '【阪急宝塚線：遅延】（テスト）車両点検の影響により約25分の遅れが発生しています。', 'source_url' => $trainOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        output_json(build_combined_response($okTrain, $okBus));
    } elseif ($mock === 'suspended') {
        $okTrain = ['ok' => true, 'state' => 'suspended', 'line_status' => '運転見合わせ', 'detail' => '（テスト）宝塚線は全線で運転を見合わせています。', 'message' => '【阪急宝塚線：運転見合わせ】（テスト）宝塚線は全線で運転を見合わせています。', 'source_url' => $trainOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        output_json(build_combined_response($okTrain, $okBus));
    } elseif ($mock === 'bus_suspend') {
        $okBus = ['ok' => true, 'state' => 'suspended', 'line_status' => '運休・迂回あり', 'detail' => '（テスト）池田市内で通行止めのため一部便で運休・迂回運行を実施しています。', 'message' => '【阪急バス（池田市）：運休・迂回】（テスト）池田市内で通行止めのため一部便で運休・迂回運行を実施しています。', 'source_url' => $busOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        output_json(build_combined_response($okTrain, $okBus));
    } elseif ($mock === 'bus_restored') {
        $okBus = ['ok' => true, 'state' => 'restored', 'line_status' => '復旧情報あり', 'detail' => '（テスト）復旧済【運行再開】通常運行を再開しました。', 'message' => '【阪急バス（池田市）：復旧情報】（テスト）復旧済【運行再開】通常運行を再開しました。', 'source_url' => $busOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        output_json(build_combined_response($okTrain, $okBus));
    } elseif ($mock === 'both') {
        $okTrain = ['ok' => true, 'state' => 'delay', 'line_status' => '遅延あり', 'detail' => '（テスト）宝塚線に約20分の遅れ。', 'message' => '【阪急宝塚線：遅延】（テスト）宝塚線に約20分の遅れ。', 'source_url' => $trainOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        $okBus = ['ok' => true, 'state' => 'suspended', 'line_status' => '運休・迂回あり', 'detail' => '（テスト）池田市内の一部系統で迂回運行中。', 'message' => '【阪急バス（池田市）：運休・迂回】（テスト）池田市内の一部系統で迂回運行中。', 'source_url' => $busOfficialUrl, 'fetched_at' => $now, 'fetched_time' => $hm, 'stale' => false];
        output_json(build_combined_response($okTrain, $okBus));
    } elseif ($mock === 'error') {
        output_json(build_combined_response(
            make_error_entry('阪急宝塚線', $trainOfficialUrl, $now),
            make_error_entry('阪急バス（池田市）', $busOfficialUrl, $now)
        ));
    }
}

$now = time();
$rawCache = read_cache($cacheFile);
$cachedTrain = (is_array($rawCache) && isset($rawCache['train']) && is_array($rawCache['train'])) ? $rawCache['train'] : null;
$cachedBus   = (is_array($rawCache) && isset($rawCache['bus']) && is_array($rawCache['bus'])) ? $rawCache['bus'] : null;

$trainNext = refresh_source(
    $cachedTrain, $now, $trainCacheTtl, $errorRetryTtl, $staleMaxAge,
    $trainSourceUrl, $trainOfficialUrl, '阪急宝塚線', 'parse_takarazuka_status'
);
$busNext = refresh_source(
    $cachedBus, $now, $busCacheTtl, $errorRetryTtl, $staleMaxAge,
    $busSourceUrl, $busOfficialUrl, '阪急バス（池田市）', 'parse_hankyu_bus_ikeda'
);

if ($trainNext !== $cachedTrain || $busNext !== $cachedBus) {
    write_cache($cacheFile, ['train' => $trainNext, 'bus' => $busNext]);
}

output_json(build_combined_response($trainNext, $busNext));