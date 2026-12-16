"""Constructed examples for semantic captions, fences and partial signatures."""

from types import SimpleNamespace as Box

import pytest

from citeweave.passage_examples import more


def extension(rows, chosen, question, *, skip=(), page_break=99):
    ids = list(range(len(rows)))
    region = dict(ids=ids, selected=set(ids) - set(skip), owner="seed")
    atoms = {
        i: Box(text=t, version_id=1, evidence={"boxes": [{"page_index": int(i >= page_break)}]})
        for i, t in enumerate(rows)
        if i not in skip
    }
    return [(x["unit"], x["ids"]) for x in more({"page": region}, atoms, set(chosen), question)]


CAPTION = [
    "A single integer or a range is accepted",
    "for the ``width`` argument.",
    ".. code-block:: python",
    "    draw(width=50)",
]
SHELL = ["```bash", "run compute", "export COUNT_TOTAL=12", "run compute --save results.csv", "```"]
DECORATOR = ["    @track(", "        flags=True,", "    )", "    def draw_table():"]


@pytest.mark.parametrize(
    "rows,chosen,query,expected",
    [
        (CAPTION, [2, 3], "How can I draw with a range?", ("argument_caption", [0, 1, 2])),
        (SHELL, [0, 1], "Which --save command?", ("fenced_commands", [0, 1, 2, 3, 4])),
        (DECORATOR, [2, 3], "How does draw_table work?", ("decorator_arguments", [0, 1, 2, 3])),
    ],
)
def test_unit_is_anchored_and_physically_unbroken(rows, chosen, query, expected):
    assert extension(rows, chosen, query) == [expected]
    assert not extension(rows, chosen, query, skip=[1])
    assert not extension(rows, chosen, query, page_break=1)
    assert not extension(rows, chosen, "independent unrelated question")
    assert not extension(rows, range(len(rows)), query)
    assert not extension(rows, [], query)


def test_caption_and_decorator_identity_and_end_of_fence():
    assert not extension([*CAPTION[:-1], "    draw(height=50)"], [2, 3], "How do I draw?")
    assert not extension(SHELL[:-1], [0, 1], "Where is results.csv?")
    assert not extension([DECORATOR[0].strip(), *DECORATOR[1:]], [2, 3], "draw_table")
    assert not extension([*DECORATOR[:2], "    def other():", *DECORATOR[2:]], [3, 4], "draw_table")


def test_table_guard_has_its_own_identity():
    from citeweave.passage_examples import qualified_rows

    rows = [
        "RUN_A     Folder for rendering (only Desktop)",
        "RUN_B     Folder for rendering (except Desktop)",
    ]
    reg = {"a": dict(ids=[0], selected={0}), "b": dict(ids=[1], selected={1})}
    atoms = {
        i: Box(text=t, version_id=1, evidence={"boxes": [{"page_index": i}]}) for i, t in enumerate(rows)
    }
    assert list(qualified_rows(reg, atoms, {0}, "Choose a rendering folder")) == [("b", 1)]
    assert list(qualified_rows(reg, atoms, set(), "Desktop render target")) == [("a", 0)]
    assert not list(qualified_rows(reg, atoms, set(), "Desktop clock"))
    atoms[1].version_id = 2
    assert not list(qualified_rows(reg, atoms, {0}, "Choose a rendering folder"))
    atoms[1].version_id = 1
    atoms[1].text = rows[1].replace("Desktop", "Legacy")
    assert not list(qualified_rows(reg, atoms, {0}, "Choose a rendering folder"))


def test_obligation_attaches_to_matching_argument_and_complete_sentence():
    rows = ["    render(scale=4)", "When changing the zoom you have to pass a", "scale argument."]
    question = "What argument does render require?"
    assert extension(rows, [0], question) == [("argument_obligation", [1, 2])]
    assert not extension(rows, [0], question, skip=[1])
    assert not extension(rows, [0], question, page_break=2)
    assert not extension(rows, [0], "What does render display?")
    assert not extension(rows, [0], "What does zoom require?")
    assert not extension(["    render(scale==4)", *rows[1:]], [0], question)
    assert not extension(["    render(count=4)", *rows[1:]], [0], question)


def test_columns_require_adjacent_matching_and_complete_row():
    rows = [
        "RATE      Number of threads",
        "ALIAS     Short name",
        "BUF       Frames for concurrent image writes",
    ]
    question = "Which variable sets concurrent image writes?"
    assert extension(rows, [0], question) == [("partial_table_row", [2])]
    assert not extension(rows, [0], question, skip=[1])
    assert not extension(rows, [0], question, page_break=2)
    assert not extension(rows, [0], "What writes frames?")
    assert not extension([rows[0].replace("  ", " "), *rows[1:]], [0], question)
    assert not extension([*rows[:-1], rows[-1] + " (only Desktop)"], [0], question)


