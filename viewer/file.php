<?php
// Sends one listed file to a logged in administrator, with Range support for video seeking.
require __DIR__ . '/lib.php';
if (!logged_in()) { http_response_code(403); exit('login required'); }
$all = files();
$id = isset($_GET['f']) && is_string($_GET['f']) ? $_GET['f'] : '';
if (!isset($all[$id])) { http_response_code(404); exit('not found'); }
$item = $all[$id];
session_write_close();   // do not block other requests while sending
set_time_limit(0);

function from_github($item, $target) {
    global $CFG;
    $out = fopen($target . '.part', 'wb');
    foreach ($item['paths'] as $path) {
        $url = 'https://api.github.com/repos/' . $item['repo'] . '/contents/' . implode('/', array_map('rawurlencode', explode('/', $path)));
        $ch = curl_init($url);
        curl_setopt_array($ch, array(CURLOPT_FILE => $out, CURLOPT_FAILONERROR => true,
            CURLOPT_HTTPHEADER => array('Authorization: Bearer ' . $CFG['token'], 'Accept: application/vnd.github.raw+json', 'User-Agent: Github-NoSQL')));
        if (!curl_exec($ch)) { fclose($out); unlink($target . '.part'); http_response_code(502); exit('unavailable'); }
    }
    fclose($out);
    rename($target . '.part', $target);
}

if (isset($item['local'])) {
    $path = $item['local'];
} else {
    $cache = PRIV . '/cache';
    if (!is_dir($cache)) { mkdir($cache, 0700); }
    $path = $cache . '/' . hash('sha256', $id);
    if (!is_file($path)) {
        $old = glob($cache . '/*');   // keep the temporary copies within the limit, oldest removed first
        usort($old, function ($a, $b) { return filemtime($a) - filemtime($b); });
        $used = array_sum(array_map('filesize', $old));
        while ($old && $used > $CFG['cache_bytes']) { $gone = array_shift($old); $used -= filesize($gone); unlink($gone); }
        from_github($item, $path);
    }
}

$types = array('pdf' => 'application/pdf', 'mp4' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime');
$size = filesize($path);
$start = 0; $end = $size - 1;
header('Content-Type: ' . (isset($types[$item['ext']]) ? $types[$item['ext']] : 'application/octet-stream'));
header('Accept-Ranges: bytes');
header('Cache-Control: private, no-store');
header("Content-Disposition: " . (isset($types[$item['ext']]) ? 'inline' : 'attachment') . "; filename*=UTF-8''" . rawurlencode($item['name']));
if (isset($_SERVER['HTTP_RANGE']) && preg_match('/^bytes=(\d*)-(\d*)$/', $_SERVER['HTTP_RANGE'], $m) && ($m[1] !== '' || $m[2] !== '')) {
    if ($m[1] === '') { $start = max(0, $size - (int)$m[2]); }
    else { $start = (int)$m[1]; if ($m[2] !== '') { $end = min($end, (int)$m[2]); } }
    if ($start > $end) { http_response_code(416); header("Content-Range: bytes */$size"); exit; }
    http_response_code(206);
    header("Content-Range: bytes $start-$end/$size");
}
header('Content-Length: ' . ($end - $start + 1));
while (ob_get_level()) { ob_end_clean(); }
$f = fopen($path, 'rb');
fseek($f, $start);
for ($left = $end - $start + 1; $left > 0 && !feof($f) && !connection_aborted(); $left -= strlen($chunk)) {
    $chunk = fread($f, min(1 << 20, $left));
    echo $chunk; flush();
}
