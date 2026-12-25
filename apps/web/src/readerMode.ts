import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "./api";

export function useRuntimeCapabilities() {
  return useQuery({
    queryKey: ["runtime-capabilities"],
    queryFn: async () => unwrap(await api.GET("/v1/runtime-capabilities")),
    staleTime: 30000,
    retry: false,
  });
}
