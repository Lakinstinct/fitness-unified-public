// Which controls on a screen do nothing. Loads the page once per control, clicks it,
// and reports whether anything happened: a request, a navigation, a DOM change, a
// dialog. Local harness only, not part of the build.
//
//   BASE=http://127.0.0.1:5173 COOKIE="fu_session=..." ROUTE=/home MAX=20 node scripts/dev-clicks.mjs
import { chromium } from 'playwright'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const COOKIE = process.env.COOKIE || ''
const ROUTE = process.env.ROUTE || '/home'
const MAX = parseInt(process.env.MAX || '20', 10)
const SKIP = /sign out|log out|delete|remove|reset|erase|wipe|disconnect|revoke|clear/i

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
if (COOKIE) {
  const i = COOKIE.indexOf('=')
  await ctx.addCookies([{ name: COOKIE.slice(0, i), value: COOKIE.slice(i + 1), url: BASE }])
}

const list = async page => page.evaluate(() => {
  const nodes = [...document.querySelectorAll('button, [role="button"], a[href], input[type="checkbox"], [class*="switch"], [class*="seg"] button')]
  return nodes.map((n, i) => {
    n.setAttribute('data-audit', String(i))
    const label = (n.getAttribute('aria-label') || n.innerText || n.value || n.getAttribute('title') || '').replace(/\s+/g, ' ').trim()
    return { i, label: label.slice(0, 60), tag: n.tagName.toLowerCase(), cls: (n.className || '').toString().slice(0, 40) }
  })
})

await ctx.addInitScript(() => { try { localStorage.setItem('gym_tour_v1', JSON.stringify({ offered: 1, done: 1, at: 1, resumeAsked: 1, tutorials: {} })) } catch {} })
const first = await ctx.newPage()
await first.goto(BASE + '#' + ROUTE, { waitUntil: 'domcontentloaded' })
await first.waitForTimeout(2200)
const controls = await list(first)
await first.close()

const seen = new Set()
const out = []
let n = 0
for (const c of controls) {
  if (n >= MAX) break
  const key = c.label + '|' + c.cls
  if (seen.has(key)) continue
  if (SKIP.test(c.label)) continue
  seen.add(key)
  n += 1
  const page = await ctx.newPage()
  let requests = 0
  let navigated = false
  let dialogs = 0
  page.on('request', r => { if (!r.url().includes('/@vite') && !r.url().includes('node_modules')) requests += 1 })
  page.on('framenavigated', f => { if (f === page.mainFrame()) navigated = true })
  page.on('dialog', async d => { dialogs += 1; await d.dismiss() })
  const errors = []
  page.on('pageerror', e => errors.push(String(e).slice(0, 200)))
  try {
    await page.goto(BASE + '#' + ROUTE, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.waitForTimeout(1100)
    // The markers are per page load: a fresh page has none of the first page's attributes.
    const fresh = await list(page)
    const same = fresh[c.i] && fresh[c.i].label === c.label
    if (!same) { out.push({ ...c, verdict: 'moved' }); await page.close(); continue }
    const before = await page.evaluate(() => ({ url: location.hash, len: document.body.innerHTML.length, sig: document.body.innerText.slice(0, 3000) }))
    const el = page.locator(`[data-audit="${c.i}"]`)
    const count = await el.count()
    if (!count) { out.push({ ...c, verdict: 'gone' }); await page.close(); continue }
    await el.first().scrollIntoViewIfNeeded({ timeout: 2000 }).catch(() => {})
    requests = 0
    await el.first().click({ timeout: 2500, force: true }).catch(e => errors.push('click: ' + String(e).slice(0, 120)))
    await page.waitForTimeout(800)
    const after = await page.evaluate(() => ({ url: location.hash, len: document.body.innerHTML.length, sig: document.body.innerText.slice(0, 3000) }))
    const changed = after.url !== before.url || after.len !== before.len || after.sig !== before.sig
    const verdict = requests > 0 ? 'request' : changed ? 'changed' : navigated ? 'navigated' : 'INERT'
    out.push({ ...c, verdict, requests, errors: errors.slice(0, 2) })
  } catch (e) {
    out.push({ ...c, verdict: 'error', errors: [String(e).slice(0, 160)] })
  }
  await page.close()
}
await browser.close()
console.log(JSON.stringify({ route: ROUTE, total: controls.length, checked: out.length, inert: out.filter(o => o.verdict === 'INERT'), all: out }, null, 1))

