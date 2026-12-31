<?php
// Github-NoSQL admin page: e-mail + one-time password, list, spread PDF viewer, video and audio player.
// Files are streamed from the private repositories; nothing is stored in the public web folder.
ini_set('display_errors', '0');
$dir = getenv('NOSQL_ADMIN_DIR') ?: dirname($_SERVER['DOCUMENT_ROOT']);
$cfg = @include $dir . '/nosql-admin-config.php';
if (!is_array($cfg)) { http_response_code(500); exit('not configured'); }
$https = !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off';
$local = in_array($_SERVER['REMOTE_ADDR'], array('127.0.0.1', '::1'), true);
if (!$https && !$local) { http_response_code(403); exit('https only'); }
session_name('nosqladmin');
session_set_cookie_params(array('httponly' => true, 'secure' => $https, 'samesite' => 'Strict'));
session_start();
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: SAMEORIGIN');
header('Referrer-Policy: no-referrer');
header("Content-Security-Policy: default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; worker-src 'self' blob: https://cdn.jsdelivr.net; connect-src 'self' https://cdn.jsdelivr.net; img-src 'self' data: blob:; font-src 'self' data: https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; form-action 'self'");
if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }

function h($s) { return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }

// Read, change and write the state file (registered addresses, codes, limits) under a lock.
function state($dir, $change) {
    $f = fopen($dir . '/nosql-admin-state.json', 'c+');
    if (!$f) { http_response_code(500); exit('cannot write state'); }
    @chmod($dir . '/nosql-admin-state.json', 0600);
    flock($f, LOCK_EX);
    $s = json_decode(stream_get_contents($f), true);
    if (!is_array($s)) { $s = array(); }
    $result = $change($s);
    ftruncate($f, 0); rewind($f); fwrite($f, json_encode($s)); fflush($f);
    flock($f, LOCK_UN); fclose($f);
    return $result;
}

function emails($cfg, $s) {
    return array_values(array_unique(array_map('strtolower', array_merge($cfg['emails'], isset($s['added']) ? $s['added'] : array()))));
}

// Sends a code only to a registered address. The page answers the same either way.
function send_code($cfg, $dir, $email) {
    $code = state($dir, function (&$s) use ($cfg, $email) {
        if (!in_array($email, emails($cfg, $s), true)) { return null; }
        $now = time();
        $c = isset($s['codes'][$email]) ? $s['codes'][$email] : array('sent' => array());
        $sent = array_values(array_filter($c['sent'], function ($t) use ($now) { return $t > $now - 3600; }));
        if (count($sent) >= 5 || ($sent && end($sent) > $now - 60)) { return null; }
        $code = sprintf('%06d', random_int(0, 999999));
        $sent[] = $now;
        $s['codes'][$email] = array('hash' => password_hash($code, PASSWORD_DEFAULT), 'until' => $now + 600, 'tries' => 0, 'sent' => $sent);
        return $code;
    });
    if ($code !== null) {
        $headers = 'From: ' . $cfg['from'] . "\r\nContent-Type: text/plain; charset=UTF-8";
        mail($email, 'Login code', "ワンタイムパスワード: $code\n10分間有効です。\n", $headers);
    }
}

function check_code($cfg, $dir, $email, $code) {
    return state($dir, function (&$s) use ($cfg, $email, $code) {
        if (!in_array($email, emails($cfg, $s), true) || empty($s['codes'][$email]['hash'])) { return false; }
        $c = &$s['codes'][$email];
        if (time() > $c['until'] || $c['tries'] >= 5) { return false; }
        $c['tries']++;
        if (!password_verify($code, $c['hash'])) { return false; }
        $c['hash'] = '';   // one use only
        return true;
    });
}

// Streams one file of a private repository to $write.
function github($cfg, $repo, $path, $write) {
    $api = isset($cfg['api']) ? $cfg['api'] : 'https://api.github.com';
    $url = $api . '/repos/' . rawurlencode($cfg['owner']) . '/' . rawurlencode($repo) . '/contents/' . implode('/', array_map('rawurlencode', explode('/', $path)));
    $ch = curl_init($url);
    curl_setopt_array($ch, array(
        CURLOPT_HTTPHEADER => array('Authorization: Bearer ' . $cfg['token'], 'Accept: application/vnd.github.raw+json', 'User-Agent: Github-NoSQL'),
        CURLOPT_WRITEFUNCTION => function ($ch, $data) use ($write) {
            if (curl_getinfo($ch, CURLINFO_HTTP_CODE) !== 200) { return 0; }
            return $write($data) ? strlen($data) : 0;
        }));
    return curl_exec($ch) !== false;
}

