// Provider-free Chromium readback of unmodified actual native execution receipts.
const { chromium, expect } = require("../apps/web/node_modules/@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
(async () => {
  const c = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [], posts = [], rows = [];
    page.on("pageerror", (e) => errors.push(e.name));
    page.on("request", (r) => {
      if (r.method() === "POST" && r.url().includes("/v1/agent-runs")) posts.push(r.url());
    });
    await page.goto(c.base + "/kb/" + c.kb_id + "?ask=agent");
    await page.getByLabel("访问令牌").fill(c.token);
    await page.getByRole("button", { name: "进入工作空间" }).click();
    await expect(page.getByLabel("用户目标")).toBeVisible({ timeout: 20000 });
    for (const record of c.runs) {
      await page.evaluate(({ kb, id }) => sessionStorage.setItem("cw-agent:" + kb, id), { kb: c.kb_id, id: record.id });
      await page.reload();
      const panel = page.getByRole("region", { name: "只读 Agent" });
      // Scoped to the rendered request bubble; a textarea can contain the same goal.
      await expect(page.locator(".question-bubble").filter({ hasText: record.goal })).toBeVisible();
      await expect(panel.getByRole("status")).toContainText(record.status);
      if (record.error_code) await expect(panel.getByRole("alert")).toContainText(record.error_code);
      if (record.final_answer) await expect(panel.locator(".answer-text")).toHaveText(record.final_answer);
      await panel.getByText("完整 Trace · " + record.id, { exact: true }).click();
      const before = await page.evaluate(async (id) => (await fetch("/v1/agent-runs/" + id)).json(), record.id);
      await panel.getByRole("button", { name: "读取持久结果", exact: true }).click();
      await page.reload();
      await expect(page.locator(".question-bubble").filter({ hasText: record.goal })).toBeVisible();
      const after = await page.evaluate(async (id) => (await fetch("/v1/agent-runs/" + id)).json(), record.id);
      if (JSON.stringify(before) !== JSON.stringify(after)) throw new Error("archived_read_changed");
      rows.push({ case: record.case, status: after.status, reload_exact: true, raw_trace_events: after.trace.length });
      if (record.case === "single" || record.case === "direct") await page.screenshot({ path: path.join(c.output, "agent-" + record.case + "-readback.png"), fullPage: true });
    }
    if (errors.length || posts.length) throw new Error("readonly_browser_violation");
    fs.writeFileSync(path.join(c.output, "browser-readonly-result.json"), JSON.stringify({ kind: "ARCHIVED_ACTUAL_NATIVE_PG_READBACKS_PROVIDER_FREE_UI", route_mocks: false, provider_calls: 0, agent_admissions: 0, page_errors: errors, rows }, null, 2));
    console.log(JSON.stringify({ workflow: "archived-native-ui-readback", cases: rows.length, provider_calls: 0 }));
  } finally { await browser.close(); }
})().catch((e) => { console.error(e.message); process.exitCode = 1; });
