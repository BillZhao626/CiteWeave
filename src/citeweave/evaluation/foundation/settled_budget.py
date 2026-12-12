"""Explicit new research grant: settle proven COMPLETED responses at peak rates.

Old journals/grants stay unchanged. Every other state retains its full original
reservation; unresolved sends still block dispatch through CampaignBudget.
"""

import hashlib
import json
from decimal import Decimal

from citeweave.costs import maximum_cost
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget


def response_proven(path, checksum):
    if not path.is_file():
        return False
    archived = path.read_bytes()
    if hashlib.sha256(archived).hexdigest() == checksum:
        return True
    # Historical Windows write_text translated newlines. Prove the exact
    # provider text from retained events and only that archival transformation.
    events = path.with_name("events.json")
    if not events.is_file():
        return False
    try:
        actual = "".join(e.get("text", "") for e in json.loads(events.read_bytes()))
    except (TypeError, ValueError, AttributeError):
        return False
    return hashlib.sha256(actual.encode("utf8")).hexdigest() == checksum and archived == actual.replace(
        "\n", "\r\n"
    ).encode("utf8")


def exposure(root, rows, reservations):
    latest = {row["call_id"]: row for row in rows}
    total = Decimal(0)
    for reserved in reservations:
        terminal = latest[reserved["call_id"]]
        held = Decimal(reserved["reserved_yuan"])
        if terminal["kind"] == "COMPLETED":
            usage = terminal.get("usage") or {}
            if (
                any(type(usage.get(k)) is not int for k in ("prompt_tokens", "completion_tokens"))
                or not 0 < usage["prompt_tokens"] <= reserved["input_tokens"]
                or not 0 < usage["completion_tokens"] <= reserved["output_tokens"]
            ):
                raise BudgetBlocked("settlement_usage_not_proven")
            response = root / "runs" / reserved["task_id"] / "provider" / reserved["call_id"] / "output.txt"
            if not response_proven(response, terminal.get("response_sha256")):
                raise BudgetBlocked("settlement_response_identity_not_proven")
            held = maximum_cost(usage["prompt_tokens"], usage["completion_tokens"])
        total += held
    return total


class SettledCampaignBudget(CampaignBudget):
    """Opt-in adapter only; never reinterpret or amend historical grants."""

    def financial_exposure(self, rows, reservations):
        return exposure(self.root, rows, reservations)

    def reconcile_terminal_rejection(self, call_id):
        from citeweave.evaluation.foundation.terminal_rejection import STATE, prove

        with self._locked():
            rows = self._rows()
            if self._states(rows).get(call_id) != "UNKNOWN":
                raise BudgetBlocked("terminal_rejection_requires_original_unknown")
            reserved = next(r for r in rows if r["kind"] == "RESERVED" and r["call_id"] == call_id)
            folder = self.root / "runs" / reserved["task_id"] / "provider" / call_id
            proof = prove(folder, reserved)
            return self._append(rows, STATE, call_id, proof=proof, original_unknown_preserved=True)

    def check_unresolved(self, rows, *, task_id=None, request_sha256=None):
        from citeweave.evaluation.foundation.terminal_rejection import STATE, prove

        states = self._states(rows)
        for reserved in (r for r in rows if r["kind"] == "RESERVED" and states[r["call_id"]] == STATE):
            terminal = next(r for r in reversed(rows) if r["call_id"] == reserved["call_id"])
            folder = self.root / "runs" / reserved["task_id"] / "provider" / reserved["call_id"]
            if prove(folder, reserved) != terminal["proof"]:
                raise BudgetBlocked("terminal_rejection_proof_changed")
            if task_id == reserved["task_id"] or request_sha256 == reserved["request_sha256"]:
                raise BudgetBlocked("terminal_rejected_request_must_not_be_resent")
        super().check_unresolved(rows, task_id=task_id, request_sha256=request_sha256)

    def summary(self):
        value = super().summary()
        with self._locked():
            rows = self._rows()
            held = self.financial_exposure(rows, [r for r in rows if r["kind"] == "RESERVED"])
        return dict(
            value,
            settled_peak_exposure_yuan=str(held),
            accounting="COMPLETED_USAGE_PEAK_MISS_ELSE_FULL_RESERVATION",
        )
