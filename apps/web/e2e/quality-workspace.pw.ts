import { expect, test } from "@playwright/test";
import type { components } from "../src/generated/api";

type Workspace = components["schemas"]["WorkspaceSnapshot"];
type Detail = components["schemas"]["QualityTaskDetail"];

test("saved quality42/50 comparison → actual TCP answers → Evidence/Trace → partial quality54 and single Owner decision", async ({
  page,
}, info) => {
  const token = process.env.CW_QUALITY_BROWSER_TOKEN;
  if (!token)
    throw new Error("Explicit local browser authentication is required");
  const pageErrors: string[] = [];
  const writes: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("request", (request) => {
    if (
      !["GET", "HEAD", "OPTIONS"].includes(request.method()) &&
      !request.url().endsWith("/v1/auth/session")
    )
      writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  expect((await page.request.get("/v1/evaluation-workspace")).status()).toBe(
    401,
  );
  expect(
    (
      await page.request.get(
        "/v1/evaluation-workspace/quality-batches/quality50/tasks/not-present",
      )
    ).status(),
  ).toBe(401);
  await page.goto("/evaluation-workspace");
  await page.getByLabel("访问令牌", { exact: true }).fill(token);
  await page.getByRole("button", { name: "进入工作空间" }).click();
  await expect(
    page.getByRole("heading", { name: "Evaluation Workspace", exact: true }),
  ).toBeVisible();
  const response = await page.request.get("/v1/evaluation-workspace");
  expect(response.status()).toBe(200);
  const snapshot: Workspace = await response.json();
  const quality = snapshot.quality;
  expect(quality).toBeTruthy();
  if (!quality) throw new Error("Actual quality projection is missing");
  const q42 = quality.batches.find((batch) => batch.id === "quality42")!;
  const q50 = quality.batches.find((batch) => batch.id === "quality50")!;
  const q54 = quality.batches.find((batch) => batch.id === "quality54")!;
  expect(q42.planned).toBe(33);
  expect(q50.planned).toBe(33);
  expect(q42.task_counts.PASS).toBe(15);
  expect(q50.task_counts.PASS).toBe(16);
  expect(q42.aspect_counts.PASS).toBe(75);
  expect(q50.aspect_counts.PASS).toBe(72);
  expect(q42.aspect_denominator).toBe(96);
  expect(q50.aspect_denominator).toBe(96);
  expect(q42.legal_terminals).toBe(33);
  expect(q50.legal_terminals).toBe(32);
  expect(q54.scope).toBe("PARTIAL_EXPERIMENT");
  expect(q54.planned).toBe(7);
  expect(q54.task_counts).toMatchObject({ PASS: 1, PARTIAL: 1, FAIL: 5 });
  const comparison = quality.comparisons.find(
    (item) => item.baseline_id === q42.id && item.candidate_id === q50.id,
  )!;
  expect(comparison.comparable).toBe(true);
  expect(comparison.causal_comparable).toBe(false);
  expect(comparison.task_pass_delta).toBe(1);
  expect(comparison.aspect_pass_delta).toBe(-3);
  expect(comparison.legal_terminal_delta).toBe(-1);
  expect(comparison.decision).toBe("REJECTED");
  expect(comparison.reasons).toContain("necessary_aspect_pass_regressed");
  expect(comparison.reasons).toContain("legal_terminal_regressed");
  await page
    .getByLabel("保存的候选对比", { exact: true })
    .selectOption(comparison.id);
  const compare = page.getByRole("article", {
    name: "质量候选对比",
    exact: true,
  });
  const oldSummary = compare.getByRole("article", {
    name: "quality42 批次摘要",
    exact: true,
  });
  const newSummary = compare.getByRole("article", {
    name: "quality50 批次摘要",
    exact: true,
  });
  await expect(oldSummary).toContainText("15/33");
  await expect(oldSummary).toContainText("75/96");
  await expect(oldSummary).toContainText("33/33");
  await expect(newSummary).toContainText("16/33");
  await expect(newSummary).toContainText("72/96");
  await expect(newSummary).toContainText("32/33");
  if (q50.serious_error_count == null)
    await expect(newSummary).toContainText("严重错误：MISSING");
  else
    await expect(newSummary).toContainText(
      `AI 已标记严重错误：${q50.serious_error_count}`,
    );
  await expect(newSummary).toContainText("未统一 Human 裁定");
  await expect(compare).toContainText("晋级决定：REJECTED");
  await expect(compare).toContainText("必要方面 PASS 退化");
  await expect(compare).toContainText("合法终态减少");
  await expect(compare).toContainText("HUMAN_PENDING");
  await expect(compare).toContainText("不具备可比较的正式语义支持率");
  await compare.evaluate((element) =>
    element.scrollIntoView({ block: "start" }),
  );
  await page.screenshot({
    path: info.outputPath("quality42-50-summary.png"),
    fullPage: false,
  });
  const tcpCase = comparison.lost_pass.find((id) =>
    /tcp-zero-window/i.test(id),
  );
  expect(tcpCase).toBeTruthy();
  if (!tcpCase)
    throw new Error("Known TCP protection regression is not projected");
  const oldTask = q42.tasks.find((task) => task.case_id === tcpCase)!;
  const newTask = q50.tasks.find((task) => task.case_id === tcpCase)!;
  const lost = page.getByRole("region", {
    name: "失去 PASS 任务",
    exact: true,
  });
  await lost
    .getByRole("button", {
      name: `${q50.id} · ${newTask.verdict} · ${tcpCase}`,
      exact: true,
    })
    .click();
  const detail = page.getByRole("article", {
    name: "质量任务详情",
    exact: true,
  });
  const readDetail = async (
    batchId: string,
    taskId: string,
  ): Promise<Detail> => {
    const value = await page.request.get(
      `/v1/evaluation-workspace/quality-batches/${encodeURIComponent(batchId)}/tasks/${encodeURIComponent(taskId)}`,
    );
    expect(value.status()).toBe(200);
    return value.json();
  };
  const actualNew = await readDetail(q50.id, newTask.id);
  await expect(detail).toContainText(actualNew.question);
  if (actualNew.actual_answer)
    await expect(detail.locator(".quality-answer")).toHaveText(
      actualNew.actual_answer,
    );
  else await expect(detail).toContainText("未产生可接受的最终答案");
  await detail.getByRole("tab", { name: "质量 Evidence", exact: true }).click();
  if (actualNew.evidence.length) {
    await expect(detail).toContainText(
      actualNew.evidence[0].document_version_id,
    );
    await expect(detail).toContainText(actualNew.evidence[0].quote);
  } else await expect(detail).toContainText("没有可用的实际 Evidence");
  await detail
    .getByRole("tab", { name: "质量 Trace / 最早失败", exact: true })
    .click();
  await expect(detail).toContainText(
    actualNew.earliest_failure ?? "未形成逐阶段责任判定",
  );
  if (actualNew.trace.length) {
    const stage = detail.locator("details").first();
    await stage.locator("summary").click();
    await expect(stage).toContainText(actualNew.trace[0].sha256);
  }
  await lost
    .getByRole("button", {
      name: `${q42.id} · ${oldTask.verdict} · ${tcpCase}`,
      exact: true,
    })
    .click();
  const actualOld = await readDetail(q42.id, oldTask.id);
  expect(actualOld.actual_answer).toBeTruthy();
  expect(actualOld.actual_answer).not.toEqual(actualNew.actual_answer);
  await expect(detail.locator(".quality-answer")).toHaveText(
    actualOld.actual_answer!,
  );
  expect(actualOld.evidence.length).toBeGreaterThan(0);
  await detail.getByRole("tab", { name: "质量 Evidence", exact: true }).click();
  await expect(detail).toContainText(actualOld.evidence[0].document_version_id);
  await expect(detail).toContainText(actualOld.evidence[0].quote);
  expect(actualOld.trace.length).toBeGreaterThan(0);
  await detail
    .getByRole("tab", { name: "质量 Trace / 最早失败", exact: true })
    .click();
  const baselineTrace = detail.locator("details").first();
  await baselineTrace.locator("summary").click();
  await expect(baselineTrace).toContainText(actualOld.trace[0].sha256);
  await page.screenshot({
    path: info.outputPath("quality42-50-tcp-comparison.png"),
    fullPage: false,
  });
  await page.getByLabel("质量评测批次", { exact: true }).selectOption(q54.id);
  const selectedSummary = page.getByRole("article", {
    name: "quality54 批次摘要",
    exact: true,
  });
  await expect(selectedSummary).toContainText("局部实验 · 不并入完整批次");
  await expect(selectedSummary).toContainText("1/7");
  const mss = q54.tasks.find((task) => /mss/i.test(task.case_id));
  expect(mss).toBeTruthy();
  if (!mss) throw new Error("Actual MSS task missing from partial batch");
  await page
    .getByRole("complementary", { name: "质量任务列表", exact: true })
    .getByRole("button", { name: new RegExp(mss.case_id) })
    .click();
  const actualMss = await readDetail(q54.id, mss.id);
  expect(actualMss.owner_decisions_json).toBeTruthy();
  expect(actualMss.core_scores).toHaveLength(4);
  expect(actualMss.core_scores).toContainEqual(
    expect.objectContaining({
      metric_id: "quality_terminal_legal",
      status: "MEASURED",
      method: "RULE",
      denominator: 1,
    }),
  );
  for (const metric of [
    "task_success",
    "necessary_aspect_completeness",
    "claim_evidence_support",
  ]) {
    expect(actualMss.core_scores).toContainEqual(
      expect.objectContaining({
        metric_id: metric,
        status: "MISSING",
        method: "HUMAN",
      }),
    );
  }
  await detail
    .getByRole("tab", { name: "评分身份 / Human", exact: true })
    .click();
  await expect(detail).toContainText(actualMss.owner_decisions_json!);
  await expect(detail).toContainText("与原 AI 评分分开保存");
  await expect(detail).toContainText("HUMAN_PENDING");
  const core = detail.getByRole("table", {
    name: "Core 评分向量",
    exact: true,
  });
  const legalScore = core
    .getByRole("row")
    .filter({ hasText: "quality_terminal_legal@" });
  await expect(legalScore).toContainText("MEASURED");
  await expect(legalScore).toContainText("RULE");
  const semanticScore = core
    .getByRole("row")
    .filter({ hasText: "task_success@" });
  await expect(semanticScore).toContainText("MISSING");
  await expect(semanticScore).toContainText("HUMAN");
  expect(mss.verdict).toBe("PARTIAL");
  expect(q54.task_counts.PASS).toBe(1);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Evaluation Workspace", exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("真实质量闭环")).toContainText("AI_PROVISIONAL");
  expect(pageErrors).toEqual([]);
  expect(writes).toEqual([]);
  await info.attach("quality-browser-assertions", {
    body: JSON.stringify(
      {
        status: "PASS",
        source:
          "actual archived product Run projection over authenticated HTTP/React",
        comparison,
        old_task: { id: actualOld.id, batch_id: actualOld.batch_id },
        new_task: { id: actualNew.id, batch_id: actualNew.batch_id },
        mss_owner_decision_present: Boolean(actualMss.owner_decisions_json),
        route_mocks: false,
        new_provider_calls: 0,
        writes,
        page_errors: pageErrors,
      },
      null,
      2,
    ),
    contentType: "application/json",
  });
});
