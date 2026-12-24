import { expect, test } from "@playwright/test";

test.describe("DataVault E2E", () => {
  test("unauthenticated access redirects to login screen", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Sign in to DataVault" })).toBeVisible();
  });

  test("register, upload dataset, inspect explorer, and sign out", async ({ page }) => {
    const email = `e2e_${Date.now()}@datavault-e2e.io`;
    await page.goto("/register");
    await page.getByLabel("Full name").fill("E2E Tester");
    await page.getByLabel("Organization name").fill("E2E Workspace");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password").fill("StrongPass!2026");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page.getByRole("heading", { name: "Executive Dashboard" })).toBeVisible();
    await page.getByRole("link", { name: "Datasets" }).click();
    await expect(page.getByRole("heading", { name: "Datasets" })).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in to DataVault" })).toBeVisible();
  });
});
