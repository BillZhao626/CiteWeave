import { describe, expect, it } from "vitest";
import { canRecover, keyOf, ordered, preview, visible } from "./evolution-data";
import { locate, type Quote } from "./research-data";
import { a, b, example, note } from "./evolution.fixture";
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
