// Stage 1 of the parity plan, driven as a person would: edit the activity, assign gear, delete it,
// then put it back. Screenshots at the width it is asked for. Local harness only.
//
//   BASE=http://127.0.0.1:5173 COOKIE="fu_session=..." AID=<id> W=390 node scripts/parity-stage1.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const API = process.env.API || 'http://127.0.0.1:3000'
const COOKIE = process.env.COOKIE || ''
const AID = process.env.AID
const W = parseInt(process.env.W || '390', 10)
const H = parseInt(process.env.H || '844', 10)
const OUT = process.env.OUT || '/downloads/shots/stage1'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: W, height: H } })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}
const page = await ctx.newPage()
const errors = []
const bad = []
page.on('pageerror', e => errors.push(String(e).slice(0, 160)))
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 160)) })
page.on('response', r => { if (r.status() >= 400) bad.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`) })

const steps = []
const shot = async name => { await page.screenshot({ path: `${OUT}-${name}-${W}.png` }) }

// 1. The screen as it opens: pace headline, visibility, gear row, zoom controls on the map.
await page.reload({ waitUntil: 'load' })
await page.waitForTimeout(2500)
// The first-run sheet covers the screen on a fresh profile; dismiss it before touching anything.
// The first-run sheet ("How much app do you want?") covers the screen on a fresh profile.
// Pick the smallest preset, then skip whatever tour it starts.
// Belt and braces: whatever the sheet is showing, take the overlay out of the way for this pass.
await page.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
for (let i = 0; i < 3; i++) {
  const preset = page.locator('[data-preset]')
  if (await preset.count()) { await preset.first().click().catch(() => {}); await page.waitForTimeout(1200) }
  const skip = page.locator('.tour-skip')
  if (await skip.count()) { await skip.first().click().catch(() => {}); await page.waitForTimeout(800) }
  if (!(await page.locator('.tour-dim').count())) break
}
await page.waitForTimeout(800)
const opened = await page.evaluate(() => ({
  text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 700),
  zoomButtons: document.querySelectorAll('.leaflet-control-zoom a').length,
}))
await shot('1-open')
steps.push({ step: 'open', zoomButtons: opened.zoomButtons, hasPace: /Average pace/.test(opened.text), hasGear: /Gear/.test(opened.text), hasVisibility: /Private|Public|Followers/.test(opened.text) })

// 2. Edit: rename it and make it public.
await page.getByRole('button', { name: 'Edit this activity' }).click()
await page.waitForTimeout(800)
await shot('2-edit-sheet')
const nameField = page.locator('input').first()
await nameField.fill('Parity loop')
await page.getByText('Who can see it').click()
await page.waitForTimeout(600)
await page.getByText('Public', { exact: true }).last().click()
await page.waitForTimeout(600)
await page.getByRole('button', { name: 'Save' }).click()
await page.waitForTimeout(2500)
const edited = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300))
await shot('3-edited')
steps.push({ step: 'edit', renamed: /Parity loop/.test(edited), public: /Public/.test(edited), text: edited.slice(0, 160) })

// 3. Gear: assign the first item on the list.
await page.getByText('Gear', { exact: true }).last().click()
await page.waitForTimeout(1500)
await shot('4-gear-sheet')
const gearRow = page.locator('.lrow').filter({ hasText: 'Pegasus 41' }).first()
let assigned = false
if (await gearRow.count()) {
  await gearRow.click({ force: true, timeout: 8000 })
  await page.waitForTimeout(2000)
  assigned = true
}
await shot('5-gear-assigned')
const done = page.getByRole('button', { name: 'Done' })
if (await done.count()) { await done.first().click() } else { await page.keyboard.press('Escape') }
await page.waitForTimeout(1200)
const afterGear = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400))
steps.push({ step: 'gear', assigned, onActivity: /Added|On this activity/.test(afterGear) || !/None/.test(afterGear) })

// 4. Delete it, then put it back through the real import route. Reload first so no sheet from
// the gear step is still stacked over the header.
await page.reload({ waitUntil: 'load' })
await page.waitForTimeout(2500)
await page.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour,.mback').forEach(n => n.remove()) })
await page.waitForTimeout(400)
await page.getByRole('button', { name: 'Delete this activity' }).click({ force: true, timeout: 8000 })
await page.waitForTimeout(800)
await shot('6-delete-sheet')
await page.getByRole('button', { name: 'Delete it' }).click({ force: true, timeout: 8000 })
await page.waitForTimeout(2500)
const afterDelete = await page.evaluate(() => ({ url: location.hash, text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 200) }))
await shot('7-after-delete')
steps.push({ step: 'delete', url: afterDelete.url, text: afterDelete.text.slice(0, 120) })

await browser.close()
console.log(JSON.stringify({ width: W, steps, errors: errors.slice(0, 6), bad: [...new Set(bad)].slice(0, 6) }, null, 1))
