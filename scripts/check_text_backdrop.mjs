#!/usr/bin/env node
// Check what sits behind every piece of text, scene by scene, in a running page.
//
// For each scene it takes two screenshots: the page as shown, and the same frame with all text
// made transparent. In the second one it measures, inside each line of text, how many backdrop
// pixels fail the WCAG contrast against that text's colour, and how "busy" the backdrop is
// (edge density: a 3D object or a pattern behind the text). It writes an annotated image per
// scene, a contact sheet of all scenes, and report.json.
//
// Usage:
//   node check_text_backdrop.mjs --url http://localhost:5173/ --scenes scenes.json --out ./textcheck \
//        [--size 1440x900 --size 390x844] [--first-wait 9000] [--ignore '.footer, .rail'] [--plain] [--save-clean]
//   --plain       images without the per-block outlines (only the verdict tag), for showing people
//   --save-clean  also save the text-free shot of the text region
//
// scenes.json: [{ "name": "grind", "js": "window.__machine.goTo('GRIND')", "wait": 4500 }, ...]
//   js   runs in the page before the scene is measured (optional; a scene with no js measures as is)
//   wait milliseconds to wait after js, until the scene has settled
//   size optional per-scene override, e.g. "390x844"
//   measure false = only run js and wait (a navigation step between measured scenes)
//
// Verdicts per text block:
//   FAIL  more than 2% of its backdrop pixels are below 4.5:1 (3:1 for large text: >=24px, or >=18.7px bold)
//   BUSY  contrast passes but more than 6% of its backdrop is edges (something is drawn behind the text)
//   OK    neither
// Exit code 1 if any block FAILs. Needs Google Chrome; no npm packages.
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d }
const opts = (k) => args.flatMap((a, i) => (a === '--' + k ? [args[i + 1]] : []))
const url = opt('url')
const scenesPath = opt('scenes')
const out = opt('out', './textcheck')
const sizes = opts('size').length ? opts('size') : ['1440x900']
const firstWait = +opt('first-wait', 9000)
const ignore = opt('ignore', '')
const FAIL_SHARE = +opt('fail-share', 0.02)
const BUSY_SHARE = +opt('busy-share', 0.06)
if (!url || !scenesPath) { console.error('need --url and --scenes'); process.exit(2) }
const scenes = JSON.parse(readFileSync(scenesPath, 'utf8'))
mkdirSync(out, { recursive: true })

const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const port = 9400 + Math.floor(Math.random() * 400)
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars',
  '--user-data-dir=' + join(out, '.prof'), '--use-angle=metal', 'about:blank'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
for (let i = 0; i < 40; i++) { try { await fetch(`http://127.0.0.1:${port}/json`); break } catch { await sleep(250) } }
const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page')
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((r) => (ws.onopen = r))
let id = 0; const pend = {}; const pageErrors = []
ws.onmessage = (e) => {
  const m = JSON.parse(e.data)
  if (m.id && pend[m.id]) { pend[m.id](m); delete pend[m.id] }
  if (m.method === 'Runtime.exceptionThrown') pageErrors.push(m.params.exceptionDetails?.exception?.description || 'exception')
}
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })) })
const ev = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || 'evaluate failed')
  return r.result.result.value
}
const shot = async (clip) => (await send('Page.captureScreenshot', clip ? { format: 'png', clip: { ...clip, scale: 1 } } : { format: 'jpeg', quality: 85 })).result.data
await send('Runtime.enable'); await send('Page.enable')

// In-page: every visible line of text, as rects, with its colour and size.
const COLLECT = (ignoreSel) => `(() => {
  const ign = ${JSON.stringify(ignoreSel)};
  const W = innerWidth, H = innerHeight, out = [];
  const visible = (el) => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const s = getComputedStyle(e);
    if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity < 0.05) return false } return true };
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const byEl = new Map();
  for (let n; (n = tw.nextNode());) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement; if (!el || (ign && el.closest(ign)) || !visible(el)) continue;
    // clip to the viewport and to every scrolling/clipping ancestor (text scrolled out of a card is not visible)
    let cx0 = 0, cy0 = 0, cx1 = W, cy1 = H;
    for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (/(hidden|scroll|auto|clip)/.test(s.overflowX + s.overflowY)) {
        const c = e.getBoundingClientRect(); cx0 = Math.max(cx0, c.left); cy0 = Math.max(cy0, c.top); cx1 = Math.min(cx1, c.right); cy1 = Math.min(cy1, c.bottom) }
    }
    const r = document.createRange(); r.selectNodeContents(n);
    for (const b of r.getClientRects()) {
      const x0 = Math.max(cx0, b.left), y0 = Math.max(cy0, b.top), x1 = Math.min(cx1, b.right), y1 = Math.min(cy1, b.bottom);
      if (x1 - x0 < 2 || y1 - y0 < 2) continue;
      if (!byEl.has(el)) byEl.set(el, { rects: [], text: '' });
      byEl.get(el).rects.push([x0, y0, x1, y1]);
    }
    if (byEl.has(el)) byEl.get(el).text += n.textContent.trim() + ' ';
  }
  for (const [el, v] of byEl) {
    const s = getComputedStyle(el);
    const size = parseFloat(s.fontSize), weight = parseInt(s.fontWeight) || 400;
    out.push({ text: v.text.trim().slice(0, 40), color: s.color, size, weight,
      large: size >= 24 || (size >= 18.66 && weight >= 700), rects: v.rects,
      sel: el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/).join('.') : '') });
  }
  return out;
})()`

