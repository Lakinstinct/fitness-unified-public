// Local verification harness: opens routes in real Chrome, screenshots each one and
// records console errors, page errors and every request that came back 4xx/5xx.
// Not part of the build. Run with the dev server and the API already up.
//
//   BASE=http://127.0.0.1:5173 COOKIE="fu_session=..." ROUTES=/home,/activities \
//   W=390 H=844 OUT=/downloads/shots node scripts/dev-audit.mjs
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE || ''
const ROUTES = (process.env.ROUTES || '/home').split(',').map(s => s.trim()).filter(Boolean)
const OUT = process.env.OUT || '/downloads/shots'
const W = parseInt(process.env.W || '390', 10)
const H = parseInt(process.env.H || '844', 10)
const TAG = process.env.TAG || ''

mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({
  executablePath: '/usr/bin/google-chrome',
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
})
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}
const report = []
for (const route of ROUTES) {
  const page = await ctx.newPage()
  const errors = []
  const bad = []
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 400)) })
  page.on('pageerror', e => errors.push('pageerror: ' + String(e).slice(0, 400)))
  page.on('response', r => {
    const s = r.status()
    if (s >= 400) bad.push(`${s} ${r.request().method()} ${r.url().replace(BASE, '')}`)
  })
  page.on('requestfailed', r => bad.push(`FAILED ${r.method()} ${r.url().replace(BASE, '')} ${r.failure()?.errorText || ''}`))
  const url = BASE + '#' + route
  let ok = true
  try {
    await page.goto(url, { waitUntil: 'load', timeout: 45000 })
    await page.waitForTimeout(2500)
  } catch (e) {
    ok = false
    errors.push('goto: ' + String(e).slice(0, 300))
  }
  const name = (TAG ? TAG + '-' : '') + (route.replace(/[^a-z0-9]+/gi, '_').replace(/^_|_$/g, '') || 'root')
  const file = `${OUT}/${name}-${W}x${H}.png`
  try { await page.screenshot({ path: file, fullPage: false }) } catch (e) { errors.push('shot: ' + String(e).slice(0, 200)) }
  const text = await page.evaluate(() => (document.body.innerText || '').slice(0, 600)).catch(() => '')
  report.push({ route, file, ok, errors, bad: [...new Set(bad)], text: text.replace(/\n+/g, ' | ') })
  await page.close()
}
await browser.close()
console.log(JSON.stringify(report, null, 1))

