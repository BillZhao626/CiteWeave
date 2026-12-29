import type { Anchor, Finding } from "./evolution-data";
import type { Entry, Topic, Quote } from "./research-data";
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
export const a = { pin_id: "a", slot: "shared" },
  b = { pin_id: "b", slot: "shared" };
export function note(origin: Anchor, relates: Anchor[] = []): Finding {
  return {
    origin,
    role: "reading",
    relates,
    checked: true,
    review: false,
    text: "interpretation",
  };
}
export function example() {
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
