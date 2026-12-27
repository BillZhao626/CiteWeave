// The local parser accepts one preview at a time. Abort before dispatch,
// discard an obsolete result after dispatch, and never retry a user action.
// An HTTP abort would release this queue while the synchronous parser runs.
let pending: Promise<void> = Promise.resolve();

export function preview<T>(
  signal: AbortSignal,
  run: () => Promise<T>,
): Promise<T> {
  const turn = pending.then(async () => {
    signal.throwIfAborted();
    const answer = await run();
    signal.throwIfAborted();
    return answer;
  });
  // Both outcomes release the queue. The caller receives the original result/error.
  pending = turn.then(
    () => undefined,
    () => undefined,
  );
  return turn;
}
