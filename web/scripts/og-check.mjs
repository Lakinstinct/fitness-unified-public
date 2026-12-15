/** Boot openGym's own front end against the merged backend and screenshot it.
 *  node scripts/og-check.mjs http://127.0.0.1:8090 /tmp/og [user] [password]
 */
import { chromium } from "playwright";

const base = process.argv[2] ?? "http://127.0.0.1:8090";
const out = process.argv[3] ?? "/tmp/og";
const user = process.argv[4] ?? "lakshan";
const pass = process.argv[5] ?? "correct-horse-9";

const browser = await chromium.launch();
const ctx = await browser.newContext({
  viewport: { width: 430, height: 932 },
  deviceScaleFactor: 2,
  colorScheme: "dark",
});
const page = await ctx.newPage();
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));

await page.goto(base, { waitUntil: "networkidle" });
await page.waitForTimeout(2000);
await page.screenshot({ path: `${out}-login.png`, fullPage: true });

await page.getByText(/sign in with password/i).first().click();
await page.waitForTimeout(800);
const name = page.locator('input[type="text"], input:not([type])').first();
const pw = page.locator('input[type="password"]').first();
await name.fill(user);
await pw.fill(pass);
await page.screenshot({ path: `${out}-password.png`, fullPage: true });
// The sheet's control is not always a <button>; Enter is the reliable submit.
await pw.press("Enter");
try {
  const submit = page.locator('button:has-text("Sign in"), [role="button"]:has-text("Sign in")').last();
  if (await submit.count()) await submit.click({ timeout: 3000 });
} catch {
  /* Enter already submitted */
}
await page.waitForTimeout(4000);
// The first-run sheet writes the profile's first state; dismissing it exercises
// the PUT /api/data path end to end.
const skip = page.getByText(/^skip$/i).first();
if (await skip.count()) { await skip.click(); await page.waitForTimeout(2500); }
await page.screenshot({ path: `${out}-home.png`, fullPage: true });
console.log("url:", page.url());
console.log("errors:", errors.slice(0, 6).join(" | ") || "none");
await browser.close();
