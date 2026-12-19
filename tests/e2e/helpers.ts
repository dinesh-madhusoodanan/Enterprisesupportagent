import { expect, type Page } from "@playwright/test";

export async function signIn(page: Page, persona: string, org = "Fabrikam") {
  await page.goto("/");
  await page.getByLabel("Customer organization (for the customer persona)").selectOption({ label: org });
  await page.getByRole("button", { name: new RegExp(persona) }).click();
}

export async function expectNoReviewerPii(page: Page) {
  const html = await page.content();
  for (const s of ["engineer-demo", "eng-0", "reviewer_id", "edit_reason", "guardrail_flags"]) {
    expect(html).not.toContain(s);
  }
}
