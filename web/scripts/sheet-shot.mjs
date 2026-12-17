import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await b.newContext({ viewport: { width: 390, height: 844 } })
const i = process.env.COOKIE.indexOf('=')
await ctx.addCookies([{ name: process.env.COOKIE.slice(0,i), value: process.env.COOKIE.slice(i+1), url: 'http://127.0.0.1:5173' }])
const p = await ctx.newPage()
await p.goto('http://127.0.0.1:5173/#/activities/' + process.env.AID, { waitUntil: 'load' })
await p.waitForTimeout(3500)
await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
await p.getByRole('button', { name: 'Edit this activity' }).click()
await p.waitForTimeout(2500)
const box = await p.evaluate(() => {
  const s = document.querySelector('.sheet')
  const r = s.getBoundingClientRect()
  return { top: Math.round(r.top), h: Math.round(r.height), text: s.innerText.replace(/\n+/g,' | ').slice(0,240), scrollH: s.scrollHeight }
})
await p.screenshot({ path: '/downloads/shots/s1-390-edit.png' })
console.log(JSON.stringify(box, null, 1))
await b.close()
