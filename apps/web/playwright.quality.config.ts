import { defineConfig } from "@playwright/test";

if (!process.env.CW_QUALITY_BROWSER_URL)
  throw new Error("An explicitly started owned quality workspace is required");

export default defineConfig({
  testDir: "./e2e",
  testMatch: "quality-workspace.pw.ts",
  workers: 1,
  retries: 0,
  timeout: 60000,
  reporter: "list",
  outputDir: process.env.CW_QUALITY_BROWSER_OUTPUT,
  use: {
    baseURL: process.env.CW_QUALITY_BROWSER_URL,
    browserName: "chromium",
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
  },
});
