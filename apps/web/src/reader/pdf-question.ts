import { useMemo } from "react";
import type { Brief } from "./service";
import { useQuery } from "@tanstack/react-query";
import { readTopic, type Topic } from "./research-data";
import type { MarkedPage } from "./pdf-strips";

// A choice while composing. No note, question, coordinates or file data
// travels with the new reading. The route itself only remembers opaque IDs.
export type NextMark = {
  from: string;
  version: string;
  topic: string;
  entry: string;
  page: number;
};

type Visit = Pick<NextMark, "from" | "topic" | "entry"> & { reading: string };

export function afterReceipt(b: Brief, mark?: NextMark) {
  if (
    !mark ||
    !b.request.expected_head ||
    b.request.expected_head !== mark.from ||
    b.request.reply_to ||
    b.request.version_ids.length !== 1 ||
    b.request.version_ids[0] !== mark.version ||
    b.documents[0]?.source.version_id !== mark.version ||
    !b.documents[0].source.review_pages
  )
    return;
  const { from, topic, entry } = mark;
  return { compareArea: { from, topic, entry, reading: b.id } satisfies Visit };
}

const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
// History is an untrusted hint. Use the server's parent, never the URL,
// to decide whether a selected mark belongs to the preceding question.
export function visitFor(b: Brief, state: unknown): Visit | undefined {
  const a = (state as { compareArea?: Partial<Visit> } | null)?.compareArea;
  if (
    !a ||
    b.request.reply_to ||
    !b.request.expected_head ||
    a.reading !== b.id ||
    a.from !== b.request.expected_head ||
    typeof a.topic !== "string" ||
    !uuid.test(a.topic) ||
    typeof a.entry !== "string" ||
    !uuid.test(a.entry)
  )
    return;
  return { reading: b.id, from: a.from, entry: a.entry, topic: a.topic };
}

// readTopic verifies the server's current pins and material digests. A
// replacement at the very same position still has a different entry id.
export function priorMark(
  b: Brief,
  visit: Visit,
  current: Topic,
): MarkedPage | undefined {
  if (
    !current.pdf_areas ||
    current.topic_id !== visit.topic ||
    b.id !== visit.reading ||
    b.request.expected_head !== visit.from ||
    b.request.reply_to ||
    b.request.version_ids.length !== 1
  )
    return;
  return resolveMark(b, current, visit);
}

type Selection = Pick<NextMark, "from" | "topic" | "entry">;

function resolveMark(
  b: Brief,
  current: Topic,
  visit: Selection,
): MarkedPage | undefined {
  const entry = current.entries.find((e) => e.id === visit.entry);
  const source = b.documents[0]?.source;
  if (!entry || !source?.review_pages) return;
  const m = entry.material;
  const g = m.groups[0];
  const area = g?.area;
  if (
    !area ||
    g.role !== "pdf_area" ||
    m.kb_id !== b.kb_id ||
    m.reading_id !== visit.from ||
    source.version_id !== b.request.version_ids[0] ||
    g.source.version_id !== source.version_id ||
    g.source.source_sha256 !== source.source_sha256 ||
    g.source.review_pages !== source.review_pages ||
    area.version_id !== source.version_id ||
    area.source_sha256 !== source.source_sha256
  )
    return;
  return { badge: "A", area, entries: [entry], source };
}

// Observe the same verified snapshot as the research dialog. An earlier
// PUT is a receipt, not proof that its mark still exists after a removal.
export function useMarkTopic(topic?: string, reload = false) {
  return useQuery({
    queryKey: ["reader", "research", "topic", topic],
    queryFn: ({ signal }) => readTopic(topic!, signal),
    enabled: !!topic,
    retry: false,
    gcTime: 0,
    staleTime: Infinity,
    refetchOnMount: reload ? "always" : true,
    refetchOnWindowFocus: "always",
  });
}

export function useCurrentMark(b: Brief | undefined, mark?: Selection) {
  const current = useMarkTopic(mark?.topic);
  const { from, entry, topic } = mark ?? {};
  return useMemo(() => {
    if (
      !b ||
      !entry ||
      !topic ||
      from !== b.id ||
      current.isError ||
      !current.data?.pdf_areas ||
      current.data.topic_id !== topic
    )
      return;
    return resolveMark(b, current.data, { from, entry, topic });
  }, [b, entry, from, topic, current.data, current.isError]);
}
