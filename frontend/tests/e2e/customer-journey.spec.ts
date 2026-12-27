import { test, expect } from "@playwright/test";

test("customer journey: browse, search, view recommendations, cart, demo checkout", async ({
  page,
}) => {
  await page.goto("http://localhost:3000");
  await expect(page.getByText("ecom-reco-sys").first()).toBeVisible();
  await expect(page.getByText("Trending now")).toBeVisible();

  // Sign in using demo shopper
  await page.goto("http://localhost:3000/auth/login");
  await page.getByPlaceholder("demo@ecomrecosys.com").fill("demo@ecomrecosys.com");
  await page.getByPlaceholder("••••••••").fill("DemoShopper!2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("http://localhost:3000/");

  // Hybrid search
  await page.goto("http://localhost:3000/search?q=headphones");
  await expect(page.getByText("QuietWave")).toBeVisible();

  // Open product detail & verify recommendations
  await page.getByText("QuietWave Pro ANC Over-Ear Headphones").first().click();
  await expect(page.getByText("Frequently bought together")).toBeVisible();
  await expect(page.getByText("Similar products")).toBeVisible();

  // Add to cart and complete demo checkout
  await page.getByRole("button", { name: /Add to cart/i }).click();
  await page.goto("http://localhost:3000/cart");
  await page.getByRole("button", { name: /Complete demo order/i }).click();
  await expect(page).toHaveURL("http://localhost:3000/orders");
  await expect(page.getByText("DEMO-").first()).toBeVisible();
});
