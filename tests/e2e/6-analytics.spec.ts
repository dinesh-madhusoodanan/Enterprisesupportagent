import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("R-12: analytics shows rolling accuracy, cohorts, alerts and Grafana link", async ({ page }) => {
  await signIn(page, "Support Team Lead");
  await expect(page.getByRole("heading", { name: "Quality analytics" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Key metrics" })).toContainText("Rolling accuracy");
  const cohorts = page.getByRole("region", { name: "Cohort comparison" });
  for (const c of ["Cohort A", "Cohort B", "Cohort C"]) await expect(cohorts).toContainText(c);
  await expect(page.getByRole("region", { name: "Key metrics" })).toContainText("Guardrail leaks");
  await expect(page.getByRole("region", { name: "Alert rules" })).toContainText("Sev-A hand-off > 5 min");
  await expect(page.getByRole("link", { name: /Open Grafana dashboard/ })).toHaveAttribute("href", /3001/);
});
