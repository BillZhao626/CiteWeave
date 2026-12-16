"""A question can ask for several independent settings in distant table sections."""

from types import SimpleNamespace as Box

import pytest

from citeweave.passage_qualifiers import missing_settings


def select(question, lines, *, missing=(), chosen=(), off_page=(), unranked=()):
    ids = list(range(len(lines)))
    region = dict(
        ids=ids,
        owner="child",
        selected=set(ids) - set(missing),
        rank={e: e + 1 for e in ids if e not in unranked},
    )
    atoms = {
        i: Box(text=s, version_id=1, evidence={"boxes": [dict(page_index=int(i in off_page))]})
        for i, s in enumerate(lines)
        if i not in missing
    }
    return [x["ids"] for x in missing_settings({"p": region}, atoms, set(chosen), question)]


@pytest.mark.parametrize("omit", ["", "unknown", "tail", "page", "key", "rank", "prior", "unbalanced"])
def test_multiline_setting_must_be_atomic(omit):
    question = "Which environment variable sets the worker hostname?"
    rows = [
        " JOB_HOST     Set the hostname for the",
        "worker pool (overrides --host)",
        " JOB_TIMEOUT  Max duration",
    ]
    if omit == "key":
        rows[0] = rows[0].replace("JOB_HOST", "TASK_NAME")
    if omit == "unbalanced":
        rows[1] = rows[1][:-1]
    if omit == "unknown":
        question = "Which hostname does a worker use?"
    options = {
        "tail": dict(missing=[1]),
        "page": dict(off_page=[1]),
        "rank": dict(unranked=[0]),
        "prior": dict(chosen=[0, 1]),
    }
    assert select(question, rows, **options.get(omit, {})) == ([] if omit else [[0, 1]])


def test_same_version_number_is_not_an_argument():
    rows = [
        " TEAM_SCOPE    Region name for service v4",
        " TEAM_LABEL    Team name for service v4",
        " SERVICE_ID    Account ID for service v4",
        " SENDER_ID     Sender ID for service v4",
    ]
    q = "Which environment variables set the service v4 sender ID and region name?"
    assert select(q, rows) == [[0], [3]]
    assert select("Which variable is called TEAM_LABEL?", rows) == [[1]]
    assert not select("Which environment variable sets another ID in service v4?", rows)
