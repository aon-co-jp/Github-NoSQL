<?php
// Shared code: settings, session, one-time passwords, file list.
define('PRIV', getenv('NOSQL_VIEWER_DIR') ? getenv('NOSQL_VIEWER_DIR') : __DIR__ . '/private');
$CFG = require PRIV . '/config.php';

session_set_cookie_params(array('lifetime' => 0, 'path' => '/', 'httponly' => true, 'samesite' => 'Strict',
    'secure' => !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off'));
session_name('nosqlview');
session_start();
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: SAMEORIGIN');
header('Referrer-Policy: same-origin');
header('X-Robots-Tag: noindex, nofollow');

function h($s) { return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }

function csrf() {
    if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }
    return $_SESSION['csrf'];
}

// Read and write a small JSON file under a lock. The first line keeps it from being served.
function with_store($name, $change) {
    $f = fopen(PRIV . '/' . $name . '.php', 'c+');
    flock($f, LOCK_EX);
    $text = stream_get_contents($f);
    $data = json_decode(substr($text, (int)strpos($text, "\n") + 1), true);
    if (!is_array($data)) { $data = array(); }
    $result = $change($data);
    ftruncate($f, 0); rewind($f);
    fwrite($f, "<?php exit; ?>\n" . json_encode($data));
    fclose($f);
    return $result;
}

function admins() {
    global $CFG;
    $added = with_store('admins', function (&$d) { return $d; });
    return array_unique(array_merge(array(strtolower($CFG['admin_email'])), $added));
}

function logged_in() {
    return !empty($_SESSION['email']) && in_array($_SESSION['email'], admins(), true) && time() - $_SESSION['since'] < 8 * 3600;
}

// Sends a 6 digit code, only to a registered address. At most 1 a minute and 5 an hour per address.
function send_code($email) {
    global $CFG;
    if (!in_array($email, admins(), true)) { return; }
    $code = sprintf('%06d', random_int(0, 999999));
    $ok = with_store('codes', function (&$d) use ($email, $code) {
        $old = isset($d[$email]) ? $d[$email] : array('sent' => array());
        $sent = array_values(array_filter($old['sent'], function ($t) { return $t > time() - 3600; }));
        if (count($sent) >= 5 || ($sent && end($sent) > time() - 60)) { return false; }
        $sent[] = time();
        $d[$email] = array('hash' => password_hash($code, PASSWORD_DEFAULT), 'until' => time() + 600, 'tries' => 0, 'sent' => $sent);
        return true;
    });
    if ($ok) {
        mb_language('uni'); mb_internal_encoding('UTF-8');
        mb_send_mail($email, 'ログイン用ワンタイムパスワード', "ワンタイムパスワード: $code\n10分間有効です。心当たりがなければ無視してください。\n", 'From: ' . $CFG['mail_from']);
    }
}

function check_code($email, $code) {
    return with_store('codes', function (&$d) use ($email, $code) {
        if (empty($d[$email]['hash']) || $d[$email]['until'] < time() || $d[$email]['tries'] >= 5) { return false; }
        $d[$email]['tries']++;
        if (!password_verify($code, $d[$email]['hash'])) { return false; }
        $d[$email]['hash'] = '';   // used once
        return true;
    });
}

// id => item. From viewer-map.php (files kept on GitHub) and from the folders in local_dirs.
function files() {
    global $CFG;
    $list = is_file(PRIV . '/viewer-map.php') ? require PRIV . '/viewer-map.php' : array();
    foreach ($CFG['local_dirs'] as $dir) {
        if (!is_dir($dir)) { continue; }
        $walk = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS));
        foreach ($walk as $p) {
            $ext = strtolower($p->getExtension());
            if (!$p->isFile() || $p->isLink() || !in_array($ext, array('pdf', 'mp4', 'webm', 'mov'))) { continue; }
            $list[hash('sha256', $p->getPathname())] = array('local' => $p->getPathname(), 'name' => $p->getFilename(),
                'title' => $p->getBasename('.' . $p->getExtension()), 'ext' => $ext, 'category' => basename($p->getPath()));
        }
    }
    return $list;
}
