import { api, ApiError, unwrap } from "../api";
import {
  reopenReceipt,
  submit,
  UnverifiedReceipt,
  verifiedReceipt,
  type ReadRequest,
} from "./service";

type Attempt = { body: ReadRequest; key: string };

// A rejected projection and a committed row that cannot be rehydrated both
// surface as reading_identity_invalid. Resolve only the original intent.
// Never follow an id from an unbound response or infer success from the head.
function cannotVerify(error: unknown) {
  if (error instanceof ApiError)
    return (
      (error.status === 409 && error.message === "reading_identity_invalid") ||
      (error.status >= 200 && error.status < 300)
    );
  return error instanceof Error && error.message === "reading_identity_invalid";
}

function terminal(error: unknown) {
  return (
    error instanceof ApiError &&
    error.status < 500 &&
    error.status !== 408 &&
    !cannotVerify(error)
  );
}

// Keep the intent and original key only in memory. Even a successful lookup
// returning null cannot tell us whether an earlier write will commit later.
export class UnconfirmedReading extends Error {
  constructor(
    readonly kb: string,
    readonly attempt: Attempt,
    readonly checked: boolean,
    readonly integrity = false,
  ) {
    super(
      checked
        ? "reading_not_observed"
        : integrity
          ? "reading_identity_invalid"
          : "reading_delivery_unknown",
    );
  }
}

async function reconcile(kb: string, attempt: Attempt, integrity: boolean) {
  const { body, key } = attempt;
  try {
    const receipt = unwrap(
      await api.POST("/v1/knowledge-bases/{kb_id}/readings/receipt", {
        params: { path: { kb_id: kb }, header: { "idempotency-key": key } },
        body,
      }),
    );
    if (receipt.result === null)
      throw new UnconfirmedReading(kb, attempt, true, integrity);
    return await verifiedReceipt(kb, receipt.result, body);
  } catch (error) {
    if (
      error instanceof UnconfirmedReading ||
      error instanceof UnverifiedReceipt ||
      terminal(error)
    )
      throw error;
    throw new UnconfirmedReading(
      kb,
      attempt,
      false,
      integrity || cannotVerify(error),
    );
  }
}

// At most one create. A user-initiated check can only take the read path.
export async function deliver(
  kb: string,
  action: Attempt | UnconfirmedReading | UnverifiedReceipt,
) {
  if (action instanceof UnverifiedReceipt) {
    if (action.kb !== kb) throw new Error("reading_identity_invalid");
    try {
      return { result: await reopenReceipt(kb, action), recovered: true };
    } catch (error) {
      // Another inconclusive read must not unlock a new draft for this turn.
      if (terminal(error)) throw error;
      throw action;
    }
  }
  if (action instanceof UnconfirmedReading) {
    if (action.kb !== kb) throw new Error("reading_identity_invalid");
    return {
      result: await reconcile(kb, action.attempt, action.integrity),
      recovered: true,
    };
  }
  try {
    return {
      result: await submit(kb, action.body, action.key),
      recovered: false,
    };
  } catch (error) {
    if (error instanceof UnverifiedReceipt || terminal(error)) throw error;
    return {
      result: await reconcile(kb, action, cannotVerify(error)),
      recovered: true,
    };
  }
}
