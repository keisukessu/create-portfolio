#!/usr/bin/env node
// Frames of a transition at exact times, for checking motion with stills (contact sheet).
//
// Pauses GSAP's global timeline, runs the trigger (a step change), then seeks to each time and
// screenshots. Deterministic: real-time screenshots in headless Chrome drift by 100–300 ms.
//
// Usage:
//   node capture_frames.mjs --url http://localhost:5173/ --out <dir> --trigger '<js>' \
//        --times 0,300,600,900,1200 [--size 1440x900] [--setup '<js>' --setup-wait 4000] [--first-wait 9000]
//        [--gsap 'window.__gsap'] [--invalidate 'window.__rig.invalidate()'] [--probe '<js>'] [--realtime]
//
// The page must expose gsap (dev builds only), e.g. `if (import.meta.env.DEV) window.__gsap = gsap`.
// --setup-wait: ms after --setup; make it longer than the setup's own animation, or the trigger
//               lands while the page is still busy and the frames are out of sync.
// --invalidate: for an on-demand renderer (R3F frameloop="demand"), the call that requests a frame.
// --probe:      JS evaluated at each time and printed (positions, visibility...) — use it when a
//               frame looks wrong, before changing the animation.
// --realtime:   no seeking; screenshots at wall-clock times (to check CSS transitions, which GSAP
//               seeking does not control).
// Then tile with: Blender -b --python scripts/blender/framesheet.py -- <dir>
//
// Pitfall (cost a wrong conclusion in the test run): GSAP's seek() suppresses callbacks by
// default, so onStart/onUpdate-driven animation silently does not run and the frames show the
// objects frozen. This script seeks with suppressEvents = false.
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d }
const url = opt('url', 'http://localhost:5173/')
const out = opt('out')
const trigger = opt('trigger')
const times = (opt('times') || '').split(',').filter(Boolean).map(Number)
const [W, H] = opt('size', '1440x900').split('x').map(Number)
const setup = opt('setup')
const firstWait = +opt('first-wait', 9000)
const G = opt('gsap', 'window.__gsap')
const inval = opt('invalidate', '')
const probe = opt('probe')
const realtime = args.includes('--realtime')
if (!out || !trigger || !times.length) { console.error('need --out, --trigger and --times'); process.exit(2) }
mkdirSync(out, { recursive: true })

const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const port = 9600 + Math.floor(Math.random() * 300)
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars', '--use-angle=metal', '--user-data-dir=' + join(out, '.prof'), 'about:blank'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
for (let i = 0; i < 40; i++) { try { await fetch(`http://127.0.0.1:${port}/json`); break } catch { await sleep(250) } }
const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page')
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r))
let id = 0; const pend = {}; const errs = []
ws.onmessage = (e) => {
  const m = JSON.parse(e.data)
  if (pend[m.id]) { pend[m.id](m); delete pend[m.id] }
  if (m.method === 'Runtime.exceptionThrown') errs.push(m.params.exceptionDetails?.exception?.description)
}
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })) })
const ev = async (expression) => (await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })).result?.result?.value
const shot = async (name) => {
  const s = await send('Page.captureScreenshot', { format: 'jpeg', quality: 80 })
  writeFileSync(join(out, name), Buffer.from(s.result.data, 'base64'))
}
await send('Runtime.enable')
await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: W < 821 && H > W })
await send('Page.navigate', { url })
await sleep(firstWait)
if (setup) { await ev(setup); await sleep(+opt('setup-wait', 4000)) }

const name = (ms) => `t${String(ms).padStart(5, '0')}.jpg`
if (realtime) {
  const t0 = Date.now(); await ev(trigger)
  for (const ms of times) {
    const w = ms - (Date.now() - t0); if (w > 0) await sleep(w)
    // --probe works here too (it was ignored in real time): e.g. to log when sounds start and stop
    if (probe) console.log(ms, JSON.stringify(await ev(probe)))
    await shot(name(ms))
  }
} else {
  if (!(await ev(`!!(${G})`))) { console.error(`gsap not found at ${G}; expose it in dev builds`); process.exit(2) }
  await ev(`window.__cf_t0 = ${G}.globalTimeline.time(); ${G}.globalTimeline.pause(); ${trigger}`)
  for (const ms of times) {
    // suppressEvents = false: run onStart/onUpdate callbacks while seeking
    await ev(`(() => { ${G}.globalTimeline.seek(window.__cf_t0 + ${ms / 1000}, false); ${inval} })()`)
    await sleep(250)
    if (probe) console.log(ms, JSON.stringify(await ev(probe)))
    await shot(name(ms))
  }
}
if (errs.length) console.log('page errors:\n  ' + errs.slice(0, 3).join('\n  '))
console.log(`${times.length} frames in ${out}`)
ws.close(); chrome.kill()
process.exit(0) // evaluating after many seeks can leave the socket busy
