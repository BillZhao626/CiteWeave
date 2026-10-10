import { defineConfig } from "@playwright/test";
if (!process.env.CW_E3_BROWSER_URL)
  throw new Error("Run through the isolated E3 pytest harness");
export default defineConfig({
  testDir: "./e2e",
  testMatch: "evaluation.pw.ts",
  workers: 1,
  retries: 0,
  timeout: 45000,
  reporter: "list",
  outputDir: process.env.CW_E3_BROWSER_OUTPUT,
  use: {
    baseURL: process.env.CW_E3_BROWSER_URL,
    browserName: "chromium",
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
  },
});
