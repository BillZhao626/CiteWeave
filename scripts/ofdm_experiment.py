"""Controlled receiver example for the local reader. No downloads or product model.

Two different interventions: replace the common-phase estimate on identical
frequency-domain samples, or enable a fine estimate before channel estimation.
All inputs are original synthetic baseband signals. See docs/RESEARCH_WORKSPACE.md.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from math import sqrt

import numpy as np

N = 64
CP = 16
SYMBOLS = 16
SEEDS = (6081, 9257)
PACKETS = 4096
SNR = (12, 18, 24)
OFFSETS = (0, 1, 5, 7)
INITIAL = 0.15
PILOTS = np.array([-21, -7, 7, 21])
ACTIVE = np.r_[np.arange(-26, 0), np.arange(1, 27)]
DATA = np.setdiff1d(ACTIVE, PILOTS)
BITS = SYMBOLS * len(DATA) * 4
_BATCH = 32


def reference_pilots(count: int) -> np.ndarray:
    """Known real pilot signs, symbol zero immediately follows the preamble."""
    state = [1] * 7
    sequence = []
    for _ in range(count):
        feedback = state[-4] ^ state[-7]
        state = [*state[1:], feedback]
        sequence.append(1 - 2 * feedback)
    return np.outer(sequence, [1, 1, 1, -1])


def _payload(rng: np.random.Generator, size: int) -> tuple[np.ndarray, np.ndarray]:
    # Adjacent levels differ by one bit: sign, inner vs outer.
    bits = rng.integers(0, 2, size=(size, SYMBOLS, len(DATA), 4), dtype=np.int8)
    levels = (2 * bits[..., ::2] - 1) * (3 - 2 * bits[..., 1::2])
    symbols = (levels[..., 0] + 1j * levels[..., 1]) / sqrt(10)
    bins = np.zeros((size, SYMBOLS, N), dtype=complex)
    bins[..., DATA] = symbols
    bins[..., PILOTS] = reference_pilots(SYMBOLS)
    useful = np.fft.ifft(bins, norm="ortho")
    return symbols, np.concatenate([useful[..., -CP:], useful], axis=-1).reshape(size, -1)


def _training() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # Illustrative periodic short field and two identical long blocks.
    # Both have mean useful-sample energy 52/64. No standard waveform file.
    short = np.exp(1j * np.pi * np.arange(16) ** 2 / 16) * sqrt(len(ACTIVE) / N)
    known = np.zeros(N)
    known[ACTIVE] = np.random.default_rng(381).choice([-1.0, 1.0], size=len(ACTIVE))
    long = np.fft.ifft(known, norm="ortho")
    return np.tile(short, 10), np.r_[long[-32:], long, long], known


def _noise(rng: np.random.Generator, shape: tuple[int, ...]) -> np.ndarray:
    return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / sqrt(2)


def rotate(x: np.ndarray, offset: float | np.ndarray, start: int = 0) -> np.ndarray:
    """Apply constant normalized frequency offset continuously along the last axis."""
    t = np.arange(x.shape[-1]) + start
    return x * np.exp(2j * np.pi / N * np.asarray(offset)[..., None] * t)


def _fft(data: np.ndarray) -> np.ndarray:
    symbols = data.reshape(len(data), SYMBOLS, N + CP)
    return np.fft.fft(symbols[..., CP:], norm="ortho")


def common_reference(bins: np.ndarray, offset: float) -> np.ndarray:
    """Undo the exact angle at each FFT midpoint. Leave attenuation and ICI in place."""
    t = np.arange(SYMBOLS) * (N + CP) + CP + (N - 1) / 2
    return bins[..., DATA] * np.exp(-2j * np.pi * offset * t / N)[:, None]


def pilot_correct(bins: np.ndarray, channel: np.ndarray) -> np.ndarray:
    """Estimate one correction per symbol from received pilots and the channel."""
    target = reference_pilots(SYMBOLS) * channel[..., None, PILOTS]
    residual = np.sum(np.conj(bins[..., PILOTS]) * target, axis=-1)
    rotation = np.exp(1j * np.angle(residual))
    return bins[..., DATA] * rotation[..., None] / channel[..., None, DATA]


def _estimate(samples: np.ndarray, lag: int) -> np.ndarray:
    z = np.sum(samples[..., :N].conj() * samples[..., lag : lag + N], axis=-1)
    return np.angle(z) * (N / (2 * np.pi * lag))


def _acquire(
    short: np.ndarray, frame: np.ndarray, known: np.ndarray
) -> Iterator[tuple[str, np.ndarray, np.ndarray]]:
    # The initial phase at the start of the long field is an unknown channel phase.
    coarse = _estimate(short, 16)
    residual = _estimate(rotate(frame[:, 32 : 32 + 2 * N], -coarse, start=32), N)
    for mode, estimate in (("coarse", coarse), ("fine", coarse + residual)):
        fixed = rotate(frame, -estimate)
        lts = fixed[:, 32 : 32 + 2 * N].reshape(len(fixed), 2, N)
        channel = np.fft.fft(lts.mean(axis=1), norm="ortho") * known
        bins = _fft(fixed[:, 32 + 2 * N :])
        yield mode, estimate, pilot_correct(bins, channel)


def _measure(y: np.ndarray, ref: np.ndarray, error: float | np.ndarray) -> np.ndarray:
    """Keep whole packets together. Columns are bit errors, SSE, energy, residual CFO."""
    mismatch = np.zeros(len(ref), dtype=np.int64)
    for v, r in ((y.real, ref.real), (y.imag, ref.imag)):
        mismatch += np.count_nonzero((v >= 0) != (r >= 0), axis=(1, 2))
        mismatch += np.count_nonzero((abs(v) < 2 / sqrt(10)) != (abs(r) < 2 / sqrt(10)), axis=(1, 2))
    sse = (abs(y - ref) ** 2).sum(axis=(1, 2))
    energy = (abs(ref) ** 2).sum(axis=(1, 2))
    return np.column_stack([mismatch, sse, energy, np.broadcast_to(error, mismatch.shape)])


@dataclass(frozen=True)
class Setting:
    experiment: str
    db: int
    percent: int
    receiver: str


def _fixed(rng: np.random.Generator, size: int) -> Iterator[tuple[Setting, np.ndarray]]:
    symbols, body = _payload(rng, size)
    noise = _noise(rng, body.shape)
    for percent in OFFSETS:
        f = percent / 100
        impaired = rotate(body, f)
        for db in SNR:
            bins = _fft(impaired + noise * 10 ** (-db / 20))
            common = common_reference(bins, f)
            pilot = pilot_correct(bins, np.ones(N))
            yield Setting("fixed", db, percent, "known"), _measure(common, symbols, f)
            yield Setting("fixed", db, percent, "pilot"), _measure(pilot, symbols, f)


def training_statistics(short: np.ndarray) -> np.ndarray:
    """The same 64 lagged pairs used for acquisition, with no access to payload bits."""
    x, y = short[:, :N], short[:, 16 : 16 + N]
    corr = np.sum(x.conj() * y, axis=1)
    left = (abs(x) ** 2).sum(axis=1)
    right = (abs(y) ** 2).sum(axis=1)
    if np.any((left == 0) | (right == 0)):
        raise ValueError("zero short-field energy")
    return np.column_stack([corr.real, corr.imag, left, right, abs(corr) ** 2 / (left * right)])


def _front_end(
    rng: np.random.Generator, size: int, observed: list[np.ndarray] | None = None
) -> Iterator[tuple[Setting, np.ndarray]]:
    symbols, body = _payload(rng, size)
    short, long, known = _training()
    preamble = np.broadcast_to(np.r_[short, long], (size, len(short) + len(long)))
    tx = np.column_stack((preamble, body))
    impaired = rotate(tx, INITIAL)
    noise = _noise(rng, impaired.shape)
    for db in SNR:
        rx = impaired + noise * 10 ** (-db / 20)
        if observed is not None and db == 18:
            observed.append(training_statistics(rx[:, : len(short)]))
        for mode, estimate, y in _acquire(rx[:, : len(short)], rx[:, len(short) :], known):
            yield Setting("sync", db, round(INITIAL * 100), mode), _measure(y, symbols, INITIAL - estimate)


def simulate(
    seed: int, packets: int = PACKETS, *, observed: list[np.ndarray] | None = None
) -> dict[Setting, np.ndarray]:
    """No per-arm resampling. The two experiments use independent random streams."""
    if not 1 <= packets <= PACKETS:
        raise ValueError("invalid packet count")
    groups: dict[Setting, list[np.ndarray]] = {}

    def sync(rng, size):
        return _front_end(rng, size, observed)

    for factory, stream in zip((_fixed, sync), np.random.SeedSequence(seed).spawn(2), strict=True):
        rng = np.random.default_rng(stream)
        for start in range(0, packets, _BATCH):
            for key, block in factory(rng, min(_BATCH, packets - start)):
                if not np.isfinite(block).all():
                    raise ArithmeticError("non-finite packet results")
                groups.setdefault(key, []).append(block)
    return {key: np.concatenate(batches) for key, batches in groups.items()}


def summary(rows: np.ndarray) -> dict[str, float | int]:
    errors = int(rows[:, 0].sum())
    bits = BITS * len(rows)
    return {
        "errors": errors,
        "bits": bits,
        "ber": errors / bits,
        "evm_percent": 100 * sqrt(rows[:, 1].sum() / rows[:, 2].sum()),
        "sse": float(rows[:, 1].sum()),
        "energy": float(rows[:, 2].sum()),
    }


def residuals(rows: np.ndarray) -> dict[str, float | int]:
    percent = abs(rows[:, 3]) * 100
    return {
        "p50_percent": float(np.median(percent)),
        "p95_percent": float(np.quantile(percent, 0.95)),
        "above_one_percent": int(np.count_nonzero(percent > 1)),
        "above_five_percent": int(np.count_nonzero(percent > 5)),
        "packets": len(rows),
    }


def paired(a: np.ndarray, b: np.ndarray) -> dict[str, float | int | None]:
    """Paired packet-mean BER difference. Withhold normal intervals for sparse changes."""
    if a.shape != b.shape or not np.array_equal(a[:, 2], b[:, 2]):
        raise ValueError("unaligned reference data")
    changes = (a[:, 0] - b[:, 0]) / BITS
    changed = np.count_nonzero(changes)
    delta = float(changes.mean())
    margin = 1.96 * float(changes.std(ddof=1)) / sqrt(len(changes)) if changed >= 30 else None
    return {
        "difference": delta,
        "lower": None if margin is None else delta - margin,
        "upper": None if margin is None else delta + margin,
        "more": int(np.count_nonzero(changes > 0)),
        "fewer": int(np.count_nonzero(changes < 0)),
        "equal": int(np.count_nonzero(changes == 0)),
    }
