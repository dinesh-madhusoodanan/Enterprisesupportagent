import { defineConfig, devices } from "@playwright/test";

/**
 * E2E persona scenarios (S-1..S-8). Starts a freshly seeded API (SQLite, offline LLM provider) and the
 * production Next.js build. Specs share one seeded database and run in file order on one worker.
 * Set PW_CHROMIUM_PATH to use a preinstalled Chromium instead of `playwright install`.
 */
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    trace: "off",
    ...devices["Desktop Chrome"],
    launchOptions: process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {},
  },
  webServer: [
    {
      command:
        "cd backend && rm -f e2e.db && DATABASE_URL=sqlite:///./e2e.db uv run python -m app.seed --reset && " +
        "DATABASE_URL=sqlite:///./e2e.db uv run uvicorn app.main:app --port 8000",
      url: "http://localhost:8000/api/health",
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: "pnpm --filter frontend build && pnpm --filter frontend start",
      url: "http://localhost:3000",
      reuseExistingServer: false,
      timeout: 300_000,
    },
  ],
});
