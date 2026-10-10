# Benchmark source notices

The source PDFs are not included. Benchmark annotations and evaluation reports contain attributed excerpts and commentary; they are not modified RFC editions. The original CiteWeave MIT license does not relicense those excerpts.

- Scott Bradner (1997), Key words for use in RFCs to Indicate Requirement Levels, RFC 2119, DOI: https://doi.org/10.17487/RFC2119 . Publisher usage: https://www.rfc-editor.org/series/rfc-use/ ; IETF Trust legal provisions: https://trustee.ietf.org/documents/trust-legal-provisions/tlp-5/ . The frozen three-page PDF does not embed a copyright paragraph; publisher terms still apply.
- Graham Klyne and Chris Newman (2002), Date and Time on the Internet: Timestamps, RFC 3339, DOI: https://doi.org/10.17487/RFC3339 . The copyright/permission statement embedded in the frozen PDF is reproduced below for the quoted extracts and commentary.
- Peter Mell and Timothy Grance (2011), The NIST Definition of Cloud Computing, NIST Special Publication 800-145, National Institute of Standards and Technology, Gaithersburg, MD, https://doi.org/10.6028/NIST.SP.800-145 (accessed 2026-09-17). Republished courtesy of the National Institute of Standards and Technology. The technical-series publication policy grants worldwide reprint and derivative-work rights for NIST-authored works: https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications . No NIST endorsement is implied.

Original source URLs and byte hashes are frozen in `evals/public-standards-v1.json`. Download using `scripts/fetch_eval_corpus.py`; a byte mismatch fails closed. Excerpts preserve physical-page and span attribution. Questions, translations/paraphrases and assessments are CiteWeave commentary, not official standards text. RFC printed page numbers may differ from PDF physical indices.

## E1-B local Development source candidate

