<?php
// Serves files from private GitHub repositories. Only files listed in gateway-map.php (next to this file).
// Put a read-only token (Contents: Read) OUTSIDE the public folder, in a file containing:
//   <?php return 'github_pat_...';
$token_file = dirname($_SERVER['DOCUMENT_ROOT']) . '/nosql-token.php';
$map = require __DIR__ . '/gateway-map.php';
$id = isset($_GET['f']) && is_string($_GET['f']) ? $_GET['f'] : '';
if (!isset($map[$id]) || !is_file($token_file)) { http_response_code(404); exit('not found'); }
$token = require $token_file;
$item = $map[$id];
$types = array('pdf' => 'application/pdf', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png',
    'gif' => 'image/gif', 'webp' => 'image/webp', 'mp3' => 'audio/mpeg', 'mp4' => 'video/mp4');
$type = isset($types[$item['ext']]) ? $types[$item['ext']] : 'application/octet-stream';
$sent = false;
foreach ($item['paths'] as $path) {
    $url = 'https://api.github.com/repos/' . $item['repo'] . '/contents/' . implode('/', array_map('rawurlencode', explode('/', $path)));
    $ch = curl_init($url);
    curl_setopt_array($ch, array(
        CURLOPT_HTTPHEADER => array('Authorization: Bearer ' . $token, 'Accept: application/vnd.github.raw+json', 'User-Agent: Github-NoSQL'),
        CURLOPT_WRITEFUNCTION => function ($ch, $data) use (&$sent, $type, $item) {
            if (curl_getinfo($ch, CURLINFO_HTTP_CODE) !== 200) { return 0; }
            if (!$sent) {
                $sent = true;
                header('Content-Type: ' . $type);
                header('X-Content-Type-Options: nosniff');
                header('Content-Disposition: ' . ($type === 'application/octet-stream' ? 'attachment' : 'inline') . "; filename*=UTF-8''" . rawurlencode($item['name']));
            }
            echo $data;
            return strlen($data);
        }));
    $ok = curl_exec($ch);
    if (!$ok) { if (!$sent) { http_response_code(502); echo 'unavailable'; } exit; }
}
