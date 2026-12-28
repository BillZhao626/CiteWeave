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
  meeting.source.format = "TEXT";
  expect(() => validate(result)).toThrow();
});
