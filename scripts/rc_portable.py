"""Serve original and independently extracted review roots; no service resources."""

import functools
import json
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from evaluation_e5b import Store
from rc_readiness import RUN

from citeweave.settings import ROOT


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run():
    view = sys.argv[1] if len(sys.argv) > 1 else "view-01"
    assert view in {"view-01", "view-02", "view-03"}
    results = []
    for name in (view, view + "-independent-extraction"):
        root = RUN / name
        output = RUN / (name + "-browser")
        store = Store(output)
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run(
                [
                    "node",
                    str(ROOT / "scripts/rc_portable.cjs"),
                    f"http://127.0.0.1:{server.server_port}",
                    str(output),
                ],
                cwd=ROOT,
                capture_output=True,
                timeout=180,
            )
            row = dict(
                root=name,
                exit_code=result.returncode,
                stdout=result.stdout.decode("utf8", "replace"),
                stderr=result.stderr.decode("utf8", "replace"),
            )
            store.write("process", row)
            results.append(row)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
            assert not thread.is_alive()
    Store(RUN).write(
        "portable-browser-final" + ("-" + view[-2:] if view != "view-01" else ""),
        dict(results=results, passed=all(r["exit_code"] == 0 for r in results)),
    )
    print(json.dumps(results), flush=True)
    assert all(r["exit_code"] == 0 for r in results)


if __name__ == "__main__":
    run()
