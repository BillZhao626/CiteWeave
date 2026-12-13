"""Prove a received token-limit terminal; never publish it or retry its wire.

SSE DONE is an application terminal, not evidence of HTTP iterator EOF. A
completed gzip member additionally proves integrity of the recorded bytes.
"""

import hashlib
import json
import zlib

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked

REVISION = "recorded-length-terminal-v1"
STATE = "PROVEN_TERMINAL_REJECTED"


def received_length_witness(folder, chunks, usage):
    """Corroborate SSE DONE when the consumer stopped before the gzip footer.

    This is an application rejection, never a complete HTTP-body claim. Keep
    the original full reservation and forbid this request from being resent.
    An arbitrary truncated gzip without matching consumer receipts stays UNKNOWN.
    """
    attempts_path, events_path = folder / "transport-attempts.json", folder / "events.json"
    attempts, events = json.loads(attempts_path.read_bytes()), json.loads(events_path.read_bytes())
    identity = chunks[0]["id"]
    if (
        len(attempts) != 1
        or attempts[0].get("http_status") != 200
        or attempts[0].get("error_code") != "llm_output_length"
        or attempts[0].get("error_category") != "non_retryable"
        or attempts[0].get("content_started") is not False
        or not events
        or any(e.get("text") for e in events)
        or {e.get("provider_id") for e in events} != {identity}
    ):
        raise ValueError
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if (
            attempts[0].get("usage", {}).get(key) != usage[key]
            or events[-1].get("usage", {}).get(key) != usage[key]
        ):
            raise ValueError
    return dict(
        attempts_sha256=hashlib.sha256(attempts_path.read_bytes()).hexdigest(),
        events_sha256=hashlib.sha256(events_path.read_bytes()).hexdigest(),
        consumer_rejection="llm_output_length",
        http_body_complete=False,
    )


def prove(folder, reserved):
    try:
        request = (folder / "request.json").read_bytes()
        request_hash = hashlib.sha256(request).hexdigest()
        body = json.loads(request)
        paths = list(folder.glob("response-wire-*.json"))
        if len(paths) != 1 or request_hash != reserved["request_sha256"]:
            raise ValueError
        meta = json.loads(paths[0].read_bytes())
        name = meta["file"]
        if (
            not isinstance(name, str)
            or "/" in name
            or "\\" in name
            or not name.endswith(".bin")
            or meta["request_sha256"] != request_hash
            or meta["http_status"] != 200
            or not meta["content_type"].startswith("text/event-stream")
            or meta["kind"] != "RAW_HTTP_RESPONSE_BODY_NO_HEADERS"
        ):
            raise ValueError
        raw = (folder / name).read_bytes()
        if (
            len(raw) != meta["bytes"]
            or len(raw) > 8 * 1024 * 1024
            or hashlib.sha256(raw).hexdigest() != meta["sha256"]
        ):
            raise ValueError
        gzip_complete = False
        if meta["content_encoding"] == "gzip":
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            decoded = decoder.decompress(raw, 16 * 1024 * 1024)
            gzip_complete = decoder.eof
            if decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError
        elif meta["content_encoding"] in (None, "", "identity"):
            decoded = raw
        else:
            raise ValueError
        messages = []
        for line in decoded.decode("utf8").splitlines():
            if line.startswith("data:"):
                messages.append(line[5:].strip())
            elif line.strip() and not line.startswith(":"):
                raise ValueError
        if not messages or messages[-1] != "[DONE]" or messages.count("[DONE]") != 1:
            raise ValueError
        chunks = [json.loads(value) for value in messages[:-1]]
        identities = {c.get("id") for c in chunks}
        choices = [choice for chunk in chunks for choice in chunk.get("choices", [])]
        terminal = [choice for choice in choices if choice.get("finish_reason") is not None]
        usage = [chunk["usage"] for chunk in chunks if chunk.get("usage")]
        if (
            len(identities) != 1
            or not next(iter(identities))
            or any(c.get("index") != 0 for c in choices)
            or len(terminal) != 1
            or terminal[0]["finish_reason"] != "length"
            or choices[-1] != terminal[0]
            or len(usage) != 1
        ):
            raise ValueError
        usage = usage[0]
        if (
            any(type(usage.get(k)) is not int for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
            or not 0 < usage["prompt_tokens"] <= reserved["input_tokens"]
            or usage["completion_tokens"] != body["max_tokens"]
            or body["max_tokens"] != reserved["output_tokens"]
            or usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]
        ):
            raise ValueError
        witness = None
        if meta["content_encoding"] == "gzip" and not gzip_complete:
            if meta["body_complete"] is not False:
                raise ValueError
            witness = received_length_witness(folder, chunks, usage)
        proof = dict(
            revision=REVISION,
            request_sha256=request_hash,
            metadata_sha256=hashlib.sha256(paths[0].read_bytes()).hexdigest(),
            wire_sha256=meta["sha256"],
            wire_bytes=len(raw),
            gzip_member_complete=gzip_complete,
            observed_http_iterator_eof=meta["body_complete"],
            sse_done=True,
            finish_reason="length",
            usage=usage,
            text_sha256=hashlib.sha256(
                "".join(c.get("delta", {}).get("content") or "" for c in choices).encode()
            ).hexdigest(),
            original_full_hold_retained=True,
            product_unknown_unchanged=True,
            redispatch_permitted=False,
        )
        if witness is not None:
            proof.update(revision="recorded-length-terminal-witness-v1", application_terminal_witness=witness)
        return proof
    except (OSError, KeyError, TypeError, ValueError, zlib.error):
        raise BudgetBlocked("recorded_terminal_rejection_not_proven") from None
