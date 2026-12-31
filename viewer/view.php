<?php
require __DIR__ . '/lib.php';
if (!logged_in()) { header('Location: index.php'); exit; }
$all = files();
$id = isset($_GET['f']) && is_string($_GET['f']) ? $_GET['f'] : '';
if (!isset($all[$id])) { http_response_code(404); exit('not found'); }
$item = $all[$id];
$src = 'file.php?f=' . rawurlencode($id);
?><!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title><?= h($item['name']) ?></title>
<style>
body{margin:0;background:#222;color:#eee;font-family:sans-serif;display:flex;flex-direction:column;height:100dvh}
nav{display:flex;flex-wrap:wrap;gap:.3rem;padding:.4rem;align-items:center}
button,select,a{font-size:1rem;padding:.4rem .7rem;color:inherit;background:#444;border:0;border-radius:.3rem;text-decoration:none}
#stage{flex:1;overflow:auto;display:flex}#pages{display:flex;margin:auto}
video{width:100%;flex:1;min-height:0;background:#000}
</style>
<?php if ($item['ext'] !== 'pdf'): ?>
<nav><a href="index.php">一覧</a><span><?= h($item['name']) ?></span></nav>
<video src="<?= h($src) ?>" controls playsinline preload="metadata"></video>
<?php else: ?>
<nav><a href="index.php">一覧</a>
<button id="left">◀</button><span id="pos"></span><button id="right">▶</button>
<select id="layout"><option value="auto">自動</option><option value="1">1ページ</option><option value="2">見開き</option></select>
<button id="dir">左開き</button>
<button id="out">−</button><button id="in">＋</button><button id="fit">画面に合わせる</button>
<button id="auto">自動めくり</button><select id="sec"><option value="3">3秒</option><option value="5" selected>5秒</option><option value="10">10秒</option><option value="30">30秒</option></select>
<button id="full">全画面</button></nav>
<div id="stage"><div id="pages"></div></div>
<script type="module">
const base = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/';
const pdfjs = await import(base + 'build/pdf.min.mjs');
pdfjs.GlobalWorkerOptions.workerSrc = base + 'build/pdf.worker.min.mjs';
const $ = id => document.getElementById(id);
const doc = await pdfjs.getDocument({url: <?= json_encode($src) ?>, cMapUrl: base + 'cmaps/', cMapPacked: true, isEvalSupported: false}).promise;
let page = 1, zoom = 1, rtl = false, timer = 0, turn = 0;
const two = () => $('layout').value === '2' || ($('layout').value === 'auto' && $('stage').clientWidth > $('stage').clientHeight);
// The cover is shown alone, then pages 2-3, 4-5 ...
const spread = () => { if (!two() || page === 1) return [page]; const a = page - page % 2; return a < doc.numPages ? [a, a + 1] : [a]; };
async function draw() {
  const mine = ++turn, list = spread();
  const pages = await Promise.all(list.map(n => doc.getPage(n)));
  const sizes = pages.map(p => p.getViewport({scale: 1}));
  const scale = zoom * Math.min($('stage').clientWidth / sizes.reduce((w, v) => w + v.width, 0), $('stage').clientHeight / Math.max(...sizes.map(v => v.height)));
  const dpr = window.devicePixelRatio || 1, canvases = [];
  for (const p of pages) {
    const view = p.getViewport({scale: scale * dpr}), c = document.createElement('canvas');
    c.width = view.width; c.height = view.height; c.style.width = view.width / dpr + 'px'; c.style.height = view.height / dpr + 'px';
    await p.render({canvasContext: c.getContext('2d'), viewport: view}).promise;
    canvases.push(c);
  }
  if (mine !== turn) return;
  if (rtl) canvases.reverse();
  $('pages').replaceChildren(...canvases);
  $('pos').textContent = `${list.join('-')} / ${doc.numPages}`;
}
function move(step) {
  const list = spread(), next = step > 0 ? list.at(-1) + 1 : list[0] - 1;
  if (next < 1 || next > doc.numPages) return false;
  page = next; draw(); return true;
}
function stop() { clearInterval(timer); timer = 0; $('auto').textContent = '自動めくり'; }
$('left').onclick = () => move(rtl ? 1 : -1);
$('right').onclick = () => move(rtl ? -1 : 1);
$('dir').onclick = () => { rtl = !rtl; $('dir').textContent = rtl ? '右開き' : '左開き'; draw(); };
$('layout').onchange = draw;
$('in').onclick = () => { zoom = Math.min(zoom * 1.25, 5); draw(); };
$('out').onclick = () => { zoom = Math.max(zoom / 1.25, .3); draw(); };
$('fit').onclick = () => { zoom = 1; draw(); };
$('auto').onclick = () => { if (timer) return stop(); $('auto').textContent = '停止'; timer = setInterval(() => move(1) || stop(), $('sec').value * 1000); };
$('sec').onchange = () => { if (timer) { stop(); $('auto').click(); } };
$('full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
addEventListener('keydown', e => { if (e.key === 'ArrowLeft') $('left').click(); if (e.key === 'ArrowRight') $('right').click(); });
let x = null;
$('stage').addEventListener('touchstart', e => x = e.touches.length === 1 && zoom <= 1 ? e.touches[0].clientX : null, {passive: true});
$('stage').addEventListener('touchend', e => { if (x === null) return; const d = e.changedTouches[0].clientX - x; if (Math.abs(d) > 50) $(d < 0 ? 'right' : 'left').click(); });
let wait; addEventListener('resize', () => { clearTimeout(wait); wait = setTimeout(draw, 200); });
draw();
</script>
<?php endif; ?>
