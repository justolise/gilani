import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const playwrightModule = process.env.PLAYWRIGHT_MODULE;
if (!playwrightModule) {
  throw new Error("Set PLAYWRIGHT_MODULE to the installed Playwright ESM entry point.");
}

const { chromium } = await import(pathToFileURL(playwrightModule).href);
const webUrl = (process.env.E2E_WEB_URL || "http://127.0.0.1:4173").replace(/\/$/, "");
const siteUrl = (process.env.E2E_SITE_URL || "http://127.0.0.1:4321").replace(/\/$/, "");
const browser = await chromium.launch({ headless: true });
const failures = [];

async function checkNoHorizontalOverflow(page, label) {
  const hasOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1,
  );
  assert.equal(hasOverflow, false, `Horizontal overflow detected on ${label}`);
}

try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));

  await page.goto(`${webUrl}/login`, { waitUntil: "domcontentloaded" });
  await page.locator("body").waitFor({ state: "visible" });
  await checkNoHorizontalOverflow(page, "web login (desktop)");
  await page.setViewportSize({ width: 390, height: 844 });
  await checkNoHorizontalOverflow(page, "web login (mobile)");
  assert.deepEqual(pageErrors, [], "Web login emitted uncaught browser errors.");
  console.log("PASS: web login renders at desktop and mobile widths.");

  await page.goto(`${webUrl}/app`, { waitUntil: "domcontentloaded" });
  await page.waitForURL(/\/login(?:[/?#]|$)/, { timeout: 15000 });
  await page.locator("form").first().waitFor({ state: "visible" });
  console.log("PASS: unauthenticated app route redirects to login.");

  for (const path of [
    "/",
    "/pricing/",
    "/contact/",
    "/privacy/",
    "/terms/",
    "/legal/data-rights/",
  ]) {
    await page.setViewportSize({ width: 1440, height: 900 });
    const response = await page.goto(`${siteUrl}${path}`, { waitUntil: "domcontentloaded" });
    assert.ok(response && response.ok(), `Public page ${path} returned a non-success response.`);
    await page.locator("main").first().waitFor({ state: "visible" });
    await checkNoHorizontalOverflow(page, `public site ${path} (desktop)`);

    await page.setViewportSize({ width: 390, height: 844 });
    await checkNoHorizontalOverflow(page, `public site ${path} (mobile)`);
    console.log(`PASS: public page ${path} renders without horizontal overflow.`);
  }

  assert.deepEqual(pageErrors, [], "Browser emitted uncaught page errors.");
  console.log("PASS: browser smoke and responsive checks completed.");
} catch (error) {
  failures.push(error);
} finally {
  await browser.close();
}

if (failures.length) {
  throw failures[0];
}
