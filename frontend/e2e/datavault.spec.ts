import { expect, test } from "@playwright/test";

test.describe("DataVault E2E", () => {
  test("unauthenticated access redirects to login screen and forgot password renders", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Sign in to DataVault" })).toBeVisible();
    await page.getByRole("button", { name: "Forgot password?" }).click();
    await expect(page.getByRole("heading", { name: "Reset password" })).toBeVisible();
  });

  test("register, upload CSV dataset, run validation, inspect schema, toggle theme, and sign out", async ({
    page,
  }) => {
    const email = `e2e_${Date.now()}@datavault-e2e.io`;
    await page.goto("/register");
    await page.getByLabel("Full name").fill("E2E Tester");
    await page.getByLabel("Organization name").fill("E2E Workspace");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password").fill("StrongPass!2026");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page.getByRole("heading", { name: "Executive Dashboard" })).toBeVisible();

    // Toggle dark theme in AppShell header
    await page.getByLabel("Toggle color theme").click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    // Upload real synthetic CSV dataset via Upload page
    await page.getByRole("link", { name: "Upload" }).click();
    await page.getByLabel("Dataset name").fill("E2E Telemetry");
    await page.getByLabel("Dataset file input").setInputFiles({
      name: "telemetry.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("sensor_id,temperature\nS1,22.4\nS2,24.1\n"),
    });
    await page.getByRole("button", { name: "Upload dataset" }).click();

    await expect(page.getByRole("heading", { name: "E2E Telemetry" })).toBeVisible();
    await page.getByRole("button", { name: "Validate" }).click();
    await expect(page.getByText("Validation run completed.")).toBeVisible();

    await page.getByRole("tab", { name: "Schema" }).click();
    await expect(page.getByText("temperature")).toBeVisible();

    await page.getByRole("link", { name: "Datasets" }).click();
    await expect(page.getByRole("heading", { name: "Datasets" })).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in to DataVault" })).toBeVisible();
  });

  test("new registrant reaches catalog, quality, and administration routes", async ({ page }) => {
    const email = `e2e_nav_${Date.now()}@datavault-e2e.io`;
    await page.goto("/register");
    await page.getByLabel("Full name").fill("E2E Nav");
    await page.getByLabel("Organization name").fill("E2E Nav Org");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password").fill("StrongPass!2026");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page.getByRole("heading", { name: "Executive Dashboard" })).toBeVisible();
    await page.getByRole("link", { name: "Data Catalog" }).click();
    await expect(page.getByRole("heading", { name: "Data Catalog" })).toBeVisible();
    await page.getByRole("link", { name: "Data Quality" }).click();
    await expect(page.getByRole("heading", { name: "Data Quality Intelligence" })).toBeVisible();
    await page.getByRole("link", { name: "Administration" }).click();
    await expect(page.getByRole("heading", { name: "Administration & Governance" })).toBeVisible();
  });
});
