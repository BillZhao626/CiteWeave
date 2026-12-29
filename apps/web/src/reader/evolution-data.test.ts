import { describe, expect, it } from "vitest";
import {
  canRecover,
  keyOf,
  ordered,
  preview,
  visible,
  type Finding,
  type Anchor,
} from "./evolution-data";
import { locate, type Entry, type Topic, type Quote } from "./research-data";
function entry(id: string, start?: string, changed = false) {
  const v = "version-" + id;
  const original = {
    text: "only " + v,
    ref: {
      version_id: v,
      label: "X1",
      ordinal: 1,
      block_id: "x",
      location: "1",
      section: "",
      evidence_ids: [],
      text_sha256: "0".repeat(64),
    },
  } satisfies Quote;
  return {
    id,
    roles: [],
    openings: start
      ? [
          {
            version_id: v,
            start,
            end: start,
            when: "M0-2",
            lines: [{ ...original, ref: { ...original.ref, label: "M0-2" } }],
          },
        ]
      : [],
    material: {
      kb_id: "kb",
      question: "Why?",
      title: id,
      reading_id: "read-" + id,
      evidence_digest: "immutable-" + v,
      originals: [original],
      groups: [
        {
          key: "shared",
          title: id,
          role: "passage",
          source: {
            version_id: v,
            filename: id + ".docx",
            sequence: 1,
            source_sha256: "1".repeat(64),
            canonical_sha256: "2".repeat(64),
            kind: "document",
            publisher: null,
            version_label: null,
            catalogue_status: null,
            format: "DOCX",
            blocks: 1,
            considered: 1,
            sections: 1,
            gaps: 0,
            matched: 1,
            label: id,
          },
          labels: ["X1"],
          identity: [],
          cells: [],
        },
      ],
    },
    updates: changed
      ? [{ version_id: v, latest_sequence: 3, sequence: 1 }]
      : [],
  } satisfies Entry;
}
const a = { pin_id: "a", slot: "shared" },
  b = { pin_id: "b", slot: "shared" };
function note(origin: Anchor, relates: Anchor[] = []): Finding {
  return {
    origin,
    role: "reading",
    relates,
    checked: true,
    review: false,
    text: "interpretation",
  };
}
function example() {
  return {
    topic_id: "x",
    revision_id: "prior",
    title: "Order",
    pins: 4,
    updated: "2026-01-01",
    note: null,
    marker: { pin_id: "a", label: "X1" },
    changed: false,
    entries: [
      entry("none"),
      entry("b", "2025-03-03", true),
      entry("a", "2025-03-02"),
      entry("d", "2025-03-03"),
    ],
    findings: [note(a, [b]), note(b)],
  } satisfies Topic;
}
describe("chronology and links", () => {
  it("does not turn the order of collection into the order of source events", () => {
    const t = example(),
      r = ordered(t);
    expect(r.map((x) => x.entry.id)).toEqual(["a", "b", "d", "none"]);
    expect(r.map((x) => x.related)).toEqual([true, false, false, false]);
    expect(r.map((x) => x.newer)).toEqual([false, true, false, false]);
    expect(r[2].note).toBeUndefined();
    expect(keyOf(r[0].origin)).not.toBe(keyOf(r[1].origin));
    for (const x of [a, b]) {
      const proof = locate(t, { pin_id: x.pin_id, label: "M0-2" });
      expect(proof.item.ref.version_id).toBe("version-" + x.pin_id);
    }
  });
  it("keeps the canonical expression separate from searchable and displayed characters", () => {
    const original = {
      text: "OMML source",
      notation: [
        { kind: "symbol", value: "P" },
        { kind: "sub", value: "ref" },
      ],
    } as Quote;
    expect(visible(original)).toBe("Pref");
    expect(original.text).toBe("OMML source");
    const long = { text: "trial ".repeat(80) } as Quote;
    expect(preview([long], []).endsWith("…")).toBe(true);
    expect(preview([long, original], ["ref"])).toBe("Pref");
  });
  it("can carry a draft for the same immutable anchor but not after withdrawal, removal or substitution", () => {
    const t = example(),
      next = { ...t, revision_id: "new" };
    const draft = note(a, [b]);
    expect(canRecover(t, t, draft)).toBe(false);
    expect(canRecover(t, next, draft)).toBe(true);
    expect(canRecover(t, { ...next, topic_id: "another" }, draft)).toBe(false);
    for (const point of [a, b]) {
      expect(
        canRecover(
          t,
          {
            ...next,
            findings: t.findings!.filter(
              (f) => f.origin.pin_id !== point.pin_id,
            ),
          },
          draft,
        ),
      ).toBe(false);
      expect(
        canRecover(
          t,
          { ...next, entries: t.entries.filter((e) => e.id !== point.pin_id) },
          draft,
        ),
      ).toBe(false);
      const bad = t.entries.map((e) =>
        e.id !== point.pin_id
          ? e
          : { ...e, material: { ...e.material, evidence_digest: "bad" } },
      );
      expect(canRecover(t, { ...next, entries: bad }, draft)).toBe(false);
    }
  });
});
