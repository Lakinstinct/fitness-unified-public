/** openGym's app, on the merged activity screens: list, import a FIT, open the sets.
 *  node scripts/og-activities.mjs http://127.0.0.1:8090 /tmp/act /tmp/strength.fit
 */
import { chromium } from "playwright";

const base = process.argv[2] ?? "http://127.0.0.1:8090";
const out = process.argv[3] ?? "/tmp/act";
const fitPath = process.argv[4];

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 430, height: 932 }, deviceScaleFactor: 2, colorScheme: "dark" });
const page = await ctx.newPage();
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));

await page.goto(base, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
await page.getByText(/sign in with password/i).first().click();
await page.waitForTimeout(600);
await page.locator('input[type="text"], input:not([type])').first().fill("lakshan");
await page.locator('input[type="password"]').first().fill("correct-horse-9");
await page.locator('input[type="password"]').first().press("Enter");
await page.waitForTimeout(3500);
const skip = page.getByText(/^skip$/i).first();
if (await skip.count()) { await skip.click().catch(() => {}); await page.waitForTimeout(1200); }

await page.goto(`${base}/#/activities`, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}-list.png`, fullPage: true });

if (fitPath) {
  await page.locator('input[type="file"]').setInputFiles(fitPath);
  await page.waitForTimeout(4000);
  await page.screenshot({ path: `${out}-imported.png`, fullPage: true });
  const row = page.locator('.lrow').first();
  if (await row.count()) {
    await row.click();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${out}-detail.png`, fullPage: true });
  }
}
console.log("url:", page.url());
console.log("errors:", errors.slice(0, 5).join(" | ") || "none");
await browser.close();
