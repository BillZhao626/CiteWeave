import { useQuery } from "@tanstack/react-query";
import { BookOpenCheck, LoaderCircle, Info } from "lucide-react";
import { preview } from "./preview";
import { api, unwrap } from "../api";

function settled(signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", cancel);
      resolve();
    }, 350);
    signal.addEventListener("abort", cancel, { once: true });
  });
}

// Selection is an explicit local read. Only counts leave the API at this stage.
// The actual submit never trusts the preview to authorize or compose a reading.
export function Coverage({
  kb,
  ids,
  byTable,
}: {
  kb: string;
  ids: string[];
  byTable?: boolean;
}) {
  const check = useQuery({
    queryKey: ["reader", kb, "coverage", ids],
    queryFn: async ({ signal }) => {
      await settled(signal);
      const result = unwrap(
        await preview(signal, () =>
          api.POST("/v1/knowledge-bases/{kb_id}/readings/coverage", {
            params: { path: { kb_id: kb } },
            body: { version_ids: ids },
          }),
        ),
      );
      if (
        result.length !== ids.length ||
        result.some((x, i) => x.version_id !== ids[i])
      )
        throw new Error("reading_preview_mismatch");
      return result;
    },
    retry: false,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  if (!check.data)
    return (
      <span
        className="rd-coverage"
        aria-live="polite"
        data-phase={check.isError ? "missing" : "loading"}
      >
        {check.isError ? (
          <>
            <Info size={13} />
            提交时重新核查范围
          </>
        ) : (
          <>
            <LoaderCircle className="rd-spin" size={13} /> 正在核对所选资料
          </>
        )}
      </span>
    );
  const blocks = check.data.reduce((n, r) => n + r.paragraphs, 0);
  const headings = check.data.reduce((n, r) => n + r.headings, 0);
  const grids = check.data.reduce((n, r) => n + r.readable_tables, 0);
  const tables = check.data.reduce((n, r) => n + r.table_blocks, 0);
  const gaps = check.data.reduce((n, r) => n + r.gaps, 0);
  return (
    <span className="rd-coverage" aria-live="polite" data-phase="ready">
      <BookOpenCheck size={14} />{" "}
      {blocks || !grids ? blocks.toLocaleString("zh-CN") + " 个正文块" : ""}
      {grids ? (blocks ? " · " : "") + grids + " 张可查表格" : ""}
      {headings ? " · " + headings + " 个标题" : ""}
      {Boolean((!grids && tables) || gaps) && (
        <span className="rd-coverage-limit">
          {tables && !grids ? (byTable ? "表格可另选对照" : "表格未纳入") : ""}
          {tables && !grids && gaps ? " · " : ""}
          {gaps ? gaps + " 处解析提示" : ""}
        </span>
      )}
    </span>
  );
}
