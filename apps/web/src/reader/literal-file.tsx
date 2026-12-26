import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { originalHash, type Ref } from "./service";

type Input = { index: Ref; expected: string };
type Original = { values: string[]; anchor: number };
const radius = 12;

async function read(
  { index, expected }: Input,
  signal: AbortSignal,
): Promise<Original> {
  const path = index.block_id.match(
    /^source\.(?:md|txt):\/line\[([1-9]\d*)\]$/u,
  );
  if (!path || index.location !== "第 " + path[1] + " 行")
    throw new Error("invalid_line");
  const anchor = Number(path[1]) - 1;
  const response = await fetch(
    "/v1/document-versions/" +
      encodeURIComponent(index.version_id) +
      "/content",
    {
      signal,
      cache: "no-store",
      mode: "same-origin",
      redirect: "error",
    },
  );
  if (!response.ok) throw new Error("missing_source");
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength > 4 * 1024 * 1024) throw new Error("source_too_large");
  const hash = Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    (x) => x.toString(16).padStart(2, "0"),
  ).join("");
  if (hash !== expected) throw new Error("wrong_source");
  // Strip an initial UTF-8 BOM after verifying the original bytes. Suppress
  // the artificial final empty string produced by a trailing line ending.
  const values = new TextDecoder("utf-8", { fatal: true })
    .decode(bytes)
    .split(/\r\n?|\n/u);
  if (values.at(-1) === "") values.pop();
  if (
    values[anchor] === undefined ||
    (await originalHash(values[anchor])) !== index.text_sha256
  )
    throw new Error("wrong_line");
  return { values, anchor };
}

// A keyed remount drops all original bytes on close or source/line change.
export function LiteralFile({ index, expected }: Input) {
  const key = [
    index.version_id,
    index.block_id,
    index.location,
    index.text_sha256,
    expected,
  ].join("|");
  return <LinePane key={key} index={index} expected={expected} />;
}

function LinePane({ index, expected }: Input) {
  const [data, setData] = useState<Original | null>();
  const [center, setCenter] = useState<number>();
  const pane = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const control = new AbortController();
    void read({ index, expected }, control.signal)
      .then((d) => {
        if (!control.signal.aborted) setData(d);
      })
      .catch(() => {
        if (!control.signal.aborted) setData(null);
      });
    return () => control.abort();
  }, [index, expected]);
  useEffect(() => {
    const view = pane.current;
    if (!view || !data) return;
    const row = view.querySelector('[data-center="true"]');
    if (row)
      view.scrollTop = Math.max(
        0,
        view.scrollTop +
          row.getBoundingClientRect().top -
          view.getBoundingClientRect().top -
          view.clientHeight / 3,
      );
  }, [data, center]);
  if (data === null)
    return <p role="alert">无法核对原文件和引用行。请重新打开对应版本。</p>;
  if (!data)
    return (
      <div className="rd-loading" role="status">
        正在核对原文件与行号…
      </div>
    );
  const { values, anchor } = data;
  const focus = center ?? anchor;
  const start = Math.max(0, focus - radius);
  const end = Math.min(values.length, focus + radius + 1);
  return (
    <>
      <div className="rd-lines-label">
        已核对原文件与第 {anchor + 1} 行 · 按原样显示，含未用于回答的内容
      </div>
      <div
        className="rd-lines"
        tabIndex={0}
        aria-label="原文件逐行核查"
        ref={pane}
      >
        {values.slice(start, end).map((value, n) => {
          const i = n + start;
          return (
            <div
              className="rd-line"
              key={i}
              data-center={i === focus}
              data-quoted={i === anchor}
            >
              <span>{i + 1}</span>
              {i === anchor ? <mark>{value}</mark> : <code>{value}</code>}
            </div>
          );
        })}
      </div>
      <footer>
        <div className="rd-page-nav">
          <button
            disabled={!start}
            onClick={() => setCenter(Math.max(0, start - radius))}
          >
            <ChevronLeft size={14} />
            前文
          </button>
          <button
            disabled={center === undefined}
            onClick={() => setCenter(undefined)}
          >
            回到引用
          </button>
          <button
            disabled={end === values.length}
            onClick={() =>
              setCenter(Math.min(values.length - 1, end + radius - 1))
            }
          >
            后文
            <ChevronRight size={14} />
          </button>
        </div>
        <span className="rd-lines-range">
          {start + 1}–{end} / {values.length} 行
        </span>
      </footer>
    </>
  );
}
