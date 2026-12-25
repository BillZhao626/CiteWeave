import { useQuery } from "@tanstack/react-query";
import { api, listDocs, unwrap } from "../api";

export async function newLibrary(
  name: string,
  description: string,
  key: string,
) {
  return unwrap(
    await api.POST("/v1/knowledge-bases", {
      body: { name, description },
      params: { header: { "idempotency-key": key } },
    }),
  );
}

export function useReaderDocs(kbId: string) {
  return useQuery({
    enabled: !!kbId,
    queryKey: ["documents", kbId],
    queryFn: () => listDocs(kbId),
    refetchInterval: (query) =>
      query.state.data?.some((d) =>
        d.versions.some(
          (v) => !["READY", "FAILED_FINAL"].includes(v.job.status),
        ),
      )
        ? 1800
        : false,
  });
}
