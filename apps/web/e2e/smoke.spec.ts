import { expect, test } from "@playwright/test";

const SITE_URL = process.env.E2E_SITE_URL || "http://localhost:4321";

test.describe("Public Site & Web App Smoke + Responsive Checks", () => {
  test("web login page renders without horizontal overflow or console errors", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/login");
    await expect(page.locator("body")).toBeVisible();

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow).toBe(false);
    expect(errors).toEqual([]);
  });

  test("unauthenticated /app redirects to /login cleanly", async ({ page }) => {
    await page.goto("/app");
    await page.waitForURL(/\/login/);
    await expect(page.locator("form")).toBeVisible();
  });

  test("public site home, pricing, and contact pages render cleanly", async ({ page }) => {
    for (const path of ["/", "/pricing", "/contact", "/privacy", "/terms", "/data-rights"]) {
      await page.goto(`${SITE_URL}${path}`);
      await expect(page.locator("main")).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1,
      );
      expect(overflow, `Horizontal overflow detected on ${path}`).toBe(false);
    }
  });
});