// In-page: measure the text-free screenshot, draw the annotated one, return both.
// The clean shot is only the region holding text (clip), so ox/oy shift page coordinates into it.
const ANALYZE = (blocks, plainB64, cleanB64, clip, label, failShare, busyShare) => `(async () => {
  const load = (b64, t) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.src = 'data:image/' + t + ';base64,' + b64 });
  const [plain, clean] = await Promise.all([load(${JSON.stringify(plainB64)}, 'jpeg'), load(${JSON.stringify(cleanB64)}, 'png')]);
  const dpr = plain.width / innerWidth, ox = ${clip.x}, oy = ${clip.y};
  const W = clean.width, H = clean.height;
  const c = new OffscreenCanvas(W, H), g = c.getContext('2d'); g.drawImage(clean, 0, 0);
  const px = g.getImageData(0, 0, W, H).data;
  const lin = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 };
  const lum = (r, g, b) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  const L = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) L[i] = lum(px[i * 4], px[i * 4 + 1], px[i * 4 + 2]);
  const blocks = ${JSON.stringify(blocks)};
  const res = [];
  for (const b of blocks) {
    const m = b.color.match(/[\\d.]+/g).map(Number); const Lt = lum(m[0], m[1], m[2]);
    const need = b.large ? 3 : 4.5;
    let n = 0, bad = 0, edge = 0, minC = 99, sumL = 0;
    for (const [x0, y0, x1, y1] of b.rects) {
      for (let y = Math.max(1, Math.floor((y0 - oy) * dpr) + 1); y < Math.min(H - 1, Math.floor((y1 - oy) * dpr) - 1); y++)
        for (let x = Math.max(1, Math.floor((x0 - ox) * dpr) + 1); x < Math.min(W - 1, Math.floor((x1 - ox) * dpr) - 1); x++) {
          const i = y * W + x, Lb = L[i];
          const cr = (Math.max(Lb, Lt) + 0.05) / (Math.min(Lb, Lt) + 0.05);
          n++; sumL += Lb; if (cr < need) bad++; if (cr < minC) minC = cr;
          const gx = L[i + 1] - L[i - 1], gy = L[i + W] - L[i - W];
          if (Math.abs(gx) + Math.abs(gy) > 0.06) edge++;
        }
    }
    if (!n) continue;
    const badShare = bad / n, edgeShare = edge / n;
    const avgC = ((Math.max(sumL / n, Lt) + 0.05) / (Math.min(sumL / n, Lt) + 0.05));
    const verdict = badShare > ${failShare} ? 'FAIL' : edgeShare > ${busyShare} ? 'BUSY' : 'OK';
    res.push({ ...b, need, badShare: +badShare.toFixed(3), edgeShare: +edgeShare.toFixed(3), minContrast: +minC.toFixed(2), avgContrast: +avgC.toFixed(2), verdict });
  }
  // annotated image
  const a = new OffscreenCanvas(plain.width, plain.height), h = a.getContext('2d'); h.drawImage(plain, 0, 0);
  const col = { FAIL: '#e5243b', BUSY: '#f2a900', OK: '#1f9d55' };
  for (const r of ${args.includes('--plain') ? '[]' : 'res'}) {
    h.strokeStyle = col[r.verdict]; h.lineWidth = 2 * dpr;
    for (const [x0, y0, x1, y1] of r.rects) h.strokeRect(x0 * dpr, y0 * dpr, (x1 - x0) * dpr, (y1 - y0) * dpr);
    if (r.verdict !== 'OK') { const [x0, y0] = r.rects[0]; h.font = (11 * dpr) + 'px sans-serif';
      const t = r.verdict + ' ' + r.minContrast + ':1'; h.fillStyle = col[r.verdict]; h.fillRect(x0 * dpr, (y0 - 14) * dpr, h.measureText(t).width + 6 * dpr, 14 * dpr);
      h.fillStyle = '#fff'; h.fillText(t, x0 * dpr + 3 * dpr, (y0 - 3) * dpr) }
  }
  const worst = res.some((r) => r.verdict === 'FAIL') ? 'FAIL' : res.some((r) => r.verdict === 'BUSY') ? 'BUSY' : 'OK';
  h.font = 'bold ' + (16 * dpr) + 'px sans-serif'; const tag = ${JSON.stringify(label)} + '  ' + worst;
  h.fillStyle = col[worst]; h.fillRect(0, 0, h.measureText(tag).width + 16 * dpr, 26 * dpr);
  h.fillStyle = '#fff'; h.fillText(tag, 8 * dpr, 18 * dpr);
  const blob = await a.convertToBlob({ type: 'image/jpeg', quality: 0.8 });
  const buf = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return { blocks: res, worst, jpeg: btoa(s) };
})()`

