import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { verifiedTopic, type Topic } from "./research-data";
import { compareLimit } from "./pdf-strips";

export type ReadingPair = components["schemas"]["PairedReading"];
export type PairRequest = components["schemas"]["SavePair"];
const path = "/v1/research-pairs/{topic_id}";

export function hasUpdates(
  text: Topic,
  figures: Topic | undefined,
  ids: string[],
) {
  return (
    text.entries.some((e) => e.updates.length) ||
    !!figures?.entries.some((e) => ids.includes(e.id) && e.updates.length)
  );
}

export function assertIdentity(
  topicId: string,
  v: ReadingPair,
  edit?: PairRequest,
) {
  const right = v.figures;
  const ids = v.selections;
  if (
    v.text.topic_id !== topicId ||
    v.text.pdf_areas ||
    !v.text.entries.length ||
    v.text.pins !== v.text.entries.length ||
    (v.status !== "empty" && !v.revision_id) ||
    (v.checked && v.status !== "recorded")
  )
    throw Error("invalid_pair");
  if (v.status === "recorded" || v.status === "recheck") {
    if (
      !right?.pdf_areas ||
      right.topic_id === topicId ||
      !v.note?.trim() ||
      !ids.length ||
      ids.length > compareLimit ||
      new Set(ids).size !== ids.length ||
      ids.some((id) => !right.entries.some((e) => e.id === id)) ||
      (v.status === "recorded" && hasUpdates(v.text, right, ids))
    )
      throw Error("invalid_pair_evidence");
  } else if (right || v.note || ids.length) throw Error("unexpected_pair_note");
  if (!edit || edit.operation_id !== v.revision_id) return;
  const x = edit.change;
  if (x.kind === "unpair") {
    if (v.status !== "empty") throw Error("pair_not_removed");
  } else if (
    v.status === "unavailable" ||
    v.text.revision_id !== edit.text_revision_id ||
    right?.topic_id !== x.figure_topic_id ||
    right.revision_id !== x.figure_revision_id ||
    v.note !== x.note.trim() ||
    v.checked !== x.checked ||
    ids.length !== x.selections.length ||
    ids.some((id, i) => id !== x.selections[i])
  )
    throw Error("unexpected_pair_save");
}

async function checked(topic_id: string, v: ReadingPair, edit?: PairRequest) {
  assertIdentity(topic_id, v, edit);
  await verifiedTopic(v.text);
  if (v.figures) await verifiedTopic(v.figures);
  return v;
}
export async function getPair(topic_id: string, signal: AbortSignal) {
  return checked(
    topic_id,
    unwrap(
      await api.GET(path, {
        cache: "no-store",
        signal,
        params: { path: { topic_id } },
      }),
    ),
  );
}
export async function putPair(topic_id: string, body: PairRequest) {
  return checked(
    topic_id,
    unwrap(
      await api.PUT(path, {
        cache: "no-store",
        body,
        params: { path: { topic_id } },
      }),
    ),
    body,
  );
}
