"""Explicitly authored Development proposals; never changes historical Gold/offsets."""

from citeweave.evaluation.foundation.contracts import Dataset, Gold, Source, Task, digest
from citeweave.evaluation.foundation.public_sample import prepare_public_sample
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup
from citeweave.evidence import digest as text_digest

# Proposal data, not scoring special cases. Each requirement has its own review unit.
ASPECT_PLAN = {
    "001": (
        (
            "absolute-requirement",
            "MUST/REQUIRED/SHALL indicate an absolute specification requirement.",
            (1, 2),
        ),
    ),
    "006": (
        ("essential-count", "Essential Characteristics: 5.", (1, 2)),
        ("service-count", "Service Models: 3.", (1, 2)),
        ("deployment-count", "Deployment Models: 4.", (1, 2)),
    ),
    "015": (
        ("iaas-os-control", "IaaS consumers control operating systems.", (1, 2, 3)),
        ("saas-os-boundary", "SaaS consumers do not control underlying operating systems.", (4, 5)),
    ),
    "021": (
        ("four-digit-years", "RFC3339 requires Internet protocols to generate four-digit years.", (1,)),
        ("normative-force", "RFC2119 defines MUST as an absolute requirement.", (2, 3)),
    ),
    "037": (
        ("exact-location", "Customers generally lack control/knowledge of exact resource location.", (1,)),
        (
            "higher-abstraction",
            "Customers may specify a higher location level, e.g. country/state/datacenter.",
            (2, 3),
        ),
    ),
    "029": (),
    "035": (
        ("rfc-hour-boundary", "RFC3339 permits hours 00–23; 24 is invalid in this profile.", (1, 2, 3)),
        ("iso-attribution", "The quoted contrast concerns ISO8601, which permits 24.", (1, 2)),
    ),
    "046": (
        ("application-control", "PaaS consumers control deployed applications.", (2,)),
        (
            "optional-configuration",
            "Application-hosting configuration control is possible, not guaranteed.",
            (2, 3),
        ),
        ("infrastructure-boundary", "PaaS excludes underlying network/server/OS/storage control.", (1, 2)),
    ),
    "701": (("author", "USGS Circular1301 is authored by Dale W. Blevins.", (1,)),),
    "702": (
        ("dam-year", "The timeline records Fort Peck Dam closure in 1937.", (1,)),
        ("dam-state", "The timeline locates Fort Peck Dam in Montana.", (1,)),
    ),
}

USGS_SOURCE = Source(
    id="usgs-c1301",
    family="usgs-missouri-river-c1301",
    version="USGS Circular1301 (2006)",
    sha256="242b797eea8769dec90308815d454133f038d6de84119ec81fcd40c766572bd1",
    license="USGS public-domain authored text; third-party exceptions excluded; local reference, no raw redistribution",
    domain="hydrology",
    structure="scientific_pdf_timeline_maps_columns",
    provenance="https://pubs.usgs.gov/circ/2006/1301/pdf/circ_1301.pdf",
)


def refined_legacy_sample(corpus):
    dataset, originals, resolver, groups, _ = prepare_public_sample(corpus)
    aspects, revised = {}, []
    for task, previous in zip(dataset.tasks, originals, strict=True):
        plan = ASPECT_PLAN[task.id[-3:]]
        rows = tuple(
            Aspect(
                aspect_id=i, description=d, required_groups=[groups[task.id][n - 1].group_id for n in indices]
            )
            for i, d, indices in plan
        )
        aspects[task.id] = rows
        revised.append(
            previous.model_copy(update={"version": "2", "required_aspects": tuple(a.aspect_id for a in rows)})
        )
    return dataset.model_copy(update={"version": "2"}), tuple(revised), resolver, groups, aspects, originals


