# Representative corpus audit — 2026-10-15

Status: **TECHNICAL_DEVELOPMENT_CANDIDATES_PREPARED / HUMAN_GOLD_PENDING**.
This is a focused corpus alignment, not a new semantic audit of the 182 prior views.

| Inventory | Prior v4 | Aligned v5 |
| --- | ---: | ---: |
| Review views | 182 | 215 |
| Real-document views | 130 | 163 |
| Synthetic mechanism views | 52 | 52 |
| Development views | 38 | 71 |
| Development real-document views | 10 (26.32%) | 43 (60.56%) |
| Real source material/parser records | 11 | 19 |
| Unique real raw PDF SHAs | 11 | 14 |
| Original synthetic materials | 10 | 10 |

Five of the eight primary PDFs were already exposed in another parser binding; three
QUIC RFCs are new source documents. Nineteen material records do not mean nineteen unique
documents. The new **primary** development denominator is 33/33 real-document cases, on eight
fixed official PDFs (766 physical pages). The other ten real Development cases retain their
historical exposed-regression role. Splits and report roles are separate dimensions.

## Official-source admission and limits

| Fixed source | Admission / capability |
| --- | --- |
| RFC 9000 (May 2021), 151 pages | QUIC v1 streams, cancellation, flow control, migration, address validation |
| RFC 9001 (May 2021), 52 pages | TLS integration, 0-RTT replay limits, authentication and key lifetime |
| RFC 9002 (May 2021), 42 pages | RTT samples, PTO formula/backoff/probes, persistent congestion |
| RFC 9110 (June 2022), 194 pages | Method/content semantics and idempotency |
| RFC 9111 (June 2022), 35 pages | Authorization, shared cache, freshness and qualified exceptions |
| RFC 9114 (June 2022), 57 pages | HTTP/3 shutdown, CONNECT, control streams, SETTINGS, push |
| MQTT 5.0 OASIS Standard (7 March 2019), 137 pages | Receive quota, expiry, QoS2 versus business effects |
| ETSI TS 138 212 V18.5.0 (2025-01), Release 18 | Official browser availability confirmed; local download ReadTimeout; no written evidence-reproduction permission supplied |
| ETSI TS 138 214 V18.5.0 (2025-01), Release 18 | Same separate acquisition/rights blockers; no fabricated extraction |
| ITU-R M.2160-0 (11/2023) | Official 21-page PDF downloaded for consultation; copyright requires written permission, excluded from evidence export |

The ETSI documents are **5G NR**, not formal 6G coding/data procedures. M.2160 is an
IMT-2030 framework. The admitted corpus therefore has a material **NR channel-coding and
wireless physical-layer coverage gap**. Protocol evidence cannot stand in for those domains.
The batch continues with licensed public protocols rather than pretending that access grants
redistribution rights. No former-employer/lab material was accessed.

Official references: [ETSI 38.212](https://www.etsi.org/deliver/etsi_ts/138200_138299/138212/18.05.00_60/ts_138212v180500p.pdf),
[ETSI 38.214](https://www.etsi.org/deliver/etsi_ts/138200_138299/138214/18.05.00_60/ts_138214v180500p.pdf),
[ETSI copyright policy](https://www.etsi.org/resources/intellectual-property-rights/),
[ITU-R M.2160](https://www.itu.int/rec/R-REC-M.2160-0-202311-I/en),
[ITU copyright](https://www.itu.int/en/Pages/copyright.aspx),
[IETF Trust provisions](https://trustee.ietf.org/documents/trust-legal-provisions/tlp-5/),
[MQTT official standard](https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.pdf).
OASIS and IETF attribution/permission notices remain in the complete extracted source texts;
see [third-party notices](PRIMARY_DOMAIN_THIRD_PARTY_NOTICES.md). Raw PDFs are Git-ignored and
excluded from the review ZIP. Restricted ETSI/ITU text is not exported at all.

## Candidate quality and difficulty inventory

The 33 candidates comprise 25 semantic, 4 fixed-prefix conversation and 4 read-only Agent
tasks. Thirty-one are answerable; two have supported subanswers but insufficient evidence
for the requested deployment/transaction claim. Negative condition applications and explicit
normative exceptions are included. They are original Chinese technical questions, not synonym
variants. All are AI_DRAFT / AI_SOURCE_CHECKED / HUMAN_PENDING, with real execution NOT_RUN.

Twelve cases require applying/comparing cross-document rules or state dependencies. Twenty
apply within-document conditions; one checks versioned source identities without being promoted
to complex reasoning merely because it names two sources. The prior sidecar capability counts
remain available; prior independent multi-document fact extraction is not rebranded as reasoning.
For example, GOAWAY thresholds change which POST can be retried; TLS keys do not establish
handshake confirmation; PTO probes do not bypass anti-amplification; MQTT message expiry is
independent of session expiry. These require the actual conditions, not fact concatenation.

PDF difficulty is retained: 151/194-page specifications, multi-page MQTT tables, TCP sequence
diagrams, MSS and PTO formulas, superscripts, cross-page clauses and old/new RFC references.
Six representative physical pages were rendered and visually inspected (QUIC stream types,
PTO/persistent congestion, TCP simultaneous open/MSS, MQTT flow-control boundary).

The initial pypdf extraction moved bold MUST/MUST NOT words to page tails. That failed extraction
is retained; new bindings use pdfplumber coordinate order. A layout-mode trial also produced
bad spacing and was not admitted. ToUnicode warnings remain a stated parser limitation, not
a quality pass. Complete page ranges are currently used as exact evidence spans: they preserve
qualifiers but are broader than minimal clauses. Retrieval metrics must declare this page-range
granularity and union coverage; no token-minimal Gold or formula/table parsing certification is claimed.
Product ingestion/indexing and real context consumption remain unexecuted.

The fixed request, source hashes, per-case support groups, alternatives, refusal boundaries,
policy contracts and pre-review opinions are in the new ignored dataset/review. No new
independent Test was created by splitting these exposed candidates. Stop expansion here and
proceed to actual review of an execution subset; lack of NR permission does not require enlarging
this batch before protocol-domain Development evaluation.
