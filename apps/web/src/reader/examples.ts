import { api, unwrap } from "../api";

export const exampleQuestion = "这次跟上次比，主要改了什么？";

// Carry only the identities of the two confirmed versions. Reader still verifies
// both are READY in this library. Existing answers always use their own request.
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
  if (
    !Array.isArray(ids) ||
    ids.length !== 2 ||
    ids[0] === ids[1] ||
    !ids.every((id): id is string => typeof id === "string" && !!id)
  )
    return null;
  return { turn: "", ids, order: ids, trial: true };
}

export async function exampleFiles({ signal }: { signal: AbortSignal }) {
  const data = unwrap(await api.GET("/v1/reading-examples", { signal }));
  if (data.length !== 2 || new Set(data.map((d) => d.source_sha256)).size !== 2)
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
