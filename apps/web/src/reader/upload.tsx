import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Upload,
  X,
  LoaderCircle,
  ShieldCheck,
  CircleCheck,
  FileText,
  ArrowRight,
} from "lucide-react";
import { message, type Doc } from "../api";
import { revisionTargets } from "./review-state";
import type { Version } from "./service";
import { useRuntimeCapabilities } from "../readerMode";
import { canRetryLocal, RetryLocal } from "../retry-local";
import {
  fitsUpload,
  supportedExtensions,
  uploadDocument,
} from "../upload-document";
import { exampleFiles, trials, type ExampleSet } from "./examples";

type Entry = {
  key: string;
  file: File;
  sha?: string;
  id?: string;
  error?: string;
  pending?: boolean;
  reused?: boolean;
};
const phases: Record<string, string> = {
  PENDING: "排队中",
  PARSING: "解析正文",
  CHUNKING: "定位段落",
  EMBEDDING: "向量编码",
  INDEXING: "建立索引",
  RETRY_WAIT: "等待重试",
  READY: "可阅读",
  FAILED_FINAL: "处理失败",
};

function findExample(docs: Doc[], file: File, sha: string) {
  const matches = docs
    .flatMap((d) => d.versions)
    .filter(
      ({ version }) =>
        version.source_sha256 === sha &&
        version.filename === file.name &&
        version.license === "local-review-only",
    );
  // Reopen an existing failure too. Replaying its upload key cannot create
  // a fresh attempt. Prefer existing results and in-flight work.
  return (
    matches.find(
      ({ version, job }) =>
        version.status === "READY" && job.status === "READY",
    ) ??
    matches.find(({ version }) => version.status !== "FAILED_FINAL") ??
    matches[0]
  )?.version.id;
}

