import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, RefreshCw } from "lucide-react";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { canInspect, type ReadingTag } from "./reading-headings";
import type { Version } from "./service";
import "./saved-group.css";

type Stored = components["schemas"]["SavedGroup"];
export type Check = components["schemas"]["HeaderCheck"];

const path = "/v1/knowledge-bases/{kb_id}/readings/{thread_id}/group";

export function matchesGroup(checks: Check[], cards: Check[]) {
  return (
    checks.length === cards.length &&
    checks.every(
      (c, i) =>
        c.version_id === cards[i].version_id && c.digest === cards[i].digest,
    )
  );
}

export function groupFiles(checks: Check[], versions: Version[]) {
  const chosen = checks.map((c) =>
    versions.find((v) => v.id === c.version_id && canInspect(v)),
  );
  if (
    chosen.some((v) => !v) ||
    new Set(checks.map((c) => c.version_id)).size !== checks.length
  )
    return [];
  return chosen.filter((v): v is Version => !!v);
}

function validate(data: Stored, thread: string) {
  const rows = data.checks;
  if (
    data.thread_id !== thread ||
    (!data.revision && (!rows || rows.length)) ||
    (rows &&
      (rows.length > 4 ||
        new Set(rows.map((row) => row.version_id)).size !== rows.length ||
        rows.some(
          (row) => !row.version_id || !/^[0-9a-f]{64}$/.test(row.digest),
        )))
  )
    throw new Error("reading_identity_invalid");
  return data;
}

export function useSavedGroup(
  kb: string,
  thread: string | undefined,
  turn: string,
  active: boolean,
) {
  const client = useQueryClient();
  const key = ["reader", kb, "saved-group", thread] as const;
  const params = { path: { kb_id: kb, thread_id: thread ?? "" } };
  const enabled = active && !!thread;
  const query = useQuery({
    queryKey: key,
    enabled,
    retry: false,
    gcTime: 0,
    queryFn: async ({ signal }) =>
      validate(unwrap(await api.GET(path, { params, signal })), thread!),
  });
  const change = useMutation({
    retry: false,
    mutationFn: async ({
      cards,
      revision,
    }: {
      cards: Check[];
      revision: string | null;
      thread: string;
    }) => {
      const checks = cards.map(({ version_id, digest }) => ({
        version_id,
        digest,
      }));
      const data = validate(
        unwrap(
          await api.PUT(path, {
            params,
            body: { expected_head: turn, expected_revision: revision, checks },
          }),
        ),
        thread!,
      );
      if (!data.checks || !matchesGroup(checks, data.checks))
        throw new Error("reading_identity_invalid");
      return data;
    },
    onSuccess: async (data) => {
      const actual = ["reader", kb, "saved-group", data.thread_id];
      await client.cancelQueries({ queryKey: actual });
      client.setQueryData(actual, data);
    },
  });
  const error =
    enabled &&
    (query.isError || (change.isError && change.variables.thread === thread));
  const state = enabled && !error ? query.data : undefined;
  const pending = change.isPending;
  return {
    state,
    pending,
    error,
    loading: enabled && query.isFetching,
    refresh: async () => {
      change.reset();
      const fresh = await query.refetch({ cancelRefetch: true });
      return fresh.isSuccess ? fresh.data : undefined;
    },
    write: (cards: Check[], done: (data: Stored) => void) => {
      if (!thread || !state || query.isFetching || pending) return;
      change.mutate(
        { thread, revision: state.revision, cards },
        { onSuccess: done },
      );
    },
  };
}

export function GroupBar({
  group,
  tags,
  disabled,
  available,
  changed,
}: {
  group: ReturnType<typeof useSavedGroup>;
  tags: ReadingTag[];
  disabled: boolean;
  available: boolean;
  changed: (tags: ReadingTag[], revision: string | null) => void;
}) {
  const { state, error, pending, loading } = group;
  if (error)
    return (
      <div className="rd-saved" role="alert">
        <span>还没确认分组是否保存，所选文件不变。</span>
        <button
          disabled={disabled || loading}
          onClick={() => void group.refresh()}
          className="rd-inline"
        >
          <RefreshCw size={13} />
          重新核对分组
        </button>
      </div>
    );
  if (!state || (tags.length < 2 && state.checks?.length === 0)) return null;
  const saved = state.checks === null || !!state.checks.length;
  const current = !!state.checks && matchesGroup(state.checks, tags);
  const write = (cards: ReadingTag[]) =>
    group.write(cards, (r) => changed(cards, r.revision));
  return (
    <div className="rd-saved">
      <div>
        {saved ? <BookmarkCheck size={15} /> : <Bookmark size={15} />}
        <strong aria-live="polite">
          {pending
            ? "正在核对…"
            : saved
              ? available
                ? "已存分组 · " + state.checks?.length + " 份"
                : "部分原件不可用"
              : "分组仅在本页生效"}
        </strong>
        {saved && (
          <button
            type="button"
            disabled={disabled || loading}
            className="rd-inline"
            onClick={() => write([])}
          >
            移除已存分组
          </button>
        )}
      </div>
      {tags.length >= 2 && !current && (
        <>
          <span>只在本次导读保留版本，重开后可核对使用。</span>
          <button
            type="button"
            disabled={disabled || loading}
            className="rd-inline"
            onClick={() => write(tags)}
          >
            {saved ? "替换已存分组" : "保存分组"} · {tags.length} 份
          </button>
        </>
      )}
    </div>
  );
}
