from __future__ import annotations

import struct

import numpy as np
import pytest
from fmvcore import lettering
from fmvcore import subtitles as srt
from fmvcore.testing import seeded

from neogeomedia import fixtiles, subtitles

FPS = 60.0
FIRST_TILE = len(fixtiles.GLYPH_ORDER)
SAMPLE = """1
00:00:01,000 --> 00:00:03,500
Hello there

2
00:00:04,000 --> 00:00:06,000
A second line
"""
OVERLAPPING = (
    "1\n00:00:00,000 --> 00:00:05,000\nfirst\n\n2\n00:00:02,000 --> 00:00:06,000\nsecond\n"
)
FOUR_LINES = " ".join(["word"] * 28)


def said(text: str, *, start: float = 0.0, end: float = 1.0) -> srt.Cue:
    return srt.Cue(start=start, end=end, lines=(text,))


def record(spoken: subtitles.Subtitles, cue: int = 0) -> tuple[int, ...]:
    return struct.unpack_from(">IIHHIHHI", spoken.blob, cue * subtitles.RECORD_BYTES)


def pixels(tile: bytes) -> np.ndarray:
    pairs = [[tile[offset + y] for offset in fixtiles.COLUMN_PAIR_OFFSETS] for y in range(8)]
    return np.array([[half for pair in row for half in (pair & 15, pair >> 4)] for row in pairs])


def picture(spoken: subtitles.Subtitles, line: int, cue: int = 0) -> np.ndarray:
    _, cells, offset = record(spoken, cue)[2 + line * 3 : 5 + line * 3]
    numbers = struct.unpack_from(f">{cells * 2}H", spoken.blob, offset)
    size = fixtiles.TILE_BYTES
    drawn = [
        pixels(spoken.tiles[(number - FIRST_TILE) * size :][:size])
        if number
        else np.zeros((8, 8), dtype=int)
        for number in numbers
    ]
    return np.vstack([np.hstack(drawn[:cells]), np.hstack(drawn[cells:])])


class TestTheLook:
    def test_the_letters_are_white_and_drawn_by_the_core(self):
        # Arrange
        text = seeded().word().upper()

        # Act
        spoken = subtitles.draw([said(text)], fps=FPS)

        # Assert
        ink = picture(spoken, 1) == fixtiles.INK
        assert np.array_equal(ink[1:9, 8:-8], lettering.line(text))
        assert ink.sum() == lettering.line(text).sum()

    def test_a_one_pixel_edge_surrounds_every_letter_and_nothing_else_is_drawn(self):
        # Arrange
        text = "Ag"

        # Act
        spoken = subtitles.draw([said(text)], fps=FPS)

        # Assert
        drawn = picture(spoken, 1)
        assert np.array_equal(drawn == fixtiles.OUTLINE, lettering.edge(drawn == fixtiles.INK))
        assert set(np.unique(drawn)) == {0, fixtiles.INK, fixtiles.OUTLINE}

    def test_two_lines_keep_a_gap_that_holds_both_edges(self):
        # Arrange
        cue = srt.Cue(0.0, 1.0, (FOUR_LINES[:60],))

        # Act
        spoken = subtitles.draw([cue], fps=FPS)

        # Assert
        both = np.vstack([picture(spoken, 0)[:, :16], picture(spoken, 1)[:, :16]])
        inked = np.flatnonzero((both == fixtiles.INK).any(axis=1))
        assert inked.max() - inked.min() < 18
        assert np.diff(inked).max() >= 3

    def test_an_unknown_character_is_left_blank(self):
        # Arrange
        text = "\u00a7"

        # Act
        spoken = subtitles.draw([said(text)], fps=FPS)

        # Assert
        assert not picture(spoken, 1).any()


class TestPlacing:
    def test_a_line_alone_sits_on_the_lower_line(self):
        # Arrange
        cue = said("AB")

        # Act
        spoken = subtitles.draw([cue], fps=FPS)

        # Assert
        _, _, _, upper_cells, _, column, cells, _ = record(spoken)
        assert (upper_cells, column, cells) == (0, 18, 4)

    @pytest.mark.parametrize("length", [1, 2, 37, 38])
    def test_every_line_stays_on_the_screen_with_its_edge(self, length):
        # Arrange
        cue = said("x" * length)

        # Act
        spoken = subtitles.draw([cue], fps=FPS)

        # Assert
        column, cells = record(spoken)[5:7]
        assert cells == length + 2
        assert 0 <= column <= subtitles.RASTER_CELLS - cells


class TestTiming:
    def test_frames_come_from_the_timings_and_the_rate(self):
        # Arrange
        cues = srt.parse(SAMPLE)

        # Act
        start, end = subtitles.frame_span(cues[0], fps=FPS)

        # Assert
        assert (start, end) == (60, 210)

    def test_records_are_ordered_by_start_frame(self):
        # Arrange
        cues = srt.parse(SAMPLE)[::-1]

        # Act
        spoken = subtitles.draw(cues, fps=FPS)

        # Assert
        assert [record(spoken, cue)[0] for cue in range(spoken.count)] == [60, 240]

    def test_overlapping_cues_are_trimmed_so_one_shows_at_a_time(self):
        # Arrange
        overlapping = srt.parse(OVERLAPPING)

        # Act
        spoken = subtitles.draw(overlapping, fps=FPS)

        # Assert
        assert (record(spoken)[1], record(spoken, 1)[0]) == (120, 120)

    def test_a_cue_too_long_for_two_lines_becomes_two_in_a_row(self):
        # Arrange
        cue = said(FOUR_LINES, end=2.0)

        # Act
        spoken = subtitles.draw([cue], fps=FPS)

        # Assert
        first, second = record(spoken), record(spoken, 1)
        assert (spoken.count, spoken.split) == (2, 1)
        assert (first[0], first[1], second[1]) == (0, second[0], 120)


class TestTheTileRoom:
    def test_a_cell_drawn_twice_is_stored_once(self):
        # Arrange
        once = subtitles.draw([said("again")], fps=FPS)
        cues = [said("again"), said("again", start=2.0, end=3.0)]

        # Act
        twice = subtitles.draw(cues, fps=FPS)

        # Assert
        assert twice.tiles == once.tiles

    def test_a_film_with_too_many_shapes_draws_each_letter_in_its_own_cell(self, monkeypatch):
        # Arrange
        cue = said("What a wave")
        joined = subtitles.draw([cue], fps=FPS)
        monkeypatch.setattr(subtitles, "MOST_TILES", len(joined.tiles) // fixtiles.TILE_BYTES - 1)

        # Act
        spaced = subtitles.draw([cue], fps=FPS)

        # Assert
        assert len(spaced.tiles) < len(joined.tiles)
        ink = [picture(spoken, 1) == fixtiles.INK for spoken in (joined, spaced)]
        assert np.array_equal(ink[0], ink[1])
