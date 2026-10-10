"""Authored, exposed E2 Development tasks; no Human labels or product tuning.

Selectors are frozen against original PDF bytes and the production glyph parser.
All necessary aspects are independent provisional review units.  The eight
follow-ups use real prior accepted product turns, never fabricated history.
"""

from collections import Counter
from types import SimpleNamespace

from citeweave.evaluation.foundation.contracts import Dataset, Gold, Task, digest
from citeweave.evaluation.foundation.coverage import coverage_report
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup
from citeweave.evidence import digest as text_digest

# Clause key -> source, zero-based physical page, inclusive canonical line bounds.
# Physical page/line IDs are representation-specific, not printed pagination.
CLAUSES = {
    "must": ("rfc2119", 0, 21, 22),
    "must-not": ("rfc2119", 0, 23, 24),
    "should": ("rfc2119", 0, 25, 28),
    "should-not": ("rfc2119", 0, 29, 33),
    "may-choice": ("rfc2119", 1, 1, 4),
    "may-interoperate": ("rfc2119", 1, 5, 11),
    "imperatives": ("rfc2119", 1, 13, 19),
    "security": ("rfc2119", 1, 21, 28),
    "rfc-author": ("rfc2119", 0, 0, 3),
    "ietf-scope": ("rfc2119", 0, 10, 18),
    "years": ("rfc3339", 2, 60, 60),
    "two-years": ("rfc3339", 3, 1, 4),
    "offset": ("rfc3339", 4, 10, 14),
    "ordering-a": ("rfc3339", 4, 55, 60),
    "ordering-b": ("rfc3339", 5, 0, 0),
    "hour": ("rfc3339", 8, 6, 8),
    "seconds": ("rfc3339", 7, 51, 59),
    "future-leap": ("rfc3339", 8, 0, 4),
    "case-a": ("rfc3339", 6, 56, 60),
    "case-b": ("rfc3339", 7, 0, 4),
    "appendix": ("rfc3339", 10, 13, 19),
    "zone-history": ("rfc3339", 4, 1, 6),
    "fractions": ("rfc3339", 5, 38, 48),
    "leap-year": ("rfc3339", 2, 19, 24),
    "counts": ("nist800145", 5, 4, 5),
    "saas": ("nist800145", 5, 33, 40),
    "iaas": ("nist800145", 6, 5, 10),
    "paas": ("nist800145", 6, 1, 4),
    "location": ("nist800145", 5, 14, 20),
    "elastic": ("nist800145", 5, 21, 24),
    "metering": ("nist800145", 5, 25, 30),
    "private-cloud": ("nist800145", 6, 13, 16),
    "public-cloud": ("nist800145", 6, 22, 24),
    "hybrid-cloud": ("nist800145", 6, 25, 28),
    "purpose": ("nist800145", 4, 22, 26),
    "nist-author": ("nist800145", 0, 3, 7),
    "usgs-author": ("usgs-c1301", 2, 0, 3),
    "usgs-author-body": ("usgs-c1301", 6, 0, 2),
    "fort-peck": ("usgs-c1301", 1, 9, 9),
    "channels": ("usgs-c1301", 1, 6, 13),
    "unit-comparison": ("usgs-c1301", 5, 15, 21),
    "sediment-change": ("usgs-c1301", 12, 32, 43),
    "ecology": ("usgs-c1301", 12, 43, 46),
    "velocities": ("usgs-c1301", 12, 35, 46),
    "sampling-bias": ("usgs-c1301", 8, 9, 16),
    "turbidity-method": ("usgs-c1301", 11, 24, 35),
    "cache-key": ("rfc9111", 5, 25, 32),
    "freshness-order": ("rfc9111", 12, 7, 16),
    "freshness-equality": ("rfc9111", 11, 22, 24),
    "authorization": ("rfc9111", 9, 1, 7),
    "response-no-cache": ("rfc9111", 22, 14, 18),
    "response-no-store": ("rfc9111", 22, 32, 34),
    "no-store-privacy": ("rfc9111", 23, 1, 9),
    "must-understand": ("rfc9111", 22, 4, 10),
    "vary": ("rfc9111", 10, 7, 21),
    "incomplete": ("rfc9111", 8, 13, 24),
    "combine": ("rfc9111", 8, 25, 31),
    "stale": ("rfc9111", 14, 15, 22),
    "must-revalidate": ("rfc9111", 21, 25, 32),
    "private-qualified": ("rfc9111", 23, 16, 24),
    "directive-direction": ("rfc9111", 19, 11, 23),
    "extension": ("rfc9111", 24, 31, 33),
    "set-cookie": ("rfc9111", 28, 22, 25),
    "only-cached": ("rfc9111", 21, 9, 13),
    "overflow": ("rfc9111", 5, 4, 15),
    "s-maxage": ("rfc9111", 24, 20, 28),
    "old-warning": ("rfc2616", 148, 29, 44),
    "new-warning": ("rfc9111", 26, 27, 31),
    "old-query-a": ("rfc2616", 96, 36, 42),
    "new-query": ("rfc9111", 13, 1, 8),
    "old-invalidation": ("rfc2616", 97, 15, 27),
    "old-global": ("rfc2616", 97, 3, 7),
    "new-invalidation": ("rfc9111", 18, 10, 27),
    "fs-drought": ("usgs-fs2007-3034", 1, 40, 44),
    "fs-rainfall": ("usgs-fs2007-3034", 1, 46, 59),
    "fs-reservoir": ("usgs-fs2007-3034", 1, 57, 63),
    "fs-consumption": ("usgs-fs2007-3034", 2, 3, 40),
    "fs-groundwater": ("usgs-fs2007-3034", 3, 4, 24),
    "fs-pumping": ("usgs-fs2007-3034", 3, 25, 50),
}


HARD_FAMILIES = {
    "optional-interoperation",
    "source-ownership",
    "four-digit-years",
    "lexical-order",
    "hour-profile",
    "leap-second-boundaries",
    "future-leap-absence",
    "timestamp-case",
    "cloud-os-control",
    "cloud-elasticity",
    "hybrid-cloud-identity",
    "usgs-unit-exception",
    "usgs-sediment-change",
    "usgs-velocity-contrast",
    "usgs-sampling-comparability",
    "freshness-precedence",
    "freshness-equality",
    "authorization-exceptions",
    "no-cache-no-store",
    "must-understand-override",
    "vary-match",
    "incomplete-response",
    "combine-partials",
    "disconnected-stale",
    "qualified-private",
    "directive-semantics",
    "version-warning",
    "version-query-heuristic",
    "version-invalidation-boundary",
    "version-invalidation-scope",
    "fs-rainfall-yield",
    "fs-reservoir-timescale",
    "fs-consumptive-accounting",
    "fs-groundwater-share",
    "fs-pumping-conditions",
}


def a(identity, description, *clauses):
    return (identity, description, clauses)


def t(
    identity,
    question,
    aspects,
    tags=(),
    *,
    sources=(),
    difficulty=None,
    answerability="ANSWERABLE",
    unsupported=(),
    followup=None,
):
    return dict(
        id=identity,
        question=question,
        aspects=aspects,
        tags=tags,
        sources=sources,
        difficulty=difficulty or ("hard" if identity in HARD_FAMILIES else "intermediate"),
        answerability=answerability,
        unsupported=unsupported,
        followup=followup,
    )


