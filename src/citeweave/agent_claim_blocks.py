"""Model-declared claim labels, deterministic presentation; not semantic support."""

import copy
import hashlib
import json
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from citeweave.agent_quotes import ExactQuote, NativeQuote
from citeweave.agent_tools import unique_object
from citeweave.answering import REFUSAL

REVISION = "model-claim-blocks-v1"


class ClaimBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=6000)
    labels: list[str] = Field(min_length=1, max_length=8)


class ClaimBlockFinal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claims: list[ClaimBlock] = Field(max_length=16)
    gaps: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(max_length=8)
    quotes: list[ExactQuote | NativeQuote] = Field(default_factory=list, max_length=16)


def claim_output_schema(labels, exact_required):
    if (
        not isinstance(labels, list)
        or len(labels) > 384  # At most six tools returning64 atoms each.
        or len(labels) != len(set(labels))
        or any(not isinstance(x, str) or not re.fullmatch(r"E[1-9][0-9]*", x) for x in labels)
    ):
        raise ValueError("claim_visible_labels_invalid")
    schema = ClaimBlockFinal.model_json_schema()
    if labels:
        schema["$defs"]["ClaimBlock"]["properties"]["labels"]["items"] = dict(
            type="string", enum=sorted(labels, key=lambda x: int(x[1:]))
        )
    else:
        schema["properties"]["claims"]["maxItems"] = 0
    if exact_required and labels:
        definitions = schema.pop("$defs")
        refusal = copy.deepcopy(schema)
        refusal["properties"]["claims"]["maxItems"] = 0
        refusal["properties"].pop("quotes")
        schema["properties"]["claims"]["minItems"] = 1
        schema["required"].append("quotes")
        schema["properties"]["quotes"]["minItems"] = 1
        return {"$defs": definitions, "anyOf": [refusal, schema]}
    else:
        schema["properties"].pop("quotes")
        for name in ("ExactQuote", "NativeQuote"):
            schema["$defs"].pop(name, None)
    return schema


def render_claim_input(raw, visible_labels):
    """Preserve every model text character; append only its declared source labels."""
    try:
        json.loads(raw, object_pairs_hook=unique_object)
        final = ClaimBlockFinal.model_validate_json(raw)
    except ValueError:
        raise ValueError("FORMAT_INVALID") from None
    paragraphs, bindings = [], []
    for claim in final.claims:
        if len(set(claim.labels)) != len(claim.labels) or not set(claim.labels) <= set(visible_labels):
            raise ValueError("CITATION_ID_INVALID")
        inline = set(re.findall(r"\[(E[1-9][0-9]*)\]", claim.text))
        if not inline <= set(claim.labels):
            raise ValueError("CITATION_ID_INVALID")
        suffix = "".join("[" + label + "]" for label in claim.labels if label not in inline)
        paragraphs.append(claim.text + (" " + suffix if suffix else ""))
        bindings.append(dict(text=claim.text, labels=claim.labels, semantic_support="NOT_ASSESSED"))
    if any(not set(re.findall(r"\[(E[1-9][0-9]*)\]", gap)) <= set(visible_labels) for gap in final.gaps):
        raise ValueError("CITATION_ID_INVALID")
    answer = "\n\n".join(paragraphs) if paragraphs else REFUSAL
    if paragraphs and final.gaps:
        answer += "\n\n证据缺口：\n" + "\n".join("- " + gap for gap in final.gaps)
    encoded = json.dumps(
        dict(answer=answer, quotes=[q.model_dump() for q in final.quotes]), ensure_ascii=False
    )
    proof = dict(
        output_representation=REVISION,
        raw_output_sha256=hashlib.sha256(raw.encode("utf8")).hexdigest(),
        claim_bindings=bindings,
        declared_gaps=final.gaps,
        semantic_support="SEMANTIC_SUPPORT_UNVERIFIED",
    )
    return encoded, proof