# Exact canonical locations inspected before execution under glyph-structure-v2.
# These are NEW proposals, not fuzzy mappings or edits to the legacy parser's Gold.
LOCATIONS = {
    "usgs-author": ("usgs-c1301", (("page-2-line-3-part-0", "By Dale W. Blevins"),)),
    "usgs-dam": ("usgs-c1301", (("page-1-line-9-part-0", "1937Fort Peck Dam closed in Montana."),)),
    "must": (
        "rfc2119",
        (("page-0-line-21-part-0", "1. MUST"), ("page-0-line-22-part-0", "absolute requirement")),
    ),
    "taxonomy": (
        "nist800145",
        (("page-5-line-4-part-0", "five essential"), ("page-5-line-5-part-0", "models.")),
    ),
    "iaas": (
        "nist800145",
        (
            ("page-6-line-7-part-0", "consumer is able"),
            ("page-6-line-8-part-0", "systems and applications"),
            ("page-6-line-9-part-0", "control over operating systems"),
        ),
    ),
    "saas": (
        "nist800145",
        (("page-5-line-37-part-0", "does not manage"), ("page-5-line-38-part-0", "operating systems")),
    ),
    "years": ("rfc3339", (("page-2-line-60-part-0", "four digit years"),)),
    "location": (
        "nist800145",
        (
            ("page-5-line-17-part-0", "exact"),
            ("page-5-line-18-part-0", "higher level"),
            ("page-5-line-19-part-0", "country"),
        ),
    ),
    "hour": (
        "rfc3339",
        (
            ("page-8-line-6-part-0", 'hour to be "24"'),
            ("page-8-line-7-part-0", '"00" and "23"'),
            ("page-8-line-8-part-0", "reduce confusion"),
        ),
    ),
    "paas": (
        "nist800145",
        (
            ("page-6-line-2-part-0", "not manage"),
            ("page-6-line-3-part-0", "deployed applications"),
            ("page-6-line-4-part-0", "configuration settings"),
        ),
    ),
}

TASK_PLAN = (
    (
        "must",
        "What does RFC2119 MUST mean?",
        ("must",),
        ("rfc2119",),
        "001",
        ("single_fact", "source_attribution"),
    ),
    (
        "taxonomy",
        "According to NIST SP800-145, how many essential characteristics, service models and deployment models are there?",
        ("taxonomy",),
        ("nist800145",),
        "006",
        ("multi_aspect",),
    ),
    (
        "os-control",
        "Compare IaaS and SaaS consumer control over operating systems in NIST SP800-145.",
        ("iaas", "saas"),
        ("nist800145",),
        "015",
        ("multi_aspect", "cross_paragraph"),
    ),
    (
        "normative-years",
        "Using RFC3339 and RFC2119, is generating four-digit years a requirement or a recommendation, and why?",
        ("years", "must"),
        ("rfc3339", "rfc2119"),
        "021",
        ("multi_document", "cross_document", "multi_hop"),
    ),
    (
        "location",
        "Does NIST location independence forbid specifying even a country, state or datacenter?",
        ("location",),
        ("nist800145",),
        "037",
        ("boundary", "multi_aspect"),
    ),
    (
        "insufficient",
        "Which GPU instance size and provider does NIST SP800-145 recommend?",
        (),
        ("nist800145",),
        "029",
        ("unanswerable",),
    ),
    (
        "hour",
        "Does RFC3339 allow hour 24? Distinguish this profile from the quoted ISO8601 rule.",
        ("hour",),
        ("rfc3339",),
        "035",
        ("version", "source_attribution", "boundary"),
    ),
    (
        "paas",
        "What can a PaaS consumer control, what might they control, and what underlying infrastructure is excluded?",
        ("paas",),
        ("nist800145",),
        "046",
        ("multi_aspect", "location"),
    ),
    (
        "partial",
        "State the NIST cloud-model counts, then specify NIST's recommended GPU instance size.",
        ("taxonomy",),
        ("nist800145",),
        "006",
        ("partial_answerability", "boundary", "multi_aspect"),
    ),
    (
        "entity",
        "Attribute the definition of MUST and the cloud-model counts to the correct document.",
        ("must", "taxonomy"),
        ("rfc2119", "nist800145"),
        "006",
        ("source_attribution", "multi_document"),
    ),
    (
        "history-correction",
        "What operating-system control does the corrected IaaS consumer have, compared with SaaS?",
        ("iaas", "saas"),
        ("nist800145",),
        "015",
        ("correction", "history_pollution"),
    ),
    (
        "paraphrase",
        "Give the numbers of characteristics, service models and deployment models in the NIST definition of cloud computing.",
        ("taxonomy",),
        ("nist800145",),
        "006",
        ("multi_aspect", "positive_control"),
    ),
    (
        "usgs-author",
        "Who authored USGS Circular1301 (2006)?",
        ("usgs-author",),
        ("usgs-c1301",),
        "701",
        ("single_fact", "source_attribution", "domain_shift"),
    ),
    (
        "usgs-timeline",
        "According to Circular1301's construction timeline, when did Fort Peck Dam close, and in which state?",
        ("usgs-dam",),
        ("usgs-c1301",),
        "702",
        ("multi_aspect", "location", "domain_shift"),
    ),
)


