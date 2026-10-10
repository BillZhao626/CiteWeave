"""Exact byte identities for new evaluation campaigns; old freezes remain intact.

Discovery intentionally covers all Python product/evaluation code and prompts,
not a hand-maintained list of yesterday's runtime dependencies. File additions
and removals are drift. Local credentials, runtime receipts and private audits
are never certification source inputs. Hashes are identities, not authorization.
"""

import hashlib
import json
import os
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class IdentityError(ValueError):
    """Safe classification only; never include source bytes or credential paths."""


class CertificationBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    release_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    profile: Literal[
        "CONTROLLED_PRODUCT_E0", "E1A_PROVIDER_FREE", "E1B_PROVIDER_FREE", "E2_REAL_RAG", "E3_PROVIDER_FREE"
    ] = "CONTROLLED_PRODUCT_E0"
    adapter: Literal[
        "conversation-public-api-v1",
        "source-range-review-v1",
        "real-components-v1",
        "production-runtime-e2-v1",
        "evaluation-core-provider-free-v1",
    ] = "conversation-public-api-v1"
    fixture_sha256: Sha256
    dataset_sha256: Sha256
    rubric_sha256: Sha256
    configuration_sha256: Sha256
    frontend_used: bool = False

    @model_validator(mode="after")
    def profile_adapter(self):
        expected = {
            "CONTROLLED_PRODUCT_E0": "conversation-public-api-v1",
            "E1A_PROVIDER_FREE": "source-range-review-v1",
            "E1B_PROVIDER_FREE": "real-components-v1",
            "E2_REAL_RAG": "production-runtime-e2-v1",
            "E3_PROVIDER_FREE": "evaluation-core-provider-free-v1",
        }
        if self.adapter != expected[self.profile]:
            raise ValueError("certification_profile_adapter_mismatch")
        return self


class CertificationIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["evaluation-certification-v1"] = "evaluation-certification-v1"
    binding: CertificationBinding
    files: dict[str, Sha256] = Field(min_length=1)
    identity_sha256: Sha256


_REQUIRED = (
    "src/citeweave/api.py",
    "src/citeweave/history_relevance.py",
    "src/citeweave/interpretation_response.py",
    "src/citeweave/evaluation/foundation/identity.py",
    "src/citeweave/evaluation/foundation/runner.py",
    "migrations/env.py",
    "alembic.ini",
    "pyproject.toml",
    "uv.lock",
)
_FIXED = (*_REQUIRED, "requirements-models.lock", "requirements-worker.lock")
_WEB_FIXED = (
    "apps/web/package.json",
    "apps/web/pnpm-lock.yaml",
    "apps/web/openapi.json",
    "apps/web/tsconfig.json",
    "apps/web/vite.config.ts",
)


def _allowed(name: str, frontend: bool) -> bool:
    path = PurePosixPath(name)
    if (
        not name
        or "\\" in name
        or path.is_absolute()
        or PureWindowsPath(name).drive
        or ".." in path.parts
        or ":" in name
        or any(part in {"审计私有", ".runtime", ".env"} or part.startswith(".env.") for part in path.parts)
        or path.as_posix() != name
    ):
        return False
    return (
        name in _FIXED
        or (name.startswith("src/citeweave/") and path.suffix == ".py")
        or (name.startswith("prompts/") and path.suffix == ".txt")
        or (name.startswith("migrations/") and path.suffix in {".py", ".mako"})
        or (
            name.startswith("deploy/")
            and (path.suffix in {".yml", ".yaml", ".conf"} or path.name.endswith("Dockerfile"))
        )
        or (name.startswith("contracts/") and path.suffix == ".json")
        or (name.startswith("scripts/") and path.suffix == ".py")
        or (
            frontend
            and (
                name in _WEB_FIXED
                or (name.startswith("apps/web/src/") and path.suffix in {".ts", ".tsx", ".css"})
            )
        )
    )


def _safe_file(root: Path, name: str, frontend: bool) -> Path:
    if not _allowed(name, frontend):
        raise IdentityError("certification_unsafe_path")
    file = root / name
    for value in (file, *file.parents):
        if value == root:
            break
        if value.is_symlink() or value.is_junction():
            raise IdentityError("certification_unsafe_path")
    if not file.resolve().is_relative_to(root):
        raise IdentityError("certification_unsafe_path")
    return file


def _discover(root: Path, frontend: bool) -> tuple[str, ...]:
    names = set()
    groups = ("src/citeweave", "prompts", "migrations", "deploy", "contracts", "scripts")
    if frontend:
        groups += ("apps/web/src",)
    for group in groups:
        base = root / group
        if base.is_symlink() or base.is_junction():
            raise IdentityError("certification_unsafe_path")
        for current, directories, files in os.walk(base, followlinks=False):
            for child in directories:
                directory = Path(current) / child
                if directory.is_symlink() or directory.is_junction():
                    raise IdentityError("certification_unsafe_path")
            for leaf in files:
                name = (Path(current) / leaf).relative_to(root).as_posix()
                if _allowed(name, frontend):
                    names.add(name)
    names.update(name for name in _FIXED if (root / name).exists())
    if frontend:
        names.update(name for name in _WEB_FIXED if (root / name).exists())
    if not set(_REQUIRED) <= names or not any(n.startswith("prompts/") for n in names):
        raise IdentityError("certification_source_incomplete")
    if frontend and not set(_WEB_FIXED) <= names:
        raise IdentityError("certification_source_incomplete")
    return tuple(sorted(names))


def _digest(revision: str, binding: CertificationBinding, files: dict[str, str]) -> str:
    value = {"revision": revision, "binding": binding.model_dump(mode="json"), "files": files}
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _git_head(root: Path) -> str:
    try:
        value = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise IdentityError("certification_commit_unavailable") from None
    head = value.stdout.strip()
    if value.returncode or len(head) != 40 or any(c not in "0123456789abcdef" for c in head):
        raise IdentityError("certification_commit_unavailable")
    return head


def capture_identity(root: Path, binding: CertificationBinding) -> CertificationIdentity:
    root = Path(root).resolve()
    # The byte manifest also binds uncommitted candidate edits. This commit is
    # the actual checkout HEAD, never a caller-provided release-label claim.
    # Synthetic source-tree tests without Git metadata have no release proof.
    if (root / ".git").exists() and _git_head(root) != binding.release_commit:
        raise IdentityError("certification_commit_drift")
    files = {}
    for name in _discover(root, binding.frontend_used):
        try:
            files[name] = hashlib.sha256(
                _safe_file(root, name, binding.frontend_used).read_bytes()
            ).hexdigest()
        except OSError:
            raise IdentityError("certification_source_unavailable") from None
    revision = "evaluation-certification-v1"
    return CertificationIdentity(
        binding=binding, files=files, identity_sha256=_digest(revision, binding, files)
    )


def verify_identity(root: Path, identity: CertificationIdentity) -> str:
    root = Path(root).resolve()
    for name in identity.files:
        _safe_file(root, name, identity.binding.frontend_used)
    if _digest(identity.revision, identity.binding, identity.files) != identity.identity_sha256:
        raise IdentityError("certification_manifest_drift")
    current = capture_identity(root, identity.binding)
    if current.identity_sha256 != identity.identity_sha256:
        raise IdentityError("certification_source_drift")
    return current.identity_sha256
