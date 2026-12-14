#!/usr/bin/env node
// Screenshot every camera of assets/viewer_template.html in headless Chrome and collect its text check.
//
// Usage (serve the models folder first: python3 -m http.server 8000):
//   node shoot_viewer.mjs --url http://localhost:8000/viewer.html --out ./viewer-shots [--views grind,tamp] [--size 1440x900]
//
// Reads viewer.json next to the page. Each view is shot once per text layout it declares ("text" in the
// view; at that layout's viewport, with ?vp=), or once at --size if it declares none. Writes
// <view>@<WxH>.png and report.json (window.__textcheck of every shot), and prints one verdict line per
// shot with the FAIL/BUSY areas under it. Exit code 1 if any area FAILs. Needs Google Chrome; no npm packages.
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d }
const url = opt('url')
const out = opt('out', './viewer-shots')
const size = opt('size', '1440x900')
if (!url) { console.error('need --url http://localhost:8000/viewer.html'); process.exit(2) }
mkdirSync(out, { recursive: true })

const cfg = await (await fetch(new URL('viewer.json', url))).json()
const only = opt('views') ? opt('views').split(',') : Object.keys(cfg.views)
const shots = []
for (const v of only) {
  const view = cfg.views[v]
  if (!view) { console.error(`no view "${v}" in viewer.json`); process.exit(2) }
  const layouts = [].concat(view.text ?? []).flatMap((l) => (typeof l === 'string' ? [].concat(cfg.textLayouts?.[l] ?? []) : [l]))
  if (!layouts.length) shots.push({ view: v, size, vp: null })
  for (const l of layouts) shots.push({ view: v, size: l.viewport.join('x'), vp: l.viewport.join('x') })
}

const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const port = 9800 + Math.floor(Math.random() * 150)
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars',
  '--user-data-dir=' + join(out, '.prof'), '--use-angle=metal', 'about:blank'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
for (let i = 0; i < 40; i++) { try { await fetch(`http://127.0.0.1:${port}/json`); break } catch { await sleep(250) } }
const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page')
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((r) => (ws.onopen = r))
let id = 0; const pend = {}
ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pend[m.id]) { pend[m.id](m); delete pend[m.id] } }
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })) })
const ev = async (expression) => (await send('Runtime.evaluate', { expression, returnByValue: true })).result?.result?.value

const report = []
let failed = false
for (const s of shots) {
  const [w, h] = s.size.split('x').map(Number)
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false })
  const u = new URL(url); u.searchParams.set('view', s.view); if (s.vp) u.searchParams.set('vp', s.vp)
  await send('Page.navigate', { url: u.href })
  let status = ''
  for (let t = 0; t < 240; t++) {   // up to 60 s for models and HDRI
    await sleep(250)
    if (await ev('window.__ready === true')) break
    status = (await ev("document.getElementById('status')?.textContent")) || ''
    if (status.startsWith('ERROR')) break
  }
  await sleep(400)
  const file = `${s.view}@${s.size}.png`
  writeFileSync(join(out, file), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).result.data, 'base64'))
  if (status.startsWith('ERROR')) { console.log(`ERROR ${s.view} @${s.size}: ${status}`); failed = true; continue }
  const tc = s.vp ? await ev('window.__textcheck') : null
  report.push({ view: s.view, size: s.size, image: file, textcheck: tc })
  if (!tc) { console.log(`shot  ${s.view} @${s.size}`); continue }
  const bad = tc.areas.filter((a) => a.verdict !== 'OK')
  if (tc.worst === 'FAIL') failed = true
  console.log(`${tc.worst.padEnd(4)}  ${s.view} @${s.size}` + bad.map((a) => a.verdict === 'OFFSCREEN' ? `\n      OFFSCREEN "${a.name}"`
    : `\n      ${a.verdict} min ${a.minContrast}:1 avg ${a.avgContrast}:1 (need ${a.need}) bad ${Math.round(a.badShare * 100)}% edges ${Math.round(a.edgeShare * 100)}%  "${a.name}"`).join(''))
}
writeFileSync(join(out, 'report.json'), JSON.stringify(report, null, 2))
console.log(`\nshots: ${join(out, '')}  report: ${join(out, 'report.json')}`)
ws.close(); chrome.kill()
process.exit(failed ? 1 : 0)
