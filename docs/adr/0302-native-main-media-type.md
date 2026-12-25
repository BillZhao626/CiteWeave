# 0302. Resolve the main Office part through the package manifest

A locally authored spreadsheet could be opened and read by its producer. Upload rejected it before creating a job. The workbook in the root relationship used the XML extension default and had no per-part declaration.

[CiteWeave's package reader](../../src/citeweave/office_parsing.py) now resolves the exact stored part name from the existing internal relationship. It matches content-type declarations using ASCII case folding. A matching per-part override takes priority over the extension default. Ambiguous mappings, missing main parts, macros, external main relationships and incorrect main media types fail closed. The upload check and the worker use the same resolver. See [ECMA-376, Part 2](https://ecma-international.org/publications-and-standards/standards/ecma-376/) and the [OPC content types algorithm](https://cdn.ooxml.dev/ecma-376/part2.pdf#page=37).

Guessing from the upload filename or rewriting the ZIP would discard the underlying evidence of type or file identity. We retain original bytes, part hashes, parser limits, relationship rules and offsets. No change to recognized text, offsets or publication contracts for already accepted, unambiguous files. A malformed archive with conflicting declarations can now be rejected on a fresh read. No data migration or background reindex. Previously rejected uploads have no committed version and can be submitted once the reader is upgraded.

Exercise with `pytest tests/test_office_parsing.py`, including both formats, override priority, conflicting declarations and macro content types.