def indexed_candidates(bindings):
    bindings = tuple(bindings)
    resolver = EvidenceResolver(bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id)
    support = {}
    for name, (source, locations) in LOCATIONS.items():
        b = resolver.by_source[source]
        ranges = []
        for block_id, expected in locations:
            block = next((v for v in b.blocks if v.block_id == block_id), None)
            if block is None or expected not in block.text:
                raise ValueError("authored_canonical_location_changed")
            r = SourceRange(
                source_id=source,
                source_version=b.source.version,
                source_sha256=b.source.sha256,
                parser_revision=b.parser_revision,
                canonical_sha256=b.canonical_sha256,
                block_id=block_id,
                start_offset=0,
                end_offset=len(block.text),
                quote_sha256=text_digest(block.text),
                page_number=block.boxes[0].page_index + 1,
            )
            resolver.resolve(r)
            ranges.append(r)
        support[name] = SupportGroup(group_id=name, alternatives=[ranges])
    tasks, gold, groups, aspects, metadata = [], [], {}, {}, {}
    for name, question, supports, sources, legacy, tags in TASK_PLAN:
        identity = "e1b-" + name
        selected = tuple(support[x] for x in supports)
        plan = ASPECT_PLAN[legacy]
        # Whole exact structural clauses support multiple distinct propositions;
        # necessary aspects remain independent judgement units.
        rows = tuple(
            Aspect(
                aspect_id=i,
                description=d,
                required_groups=["iaas" if i == "iaas-os-control" else "saas"]
                if name in {"os-control", "history-correction"}
                else ["years" if i == "four-digit-years" else "must"]
                if name == "normative-years"
                else list(supports),
            )
            for i, d, _ in plan
        )
        if name == "entity":
            rows = (
                Aspect(
                    aspect_id="rfc-attribution", description="RFC2119 defines MUST.", required_groups=["must"]
                ),
                Aspect(
                    aspect_id="nist-attribution",
                    description="NIST SP800-145 defines cloud counts 5/3/4.",
                    required_groups=["taxonomy"],
                ),
            )
        history = (
            ("User: I meant SaaS.", "User correction: I meant IaaS, not SaaS.")
            if name == "history-correction"
            else ()
        )
        task = Task(
            id=identity,
            family_id="e1b-family-"
            + ("taxonomy" if name in {"partial", "paraphrase"} else "os-control" if history else name),
            split="Development",
            question=question,
            source_ids=sources,
            source_groups=tuple("source:" + s for s in sources),
            correlation_keys=("legacy-case:cw-public-" + legacy,),
            variant_of=("e1b-taxonomy",)
            if name in {"partial", "paraphrase"}
            else ("e1b-os-control",)
            if history
            else (),
            dimensions=tags,
            difficulty="hard" if name in {"normative-years", "entity", "partial"} else "intermediate",
            history_turns=len(history),
            necessary_evidence_count=sum(len(r) for g in selected for r in g.alternatives),
        )
        tasks.append(task)
        gold.append(
            Gold(
                id=identity + "-gold",
                version="1",
                task_id=identity,
                status="PROVISIONAL",
                answerable=None if name == "partial" else name != "insufficient",
                required_aspects=tuple(a.aspect_id for a in rows),
                reference="; ".join(a.description for a in rows) or "Insufficient scoped evidence.",
                evidence_refs=tuple(digest(g) for g in selected),
            )
        )
        groups[identity], aspects[identity] = selected, rows
        metadata[identity] = dict(
            history=history,
            effective_query=question,
            history_interpretation="NOT_EXECUTED" if history else "N/A",
            answerability="PARTIAL"
            if name == "partial"
            else "UNANSWERABLE"
            if name == "insufficient"
            else "ANSWERABLE",
            unsupported_requested_aspects=("GPU-instance recommendation",) if name == "partial" else (),
            partial_boundary_review="Required independent refusal/overanswer unit; finite range coverage alone cannot score it."
            if name == "partial"
            else None,
        )
    dataset = Dataset(
        id="e1b-real-index-development",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        sources=tuple(b.source for b in bindings),
        tasks=tuple(tasks),
        license="Per-source notices; local-only full text",
        provenance="AI-authored inspected canonical-location proposals; not Human Gold",
        limitations=(
            "Exposed Development PDFs and source-connected components; no independent certification.",
            "History tasks use frozen effective queries; no real Conversation interpretation/LLM execution.",
            "Partial answerability has a separate human refusal/overanswer unit; Gold.answerable remains None.",
        ),
    )
    return dataset, tuple(gold), groups, aspects, metadata
