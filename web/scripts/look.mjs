// Look at an app's screen and say what is on it: URL, visible text, every field and
// button, and a screenshot. Used to walk Endurain's own screens for the parity check.
//
//   BASE=http://127.0.0.1:5174 PATHNAME=/ OUT=/downloads/shots/end-1.png node /downloads/look.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://127.0.0.1:5174'
const PATHNAME = process.env.PATHNAME || '/'
const OUT = process.env.OUT || '/downloads/shots/look.png'
const W = parseInt(process.env.W || '390', 10)
const H = parseInt(process.env.H || '844', 10)
const COOKIE = process.env.COOKIE || ''
const FILL = process.env.FILL || ''   // JSON: [{selector, value}]
const CLICK = process.env.CLICK || ''

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: W, height: H } })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}
const page = await ctx.newPage()
const errors = []
page.on('pageerror', e => errors.push(String(e).slice(0, 200)))
page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`) })
await page.goto(BASE + PATHNAME, { waitUntil: 'networkidle', timeout: 45000 }).catch(e => errors.push('goto ' + String(e).slice(0, 120)))
await page.waitForTimeout(1500)

if (FILL) {
  for (const { selector, value } of JSON.parse(FILL)) {
    await page.locator(selector).first().fill(value).catch(e => errors.push('fill ' + selector + ': ' + String(e).slice(0, 80)))
  }
}
if (CLICK) {
  await page.locator(CLICK).first().click({ timeout: 5000 }).catch(e => errors.push('click: ' + String(e).slice(0, 120)))
  await page.waitForTimeout(2500)
}

const shape = await page.evaluate(() => ({
  url: location.href,
  title: document.title,
  text: (document.body.innerText || '').replace(/\n+/g, ' | ').slice(0, 2500),
  fields: [...document.querySelectorAll('input, select, textarea')].map(n => ({
    tag: n.tagName.toLowerCase(), type: n.type || '', name: n.name || '', id: n.id || '',
    placeholder: n.placeholder || '', label: (n.getAttribute('aria-label') || ''),
  })).slice(0, 25),
  buttons: [...document.querySelectorAll('button, a[role="button"], [type="submit"]')]
    .map(n => (n.innerText || n.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim()).filter(Boolean).slice(0, 30),
}))
await page.screenshot({ path: OUT })
await browser.close()
console.log(JSON.stringify({ ...shape, errors: errors.slice(0, 8), shot: OUT }, null, 1))
