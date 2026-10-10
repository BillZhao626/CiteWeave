import { expect, test } from "@playwright/test";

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
  await page.goto("/evaluation-workspace");
  await page
    .getByLabel("访问令牌", { exact: true })
    .fill("synthetic-e3-browser-token-not-a-secret");
  await page.getByRole("button", { name: "进入工作空间" }).click();
  await expect(
    page.getByRole("heading", { name: "Evaluation Workspace", exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("真实 E2 运行状态")).toContainText("68");
  await expect(page.getByLabel("真实 E2 运行状态")).toContainText("66");
  const detail = page.getByRole("article", { name: "任务详情" });
  await expect(detail).toContainText("physical_citation_validity@1");
  await expect(detail).toContainText("context_support@1");
  await expect(detail).toContainText("MISSING");
  await page.getByRole("tab", { name: "Trace / 失败" }).click();
  await expect(detail).toContainText("RRF_CUTOFF");
  await expect(detail).toContainText("rrf_pool");
  await page.getByRole("tab", { name: "Evidence", exact: true }).click();
  await expect(detail).toContainText("DocumentVersion");
  await page.getByRole("tab", { name: "Human Review" }).click();
  await expect(detail).toContainText("PROVISIONAL");
  await page.getByRole("tab", { name: "版本身份" }).click();
  await expect(detail).toContainText("ScoreRevision");
  await page.getByText("changed-rubric · 0 可测配对", { exact: true }).click();
  await expect(page.getByText(/Rubric \/ Metric 变化/)).toBeVisible();
  await page.getByLabel("执行状态").selectOption("UNKNOWN");
  await page
    .getByRole("button", { name: /e2-normative-must-followup UNKNOWN/ })
    .click();
  await page.getByRole("tab", { name: "Trace / 失败" }).click();
  await expect(detail).toContainText("KNOWN_RESULT_NOT_ACCEPTED");
  await page.getByLabel("执行状态").selectOption("ALL");
  await page.getByLabel("任务形态").selectOption("AGENT");
  await page.getByLabel("任务搜索").fill("permission");
  await page.getByRole("button", { name: /agent-permission/ }).click();
  await expect(detail).toContainText("SYNTHETIC_AGENT_ENGINEERING");
  await expect(detail).toContainText("authorization@1");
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
