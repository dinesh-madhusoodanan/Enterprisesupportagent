import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("S-7/S-8: replay keeps autonomy locked, runbook fixes the Intune hotspot", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, "Forward Deployed Engineer");
  await page.getByRole("link", { name: "Contoso" }).click();
  const gate = page.getByTestId("accuracy-gate");
  await expect(gate).toContainText("91.0%");
  await expect(page.getByRole("button", { name: "Request Autonomy Step-Up" })).toBeDisabled();
  await expect(page.getByText(/Hotspot 40%/)).toBeVisible();
  await expect(page.getByText("Edit Hotspot Detected: Intune (4 in 10 drafts edited)")).toBeVisible();
  await expect(page.getByText(/is 4 pts below the 95% global accuracy lock/)).toBeVisible();
  await expect(page.getByText("Autonomy: 100% HITL Locked")).toBeVisible();

  await page.getByLabel("Forbidden pattern (regular expression)").fill("dsregcmd");
  await page.getByRole("button", { name: "Test Policy Against Replay Set" }).click();
  await expect(page.getByText(/Policy would flag \d+ of 200 replayed drafts/)).toBeVisible({ timeout: 60_000 });

  await page.getByRole("button", { name: "Load sample: proxy bypass runbook" }).click();
  await page.getByRole("button", { name: "Index runbook" }).click();
  await expect(page.getByText(/Indexed as v/)).toBeVisible();
  await page.getByRole("button", { name: "Run 200-Ticket Replay" }).click();
  await expect(page.getByText(/Replay complete/)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Hotspot 40%/)).toHaveCount(0);
});
