// Put the same GPX run into Endurain through its own API, using the session the browser
// already has, then open the activity's own screen at desktop and phone widths.
//
//   BASE=http://localhost:5174 GPX=/tmp/run.gpx node scripts/endurain-import.mjs
import { chromium } from 'playwright'
import { readFileSync } from 'node:fs'

const BASE = process.env.BASE || 'http://localhost:5174'
const API = process.env.EU_API || 'http://localhost:8081'
const GPX = process.env.GPX || '/tmp/run.gpx'
const OUT = process.env.OUT || '/downloads/shots/end'
const STATE = process.env.STATE || '/tmp/endurain-web-state.json'

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, storageState: STATE })
const page = await ctx.newPage()
const errors = []
page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.request().method()} ${r.url().replace(API, '')}`) })

await page.goto(BASE + '/activities', { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)

// Sign in if the saved session is gone: the refresh cookie belongs to the browser, not the file.
if (page.url().includes('/login')) {
  await page.locator('input[name="username"], input[type="text"]').first().fill(process.env.EU_USER || 'lakshan')
  await page.locator('input[type="password"]').first().fill(process.env.EU_PASS || 'Harness-Pass-123456!')
  await page.locator('button[type="submit"]').first().click()
  await page.waitForTimeout(4000)
}

const bytes = readFileSync(GPX).toString('base64')
const result = await page.evaluate(async ({ api, name, b64 }) => {
  const refresh = await fetch(api + '/api/v1/auth/refresh', { method: 'POST', credentials: 'include', headers: { 'X-Client-Type': 'web', Accept: 'application/json' } })
  if (!refresh.ok) return { step: 'refresh', status: refresh.status, body: (await refresh.text()).slice(0, 200) }
  const body = await refresh.json()
  const token = body.access_token || body.accessToken || body.token
  if (!token) return { step: 'token', body: JSON.stringify(body).slice(0, 200) }
  const bin = atob(b64)
  const buf = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i += 1) buf[i] = bin.charCodeAt(i)
  const form = new FormData()
  form.append('file', new Blob([buf], { type: 'application/gpx+xml' }), name)
  const upload = await fetch(api + '/api/v1/activities/upload', {
    method: 'POST', credentials: 'include', body: form,
    headers: { Authorization: 'Bearer ' + token, 'X-Client-Type': 'web', 'Idempotency-Key': '"endurain-parity-1"' },
  })
  return { step: 'upload', status: upload.status, body: (await upload.text()).slice(0, 300) }
}, { api: API, name: 'run.gpx', b64: bytes })

await page.waitForTimeout(5000)
await page.goto(BASE + '/activities', { waitUntil: 'networkidle' })
await page.waitForTimeout(2000)
const listing = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400))
await page.screenshot({ path: `${OUT}-list-1440.png` })

// Open the first activity.
const row = page.locator('a[href*="/activity/"], [data-testid*="activity"], li a, .activity-row').first()
let opened = false
if (await row.count()) { await row.click().catch(() => {}); opened = true; await page.waitForTimeout(4000) }
const detail = await page.evaluate(() => ({ url: location.href, text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 1200) }))
await page.screenshot({ path: `${OUT}-detail-1440.png`, fullPage: false })
await page.setViewportSize({ width: 390, height: 844 })
await page.waitForTimeout(2500)
await page.screenshot({ path: `${OUT}-detail-390.png`, fullPage: false })
const detail390 = await page.evaluate(() => document.body.innerText.replace(/\n+/g, ' | ').slice(0, 1200))
await browser.close()
console.log(JSON.stringify({ result, listing, opened, detail, detail390, errors: errors.slice(0, 8) }, null, 1))
