import { describe, expect, it } from "vitest";
import {
  alongside,
  automatic,
  inherited,
  locate,
  matchesTarget,
  options,
  pinpoint,
  readMatrix,
  restrict,
  sameLabel,
} from "./table-matrix";
import type { Material } from "./research-data";

// An original example. The two batch codes do not name a title or a value.
function example(): Material {
  const originals: Material["originals"] = [];
  const quote = (text: string) => {
    const label = "T" + originals.length;
    originals.push({ text, ref: { label } } as Material["originals"][number]);
    return label;
  };
  const point = (column: number, text: string, rowspan = 1, colspan = 1) => ({
    column,
    labels: [quote(text)],
    rowspan,
    colspan,
    held: false,
  });
  const g: NonNullable<Material["groups"][number]["source_table"]> = {
    caption: true,
    number: 7,
    width: 6,
    before: [quote("Table 3. Beam tests (dB)")],
    after: [],
    list_items: [],
    rows: [
      [
        point(1, "Batch", 2),
        point(2, "Field", 2),
        point(3, "East", 1, 2),
        point(5, "West", 1, 2),
      ],
      [point(3, "Raw"), point(4, "Shift"), point(5, "Raw"), point(6, "Shift")],
      [
        point(1, "New", 2),
        point(2, "AA"),
        point(3, "1.00"),
        point(4, "−0.50"),
        point(5, "1.01"),
        point(6, "+0.21"),
      ],
      [
        point(2, "BB"),
        point(3, "2.70"),
        point(4, "1.21"),
        point(5, "2.81"),
        point(6, "1.30"),
      ],
      [
        point(1, "Old"),
        point(2, "AA"),
        point(3, "4.20"),
        point(4, "0.90"),
        point(5, "5.00"),
        point(6, "1.70"),
      ],
    ],
    discussion: {
      status: "single",
      marker: "Table 3",
      matches: 1,
      paragraphs: [
        {
          labels: [
            quote("Table 3: compare 1.21 with "),
            quote("1.30 at the second setting."),
          ],
          start: 0,
        },
      ],
    },
  };
  return {
    kb_id: "library",
    reading_id: "turn",
    question: "Beam tests?",
    title: "Field",
    originals,
    groups: [
      {
        key: "table-discussion-v1-sample-7",
        title: "Test",
        role: "source_table",
        identity: [],
        cells: [],
        labels: originals.map((o) => o.ref.label),
        source: {
          version_id: "sample",
          format: "DOCX",
        } as Material["groups"][number]["source"],
        source_table: g,
      },
    ],
    evidence_digest: "a".repeat(64),
  } satisfies Material;
}