@pytest.mark.parametrize("fault", ["", "gap", "topic", "version", "page", "unseen", "wrong_label"])
def test_operation_sentence_binds_alias_in_ranked_child(fault):
    from citeweave.passage_examples import option_context

    text = [
        "You can render frames without",
        "writing to the output.",
        "-  ``--trace``/``-t`` Print the plan without execution",
    ]
    rows = {
        i: Box(
            text=s,
            version_id=int(fault == "version" and i == 1),
            evidence={"locator_kind": "pdf_bbox", "boxes": [{"page_index": int(fault == "page" and i == 2)}]},
        )
        for i, s in enumerate(text)
    }
    anchor = "--plan" if fault == "wrong_label" else "--trace"
    atoms = {-1: Box(text=anchor)}
    repo = Box(atoms=lambda ids: {i: rows[i] for i in ids if not (fault == "unseen" and i == 2)})
    parent = Box(id=4, content_ids=[0, 1, 2], confidence="FALLBACK_PAGE", kind="page")
    children = {
        "node": {
            "parent": parent,
            "span_ids": [0, 2] if fault == "gap" else [0, 1, 2],
            "row": Box(retrieval_text="\n".join(text)),
        }
    }
    query = "What is the log level?" if fault == "topic" else "Which option can render frames?"

    def proposal():
        return option_context(repo, children, ["node"], atoms, 0, query, {-1}, {})

    if fault in {"version", "page", "unseen"}:
        with pytest.raises(ValueError, match="unverified_option_region"):
            proposal()
    elif fault:
        assert proposal() is None
    else:
        record = proposal()
        assert record["ids"] == [0, 1, 2] and record["anchor"] == "node"
        query = "What option hides the title without logging?"
        assert proposal() is None
        query = "What is the execution mode for frames?"
        assert proposal() is None
        query = "Which option turns on --trace-all for frames?"
        assert proposal() is None
        query = "Can I write output when rendering?"
        text[2] = "-  ``--trace``/``-t`` Plan actions without writing output"
        rows[2].text = text[2]
        children["node"]["row"].retrieval_text = "\n".join(text)
        assert proposal()["ids"] == [0, 1, 2]


def test_introduction_is_owned_by_the_queried_object():
    rows = [
        ".. class:: Stage()",
        "    A group of work.",
        "    .. versionadded:: 3.2",
        "    .. method:: run()",
        "        .. versionchanged:: 3.9",
    ]
    q = "In which version was flow.Stage introduced?"
    assert extension(rows, [], q) == [("introduced_api", [0, 1, 2])]
    assert not extension(rows, [], q, skip=[1])
    assert not extension(rows, [], q, page_break=1)
    assert not extension(rows, [], "How does Stage handle work?")
    assert not extension(rows, [], "In which version was run introduced?")
    assert not extension([rows[0], rows[3], "        .. versionadded:: 3.9"], [], q)
    assert not extension([rows[0], ".. versionadded:: 1.0"], [], q)
    assert not extension(rows, [0, 1, 2], q)


def test_argument_keeps_callable_owner():
    from citeweave.passage_qualifiers import aligns_parameter

    lead = "You must specify a label as well (see :ref:`tool.pack ref`)."
    call = '@tool.pack(mode, label="chosen")'
    query = "Is the label mandatory on pack?"
    assert aligns_parameter(lead, "label", query, call)
    assert not aligns_parameter(lead, "label", "Is the label required by unpack?", call)
    assert not aligns_parameter(lead, "label", query, call.replace("pack", "unpack"))
    assert not aligns_parameter(lead, "label", query, call.replace("tool.", "other."))
    assert not aligns_parameter(lead, "label", query, 'label="pack"')
    assert not aligns_parameter(lead, "label", query, 'tool.pack(label=="x")')


def test_shared_file_noun_does_not_resolve_a_platform_only_row():
    rows = ["PATH_A    Location of cache files (only Desktop)"]
    assert not extension(rows, [], "Are message files omitted on Desktop?")
    assert extension(rows, [], "Where is the Desktop cache?") == [("qualified_table_entry", [0])]


