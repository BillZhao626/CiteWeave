import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { validateSource } from "./pdf-area-data";
import type { Brief } from "./service";

export type Lead = components["schemas"]["PageLead"];
type Result = components["schemas"]["PageLeads"];

export function shortcuts(question: string) {
  return Array.from(
    new Set(question.match(/[A-Za-z0-9]+(?:[-._/][A-Za-z0-9]+)*/g)),
  )
    .filter((t) => t.length >= 2 && t.length <= 32)
    .slice(0, 5);
}

export function verifiedLeads(b: Brief, data: Result) {
  const s = b.documents[0].source,
    total = validateSource(s);
  const allowed = new Set(shortcuts(b.request.question));
  const pages = new Set<number>();
  if (
    b.documents.length !== 1 ||
    b.request.version_ids.length !== 1 ||
    b.request.version_ids[0] !== s.version_id ||
    data.reading_id !== b.id ||
    data.version_id !== s.version_id ||
    data.source_sha256 !== s.source_sha256 ||
    !Array.isArray(data.locations) ||
    data.locations.length > 3
  )
    throw Error("invalid_pdf_leads");
  for (const item of data.locations) {
    if (
      !Number.isSafeInteger(item.page) ||
      item.page < 1 ||
      item.page > total ||
      pages.has(item.page) ||
      !Number.isSafeInteger(item.y) ||
      item.y < 0 ||
      item.y > 10000 ||
      (item.label !== null &&
        (typeof item.label !== "string" ||
          !/^[图表][0-9]{1,5}(?:\.[0-9]{1,5})?$/.test(item.label))) ||
      !Array.isArray(item.terms) ||
      (!item.label && !item.terms.length) ||
      item.terms.some((t) => !allowed.has(t)) ||
      new Set(item.terms).size !== item.terms.length
    )
      throw Error("invalid_pdf_lead");
    pages.add(item.page);
  }
  return data.locations;
}

export async function leadsFor(b: Brief, signal: AbortSignal) {
  const data = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/pdf-leads",
      {
        cache: "no-store",
        params: { path: { kb_id: b.kb_id, turn_id: b.id } },
        signal,
      },
    ),
  );
  return verifiedLeads(b, data);
}

export function nextPlaces(locations: Lead[], start: number) {
  // A new click must not change the shortlist or turn this hint into
  // a history selection. Only the initial place in this turn is set aside.
  return locations.filter((h) => h.page !== start).slice(0, 2);
}
