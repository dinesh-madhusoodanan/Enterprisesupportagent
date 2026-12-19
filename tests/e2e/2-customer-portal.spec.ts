import { expect, test } from "@playwright/test";
import { expectNoReviewerPii, signIn } from "./helpers";

test("R-8: Under Specialist Review with expected wait and no reviewer PII", async ({ page }) => {
  await signIn(page, "Enterprise customer");
  await page.getByRole("link", { name: /Service principal sign-ins failing/ }).click();
  await expect(page.getByTestId("under-review")).toContainText("Expected wait: about 10 minutes");
  await expect(page.getByText(/Rotate it now/)).toBeVisible();
  await expectNoReviewerPii(page);
});
