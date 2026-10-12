import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("authenticate → actual E2 → metrics → trace → evidence → review → versions → Agent controls → reload", async ({
  page,
}, info) => {
  const errors: string[] = [];
  const writes: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (request.method() === "POST" && !request.url().endsWith("/auth/session"))
      writes.push(request.url());
  });
  expect((await page.request.get("/v1/evaluation-workspace")).status()).toBe(
    401,
  );
  expect(
    (
      await page.request.get("/v1/evaluation-workspace", {
        headers: { Authorization: "Bearer synthetic-invalid-audit-token" },
      })
    ).status(),
  ).toBe(401);
  await page.goto("/evaluation-workspace");
  await page
    .getByLabel("访问令牌", { exact: true })
    .fill("synthetic-e3-browser-token-not-a-secret");
  await page.getByRole("button", { name: "进入工作空间" }).click();
  await expect(
    page.getByRole("heading", { name: "Evaluation Workspace", exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("真实执行状态")).toContainText("68");
  await expect(page.getByLabel("真实执行状态")).toContainText("66");
  const detail = page.getByRole("article", { name: "任务详情" });
  await expect(detail).toContainText("physical_citation_validity@2");
  await expect(detail).toContainText("context_support@2");
  await expect(detail).toContainText("MISSING");
  const physical = detail
    .getByRole("row")
    .filter({ hasText: "physical_citation_validity@2" });
  await physical.getByText("计算口径", { exact: true }).click();
  await expect(physical).toContainText("all citations in the accepted answer");
  await page.getByRole("tab", { name: "Trace / 失败" }).click();
  await expect(detail).toContainText("RRF_CUTOFF");
  await expect(detail).toContainText("rrf_pool");
  await page.getByRole("tab", { name: "Evidence", exact: true }).click();
  await expect(detail).toContainText("DocumentVersion");
  await detail.locator("summary").first().click();
  await expect(detail.locator("details[open]")).toContainText(
    "DocumentVersion",
  );
  await page.getByRole("tab", { name: "Human Review" }).click();
  await expect(detail).toContainText("PROVISIONAL");
  await page.getByRole("tab", { name: "版本身份" }).click();
  await expect(detail).toContainText("ScoreRevision");
  await page.getByText("changed-rubric · 0 可测配对", { exact: true }).click();
  await expect(page.getByText(/Rubric \/ Metric 变化/)).toBeVisible();
  await page.getByText("same-version · 1 可测配对", { exact: true }).click();
  await expect(page.getByText(/相同 E2 执行，无系统优化/)).toBeVisible();
  const projection = await (
    await page.request.get("/v1/evaluation-workspace", {
      headers: {
        Authorization: "Bearer synthetic-e3-browser-token-not-a-secret",
      },
    })
  ).json();
  await page
    .getByText(`候选盲审待办（${projection.calibration.blind_queue.length}）`, {
      exact: true,
    })
    .click();
  await page
    .getByRole("button", { name: "e2-cloud-counts", exact: true })
    .click();
  await expect(detail).toContainText("NOT_RUN");
  await expect(detail).toContainText("只能进行 Gold 审核");
  await page.getByLabel("执行状态", { exact: true }).selectOption("UNKNOWN");
  await page
    .getByRole("button", { name: /^e2-normative-must-followup UNKNOWN/ })
    .click();
  await page.getByRole("tab", { name: "Trace / 失败" }).click();
  await expect(detail).toContainText("KNOWN_RESULT_NOT_ACCEPTED");
  await page.getByLabel("执行状态", { exact: true }).selectOption("ALL");
  await page.getByLabel("任务形态").selectOption("AGENT");
  await page.getByLabel("任务搜索").fill("permission");
  await page.getByRole("button", { name: /agent-permission/ }).click();
  await expect(detail).toContainText("SYNTHETIC_AGENT_ENGINEERING");
  await expect(detail).toContainText("authorization@2");
  await page.screenshot({
    path: info.outputPath("workspace-agent.png"),
    fullPage: true,
  });
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Evaluation Workspace", exact: true }),
  ).toBeVisible();
  await expect(detail).toContainText("e2-normative-must");
  await page.screenshot({
    path: info.outputPath("workspace-rag.png"),
    fullPage: true,
  });
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
});