const HIDE = `(() => { const s = document.createElement('style'); s.id = '__tbc_hide';
  s.textContent = '*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;text-shadow:none!important;text-decoration-color:transparent!important}';
  document.head.appendChild(s); return 1 })()`
const SHOW = `document.getElementById('__tbc_hide')?.remove()`

const report = []
const thumbs = []
let currentSize = ''
for (const sz of sizes) {
  for (const sc of scenes) {
    const size = sc.size || sz
    if (sc.size && sc.size !== sz && sizes.indexOf(sz) > 0) continue // per-scene size runs once
    if (size !== currentSize) {
      const [w, h] = size.split('x').map(Number)
      await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 821 && h > w })
      await send('Page.navigate', { url })
      await sleep(firstWait)
      currentSize = size
    }
    if (sc.js) await ev(sc.js)
    await sleep(sc.wait ?? 3000)
    if (sc.measure === false) continue
    const blocks = await ev(COLLECT(ignore))
    if (!blocks.length) { console.log(`NONE  ${sc.name} @${size}: no visible text`); continue }
    const bx = blocks.flatMap((b) => b.rects)
    const clip = { x: Math.floor(Math.min(...bx.map((r) => r[0]))) - 2, y: Math.floor(Math.min(...bx.map((r) => r[1]))) - 2 }
    clip.width = Math.ceil(Math.max(...bx.map((r) => r[2]))) + 2 - clip.x; clip.height = Math.ceil(Math.max(...bx.map((r) => r[3]))) + 2 - clip.y
    clip.x = Math.max(0, clip.x); clip.y = Math.max(0, clip.y)
    const plain = await shot()
    await ev(HIDE); await sleep(120)
    const clean = await shot(clip)
    await ev(SHOW)
    if (args.includes('--save-clean')) writeFileSync(join(out, `clean-${sc.name}-${size}.png`), Buffer.from(clean, 'base64'))
    const label = `${sc.name} @${size}`
    const r = await ev(ANALYZE(blocks, plain, clean, clip, label, FAIL_SHARE, BUSY_SHARE))
    const file = `${String(report.length + 1).padStart(2, '0')}-${sc.name}-${size}.jpg`
    writeFileSync(join(out, file), Buffer.from(r.jpeg, 'base64'))
    thumbs.push({ file, b64: r.jpeg })
    report.push({ scene: sc.name, size, worst: r.worst, image: file, blocks: r.blocks.map(({ rects, ...b }) => b) })
    const bad = r.blocks.filter((b) => b.verdict !== 'OK')
    console.log(`${r.worst.padEnd(4)}  ${label}` + (bad.length ? '\n' + bad.map((b) => `      ${b.verdict} ${b.minContrast}:1 bad ${(b.badShare * 100).toFixed(0)}% edges ${(b.edgeShare * 100).toFixed(0)}%  "${b.text}"`).join('\n') : ''))
  }
}

// contact sheet, built in the page
const sheet = await ev(`(async () => {
  const items = ${JSON.stringify(thumbs.map((t) => t.b64))};
  const imgs = await Promise.all(items.map((b) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.src = 'data:image/jpeg;base64,' + b })));
  const cols = Math.min(${+opt('cols', 4)}, imgs.length), tw = ${+opt('thumb', 480)}, rows = Math.ceil(imgs.length / cols);
  const th = Math.round(tw * imgs[0].height / imgs[0].width);
  const c = new OffscreenCanvas(cols * tw, rows * th), g = c.getContext('2d'); g.fillStyle = '#222'; g.fillRect(0, 0, c.width, c.height);
  imgs.forEach((im, k) => { const h = Math.round(tw * im.height / im.width); g.drawImage(im, (k % cols) * tw, Math.floor(k / cols) * th, tw, Math.min(h, th)) });
  const blob = await c.convertToBlob({ type: 'image/jpeg', quality: 0.82 });
  const buf = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return btoa(s);
})()`)
writeFileSync(join(out, 'sheet.jpg'), Buffer.from(sheet, 'base64'))
writeFileSync(join(out, 'report.json'), JSON.stringify({ url, pageErrors, scenes: report }, null, 2))
const counts = report.reduce((a, r) => ((a[r.worst] = (a[r.worst] || 0) + 1), a), {})
console.log(`\nscenes: ${report.length}  ` + Object.entries(counts).map(([k, v]) => `${k} ${v}`).join('  ') + `\nsheet: ${join(out, 'sheet.jpg')}`)
if (pageErrors.length) console.log('page errors:\n  ' + pageErrors.slice(0, 5).join('\n  '))
ws.close(); chrome.kill()
process.exit(report.some((r) => r.worst === 'FAIL') ? 1 : 0)