Dale W. Blevins (2006), *The response of suspended sediment, turbidity, and velocity
to historical alterations of the Missouri River*, U.S. Geological Survey
Circular1301, prepared in cooperation with the U.S. Environmental Protection Agency.
[Official reference PDF](https://pubs.usgs.gov/circ/2006/1301/pdf/circ_1301.pdf),
SHA256242b797eea8769dec90308815d454133f038d6de84119ec81fcd40c766572bd1.
The report's physical page4 states its public-domain status and exceptions for
copyrighted material. [USGS policy](https://www.usgs.gov/faqs/are-usgs-reportspublications-copyrighted)
likewise requires attribution and asset-level exception checking. E1-B uses
author/title and construction-timeline text as local provisional proposals.
Maps, photographs and external quoted material are not adopted as Gold or
redistributed. Raw PDF, full extraction, rendered inspection and all new benchmark
packets stay ignored. This entry does not relicense third-party content, establish
Human Gold, or broaden the publication allowlist. Parser success alone does not
prove scientific-table/column/figure reading correctness.

## E2 local Development sources

E2 reuses the four exposed E1-B originals and the existing exposed RFC2616 PDF,
and adds the following original public PDFs. Exact bytes, immutable source
versions and rights tags are retained in the ignored E2 source manifest. Raw
PDFs, full extracts, page renders, Provider content and review packets remain
excluded from publication. Authored questions and paraphrases are commentary;
the original CiteWeave MIT license does not relicense source material.

- R. Fielding, J. Gettys, J. Mogul, H. Frystyk, L. Masinter, P. Leach and
  T. Berners-Lee (June1999), *Hypertext Transfer Protocol -- HTTP/1.1*,
  [RFC2616](https://www.rfc-editor.org/info/rfc2616),
  [DOI](https://doi.org/10.17487/RFC2616).
  SHA256 `cc3c00b9605ff8603ab71aab5e985b956970af7d2d8b9c3e33f54d7bb1e75f05`.
  Copyright1999 The Internet Society. The original document's copyright and
  permission notices are preserved. It is a historical edition used for explicit
  version comparison, not a statement of current HTTP requirements.
- R. Fielding, M. Nottingham and J. Reschke, editors (June2022), *HTTP Caching*,
  [RFC9111](https://www.rfc-editor.org/info/rfc9111),
  [DOI](https://doi.org/10.17487/RFC9111),
  [official PDF](https://www.rfc-editor.org/rfc/rfc9111.pdf).
  SHA256 `2663227a94ec8a81892a02f5697fc15c578571cdee96407adb5c60a60236c76f`.
  Copyright2022 IETF Trust and the identified authors; subject to BCP78 and
  the applicable [IETF Trust provisions](https://trustee.ietf.org/documents/trust-legal-provisions/).
  Both RFCs are used under their original notices and the
  [RFC Editor use policy](https://www.rfc-editor.org/series/rfc-use/).
  The original editions are preserved without modification. No extracted Code
  Components are adopted into the implementation.
- Mark N. Landers and Jaime A. Painter (April2007), *How Much Water Is in the
  Apalachicola, Chattahoochee, and Flint Rivers, and How Much Is Used?*,
  U.S. Geological Survey [Fact Sheet2007-3034](https://pubs.usgs.gov/fs/2007/3034/),
  [official PDF](https://pubs.usgs.gov/fs/2007/3034/pdf/fs2007-3034.pdf).
  SHA256 `56730a636acb90c337f2b3d6df0371760d1b80bf53752a3d26454993a14d785b`.
  The [USGS publication policy](https://www.usgs.gov/faqs/are-usgs-reportspublications-copyrighted)
  permits USGS-authored information with credit and retains exceptions for
  third-party material. Only explicit authored prose supports provisional Gold;
  maps, photographs and graphics are not redistributed or adopted as visual
  evidence. Source-page review remains necessary for multi-column glyph lines.

Thomas C. Winter, Judson W. Harvey, O. Lehn Franke and William M. Alley (1998),
*Ground Water and Surface Water: A Single Resource*, USGS
[Circular1139](https://pubs.usgs.gov/circ/circ1139/), was also acquired from the
official publisher under the same USGS rights boundary. Its original PDF is
retained only in the ignored acquisition register, SHA256
`36fd3c29a74a6783eff0bb54e3df6cd948ec03254f969352daad46a07262ecf5`.
The unchanged production parser rejected it with
`unsupported_glyph_to_codepoint_mapping` before task freeze. It contributes
zero READY documents and zero scored turns; acquisition and parser exclusion
remain visible in the E2 report. No third-party artwork from this candidate is
adopted or redistributed.

## RFC 3339 embedded notice (verbatim)

```text
   Copyright (C) The Internet Society (2002).  All Rights Reserved.

   This document and translations of it may be copied and furnished to
   others, and derivative works that comment on or otherwise explain it
   or assist in its implementation may be prepared, copied, published
   and distributed, in whole or in part, without restriction of any
   kind, provided that the above copyright notice and this paragraph are
   included on all such copies and derivative works.  However, this
   document itself may not be modified in any way, such as by removing
   the copyright notice or references to the Internet Society or other
   Internet organizations, except as needed for the purpose of
   developing Internet standards in which case the procedures for
   copyrights defined in the Internet Standards process must be
   followed, or as required to translate it into languages other than
   English.

   The limited permissions granted above are perpetual and will not be
   revoked by the Internet Society or its successors or assigns.

   This document and the information contained herein is provided on an
   "AS IS" basis and THE INTERNET SOCIETY AND THE INTERNET ENGINEERING
   TASK FORCE DISCLAIMS ALL WARRANTIES, EXPRESS OR IMPLIED, INCLUDING
   BUT NOT LIMITED TO ANY WARRANTY THAT THE USE OF THE INFORMATION
   HEREIN WILL NOT INFRINGE ANY RIGHTS OR ANY IMPLIED WARRANTIES OF
   MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
```
