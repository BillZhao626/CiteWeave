"""Advisory source review with application-owned edits to exact draft regions."""

import json
import re
from dataclasses import replace

from pydantic import Field

from citeweave.agent_tools import unique_object
from citeweave.conversation_contract import DurableDTO
from citeweave.grounded_answer_review import Finding, ReviewOutput, bind_review, digest
from citeweave.settings import ROOT

REVISION = "source-bound-local-edits-v1"
_PARAGRAPH_BOUNDARY = re.compile(r"\n[ \t\r]*\n")
_LABEL = re.compile(r"\[(E[1-9][0-9]*)\]")


class LocalEdit(Finding):
    paragraph: int = Field(ge=1, le=64, strict=True)
    replacement: str = Field(min_length=1, max_length=3000)


class LocalEdits(DurableDTO):
    edits: tuple[LocalEdit, ...] = Field(max_length=4)


def draft_paragraphs(draft):
    """Lossless offsets over actual draft wording and paragraph breaks."""
    if not 0 < len(draft) <= 20000:
        raise ValueError("local_edit_draft_bound")
    spans, start = [], 0
    for match in _PARAGRAPH_BOUNDARY.finditer(draft):
        if draft[start : match.start()].strip():
            spans.append((start, match.start()))
        start = match.end()
    if draft[start:].strip():
        spans.append((start, len(draft)))
    if not 0 < len(spans) <= 64:
        raise ValueError("local_edit_paragraph_bound")
    return tuple(spans)


def local_edit_messages(question, draft, citations):
    spans = draft_paragraphs(draft)
    labels = {c.label for c in citations}
    cited = set(_LABEL.findall(draft))
    if len(labels) != len(citations) or not cited <= labels or not 0 < len(citations) <= 384:
        raise ValueError("local_edit_visible_citations")
    text = [
        dict(id=i, text=draft[start:end], cited_labels=list(dict.fromkeys(_LABEL.findall(draft[start:end]))))
        for i, (start, end) in enumerate(spans, 1)
    ]
    evidence = [
        dict(label=c.label, source=c.filename, version=str(c.document_version_id), quote=c.span.quote)
        for c in citations
    ]
    prompt = (ROOT / "prompts" / (REVISION + ".txt")).read_text(encoding="utf8")
    content = dict(
        question=question,
        paragraphs=text,
        cited_evidence=[r for r in evidence if r["label"] in cited],
        other_visible_evidence=[r for r in evidence if r["label"] not in cited],
    )
    return [
        dict(role="system", content=prompt),
        dict(role="user", content=json.dumps(content, ensure_ascii=False, separators=(",", ":"))),
    ]


def bind_local_edits(raw, *, question, draft, citations):
    """Rebuild only declared local changes and reuse the existing evidence/byte audit."""
    if not isinstance(raw, str) or len(raw.encode("utf8")) > 65536:
        raise ValueError("local_edit_response_bound")
    proposed = LocalEdits.model_validate(json.loads(raw, object_pairs_hook=unique_object))
    paragraphs = draft_paragraphs(draft)
    changes = []
    for edit in proposed.edits:
        if edit.paragraph > len(paragraphs):
            raise ValueError("local_edit_paragraph_unbound")
        start, end = paragraphs[edit.paragraph - 1]
        match = draft.find(edit.draft_excerpt, start, end)
        if match < 0 or draft.find(edit.draft_excerpt, match + 1, end) >= 0:
            raise ValueError("local_edit_excerpt_unbound")
        if edit.category == "REQUIRED_CONTENT_MISSING" and not edit.replacement.startswith(
            edit.draft_excerpt
        ):
            raise ValueError("local_edit_omission_must_preserve_excerpt")
        finding = Finding.model_validate(edit.model_dump(exclude={"paragraph", "replacement"}))
        changes.append((match, match + len(edit.draft_excerpt), edit.replacement, finding))
    changes.sort(key=lambda x: x[0])
    if any(a[1] >= b[0] for a, b in zip(changes, changes[1:])):
        raise ValueError("local_edit_regions_overlap")
    revised = draft
    for start, end, replacement, _ in reversed(changes):
        revised = revised[:start] + replacement + revised[end:]
    review = ReviewOutput(
        action="REVISE" if changes else "KEEP",
        revised_answer=revised if changes else None,
        findings=tuple(finding for _, _, _, finding in changes),
    )
    bound = bind_review(review.model_dump_json(), question=question, draft=draft, citations=citations)
    return replace(
        bound,
        proof={
            **bound.proof,
            "local_edit_revision": REVISION,
            "actual_proposal_sha256": digest(raw),
            "draft_paragraph_offsets": paragraphs,
        },
    )
