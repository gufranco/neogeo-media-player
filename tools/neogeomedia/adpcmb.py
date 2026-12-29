from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

import numpy as np
import numpy.typing as npt

from neogeomedia import voicesearch

SAMPLE_MIN: Final = -32768
SAMPLE_MAX: Final = 32767

CHIP_CLOCK_HZ: Final = 8_000_000
CHIP_DIVIDER: Final = 144
CHIP_RATE_HZ: Final = Fraction(CHIP_CLOCK_HZ, CHIP_DIVIDER)
DELTA_N_UNITY: Final = 0x10000
DELTA_N_MAX: Final = 0xFFFF
BASE_RATE_HZ: Final = float(CHIP_RATE_HZ)
PAGE_BYTES: Final = 256
SILENT_BYTE: Final = 0x08
ADPCM_B_MAX_BYTES: Final = 16 << 20
NIBBLE_VALUES: Final = 16
NIBBLE_BITS: Final = 4
MAGNITUDE_MASK: Final = 0x07
SIGN_BIT: Final = 0x08
PAD_NIBBLE: Final = 0x08
DELTA_DIVISOR: Final = 8
STEP_DIVISOR: Final = 64


@dataclass(frozen=True, slots=True)
class EncodedAudio:
    payload: bytes
    sample_count: int
    delta_n: int

    @property
    def start_address(self) -> int:
        return 0

    @property
    def end_address(self) -> int:
        return (len(self.payload) - 1) >> 8


def delta_n_for(rate_hz: float) -> int:
    if not 0 < rate_hz <= BASE_RATE_HZ:
        msg = f"rate {rate_hz} must be above 0 and at most {BASE_RATE_HZ} Hz"
        raise ValueError(msg)
    return min(DELTA_N_MAX, round(rate_hz * DELTA_N_UNITY / CHIP_RATE_HZ))


def exact_rate(delta_n: int) -> Fraction:
    return CHIP_RATE_HZ * delta_n / DELTA_N_UNITY


def rate_below(rate_hz: float) -> float:
    delta_n = max(1, math.floor(rate_hz * DELTA_N_UNITY / CHIP_RATE_HZ))
    return rate_for(min(DELTA_N_MAX, delta_n))


def rate_for(delta_n: int) -> float:
    return float(exact_rate(delta_n))


def _next_step(step: int, nibble: int) -> int:
    scaled = (step * voicesearch.STEP_SCALE[nibble & MAGNITUDE_MASK]) // STEP_DIVISOR
    return min(voicesearch.STEP_MAX, max(voicesearch.STEP_MIN, scaled))


def _pack(nibbles: list[int]) -> bytes:
    padded = [*nibbles, PAD_NIBBLE] if len(nibbles) % 2 else nibbles
    payload = bytes(
        (padded[index] << NIBBLE_BITS) | padded[index + 1] for index in range(0, len(padded), 2)
    )
    remainder = len(payload) % PAGE_BYTES
    if not remainder:
        return payload
    return payload + bytes([SILENT_BYTE]) * (PAGE_BYTES - remainder)


def encode(
    samples: npt.NDArray[np.integer], *, rate_hz: float = 22050.0, restarts: Sequence[int] = ()
) -> EncodedAudio:
    if samples.ndim != 1:
        msg = f"audio must be mono, got shape {samples.shape}"
        raise ValueError(msg)
    if samples.size == 0:
        msg = "cannot encode an empty signal"
        raise ValueError(msg)
    targets = np.clip(samples.astype(np.int64), SAMPLE_MIN, SAMPLE_MAX)
    nibbles = voicesearch.nibbles(targets, restarts=restarts).tolist()
    return EncodedAudio(
        payload=_pack(nibbles), sample_count=samples.size, delta_n=delta_n_for(rate_hz)
    )


def _unpack(payload: bytes) -> list[int]:
    nibbles: list[int] = []
    for byte in payload:
        nibbles.append((byte >> NIBBLE_BITS) & (NIBBLE_VALUES - 1))
        nibbles.append(byte & (NIBBLE_VALUES - 1))
    return nibbles


def _decode_nibbles(nibbles: list[int]) -> list[int]:
    accumulator = 0
    step = voicesearch.STEP_MIN
    out: list[int] = []
    for nibble in nibbles:
        delta = (2 * (nibble & MAGNITUDE_MASK) + 1) * step // DELTA_DIVISOR
        if nibble & SIGN_BIT:
            delta = -delta
        accumulator = min(SAMPLE_MAX, max(SAMPLE_MIN, accumulator + delta))
        step = _next_step(step, nibble)
        out.append(accumulator)
    return out


def decode(payload: bytes, *, sample_count: int) -> npt.NDArray[np.int16]:
    if sample_count < 0:
        msg = f"sample_count is not negative, got {sample_count}"
        raise ValueError(msg)
    decoded = _decode_nibbles(_unpack(payload))
    return np.asarray(decoded[:sample_count], dtype=np.int16)


def build_rom(encoded: EncodedAudio, *, pad_to: int | None = None) -> bytes:
    target = len(encoded.payload) if pad_to is None else pad_to
    if target < len(encoded.payload):
        msg = f"pad_to {target} is smaller than the {len(encoded.payload)} byte payload"
        raise ValueError(msg)
    if target > ADPCM_B_MAX_BYTES:
        msg = f"ADPCM-B holds at most 16 MiB, asked for {target} bytes"
        raise ValueError(msg)
    return encoded.payload.ljust(target, bytes([SILENT_BYTE]))
