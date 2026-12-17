// Bring Endurain's own instance to a usable state for the parity check: create the first
// administrator through its own first-run screen, then say where the app landed.
//
//   BASE=http://localhost:5174 node scripts/endurain-setup.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://localhost:5174'
const USER = process.env.EU_USER || 'lakshan'
const PASS = process.env.EU_PASS || 'harness-pass-123456'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
const page = await ctx.newPage()
const errors = []
page.on('pageerror', e => errors.push(String(e).slice(0, 160)))
page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`) })

await page.goto(BASE + '/login', { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)

const before = await page.evaluate(() => ({
  text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300),
  fields: [...document.querySelectorAll('input')].map(n => `${n.type}:${n.name || n.id}`),
  buttons: [...document.querySelectorAll('button')].map(n => n.innerText.trim()).filter(Boolean),
}))

let created = false
const create = page.getByRole('button', { name: /create administrator/i })
if (await create.count()) {
  for (const [name, value] of [['token', process.env.EU_TOKEN || ''], ['name', 'Lakshan'], ['username', USER], ['email', 'lakshan@example.com']]) {
    const field = page.locator(`input[name="${name}"]`).first()
    if (await field.count()) await field.fill(value)
    else {
      const any = page.locator('input[type="text"], input[type="email"], input:not([type])').nth(['name', 'username', 'email'].indexOf(name))
      if (await any.count()) await any.fill(value)
    }
  }
  const pw = page.locator('input[type="password"]')
  await pw.nth(0).fill(PASS)
  await pw.nth(1).fill(PASS)
  await create.first().click()
  await page.waitForTimeout(3000)
  created = true
}

const after = await page.evaluate(() => ({
  url: location.href,
  text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400),
  buttons: [...document.querySelectorAll('button, a')].map(n => n.innerText.trim()).filter(Boolean).slice(0, 20),
}))
await page.screenshot({ path: '/downloads/shots/end-after-setup.png' })
await ctx.storageState({ path: '/tmp/endurain-state.json' })
await browser.close()
console.log(JSON.stringify({ before, created, after, errors: errors.slice(0, 6), state: '/tmp/endurain-state.json' }, null, 1))
