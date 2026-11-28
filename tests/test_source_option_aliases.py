from types import SimpleNamespace as NS
from uuid import UUID

from citeweave.source_option_aliases import bind_option_declarations, requested_short_options

VERSION = UUID(int=1)


def row(n, text):
    return NS(id=UUID(int=n), text=text)


def test_literal_aliases_extend_only_the_search_copy():
    question = "普通输入和 -R 原始输入都加 -s，各得到什么？"
    flags = requested_short_options(question)
    assert flags == ("-R", "-s")
    bound = bind_option_declarations(
        question,
        VERSION,
        flags,
        [row(2, "  * `--raw-input` / `-R`:"), row(3, "  * `--slurp` / `-s`:")],
    )
    assert bound.original_query == question
    assert bound.projected_query == question + " --raw-input --slurp"
    assert [a.evidence_id for a in bound.aliases] == [UUID(int=2), UUID(int=3)]


def test_reject_ambiguous_declarations_and_near_matches():
    question = "Compare -R with -r"
    flags = requested_short_options(question)
    first = row(2, "`--read` / `-R`:")
    lower = row(3, "`--raw` / `-r`:")
    assert bind_option_declarations(question, VERSION, flags, [first, lower])
    assert bind_option_declarations(question, VERSION, flags, [first, row(4, "use `-r` for raw")]) is None
    assert (
        bind_option_declarations(question, VERSION, flags, [first, lower, row(5, "`--reverse` / `-r`:")])
        is None
    )
    assert (
        bind_option_declarations(question, VERSION, flags, [first, lower, row(5, "`--raw` / `-r`:")]) is None
    )
    assert requested_short_options("--raw -X -X -T1") == ()