test("E5 preserves all twelve rows, exact context, necessary aspects and uncalibrated Judge", async ({
  page,
}, info) => {
  test.skip(!process.env.CW_E5_BROWSER, "E5 projection opt-in");
  const errors: string[] = [];
  const writes: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (request.method() === "POST" && !request.url().endsWith("/auth/session"))
      writes.push(request.url());
  });
  await page.goto("/evaluation-workspace");
  await page
    .getByLabel("访问令牌", { exact: true })
    .fill("synthetic-e3-browser-token-not-a-secret");
  await page.getByRole("button", { name: "进入工作空间" }).click();
  const response = await (
    await page.request.get("/v1/evaluation-workspace", {
      headers: {
        Authorization: "Bearer synthetic-e3-browser-token-not-a-secret",
      },
    })
  ).json();
  const rows = response.tasks.filter((t: { id: string }) =>
    t.id.startsWith("e5-"),
  );
  expect(rows).toHaveLength(12);
  expect(
    rows.filter(
      (t: { execution_status: string }) => t.execution_status === "ACCEPTED",
    ),
  ).toHaveLength(10);
  expect(response.calibration.f1).toBeNull();
  await expect(
    page.getByRole("article", { name: "e5-dev-20261011-after", exact: true }),
  ).toContainText("合计上限 5");
  await page
    .getByLabel("实验", { exact: true })
    .selectOption("e5-dev-20261011-after");
  await page.getByLabel("任务搜索").fill("e5-after-e2-normative-must-followup");
  await page
    .getByRole("button", {
      name: /^e5-after-e2-normative-must-followup UNKNOWN/,
    })
    .click();
  const detail = page.getByRole("article", { name: "任务详情" });
  await page.getByRole("tab", { name: "Development 诊断" }).click();
  await expect(detail).toContainText("topic_relation_conflict");
  await page.getByLabel("任务搜索").fill("e5-after-e2-normative-must");
  await page
    .getByRole("button", { name: /^e5-after-e2-normative-must ACCEPTED/ })
    .click();
  await page.getByRole("tab", { name: "Human Review" }).click();
  await expect(detail).toContainText(
    "absolute requirement of the specification",
  );
  await expect(detail).toContainText("Necessary Aspects");
  await expect(detail).toContainText("DocumentVersion");
  await page.getByRole("tab", { name: "Development 诊断" }).click();
  await expect(detail).toContainText("UNCALIBRATED");
  await expect(detail).toContainText("确定性格式探针");
  const actual = rows.find(
    (t: { id: string }) => t.id === "e5-after-e2-normative-must",
  );
  const pending = page.waitForEvent("download");
  await detail
    .getByRole("button", { name: "下载绑定的空白 Human 表", exact: true })
    .click();
  const download = await pending;
  const path = info.outputPath("e5-owner-development-form.json");
  await download.saveAs(path);
  const form = JSON.parse(await readFile(path, "utf8"));
  expect(form.grade.plan_sha256).toBe(actual.answer_review.plan.sha256);
  expect(form.independent_blind).toBe(false);
  await page.screenshot({
    path: info.outputPath("workspace-e5.png"),
    fullPage: true,
  });
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
});

test("E4BC expert scope, actual answer proposal and bound downloads", async ({
  page,
}, info) => {
  test.skip(!process.env.CW_E4BC_BROWSER, "E4BC projection opt-in");
  await page.goto("/evaluation-workspace");
  await page
    .getByLabel("访问令牌", { exact: true })
    .fill("synthetic-e3-browser-token-not-a-secret");
  await page.getByRole("button", { name: "进入工作空间" }).click();
  const campaign = page.getByRole("article", {
    name: "E4BC Development Pilot",
  });
  await expect(campaign).toContainText("Development Diagnostic");
  await expect(campaign).toContainText("合计上限 20");
  await expect(page.getByLabel("真实 E2 运行状态")).toContainText("68");
  const detail = page.getByRole("article", { name: "任务详情" });
  await page.getByRole("tab", { name: "Expert / Gold" }).click();
  await expect(detail).toContainText("HUMAN_ATTESTATION_PENDING");
  await page.getByLabel("任务搜索").fill("e2-cloud-counts");
  await page.getByRole("button", { name: /^e2-cloud-counts / }).click();
  await page.getByRole("tab", { name: "Expert / Gold" }).click();
  await expect(detail).toContainText("Names of all twelve items");
  await expect(detail).toContainText(
    "Expert1 requires item names; Expert2 requires category correspondence",
  );
  await page.getByLabel("任务搜索").fill("e2-normative-must");
  await page
    .getByRole("button", { name: /^e2-normative-must ACCEPTED/ })
    .click();
  await page.getByRole("tab", { name: "Human Review" }).click();
  await expect(detail).toContainText("AI_PROPOSAL_AWAITING_HUMAN");
  await expect(detail).toContainText("Claims 不作为独立答案样本");
  if (process.env.CW_E4BC_ACTUAL_BROWSER) {
    await page.getByLabel("任务搜索").fill("e4bc-e2-normative-must");
    await page
      .getByRole("button", { name: /^e4bc-e2-normative-must ACCEPTED/ })
      .click();
    await page.getByRole("tab", { name: "Human Review" }).click();
    await expect(detail).toContainText("MUST, REQUIRED 和 SHALL");
    await expect(detail).toContainText("AI_PROPOSAL_AWAITING_HUMAN");
    await page.getByRole("tab", { name: "Evidence", exact: true }).click();
    await expect(detail).toContainText("rfc2119");
    await page.getByRole("tab", { name: "版本身份" }).click();
    await expect(detail).toContainText("e4bc-bind1");
  }
  for (const [label, filename] of [
    ["导出当前评测报告", "evaluation-report.json"],
    ["导出审核队列", "review-queue.json"],
  ]) {
    const pending = page.waitForEvent("download");
    await page.getByRole("button", { name: label }).click();
    const download = await pending;
    expect(download.suggestedFilename()).toBe(filename);
    await download.saveAs(info.outputPath(filename));
  }
  const response = await (
    await page.request.get("/v1/evaluation-workspace", {
      headers: {
        Authorization: "Bearer synthetic-e3-browser-token-not-a-secret",
      },
    })
  ).json();
  expect(response.calibration.human_gold).toBe(0);
  expect(response.calibration.human_assessments).toBe(0);
  expect(response.calibration.judge_calls).toBe(
    process.env.CW_E5_BROWSER ? 8 : process.env.CW_RECOVERY_BROWSER ? 2 : 0,
  );
  expect(JSON.stringify(response)).not.toContain("custody_path");
  expect(JSON.stringify(response)).not.toContain("test-admin.json");
  await page.reload();
  await expect(campaign).toBeVisible();
  await page.screenshot({
    path: info.outputPath("workspace-e4bc.png"),
    fullPage: true,
  });
});

