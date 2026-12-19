import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("S-4/S-5: Sev-A reclassification, one-click escalation, 37-ticket blast radius, statement", async ({ page }) => {
  await signIn(page, "Support Engineer");
  await page.getByRole("link", { name: /Sign-in failures across EU offices/ }).click();
  await expect(page.getByText(/Reclassified SevB → Sev A/)).toBeVisible();
  await expect(page.getByTestId("findings-summary")).toContainText("Standard troubleshooting skipped");
  await page.getByRole("button", { name: "Escalate to ICM" }).first().click();
  await expect(page).toHaveURL(/incident\//);
  const radius = page.getByRole("region", { name: "Blast radius" });
  await expect(radius).toContainText("37");
  await expect(radius).toContainText("12");
  await expect(radius).toContainText("West Europe");
  await expect(radius).toContainText("AADSTS50058");
  await expect(page.getByText(/within 5 min SLO/)).toBeVisible();
  await expect(page.getByText(/DEP-48213/)).toBeVisible();
  // The ICM owner approves the unified statement.
  const incidentUrl = page.url();
  await signIn(page, "Engineering ICM Owner");
  await page.goto(incidentUrl);
  const approve = page.getByRole("button", { name: "Approve Statement" });
  await expect(approve).toBeDisabled();
  await page.getByRole("button", { name: "Run brand check" }).click();
  await expect(page.getByText("Brand check PASS")).toBeVisible();
  await approve.click();
  await expect(page.getByText(/Statement approved and added to \d+ pending drafts/)).toBeVisible();
});

test("S-6: mark a false escalation and return it to support", async ({ page }) => {
  await signIn(page, "Engineering ICM Owner");
  await page.getByRole("link", { name: /AADSTS53003/ }).click();
  await page.getByLabel("Contradicting evidence (required)").fill(
    "Single tenant Conditional Access misconfiguration (AADSTS53003), not a service incident.",
  );
  await page.getByRole("button", { name: /Mark false escalation/ }).click();
  await expect(page.getByText("Tickets returned to the support queue")).toBeVisible();
});
