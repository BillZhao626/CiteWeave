import { api, ApiError, unwrap } from "../api";
import {
  reopenReceipt,
  submit,
  UnverifiedReceipt,
  verifiedReceipt,
  type ReadRequest,
} from "./service";

type Attempt = { body: ReadRequest; key: string };

// The in-memory attempt is deliberately not persisted in local storage. A
// missing row at read time cannot tell us whether the other request will commit.
export class UnconfirmedReading extends Error {
  constructor(
    readonly kb: string,
    readonly attempt: Attempt,
    readonly checked: boolean,
  ) {
    super(checked ? "reading_not_observed" : "reading_delivery_unknown");
  }
}

async function reconcile(kb: string, attempt: Attempt) {
  const { body, key } = attempt;
  try {
    const receipt = unwrap(
      await api.POST("/v1/knowledge-bases/{kb_id}/readings/receipt", {
        params: { path: { kb_id: kb }, header: { "idempotency-key": key } },
        body,
      }),
    );
    if (receipt.result === null)
      throw new UnconfirmedReading(kb, attempt, true);
    return await verifiedReceipt(kb, receipt.result, body);
  } catch (error) {
    if (
      error instanceof UnconfirmedReading ||
      error instanceof UnverifiedReceipt ||
      (error instanceof ApiError && [401, 403, 409].includes(error.status)) ||
      (error instanceof Error && error.message === "reading_identity_invalid")
    )
      throw error;
    throw new UnconfirmedReading(kb, attempt, false);
  }
}

// At most one create. A user-initiated check can only take the read path.
export async function deliver(
  kb: string,
  action: Attempt | UnconfirmedReading | UnverifiedReceipt,
) {
  if (action instanceof UnverifiedReceipt) {
    try {
      return { result: await reopenReceipt(kb, action), recovered: true };
    } catch (error) {
      // A further network outage cannot turn a known commit into a new write.
      if (
        (error instanceof ApiError &&
          error.status < 500 &&
          error.status !== 408) ||
        (error instanceof Error && error.message === "reading_identity_invalid")
      )
        throw error;
      throw action;
    }
  }
  if (action instanceof UnconfirmedReading) {
    if (action.kb !== kb) throw new Error("reading_identity_invalid");
    return { result: await reconcile(kb, action.attempt), recovered: true };
  }
  try {
    return {
      result: await submit(kb, action.body, action.key),
      recovered: false,
    };
  } catch (error) {
    if (
      error instanceof UnverifiedReceipt ||
      (error instanceof ApiError &&
        error.status < 500 &&
        error.status !== 408) ||
      (error instanceof Error && error.message === "reading_identity_invalid")
    )
      throw error;
    return { result: await reconcile(kb, action), recovered: true };
  }
}