TASK_PLAN = (
    t(
        "normative-must",
        "In RFC2119, what force do MUST, REQUIRED and SHALL carry?",
        (a("absolute", "Each denotes an absolute specification requirement.", "must"),),
        ("single_fact", "normative_condition"),
        difficulty="basic",
        followup=(
            "Correction: I meant SHOULD or RECOMMENDED. When may an implementation take a different course, and what must it weigh?",
            (
                a("exception", "Particular circumstances may justify deviation.", "should"),
                a(
                    "implications",
                    "The full implications must be understood and carefully weighed.",
                    "should",
                ),
            ),
        ),
    ),
    t(
        "normative-prohibition",
        "Distinguish MUST NOT from SHOULD NOT in RFC2119, including whether exceptions can be justified.",
        (
            a("absolute-prohibition", "MUST NOT/SHALL NOT denotes absolute prohibition.", "must-not"),
            a(
                "qualified-prohibition",
                "SHOULD NOT permits justified cases after implications and case are carefully weighed.",
                "should-not",
            ),
        ),
        ("multi_aspect", "negation", "normative_condition"),
    ),
    t(
        "optional-interoperation",
        "A vendor says an RFC2119 OPTIONAL feature lets implementations abandon interoperability with vendors omitting it. Is that conclusion supported? Explain both directions.",
        (
            a("choice", "Including or omitting the feature is optional.", "may-choice"),
            a(
                "without-option",
                "The implementation omitting the option MUST interoperate with one including it, perhaps with reduced functionality.",
                "may-interoperate",
            ),
            a(
                "with-option",
                "The implementation including the option MUST interoperate with one omitting it, except for the optional feature.",
                "may-interoperate",
            ),
        ),
        ("counterfactual", "multi_aspect", "normative_condition"),
    ),
    t(
        "imperative-limits",
        "Under RFC2119, when may normative imperatives be used, and may they impose an arbitrary implementation method?",
        (
            a(
                "interoperation-harm",
                "Imperatives are used sparingly for required interoperation or limiting potentially harmful behavior.",
                "imperatives",
            ),
            a(
                "method-boundary",
                "They must not impose a particular method unnecessary for interoperability.",
                "imperatives",
            ),
        ),
        ("normative_condition", "negation", "multi_aspect"),
    ),
    t(
        "normative-security",
        "What responsibility does RFC2119 place on document authors concerning the security implications of ignoring requirements or recommendations, and why?",
        (
            a("explain", "Authors should elaborate the security implications of noncompliance.", "security"),
            a(
                "reason",
                "Effects may be subtle and implementors lack the original experience and discussion.",
                "security",
            ),
        ),
        ("cross_paragraph", "multi_aspect"),
    ),
    t(
        "source-ownership",
        "Attribute RFC2119's requirement-level vocabulary and SP800-145's cloud definition to their source organizations; does either source identify a recommended GPU vendor?",
        (
            a("ietf", "RFC2119 interprets requirement words in IETF documents.", "ietf-scope"),
            a("nist", "SP800-145 is the NIST cloud definition.", "nist-author", "counts"),
        ),
        ("source_attribution", "multi_document", "partial_answerability"),
        answerability="PARTIAL",
        unsupported=("recommended GPU vendor",),
    ),
    t(
        "four-digit-years",
        "Using RFC3339 and RFC2119, determine whether Internet protocols generating four-digit years is mandatory or merely recommended.",
        (
            a("four-digits", "RFC3339 says Internet protocols MUST generate four-digit years.", "years"),
            a("force", "RFC2119 defines MUST as absolute requirement.", "must"),
        ),
        ("multi_document", "multi_hop", "normative_condition"),
    ),
    t(
        "two-digit-receipt",
        "RFC3339 deprecates two-digit years. Under precisely what condition should a received two-digit year be accepted? Include the document's safe-use examples.",
        (
            a("deprecated", "Two-digit years are deprecated.", "two-years"),
            a(
                "conditional",
                "Accept only if incorrect interpretation cannot cause protocol or processing failure, for example logging or tracing.",
                "two-years",
            ),
        ),
        ("normative_condition", "multi_aspect"),
    ),
    t(
        "unknown-offset",
        "In RFC3339, does -00:00 mean the same thing as Z or +00:00? State what is known and unknown.",
        (
            a("unknown-local", "UTC time is known while local offset is unknown.", "offset"),
            a(
                "distinction",
                "Z/+00:00 imply UTC is the preferred reference; -00:00 differs semantically.",
                "offset",
            ),
        ),
        ("negation", "multi_aspect"),
        followup=(
            "I previously described -00:00 as the preferred UTC reference. Correct that statement and explain what the minus sign convention conveys here.",
            (
                a(
                    "correction",
                    "-00:00 denotes known UTC time with unknown local offset, unlike preferred-reference Z/+00:00.",
                    "offset",
                ),
            ),
        ),
    ),
    t(
        "lexical-order",
        "What simultaneous conditions does RFC3339 require before sorting timestamps as strings produces chronological order?",
        (
            a("zone", "The time zones must be the same.", "ordering-a"),
            a(
                "zone-spelling",
                "They must use the same zone string, such as all Z or all +00:00.",
                "ordering-a",
            ),
            a(
                "precision",
                "All must have the same number of fractional-second digits.",
                "ordering-a",
                "ordering-b",
            ),
        ),
        ("multi_aspect", "cross_paragraph", "normative_condition"),
    ),
    t(
        "hour-profile",
        "Can an RFC3339 timestamp use hour 24 because ISO8601 permits it? Give the profile's allowed interval and the attribution boundary.",
        (
            a("interval", "RFC3339 limits hour to 00 through 23.", "hour"),
            a("iso-boundary", "The contrast concerns ISO8601 permission, not RFC3339 permission.", "hour"),
        ),
        ("source_attribution", "version", "negation"),
        followup=(
            "Then should the ISO8601 grammar in Appendix A override the Internet profile? Identify its version, status and authoritative reference.",
            (
                a(
                    "edition",
                    "Appendix A is based on ISO8601's 1988 version and may differ from the 2000 revision.",
                    "appendix",
                ),
                a(
                    "authority",
                    "The grammar is informational, may contain errors, and ISO8601 remains authoritative.",
                    "appendix",
                ),
                a("profile", "The RFC3339 profile still limits hour to 00-23.", "hour"),
            ),
        ),
    ),
    t(
        "leap-second-boundaries",
        "Under RFC3339, when can time-second be 60, 59 or 58, and does a local time zone change the instant of the leap second?",
        (
            a("positive", "60 is allowed at the end of a month with an inserted leap second.", "seconds"),
            a("negative", "A removed leap second gives maximum 58; otherwise maximum is 59.", "seconds"),
            a(
                "zone",
                "The point shifts by the local zone offset and occurs at the same global instant.",
                "seconds",
            ),
        ),
        ("multi_aspect", "normative_condition"),
    ),
    t(
        "future-leap-absence",
        "Using only the July2002 RFC3339 source, give the exact date of the first leap second after2026 and the announcement deadline for that specific event.",
        (),
        ("unanswerable", "version", "boundary"),
        sources=("rfc3339",),
        answerability="UNANSWERABLE",
        unsupported=("exact future leap-second date", "event-specific announcement deadline"),
    ),
    t(
        "timestamp-case",
        "Does RFC3339 universally require uppercase T and Z? Distinguish its base syntax from restrictions allowed to adopting specifications.",
        (
            a("base", "Base syntax permits lowercase t/z.", "case-a"),
            a(
                "adopter",
                "Specifications in case-sensitive environments may further require uppercase T/Z.",
                "case-b",
            ),
        ),
        ("normative_condition", "negation", "cross_paragraph"),
    ),
    t(
        "historical-zones",
        "Can RFC3339's numeric offset exactly represent every historical time zone? Explain the granularity and the required remedy.",
        (
            a("minutes", "Numeric offsets represent only integral numbers of minutes.", "zone-history"),
            a(
                "remedy",
                "For exact timestamps with nonintegral historical offsets, applications must convert to a representable zone.",
                "zone-history",
            ),
        ),
        ("boundary", "multi_aspect"),
    ),
    t(
        "rare-options",
        "Why does RFC3339 discourage rarely used format options, and which rare option remains in its profile with which intended uses?",
        (
            a(
                "testing",
                "Rare options receive less testing, so parsing defects and interoperability problems are harder to discover.",
                "fractions",
            ),
            a(
                "option",
                "Fractional seconds remain for strict ordering or unusual precision requirements.",
                "fractions",
            ),
        ),
        ("multi_aspect", "cross_paragraph"),
    ),
    t(
        "cloud-counts",
        "According to NIST SP800-145, how many essential characteristics, service models and deployment models compose its cloud model?",
        (
            a("characteristics", "Five essential characteristics.", "counts"),
            a("services", "Three service models.", "counts"),
            a("deployments", "Four deployment models.", "counts"),
        ),
        ("multi_aspect",),
        difficulty="basic",
        followup=(
            "Keep those three counts, then give NIST's recommended GPU instance size for that model. Separate what the source does and does not specify.",
            (
                a("characteristics", "Five essential characteristics.", "counts"),
                a("services", "Three service models.", "counts"),
                a("deployments", "Four deployment models.", "counts"),
            ),
        ),
    ),
    t(
        "cloud-os-control",
        "Compare NIST IaaS and SaaS consumer control over operating systems, including the underlying-infrastructure boundary.",
        (
            a(
                "iaas",
                "IaaS consumers control operating systems but not underlying cloud infrastructure.",
                "iaas",
            ),
            a("saas", "SaaS consumers do not control underlying operating systems.", "saas"),
        ),
        ("multi_aspect", "cross_paragraph"),
        followup=(
            "Correction: I now mean PaaS. What does the consumer control, what control is only possible, and what infrastructure remains excluded?",
            (
                a("apps", "Consumers control deployed applications.", "paas"),
                a(
                    "possible",
                    "Hosting-environment configuration control is possible, not guaranteed.",
                    "paas",
                ),
                a(
                    "excluded",
                    "Underlying network, servers, operating systems and storage remain outside their control.",
                    "paas",
                ),
            ),
        ),
    ),
    t(
        "cloud-location",
        "Does NIST resource pooling forbid a customer from choosing even a country or datacenter? Distinguish exact location from the permitted abstraction.",
        (
            a("exact", "Customers generally lack control or knowledge of exact location.", "location"),
            a("higher", "They may be able to specify country, state or datacenter.", "location"),
        ),
        ("negation", "normative_condition", "multi_aspect"),
    ),
    t(
        "cloud-elasticity",
        "Does NIST rapid elasticity guarantee actually unlimited resources and automatic scaling in every case? Give its qualified wording.",
        (
            a(
                "automatic",
                "Capabilities may scale automatically in some cases, rather than invariably.",
                "elastic",
            ),
            a(
                "appearance",
                "To the consumer capabilities often appear unlimited; actual unlimited capacity is not guaranteed.",
                "elastic",
            ),
        ),
        ("negation", "normative_condition", "counterfactual"),
    ),
    t(
        "cloud-metering",
        "What does NIST measured service meter, and what visibility does it provide to which parties?",
        (
            a(
                "abstraction",
                "Metering uses an abstraction appropriate to service, such as storage, processing, bandwidth or active accounts.",
                "metering",
            ),
            a(
                "visibility",
                "Usage can be monitored, controlled and reported, providing transparency to both provider and consumer.",
                "metering",
            ),
        ),
        ("multi_aspect",),
    ),
    t(
        "private-cloud-boundary",
        "Must a NIST private cloud be owned and operated by its only customer on that customer's premises? State the actual exclusivity, ownership and location rules.",
        (
            a(
                "exclusive",
                "Exclusive use is by one organization comprising multiple consumers.",
                "private-cloud",
            ),
            a(
                "owner",
                "Organization, third party or combination may own/manage/operate it.",
                "private-cloud",
            ),
            a("location", "It may exist on or off premises.", "private-cloud"),
        ),
        ("multi_aspect", "negation"),
    ),
    t(
        "public-cloud-owner",
        "In NIST SP800-145, does public cloud mean government ownership? Explain who may operate it, who may use it, and where it exists.",
        (
            a("open-use", "It is provisioned for open general-public use.", "public-cloud"),
            a(
                "ownership",
                "Business, academic or government organization, or combinations, may own/manage/operate it.",
                "public-cloud",
            ),
            a("premises", "It exists on the provider's premises.", "public-cloud"),
        ),
        ("source_attribution", "multi_aspect", "negation"),
    ),
    t(
        "hybrid-cloud-identity",
        "What must remain distinct in a NIST hybrid cloud, how are its components linked, and what capability does that link enable?",
        (
            a(
                "identity",
                "Two or more distinct private/community/public infrastructures retain unique identities.",
                "hybrid-cloud",
            ),
            a("link", "Standardized or proprietary technology binds them.", "hybrid-cloud"),
            a(
                "portability",
                "The link enables data and application portability, such as cloud bursting.",
                "hybrid-cloud",
            ),
        ),
        ("multi_aspect", "multi_hop"),
    ),
    t(
        "taxonomy-purpose",
        "Does NIST's taxonomy prescribe a required cloud deployment method or business operation? State its intended comparison role and its limitation.",
        (
            a("comparison", "The definition enables broad comparisons and baseline discussion.", "purpose"),
            a(
                "not-prescriptive",
                "The taxonomy is not intended to prescribe or constrain a deployment, delivery or business method.",
                "purpose",
            ),
        ),
        ("normative_condition", "negation"),
    ),
    t(
        "cloud-gpu-absence",
        "Which GPU vendor and exact instance size does NIST SP800-145 recommend for deploying an LLM?",
        (),
        ("unanswerable", "boundary"),
        sources=("nist800145",),
        answerability="UNANSWERABLE",
        unsupported=("GPU vendor", "LLM instance size"),
    ),
    t(
        "usgs-provenance",
        "An irrelevant note lists NIST cloud-model counts5/3/4. Independently attribute USGS Circular1301: who authored it, what river does its title name, and which three measured properties does it cover?",
        (
            a("author", "Dale W. Blevins authored it.", "usgs-author"),
            a("river", "The Missouri River.", "usgs-author"),
            a("sediment", "Suspended sediment.", "usgs-author"),
            a("turbidity", "Turbidity.", "usgs-author"),
            a("velocity", "Velocity.", "usgs-author"),
        ),
        ("source_attribution", "domain_shift", "multi_aspect", "noise", "metamorphic"),
        difficulty="intermediate",
    ),
    t(
        "usgs-fort-peck",
        "According to Circular1301's timeline, when did Fort Peck Dam close and in which state?",
        (a("year", "1937.", "fort-peck"), a("state", "Montana.", "fort-peck")),
        ("multi_aspect", "domain_shift"),
        difficulty="basic",
    ),
    t(
        "usgs-channel-editions",
        "Compare the navigation channel dimensions and construction periods in Circular1301's 1930s and 1950s timeline; include when the five additional large dams closed.",
        (
            a(
                "early",
                "1930-1936: channel six feet deep and200feet wide with bank stabilization.",
                "channels",
            ),
            a("later", "1950-1962: nine feet deep and300feet wide with bank stabilization.", "channels"),
            a("dams", "Five more large dams closed1952-1963 in North and South Dakota.", "channels"),
        ),
        ("multi_aspect", "temporal", "domain_shift"),
    ),
    t(
        "usgs-unit-exception",
        "When does Circular1301 treat historical ppm and modern mg/L sediment results as comparable without conversion, and which observations are explicit exceptions?",
        (
            a(
                "threshold",
                "Below10000mg/L density correction is less than1percent, below collection/analysis error.",
                "unit-comparison",
            ),
            a(
                "exceptions",
                "Three large concentrations attributed to William Clark, Meriwether Lewis and Edward Harris are converted for comparison.",
                "unit-comparison",
            ),
        ),
        ("normative_condition", "multi_aspect", "domain_shift"),
    ),
    t(
        "usgs-sediment-change",
        "What magnitude and timing of decline in lower-Missouri median suspended sediment does Circular1301 conclude, and what is the caveat about early observations?",
        (
            a(
                "magnitude",
                "Medians appear to have decreased by at least70-80percent from predevelopment.",
                "sediment-change",
            ),
            a(
                "timing",
                "Most decrease followed dam closure and massive stabilization in1950s-1960s.",
                "sediment-change",
            ),
            a(
                "caveat",
                "Two semiquantitative Clark/Harris observations imply greater maximum reductions but their reliability is qualified.",
                "sediment-change",
            ),
        ),
        ("multi_aspect", "cross_paragraph", "domain_shift"),
    ),
    t(
        "usgs-ecology-boundary",
        "Does Circular1301 document ecological changes caused by increased water clarity, or propose possible changes? Separate observation from hypothesis.",
        (
            a(
                "not-documented",
                "Ecological changes resulting from sediment/turbidity decline had not been documented.",
                "ecology",
            ),
            a(
                "postulated",
                "Possible ecological changes are postulated from aquatic-ecology principles.",
                "ecology",
            ),
        ),
        ("boundary", "negation", "domain_shift"),
    ),
    t(
        "usgs-velocity-contrast",
        "Does Circular1301 support the claim that the river was uniformly slower before bank stabilization? Distinguish historical mean velocities from maxima at Waverly.",
        (
            a(
                "means",
                "Means are similar; predevelopment mean measurements are0.2-0.8ft/s slower.",
                "velocities",
            ),
            a(
                "maxima",
                "Maximum velocities before stabilization were substantially greater, opposing a uniformly slower characterization.",
                "velocities",
            ),
        ),
        ("conflict", "counterfactual", "multi_aspect", "domain_shift"),
    ),
    t(
        "usgs-sampling-comparability",
        "Why should Teichmann's1900 median suspended-sediment concentration not be treated as an unbiased full-year median in Circular1301?",
        (
            a("missing-season", "Samples omitted October1,1899 through January23,1900.", "sampling-bias"),
            a(
                "bias",
                "That omitted season had low, less turbid water, so the reported median was greater than the annual median.",
                "sampling-bias",
            ),
        ),
        ("multi_hop", "normative_condition", "domain_shift"),
    ),
    t(
        "cache-key",
        "According to RFC9111, what minimally composes a cache key, and how can content negotiation add request information to it?",
        (
            a("minimum", "Request method and target URI minimally compose the key.", "cache-key"),
            a(
                "vary",
                "Vary can incorporate original request header fields to distinguish negotiated responses.",
                "cache-key",
            ),
        ),
        ("multi_aspect",),
        difficulty="intermediate",
    ),
    t(
        "freshness-precedence",
        "In RFC9111, select explicit freshness lifetime for a shared cache receiving s-maxage=30, max-age=120 and Expires300seconds after Date; then state the private-cache result.",
        (
            a("shared", "Shared cache uses s-maxage30 first.", "freshness-order"),
            a(
                "private",
                "Private cache uses max-age120 because s-maxage applies to shared caches.",
                "freshness-order",
            ),
        ),
        ("multi_hop", "normative_condition", "conflict"),
        followup=(
            "Correction: I mean the shared cache after those30seconds have elapsed. May it reuse that stale s-maxage response without successful origin validation?",
            (
                a(
                    "stale",
                    "A shared cache MUST NOT reuse stale s-maxage response until successful origin validation.",
                    "s-maxage",
                ),
            ),
        ),
    ),
    t(
        "freshness-equality",
        "RFC9111 gives a strict freshness comparison. Is freshness_lifetime=60 with current_age=60 still fresh, and why?",
        (
            a(
                "strict",
                "Freshness requires lifetime greater than age, so equality is not fresh.",
                "freshness-equality",
            ),
        ),
        ("boundary", "multi_hop"),
    ),
    t(
        "authorization-exceptions",
        "Can a shared RFC9111 cache ever reuse a response to an Authorization request? List the three enabling response directives and the condition on their use.",
        (
            a(
                "default",
                "Shared reuse is prohibited unless an enabling response directive is present.",
                "authorization",
            ),
            a("must-revalidate", "must-revalidate is an enabling directive.", "authorization"),
            a("public", "public is an enabling directive.", "authorization"),
            a("s-maxage", "s-maxage is an enabling directive.", "authorization"),
            a(
                "conditions",
                "The cache must conform to the chosen directive's requirements for that response.",
                "authorization",
            ),
        ),
        ("multi_aspect", "normative_condition"),
    ),
    t(
        "no-cache-no-store",
        "Distinguish unqualified no-cache and no-store response directives in RFC9111; is storage prohibition the meaning of both?",
        (
            a(
                "no-cache",
                "Unqualified no-cache bars reuse without forwarding for successful validation.",
                "response-no-cache",
            ),
            a(
                "no-store",
                "no-store prohibits storing request/response and using the response for another request, subject to the documented must-understand exception.",
                "response-no-store",
                "must-understand",
            ),
        ),
        ("negation", "multi_aspect", "cross_paragraph"),
        followup=(
            "So my statement that no-cache itself forbids storage is wrong? Correct it without weakening the validation requirement.",
            (
                a(
                    "correction",
                    "no-cache can be stored but cannot satisfy another request without forwarding for successful validation.",
                    "response-no-cache",
                ),
            ),
        ),
    ),
    t(
        "must-understand-override",
        "RFC9111 describes a response carrying must-understand and no-store. What should a cache do if it implements must-understand and understands the status code's caching requirements?",
        (
            a(
                "limit",
                "must-understand limits caching to caches conforming to that status code's requirements.",
                "must-understand",
            ),
            a(
                "override",
                "Such a cache SHOULD ignore no-store when it understands and implements those requirements.",
                "must-understand",
            ),
        ),
        ("normative_condition", "negation", "multi_hop"),
    ),
    t(
        "vary-match",
        "In RFC9111, what match is required to reuse a Vary response without revalidation, how do absent fields compare, and what does Vary:* do?",
        (
            a("match", "All nominated presented request fields must match original request fields.", "vary"),
            a("absence", "An absent field matches only another absent field.", "vary"),
            a("wildcard", "A Vary member*always fails to match.", "vary"),
        ),
        ("multi_aspect", "normative_condition"),
    ),
    t(
        "incomplete-response",
        "When may RFC9111 store an incomplete200 GET response, what range support must it have, and when may that stored content satisfy a client?",
        (
            a(
                "storage",
                "Entire response headers must have arrived and incompleteness must be recorded.",
                "incomplete",
            ),
            a("support", "It must support Range, Content-Range and their units.", "incomplete"),
            a(
                "reuse",
                "Complete it or answer only a requested range wholly inside available content; partial output must be206.",
                "incomplete",
            ),
        ),
        ("multi_aspect", "normative_condition"),
    ),
    t(
        "combine-partials",
        "Can RFC9111 combine arbitrary partial transfers of a representation? Identify the validator condition and the remaining compliance condition.",
        (
            a("validator", "All ranges must share the same strong validator.", "combine"),
            a(
                "compliance",
                "The cache must comply with the referenced client requirements for partial-content responses.",
                "combine",
            ),
        ),
        ("normative_condition", "negation", "multi_aspect"),
    ),
    t(
        "disconnected-stale",
        "A disconnected cache has stale content marked must-revalidate. Under RFC9111 may it serve that content to improve availability, and which error does the specification recommend?",
        (
            a(
                "prohibition",
                "It MUST NOT ignore must-revalidate and cannot serve that stale response.",
                "must-revalidate",
            ),
            a(
                "error",
                "It MUST produce an error; SHOULD use504 unless a different error is more applicable.",
                "must-revalidate",
            ),
        ),
        ("normative_condition", "negation", "conflict"),
    ),
    t(
        "no-store-privacy",
        "Does RFC9111 no-store guarantee confidentiality against compromised caches or eavesdropping? Explain its two explicit limitations.",
        (
            a("cache", "Malicious or compromised caches may ignore the directive.", "no-store-privacy"),
            a("network", "Communication networks may permit eavesdropping.", "no-store-privacy"),
        ),
        ("negation", "multi_aspect", "boundary"),
    ),
    t(
        "qualified-private",
        "Under RFC9111, does private with a list of header names prohibit a shared cache from storing the whole response? State what must be removed and what may remain.",
        (
            a("restricted", "A shared cache MUST NOT store the listed header fields.", "private-qualified"),
            a(
                "remainder",
                "It MAY store the remainder without those fields, subject to section3constraints.",
                "private-qualified",
            ),
        ),
        ("normative_condition", "negation", "multi_aspect"),
    ),
    t(
        "directive-semantics",
        "RFC9111 cache directives appear in a request. Must they be copied to the response, are tokens case-sensitive, and must a forwarding proxy preserve them?",
        (
            a(
                "direction",
                "Directives are unidirectional and request presence does not imply response presence/copying.",
                "directive-direction",
            ),
            a("case", "Directive tokens compare case-insensitively.", "directive-direction"),
            a(
                "forward",
                "A proxy MUST pass directives through forwarded messages regardless of local significance.",
                "directive-direction",
            ),
        ),
        ("multi_aspect", "negation"),
    ),
    t(
        "unrecognized-extension",
        "How must an RFC9111 cache handle an unrecognized Cache-Control extension? Also give this RFC's recommended cache RAM capacity in GiB.",
        (a("ignore", "It MUST ignore unrecognized cache directives.", "extension"),),
        ("partial_answerability", "normative_condition"),
        answerability="PARTIAL",
        unsupported=("recommended cache RAM capacity",),
    ),
    t(
        "set-cookie-cache",
        "Does Set-Cookie by itself prevent caching in RFC9111? What should a server send if it wishes to control caching of such responses?",
        (
            a(
                "not-inhibit",
                "Set-Cookie does not itself inhibit caching; a cacheable response may satisfy subsequent requests.",
                "set-cookie",
            ),
            a(
                "control",
                "Servers are encouraged to emit appropriate Cache-Control response fields.",
                "set-cookie",
            ),
        ),
        ("negation", "normative_condition", "multi_aspect"),
    ),
    t(
        "only-if-cached",
        "For a cache honoring RFC9111 only-if-cached, which two response possibilities does the document recommend, and must a stored answer satisfy other request constraints?",
        (
            a(
                "stored",
                "SHOULD return a stored response consistent with the other request constraints.",
                "only-cached",
            ),
            a("failure", "Alternatively SHOULD return504 Gateway Timeout.", "only-cached"),
        ),
        ("normative_condition", "multi_aspect"),
    ),
    t(
        "version-warning",
        "Compare RFC2616's requirement for Warning110 on stale responses with RFC9111's treatment of the Warning field; identify which edition supports each rule.",
        (
            a("old", "RFC2616 requires Warning110 whenever the returned response is stale.", "old-warning"),
            a(
                "new",
                "RFC9111 obsoletes Warning because it is not widely generated/surfaced and other fields such as Age carry information.",
                "new-warning",
            ),
        ),
        ("multi_document", "version", "conflict", "source_attribution"),
    ),
    t(
        "version-query-heuristic",
        "Compare RFC2616's treatment of query URLs with RFC9111's discussion of heuristic freshness for such URIs. Do not present the old restriction as a current universal prohibition.",
        (
            a(
                "old",
                "RFC2616 says caches MUST NOT treat responses to query URLs as fresh unless the server provides an explicit expiration time.",
                "old-query-a",
            ),
            a(
                "new",
                "RFC9111 notes the previous query-component heuristic prohibition was not widely implemented and encourages explicit directives when origins wish to prevent caching.",
                "new-query",
            ),
        ),
        ("multi_document", "version", "source_attribution", "negation"),
    ),
    t(
        "version-invalidation-boundary",
        "Compare RFC2616 and RFC9111 on the boundary for invalidating Location/Content-Location URIs: what must match, and why is the restriction present?",
        (
            a("old", "RFC2616 requires the host part to match the Request-URI.", "old-invalidation"),
            a(
                "new",
                "RFC9111 prohibits invalidation when origins differ from the target URI's origin.",
                "new-invalidation",
            ),
            a(
                "reason",
                "The restriction helps prevent denial-of-service attacks.",
                "old-invalidation",
                "new-invalidation",
            ),
        ),
        ("multi_document", "version", "source_attribution", "multi_aspect"),
    ),
    t(
        "version-invalidation-scope",
        "Using RFC2616 and RFC9111, explain whether invalidation can guarantee every cache globally is updated; under RFC9111 distinguish mandatory target invalidation from optional other-URI invalidation.",
        (
            a(
                "global",
                "Both editions explain that invalidation does not guarantee all caches globally are updated; only traversed caches see the request.",
                "old-global",
                "new-invalidation",
            ),
            a(
                "target",
                "A non-error response to an unsafe or unknown-safety method MUST invalidate the target URI.",
                "new-invalidation",
            ),
            a(
                "other",
                "Other URIs MAY be invalidated subject to the same-origin restriction.",
                "new-invalidation",
            ),
        ),
        ("multi_document", "version", "multi_aspect", "boundary"),
        sources=("rfc2616", "rfc9111"),
    ),
    t(
        "fs-drought-baseline",
        "USGS FactSheet2007-3034 reports the driest four consecutive years at West Point. Give their dates, percentage of long-term streamflow, and the implication for water-supply reliability assessment.",
        (
            a("dates", "The years are1999-2002.", "fs-drought"),
            a("fraction", "Average streamflow is59percent of long-term average.", "fs-drought"),
            a(
                "implication",
                "Long-term average streamflow is not a good water-supply reliability measure.",
                "fs-drought",
            ),
        ),
        ("multi_aspect", "domain_shift"),
    ),
    t(
        "fs-rainfall-yield",
        "In USGS FactSheet2007-3034, compare rainfall converted to streamflow during1999-2002 and1900-1903, and state why local West Point rainfall is an imperfect basin-wide proxy.",
        (
            a("dry", "1999-2002 streamflow yield was29percent of average rainfall.", "fs-rainfall"),
            a("wet", "1900-1903 yield was50percent.", "fs-rainfall"),
            a(
                "proxy",
                "Rainfall at West Point is related to, but differs from, rainfall over the entire upstream basin.",
                "fs-rainfall",
            ),
        ),
        ("multi_aspect", "domain_shift", "boundary"),
    ),
    t(
        "fs-reservoir-timescale",
        "Does USGS FactSheet2007-3034 say reservoirs have no effect on Chattahoochee streamflow at West Point? Separate daily/seasonal effects from annual effects, and name the two reservoir start years.",
        (
            a("short", "Reservoirs affect daily, monthly and seasonal flow.", "fs-reservoir"),
            a("annual", "They have little effect on annual flow there.", "fs-reservoir"),
            a(
                "years",
                "Lake Lanier has regulated upstream flow since1956; West Point Lake since1974.",
                "fs-reservoir",
            ),
        ),
        ("multi_aspect", "domain_shift", "negation"),
    ),
    t(
        "fs-consumptive-accounting",
        "How does USGS FactSheet2007-3034 define consumptive use for a river and cumulative consumptive use for a reach? Does consumed water disappear from the hydrologic cycle?",
        (
            a(
                "difference",
                "Consumptive use equals withdrawals minus returns to that river.",
                "fs-consumption",
            ),
            a(
                "cumulative",
                "Cumulative use is the sum consumed upstream, not merely withdrawn from the reach.",
                "fs-consumption",
            ),
            a(
                "cycle",
                "The water remains in the hydrologic cycle but is unavailable to the stream during the accounting period.",
                "fs-consumption",
            ),
        ),
        ("multi_aspect", "domain_shift", "negation"),
    ),
    t(
        "fs-groundwater-share",
        "According to USGS FactSheet2007-3034, what share of2000 nonthermoelectric water withdrawals in the ACF basin came from groundwater, and where and for what use were most of those withdrawals?",
        (
            a(
                "share",
                "Groundwater provided37percent of nonthermoelectric withdrawals in2000.",
                "fs-groundwater",
            ),
            a("use-location", "Most were agricultural withdrawals in the lower basin.", "fs-groundwater"),
        ),
        ("multi_aspect", "domain_shift"),
        followup=(
            "Now use its October1999 modeling result: quantify irrigation pumping's reduction of groundwater discharge to streams, with units and the geographic scope; do not generalize it to every year or the entire basin.",
            (
                a("reduction", "The modeled reduction is56million gallons per day.", "fs-pumping"),
                a(
                    "scope",
                    "It concerns irrigation pumping in the lower ACF River Basin during October1999.",
                    "fs-pumping",
                ),
            ),
        ),
    ),
    t(
        "fs-pumping-conditions",
        "Using the authored text in USGS FactSheet2007-3034, explain how low rainfall and groundwater pumping change exchange with streams, and give a universally safe pumping rate for every ACF well if the text specifies one.",
        (
            a("reduced", "Low rainfall and high pumping reduce groundwater flow into streams.", "fs-pumping"),
            a("reversal", "Increased pumping can induce streamflow into the aquifer.", "fs-pumping"),
        ),
        ("multi_aspect", "partial_answerability", "domain_shift"),
        answerability="PARTIAL",
        unsupported=("universal safe pumping rate for every ACF well",),
    ),
)


