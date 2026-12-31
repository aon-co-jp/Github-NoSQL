<?php
require __DIR__ . '/lib.php';
$message = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!isset($_POST['csrf']) || !hash_equals(csrf(), (string)$_POST['csrf'])) { http_response_code(400); exit('bad request'); }
    $do = isset($_POST['do']) ? $_POST['do'] : '';
    $email = strtolower(trim(isset($_POST['email']) ? (string)$_POST['email'] : ''));
    if ($do === 'send') {
        $_SESSION['pending'] = $email;
        send_code($email);
        $message = '登録済みのアドレスなら、ワンタイムパスワードを送りました。';
    } elseif ($do === 'login' && !empty($_SESSION['pending'])) {
        if (check_code($_SESSION['pending'], trim((string)$_POST['code']))) {
            session_regenerate_id(true);
            $_SESSION['email'] = $_SESSION['pending']; $_SESSION['since'] = time();
            header('Location: index.php'); exit;
        }
        $message = 'ワンタイムパスワードが違うか、期限切れです。';
    } elseif ($do === 'logout') {
        $_SESSION = array(); session_destroy(); header('Location: index.php'); exit;
    } elseif ($do === 'register' && logged_in()) {
        if (filter_var($email, FILTER_VALIDATE_EMAIL)) {
            with_store('admins', function (&$d) use ($email) { if (!in_array($email, $d, true)) { $d[] = $email; } });
            $message = '登録しました: ' . $email;
        } else { $message = 'メールアドレスが正しくありません。'; }
    }
}
$token = '<input type="hidden" name="csrf" value="' . h(csrf()) . '">';
?><!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>管理者ページ</title>
<style>body{font-family:sans-serif;max-width:48rem;margin:1rem auto;padding:0 1rem}input,button{font-size:1rem;padding:.5rem}li{margin:.4rem 0}</style>
<p><?= h($message) ?></p>
<?php if (!logged_in()): ?>
<h1>ログイン</h1>
<form method="post"><?= $token ?><input type="email" name="email" placeholder="メールアドレス" required value="<?= h(isset($_SESSION['pending']) ? $_SESSION['pending'] : '') ?>">
<button name="do" value="send">ワンタイムパスワードを送る</button></form>
<?php if (!empty($_SESSION['pending'])): ?>
<form method="post"><?= $token ?><input name="code" inputmode="numeric" pattern="\d{6}" maxlength="6" autocomplete="one-time-code" placeholder="6桁の数字" required>
<button name="do" value="login">ログイン</button></form>
<?php endif; else: ?>
<h1>ファイル一覧</h1>
<input id="q" type="search" placeholder="検索">
<?php
$items = files();
$groups = array();
foreach ($items as $id => $i) { $groups[isset($i['category']) ? $i['category'] : 'その他'][$id] = $i; }
foreach ($groups as $name => $group): ?>
<h2><?= h($name) ?></h2><ul>
<?php foreach ($group as $id => $i): ?><li><a href="view.php?f=<?= h($id) ?>"><?= h(isset($i['title']) ? $i['title'] : $i['name']) ?></a> (<?= h($i['ext']) ?>)</li>
<?php endforeach; ?></ul>
<?php endforeach; ?>
<h2>管理者の登録</h2>
<form method="post"><?= $token ?><input type="email" name="email" required><button name="do" value="register">追加する</button></form>
<form method="post"><?= $token ?><button name="do" value="logout">ログアウト</button></form>
<script>q.oninput=()=>document.querySelectorAll('li').forEach(l=>l.hidden=!l.textContent.toLowerCase().includes(q.value.toLowerCase()))</script>
<?php endif; ?>
