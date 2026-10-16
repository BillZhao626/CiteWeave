// Real persisted outputs only: no routes are mocked, no new model runs admitted.
const { chromium, expect } = require("../apps/web/node_modules/@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
(async () => {
  const c = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [], posts = [], results = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("request", r => { if (r.method() === "POST" && /\/turns$|\/v1\/agent-runs$/.test(r.url())) posts.push(r.url()); });
  try {
    await page.goto(c.base + "/kb/" + c.kb_id);
    await page.getByLabel("访问令牌", { exact: true }).fill(c.token);
    await page.getByRole("button", { name: "进入工作空间" }).click();
    for (const record of c.rag) {
      await page.evaluate(({ kb, r }) => sessionStorage.setItem("citeweave.conversation.v1:" + kb,
        JSON.stringify({ revision: 1, conversationId: r.conversation, runIds: r.runs, versions: r.versions })), { kb: c.kb_id, r: record });
      await page.reload();
      await expect(page.locator(".conversation-turn")).toHaveCount(1, { timeout: 20000 });
      await expect(page.getByRole("navigation", { name: "选择会话轮次" }).getByRole("button")).toHaveCount(record.runs.length);
      const turn = page.locator(".conversation-turn").last();
      if (record.accepted) await expect(turn).toContainText(record.text);
      let pdf = false;
      const citations = turn.getByRole("button", { name: /^查看引用 E/ });
      if (await citations.count()) {
        await citations.first().click();
        await expect(page.locator(".pdf-page")).toBeVisible({ timeout: 20000 });
        await expect(page.locator(".evidence-highlight").first()).toBeVisible();
        pdf = true;
      }
      await page.screenshot({ path: path.join(c.output, "rag-" + record.case + ".png"), fullPage: true });
      results.push({ case: record.case, status: record.status, actual_text_exact: record.accepted, pdf_rendered: pdf, turns: record.runs.length });
    }
    if (errors.length || posts.length) throw new Error("real_readonly_ui_violation");
    fs.writeFileSync(path.join(c.output, "rag-browser-result.json"), JSON.stringify({ route_mocks: false, new_provider_calls: 0, errors, posts, results }, null, 2));
    console.log(JSON.stringify({ actual_owned_pg_rag_readbacks: results.length }));
  } finally { await browser.close(); }
})().catch(e => { console.error(e.message); process.exitCode = 1; });
