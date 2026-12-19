import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

const SECRET = "Fabr1kam!Relay2026";
const CLIENT_SECRET = "Xy48Q~fakeFakeFake0123456789abcdEFGHijkl";

test("S-1/S-2: secrets are masked in the browser before submit and never sent", async ({ page }) => {
  const bodies: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST") bodies.push(r.postData() ?? "");
  });
  await signIn(page, "Enterprise customer");
  await expect(page.getByRole("heading", { name: "Open a New Support Case" })).toBeVisible();
  await page.getByRole("button", { name: "Fill demo case" }).click();
  await page.getByLabel("Summary / Symptom *").fill("Relay mail bouncing for the payroll mailbox");
  await page.getByLabel("Logs, Error Text, or Configuration").fill(
    `Relay: Server=relay01;User=svc;Password=${SECRET}\nsign-in log client_secret ${CLIENT_SECRET}`,
  );
  await expect(page.getByTestId("redaction-notice")).toContainText(
    "We hid a secret before it left your browser. Support never needs secrets.",
  );
  await expect(page.getByRole("link", { name: "Rotate the exposed secret" })).toBeVisible();
  await expect(page.getByLabel("Logs, Error Text, or Configuration")).not.toHaveValue(new RegExp(SECRET));
  await expect(page.getByText("HIDDEN: Connection String Secret")).toBeVisible();
  await page.getByRole("button", { name: "Submit Case Securely" }).click();
  await expect(page.getByTestId("under-review")).toBeVisible({ timeout: 15_000 });
  const sent = bodies.join("\n");
  expect(sent).toContain("REDACTED");
  expect(sent).not.toContain(SECRET);
  expect(sent).not.toContain("fakeFakeFake0123456789");
});
