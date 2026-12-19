// Frame timing for an animation that is actually running: samples every animation frame
// for a few seconds in real Chrome and reports the frame intervals. Local harness only.
//
//   BASE=http://127.0.0.1:5173 COOKIE="fu_session=..." ROUTE=/warmup SECONDS=6 \
//   CLICK=".wu-play, button[aria-label*=lay]" node scripts/dev-frames.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE || ''
const ROUTE = process.env.ROUTE || '/home'
const SECONDS = parseFloat(process.env.SECONDS || '6')
const CLICK = process.env.CLICK || ''
const OUT = process.env.OUT || '/downloads/shots/frames.png'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}
const page = await ctx.newPage()
const errors = []
page.on('pageerror', e => errors.push(String(e).slice(0, 200)))
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)) })
await page.goto(BASE + '#' + ROUTE, { waitUntil: 'domcontentloaded' })
await page.waitForTimeout(2500)

// A first-run sheet covers the screen on a fresh account; clear it before clicking.
for (const label of ['Skip', 'Not now', 'Close']) {
  const skip = page.locator(`text=${label}`).first()
  if (await skip.count()) { await skip.click({ timeout: 2000 }).catch(() => {}); await page.waitForTimeout(400); break }
}

if (CLICK) {
  const target = page.locator(CLICK).first()
  const n = await target.count()
  if (n) { await target.click({ timeout: 3000 }).catch(() => {}); await page.waitForTimeout(400) }
  else errors.push('nothing matched ' + CLICK)
}

// Two counters: rAF callbacks (how often the main thread got to run) and the interval
// between them (how uneven it was). A 60 Hz phone should sit near 16.7 ms.
const stats = await page.evaluate(async (seconds) => {
  const gaps = []
  let last = performance.now()
  const end = last + seconds * 1000
  await new Promise(resolve => {
    const step = now => {
      gaps.push(now - last)
      last = now
      if (now < end) requestAnimationFrame(step)
      else resolve()
    }
    requestAnimationFrame(step)
  })
  gaps.shift()
  const sorted = [...gaps].sort((a, b) => a - b)
  const at = p => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] || 0
  const mean = gaps.reduce((a, b) => a + b, 0) / (gaps.length || 1)
  const jank = gaps.filter(g => g > 34).length
  const animations = document.getAnimations ? document.getAnimations().length : null
  const svgs = [...document.querySelectorAll('svg')].length
  return {
    frames: gaps.length,
    fps: +(1000 / mean).toFixed(1),
    meanMs: +mean.toFixed(2),
    p50: +at(0.5).toFixed(2),
    p95: +at(0.95).toFixed(2),
    worst: +Math.max(...gaps).toFixed(2),
    jankFrames: jank,
    runningAnimations: animations,
    svgCount: svgs,
  }
}, SECONDS)

await page.screenshot({ path: OUT })
const text = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400))
await browser.close()
console.log(JSON.stringify({ route: ROUTE, click: CLICK, stats, errors: errors.slice(0, 4), text }, null, 1))