describe("reading with the original table", () => {
  it("opens an authored table even when its cells cannot be simplified", () => {
    const m = example();
    const original = { number: 7, digest: m.evidence_digest, value: null };
    const k = m.groups[0].source_table!.rows[2].at(-1)!.labels[0];
    m.originals.find((o) => o.ref.label === k)!.text = "1.21 dB";
    expect(readMatrix(m)).toBeUndefined();
    expect(matchesTarget(m, original)).toBe(true);
    expect(matchesTarget(m, { ...original, number: 8 })).toBe(false);
    expect(matchesTarget(m, { ...original, digest: "b".repeat(64) })).toBe(
      false,
    );
    expect(matchesTarget({ ...m, groups: [] }, original)).toBe(false);
    expect(
      matchesTarget({ ...m, groups: [...m.groups, ...m.groups] }, original),
    ).toBe(false);
  });

  it("recovers both headers and the origin of a merged side; keeps authored precision", () => {
    const m = example(),
      grid = readMatrix(m)!;
    expect(options(grid)).toEqual({
      values: [
        ["New", "Old"],
        ["AA", "BB"],
      ],
      leaves: ["Raw", "Shift"],
    });
    const view = restrict(grid, { side: [undefined, "BB"], field: "Shift" });
    expect(view.rows.length).toBe(1);
    expect(view.columns.map((c) => c.path.map((p) => p.text))).toEqual([
      ["East", "Shift"],
      ["West", "Shift"],
    ]);
    const spot = pinpoint(m, grid, view.rows[0], view.columns[1]);
    expect(spot.number).toBe(7);
    expect(matchesTarget(m, spot)).toBe(true);
    expect(matchesTarget(m, { ...spot, value: "missing" })).toBe(false);
    expect(matchesTarget(m, { ...spot, labels: ["missing"] })).toBe(false);
    expect(spot.digest).toBe(m.evidence_digest);
    const at = (id: string) =>
      m.originals.find((o) => o.ref.label === id)!.text;
    expect(at(spot.value)).toBe("1.30");
    expect(spot.labels.map(at)).toEqual([
      "Table 3. Beam tests (dB)",
      "Batch",
      "Field",
      "New",
      "BB",
      "West",
      "Shift",
    ]);
    expect(grid.rows[0].values.map((c) => c.text)).toEqual([
      "1.00",
      "−0.50",
      "1.01",
      "+0.21",
    ]);
    expect(restrict(grid, { side: ["Old", "BB"] }).rows).toHaveLength(0);
  });
  it("shows one literal identifier only; no substring, number, case substitution or stale selection", () => {
    const grid = readMatrix(example())!;
    expect(sameLabel(grid, "查 AA 这一组")).toEqual({
      side: [undefined, "AA"],
    });
    for (const s of [
      "AA2",
      "x-AA",
      "aa",
      "AA 与 BB",
      "2.70",
      "换另一组",
      "New AA",
    ]) {
      expect(sameLabel(grid, s)).toEqual({ side: [] });
    }
  });
  it("links a full paragraph through an unambiguous pair in the visible row", () => {
    const m = example(),
      grid = readMatrix(m)!;
    const [link] = alongside(m, grid, grid);
    expect(link.row.index).toBe(4);
    expect(link.text).toBe(
      "Table 3: compare 1.21 with 1.30 at the second setting.",
    );
    expect(link.pairs.map((c) => c.index)).toEqual([1, 3]);
    expect(
      alongside(m, grid, restrict(grid, { side: [], field: "Raw" })),
    ).toEqual([]);
    m.originals.find((o) => o.text === "5.00")!.text = "1.30";
    const dup = readMatrix(m)!;
    expect(
      alongside(m, dup, restrict(dup, { side: [undefined, "BB"] })),
    ).toEqual([]);
  });
  it.each([
    "11.30",
    "1.30%",
    "1.30 %",
    "-1.30",
    "1.3",
    "1.305",
    "1.30e2",
    "A1.30",
    "0.01–1.30",
    "0.90",
  ])("does not manufacture another literal from %s", (x) => {
    const m = example();
    m.originals.at(-1)!.text = x + " at this setting.";
    const grid = readMatrix(m)!;
    expect(alongside(m, grid, grid)).toEqual([]);
  });
  it.each(["", "—", "≤0.21", "3/5", "1.21(2)", "1.2\u202e1"])(
    "does not treat %s as an unqualified numeric cell",
    (x) => {
      const m = example();
      m.originals.find((o) => o.text === "1.21")!.text = x;
      expect(readMatrix(m)).toBeUndefined();
    },
  );
  it("retains the original-only fallback for duplicate paths, unsupported cells, and unproved captions", () => {
    const a = example(),
      b = example(),
      c = example(),
      d = example();
    a.originals.find((o) => o.text === "West")!.text = "East";
    b.originals.find((o) => o.text === "BB")!.text = "AA";
    const hole = c.groups[0].source_table!.rows[3][3];
    hole.held = true;
    hole.labels = [];
    const info = d.groups[0].source_table!.discussion!;
    info.status = "ambiguous";
    info.matches = 0;
    info.paragraphs = [];
    for (const bad of [a, b, c, d]) expect(readMatrix(bad)).toBeUndefined();
  });
  it("uses author numbering only and does not resolve missing, conflicting or partial requests", () => {
    const a = { caption: "Table 3. Stage data", number: 7 };
    const b = { caption: "Table 7. A different test", number: 12 };
    const find = (question: string, entries = [a, b], count = entries.length) =>
      locate({
        question,
        directory: { entries, count },
        candidates: [],
        matched: 0,
      } as unknown as Parameters<typeof locate>[0]);
    expect(find("看表 7")?.entry.number).toBe(12);
    expect(find("Table 3")?.entry.number).toBe(7);
    for (const q of [
      "3",
      "table 3.1",
      "表3a",
      "表3 和 Table 7",
      "数值 7",
      "Table 99",
    ])
      expect(find(q)).toBeUndefined();
    expect(
      find("表3", [a, { ...b, caption: "Table 3. Alias" }]),
    ).toBeUndefined();
    expect(find("表3", [a, b], 3)).toBeUndefined();
  });
});

describe("prior topic is a locator, never a source", () => {
  function fixture() {
    const reading = {
      focus: {
        terms: ["AA"],
        turn_id: "previous",
        origin: "continued",
        purpose: "find",
      },
      request: {
        question: "And the other group?",
        expected_head: "previous",
        version_ids: ["current"],
      },
    } as unknown as Parameters<typeof inherited>[0];
    const tables = {
      question: reading.request.question,
      version: { version_id: "current" },
      matched: 1,
      candidates: [
        { choice: { number: 7 }, in_cells: ["other"], material: example() },
      ],
      directory: { entries: [{ number: 7 }], count: 1 },
    } as unknown as Parameters<typeof inherited>[1];
    return { reading, tables };
  }
  it("uses only a unique current match and the exact accepted parent", () => {
    const { reading, tables } = fixture();
    expect(automatic(reading)).toBe(true);
    expect(inherited(reading, tables)).toEqual({
      entry: { number: 7 },
      term: "AA",
    });
    const r = reading.request;
    for (const delta of [
      { reply_to: "selected-elsewhere" },
      { expected_head: "changed" },
      { version_ids: ["new"] },
      { version_ids: ["current", "another"] },
      { question: "changed" },
    ]) {
      expect(
        inherited({ ...reading, request: { ...r, ...delta } }, tables),
      ).toBeUndefined();
    }
    reading.focus.purpose = "clarify";
    expect(automatic(reading)).toBe(false);
    expect(inherited(reading, tables)).toBeUndefined();
  });
  it("cannot override explicit choices or use numbers in a different table", () => {
    const { reading, tables } = fixture();
    reading.focus.origin = "explicit";
    expect(inherited(reading, tables)).toBeUndefined();
    reading.focus.origin = "continued";
    reading.request.question = tables.question = "Table 8";
    expect(inherited(reading, tables)).toBeUndefined();
    reading.request.question = tables.question = "And the other group?";
    reading.focus.terms = ["Missing"];
    expect(inherited(reading, tables)).toBeUndefined();
    reading.focus.terms = ["AA"];
    tables.matched = 2;
    expect(inherited(reading, tables)).toBeUndefined();
    tables.candidates.push(tables.candidates[0]);
    expect(inherited(reading, tables)).toBeUndefined();
  });
});
