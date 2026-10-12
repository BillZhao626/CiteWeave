"""Actual browser verification of Full/Lite and each independent extraction."""

import functools
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from rc_finalization import RUN, Store

from citeweave.settings import ROOT


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run():
    import sys

    suffix = sys.argv[1] if len(sys.argv) > 1 else ""
    assert suffix in {"", "-02"}
    results = []
    for name in (
        "review-full" + suffix,
        "review-full" + suffix + "-extracted",
        "review-lite" + suffix,
        "review-lite" + suffix + "-extracted",
    ):
        root = RUN / name
        store = Store(RUN / (name + "-browser"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            process = subprocess.run(
                [
                    "node",
                    str(ROOT / "scripts/rc_portable.cjs"),
                    f"http://127.0.0.1:{server.server_port}",
                    str(store.root),
                ],
                cwd=ROOT,
                capture_output=True,
                timeout=180,
            )
            row = dict(
                name=name,
                exit_code=process.returncode,
                stdout=process.stdout.decode("utf8", "replace"),
                stderr=process.stderr.decode("utf8", "replace"),
            )
            store.write("process", row)
            results.append(row)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
            assert not thread.is_alive()
    Store(RUN).write(
        "portable-final" + suffix, dict(results=results, passed=all(r["exit_code"] == 0 for r in results))
    )
    assert all(r["exit_code"] == 0 for r in results)
    print("FINAL_FULL_LITE_PORTABLE PASS 4", flush=True)


if __name__ == "__main__":
    run()
