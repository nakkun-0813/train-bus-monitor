<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-cache');

$cacheFile = __DIR__ . '/delay_cache.json';
$cacheTtl = 60; // 60秒キャッシュ
$apiUrl = 'https://tetsudo.rti-giken.jp/free/delay.json';

if (file_exists($cacheFile) && (time() - filemtime($cacheFile)) < $cacheTtl) {
    echo file_get_contents($cacheFile);
    exit;
}

$ctx = stream_context_create(['http' => ['timeout' => 5]]);
$json = @file_get_contents($apiUrl, false, $ctx);

if ($json !== false) {
    file_put_contents($cacheFile, $json);
    echo $json;
} elseif (file_exists($cacheFile)) {
    echo file_get_contents($cacheFile);
} else {
    echo '[]';
}