import { api, unwrap } from "../api";

export const exampleQuestion = "这次跟上次比，主要改了什么？";

export type ExampleSet = "library" | "project";
export const projectQuestion = "这次会议主要定了什么？还有什么没定？";
export const setSize = (collection: ExampleSet) =>
  collection === "project" ? 4 : 2;

// Carry version identities, never an answer or assumed source roles. Resolve
// current READY status in the reader before allowing these selections.
export function firstPair(state: unknown, kb: string) {
  if (
    !state ||
    typeof state !== "object" ||
    !("exampleKb" in state) ||
    state.exampleKb !== kb ||
    !("exampleIds" in state)
  )
    return null;
  const ids = state.exampleIds;
  const collection = "exampleSet" in state ? state.exampleSet : "library";
  if (collection !== "library" && collection !== "project") return null;
  if (
    !Array.isArray(ids) ||
    ids.length !== setSize(collection) ||
    new Set(ids).size !== ids.length ||
    !ids.every((id): id is string => typeof id === "string" && !!id)
  )
    return null;
  return { turn: "", ids, order: ids, trial: true, collection };
}

export async function exampleFiles(
  { signal }: { signal: AbortSignal },
  collection: ExampleSet = "library",
) {
  const data = unwrap(
    await api.GET("/v1/reading-examples", {
      signal,
      params: { query: { collection } },
    }),
  );
  if (
    data.length !== setSize(collection) ||
    new Set(data.map((d) => d.source_sha256)).size !== data.length ||
    new Set(data.map((d) => d.filename)).size !== data.length
  )
    throw Error("incomplete_examples");
  return Promise.all(
    data.map(async (original) => {
      if (
        !/^[^/\\]+\.docx$/iu.test(original.filename) ||
        !original.content_base64 ||
        original.content_base64.length > 65536
      )
        throw Error("invalid_example");
      const bytes = Uint8Array.from(atob(original.content_base64), (s) =>
        s.charCodeAt(0),
      );
      const hash = await crypto.subtle.digest("SHA-256", bytes);
      const sha = Array.from(new Uint8Array(hash), (v) =>
        v.toString(16).padStart(2, "0"),
      ).join("");
      if (sha !== original.source_sha256) throw Error("example_mismatch");
      const file = new File([bytes], original.filename, {
        type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      });
      return { file, sha };
    }),
  );
}