test("Development experiments retain failed control and expose bound uncalibrated evidence", async ({
  page,
}, info) => {
  test.skip(
    !process.env.CW_RECOVERY_BROWSER,
    "Actual Recovery projection opt-in",
  );
  const errors: string[] = [];
  const writes: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (request.method() === "POST" && !request.url().endsWith("/auth/session"))
      writes.push(request.url());
  });
  await page.goto("/evaluation-workspace");
  await page
    .getByLabel("访问令牌", { exact: true })
    .fill("synthetic-e3-browser-token-not-a-secret");
  await page.getByRole("button", { name: "进入工作空间" }).click();
  const response = await (
    await page.request.get("/v1/evaluation-workspace", {
      headers: {
        Authorization: "Bearer synthetic-e3-browser-token-not-a-secret",
      },
    })
  ).json();
  expect(response.real_planned).toBe(68);
  expect(response.real_statuses.NOT_RUN).toBe(66);
  expect(response.calibration.human_gold).toBe(0);
  expect(response.calibration.human_assessments).toBe(0);
  expect(response.calibration.judge_calls).toBe(
    process.env.CW_E5_BROWSER ? 8 : 2,
  );
  expect(response.calibration.precision).toBeNull();
  expect(response.calibration.recall).toBeNull();
  expect(response.calibration.f1).toBeNull();
  const recovery = response.campaigns.find(
    (row: { id: string }) => row.id === "development-recovery-20261010",
  );
  expect(recovery.planned).toBe(10);
  expect(
    recovery.accepted +
      recovery.failed +
      recovery.unknown +
      recovery.not_run +
      recovery.skipped_by_dependency,
  ).toBe(10);
  await expect(
    page.getByRole("article", { name: recovery.id, exact: true }),
  ).toContainText("SKIPPED_BY_DEPENDENCY");
  await expect(
    page.getByRole("article", { name: "E4BC Development Pilot", exact: true }),
  ).toContainText("计划 9");
  await page.getByLabel("实验", { exact: true }).selectOption(recovery.id);
  await page.getByLabel("任务搜索").fill("dev-context-budget-rejection");
  await page
    .getByRole("button", {
      name: /^recovery-dev-context-budget-rejection FAILED/,
    })
    .click();
  const detail = page.getByRole("article", { name: "任务详情" });
  await page.getByRole("tab", { name: "Development 诊断" }).click();
  await expect(detail).toContainText("conversation_context_overflow");
  await expect(detail).toContainText("1024");
  const actual = response.tasks.find(
    (row: { id: string; development?: { judge?: unknown } }) =>
      row.id.startsWith("recovery-") && row.development?.judge,
  );
  expect(actual).toBeTruthy();
  expect(actual.answer_review.plan.sha256).not.toBe(
    actual.development.judge.plan.sha256,
  );
  expect(
    actual.scores.find(
      (s: { metric_id: string }) => s.metric_id === "context_support",
    ).status,
  ).toBe("MISSING");
  await page.getByLabel("任务搜索").fill(actual.id);
  await page
    .getByRole("button", { name: new RegExp(`^${actual.id} ACCEPTED`) })
    .click();
  await page.getByRole("tab", { name: "Development 诊断" }).click();
  await expect(detail).toContainText("UNCALIBRATED");
  await expect(detail).toContainText("AI_PROVISIONAL_REVIEW");
  await expect(detail).toContainText(actual.development.source_commit);
  await expect(detail).toContainText(actual.development.judge.plan.sha256);
  await expect(detail).toContainText("F1 NOT_MEASURED");
  for (const [button, sha] of [
    ["下载绑定的空白 Human 表", actual.answer_review.plan.sha256],
    ["下载 Judge 同计划空白 Human 表", actual.development.judge.plan.sha256],
  ]) {
    const pending = page.waitForEvent("download");
    await detail.getByRole("button", { name: button, exact: true }).click();
    const download = await pending;
    const path = info.outputPath(download.suggestedFilename());
    await download.saveAs(path);
    const form = JSON.parse(await readFile(path, "utf8"));
    expect(form.grade.plan_sha256).toBe(sha);
  }
  await page.screenshot({
    path: info.outputPath("workspace-development-judge.png"),
    fullPage: true,
  });
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
});
