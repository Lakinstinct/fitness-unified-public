// Proves the warm-up flow actually plays: clears the first-run sheet, taps a move, checks
// the card reports itself playing, and samples frame timing while the Lottie animation runs.
// Local harness only.
//
//   BASE=http://127.0.0.1:5173 COOKIE="fu_session=..." node scripts/dev-warmup.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE || ''
const OUT = process.env.OUT || '/downloads/shots/warmup-playing.png'
const MOVE = process.env.MOVE || 'Jumping jacks'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}
const page = await ctx.newPage()
const errors = []
page.on('pageerror', e => errors.push(String(e).slice(0, 160)))
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 160)) })
page.on('response', r => { if (r.status() >= 400 && /warmup/.test(r.url())) errors.push(`${r.status()} ${r.url()}`) })

await page.goto(BASE + '#/warmup', { waitUntil: 'domcontentloaded' })
await page.waitForTimeout(2500)

const dialog = page.locator('[role="dialog"]')
let sheet = await dialog.count()
if (sheet) {
  const skip = page.getByRole('button', { name: 'Skip', exact: true })
  if (await skip.count()) await skip.first().click({ force: true }).catch(() => {})
  await page.waitForTimeout(600)
  sheet = await dialog.count()
}

const card = page.locator(`.warmup__card[aria-label^="${MOVE}"]`)
const cards = await page.locator('.warmup__card').count()
let pressed = null
if (await card.count()) {
  await card.first().click({ force: true })
  await page.waitForTimeout(700)
  pressed = await card.first().getAttribute('aria-pressed')
}

// Shot before the timing sample, and after clearing the sheet again if it came back.
if (await dialog.count()) {
  const skip = page.getByRole('button', { name: 'Skip', exact: true })
  if (await skip.count()) await skip.first().click({ force: true }).catch(() => {})
  await page.waitForTimeout(400)
}
await page.screenshot({ path: OUT })
const sheetAtShot = await dialog.count()

const stats = await page.evaluate(async () => {
  const gaps = []
  let last = performance.now()
  const end = last + 5000
  await new Promise(resolve => {
    const step = now => { gaps.push(now - last); last = now; now < end ? requestAnimationFrame(step) : resolve() }
    requestAnimationFrame(step)
  })
  gaps.shift()
  const sorted = [...gaps].sort((a, b) => a - b)
  const at = p => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] || 0
  const mean = gaps.reduce((a, b) => a + b, 0) / (gaps.length || 1)
  // The Lottie player writes into a canvas or an svg inside the card that is playing.
  const playingCard = document.querySelector('.warmup__item[data-playing="true"] .warmup__card')
  return {
    frames: gaps.length,
    fps: +(1000 / mean).toFixed(1),
    meanMs: +mean.toFixed(2),
    p95: +at(0.95).toFixed(2),
    worst: +Math.max(...gaps).toFixed(2),
    jankFrames: gaps.filter(g => g > 34).length,
    playingItems: document.querySelectorAll('.warmup__item[data-playing="true"]').length,
    playingCardHasSvg: !!(playingCard && playingCard.querySelector('svg')),
    playingCardHasCanvas: !!(playingCard && playingCard.querySelector('canvas')),
    animations: document.getAnimations ? document.getAnimations().length : null,
  }
}, 5000)

await browser.close()
console.log(JSON.stringify({ sheetStillUp: sheet, sheetAtShot, cards, move: MOVE, ariaPressed: pressed, stats, errors: errors.slice(0, 5), shot: OUT }, null, 1))

