// Spread PDF viewer: two pages on wide screens, one on narrow; zoom, fit, right or left binding.
import * as pdfjs from "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.min.mjs";
const CDN = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/";
pdfjs.GlobalWorkerOptions.workerSrc = CDN + "build/pdf.worker.min.mjs";

const $ = (id) => document.getElementById(id);
const stage = $("stage");
let doc, page = 1, zoom = 1, mode = "auto", rtl = false, turn = 0;

const two = () => mode === "two" || (mode === "auto" && stage.clientWidth > stage.clientHeight);
// The cover is shown alone, then pages 2-3, 4-5 ...
const pages = () => {
  if (!two() || page === 1) return [page];
  const first = page - (page % 2);
  return first < doc.numPages ? [first, first + 1] : [first];
};

async function draw() {
  const mine = ++turn;
  const list = await Promise.all(pages().map((n) => doc.getPage(n)));
  const sizes = list.map((p) => p.getViewport({ scale: 1 }));
  const width = sizes.reduce((w, s) => w + s.width, 0);
  const height = Math.max(...sizes.map((s) => s.height));
  const scale = Math.min(stage.clientWidth / width, stage.clientHeight / height) * zoom * 0.98;
  const ratio = window.devicePixelRatio || 1;
  const canvases = [];
  for (const p of list) {
    const view = p.getViewport({ scale });
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(view.width * ratio);
    canvas.height = Math.floor(view.height * ratio);
    canvas.style.width = view.width + "px";
    canvas.style.height = view.height + "px";
    await p.render({ canvasContext: canvas.getContext("2d"), viewport: view, transform: [ratio, 0, 0, ratio, 0, 0] }).promise;
    canvases.push(canvas);
  }
  if (mine !== turn) return;
  stage.replaceChildren(...(rtl ? canvases.reverse() : canvases));
  $("where").textContent = `${pages().join("-")} / ${doc.numPages}`;
}

function move(step) {
  const shown = pages();
  const target = step > 0 ? shown[shown.length - 1] + 1 : shown[0] - 1;
  if (target < 1 || target > doc.numPages) return;
  page = target;
  draw();
}

$("next").onclick = () => move(1);
$("prev").onclick = () => move(-1);
$("plus").onclick = () => { zoom = Math.min(zoom * 1.25, 5); draw(); };
$("minus").onclick = () => { zoom = Math.max(zoom / 1.25, 0.25); draw(); };
$("fit").onclick = () => { zoom = 1; draw(); };
$("spread").onclick = () => {
  mode = { auto: "two", two: "one", one: "auto" }[mode];
  $("spread").textContent = "見開き: " + { auto: "自動", two: "2ページ", one: "1ページ" }[mode];
  draw();
};
$("binding").onclick = () => { rtl = !rtl; $("binding").textContent = rtl ? "右綴じ" : "左綴じ"; draw(); };
window.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") move(rtl ? -1 : 1);
  if (e.key === "ArrowLeft") move(rtl ? 1 : -1);
});
let timer;
window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(draw, 200); });

pdfjs.getDocument({ url: stage.dataset.src, cMapUrl: CDN + "cmaps/", cMapPacked: true, standardFontDataUrl: CDN + "standard_fonts/", isEvalSupported: false })
  .promise.then((d) => { doc = d; draw(); })
  .catch(() => { stage.textContent = "PDF を開けませんでした"; });
