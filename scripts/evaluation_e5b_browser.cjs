// Real Chromium, real loopback API and real native Function Calling. No route mocks.
const {
  chromium,
  expect,
} = require("../apps/web/node_modules/@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
(async () => {
  const c = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1000 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.name));
    await page.goto(c.base + "/kb/" + c.kb_id + "?ask=agent");
    await page.getByLabel("访问令牌").fill(c.token);
    await page.getByRole("button", { name: "进入工作空间" }).click();
    await expect(page.getByLabel("用户目标")).toBeVisible({ timeout: 20000 });
    await page.getByLabel("用户目标").fill(c.goal);
    const sent = page.waitForResponse(
      (r) =>
        r.url().endsWith("/v1/agent-runs") && r.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "运行只读 Agent", exact: true })
      .click();
    const response = await sent;
    if (response.status() !== 202) throw new Error("agent_admission_failed");
    const admitted = await response.json();
    fs.writeFileSync(
      path.join(c.output, "browser-admission.json"),
      JSON.stringify({ run_id: admitted.id }),
    );
    await expect(
      page.getByRole("button", { name: "新任务", exact: true }),
    ).toBeVisible({ timeout: 115000 });
    await page
      .getByText("完整 Trace · " + admitted.id, { exact: true })
      .click();
    const result = await page.evaluate(async (id) => {
      const r = await fetch("/v1/agent-runs/" + id);
      return r.json();
    }, admitted.id);
    const toolResults = result.trace.filter((e) => e.kind === "tool_result");
    await expect(page.getByText(c.goal, { exact: true })).toBeVisible();
    await page.reload();
    await expect(
      page.getByRole("button", { name: "读取持久结果", exact: true }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "读取持久结果", exact: true })
      .click();
    const reloaded = await page.evaluate(
      async (id) => (await fetch("/v1/agent-runs/" + id)).json(),
      admitted.id,
    );
    if (JSON.stringify(reloaded) !== JSON.stringify(result))
      throw new Error("durable_read_changed");
    if (errors.length) throw new Error("browser_runtime_error");
    await page.screenshot({
      path: path.join(c.output, "agent-browser.png"),
      fullPage: true,
    });
    fs.writeFileSync(
      path.join(c.output, "browser-result.json"),
      JSON.stringify(
        {
          run_id: admitted.id,
          status: result.status,
          tool_results: toolResults.length,
          real_tool_successes: toolResults.filter(
            (e) => e.result.status === "OK",
          ).length,
          reload_exact: true,
          authenticated: true,
          route_mocks: false,
          page_errors: errors,
        },
        null,
        2,
      ),
    );
    console.log(
      JSON.stringify({
        workflow: "agent-ui-native",
        status: result.status,
        tool_results: toolResults.length,
        reload_exact: true,
      }),
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
