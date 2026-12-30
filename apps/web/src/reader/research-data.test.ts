import {
  QueryClient,
  QueryObserver,
  isCancelledError,
} from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import {
  checkSourceHeading,
  refreshTopicLists,
  topicListKey,
  passageSection,
  type Material,
  paragraph,
  tableReading,
  type Entry,
  type Group,
  type Quote,
} from "./research-data";
import { originalHash, type ReaderWindow } from "./service";
function piece(n: number, start: number, end: number, t: string): Quote {
  return {
    ref: {
      ordinal: n,
      version_id: "version",
      block_id: "p1#representation[" + start + ":" + end + "]",
      location: "page1",
      cell: null,
      label: "P" + n,
      evidence_ids: ["id"],
      text_sha256: "a".repeat(64),
      section: "",
    },
    text: t,
  };
}
describe("source-led research notes", () => {
  const a = piece(1, 0, 3, "𠀀左中"),
    b = piece(2, 3, 4, "右");
  it("reads adjacent verified representation offsets as code points", () => {
    expect(paragraph([a, b])).toBe("𠀀左中右");
  });
  it("never silently joins a hole, order change, other version, table or parent", () => {
    const wrong = [
      { ordinal: 1 },
      { version_id: "other" },
      { location: "page2" },
      { cell: { frame: "table", row: 1, column: 3 } },
      { block_id: "other#representation[3:4]" },
      { block_id: "p1#representation[4:5]" },
    ];
    for (const diff of wrong)
      expect(
        paragraph([a, { ...b, ref: { ...b.ref, ...diff } }]),
      ).toBeUndefined();
    expect(paragraph([b])).toBeUndefined();
    expect(paragraph([a, { ...b, text: "long" }])).toBeUndefined();
  });
  const grid = {
    cells: [
      [null, "P1", "P2"],
      ["P3", "P4", "P5"],
      ["P6", "P7", "P8"],
    ],
  } as Group;
  const entry = {
    material: {
      originals: [
        "one",
        "two",
        "process",
        "15nm",
        "15 nm",
        "cost",
        "3",
        "9",
      ].map((s, i) => piece(i + 1, 0, s.length, s)),
    },
    roles: [
      { label: "P3", kind: "condition" },
      { label: "P6", kind: "metric" },
    ],
  } as Entry;
  it("keeps differences literal and conditions separate from measurements", () => {
    const view = tableReading(entry, grid);
    expect(view.warning).toContain("process");
    expect(view.warning).not.toContain("cost");
    expect(view.metrics[0].name).toBe("cost");
    expect(tableReading({ ...entry, roles: [] }, grid).warning).toContain(
      "无法判断优劣",
    );
  });
  it("equal text does not prove equal experimental methods", () => {
    expect(
      tableReading(entry, {
        ...grid,
        cells: [grid.cells[0], ["P3", "P4", "P4"]],
      }).warning,
    ).toContain("仍需核实");
  });
});