export function ReaderUpload({
  kb,
  docs,
  close,
  useFiles,
  preview = false,
  collection = "library",
  destination,
  retryDocs,
}: {
  kb: string;
  docs: Doc[];
  close: () => void;
  useFiles: (ids: string[], question?: string) => void;
  preview?: boolean;
  collection?: ExampleSet;
  destination?: () => Promise<{ id: string; docs: Doc[] }>;
  retryDocs?: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [pageMode, setPageMode] = useState(false);
  const [base, chooseBase] = useState<Version>();
  const [queued, setItems] = useState<Entry[]>([]);
  const [examples, chooseExamples] = useState(!!destination || preview);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [over, hover] = useState(false);
  const lock = useRef(false);
  const query = useQueryClient();
  const capabilities = useRuntimeCapabilities();
  const existing = docs.flatMap((d) => d.versions);
  const sample = trials[collection];
  const { size: sampleSize, question: sampleQuestion } = sample;
  const originals = useQuery({
    queryKey: ["reader", "examples", collection],
    queryFn: ({ signal }) => exampleFiles({ signal }, collection),
    enabled: examples,
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
  const items: Entry[] =
    examples && !queued.length
      ? (originals.data ?? []).map(({ file, sha }) => {
          const same = findExample(docs, file, sha);
          const key =
            "reading-sample-" +
            (capabilities.data?.word_ingestion_profile ?? "docx-structure-v2") +
            "-" +
            sha;
          return { key, file, sha, id: same, reused: !!same };
        })
      : queued;
  const editable = !sending && !items.some((x) => x.id);
  const mayRevise =
    !!capabilities.data?.reading_pdf_revisions &&
    !!capabilities.data.reading_pdf_areas &&
    pageMode &&
    !examples &&
    !destination &&
    queued.length === 1 &&
    /\.pdf$/i.test(queued[0].file.name);
  const targets = mayRevise ? revisionTargets(docs, kb) : [];
  const stale =
    !!base && !targets.some(({ v, pending }) => !pending && v.id === base.id);
  const failed = items.some((x) => !!x.error);
  // A retry must reuse the original intent and key, even if the first
  // response was lost and the active edition is now different.
  const unsafe = !!base && (!mayRevise || (stale && !failed));
  const prepare = (files: FileList | null) => {
    if (!files?.length || !editable) return;
    const queue = Array.from(files);
    setItems([]);
    setPageMode(false);
    chooseBase(undefined);
    if (queue.length > 4) {
      setError("每次最多选择 4 份资料。");
      return;
    }
    if (queue.some((f) => !fitsUpload(f, true))) {
      setError(
        "请选择非空 PDF、DOCX、XLSX（单份最多 32 MB）或 UTF-8 的 TXT、Markdown（单份最多 4 MB）。",
      );
      return;
    }
    setError("");
    setItems(queue.map((file) => ({ file, key: crypto.randomUUID() })));
  };
  function update(row: Entry, patch: Partial<Entry>) {
    setItems((xs) =>
      (xs.length ? xs : items).map((x) =>
        x.key === row.key ? { ...x, ...patch } : x,
      ),
    );
  }
  const send = async () => {
    if (lock.current || !items.length || !capabilities.data || unsafe) return;
    lock.current = true;
    setSending(true);
    setError("");
    try {
      let target = kb;
      let batch = items;
      if (destination) {
        if (
          !examples ||
          items.length !== sampleSize ||
          items.some((row) => !row.sha)
        )
          return;
        const library = await destination();
        target = library.id;
        batch = items.map((row) => {
          const id = row.sha && findExample(library.docs, row.file, row.sha);
          return id
            ? { ...row, id, reused: true, pending: false, error: undefined }
            : row;
        });
        if (library.docs.length + batch.filter((row) => !row.id).length > 10) {
          setError("示例库已满。请在其他知识库中试读。");
          return;
        }
        setItems(batch);
      }
      for (const row of batch) {
        if (row.id) continue;
        update(row, { pending: true, error: undefined });
        try {
          const data = await uploadDocument({
            file: row.file,
            id: target,
            license: "local-review-only",
            key: row.key,
            reviewPages: pageMode,
            documentId: base?.document_id,
            revisionOf: base?.id,
            wordProfile: capabilities.data.word_ingestion_profile,
          });
          if (
            base &&
            (data.version.document_id !== base.document_id ||
              data.version.kb_id !== kb ||
              data.version.sequence <= base.sequence)
          )
            throw Error("pdf_revision_receipt");
          update(row, { id: data.version.id, pending: false });
          void query.invalidateQueries({ queryKey: ["documents", target] });
        } catch (reason) {
          if (base)
            void query.invalidateQueries({ queryKey: ["documents", target] });
          update(row, { pending: false, error: message(reason) });
        }
      }
    } catch (reason) {
      setError(message(reason));
    } finally {
      setSending(false);
      lock.current = false;
    }
  };
  const rows = items.map((x) => {
    const v = existing.find((v) => v.version.id === x.id);
    const state = v?.job.status;
    const ready = state === "READY" && v?.version.status === "READY";
    const description =
      x.error ??
      (x.pending
        ? "上传中"
        : !x.id
          ? "等待确认"
          : ready
            ? x.reused
              ? "已在资料库"
              : "可阅读"
            : state && state !== "READY"
              ? (phases[state] ?? "处理中")
              : "正在核对版本");
    return {
      ...x,
      ready,
      failure:
        v &&
        canRetryLocal(v) &&
        docs.some((d) => d.versions[0]?.version.id === v.version.id)
          ? v
          : undefined,
      description,
      bad: !!x.error || state === "FAILED_FINAL",
    };
  });
  const ids = rows.flatMap((x) => (x.id && x.ready ? [x.id] : []));
  const left = items.filter((x) => !x.id).length;
  const allSent = items.length > 0 && left === 0;
  const full = examples && left > 0 && docs.length + left > 10;
  const pickOne = pageMode && items.length > 1;
  const allFailed = allSent && rows.every((row) => row.bad);
  return (
    <dialog
      className="rd-pick rd-import"
      ref={showImport}
      aria-label="添加参考资料"
      onCancel={(e) => {
        e.preventDefault();
        if (!sending) close();
      }}
    >
      <div>
        <header className="rd-section-head">
          <h2>{examples ? sample.title : "添加参考资料"}</h2>
          <button
            className="rd-icon"
            disabled={sending}
            aria-label="关闭添加资料"
            onClick={close}
          >
            <X size={18} />
          </button>
        </header>
        <p className="rd-file-note">
          {destination
            ? `${sampleSize} 份原创虚构的 Word 文档。确认后创建或复用“${sample.name}”示例库，已有相同原件会直接复用。`
            : examples
              ? "河岸书房 · 两份原创虚构的 Word 文档。确认后添加到当前资料库，已有相同示例会直接复用。"
              : pageMode
                ? pickOne
                  ? "可一起添加。请从已就绪的文件中选择一份开始阅读。"
                  : "处理完成后即可打开原页，核查图表与公式。"
                : "选入 1 至 4 份有权阅读的文件，处理完成后即可总结或比较。"}
        </p>
        <input
          hidden
          type="file"
          ref={input}
          accept={supportedExtensions}
          multiple
          aria-label="上传文档文件"
          disabled={!editable || examples}
          onChange={(e) => {
            prepare(e.target.files);
            e.target.value = "";
          }}
        />
        {examples && (
          <>
            <div className="rd-example-question">
              <span>{sample.intro}</span>
              <strong>{sampleQuestion}</strong>
            </div>
            {originals.isPending && <p role="status">正在核对示例原件…</p>}
            {originals.isError && (
              <p role="alert">无法核对示例文件。请重新打开或选择自己的资料。</p>
            )}
            {full && (
              <p role="alert">
                资料库最多放 10 份文档，空间不足。请在新资料库中试读。
              </p>
            )}
          </>
        )}
        {editable && !examples && (
          <button
            type="button"
            className="rd-drop"
            data-over={over}
            onDragOver={(e) => {
              e.preventDefault();
              hover(true);
            }}
            onDragLeave={() => hover(false)}
            onDrop={(e) => {
              e.preventDefault();
              hover(false);
              prepare(e.dataTransfer.files);
            }}
            onClick={() => input.current?.click()}
          >
            <Upload size={22} />
            <strong>
              {items.length ? "重新选择文件" : "拖入文件或点此选择"}
            </strong>
            <span>
              PDF、Word、Excel 最多 32 MB · UTF-8 的 TXT、Markdown 最多 4 MB
            </span>
          </button>
        )}
        {!destination && !queued.length && !sending && (
          <button
            type="button"
            className="rd-inline rd-example-choice"
            onClick={() => {
              setError("");
              chooseExamples(!examples);
            }}
          >
            {examples ? "改用自己的文件" : "试读两份会议纪要"}
            <ArrowRight size={14} />
          </button>
        )}
        {!!capabilities.data?.reading_pdf_areas &&
          !examples &&
          queued.some((r) => /\.pdf$/i.test(r.file.name)) && (
            <label className="rd-file-note rd-page-choice">
              <input
                type="checkbox"
                checked={pageMode}
                disabled={!editable || queued.some((r) => !!r.error)}
                onChange={(e) => {
                  chooseBase(undefined);
                  setPageMode(e.target.checked);
                }}
              />
              <span>
                <strong>PDF 原页研究</strong>
                对本批 PDF
                生效。可按原词查页、框选和记录判断。逐份阅读，不自动作答。导入后不能切换。
              </span>
            </label>
          )}
        {mayRevise && (targets.length > 0 || base) && !allSent && (
          <div className="rd-revision">
            <label>
              <strong>这份 PDF 与已有资料的关系</strong>
              <select
                aria-label="修订哪份资料"
                value={base?.id ?? ""}
                disabled={!editable || failed}
                onChange={(e) =>
                  chooseBase(
                    targets.find((x) => !x.pending && x.v.id === e.target.value)
                      ?.v,
                  )
                }
              >
                <option value="">作为独立资料添加</option>
                {base && !targets.some((x) => x.v.id === base.id) && (
                  <option value={base.id} disabled>
                    原选择已变化 · {base.filename} · v{base.sequence}
                  </option>
                )}
                {targets.map(({ v, pending }) => (
                  <option key={v.id} value={v.id} disabled={pending}>
                    修订 {v.filename} · v{v.sequence} ·{" "}
                    {v.source_sha256.slice(0, 8)}
                    {pending ? " · 处理中" : ""}
                  </option>
                ))}
              </select>
            </label>
            {base ? (
              <p>
                <a
                  className="rd-inline"
                  href={"/v1/document-versions/" + base.id + "/content"}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  核对 v{base.sequence} 原件
                </a>{" "}
                新版就绪后成为当前版本。旧标记和判断仍保留在原版上。
              </p>
            ) : (
              <p>仅在确认是同一份资料的修订时关联。文件同名也可以各自保存。</p>
            )}
          </div>
        )}
        {unsafe && !allSent && !sending && (
          <p role="alert">原选择已变化。请确认当前可用的资料后再提交。</p>
        )}
        {base && allSent && ids.length > 0 && (
          <p className="rd-file-note" role="status">
            新版已就绪。请打开新版，把影响判断的原文标记收录到原议题。
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <ul className="rd-import-list" aria-live="polite">
          {rows.map((row) => (
            <li key={row.key} data-bad={row.bad} data-ready={row.ready}>
              {row.ready ? (
                <CircleCheck size={17} />
              ) : !row.bad && (row.pending || row.id) ? (
                <LoaderCircle className="rd-spin" size={17} />
              ) : (
                <FileText size={17} />
              )}
              <strong>{row.file.name}</strong>
              <span>{row.description}</span>
              {pickOne && allSent && row.ready && row.id && (
                <button
                  type="button"
                  className="rd-small"
                  aria-label={`打开 ${row.file.name}`}
                  disabled={sending}
                  onClick={() => {
                    if (row.id) useFiles([row.id]);
                  }}
                >
                  打开 <ArrowRight size={14} />
                </button>
              )}
              {row.failure && (
                <RetryLocal
                  key={row.failure.version.id}
                  item={row.failure}
                  disabled={sending}
                  onSuccess={(next) =>
                    update(row, {
                      id: next.version.id,
                      reused: false,
                      pending: false,
                      error: undefined,
                    })
                  }
                />
              )}
            </li>
          ))}
        </ul>
        {retryDocs && (
          <p role="alert">
            无法核对资料处理进度。{" "}
            <button className="rd-inline" onClick={retryDocs}>
              重试
            </button>
          </p>
        )}
        {capabilities.isError && (
          <p role="alert">无法核对资料处理能力。请稍后再试。</p>
        )}
        <p className="rd-file-note">
          <ShieldCheck size={16} />
          本入口仅在本机处理，原文不会发送给外部模型。
        </p>
        <div className="rd-import-controls">
          <button className="rd-small" disabled={sending} onClick={close}>
            {items.some((x) => x.id)
              ? destination
                ? "返回首页"
                : "返回导读"
              : "取消"}
          </button>
          {items.some((x) => !x.id) && (
            <button
              disabled={sending || !capabilities.data || full || unsafe}
              className="rd-confirm"
              onClick={send}
            >
              {sending
                ? "正在添加…"
                : items.some((x) => x.error)
                  ? "重试未完成的上传"
                  : destination
                    ? "确认使用示例库"
                    : base
                      ? "确认添加修订版"
                      : "确认添加 " + left + " 份"}
            </button>
          )}
          {!rows.some((x) => x.failure) &&
            (allFailed || (destination && rows.some((x) => x.bad && x.id))) && (
              <p role="alert">资料处理失败。可从“管理资料”查看原因。</p>
            )}
          {allSent &&
            !pickOne &&
            !allFailed &&
            !(destination && rows.some((x) => x.bad)) && (
              <button
                disabled={
                  sending ||
                  !ids.length ||
                  (examples &&
                    ids.length !== sampleSize &&
                    !rows.some((x) => x.bad))
                }
                className="rd-confirm"
                onClick={() =>
                  useFiles(
                    ids,
                    examples && ids.length === sampleSize
                      ? sampleQuestion
                      : undefined,
                  )
                }
              >
                {examples && !rows.some((x) => x.bad)
                  ? ids.length === sampleSize
                    ? "开始对读"
                    : "正在处理 " + ids.length + " / " + sampleSize
                  : ids.length
                    ? base
                      ? "打开修订版"
                      : "使用已就绪的 " + ids.length + " 份"
                    : "正在处理资料"}
                <ArrowRight size={14} />
              </button>
            )}
        </div>
      </div>
    </dialog>
  );
}

function showImport(dialog: HTMLDialogElement | null) {
  if (dialog && !dialog.open) dialog.showModal();
}
