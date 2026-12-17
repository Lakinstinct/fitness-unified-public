// Delete the signed-in account through Settings, the way a person would: open Settings, find the
// row, open the sheet, type the name and the password, confirm, and see where it lands.
import { chromium } from 'playwright'
const BASE = 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE
const NAME = process.env.NAME
const PASSWORD = process.env.PASSWORD
const out = { steps: [], errors: [] }
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await b.newContext({ viewport: { width: 390, height: 844 } })
const i = COOKIE.indexOf('=')
await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
const p = await ctx.newPage()
p.on('pageerror', e => out.errors.push(String(e).slice(0, 200)))
p.on('console', m => { if (m.type() === 'error') out.errors.push(m.text().slice(0, 200)) })

await p.goto(`${BASE}/#/settings/account`, { waitUntil: 'load' })
await p.waitForTimeout(3500)
await p.evaluate(() => { document.querySelectorAll('.tour-ask,.tour-dim,.tour').forEach(n => n.remove()) })
await p.waitForTimeout(400)
out.steps.push({ at: 'settings', url: p.url(), head: (await p.evaluate(() => document.body.innerText)).slice(0, 200).replace(/\n+/g, ' | ') })

// The row says "Delete my account" in openGym's own words; scroll it into view and open it.
const row = p.getByText(/Delete (my )?account/i).first()
if (!(await row.count())) {
  out.steps.push({ at: 'row', found: false })
} else {
  await row.scrollIntoViewIfNeeded()
  await p.waitForTimeout(300)
  await row.click()
  await p.waitForTimeout(1200)
  await p.screenshot({ path: '/downloads/shots/sd-1-sheet.png' })
  out.steps.push({ at: 'sheet', text: (await p.evaluate(() => document.body.innerText)).slice(0, 300).replace(/\n+/g, ' | ') })

  // Step one: type the account name back and continue.
  await p.locator('#delete-account-name').fill(NAME)
  await p.waitForTimeout(300)
  await p.getByRole('button', { name: 'Continue' }).click()
  await p.waitForTimeout(1500)
  await p.screenshot({ path: '/downloads/shots/sd-1b-proof.png' })
  out.steps.push({ at: 'proof', text: (await p.evaluate(() => document.body.innerText)).slice(-260).replace(/\n+/g, ' | ') })
  // Step two: the owner's proof, then the delete itself.
  const pw = p.locator('input[type="password"]').first()
  const pwCount = await pw.count()
  if (pwCount) await pw.fill(PASSWORD)
  out.steps.push({ at: 'password-field', count: pwCount, value: pwCount ? await pw.inputValue() : null })
  p.on('response', async r => { if (r.url().includes('/account/delete')) out.steps.push({ at: 'delete-response', status: r.status(), body: await r.text().catch(() => '') }) })
  await p.waitForTimeout(200)
  const confirm = p.getByRole('button', { name: 'Delete forever' })
  await confirm.click()
  await p.waitForTimeout(3500)
  await p.screenshot({ path: '/downloads/shots/sd-2-after.png' })
  out.steps.push({ at: 'after', url: p.url(), text: (await p.evaluate(() => document.body.innerText)).slice(0, 240).replace(/\n+/g, ' | ') })
}
await b.close()
console.log(JSON.stringify(out, null, 1))
