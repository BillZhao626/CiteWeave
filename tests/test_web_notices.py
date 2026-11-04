import importlib.util
import json
from pathlib import Path

import pytest


def notice_builder(tmp_path, monkeypatch):
    root = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location("web_notices", root / "scripts/web_notices.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    license_path = tmp_path / "scripts/licenses/remark-math-MIT.txt"
    license_path.parent.mkdir(parents=True)
    license_path.write_bytes((root / "scripts/licenses/remark-math-MIT.txt").read_bytes())
    (tmp_path / "apps/web/public").mkdir(parents=True)
    return module


def package(tmp_path, name, version, license_text=None):
    path = tmp_path / f"apps/web/node_modules/.pnpm/{name}@{version}/node_modules/{name}"
    path.mkdir(parents=True)
    (path / "package.json").write_text(
        json.dumps(dict(name=name, version=version, license="MIT")), encoding="utf-8"
    )
    if license_text is not None:
        (path / "license").write_text(license_text, encoding="utf-8")
    return path


def test_build_contains_missing_archive_licenses_and_keeps_installed_notices(tmp_path, monkeypatch):
    builder = notice_builder(tmp_path, monkeypatch)
    package(tmp_path, "remark-math", "6.0.0")
    package(tmp_path, "rehype-katex", "7.0.1")
    package(tmp_path, "react-markdown", "10.1.0", "Original installed license")
    builder.prepare()
    output = tmp_path / "apps/web/public/THIRD_PARTY_NOTICES.txt"
    raw = output.read_bytes()
    text = raw.decode()
    assert "Original installed license" in text
    assert text.count("Copyright (c) 2017 Junyoung Choi") == 1
    for identity, commit in builder.SUPPLEMENTAL_LICENSES.items():
        assert identity in text and commit in text
    assert "SOFTWARE." in text.splitlines()
    builder.prepare()
    assert output.read_bytes() == raw


def test_does_not_assign_release_license_to_different_package_version(tmp_path, monkeypatch):
    builder = notice_builder(tmp_path, monkeypatch)
    package(tmp_path, "remark-math", "99.0.0")
    builder.prepare()
    text = (tmp_path / "apps/web/public/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert '"texts": []' in text
    assert "Junyoung Choi" not in text


def test_modified_supplement_is_rejected_before_overwriting_distribution(tmp_path, monkeypatch):
    builder = notice_builder(tmp_path, monkeypatch)
    package(tmp_path, "remark-math", "6.0.0")
    output = tmp_path / "apps/web/public/THIRD_PARTY_NOTICES.txt"
    output.write_text("Original distribution", encoding="utf-8")
    (tmp_path / "scripts/licenses/remark-math-MIT.txt").write_text("Altered", encoding="utf-8")
    with pytest.raises(ValueError, match="supplemental_frontend_license_hash"):
        builder.prepare()
    assert output.read_text(encoding="utf-8") == "Original distribution"
