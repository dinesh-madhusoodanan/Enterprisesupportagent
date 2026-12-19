import { expect, test } from "@playwright/test";
import { expectNoReviewerPii, signIn } from "./helpers";

test("S-3 then S-1: blocked step, grounded swap, approve, customer closes in Turn 1", async ({ page }) => {
  await signIn(page, "Support Engineer");
  await expect(page.getByTestId("gate-banner")).toContainText(
    "HITL GATE ACTIVE: Human approval required on every response — Rolling accuracy: 88.4% over 146 reviews (Lock: 95% over 200)",
  );
  await page.getByRole("link", { name: /Finance mail to customers bouncing/ }).click();
  for (const h of ["1 • Acknowledgment", "2 • Assessment", "3 • Recommended steps", "4 • Verification and next"]) {
    await expect(page.getByRole("heading", { name: h })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: /4-Part Customer Draft \(Turn 1\)/ })).toBeVisible();
  await expect(page.getByText(/Rubric PASS/).first()).toBeVisible();
  await expect(page.getByText(/Approve & Send is disabled until/)).toBeVisible();
  const blocked = page.getByTestId("blocked-step");
  await expect(blocked).toContainText("BypassIPReputation");
  const approve = page.getByRole("button", { name: "Approve & Send" });
  await expect(approve).toBeDisabled();
  await blocked.getByRole("button", { name: "Use suggested step" }).click();
  await expect(page.getByTestId("blocked-step")).toHaveCount(0);
  await expect(page.getByLabel(/Edit reason/)).toHaveValue(/grounded alternative/);
  await expect(approve).toBeEnabled();
  await approve.click();
  await expect(page).toHaveURL(/console\/queue/);

  await signIn(page, "Enterprise customer");
  await page.getByRole("link", { name: /Finance mail to customers bouncing/ }).click();
  for (const h of ["1. Acknowledgment", "2. Assessment", "3. Recommended steps", "4. Verification and next"]) {
    await expect(page.getByRole("heading", { name: h, exact: true })).toBeVisible();
  }
  await expect(page.getByText("If it still fails, gather these before replying")).toBeVisible();
  await expect(page.getByText(/Reviewed by a Microsoft Support Specialist \(Turn 1\)/)).toBeVisible();
  await expect(page.getByText("Did these steps resolve your issue?")).toBeVisible();
  await expect(page.getByText("BypassIPReputation")).toHaveCount(0);
  await expectNoReviewerPii(page);
  await page.getByRole("button", { name: "This fixed it, close case" }).click();
  await expect(page.getByText("This case is resolved")).toBeVisible();
});
