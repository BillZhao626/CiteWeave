import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { api, ApiError, type Doc, message, unwrap } from "./api";

type Import = Doc["versions"][number];

// This only controls the affordance. The server verifies the source, profile,
// workspace and current sequence under the ordinary upload lock.
export function canRetryLocal(item: Import) {
  const { version, job } = item;
  const info = version.source_metadata;
  return (
    version.status === "FAILED_FINAL" &&
    job.status === "FAILED_FINAL" &&
    job.kind === "ingest" &&
    version.license === "local-review-only" &&
    version.profile?.provider_outbound === false &&
    (!info ||
      (info.kind === "UNCLASSIFIED" &&
        info.registration === "UNCLASSIFIED" &&
        !info.version_label &&
        !info.publisher &&
        !info.source_url &&
        !info.source_manifest_sha256 &&
        !info.catalogue_status))
  );
}

export function RetryLocal({
  item,
  disabled,
  onSuccess,
}: {
  item: Import;
  disabled?: boolean;
  onSuccess?: (replacement: Import) => void;
}) {
  const cache = useQueryClient();
  const lock = useRef(false);
  const [waiting, wait] = useState(false);
  const [error, report] = useState("");
  const { version, job } = item;
  if (!canRetryLocal(item)) return null;
  const retry = async () => {
    if (lock.current || disabled) return;
    lock.current = true;
    wait(true);
    report("");
    try {
      const next = unwrap(
        await api.POST(
          "/v1/knowledge-bases/{kb_id}/document-versions/{version_id}/retry",
          {
            params: { path: { kb_id: version.kb_id, version_id: version.id } },
          },
        ),
      );
      const v = next.version;
      if (
        v.document_id !== version.document_id ||
        v.kb_id !== version.kb_id ||
        v.source_sha256 !== version.source_sha256 ||
        v.license !== version.license ||
        v.filename !== version.filename ||
        v.sequence !== version.sequence + 1 ||
        v.id === version.id ||
        next.job.document_version_id !== v.id
      )
        throw Error("unexpected_recovery");
      onSuccess?.(next);
      await cache.invalidateQueries({ queryKey: ["documents", version.kb_id] });
    } catch (reason) {
      report(
        reason instanceof ApiError && reason.status < 500
          ? message(reason)
          : "尚未确认处理结果。再次点击可核对同一次操作。",
      );
    } finally {
      wait(false);
      lock.current = false;
    }
  };
  return (
    <div className="cw-retry-local">
      <div>
        {job.attempt}{" "}
        次处理未成功。请检查原件和本机服务，修复后可用原件重试。失败的 v
        {version.sequence} 将保留。
      </div>
      <button
        type="button"
        className="text-button"
        disabled={waiting || disabled}
        onClick={() => void retry()}
        aria-label={
          "重新处理 " + version.filename + "，创建 v" + (version.sequence + 1)
        }
      >
        <RotateCcw size={14} />
        {waiting ? "正在核对…" : "重新处理 · 创建 v" + (version.sequence + 1)}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
