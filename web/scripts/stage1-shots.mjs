// The screenshots for stage 1, plus a scroll-to-bottom check on the fixed bottom bar.
import { chromium } from 'playwright'

const BASE = 'http://127.0.0.1:5173'
const AID = process.env.AID
const COOKIE = process.env.COOKIE

const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const i = COOKIE.indexOf('=')

const open = async (w, h) => {
  const ctx = await b.newContext({ viewport: { width: w, height: h } })
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
  const p = await ctx.newPage()
  await p.goto(`${BASE}/#/activities/${AID}`, { waitUntil: 'load' })
  await p.waitForTimeout(3500)
  await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
  await p.waitForTimeout(400)
  return { ctx, p }
}

const out = {}
// 390: the screen, the edit sheet, the gear sheet.
{
  const { ctx, p } = await open(390, 844)
  await p.screenshot({ path: '/downloads/shots/s1-390-activity.png' })
  await p.getByRole('button', { name: 'Edit this activity' }).click()
  await p.waitForTimeout(1000)
  await p.screenshot({ path: '/downloads/shots/s1-390-edit.png' })
  await p.getByRole('button', { name: 'Cancel' }).click()
  await p.waitForTimeout(800)
  await p.getByText('Gear', { exact: true }).last().click()
  await p.waitForTimeout(1800)
  await p.screenshot({ path: '/downloads/shots/s1-390-gear.png' })
  out.sheet390 = await p.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 200))
  await ctx.close()
}

// 1440: the screen, and the bottom of it with the fixed bar, to see whether the last row clears.
{
  const { ctx, p } = await open(1440, 900)
  await p.screenshot({ path: '/downloads/shots/s1-1440-activity.png' })
  await p.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await p.waitForTimeout(900)
  await p.screenshot({ path: '/downloads/shots/s1-1440-bottom.png' })
  out.bottom1440 = await p.evaluate(() => {
    const rows = [...document.querySelectorAll('.lrow, .row, li')]
    const bar = document.getElementById('tabbar')
    const barTop = bar ? bar.getBoundingClientRect().top : null
    const last = rows[rows.length - 1]
    return {
      barTop,
      lastRowBottom: last ? Math.round(last.getBoundingClientRect().bottom) : null,
      lastRowText: last ? last.innerText.replace(/\n/g, ' ').slice(0, 60) : null,
      appPadBottom: getComputedStyle(document.getElementById('app')).paddingBottom,
      scrollY: Math.round(window.scrollY),
      docH: document.documentElement.scrollHeight,
    }
  })
  await ctx.close()
}
await b.close()
console.log(JSON.stringify(out, null, 1))
