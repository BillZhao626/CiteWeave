"""Pinned assets for the local reader. No ranking weights or provider access.

The normal gateway keeps its existing full manifest. Reader mode reuses the
same Hugging Face snapshots and verifies a smaller set on every cold start.
"""

import argparse
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = ROOT / ".cache" / "huggingface" / "hub"

# File inventory checked against the exact repository revisions in TOKENIZERS.
# Keep even small metadata and pooling files in the verification boundary.
FILES = {
    "intfloat/multilingual-e5-small": {
        "config.json": (655, "69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959"),
        "model.safetensors": (470641600, "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477"),
        "modules.json": (387, "c6e29747481e8b5dd2b58401966aeac910de39092f90cda9a704b1545f902b04"),
        "sentencepiece.bpe.model": (
            5069051,
            "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
        ),
        "sentence_bert_config.json": (57, "948201d8329907aae938fa62f9ceeed53f5694dacc2b87b9f3b78b37ee986529"),
        "special_tokens_map.json": (167, "d05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7"),
        "tokenizer.json": (17082730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
        "tokenizer_config.json": (443, "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b"),
        "1_Pooling/config.json": (200, "987f7a67a38fa564c849bb5d277c52ab9088a84368fc0be31a354125aebb12a0"),
    },
    "BAAI/bge-reranker-v2-m3": {
        "config.json": (795, "13dcd6c31d9fec9d1d8e158702072f62d7fa7d312a64b9fe057bec9a08cfe41a"),
        "sentencepiece.bpe.model": (
            5069051,
            "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
        ),
        "special_tokens_map.json": (964, "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835"),
        "tokenizer.json": (17098273, "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15"),
        "tokenizer_config.json": (1173, "7e4c1cc848840aeccdd763458c18dd525eb0f795c992e00ebe9c28554e7db2d4"),
    },
}


def missing_files(path, expected):
    missing = []
    for name, (size, digest) in expected.items():
        f = path / name
        if not f.is_file():
            missing.append(name)
            continue
        with f.open("rb") as data:
            if f.stat().st_size != size or hashlib.file_digest(data, "sha256").hexdigest() != digest:
                raise ValueError("reader_asset_hash_mismatch")
    return missing


def resolve_snapshot(repo, revision, expected, get_snapshot, cache, *, download=False):
    params = dict(repo_id=repo, revision=revision, cache_dir=cache, token=False, max_workers=1)
    try:
        path = Path(get_snapshot(**params, local_files_only=True, allow_patterns=list(expected)))
    except FileNotFoundError:
        missing = list(expected)
    else:
        missing = missing_files(path, expected)
        if not missing:
            return path
    if not download:
        raise FileNotFoundError("reader_local_assets_missing")
    path = Path(get_snapshot(**params, local_files_only=False, allow_patterns=missing))
    if missing_files(path, expected):
        raise FileNotFoundError("reader_assets_incomplete")
    return path


def inventory(cache):
    """Read only conventional Hub snapshots. Also works before installing any ML packages."""
    from citeweave.tokenization import TOKENIZERS

    result = {"required_bytes": 0, "missing_bytes": 0, "required_files": 0, "missing_files": 0}
    for entry in TOKENIZERS.values():
        repo = entry["model"]
        folder = cache / ("models--" + repo.replace("/", "--")) / "snapshots" / entry["revision"]
        expected = FILES[repo]
        missing = missing_files(folder, expected)
        result["required_bytes"] += sum(size for size, _ in expected.values())
        result["required_files"] += len(expected)
        result["missing_bytes"] += sum(expected[item][0] for item in missing)
        result["missing_files"] += len(missing)
    return result


def resolve_assets(cache=HUB, *, download=False):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    from citeweave.tokenization import TOKENIZERS

    def get(**params):
        try:
            return snapshot_download(**params)
        except LocalEntryNotFoundError as exc:
            if not params["local_files_only"]:
                raise
            raise FileNotFoundError("no_cached_snapshot") from exc

    return {
        name: resolve_snapshot(
            info["model"], info["revision"], FILES[info["model"]], get, cache, download=download
        )
        for name, info in TOKENIZERS.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="Verify cached bytes without installing files")
    mode.add_argument(
        "--download", action="store_true", help="Fetch missing public assets at fixed revisions"
    )
    parser.add_argument("--cache-dir", type=Path, default=HUB, help="Local Hugging Face hub cache")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.update(
        HF_HOME=str(args.cache_dir.parent),
        HF_HUB_DISABLE_XET="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DOWNLOAD_TIMEOUT="120",
    )
    if not args.download:
        os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        if args.plan:
            import json

            print(json.dumps(inventory(args.cache_dir), sort_keys=True))
            return
        resolve_assets(args.cache_dir, download=args.download)
    except Exception as exc:
        # Download errors may include a signed request URL. Do not log it.
        code = (
            str(exc)
            if isinstance(exc, (FileNotFoundError, ValueError))
            and str(exc)
            in {"reader_asset_hash_mismatch", "reader_local_assets_missing", "reader_assets_incomplete"}
            else type(exc).__name__
        )
        raise SystemExit(
            f"Reader asset check failed ({code}). Verify the cache and pinned revisions."
        ) from None
    size = sum(pair[0] for assets in FILES.values() for pair in assets.values())
    print(f"Reader assets verified ({size} bytes). Local E5 and two tokenizers. Ranking disabled.")


if __name__ == "__main__":
    main()