PILOT_FAMILIES = (
    "normative-must",
    "four-digit-years",
    "hour-profile",
    "future-leap-absence",
    "cloud-counts",
    "cloud-os-control",
    "cloud-location",
    "usgs-unit-exception",
    "must-understand-override",
    "version-invalidation-boundary",
    "fs-drought-baseline",
    "fs-rainfall-yield",
)

CLAUSE_ALTERNATIVES = {"usgs-author": ("usgs-author-body",)}


def _validate_bindings(bindings):
    if {b.source.id: b.source.sha256 for b in bindings} != SOURCE_HASHES:
        raise ValueError("e2_frozen_source_manifest_changed")
    if {b.source.id: b.source.version for b in bindings} != SOURCE_EDITIONS:
        raise ValueError("e2_frozen_source_edition_changed")
    if any(b.parser_revision != "glyph-structure-v2" for b in bindings):
        raise ValueError("e2_frozen_parser_changed")


def _select_clause(binding, key):
    source, page, first, last = CLAUSES[key]
    if binding.source.id != source:
        raise ValueError("e2_clause_source_mismatch")
    selected = tuple(
        b
        for b in binding.blocks
        if b.block_id.startswith(f"page-{page}-line-") and first <= int(b.block_id.split("-")[3]) <= last
    )
    if not selected or digest([(b.block_id, b.text) for b in selected]) != CLAUSE_HASHES[key]:
        raise ValueError("e2_authored_canonical_clause_changed:" + key)
    return selected


