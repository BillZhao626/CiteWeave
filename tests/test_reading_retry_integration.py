"""Same request, two connections, one real commit in between authorization checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

import pytest
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave.briefing import api


@pytest.mark.parametrize("scenario", ["replay", "other_content", "other_key"])
def test_followup_concurrent_commit_after_first_key_lookup(workspace, monkeypatch, scenario):
    ws, _, url, version, _ = workspace
    lookup = api._existing
    missed, committed = Event(), Event()
    lock = Lock()

    def pause_after_first_miss(*args, **kwargs):
        result = lookup(*args, **kwargs)
        with lock:
            first = not missed.is_set()
            if first:
                assert result is None
                missed.set()
        if first:
            assert committed.wait(30)
        return result

    with client(ws) as c:
        root = submit(c, url, dict(question="哪些条件已经确定？", version_ids=[version])).json()["reading"]
        follow = dict(
            thread_id=root["thread_id"],
            expected_head=root["id"],
            version_ids=[version],
            question="那还有哪些情况要确认？",
        )
        key = "race-" + scenario
        slow_body = dict(follow, question="要等到什么时候？") if scenario == "other_content" else follow
        slow_key = key + "-distinct" if scenario == "other_key" else key
        before = read_count(ws)
        monkeypatch.setattr(api, "_existing", pause_after_first_miss)
        with ThreadPoolExecutor(max_workers=1) as pool:
            slow = pool.submit(submit, c, url, slow_body, slow_key)
            try:
                assert missed.wait(15)
                winner = submit(c, url, follow, key)
                assert winner.status_code == 200 and read_count(ws) == before + 1
            finally:
                committed.set()
            result = slow.result(timeout=30)
        if scenario == "replay":
            assert result.status_code == 200
            assert result.json() == winner.json()
        else:
            assert result.status_code == 409
            expected = "reading_key_conflict" if scenario == "other_content" else "reading_stale_head"
            assert result.json()["error"]["code"] == expected
        assert submit(c, url, follow, key).json() == winner.json()
        assert c.get(url + "/" + winner.json()["reading"]["id"]).json() == winner.json()
        assert read_count(ws) == before + 1
