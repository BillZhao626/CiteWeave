"""Local adapter for the already pinned BGE tokenizer; no text or count approximation."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from citeweave.tokenization import TOKENIZERS

TOKENIZER_SHA256 = "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15"
IDENTITY = {**TOKENIZERS["bge"], "tokenizer_sha256": TOKENIZER_SHA256, "add_special_tokens": False}


@lru_cache(maxsize=1)
def load(path):
    from tokenizers import Tokenizer

    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != TOKENIZER_SHA256:
        raise ValueError("local_context_tokenizer_identity_mismatch")
    tokenizer = Tokenizer.from_str(data.decode("utf8"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return tokenizer


def count(texts, path):
    if path is None:
        raise ValueError("local_context_tokenizer_path_required")
    if not isinstance(texts, list) or any(not isinstance(t, str) for t in texts):
        raise ValueError("context_tokenizer_texts_invalid")
    tokenizer = load(str(Path(path).resolve()))
    return [{"bge": len(row.ids)} for row in tokenizer.encode_batch(texts, add_special_tokens=False)]
