// Delete proof and width shots for the activity screen. Local harness only.
//   W=390 DO_DELETE=1 node scripts/parity-proof.mjs
//   W=820 node scripts/parity-proof.mjs
import { chromium } from 'playwright'

const BASE = 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE || ''
const AID = process.env.AID
const W = parseInt(process.env.W || '390', 10)
const H = parseInt(process.env.H || '844', 10)
const DO_DELETE = process.env.DO_DELETE === '1'
const TAG = process.env.TAG || 'shot'

const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await b.newContext({ viewport: { width: W, height: H } })
const i = COOKIE.indexOf('=')
await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
const p = await ctx.newPage()
const errs = []
p.on('pageerror', e => errs.push(String(e).slice(0, 160)))
p.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 160)) })

const open = async () => {
  await p.goto(`${BASE}/#/activities/${AID}`, { waitUntil: 'load' })
  await p.waitForTimeout(3500)
  await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
  await p.waitForTimeout(300)
}

const out = { width: W, steps: [], errs: [] }
await open()
if (!DO_DELETE) {
  await p.screenshot({ path: `/downloads/shots/stage1-${TAG}-${W}.png` })
  out.steps.push({ shot: `${TAG}-${W}`, hasPace: /Average pace/.test(await p.evaluate(() => document.body.innerText)) })
} else {
  await p.getByRole('button', { name: 'Delete this activity' }).click()
  await p.waitForTimeout(1200)
  await p.screenshot({ path: `/downloads/shots/stage1-6-delete-sheet-${W}.png` })
  const sheet = await p.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300))
  await p.getByRole('button', { name: 'Delete it' }).click()
  await p.waitForTimeout(3000)
  await p.screenshot({ path: `/downloads/shots/stage1-7-after-delete-${W}.png` })
  const after = await p.evaluate(() => ({ hash: location.hash, text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 200) }))
  out.steps.push({ step: 'delete', sheet: sheet.slice(0, 160), after })
}
out.errs = errs.slice(0, 5)
await b.close()
console.log(JSON.stringify(out, null, 1))
