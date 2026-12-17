import { chromium } from 'playwright'
const BASE = 'http://127.0.0.1:5173'
const AID = process.env.AID
const COOKIE = process.env.COOKIE
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const i = COOKIE.indexOf('=')
const out = {}
for (const [w, h] of [[390, 844], [820, 1180], [1440, 900]]) {
  const ctx = await b.newContext({ viewport: { width: w, height: h } })
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
  const p = await ctx.newPage()
  await p.goto(`${BASE}/#/activities/${AID}`, { waitUntil: 'load' })
  await p.waitForTimeout(3500)
  await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
  await p.waitForTimeout(400)
  // Scroll the splits into view: they sit under the route and the elevation profile.
  await p.evaluate(() => {
    const heading = [...document.querySelectorAll('h2')].find(n => n.textContent.trim() === 'Splits')
    if (heading) heading.scrollIntoView({ block: 'start' })
  })
  await p.waitForTimeout(700)
  await p.screenshot({ path: `/downloads/shots/s2-splits-${w}.png` })
  out[w] = await p.evaluate(() => {
    const heading = [...document.querySelectorAll('h2')].find(n => n.textContent.trim() === 'Splits')
    const section = heading?.parentElement?.parentElement
    return { text: (section?.innerText || '').replace(/\n+/g, ' | ').slice(0, 500), rows: section?.querySelectorAll('div').length }
  })
  await ctx.close()
}
await b.close()
console.log(JSON.stringify(out, null, 1))
