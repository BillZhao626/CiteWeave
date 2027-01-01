import { it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { SectionGuide, passage } from "./section-guide";
import { readResult, type Result } from "./service";
import { preview } from "./preview";

function guide(): Result {
  const labels = ["E1", "E2"];
  return {
    reading: {
      request: { version_ids: ["a"] },
      focus: { target: "section-guide-v1" },
      guidance: "仅适用于原文的测试条件。",
      references: labels.map((label, i) => ({
        label,
        location: "正文 ¶3",
        ordinal: i,
        version_id: "a",
      })),
      documents: [
        {
          source: {
            filename: "Study.docx",
            version_id: "a",
            sequence: 7,
            kind: "UNCLASSIFIED",
            format: "DOCX",
          },
          chapters: [],
          found: [],
          points: [
            {
              labels,
              continuation: ["E2"],
              category: "finding",
              summary: "发现",
              display_range: { start: 2, end: 7 },
            },
          ],
        },
      ],
      claims: [{ labels, quotes: [...labels], text: "发现" }],
    },
    excerpts: [
      { label: "E1", text: "📚 约束条" },
      { label: "E2", text: "件。验证范围" },
    ],
  } as unknown as Result;
}
const validate = (v: Result) =>
  readResult(v as Parameters<typeof readResult>[0]);

it("keeps the prior pair and the new supporting sentence in separate cited positions", () => {
  const v = guide();
  const b = v.reading;
  b.guide_revision = "comparison-context-v1";
  b.request.expected_head = "previous";
  Object.assign(b.focus, {
    purpose: "find",
    turn_id: "previous",
    origin: "continued",
    terms: ["11ms", "14ms"],
    topic: "11ms、14ms",
  });
  const [p] = b.documents[0].points;
  p.category = "summary";
  const second = {
    ...p,
    category: "mention" as const,
    labels: ["E3"],
    summary: "RT",
    continuation: [],
    display_range: undefined,
  };
  b.documents[0].points.push(second);
  b.claims.push({ ...b.claims[0], text: "RT", labels: ["E3"], quotes: ["E3"] });
  b.references.push({
    ...b.references[0],
    label: "E3",
    ordinal: 2,
    location: "正文 ¶4",
  });
  v.excerpts.push({
    label: "E3",
    text: "The rise time (RT) includes warm-up.",
  });
  const result = validate(v);
  const html = renderToStaticMarkup(
    <SectionGuide result={result} expanded={false} show={() => {}} />,
  );
  expect(html).toContain("同篇指标原句");
  expect(html).toContain("rise time (RT)");
  expect(html).toContain("核对原文 E3");
  expect(html).toContain("正文 ¶4");
  b.focus.turn_id = "elsewhere";
  expect(() => validate(v)).toThrow("reading_identity_invalid");
  b.focus.turn_id = "previous";
  b.focus.terms = ["11ms", "11ms"];
  expect(() => validate(v)).toThrow("reading_identity_invalid");
  b.focus.terms = ["11ms", "14ms"];
  b.documents[0].points[1].category = "proposal";
  expect(() => validate(v)).toThrow("reading_identity_invalid");
});

it("opens the entire proof for a codepoint range crossing a native boundary", () => {
  const result = validate(guide());
  const b = result.reading;
  expect(
    passage(
      b.documents[0].points[0],
      new Map(result.excerpts.map((e) => [e.label, e.text])),
      new Map(b.references.map((r) => [r.label, r])),
      false,
    ),
  ).toBe("约束条件。");
  const render = (expanded: boolean) =>
    renderToStaticMarkup(
      <SectionGuide result={result} expanded={expanded} show={() => {}} />,
    );
  expect(render(false)).not.toContain("验证范围");
  expect(render(true)).toContain("📚 <mark>约束条件。</mark>验证范围");
  expect(render(true)).toContain("核对原文 E2");
});
it("rejects a clip with the wrong origin, order, statement or length", () => {
  for (const breakIt of [
    (v: Result) => {
      v.reading.references[0].version_id = "other";
    },
    (v: Result) => {
      v.reading.references[1].location = "正文 ¶5";
    },
    (v: Result) => {
      v.reading.references[1].ordinal = 2;
    },
    (v: Result) => {
      v.reading.claims[0].quotes.reverse();
    },
    (v: Result) => {
      v.reading.claims[0].text = "Other";
    },
    (v: Result) => {
      v.reading.focus.target = null;
    },
    (v: Result) => {
      v.reading.documents[0].points[0].display_range!.end = 12;
    },
  ]) {
    const v = guide();
    breakIt(v);
    expect(() => validate(v)).toThrow("reading_identity_invalid");
  }
});
it("does not dispatch an abandoned projection, or race a still-running parser", async () => {
  const first = new AbortController(),
    next = new AbortController(),
    skipped = new AbortController();
  const started: string[] = [];
  let finish!: () => void;
  const gate = new Promise<void>((r) => {
    finish = r;
  });
  const old = preview(first.signal, async () => {
    started.push("old");
    await gate;
    return "old";
  });
  const stale = preview(skipped.signal, async () => {
    started.push("wrong");
    return "wrong";
  });
  const active = preview(next.signal, async () => {
    started.push("active");
    return "new";
  });
  await Promise.resolve();
  first.abort();
  skipped.abort();
  expect(started).toEqual(["old"]);
  finish();
  const answers = await Promise.allSettled([old, stale, active]);
  expect(started).toEqual(["old", "active"]);
  expect(answers.map((x) => x.status)).toEqual([
    "rejected",
    "rejected",
    "fulfilled",
  ]);
  expect(await active).toBe("new");
});
it("preserves the original error and admits the next valid preview", async () => {
  const ctl = new AbortController();
  const failed = preview(ctl.signal, async () => {
    throw new Error("parse_failure");
  });
  const next = preview(ctl.signal, async () => "done");
  await expect(failed).rejects.toThrow("parse_failure");
  expect(await next).toBe("done");
});

it("keeps each original numeric value clickable, and joins same-paragraph fragments instead", () => {
  const wire = guide();
  wire.reading.guide_revision = "questions-v3";
  wire.excerpts[0].text = "40";
  wire.excerpts[1].text = "5.60";
  delete wire.reading.documents[0].points[0].display_range;
  const render = (expanded = false) =>
    renderToStaticMarkup(
      <SectionGuide
        result={validate(wire)}
        expanded={expanded}
        show={() => {}}
      />,
    );
  expect(render()).not.toContain("data-numbers");
  expect(render()).toContain("405.60");
  wire.reading.references[1].location = "another cell";
  const html = render();
  expect(html).toContain('data-numbers="true"');
  expect(html.match(/<button/g)).toHaveLength(2);
  expect(html).toContain("5.60");
  expect(render(true)).toContain("40\n5.60");
  wire.reading.guide_revision = "relations-v2";
  expect(render()).not.toContain("data-numbers");
});

it.each(["within-document-v1", "author-comparison-v1"] as const)(
  "keeps %s bound to its single file and complete paragraphs",
  (revision) => {
    const packet = guide();
    const b = packet.reading;
    b.focus.purpose = "compare";
    b.guide_revision = revision;
    expect(() => validate(packet)).toThrow("reading_identity_invalid");
    delete b.documents[0].points[0].display_range;
    const render = () =>
      renderToStaticMarkup(
        <SectionGuide
          result={validate(packet)}
          expanded={false}
          show={() => {}}
        />,
      );
    expect(render().match(/<blockquote/g)).toHaveLength(1);
    b.references[1].location = "正文 ¶4";
    expect(render().match(/<blockquote/g)).toHaveLength(2);
    b.request.version_ids = ["different"];
    expect(() => validate(packet)).toThrow("reading_identity_invalid");
    b.request.version_ids = ["a", "b"];
    expect(() => validate(packet)).toThrow("reading_identity_invalid");
    b.request.version_ids = ["a"];
    b.focus.purpose = "find";
    expect(() => validate(packet)).toThrow("reading_identity_invalid");
  },
);

it("fails closed for a reading revision the client cannot interpret", () => {
  const wrong = guide();
  Object.assign(wrong.reading, { guide_revision: "future-revision" });
  expect(() => validate(wrong)).toThrow("reading_identity_invalid");
});

it.each(["scopes-v4", "scopes-v5", "sources-v6"] as const)(
  "keeps split paragraphs continuous and places a source control next to each condition for %s",
  (revision) => {
    const packet = guide();
    packet.reading.guide_revision = revision;
    delete packet.reading.documents[0].points[0].display_range;
    const render = (expanded = false) =>
      renderToStaticMarkup(
        <SectionGuide
          result={validate(packet)}
          expanded={expanded}
          show={() => {}}
        />,
      );
    expect(render()).toContain("📚 约束条件。验证范围");
    expect(render().match(/<blockquote/g)).toHaveLength(1);
    packet.reading.references[1].location = "正文 ¶4";
    const html = render();
    expect(html.match(/<blockquote/g)).toHaveLength(2);
    expect(html.indexOf("核对原文 E1")).toBeLessThan(html.indexOf("验证范围"));
    expect(html.indexOf("核对原文 E2")).toBeGreaterThan(
      html.indexOf("验证范围"),
    );
    expect(render(true)).toContain("📚 约束条\n件。验证范围");
  },
);

it("only accepts a return to an earlier topic under the matching reader revision", () => {
  const packet = guide();
  packet.reading.guide_revision = "topic-return-v1";
  expect(() => validate(packet)).toThrow("reading_identity_invalid");
  Object.assign(packet.reading.focus, {
    origin: "returned",
    turn_id: "earlier",
  });
  expect(validate(packet).reading.focus.turn_id).toBe("earlier");
  packet.reading.guide_revision = "sources-v6";
  expect(() => validate(packet)).toThrow("reading_identity_invalid");
});

it("separates a contribution from its meeting qualifications and preserves the original references", () => {
  const result = guide();
  const b = result.reading;
  const first = b.documents[0];
  b.guide_revision = "contributions-v1";
  first.points[0].category = "proposal";
  const meeting = structuredClone(first);
  const row = meeting.points[0];
  delete row.display_range;
  row.category = "open";
  row.labels = ["E3", "E4"];
  row.continuation = ["E4"];
  row.summary = "暂缓与限制";
  meeting.source.version_id = "b";
  meeting.source.filename = "Meeting.docx";
  b.documents.push(meeting);
  b.request.version_ids.push("b");
  b.claims.push({
    ...b.claims[0],
    labels: [...row.labels],
    quotes: [...row.labels],
    text: row.summary,
  });
  b.references.push(
    ...b.references.map((r, i) => ({
      ...r,
      version_id: "b",
      label: row.labels[i],
      location: "正文 ¶" + (14 + i),
    })),
  );
  result.excerpts.push(
    { label: "E3", text: "同意先试行。" },
    { label: "E4", text: "不包含夜间。" },
  );
  const render = (expanded: boolean) =>
    renderToStaticMarkup(
      <SectionGuide
        result={validate(result)}
        expanded={expanded}
        show={() => {}}
      />,
    );
  expect(render(false)).toContain("会议记录");
  expect(render(false)).toContain("提案原稿");
  expect(render(false)).toContain("同意先试行。\n不包含夜间。");
  expect(render(false)).toContain("核对原文 E3");
  expect(render(false)).not.toContain("验证范围");
  expect(render(true)).toContain("核对原文 E4");
  expect(render(true)).toContain("验证范围");
  b.trace_answer = { label: "E4", text: "不包含夜间。" };
  b.focus.origin = "continued";
  b.focus.purpose = "status";
  expect(() => validate(result)).toThrow();
  b.guide_revision = "contributions-v2";
  expect(render(false)).toContain("核对这句依据 E4，正文 ¶15");
  expect(render(false)).toContain("同意先试行。\n不包含夜间。");
  expect(render(true)).toContain("核对这句依据 E4，正文 ¶15");
  for (const label of ["E5", "E1", "E0"]) {
    b.trace_answer.label = label;
    expect(() => validate(result)).toThrow();
  }
  b.trace_answer.label = "E4";
  b.guide_revision = "contributions-reply-v1";
  expect(() => validate(result)).toThrow();
  b.request.expected_head = "prior";
  b.focus.turn_id = "prior";
  expect(render(false)).toContain("核对这句依据 E4");
  b.request.reply_to = "earlier";
  expect(() => validate(result)).toThrow();
  b.request.reply_to = undefined;
  b.trace_answer.text = " ";
  expect(() => validate(result)).toThrow();
  delete b.trace_answer;
  meeting.source.format = "TEXT";
  expect(() => validate(result)).toThrow();
});

it("checks the current edition, complete option group and identity rows together", () => {
  const packet = guide();
  const b = packet.reading;
  const lines = [
    "Decision:",
    "For RIVER with depth greater than 70 cm, the scan count will be selected from the following options at Board #6.",
    "Option A: 2",
    "Option B: 5",
    "Note: The need for a new camera needs to be confirmed by the lab.",
    "Title: Draft Report of Board #5",
    "Imaging",
  ];
  const names = lines.map((_, i) => `E${i + 1}`);
  const points = [
    { labels: names.slice(0, 5), summary: "待选值", category: "decision" },
    { labels: names.slice(5, 6), summary: "题名", category: "identity" },
    { labels: names.slice(6), summary: "所读章节", category: "identity" },
  ].map((p) => ({ ...p, continuation: p.labels.slice(1) }));
  Object.assign(b, {
    id: "current",
    guide_revision: "option-check-v1",
    references: names.map((label, i) => ({
      version_id: "a",
      label,
      ordinal: (i + 2) % lines.length,
      location: `正文 ¶${i + 1}`,
    })),
    claims: points.map((p) => ({
      labels: p.labels,
      quotes: p.labels,
      text: p.summary,
    })),
  });
  Object.assign(b.focus, {
    origin: "explicit",
    turn_id: b.id,
    purpose: "status",
    terms: ["scan count"],
  });
  Object.assign(b.documents[0], { points });
  Object.assign(packet, {
    excerpts: lines.map((text, i) => ({ label: names[i], text })),
  });
  const result = validate(packet);
  const view = renderToStaticMarkup(
    <SectionGuide result={result} expanded={false} show={() => {}} />,
  );
  expect(view).toContain("Option B: 5");
  expect(view).toContain("核对原文 E5");
  expect(view).toContain("confirmed by the lab.");
  for (const patch of [
    { origin: "continued" },
    { turn_id: "former" },
    { purpose: "overview" },
  ]) {
    const wrong = structuredClone(packet);
    Object.assign(wrong.reading.focus, patch);
    expect(() => validate(wrong)).toThrow("reading_identity_invalid");
  }
  const wrong = structuredClone(packet);
  wrong.reading.documents[0].points[0].category = "identity";
  expect(() => validate(wrong)).toThrow("reading_identity_invalid");
  const shifted = structuredClone(packet);
  shifted.reading.references[3].ordinal += 1;
  expect(() => validate(shifted)).toThrow("reading_identity_invalid");
});