def test_separate_sentences_need_a_local_reason_to_append():
    from citeweave.passage_qualifiers import detached_supported

    group = dict(ids=[0, 1])
    atoms = {
        0: Box(text="Change the mode as needed."),
        1: Box(text="When using output a different issue arises."),
    }
    assert not detached_supported(group, "What is the output mode?", atoms, set())
    assert detached_supported(group, "When can I change the mode?", atoms, set())
    assert detached_supported(group, "What is the output mode?", atoms, {0})


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "unknown",
        "line_gap",
        "version",
        "page",
        "ambiguous",
        "reverse",
        "method",
        "preexisting",
        "omission",
    ],
)
def test_split_declaration_proves_physical_order_and_ownership(fault):
    rows = [".. class:: Tree()", "    A collection of leaves.", "    .. versionadded:: 3.6"]
    if fault == "method":
        rows[1] = "    .. method:: prune()"
    atoms = {
        i: Box(
            text=t,
            version_id=1,
            evidence={
                "boxes": [{"page_index": 0, "top": i / 10, "bottom": (i + 0.5) / 10}],
                "block_id": f"page-0-line-{10 + i}-part-0",
            },
        )
        for i, t in enumerate(rows)
    }
    a = dict(ids=[0], selected={0}, owner="left")
    b = dict(ids=[1, 2], selected={1, 2}, owner="right")
    regs = {"front": a, "end": b}
    if fault == "unknown":
        atoms[0].evidence.pop("block_id")
    if fault == "line_gap":
        atoms[0].evidence["block_id"] = "page-0-line-9-part-0"
    if fault == "version":
        atoms[0].version_id = 9
    if fault == "page":
        atoms[0].evidence["boxes"][0]["page_index"] = 1
    if fault == "ambiguous":
        regs["again"] = b
    if fault == "reverse":
        atoms[1].evidence["boxes"][0]["top"] = 0
    if fault == "omission":
        b["selected"].remove(1)
    got = list(
        more(regs, atoms, set(atoms) if fault == "preexisting" else set(), "Which version introduced Tree?")
    )
    if fault:
        assert not got
    else:
        assert len(got) == 1
        assert got[0]["anchor"] == "left" and got[0]["ids"] == [0, 1, 2]
        assert got[0]["continuation"] == dict(parent="end", anchor="right", ids=[1, 2])


@pytest.mark.parametrize(
    "fault", ["", "topic", "gap", "other_version", "page", "rank", "unrelated", "conditional", "existing"]
)
def test_limitation_needs_its_explicit_event(fault):
    from citeweave.passage_qualifiers import consequences

    texts = [
        "The first time the pool reports",
        "an error, the rest stop.",
        "No further jobs can then be started.",
    ]
    if fault == "conditional":
        texts[0] = "There is a pool that reports"
    atoms = {
        i: Box(text=t, version_id=1, evidence={"boxes": [{"page_index": 0}]}) for i, t in enumerate(texts)
    }
    if fault == "other_version":
        atoms[2].version_id = 2
    if fault == "page":
        atoms[2].evidence["boxes"][0]["page_index"] = 2
    reg = dict(
        ids=[0, 1, 2],
        selected={0, 2} if fault == "gap" else set(atoms),
        rank={} if fault == "rank" else {2: 4},
    )
    q = "Can the pool take more jobs?"
    if fault == "topic":
        q = "Can the team accept more jobs?"
    if fault == "unrelated":
        q = "Can the pool do more work?"
    assert list(consequences(reg, atoms, set(atoms) if fault == "existing" else set(), q)) == (
        [] if fault else [[0, 1, 2]]
    )


def test_condition_and_literal_guards():
    rows = ["When the program starts", "with an error,", "check the output."]
    assert extension(rows, [1, 2], "Can the program report an error?") == [("clipped_trigger", [0, 1, 2])]
    assert not extension(rows, [1], "If the program reports an error?")
    assert not extension(rows, [1, 2], "Can the program report an error?", skip=[0])
    assert not extension(rows, [1, 2], "Can the program report an error?", page_break=2)
    note = ["If the program starts with an error", "(the status is nonzero),"]
    assert extension(note, [0], "What if a program returns an error?") == [("condition_note", [0, 1])]
    assert not extension(note, [0], "What is the choice?")
    assert not extension(note, [0], "What if a program returns an error?", skip=[1])
    rows = [
        "For the image cache use the following path:",
        ".. code-block:: console",
        "    $ROOT/images/cache",
        "Another example:",
    ]
    q = "Where is the image cache?"
    assert extension(rows, [0, 1], q) == [("captioned_value", [0, 1, 2])]
    assert not extension(rows, [0, 1], q, skip=[2])
    assert not extension(rows, [0, 1], q, page_break=2)
    assert not extension(rows[:2] + ["    $ tool run", rows[-1]], [0, 1], q)
    assert not extension(rows[:3] + ["   more"], [0, 1], q)
    assert not extension(rows, [0, 1], "Why is the image cache enabled?")