function catalog($cfg) {
    $text = '';
    github($cfg, $cfg['index'], 'data/catalog.jsonl', function ($d) use (&$text) { $text .= $d; return true; });
    $rows = array();
    foreach (explode("\n", $text) as $line) {
        $r = json_decode($line, true);
        if (isset($r['sha256'])) { $rows[$r['sha256']] = $r; }
    }
    return $rows;
}

// Sends a file, honouring "Range" so that video can be moved forwards and backwards.
function send_file($cfg, $row) {
    $types = array('pdf' => 'application/pdf', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png', 'gif' => 'image/gif', 'webp' => 'image/webp',
        'mp3' => 'audio/mpeg', 'wav' => 'audio/wav', 'm4a' => 'audio/mp4', 'ogg' => 'audio/ogg', 'opus' => 'audio/ogg', 'flac' => 'audio/flac',
        'mp4' => 'video/mp4', 'mov' => 'video/quicktime', 'webm' => 'video/webm');
    $type = isset($types[$row['ext']]) ? $types[$row['ext']] : 'application/octet-stream';
    $size = (int)$row['bytes']; $start = 0; $end = $size - 1;
    header('Accept-Ranges: bytes');
    if (isset($_SERVER['HTTP_RANGE']) && preg_match('/^bytes=(\d*)-(\d*)$/', $_SERVER['HTTP_RANGE'], $m) && ($m[1] !== '' || $m[2] !== '')) {
        if ($m[1] === '') { $start = max(0, $size - (int)$m[2]); }
        else { $start = (int)$m[1]; if ($m[2] !== '') { $end = min($end, (int)$m[2]); } }
        if ($start > $end) { http_response_code(416); header("Content-Range: bytes */$size"); return; }
        http_response_code(206); header("Content-Range: bytes $start-$end/$size");
    }
    header('Content-Type: ' . $type);
    header('Content-Length: ' . ($end - $start + 1));
    $name = $row['title'] . ($row['ext'] !== '' ? '.' . $row['ext'] : '');
    header('Content-Disposition: ' . ($type === 'application/octet-stream' ? 'attachment' : 'inline') . "; filename*=UTF-8''" . rawurlencode($name));
    $parts = max(1, isset($row['parts']) ? (int)$row['parts'] : 1);
    $stem = preg_replace('/\.part\d+$/', '', $row['path']);
    while (ob_get_level()) { ob_end_flush(); }
    for ($i = 0; $i < $parts; $i++) {
        $from = $parts > 1 ? $i * $cfg['part_bytes'] : 0;
        $to = $parts > 1 ? min($size, $from + $cfg['part_bytes']) - 1 : $size - 1;
        if ($to < $start || $from > $end) { continue; }
        $at = $from;
        github($cfg, $row['shard'], $parts > 1 ? sprintf('%s.part%03d', $stem, $i) : $row['path'], function ($d) use (&$at, $start, $end) {
            $a = max(0, $start - $at); $b = min(strlen($d), $end - $at + 1);
            if ($b > $a) { echo substr($d, $a, $b - $a); flush(); }
            $at += strlen($d);
            return $at <= $end && !connection_aborted();   // stop early when the range is done
        });
    }
}

function page($title, $body) {
    echo '<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>', h($title), '</title><style>body{font-family:sans-serif;margin:0;padding:8px}input,button{font-size:16px;padding:8px}',
        '#stage{overflow:auto;height:80vh;background:#555;text-align:center;white-space:nowrap}#stage canvas{vertical-align:top}video,img{max-width:100%;max-height:85vh}</style>',
        $body, '</html>';
}

$a = isset($_GET['a']) ? $_GET['a'] : '';
$post = $_SERVER['REQUEST_METHOD'] === 'POST';
if ($post && !hash_equals($_SESSION['csrf'], (string)(isset($_POST['csrf']) ? $_POST['csrf'] : ''))) { http_response_code(403); exit('reload the page'); }
$csrf = '<input type="hidden" name="csrf" value="' . h($_SESSION['csrf']) . '">';
$email = strtolower(trim((string)(isset($_POST['email']) ? $_POST['email'] : '')));
$user = isset($_SESSION['user']) ? $_SESSION['user'] : null;
if ($user !== null && (!in_array($user, state($dir, function (&$s) use ($cfg) { return emails($cfg, $s); }), true) || time() > $_SESSION['until'])) {
    $_SESSION = array(); $user = null; header('Location: admin.php'); exit;
}

