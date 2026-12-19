import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await b.newContext({ viewport: { width: 390, height: 844 } })
const COOKIE = process.env.COOKIE
const i = COOKIE.indexOf('=')
await ctx.addCookies([{ name: COOKIE.slice(0,i), value: COOKIE.slice(i+1), url: 'http://127.0.0.1:5173' }])
const p = await ctx.newPage()
const errs = []
p.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)))
p.on('console', m => { if (m.type()==='error') errs.push(m.text().slice(0,500)) })
await p.goto('http://127.0.0.1:5173/#/activities/' + process.env.AID, { waitUntil: 'load' })
await p.waitForTimeout(4000)
console.log(errs.slice(0,4).join('\n---\n'))
await b.close()
