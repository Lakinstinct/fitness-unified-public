// Log in to Endurain's own web app, put the same GPX run into it through its own import,
// and screenshot the activity screen at phone and desktop widths.
//
//   BASE=http://localhost:5174 GPX=/tmp/run.gpx node scripts/endurain-activity.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://localhost:5174'
const USER = process.env.EU_USER || 'lakshan'
const PASS = process.env.EU_PASS || 'Harness-Pass-123456!'
const GPX = process.env.GPX || '/tmp/run.gpx'
const OUT = process.env.OUT || '/downloads/shots/end'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await ctx.newPage()
const errors = []
page.on('pageerror', e => errors.push(String(e).slice(0, 160)))
page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`) })

await page.goto(BASE + '/login', { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
const fields = await page.evaluate(() => [...document.querySelectorAll('input')].map(n => `${n.type}:${n.name || n.id}`))
const userField = page.locator('input[autocomplete="username"], input[name="username"], input[type="text"]').first()
if (await userField.count()) await userField.fill(USER)
const pwField = page.locator('input[type="password"]').first()
if (await pwField.count()) await pwField.fill(PASS)
const submit = page.locator('button[type="submit"]').first()
if (await submit.count()) await submit.click()
await page.waitForTimeout(4000)
const afterLogin = await page.evaluate(() => ({ url: location.href, text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300) }))

// Its import: a file input behind an Import control on the activities screen.
await page.goto(BASE + '/activities', { waitUntil: 'networkidle' })
await page.waitForTimeout(2000)
const before = await page.evaluate(() => ({
  url: location.href,
  text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300),
  buttons: [...document.querySelectorAll('button')].map(n => n.innerText.trim()).filter(Boolean).slice(0, 25),
  inputs: [...document.querySelectorAll('input')].map(n => `${n.type}:${n.name || n.id}`),
}))
let uploaded = false
const fileInput = page.locator('input[type="file"]')
if (await fileInput.count()) {
  await fileInput.first().setInputFiles(GPX)
  uploaded = true
  await page.waitForTimeout(6000)
}
await page.screenshot({ path: `${OUT}-activities-1440.png` })
const listing = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400))
await ctx.storageState({ path: '/tmp/endurain-web-state.json' })
await browser.close()
console.log(JSON.stringify({ fields, afterLogin, before, uploaded, listing, errors: errors.slice(0, 8) }, null, 1))
