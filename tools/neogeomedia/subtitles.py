from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import lettering
from fmvcore import subtitles as srt

from neogeomedia import fixtiles

RASTER_CELLS: Final = 40
MARGIN_CELLS: Final = 1
COLUMNS: Final = RASTER_CELLS - 2 * MARGIN_CELLS
MAX_LINES: Final = 2
LINE_ROWS: Final = 2
INK_TOPS: Final = (7, 1)
LINE_BYTES: Final = 8
RECORD_BYTES: Final = 8 + MAX_LINES * LINE_BYTES
MOST_TILES: Final = fixtiles.MAX_TILE_INDEX - len(fixtiles.GLYPH_ORDER)

Strip = npt.NDArray[np.uint8]
Drawer = Callable[[str, int], Strip]


@dataclass(frozen=True, slots=True)
class Subtitles:
    blob: bytes
    tiles: bytes
    count: int
    split: int


NONE: Final = Subtitles(blob=b"", tiles=b"", count=0, split=0)


def _outlined(text: str, ink_top: int) -> Strip:
    ink = lettering.line(text)
    side = MARGIN_CELLS * fixtiles.TILE_PX
    height = LINE_ROWS * fixtiles.TILE_PX
    below = height - ink_top - ink.shape[0]
    placed = np.pad(ink, ((ink_top, below), (side, side)))
    drawn = np.zeros(placed.shape, dtype=np.uint8)
    drawn[placed] = fixtiles.INK
    drawn[lettering.edge(placed)] = fixtiles.OUTLINE
    return drawn


def whole_line(text: str, ink_top: int) -> Strip:
    return _outlined(text, ink_top)


def letter_by_letter(text: str, ink_top: int) -> Strip:
    side = MARGIN_CELLS * fixtiles.TILE_PX
    blank = np.zeros((LINE_ROWS * fixtiles.TILE_PX, side), dtype=np.uint8)
    letters = [_outlined(letter, ink_top)[:, side:-side] for letter in text]
    return np.hstack([blank, *letters, blank])


def _cells(strip: Strip) -> list[bytes]:
    size = fixtiles.TILE_PX
    rows = strip.reshape(LINE_ROWS, size, -1, size).transpose(0, 2, 1, 3)
    return [fixtiles.pack_tile(cell.tolist()) for row in rows for cell in row]


def _lines(cue: srt.Cue) -> tuple[str, ...]:
    return ("",) * (MAX_LINES - len(cue.lines)) + tuple(cue.lines)


def _drawn(cues: Sequence[srt.Cue], draw: Drawer) -> dict[tuple[str, int], list[bytes]]:
    wanted = {
        (text, top) for cue in cues for text, top in zip(_lines(cue), INK_TOPS, strict=True) if text
    }
    return {(text, top): _cells(draw(text, top)) for text, top in sorted(wanted)}


def _numbered(strips: dict[tuple[str, int], list[bytes]]) -> dict[bytes, int]:
    empty = bytes(fixtiles.TILE_BYTES)
    seen = dict.fromkeys(cell for cells in strips.values() for cell in cells if cell != empty)
    first = len(fixtiles.GLYPH_ORDER)
    return {empty: fixtiles.GLYPHS["blank"], **{cell: first + at for at, cell in enumerate(seen)}}


def _fitted(cues: Sequence[srt.Cue]) -> tuple[dict[tuple[str, int], list[bytes]], dict[bytes, int]]:
    strips = _drawn(cues, whole_line)
    numbers = _numbered(strips)
    if len(numbers) - 1 <= MOST_TILES:
        return strips, numbers
    strips = _drawn(cues, letter_by_letter)
    return strips, _numbered(strips)


def frame_span(cue: srt.Cue, *, fps: float) -> tuple[int, int]:
    return round(cue.start * fps), round(cue.end * fps)


def _line_record(cells: int, offset: int) -> bytes:
    return struct.pack(">HHI", (RASTER_CELLS - cells) // 2, cells, offset)


def draw(cues: list[srt.Cue], *, fps: float) -> Subtitles:
    paged = srt.paged(srt.trimmed(cues), columns=COLUMNS, max_lines=MAX_LINES)
    strips, numbers = _fitted(paged.cues)
    pool = len(paged.cues) * RECORD_BYTES
    offsets: dict[tuple[str, int], int] = {}
    packed = bytearray()
    for key, cells in strips.items():
        offsets[key] = pool + len(packed)
        packed += b"".join(numbers[cell].to_bytes(2, "big") for cell in cells)
    records = bytearray()
    for cue in paged.cues:
        records += struct.pack(">II", *frame_span(cue, fps=fps))
        for key in zip(_lines(cue), INK_TOPS, strict=True):
            cells_wide = len(strips[key]) // LINE_ROWS if key in strips else 0
            records += _line_record(cells_wide, offsets.get(key, 0))
    tiles = b"".join(list(numbers)[1:])
    return Subtitles(bytes(records + packed), tiles, len(paged.cues), paged.split)