if ($user === null) {
    $message = '';
    if ($post && $a === 'send') {
        send_code($cfg, $dir, $email);
        $_SESSION['pending'] = $email;
        $message = '登録済みのメールアドレスなら、コードを送りました。';
    } elseif ($post && $a === 'login') {
        $pending = isset($_SESSION['pending']) ? $_SESSION['pending'] : '';
        if (check_code($cfg, $dir, $pending, trim((string)$_POST['code']))) {
            session_regenerate_id(true);
            $_SESSION['user'] = $pending; $_SESSION['until'] = time() + 3600 * 8;
            header('Location: admin.php'); exit;
        }
        $message = 'コードが違うか、期限切れです。';
    } elseif ($a !== '') { http_response_code(403); }
    page('ログイン', '<h1>管理者ログイン</h1><p>' . h($message) . '</p>'
        . '<form method="post" action="?a=send">' . $csrf . '<input type="email" name="email" required placeholder="メールアドレス"> <button>ワンタイムパスワードを送る</button></form><br>'
        . '<form method="post" action="?a=login">' . $csrf . '<input name="code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" required placeholder="6桁の数字"> <button>ログイン</button></form>');
    exit;
}

if ($post && $a === 'logout') { $_SESSION = array(); session_destroy(); header('Location: admin.php'); exit; }
if ($post && ($a === 'add' || $a === 'remove') && filter_var($email, FILTER_VALIDATE_EMAIL)) {
    state($dir, function (&$s) use ($a, $email) {
        $list = isset($s['added']) ? $s['added'] : array();
        $s['added'] = $a === 'add' ? array_values(array_unique(array_merge($list, array($email)))) : array_values(array_diff($list, array($email)));
        if ($a === 'remove') { unset($s['codes'][$email]); }
        return null;
    });
    header('Location: admin.php'); exit;
}

if ($a === 'file' || $a === 'view') {
    $rows = catalog($cfg);
    $id = isset($_GET['id']) ? (string)$_GET['id'] : '';
    if (!isset($rows[$id])) { http_response_code(404); exit('not found'); }
    $row = $rows[$id];
    if ($a === 'file') { session_write_close(); set_time_limit(0); send_file($cfg, $row); exit; }
    $src = '?a=file&amp;id=' . h($id);
    $body = '<p><a href="admin.php">← 一覧</a> ' . h($row['title']) . ' <a href="' . $src . '" download>保存</a></p>';
    if ($row['ext'] === 'pdf') {
        $body .= '<p><button id="prev">前</button> <button id="next">次</button> <button id="minus">－</button> <button id="plus">＋</button> <button id="fit">自動調整</button> '
            . '<button id="spread">見開き: 自動</button> <button id="binding">左綴じ</button> <span id="where"></span></p>'
            . '<div id="stage" data-src="' . $src . '"></div><script type="module" src="viewer.js"></script>';
    } elseif (in_array($row['ext'], array('mp4', 'webm', 'mov'), true)) {
        $body .= '<video controls playsinline preload="metadata" src="' . $src . '"></video>';
    } elseif (in_array($row['ext'], array('mp3', 'wav', 'm4a', 'ogg', 'opus', 'flac'), true)) {
        $body .= '<audio controls preload="metadata" src="' . $src . '"></audio>';
    } elseif (in_array($row['ext'], array('jpg', 'jpeg', 'png', 'gif', 'webp'), true)) {
        $body .= '<img src="' . $src . '" alt="">';
    }
    page($row['title'], $body);
    exit;
}

$rows = catalog($cfg);
uasort($rows, function ($x, $y) { return strcmp($x['category'] . "\0" . $x['reading'], $y['category'] . "\0" . $y['reading']); });
$word = isset($_GET['q']) ? (string)$_GET['q'] : '';
$list = ''; $last = null;
foreach ($rows as $id => $r) {
    if ($word !== '' && stripos($r['title'] . ' ' . $r['reading'] . ' ' . $r['category'], $word) === false) { continue; }
    if ($r['category'] !== $last) { $last = $r['category']; $list .= '<h2>' . h($last) . '</h2>'; }
    $list .= '<p><a href="?a=view&amp;id=' . h($id) . '">' . h($r['title']) . '</a> <small>' . h($r['type']) . '</small></p>';
}
$mine = '';
foreach (state($dir, function (&$s) { return isset($s['added']) ? $s['added'] : array(); }) as $e) {
    $mine .= '<form method="post" action="?a=remove">' . $csrf . '<input type="hidden" name="email" value="' . h($e) . '">' . h($e) . ' <button>削除</button></form>';
}
page('管理', '<form method="post" action="?a=logout">' . $csrf . h($user) . ' <button>ログアウト</button></form>'
    . '<form><input name="q" value="' . h($word) . '" placeholder="検索"> <button>検索</button></form>' . ($list ?: '<p>ありません</p>')
    . '<hr><h3>ログインできるメール</h3>' . $mine . '<form method="post" action="?a=add">' . $csrf . '<input type="email" name="email" required> <button>追加</button></form>');
