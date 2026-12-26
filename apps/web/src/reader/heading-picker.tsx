import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileSearch, LoaderCircle, RotateCcw, X } from "lucide-react";
import { inspectHeaders, type ReadingTag } from "./reading-headings";
import { explain, type Version } from "./service";
import { matchesGroup, type Check } from "./saved-group";
import "./heading-picker.css";

export function HeadingPicker({
  kb,
  files,
  close,
  confirm,
  saved,
  verify,
}: {
  kb: string;
  files: Version[];
  close: () => void;
  saved?: Check[];
  verify?: () => Promise<boolean>;
  confirm: (tags: ReadingTag[], initialId?: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const box = dialog.current!;
    box.showModal();
    return () => box.close();
  }, []);
  const ids = files.map((v) => v.id);
  const [omitted, omit] = useState<string[]>([]);
  const [initialId, startWith] = useState("");
  const probe = useQuery({
    queryKey: ["reader-openings", kb, ids],
    queryFn: ({ signal }) => inspectHeaders(kb, ids, signal),
    retry: false,
    gcTime: 0,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const shown = probe.data ?? [];
  const active = shown.filter((row) => !omitted.includes(row.version_id));
  const reports = active.filter((r) => r.kind === "MEETING_RECORD").length;
  const [verifying, setVerifying] = useState(false);
  const [changed, setChanged] = useState(false);
  const mismatch = !!saved && probe.isSuccess && !matchesGroup(saved, shown);
  const apply = async () => {
    if (saved) {
      if (
        !verify ||
        mismatch ||
        verifying ||
        changed ||
        !matchesGroup(saved, active)
      )
        return;
      setVerifying(true);
      const ok = await verify();
      setVerifying(false);
      if (!ok) {
        setChanged(true);
        return;
      }
      if (!dialog.current?.open) return;
    }
    confirm(active, initialId || undefined);
  };
  return (
    <dialog
      className="rd-pick rd-headings"
      ref={dialog}
      aria-label="核对资料分组"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div>
        <header className="rd-section-head">
          <h2>
            <FileSearch size={20} />
            {saved ? "核对已存分组" : "按原文分组"}
          </h2>
          <button className="rd-icon" onClick={close} aria-label="关闭原文分组">
            <X size={18} />
          </button>
        </header>
        <p className="rd-heading-note">
          {saved
            ? "重新检查保存时的原件版本、标题与署名。用回分组不会换掉已选资料，也不会发送问题。"
            : "核对所选文件的开头。确认后可按报告或提案追问，资料库登记不变。"}
        </p>
        {mismatch || changed ? (
          <p role="alert">已存分组或原文发生变化，未恢复。请关闭后重新核对。</p>
        ) : probe.isPending ? (
          <p role="status">
            <LoaderCircle className="rd-spin" size={16} /> 正在读取标题与署名…
          </p>
        ) : probe.isError ? (
          <div role="alert">
            {explain(probe.error)}
            <button className="rd-inline" onClick={() => void probe.refetch()}>
              <RotateCcw size={14} />
              重试
            </button>
          </div>
        ) : (
          <>
            <ul>
              {files.map((file) => {
                const row = shown.find((r) => r.version_id === file.id);
                if (!row)
                  return (
                    <li key={file.id} className="rd-heading-skip">
                      <strong>
                        {file.filename} · v{file.sequence}
                      </strong>
                      <p>未能核实唯一的会议标题或提案署名，保留普通阅读。</p>
                    </li>
                  );
                return (
                  <li key={file.id}>
                    <label>
                      <input
                        type="checkbox"
                        disabled={!!saved}
                        checked={!omitted.includes(file.id)}
                        onChange={(e) =>
                          omit(
                            e.target.checked
                              ? omitted.filter((x) => x !== file.id)
                              : [...omitted, file.id],
                          )
                        }
                        aria-label={
                          (saved ? "已存分组 · " : "采用分组 · ") +
                          file.filename
                        }
                      />
                      <span className="rd-heading-file">
                        <strong>
                          {file.filename} · v{file.sequence}
                        </strong>
                        <small>
                          {row.kind === "MEETING_RECORD"
                            ? "会议报告"
                            : "署名提案"}
                        </small>
                      </span>
                      <span className="rd-heading-evidence">
                        <span>{row.title_location}</span>
                        <span>{row.title}</span>
                        {row.byline && (
                          <>
                            <span>{row.byline_location}</span>
                            <span>{row.byline}</span>
                          </>
                        )}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
            {!saved && files.length > 1 && !!active.length && (
              <label className="rd-start-source">
                <span>下一问先读</span>
                <select
                  value={initialId}
                  onChange={(e) => startWith(e.target.value)}
                >
                  <option value="">保持当前勾选的资料</option>
                  {files.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.filename} · v{v.sequence}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <p className="rd-heading-note">
              {saved
                ? "此处只读。如需调整，请取消，重新选择文件后点「按原文分组」。"
                : "只用于当前导读。原件有误时可取消勾选。"}
              提案署名不能证明会议采纳。
            </p>
          </>
        )}
        <footer>
          <span>
            {active.length
              ? reports + " 份报告 · " + (active.length - reports) + " 份提案"
              : "未采用分组"}
          </span>
          <button className="rd-small" onClick={close}>
            取消
          </button>
          <button
            className="rd-confirm"
            disabled={
              !active.length ||
              !probe.isSuccess ||
              probe.isFetching ||
              mismatch ||
              changed ||
              verifying
            }
            onClick={() => void apply()}
          >
            {verifying ? "核对中…" : saved ? "用回这组资料" : "确认分组"}
          </button>
        </footer>
      </div>
    </dialog>
  );
}