describe("the section of a saved paragraph", () => {
  const title = "Test setup";
  function quote(n: number, heading = title) {
    const q = piece(n, 0, 3, "Run");
    return { ...q, ref: { ...q.ref, section: heading } };
  }
  const m = { originals: [quote(1), quote(2)] } as Material;
  const g = {
    role: "passage",
    source: { version_id: "version", format: "DOCX" },
    labels: ["P1", "P2"],
  } as Group;
  it("does not give a section to a mixed group or another document", () => {
    expect(passageSection(m, g)).toBe(title);
    for (const other of ["", "Unrelated"])
      expect(
        passageSection({ ...m, originals: [quote(1), quote(2, other)] }, g),
      ).toBeUndefined();
    expect(
      passageSection(m, { ...g, source: { ...g.source, version_id: "new" } }),
    ).toBeUndefined();
    expect(passageSection(m, { ...g, role: "source_table" })).toBeUndefined();
  });

  it("matches the actual block when opening a distant heading and keeps the paragraph selected", async () => {
    const text = "𠀀".repeat(159) + " first board";
    const section = Array.from(text).slice(0, 159).join("") + "…";
    const ref = {
      ...quote(3, section).ref,
      location: "P4",
      block_id: "title",
      label: "H3",
      text_sha256: await originalHash(text),
    };
    const w = {
      reference: quote(20, section).ref,
      source_heading: { ref, text },
      blocks: [],
      boxes: [],
      skipped: 0,
      previous: 5,
      next: null,
    } satisfies ReaderWindow;
    await expect(checkSourceHeading(w)).resolves.toBeUndefined();
    await expect(checkSourceHeading(w, 3)).rejects.toThrow(
      "topic_position_invalid",
    );
    const first = {
      ordinal: 3,
      heading: true,
      location: "P4",
      text,
      selected: false,
    };
    await expect(
      checkSourceHeading({ ...w, blocks: [first] }, 3),
    ).resolves.toBeUndefined();
    for (const change of [
      { location: "elsewhere" },
      { selected: true },
      { heading: false },
      { text: "other" },
    ]) {
      await expect(
        checkSourceHeading({ ...w, blocks: [{ ...first, ...change }] }, 3),
      ).rejects.toThrow("topic_position_invalid");
    }
    for (const change of [
      { label: "H4" },
      { text_sha256: "0".repeat(64) },
      { section: "other" },
      { version_id: "rev2" },
      { ordinal: 21, label: "H21" },
    ]) {
      await expect(
        checkSourceHeading({
          ...w,
          source_heading: { ...w.source_heading, ref: { ...ref, ...change } },
        }),
      ).rejects.toThrow("topic_position_invalid");
    }
    await expect(
      checkSourceHeading({ ...w, source_heading: undefined }),
    ).resolves.toBeUndefined();
  });
});

describe("topic lists after a confirmed revision", () => {
  it("rejects late first reads for every offset without dropping detail or unrelated queries", async () => {
    const cache = new QueryClient({
      defaultOptions: { queries: { staleTime: Infinity, retry: false } },
    });
    const topic = ["reader", "research", "topic", "abc"] as const;
    const other = ["reader", "pdf-pages", "abc"] as const;
    const keys = [0, 30].map((n) => [...topicListKey, n] as const);
    let release!: () => void;
    const gate = new Promise<void>((done) => {
      release = done;
    });
    const signals: AbortSignal[] = [];
    const pending = keys.map((queryKey) =>
      cache
        .fetchQuery({
          queryKey,
          queryFn: async ({ signal }) => {
            signals.push(signal);
            await gate;
            return ["old"];
          },
        })
        .catch((e) => (isCancelledError(e) ? "cancelled" : Promise.reject(e))),
    );
    const unrelated = cache.fetchQuery({
      queryKey: other,
      queryFn: async () => {
        await gate;
        return [4];
      },
    });
    cache.setQueryData(topic, "saved revision");
    await refreshTopicLists(cache);
    expect(signals.map((s) => s.aborted)).toEqual([true, true]);
    const rows = await cache.fetchQuery({
      queryKey: keys[0],
      queryFn: async () => ["new"],
    });
    release();
    expect(await Promise.all(pending)).toEqual(["cancelled", "cancelled"]);
    expect(await unrelated).toEqual([4]);
    expect(rows).toEqual(["new"]);
    expect(cache.getQueryData(keys[0])).toEqual(["new"]);
    expect(cache.getQueryData(keys[1])).toBeUndefined();
    expect(cache.getQueryData(topic)).toBe("saved revision");
    cache.clear();
  });

  it("refetches the mounted list and leaves any inactive page stale until requested", async () => {
    const cache = new QueryClient();
    const open = [...topicListKey, 0];
    const closed = [...topicListKey, 30];
    cache.setQueryData(open, ["old"]);
    cache.setQueryData(closed, ["unseen"]);
    const observer = new QueryObserver(cache, {
      queryKey: open,
      staleTime: Infinity,
      queryFn: async () => ["updated"],
    });
    const release = observer.subscribe(() => {});
    await refreshTopicLists(cache);
    expect(observer.getCurrentResult().data).toEqual(["updated"]);
    expect(cache.getQueryState(closed)?.isInvalidated).toBe(true);
    expect(cache.getQueryData(closed)).toEqual(["unseen"]);
    release();
    cache.clear();
  });
});
