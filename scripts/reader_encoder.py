"""Low-memory ingestion adapter for the two verified reader snapshots only.

Use the installed Tokenizers and BertModel implementations. Never infer an
encoder, pooling recipe or vocabulary from an arbitrary user directory.
"""

from importlib.metadata import version

VERSIONS = {
    "numpy": "2.5.3",
    "safetensors": "0.8.0",
    "tokenizers": "0.23.2",
    "torch": "2.13.0+cpu",
    "transformers": "5.17.0",
}
REVISIONS = {
    "e5": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "bge": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
}


def check_profile(identities):
    if {k: v["revision"] for k, v in identities.items()} != REVISIONS:
        raise ValueError("compact_reader_asset_revision")
    if any(version(k) != expected for k, expected in VERSIONS.items()):
        raise ValueError("compact_reader_runtime_version")


class ReaderTokenizer:
    """XLM-R single strings and the pair overhead, without padding or truncation."""

    def __init__(self, snapshot):
        from tokenizers import Tokenizer, pre_tokenizers

        backend = Tokenizer.from_file(str(snapshot / "tokenizer.json"))
        # The older JSON embeds its own Strip/Replace chain. The pinned
        # Transformers XLM-R class uses the precompiled map and splits words
        # before applying Metaspace. Keep each model's own scores and added tokens.
        backend.normalizer = backend.normalizer[0]
        backend.pre_tokenizer = pre_tokenizers.Sequence(
            [
                pre_tokenizers.WhitespaceSplit(),
                pre_tokenizers.Metaspace(replacement="▁", prepend_scheme="always"),
            ]
        )
        backend.no_padding()
        backend.no_truncation()
        self.backend = backend

    def __call__(self, text, *, add_special_tokens=True, truncation=False, return_offsets_mapping=False):
        if truncation:
            raise ValueError("reader_truncation_forbidden")
        result = self.backend.encode(text, add_special_tokens=add_special_tokens)
        fields = {"input_ids": result.ids}
        if return_offsets_mapping:
            fields["offset_mapping"] = result.offsets
        return fields

    def num_special_tokens_to_add(self, pair=False):
        return self.backend.num_special_tokens_to_add(pair)


def _load_bert(snapshot):
    import torch
    from safetensors.torch import load_file
    from transformers import BertConfig, BertModel

    # Construct only the module graph. Bind the CPU file-backed tensors
    # directly instead of allocating a second initialized parameter set.
    config = BertConfig.from_json_file(str(snapshot / "config.json"))
    with torch.device("meta"):
        model = BertModel(config)
    weights = load_file(str(snapshot / "model.safetensors"), device="cpu")
    # This checkpoint stores position IDs. Both buffers are nonpersistent
    # in the pinned BertEmbeddings and must leave the meta device as well.
    positions = weights.pop("embeddings.position_ids")
    if not torch.equal(positions, torch.arange(config.max_position_embeddings)[None, :]):
        raise ValueError("reader_position_ids")
    model.load_state_dict(weights, strict=True, assign=True)
    model.embeddings.position_ids = positions
    model.embeddings.token_type_ids = torch.zeros_like(positions)
    if any(t.device.type != "cpu" for t in (*model.parameters(), *model.buffers())):
        raise ValueError("reader_cpu_tensor_required")
    return model.requires_grad_(False).eval()


class ReaderEncoder:
    """Reproduce the pinned passage-only E5 modules and encode batch order."""

    def __init__(self, snapshot, tokenizer):
        self.tokenizer = tokenizer
        self.model = _load_bert(snapshot)

    def _batch(self, texts):
        import torch

        rows = [self.tokenizer(t)["input_ids"] for t in texts]
        width = max(map(len, rows))
        if width > 256:
            raise ValueError("embedding_token_limit")
        pad = self.tokenizer.backend.token_to_id("<pad>")
        ids = torch.tensor([row + [pad] * (width - len(row)) for row in rows], dtype=torch.long)
        # Padding is positional. A literal special token in a document
        # remains part of the input, even when its ID equals the pad ID.
        mask = torch.arange(width)[None, :] < torch.tensor([len(row) for row in rows])[:, None]
        hidden = self.model(input_ids=ids, attention_mask=mask.long()).last_hidden_state
        count = mask.unsqueeze(-1).expand_as(hidden).to(hidden.dtype)
        pooled = (hidden * count).sum(dim=1) / count.sum(dim=1).clamp(min=1e-9)
        # modules.json has Normalize, and the gateway also normalizes the
        # encode result. Both operations affect the final float32 bytes.
        normalize = torch.nn.functional.normalize
        return normalize(normalize(pooled, dim=1), dim=1)

    def encode(self, values, *, batch_size, normalize_embeddings, show_progress_bar):
        import numpy as np
        import torch

        if not normalize_embeddings or show_progress_bar or batch_size != 8 or not 1 <= len(values) <= 20:
            raise ValueError("reader_encoding_profile")
        order = np.argsort([-len(t) for t in values])
        with torch.inference_mode():
            batches = [
                self._batch([values[i] for i in order[start : start + batch_size]])
                for start in range(0, len(values), batch_size)
            ]
            return torch.cat(batches).numpy()[np.argsort(order)]


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from citeweave.tokenization import TOKENIZERS

    try:
        check_profile(TOKENIZERS)
    except (ValueError, ModuleNotFoundError):
        raise SystemExit("Check the CPU reader lock and snapshots or omit -CompactReader.") from None
