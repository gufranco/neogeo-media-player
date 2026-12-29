from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import batched, pairwise
from typing import Final

import numpy as np
import numpy.typing as npt

STEP_SCALE: Final = (57, 57, 57, 57, 77, 102, 128, 153)
STEP_BITS: Final = 6
STEP_MIN: Final = 127
STEP_MAX: Final = 24576
DELTA_BITS: Final = 3
CODES: Final = 16
CODE_BITS: Final = 4
PATHS: Final = 32
RANK_BITS: Final = 9
SETTLE_SAMPLES: Final = 32
REST_SAMPLES: Final = 6
SAFE_PEAK: Final = 32_700
REFUSED: Final = 1 << 42
UNBOUNDED: Final = STEP_MAX
PIECES_AT_ONCE: Final = 32

Whole = npt.NDArray[np.int64]
Picks = npt.NDArray[np.uint16]

_REACH: Final[Whole] = np.tile(2 * np.arange(CODES // 2) + 1, 2)
_SIGN: Final[Whole] = np.repeat(np.array([1, -1]), CODES // 2)
_SCALE: Final[Whole] = np.tile(np.array(STEP_SCALE), 2)


@dataclass(frozen=True, slots=True)
class Batch:
    order: Whole
    lengths: Whole
    wanted: Whole
    ceiling: Whole


@dataclass(frozen=True, slots=True)
class Beam:
    level: Whole
    step: Whole
    cost: Whole


def nibbles(samples: npt.NDArray[np.integer], *, restarts: Sequence[int]) -> npt.NDArray[np.uint8]:
    edges = [0, *restarts, samples.size]
    if any(after <= before for before, after in pairwise(edges)):
        msg = f"restarts must rise inside the {samples.size} samples, got {list(restarts)}"
        raise ValueError(msg)
    pieces = [samples[before:after].astype(np.int64) for before, after in pairwise(edges)]
    return np.concatenate(list(_encoded(pieces)))


def _encoded(pieces: list[Whole]) -> Iterator[npt.NDArray[np.uint8]]:
    offset = 0
    left = len(pieces)
    for group in batched(pieces, PIECES_AT_ONCE, strict=False):
        left -= len(group)
        batch = _batch(group, ends=not left)
        beam, history = _walk(batch)
        chosen, offset = _landings(batch, beam, offset)
        yield from _traced(batch, history, chosen)


def step_ceilings() -> list[int]:
    ceilings = [STEP_MIN]
    while ceilings[-1] < STEP_MAX:
        ceilings.append((((ceilings[-1] + 1) << STEP_BITS) - 1) // STEP_SCALE[0])
    return ceilings


def _batch(pieces: Sequence[Whole], *, ends: bool) -> Batch:
    sizes = np.array([piece.size for piece in pieces])
    order = np.argsort(-sizes, kind="stable")
    wanted = np.zeros((sizes.size, sizes.max()), dtype=np.int64)
    ceiling = np.full(wanted.shape, UNBOUNDED, dtype=np.int64)
    closing = np.array(step_ceilings()[::-1])
    for row, index in enumerate(order):
        size = sizes[index]
        wanted[row, :size] = pieces[index]
        if ends and index == sizes.size - 1:
            continue
        settle = min(SETTLE_SAMPLES, size)
        fade = np.maximum(np.arange(settle, 0, -1) - REST_SAMPLES, 0)
        wanted[row, size - settle : size] = wanted[row, size - settle : size] * fade // settle
        quiet = min(closing.size, size)
        ceiling[row, size - quiet : size] = closing[-quiet:]
    return Batch(order=order, lengths=sizes[order], wanted=wanted, ceiling=ceiling)


def _walk(batch: Batch) -> tuple[Beam, Picks]:
    rows, samples = batch.wanted.shape
    beam = Beam(
        level=np.zeros((rows, PATHS), dtype=np.int64),
        step=np.full((rows, PATHS), STEP_MIN, dtype=np.int64),
        cost=np.where(np.arange(PATHS) == 0, 0, REFUSED) * np.ones((rows, 1), dtype=np.int64),
    )
    history = np.zeros((samples, rows, PATHS), dtype=np.uint16)
    for at in range(samples):
        live = int(np.count_nonzero(batch.lengths > at))
        history[at, :live] = _advance(
            beam, live, batch.wanted[:live, at, None, None], batch.ceiling[:live, at, None, None]
        )
    return beam, history


def _advance(beam: Beam, live: int, wanted: Whole, ceiling: Whole) -> Whole:
    step = beam.step[:live, :, None]
    level = beam.level[:live, :, None] + _SIGN * (_REACH * step >> DELTA_BITS)
    after = np.clip(step * _SCALE >> STEP_BITS, STEP_MIN, STEP_MAX)
    refused = (np.abs(level) > SAFE_PEAK) | (after > ceiling)
    cost = beam.cost[:live, :, None] + (level - wanted) ** 2 + refused * REFUSED
    ranked = (cost.reshape(live, -1) << RANK_BITS) | np.arange(PATHS * CODES)
    best = np.sort(np.partition(ranked, PATHS - 1, axis=1)[:, :PATHS], axis=1)
    picked: Whole = best & (PATHS * CODES - 1)
    kept = best >> RANK_BITS
    beam.level[:live] = np.take_along_axis(level.reshape(live, -1), picked, axis=1)
    beam.step[:live] = np.take_along_axis(after.reshape(live, -1), picked, axis=1)
    beam.cost[:live] = kept - kept[:, :1]
    return picked


def _landings(batch: Batch, beam: Beam, offset: int) -> tuple[Whole, int]:
    chosen = np.zeros(batch.order.size, dtype=np.int64)
    for row in np.argsort(batch.order, kind="stable"):
        allowed = np.flatnonzero(beam.cost[row] < REFUSED)
        away = np.abs(beam.level[row, allowed] + offset)
        settled = batch.ceiling[row, batch.lengths[row] - 1] < UNBOUNDED
        chosen[row] = allowed[np.argmin(away)] if settled else 0
        offset += int(beam.level[row, chosen[row]])
    return chosen, offset


def _traced(batch: Batch, history: Picks, chosen: Whole) -> Iterator[npt.NDArray[np.uint8]]:
    path = chosen.copy()
    codes = np.zeros(batch.wanted.shape, dtype=np.uint8)
    for at in range(history.shape[0] - 1, -1, -1):
        live = int(np.count_nonzero(batch.lengths > at))
        picked = history[at, np.arange(live), path[:live]]
        codes[:live, at] = picked & (CODES - 1)
        path[:live] = picked >> CODE_BITS
    for row in np.argsort(batch.order, kind="stable"):
        yield codes[row, : batch.lengths[row]]
