<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, max-age=0');

$cacheFile = __DIR__ . '/delay_cache.json';
$cacheTtl = 120;      // 正常時のキャッシュ有効期限（秒）: 2分
$errorRetryTtl = 60;  // 失敗時の再試行間隔（秒）
$staleMaxAge = 900;   // 失敗時に直前の正常データを維持する上限（秒）: 15分
$sourceUrl = 'https://www.hankyu.co.jp/railinfo/include/page_railinfo.html';
$officialUrl = 'https://www.hankyu.co.jp/railinfo/index.html';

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

function node_text_with_breaks(DOMDocument $dom, DOMNode $node): string {
    $html = $dom->saveHTML($node);
    if (!is_string($html)) {
        return clean_text($node->textContent);
    }
    $spaced = preg_replace('#</?(?:h[1-6]|p|br|li|div)\b[^>]*>#i', ' ', $html) ?? $html;
    return clean_text(strip_tags($spaced));
}

function parse_takarazuka_status(string $html, string $officialUrl): array {
    $prevErrors = libxml_use_internal_errors(true);
    $dom = new DOMDocument();
    $loaded = $dom->loadHTML('<?xml encoding="utf-8" ?>' . $html, LIBXML_NOERROR | LIBXML_NOWARNING);
    libxml_clear_errors();
    libxml_use_internal_errors($prevErrors);

    if (!$loaded) {
        return ['ok' => false, 'error' => 'HTML parse failed'];
    }

    $xpath = new DOMXPath($dom);

    // 1. sec02 内の各路線ブロックから「宝塚線」を探す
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

    // 2. 状態判定（アイコン名とテキストを併用）
    $state = 'unknown';
    if (strpos($iconSrc, 'icon_railinfo_02') !== false || mb_strpos($lineText, '見合わせ', 0, 'UTF-8') !== false) {
        $state = 'suspended';
    } elseif (strpos($iconSrc, 'icon_railinfo_03') !== false || mb_strpos($lineText, '遅延', 0, 'UTF-8') !== false || mb_strpos($lineText, '遅れ', 0, 'UTF-8') !== false) {
        $state = 'delay';
    } elseif (strpos($iconSrc, 'icon_railinfo_01') !== false || mb_strpos($lineText, '平常', 0, 'UTF-8') !== false) {
        $state = 'normal';
    }

    // 3. sec03 から詳細テキストを抽出（異常時のみ宝塚線関連を優先）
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
        $message = '平常運転（20分以上の遅れなし）';
    } elseif ($state === 'suspended') {
        $message = $detail !== ''
            ? "【阪急宝塚線：運転見合わせ】{$detail}"
            : "【阪急宝塚線】現在、運転見合わせが発生しています。（{$lineText}）";
    } elseif ($state === 'delay') {
        $message = $detail !== ''
            ? "【阪急宝塚線：遅延】{$detail}"
            : "【阪急宝塚線】現在、遅延が発生しています。（{$lineText}）";
    } else {
        // 想定外の文言（例：運転再開など）も見逃さずに表示
        $message = $detail !== ''
            ? "【阪急宝塚線：{$lineText}】{$detail}"
            : "【阪急宝塚線】{$lineText}";
    }

    if (mb_strlen($message, 'UTF-8') > 300) {
        $message = mb_substr($message, 0, 300, 'UTF-8') . '…';
    }

    return [
        'ok'           => true,
        'state'        => $state,
        'line_status'  => $lineText,
        'detail'       => $detail,
        'message'      => $message,
        'source_url'   => $officialUrl,
        'fetched_at'   => time(),
        'fetched_time' => gmdate('H:i', time() + 9 * 3600),
        'stale'        => false,
    ];
}

// 表示確認用モック（?mock=delay / ?mock=suspended / ?mock=error）
$mock = $_GET['mock'] ?? '';
if ($mock === 'delay') {
    output_json([
        'ok'           => true,
        'state'        => 'delay',
        'line_status'  => '遅延あり',
        'detail'       => '（テスト表示）宝塚線では、車両点検の影響により約25分の遅れが発生しています。',
        'message'      => '【阪急宝塚線：遅延】（テスト表示）宝塚線では、車両点検の影響により約25分の遅れが発生しています。',
        'source_url'   => $officialUrl,
        'fetched_at'   => time(),
        'fetched_time' => gmdate('H:i', time() + 9 * 3600),
        'stale'        => false,
    ]);
} elseif ($mock === 'suspended') {
    output_json([
        'ok'           => true,
        'state'        => 'suspended',
        'line_status'  => '運転見合わせ',
        'detail'       => '（テスト表示）宝塚線は全線で運転を見合わせています。',
        'message'      => '【阪急宝塚線：運転見合わせ】（テスト表示）宝塚線は全線で運転を見合わせています。',
        'source_url'   => $officialUrl,
        'fetched_at'   => time(),
        'fetched_time' => gmdate('H:i', time() + 9 * 3600),
        'stale'        => false,
    ]);
} elseif ($mock === 'error') {
    output_json([
        'ok'           => false,
        'state'        => 'error',
        'line_status'  => '',
        'detail'       => '',
        'message'      => '運行情報を取得できませんでした。公式ページをご確認ください。',
        'source_url'   => $officialUrl,
        'fetched_at'   => 0,
        'fetched_time' => '',
        'stale'        => true,
    ]);
}

$now = time();
$cache = read_cache($cacheFile);

if ($cache !== null) {
    $checkedAt = (int)($cache['_checked_at'] ?? 0);
    $ttl = (!empty($cache['ok']) && empty($cache['stale'])) ? $cacheTtl : $errorRetryTtl;
    if (($now - $checkedAt) < $ttl) {
        unset($cache['_checked_at']);
        output_json($cache);
    }
}

$res = fetch_html($sourceUrl);
if ($res['ok']) {
    $parsed = parse_takarazuka_status($res['html'], $officialUrl);
    if ($parsed['ok']) {
        $toSave = $parsed;
        $toSave['_checked_at'] = $now;
        write_cache($cacheFile, $toSave);
        output_json($parsed);
    }
}

// 取得・解析失敗時：直近15分以内の正常キャッシュがあれば stale として返す
if ($cache !== null && !empty($cache['ok']) && ($now - (int)($cache['fetched_at'] ?? 0)) <= $staleMaxAge) {
    $staleData = $cache;
    $staleData['stale'] = true;
    $staleData['_checked_at'] = $now;
    write_cache($cacheFile, $staleData);
    unset($staleData['_checked_at']);
    output_json($staleData);
}

$errPayload = [
    'ok'           => false,
    'state'        => 'error',
    'line_status'  => '',
    'detail'       => '',
    'message'      => '運行情報を取得できませんでした。公式ページをご確認ください。',
    'source_url'   => $officialUrl,
    'fetched_at'   => 0,
    'fetched_time' => '',
    'stale'        => true,
    '_checked_at'  => $now,
];
write_cache($cacheFile, $errPayload);
unset($errPayload['_checked_at']);
output_json($errPayload);