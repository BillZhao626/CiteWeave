"""Verify the same pinned PDF.js runtime as direct web builds and prepare notices."""

import subprocess

from web_notices import prepare

from citeweave.settings import ROOT

subprocess.run(["node", "pdf-assets.mjs"], cwd=ROOT / "apps/web", check=True)
prepare()