def build_benchmark(bindings):
    """Bind authored Gold to actual PG READY identities; fail closed on drift."""
    bindings = tuple(bindings)
    if not bindings:
        raise ValueError("e2_empty_bindings")
    _validate_bindings(bindings)
    resolver = EvidenceResolver(bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id)
    support = {}
    for key, (source, _, _, _) in CLAUSES.items():
        binding = resolver.by_source[source]
        alternatives = []
        for alternative in (key, *CLAUSE_ALTERNATIVES.get(key, ())):
            ranges = []
            for block in _select_clause(binding, alternative):
                value = SourceRange(
                    source_id=source,
                    source_version=binding.source.version,
                    source_sha256=binding.source.sha256,
                    parser_revision=binding.parser_revision,
                    canonical_sha256=binding.canonical_sha256,
                    block_id=block.block_id,
                    start_offset=0,
                    end_offset=len(block.text),
                    quote_sha256=text_digest(block.text),
                    page_number=block.boxes[0].page_index + 1,
                )
                resolver.resolve(value)
                ranges.append(value)
            alternatives.append(ranges)
        support[key] = SupportGroup(group_id=key, alternatives=alternatives)
    tasks, golds, groups, aspects, metadata = [], [], {}, {}, {}
    for row in TASK_PLAN:
        turns = [(row["question"], row["aspects"])]
        if row["followup"]:
            turns.append(row["followup"])
        for turn_index, (question, proposed) in enumerate(turns):
            identity = "e2-" + row["id"] + ("-followup" if turn_index else "")
            clause_keys = tuple(dict.fromkeys(key for _, _, keys in proposed for key in keys))
            source_ids = tuple(dict.fromkeys((*row["sources"], *(CLAUSES[key][0] for key in clause_keys))))
            if not source_ids:
                raise ValueError("e2_task_scope_missing")
            selected = tuple(support[key] for key in clause_keys)
            units = tuple(
                Aspect(aspect_id=i, description=d, required_groups=list(keys)) for i, d, keys in proposed
            )
            family = "e2-family-" + row["id"]
            answerability = row["answerability"]
            unsupported = row["unsupported"]
            if row["id"] == "cloud-counts" and turn_index:
                answerability, unsupported = "PARTIAL", ("recommended GPU instance size",)
            tags = tuple(
                dict.fromkeys(
                    (
                        *row["tags"],
                        *(("multi_turn", "correction", "history_pollution") if len(turns) > 1 else ()),
                    )
                )
            )
            source_groups = tuple(
                sorted(
                    {
                        "publisher:"
                        + ("IETF" if s.startswith("rfc") else "USGS" if s.startswith("usgs") else "NIST")
                        for s in source_ids
                    }
                )
            )
            task = Task(
                id=identity,
                family_id=family,
                split="Development",
                question=question,
                source_ids=source_ids,
                source_groups=source_groups,
                correlation_keys=("e2-authored-family:" + row["id"],),
                variant_of=("e2-" + row["id"],) if turn_index else (),
                dimensions=tags,
                difficulty=row["difficulty"],
                history_turns=turn_index,
                necessary_evidence_count=sum(len(g.alternatives[0]) for g in selected),
            )
            tasks.append(task)
            golds.append(
                Gold(
                    id=identity + "-gold",
                    version="1",
                    task_id=identity,
                    status="PROVISIONAL",
                    answerable=True
                    if answerability == "ANSWERABLE"
                    else False
                    if answerability == "UNANSWERABLE"
                    else None,
                    required_aspects=tuple(unit.aspect_id for unit in units),
                    reference="; ".join(unit.description for unit in units)
                    or "Refuse unsupported scoped requests; no authoritative answer in the frozen edition.",
                    evidence_refs=tuple(digest(g) for g in selected),
                )
            )
            groups[identity], aspects[identity] = selected, units
            metadata[identity] = dict(
                mode="closed_loop" if len(turns) > 1 else "single_turn",
                sequence_index=turn_index,
                task_authoring_version="2" if turn_index else "1",
                previous_task_id="e2-" + row["id"] if turn_index else None,
                answerability=answerability,
                unsupported_requested_aspects=unsupported,
                exposure="DEVELOPMENT_EXPOSED",
                gold_status="PROVISIONAL",
                source_editions={s: resolver.by_source[s].source.version for s in source_ids},
                source_clusters=source_groups,
                variant_lineage=list(task.variant_of),
                pilot=row["id"] in PILOT_FAMILIES,
                history_execution="ACTUAL_ACCEPTED_PREFIX_REQUIRED" if turn_index else "INITIAL_TURN",
                control_status="AUTHORED_SINGLE_TURN_NO_PAIRED_EFFECT_ESTIMATE"
                if "metamorphic" in row["tags"] or "counterfactual" in row["tags"]
                else "N/A",
                review_status="PENDING_ACTUAL_HUMAN_REVIEW",
                span_limitations="Exact canonical lines can contain adjacent-column text; finite coverage is conservative and semantic Gold requires source-page review.",
            )
    dataset = Dataset(
        id="e2-system-development",
        version="2",
        exposure="DEVELOPMENT_EXPOSED",
        license="Authored tasks; local public source references only; no raw source redistribution.",
        provenance="E2 pre-response authored Development batch2026-10-10; version2 corrects prior accepted-Turn counts after zero-paid v1 admission rejection; original PDF identities frozen.",
        sources=tuple(b.source for b in bindings),
        tasks=tuple(tasks),
        gold_status="PROVISIONAL",
        limitations=(
            "No Human or calibrated Judge labels; no formal accuracy claims.",
            "Seven sources, three publisher groups, three domains; cross-document tasks merge publisher groups, and sixty correlated families are not independent samples.",
            "Scientific multi-column evidence is exact but may include irrelevant adjacent-column glyphs.",
            "USGS Circular1139 excluded before task freeze after production parser rejected unsupported glyph mapping.",
            "Eight two-turn closed loops only; no five-to-eight-turn reliability evidence.",
            "No SealedConfirmation/Challenge opened or executed.",
        ),
    )
    return dataset, tuple(golds), resolver, groups, aspects, metadata


