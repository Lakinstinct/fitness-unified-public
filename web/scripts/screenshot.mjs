/** Screenshot the built SPA against a live API.
 *
 * Used to check the interface visually before shipping it. Not part of the app.
 *
 *   node scripts/screenshot.mjs http://127.0.0.1:8090 /tmp/shots
 */

import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const apiBase = process.argv[2] ?? "http://127.0.0.1:8090";
const outDir = process.argv[3] ?? "/tmp/shots";
const page_url = process.argv[4] ?? "http://127.0.0.1:4173";
const activityId = process.argv[5] ?? "";

mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 430, height: 932 },
  deviceScaleFactor: 2,
  colorScheme: "dark",
});
const page = await context.newPage();
page.on("console", (message) => {
  if (message.type() === "error") console.error("console:", message.text());
});

await page.goto(page_url, { waitUntil: "networkidle" });
await page.evaluate((base) => localStorage.setItem("fu_api_base", base), apiBase);
await page.reload({ waitUntil: "networkidle" });

await page.screenshot({ path: `${outDir}/01-signin.png` });

await page.fill("#username", "lakshan");
await page.fill("#password", "correct-horse-9");
await page.click('button[type="submit"]');
await page.waitForSelector(".tabbar", { timeout: 10000 });
await page.waitForTimeout(600);
await page.screenshot({ path: `${outDir}/02-today.png`, fullPage: true });

// If today has a plan, start it and log one set, so the logging screen is checked too.
const start = page.getByRole("button", { name: "Start", exact: true });
if (await start.count()) {
  await start.first().click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${outDir}/02b-workout.png`, fullPage: true });
  const kg = page.locator('.setgrid input[placeholder="kg"]').first();
  const reps = page.locator('.setgrid input[placeholder="reps"]').first();
  if (await kg.count()) {
    await kg.fill("60");
    await reps.fill("10");
    await page.locator(".setgrid button").first().click();
    await page.waitForTimeout(700);
    await page.screenshot({ path: `${outDir}/02c-logged.png`, fullPage: true });
  }
}

await page.click('button.tab:nth-child(2)');
await page.waitForTimeout(800);
await page.screenshot({ path: `${outDir}/03-activities.png`, fullPage: true });

if (activityId) {
  await page.goto(`${page_url}/#/activity/${activityId}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${outDir}/04-activity.png`, fullPage: true });
}

await page.click('button.tab:nth-child(3)');
await page.waitForTimeout(500);
await page.screenshot({ path: `${outDir}/05-settings.png`, fullPage: true });

await browser.close();
console.log("screenshots written to", outDir);
