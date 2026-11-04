"""Explicit local aliases; exact files/process/expiry remain manifest-bound."""

from typing import Literal

FOUR_B = "cw-local-qwen3-4b-q4km"
EIGHT_B = "cw-local-qwen3-8b-q4km"
FOURTEEN_B = "cw-local-qwen3-14b-q4km"
LocalModelName = Literal["cw-local-qwen3-4b-q4km", "cw-local-qwen3-8b-q4km", "cw-local-qwen3-14b-q4km"]
LOCAL_MODELS = frozenset({FOUR_B, EIGHT_B, FOURTEEN_B})
MODEL_LABELS = {
    FOUR_B: "本地 Qwen3 4B Instruct 2507 · Q4_K_M",
    EIGHT_B: "本地 Qwen3 8B · Q4_K_M",
    FOURTEEN_B: "本地 Qwen3 14B · Q4_K_M",
}
