import { useEffect, useRef, useState } from "react";
import type { RenderTask } from "pdfjs-dist";
import { ArrowUpRight } from "lucide-react";
import { containsDetail } from "../pdf-ink";
import type { Band } from "./page-passages";
import type { Side } from "./page-originals";

// A viewport into another page, not a selectable quote. Editing requires
// actually opening that page in the full viewer and choosing a region.
export function RelatedPage({
  side,
  region,
  jump,
  disabled,
}: {
  side: Side;
  region: Band;
  jump: () => void;
  disabled: boolean;
}) {
  const image = useRef<HTMLCanvasElement>(null);
  const [status, show] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => {
    const abort = new AbortController(),
      { signal } = abort;
    let task: RenderTask | undefined;
    const canvas = image.current!;
    void (async () => {
      const { open, url, file } = side;
      const doc = await open(url, signal, file.source_sha256, file.page_count);
      const p = await doc.getPage(region.page);
      signal.throwIfAborted();
      const { left, right, top, bottom } = region;
      const base = p.getViewport({ scale: 1 });
      const scale = Math.min(
        3,
        (1600 * 10000) / ((right - left) * base.width),
        (980 * 10000) / ((bottom - top) * base.height),
      );
      const v = p.getViewport({ scale });
      // Render in the physical page coordinate system, clipped at the
      // output canvas. No inferred text is substituted for formulae.
      canvas.width = Math.ceil((v.width * (right - left)) / 10000);
      canvas.height = Math.ceil((v.height * (bottom - top)) / 10000);
      task = p.render({
        canvas,
        viewport: v,
        transform: [
          1,
          0,
          0,
          1,
          (-v.width * left) / 10000,
          (-v.height * top) / 10000,
        ],
      });
      await task.promise;
      signal.throwIfAborted();
      const ctx = canvas.getContext("2d");
      if (
        !ctx ||
        !containsDetail(
          canvas.width,
          canvas.height,
          [],
          (x, y, w, h) => ctx.getImageData(x, y, w, h).data,
        )
      )
        throw Error("preview_blank");
      show("ready");
    })().catch(() => {
      if (!signal.aborted) show("failed");
    });
    return () => {
      abort.abort();
      task?.cancel();
    };
  }, [region, side]);
  return (
    <button
      type="button"
      className="du-related"
      data-state={status}
      disabled={disabled}
      aria-label={"打开提及该编号的第 " + region.page + " 页"}
      onClick={jump}
    >
      <span>
        正文提及 · 第 {region.page} 页{" "}
        <b>
          {status === "failed" ? "预览不可用，查看原页" : "在原页中查看"}
          <ArrowUpRight size={14} />
        </b>
      </span>
      <span>
        {status === "loading" && "读取原页…"}
        <canvas ref={image} hidden={status !== "ready"} />
      </span>
    </button>
  );
}
