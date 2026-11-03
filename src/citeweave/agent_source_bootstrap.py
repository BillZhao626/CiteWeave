"""Authorized starting metadata, shared catalogue, no answer evidence or tool call."""

import json
import re

from citeweave.agent_source_acquisition import SourceAcquisitionTools
from citeweave.conversation_contract import CoreConflict
from citeweave.navigation_catalogue import load_navigation_catalogue
from citeweave.source_metadata import source_registration


class ClaimBlockSourceTools(SourceAcquisitionTools):
    prompt_name = "agent-claim-blocks-v1"


class CataloguedClaimSourceTools(ClaimBlockSourceTools):
    bootstrap_revision = "published-initial-literal-locator-metadata-v1"

    def bootstrap_catalogue(self, goal):
        catalogue = load_navigation_catalogue(self.workspace, self.scope)
        terms = list(dict.fromkeys(re.findall(r"[a-z][a-z0-9_.-]*", goal.casefold())))[:32]
        matched = [n for n in catalogue.nodes if any(t in " > ".join(n.path).casefold() for t in terms)]
        page = (matched or list(catalogue.nodes))[:16]
        data = dict(
            revision=self.bootstrap_revision,
            sources=[
                dict(
                    document_version_id=b.version_id,
                    document_id=b.document_id,
                    filename=b.filename,
                    source_sha256=b.source_sha256,
                    **source_registration(b),
                )
                for b in catalogue.bindings
            ],
            locations=[
                dict(
                    location_ref=n.alias,
                    document_version_id=catalogue.bindings[n.source_index].version_id,
                    path=" > ".join(n.path),
                    kind=n.kind,
                )
                for n in page
            ],
            query_terms=terms,
            selection="OR of literal user terms in published paths, original catalogue order; first page if no match",
            matched_count=len(matched),
            catalogue_omitted=catalogue.omitted,
            authority="AUTHORIZED_PUBLISHED_LOCATOR_METADATA_NOT_ANSWER_EVIDENCE",
        )
        while len(json.dumps(data, ensure_ascii=False).encode("utf8")) > 12000 and data["locations"]:
            data["locations"].pop()
        if len(json.dumps(data, ensure_ascii=False).encode("utf8")) > 12000:
            raise CoreConflict("source_location_metadata_bound")
        self.source_catalogue = catalogue
        self.observe_location_data(data)
        self.initial_catalogue = data
        return data

    def prepare(self, body, request, step, record, profile, finalize=False):
        marker, raw = body["messages"][2]["content"].split("\n", 1)
        budget = json.loads(raw)
        budget["initial_source_catalogue"] = self.initial_catalogue
        body["messages"][2]["content"] = (
            marker + "\n" + json.dumps(budget, ensure_ascii=False, separators=(",", ":"))
        )
        return super().prepare(body, request, step, record, profile, finalize)
