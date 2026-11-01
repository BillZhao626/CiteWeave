"""Replay recorded requirement identities and read retention, never semantic support."""

import json

from citeweave.agent_required_evidence import RequiredEvidenceClosureTools
from citeweave.agent_tools import unique_object


class RequiredObservation:
    def __init__(self, workspace, request, inventory, *, tools_factory=RequiredEvidenceClosureTools):
        self.state = tools_factory(workspace, request.scope, None)
        self.state.inventory = inventory
        self.state.goal = request.goal

    def observe(self, proposal, result):
        name = proposal["function"]["name"]
        binding = result.data.get("evidence_need")
        if name == "list_source_locations" and hasattr(self.state, "observe_locations"):
            self.state.observe_locations(result)
        if name in {"search_evidence", *self.state.read_tools}:
            try:
                raw = proposal["function"]["arguments"]
                if not isinstance(raw, str) or len(raw.encode("utf8")) > 4096:
                    raise ValueError("argument_size")
                args = self.state.registry[name][0].model_validate(
                    json.loads(raw, object_pairs_hook=unique_object)
                )
                need_id = self.state.bind_need(args)
                if (
                    getattr(args, "location_ref", None) is not None
                    and args.location_ref not in self.state.offered_locations
                ):
                    raise ValueError("closure_location_not_observed")
            except (ValueError, TypeError):
                if result.status != "INVALID_ARGUMENT" or binding is not None:
                    raise ValueError("closure_need_arguments_or_identity") from None
            else:
                expected = self.state.need_binding(need_id, name, result.status) if need_id else None
                if binding != expected:
                    raise ValueError("closure_need_binding_identity")
                if (
                    name in self.state.read_tools
                    and binding is not None
                    and any(
                        e["document_version_id"] != binding["document_version_id"]
                        for e in result.data.get("evidence", [])
                    )
                ):
                    raise ValueError("closure_need_read_source_identity")
        elif binding is not None:
            raise ValueError("closure_need_unexpected_binding")
        self.state.receipts.append(dict(proposal=proposal, result=result.model_dump(mode="json")))

    def coverage(self, selected):
        return self.state.coverage(selected)
