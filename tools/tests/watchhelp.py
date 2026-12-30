from __future__ import annotations

import ctypes
import string
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from neogeomedia import fixtiles
from tests import fmvhelp

VRAM_FIX = 0x7000
FIX_ROWS = 32
FIX_COLS = 40
MENU_ROW = 25
MENU_TEXT_ROW = 28
MENU_ICON_COLUMN = 2
DEBUG_ROW = 2
UPPER_CUE_ROW = 21
LOWER_CUE_ROW = 23
START = 0x01
SELECT = 0x02
RELEASED = 0xFF
SEEK_EVERY = 10
LONGEST_RUN = 4_000
LETTERS = {fixtiles.GLYPHS[code]: code for code in string.digits + string.ascii_uppercase}


@dataclass(frozen=True, slots=True)
class Press:
    pad: int = 0
    status: int = 0


STOP = Press(status=START)


@dataclass(frozen=True, slots=True)
class Field:
    frame: int
    cells: tuple[int, ...]
    sound: int

    def tile(self, column: int, row: int) -> int:
        return self.cells[column * FIX_ROWS + row] & 0x0FFF

    def text(self, row: int) -> str:
        return "".join(self._character(self.tile(column, row)) for column in range(FIX_COLS))

    def menu_open(self) -> bool:
        return self.tile(0, MENU_ROW) == fixtiles.GLYPHS["panel_top"]

    def icon(self) -> int:
        return self.tile(MENU_ICON_COLUMN, MENU_TEXT_ROW)

    def _character(self, tile: int) -> str:
        return LETTERS.get(tile, " ")


@dataclass(slots=True)
class Viewing:
    outcome: int
    fields: list[Field] = field(default_factory=list)
    options: fmvhelp.Options | None = None

    def frames(self) -> list[int]:
        return [seen.frame for seen in self.fields]


def _record(frame: int) -> bytes:
    address = fmvhelp.FIRST_SPRITE * fmvhelp.SCB1_WORDS_PER_SPRITE
    return struct.pack("=HHHHH", 1, address, 1, frame, 0x0020)


def cue_blob(cues: Sequence[tuple[int, int, int]]) -> bytes:
    pool = len(cues) * 24
    records = b"".join(
        struct.pack(">IIHHIHHI", start, end, 19, 0, 0, 19, 1, pool + index * 4)
        for index, (start, end, _) in enumerate(cues)
    )
    return records + b"".join(struct.pack(">HH", tile, tile + 1) for _, _, tile in cues)


def film(
    library: Any,
    *,
    frames: int = 40,
    keyframes: Sequence[int] = (0, 10, 20, 30),
    cues: Sequence[tuple[int, int, int]] = (),
) -> fmvhelp.Movie:
    movie = fmvhelp.movie_for(library)
    stream = b"".join(_record(frame) for frame in range(frames))
    window = (ctypes.c_uint8 * len(stream)).from_buffer_copy(stream)
    library.fmv_test_set_bank_window(window)
    index = fmvhelp._words(*(frame * len(_record(0)) for frame in range(frames)))
    points = fmvhelp._words(*keyframes)
    spoken = (ctypes.c_uint8 * (len(cue_blob(cues)) + 1))(*cue_blob(cues))
    movie.index = ctypes.cast(index, ctypes.c_void_p)
    movie.keyframes = ctypes.cast(points, ctypes.c_void_p)
    movie.subtitles = ctypes.cast(spoken, ctypes.c_void_p)
    movie.frames, movie.keyframe_count = frames, len(keyframes)
    movie.seek_frames, movie.subtitle_count = SEEK_EVERY, len(cues)
    movie._keepalive = (*movie._keepalive[:-1], index, points, spoken, window)
    return movie


def _seen(library: Any) -> Field:
    cells = tuple(library.fmv_test_vram(VRAM_FIX + at) for at in range(FIX_COLS * FIX_ROWS))
    shown = library.fmv_test_vram(fmvhelp.FIRST_SPRITE * fmvhelp.SCB1_WORDS_PER_SPRITE)
    return Field(frame=shown, cells=cells, sound=library.fmv_test_last_sound_command())


def _hold(library: Any, press: Press) -> None:
    library.fmv_test_set_pad(RELEASED & ~press.pad, RELEASED & ~press.status)


def watch(
    library: Any,
    movie: fmvhelp.Movie,
    presses: Mapping[int, Press],
    *,
    fields: int = LONGEST_RUN,
    **chosen: int,
) -> Viewing:
    options = library.fmv_defaults()
    options.menu = 1
    for name, value in chosen.items():
        setattr(options, name, value)
    seen: list[Field] = []

    def each_field(_user: object) -> int:
        seen.append(_seen(library))
        _hold(library, presses.get(len(seen), Press()))
        return int(len(seen) > fields)

    options.skip = fmvhelp.SKIP_FN(each_field)
    _hold(library, presses.get(0, Press()))
    outcome = library.fmv_watch(ctypes.byref(movie), ctypes.byref(options))
    return Viewing(outcome, [*seen, _seen(library)], options)
