"""Development scheduling policy, separate from frozen experiment contracts."""


def development_stop(record):
    """Only hazards stop independent tasks. Completed-result UNKNOWN stays frozen."""
    if (record.get("error_code") or "").startswith("campaign_"):
        return "budget_" + record["error_code"]
    if record.get("error_code") in {
        "database_transaction_failed",
        "documentary_scope_conflict",
        "e2_owned_uuid_database_required",
        "provider_usage_exceeded_authorization",
    }:
        return "safety_" + record["error_code"]
    if any(p["status"] not in {"COMPLETED", "FAILED", "KNOWN_NOT_SENT"} for p in record.get("provider", ())):
        return "provider_outcome_unresolved"
    if any(
        p["state"] in {"DISPATCHED", "UNKNOWN"} for p in record.get("provider_durable", {}).get("phases", ())
    ):
        return "durable_provider_outcome_unresolved"
    return None


def planned_status(prerequisite, previous, stop=None):
    if stop:
        return "NOT_RUN", stop
    if prerequisite and not previous.get(prerequisite, {}).get("accepted"):
        return "SKIPPED_BY_DEPENDENCY", "closed_loop_prefix_not_accepted"
    return None, None
