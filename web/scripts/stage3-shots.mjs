import { chromium } from 'playwright'
const BASE = 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const i = COOKIE.indexOf('=')
const out = {}
const shot = async (aid, w, h, name) => {
  const ctx = await b.newContext({ viewport: { width: w, height: h } })
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
  const p = await ctx.newPage()
  await p.goto(`${BASE}/#/activities/${aid}`, { waitUntil: 'load' })
  await p.waitForTimeout(3500)
  await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
  await p.waitForTimeout(400)
  await p.screenshot({ path: `/downloads/shots/s3-${name}.png` })
  out[name] = await p.evaluate(() => {
    const sub = document.querySelector('.hdr .sub')
    return { header: sub ? sub.innerText.replace(/\n/g, ' | ') : null }
  })
  await ctx.close()
}
await shot(process.env.PLACE_AID, 390, 844, 'place-390')
await shot(process.env.PLACE_AID, 820, 1180, 'place-820')
await shot(process.env.PLACE_AID, 1440, 900, 'place-1440')
await shot(process.env.NOPLACE_AID, 390, 844, 'noplace-390')
await b.close()
console.log(JSON.stringify(out, null, 1))
