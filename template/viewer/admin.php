<?php
// Github-NoSQL admin viewer: e-mail one-time password, PDF spreads, video. PHP 7.4+ with curl.
// Settings live OUTSIDE the public folder, in ../nosql-admin.php:
//   <?php return array('emails' => array('you@example.com'), 'token' => 'github_pat_...', 'from' => 'noreply@your-domain');
$home = dirname($_SERVER['DOCUMENT_ROOT']);
$cfg = is_file("$home/nosql-admin.php") ? require "$home/nosql-admin.php" : null;
if (!$cfg) { http_response_code(503); exit('not configured'); }
$map = is_file(__DIR__ . '/viewer-map.php') ? require __DIR__ . '/viewer-map.php' : array();

ini_set('session.use_strict_mode', '1');
session_name('nosqladmin');
session_set_cookie_params(array('path' => '/', 'httponly' => true, 'samesite' => 'Strict',
    'secure' => !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off'));
session_start();
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: SAMEORIGIN');
header('Referrer-Policy: no-referrer');
header('Cache-Control: private, no-store');
header('X-Robots-Tag: noindex, nofollow');

// Codes and added addresses, shared by all visitors, kept outside the public folder.
function state($home, $change) {
    $f = fopen("$home/nosql-admin-state.json", 'c+');
    if (!$f) { http_response_code(500); exit('cannot write state'); }
    @chmod("$home/nosql-admin-state.json", 0600);
    flock($f, LOCK_EX);
    $s = json_decode(stream_get_contents($f), true) ?: array('codes' => array(), 'emails' => array());
    $result = $change($s);
    ftruncate($f, 0); rewind($f); fwrite($f, json_encode($s)); fclose($f);
    return $result;
}
function registered($cfg, $s) { return array_map('strtolower', array_merge($cfg['emails'], $s['emails'])); }
function h($t) { return htmlspecialchars((string)$t, ENT_QUOTES, 'UTF-8'); }

if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }
$action = isset($_POST['action']) ? $_POST['action'] : '';
$email = isset($_POST['email']) && is_string($_POST['email']) ? strtolower(trim($_POST['email'])) : '';
$message = '';
if ($action !== '' && !hash_equals($_SESSION['csrf'], isset($_POST['csrf']) ? (string)$_POST['csrf'] : '')) {
    http_response_code(403); exit('bad request');
}
if ($action === 'send') {
    state($home, function (&$s) use ($cfg, $email) {
        $now = time();
        if (!in_array($email, registered($cfg, $s), true)) { return; }
        if (isset($s['codes'][$email]) && $now - $s['codes'][$email]['sent'] < 60) { return; }
        $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
        $s['codes'][$email] = array('hash' => password_hash($code, PASSWORD_DEFAULT), 'sent' => $now, 'tries' => 0);
        $from = isset($cfg['from']) ? 'From: ' . $cfg['from'] . "\r\n" : '';
        mail($email, 'Login code', "Your code: $code\nValid for 10 minutes.\n", $from . 'Content-Type: text/plain; charset=UTF-8');
    });
    $_SESSION['pending'] = $email;
    $message = '登録されたメールアドレスなら、6桁の番号を送りました。';  // same answer for any address
}
if ($action === 'login' && !empty($_SESSION['pending'])) {
    $code = isset($_POST['code']) ? trim((string)$_POST['code']) : '';
    $who = $_SESSION['pending'];
    $ok = state($home, function (&$s) use ($who, $code) {
        if (!isset($s['codes'][$who])) { return false; }
        $c = &$s['codes'][$who];
        if (time() - $c['sent'] > 600 || $c['tries'] >= 5) { return false; }
        $c['tries']++;
        if (!password_verify($code, $c['hash'])) { return false; }
        $c['tries'] = 99;  // one use only
        return true;
    });
    if ($ok) { session_regenerate_id(true); $_SESSION['user'] = $who; unset($_SESSION['pending']); }
    else { $message = '番号が違うか、期限切れです。'; }
}
$user = isset($_SESSION['user']) && state($home, function (&$s) use ($cfg) { return in_array($_SESSION['user'], registered($cfg, $s), true); });
if ($action === 'logout') { $_SESSION = array(); session_destroy(); header('Location: admin.php'); exit; }
if ($user && $action === 'register' && filter_var($email, FILTER_VALIDATE_EMAIL)) {
    state($home, function (&$s) use ($email) { if (!in_array($email, $s['emails'], true)) { $s['emails'][] = $email; } });
    $message = '登録しました: ' . $email;
}

// ---- file delivery (logged in only), with Range so that video can seek ----
if (isset($_GET['f'])) {
    $id = is_string($_GET['f']) ? $_GET['f'] : '';
    if (!$user || !isset($map[$id])) { http_response_code(404); exit('not found'); }
    session_write_close();
    $item = $map[$id];
    $size = $item['size']; $start = 0; $end = $size - 1;
    if (isset($_SERVER['HTTP_RANGE']) && preg_match('/^bytes=(\d*)-(\d*)$/', $_SERVER['HTTP_RANGE'], $m) && ($m[1] . $m[2]) !== '') {
        if ($m[1] === '') { $start = max(0, $size - (int)$m[2]); }
        else { $start = (int)$m[1]; if ($m[2] !== '') { $end = min($end, (int)$m[2]); } }
        if ($start > $end) { http_response_code(416); header("Content-Range: bytes */$size"); exit; }
        http_response_code(206); header("Content-Range: bytes $start-$end/$size");
    }
    $types = array('pdf' => 'application/pdf', 'mp4' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime',
        'mp3' => 'audio/mpeg', 'm4a' => 'audio/mp4', 'wav' => 'audio/wav', 'ogg' => 'audio/ogg', 'opus' => 'audio/ogg',
        'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png', 'gif' => 'image/gif', 'webp' => 'image/webp');
    $type = isset($types[$item['ext']]) ? $types[$item['ext']] : 'application/octet-stream';
    header("Content-Type: $type");
    header('Accept-Ranges: bytes');
    header('Content-Length: ' . ($end - $start + 1));
    header('Content-Disposition: ' . ($type === 'application/octet-stream' ? 'attachment' : 'inline') . "; filename*=UTF-8''" . rawurlencode($item['name']));
    while (ob_get_level()) { ob_end_clean(); }
    set_time_limit(0);
    $api = isset($cfg['api']) ? $cfg['api'] : 'https://api.github.com';
    foreach ($item['paths'] as $i => $path) {
        $base = $i * $item['part'];
        $length = min($item['part'], $size - $base);
        $from = max(0, $start - $base); $to = min($length - 1, $end - $base);
        if ($from > $to) { continue; }
        $skip = null; $left = $to - $from + 1;
        $ch = curl_init($api . '/repos/' . $item['repo'] . '/contents/' . implode('/', array_map('rawurlencode', explode('/', $path))));
        curl_setopt_array($ch, array(CURLOPT_RANGE => "$from-$to",
            CURLOPT_HTTPHEADER => array('Authorization: Bearer ' . $cfg['token'], 'Accept: application/vnd.github.raw+json', 'User-Agent: Github-NoSQL'),
            CURLOPT_WRITEFUNCTION => function ($ch, $data) use (&$skip, &$left, $from) {
                $status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
                if ($status !== 200 && $status !== 206) { return 0; }
                if ($skip === null) { $skip = $status === 200 ? $from : 0; }  // server ignored Range
                $n = strlen($data);
                if ($skip >= $n) { $skip -= $n; return $n; }
                $piece = substr($data, $skip, $left);
                $skip = 0; $left -= strlen($piece);
                echo $piece; flush();
                return $left > 0 ? $n : 0;  // stop once the range is complete
            }));
        curl_exec($ch);
        if ($left > 0) { exit; }
    }
    exit;
}
$csrf = '<input type="hidden" name="csrf" value="' . h($_SESSION['csrf']) . '">';
$view = $user && isset($_GET['view']) && is_string($_GET['view']) && isset($map[$_GET['view']]) ? $_GET['view'] : null;
?><!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>管理者モード</title><style>
body{margin:0;font-family:sans-serif;background:#222;color:#eee;padding:8px}a{color:#9cf}
input,button{font-size:16px;padding:8px;margin:2px}video,img.full{max-width:100%;max-height:85vh}
#stage{overflow:auto;height:80vh;text-align:center;white-space:nowrap}canvas{vertical-align:top;background:#fff}
</style></head><body>
<p><?= h($message) ?></p>
<?php if (!$user): ?>
<form method="post"><?= $csrf ?><input type="email" name="email" placeholder="メールアドレス" required value="<?= h($email) ?>">
<button name="action" value="send">ワンタイムパスワードを送る</button></form>
<?php if (!empty($_SESSION['pending'])): ?>
<form method="post"><?= $csrf ?><input name="code" inputmode="numeric" pattern="\d{6}" maxlength="6" placeholder="6桁の番号" required>
<button name="action" value="login">ログイン</button></form>
<?php endif; elseif ($view): $item = $map[$view]; $src = 'admin.php?f=' . rawurlencode($view); ?>
<p><a href="admin.php">← 一覧</a> <?= h($item['name']) ?> <a href="<?= h($src) ?>" download>保存</a></p>
<?php if (in_array($item['ext'], array('mp4', 'webm', 'mov'), true)): ?>
<video src="<?= h($src) ?>" controls playsinline preload="metadata"></video>
<?php elseif (in_array($item['ext'], array('mp3', 'm4a', 'wav', 'ogg', 'opus'), true)): ?>
<audio src="<?= h($src) ?>" controls></audio>
<?php elseif (in_array($item['ext'], array('jpg', 'jpeg', 'png', 'gif', 'webp'), true)): ?>
<img class="full" src="<?= h($src) ?>" alt="">
<?php elseif ($item['ext'] === 'pdf'): ?>
<div><button id="prev">前</button><button id="next">次</button><span id="info"></span>
<button id="out">縮小</button><button id="in">拡大</button><button id="fit">自動サイズ</button>
<button id="dir">綴じ方向</button><button id="cover">表紙だけ1ページ</button></div>
<div id="stage"></div>
<script type="module">
const base = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/';
const pdfjs = await import(base + 'pdf.min.mjs');
pdfjs.GlobalWorkerOptions.workerSrc = base + 'pdf.worker.min.mjs';
const pdf = await pdfjs.getDocument({url: <?= json_encode($src) ?>, isEvalSupported: false}).promise;
const prefs = await pdf.getViewerPreferences();
let rtl = prefs?.Direction === 'R2L', cover = true, zoom = 1, first = 1, job = 0;
const $ = id => document.getElementById(id), stage = $('stage');
const spread = () => innerWidth > innerHeight ? 2 : 1;           // portrait screen: one page
const group = n => spread() === 1 || (cover && n === 1) ? [n] : [n, n + 1].filter(p => p <= pdf.numPages);
const start = n => spread() === 1 ? n : cover ? (n < 2 ? 1 : n - (n % 2)) : n - ((n + 1) % 2);
async function draw() {
  const mine = ++job;
  first = start(first);
  const pages = await Promise.all(group(first).map(n => pdf.getPage(n)));
  const sizes = pages.map(p => p.getViewport({scale: 1}));
  const fit = Math.min((stage.clientWidth - 8) / sizes.reduce((w, s) => w + s.width, 0),
                       (stage.clientHeight - 8) / Math.max(...sizes.map(s => s.height)));
  const ratio = devicePixelRatio || 1;
  const canvases = [];
  for (const page of pages) {
    const viewport = page.getViewport({scale: fit * zoom * ratio});
    const c = document.createElement('canvas');
    c.width = viewport.width; c.height = viewport.height;
    c.style.width = viewport.width / ratio + 'px';
    await page.render({canvasContext: c.getContext('2d'), viewport}).promise;
    canvases.push(c);
  }
  if (mine !== job) return;
  if (rtl) canvases.reverse();
  stage.replaceChildren(...canvases);
  $('info').textContent = ` ${group(first).join('-')} / ${pdf.numPages} ${rtl ? '右綴じ' : '左綴じ'} `;
}
const forward = () => { const last = group(first).at(-1); if (last < pdf.numPages) { first = last + 1; draw(); } };
const back = () => { if (first > 1) { first = start(Math.max(1, first - spread())); draw(); } };
$('next').onclick = forward; $('prev').onclick = back;
$('in').onclick = () => { zoom = Math.min(zoom * 1.25, 5); draw(); };
$('out').onclick = () => { zoom = Math.max(zoom / 1.25, 0.25); draw(); };
$('fit').onclick = () => { zoom = 1; draw(); };
$('dir').onclick = () => { rtl = !rtl; draw(); };
$('cover').onclick = () => { cover = !cover; draw(); };
addEventListener('keydown', e => { if (e.key === 'ArrowRight') (rtl ? back : forward)(); if (e.key === 'ArrowLeft') (rtl ? forward : back)(); });
let x = null;
stage.addEventListener('touchstart', e => x = zoom <= 1 ? e.touches[0].clientX : null, {passive: true});
stage.addEventListener('touchend', e => { if (x === null) return; const d = e.changedTouches[0].clientX - x;
  if (Math.abs(d) > 60) ((d < 0) !== rtl ? forward : back)(); });
addEventListener('resize', draw);
draw();
</script>
<?php endif; else: ?>
<form method="post"><?= $csrf ?><input type="email" name="email" placeholder="追加するメールアドレス">
<button name="action" value="register">登録</button> <button name="action" value="logout" formnovalidate>ログアウト</button></form>
<input id="q" type="search" placeholder="検索">
<ul><?php foreach ($map as $id => $item): ?><li><a href="admin.php?view=<?= h($id) ?>"><?= h($item['name']) ?></a> <small><?= h($item['category']) ?></small></li><?php endforeach; ?></ul>
<script>document.getElementById('q').oninput = e => { for (const li of document.querySelectorAll('li')) li.hidden = !li.textContent.toLowerCase().includes(e.target.value.toLowerCase()); };</script>
<?php endif; ?>
</body></html>