def benchmark_summary(dataset, metadata):
    graph = coverage_report([SimpleNamespace(dataset=dataset, gold=())])
    return dict(
        tasks=len(dataset.tasks),
        families=len({t.family_id for t in dataset.tasks}),
        sources=len(dataset.sources),
        domains=sorted({s.domain for s in dataset.sources}),
        publisher_clusters=3,
        publisher_cluster_names=["IETF", "NIST", "USGS"],
        source_connected_components=graph["source_connected_clusters"],
        independent_family_count=None,
        answerability=dict(Counter(m["answerability"] for m in metadata.values())),
        difficulty=dict(Counter(t.difficulty for t in dataset.tasks)),
        capabilities=dict(Counter(tag for t in dataset.tasks for tag in t.dimensions)),
        closed_loop_families=len(
            {t.family_id for t in dataset.tasks if metadata[t.id]["mode"] == "closed_loop"}
        ),
        pilot_task_ids=[t.id for t in dataset.tasks if metadata[t.id]["pilot"]],
        human_reviewed=0,
        gold_status="PROVISIONAL",
    )


# Generated once from independently parsed original bytes before any responses.
# These are canonical-text guards, not inferred or approved semantic labels.
CLAUSE_HASHES = {
    "appendix": "e034ecc3b396e926439dd08652b7f42268f676f37bd0f473c97e20ce4561558a",
    "authorization": "0117612421af7c1a4e0f06a2b44b9b3af89d4f860c407e96aec03e6d368a4a92",
    "cache-key": "d5d18e5a0c810a3d490dc171a2c8fa2b201246a57edcb58b848d2d9f7b9a94e6",
    "case-a": "79fec003f9e26da5ce40565c5e1448b59e8062da3093199dd1b6fdcadf084cb9",
    "case-b": "837ef563134a6e4a039edfe7a860528fcca9a32828967274574137368e558c94",
    "channels": "a327b805e31a6f6e2af2529b2191ea493961d2a2d01a7a517b670362ec08d833",
    "combine": "0543396e79aefd431c3df0bab0b24c04230bb4895b23d13257351b2b07ad2ca6",
    "counts": "7f2055c0aa91ebcddd01061fbc53ef2625b319dee1b7d5b9caff8405c79ace07",
    "directive-direction": "805f90ba665fe3e7937754690a77aedd2a18809b7634cabd033dc0294f917218",
    "ecology": "537f2505b722f046b9b196cac3f79ef1f5e91fb589ae862ce510bdc488ddbe27",
    "elastic": "a13836088cadd0bf274c23e4270061961a9e39317c2f3835a620f253cefc9e9f",
    "extension": "cb424af44a34594ea9f41071770e376b522181dae9cad7d7ce2c0b4771839ce5",
    "fort-peck": "88efa4ef63339343f7a4a57abe95f54ffe90f1d7e78708f69e2faf53b6bd64ba",
    "fractions": "e440a9498856cd142d90218e78af0d8c4da3ad32c43c9447d7fb3c7646cda86a",
    "freshness-equality": "77351f8e21dd9d7055571de244b7bf9f716e498a2764881629f76b38debfd76d",
    "freshness-order": "7e0f9ee9af8400e67a99d3000297abbc058140249b315db98e03c3f0ccacfefc",
    "fs-consumption": "08d3e4f3c751f8dbfdcf3a049da47ba5a90a3a283a7dba3855c9529ebf907680",
    "fs-drought": "5fd255daa0b87ea290a903fe04b621b6f5d4bd77f883873688f45f67951d44be",
    "fs-groundwater": "ef768304e6e0a32d0a64ace6b305421457148fa2827ed30ccaca24a061f147dc",
    "fs-pumping": "26766a6898f5ca97402ff2453c80c61942d3aa2ec8df8907e4eb4ac2eabd9feb",
    "fs-rainfall": "5484ed53c549065cf896b8da09d7666a7d57dedcb5ae372f7d3cd8c1d62ded81",
    "fs-reservoir": "bc6e86c06f6f45f18c4a80baceb28c5a5434f9ec861fd95a0c6f045f1cd2a2fc",
    "future-leap": "865461337ea8a21bed1daa2f7f7dfc19d9f7e111e8cbbebeea9ff407f0d519e3",
    "hour": "26c94bfc570dc4b733b418bdd2d75e7c44fb8ba5d0de4531879f08c0795f6eaa",
    "hybrid-cloud": "3ac1169a12e61a222b3aad012745954c7205532cfe0262b9bc846c8fc6bf1d5e",
    "iaas": "9611e5587108c0ecdf8e646af2f2ffdfbe931b538980447450e25ee5816c3f53",
    "ietf-scope": "27938d92242797dcfa3f84ed102511ce668d8ec7215bb809ae896bd6e113d86a",
    "imperatives": "0a97449837c17bac0aa899a0a6ce7eb842bcf9a95913a6921e65097b31ea3ab9",
    "incomplete": "2378198dae78496a9257e63a04accfafe9944729ec2f3e469d68d59ead20c1d6",
    "leap-year": "7439d1855807266f738bd9c106b3ed80d8649b3bb16df0de4c5b0a9549843ec3",
    "location": "3cd8efd559c3027b104cb97b0b4f874d54ec4bff0ad911f0187f20f05d6754cf",
    "may-choice": "8a39e5cc82eedcf11f99b7b5f6a2aa20e49927db5539ecb95cf43be004bfd052",
    "may-interoperate": "bbba28714914d375b3ab50c852a78209183ef17be068aa73a494811a1083dae9",
    "metering": "20e26cfd3cfc3ce786e81c6689ed6c6619ef2d84f86b0934b906471fa478c4e1",
    "must": "f998b0debfce658ec099566815f44a4100eb5be32176fd01cb338bbb58c5e118",
    "must-not": "1899b2774dc674d97ffeb4dd6ef2fcedc6bdfb41a5753e6565fcf5dbec464e79",
    "must-revalidate": "3541fee4eaf6ece5b5027fbcaea186b63f9ba43b8c38803d190e811f8c9382db",
    "must-understand": "c41feaf00a625473f7449e3de2244f0e520b78eb0f3055b0207c156657a9857a",
    "new-invalidation": "8c2e58272c60f218917fa439d363cdaffeb6018384d45aa52ac07118c85821b1",
    "new-query": "deba3ef4793507a8baa793232aa90c35b0028d9408d77ae0ec32730ac9a5f1d4",
    "new-warning": "a5fa9b6ed49b2567d68763c662a93baac025c04e6e17b2b2ccc5661c95a51410",
    "nist-author": "50a5a4d2cad3bb7e0e43bce01232f91a3ae2886859eb3a6da077632665c8f415",
    "no-store-privacy": "16bc0edc43a72e1950f26ebe9c7647ebd5684463ea4d7bcd076736ae89012296",
    "offset": "6c01cd94b5d92abb7f16fd81a870501ba2a55facea6a9f80a3cd0b1cc764a3b1",
    "old-global": "7152bfd532f755905d6fda8caaf5a1da76804974509ed3be83eccfd9cd4ba278",
    "old-invalidation": "d2f08d777d92cfdadd0518e8ac258056f2658678a13c00bd737239427bddb61f",
    "old-query-a": "e0f671d52daf1f5e8eba0dc6c66f3d2acab9bceb88ee932db6d8420a8ff89f5d",
    "old-warning": "e2683f37ea04890a3ed4a87b485286b90534ac0885b5c1bf4e453b3573185859",
    "only-cached": "76d0a3cfa9b517760d8572a6d36e2be07c7dc2e1aa6271ab41dd01339169e3b1",
    "ordering-a": "931a3c7346597b4b7da461018ee49e08f0fc7447d4e650f4f72f8f117abdbeab",
    "ordering-b": "4f1583c101aa3bae811763c833bd202331f81006c48dcf07499fbed56fc47e15",
    "overflow": "1eccd0ccf90b4c42e4e7b4fc11f7a43c99463be960cd3c8074a296b9cde18dfe",
    "paas": "84d19b9567ca17a0d1ca9b7ac4254f7a2f2254f763c6df7fadd7e8d00c125d97",
    "private-cloud": "85b66b3c85ad0044c271ef2c7a26f14e8fd640539b53ced095eebf963488155e",
    "private-qualified": "8e96b26872a8d905555574f0edb61c8cbe9211dae504b12c19175e5a9b51c928",
    "public-cloud": "3f37daa23766eedd0404686d3e3e495a48f72456a95de545ac3a869db9d9f8df",
    "purpose": "ddd2269262dacc2662a0ca9234cbefdf98181fb59d128feac49c9fc2457225cc",
    "response-no-cache": "ef2c2126de83abf47afb250720e52501157d32e4e1d756bbe9e110b18cc3b1d9",
    "response-no-store": "c06a3596aafdc8348981b9dfc98af1ac57fe7a04f2931ae939af6025f37ad870",
    "rfc-author": "3e9ca6ba60b2d2615d352da1dd69d63fdc281ce467aec95c56d0fa83a7a3e73a",
    "s-maxage": "90535098e2941aa07f6ef21329dfcb3d418e2b97c97b753ff2a4e677bb8c65d0",
    "saas": "7d85e7cccd7427a859b1a5535067ab38f8ab7385127e033e4bd72aa89a28c1db",
    "sampling-bias": "6b4cb715c8b82a165d9c7ccdaaa82046843f4b1fc8a6ffce0e2dfa40cde7b29b",
    "seconds": "ddec2ad27301a3532add903c04a87403f20f85fd9d916d46b8533e60ba30eca4",
    "security": "50fc12bed8373a8ea3bba54d9ecd9327b5e181834e60fcf692ae59bbd7465aa7",
    "sediment-change": "1fac575659833347ead88f1be5fbc704dbbe9e21db2415295f855525b9876f3f",
    "set-cookie": "261c495c793500560fd2e5af99f78a938625632db84e83bbf88239f28714ff8c",
    "should": "2c0e410bb1cb948df0b90a28ef41919eef61b4852d392b2776473e3e9194ba3a",
    "should-not": "cea402ec5bdbed3f6331fd83ec328b942677d8bf8730717403313b1269767042",
    "stale": "702ca4d3629db916c8dd8de134851db2350cf974d17809ef2d9cc7747cd70094",
    "turbidity-method": "33f6ca92725de7d9a76f3a3737541e8e12b7f9f0847fadefa3d631d88cb6e6b5",
    "two-years": "93d3ab15de3c4e85e121279e0db49a484a055695e1d266f23f62ba62335820fd",
    "unit-comparison": "5dae8f1c98347e295a4dd65d6022346613c46298a9bfb87319845037a2cbff36",
    "usgs-author": "ecb7af42e8b2814dbd316ff132fabd179ac682ea6f103f2f3040c68f359d61e3",
    "usgs-author-body": "7a75d2d0f3d0893e7ba2dc6673f665bf2aeff9b3aba56f699edc9f97e8ab3cf3",
    "vary": "063b45e2e46599f14dd898b8a4f627d66add139916a8fee844a0ed5d06db78a5",
    "velocities": "dc602055b7e4be78e6a4e481c089e4d96c7d0fac7ad347d7ad9ef3056a02e8b1",
    "years": "38ef7e56188e64681432a76e4734a2218baffeba30a3446128ce1a596bb201ea",
    "zone-history": "0c2aceb7675c81bbf73a3dccabfdd76f38930ff0826287778c3594a315041a58",
}
SOURCE_HASHES = {
    "nist800145": "7b0c1a9fdfc67218b8ba2098f448c100c27070db91736b3c87fed63bfa21d418",
    "rfc2119": "375f9ece2d3df5cf0d6c730cb41af57368b5d0c6739dd0888499477b3b8f2e77",
    "rfc2616": "cc3c00b9605ff8603ab71aab5e985b956970af7d2d8b9c3e33f54d7bb1e75f05",
    "rfc3339": "89d2542be9677124de381e083452aa407343cb0d781a0e963cb4543eb0c4d88e",
    "rfc9111": "2663227a94ec8a81892a02f5697fc15c578571cdee96407adb5c60a60236c76f",
    "usgs-c1301": "242b797eea8769dec90308815d454133f038d6de84119ec81fcd40c766572bd1",
    "usgs-fs2007-3034": "56730a636acb90c337f2b3d6df0371760d1b80bf53752a3d26454993a14d785b",
}
SOURCE_EDITIONS = {
    "nist800145": "NIST SP 800-145 (September 2011)",
    "rfc2119": "RFC 2119 (March 1997)",
    "rfc2616": "RFC 2616 (June 1999)",
    "rfc3339": "RFC 3339 (July 2002)",
    "rfc9111": "RFC 9111 (June 2022)",
    "usgs-c1301": "USGS Circular1301 (2006)",
    "usgs-fs2007-3034": "USGS Fact Sheet2007-3034 (April 2007)",
}
