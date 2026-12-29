from __future__ import annotations

import numpy as np
import pytest

from neogeomedia import drawing, encode, neocolor, palettes


def greys(*levels: int) -> np.ndarray:
    rgb = np.repeat(np.array(levels, dtype=np.uint8)[:, None], 3, axis=1)
    return neocolor.rgb_to_color_index(rgb)


BLACK, MID_GREY, WHITE = (int(index) for index in greys(0, 128, 255))
THREE_ENTRIES = [BLACK, MID_GREY, WHITE]
RED, GREEN, BLUE = 31 << 10, 31 << 5, 31
DIM_GREY = (15 << 10) | (15 << 5) | 15


def a_ramp_tile(low: int, high: int) -> np.ndarray:
    row = np.rint(np.linspace(low, high, palettes.TILE_PX)).astype(np.uint8)
    return np.tile(greys(*row.tolist()), (palettes.TILE_PX, 1)).astype(np.uint16)


def a_palette_set(colors: list[int]) -> palettes.PaletteSet:
    entries = np.zeros((1, palettes.PALETTE_SLOTS), dtype=np.uint16)
    entries[0, : len(colors)] = colors
    entries[0, len(colors) :] = colors[-1]
    return palettes.PaletteSet(colors=entries, base_bank=16)


def drawn(
    tiles: np.ndarray, colors: list[int], strength: float = palettes.MAX_DITHER
) -> np.ndarray:
    palette_set = a_palette_set(colors)
    picture = np.full((encode.GRID_ROWS, encode.GRID_COLS, 16, 16), BLACK, dtype=np.uint16)
    rows = np.full(len(tiles), 5)
    columns = 2 + 3 * np.arange(len(tiles))
    for row in (4, 5, 6):
        for step in (-1, 0, 1):
            picture[row, columns + step] = tiles
    film = neocolor.color_index_to_rgb(picture.transpose(0, 2, 1, 3).reshape(224, 320))
    plain = palettes.PaletteAssigner(palette_set).assign(tiles)
    return drawing.Drawer(palette_set, strength=strength).draw(film, rows, columns, plain)


def assigned(tiles: np.ndarray, colors: list[int]) -> np.ndarray:
    return palettes.PaletteAssigner(a_palette_set(colors)).assign(tiles).nibbles


class TestItKeepsTilesInternable:
    def test_two_identical_tiles_still_quantise_identically(self):
        # Arrange
        tiles = np.stack([a_ramp_tile(0, 255)] * 2)

        # Act
        out = drawn(tiles, THREE_ENTRIES)

        # Assert
        assert np.array_equal(out[0], out[1])

    def test_a_tile_quantises_the_same_wherever_it_sits_in_the_frame(self):
        # Arrange
        one = a_ramp_tile(0, 255)
        other = a_ramp_tile(64, 160)
        elsewhere = drawn(np.stack([other, one]), THREE_ENTRIES)

        # Act
        first = drawn(np.stack([one, other, one]), THREE_ENTRIES)

        # Assert
        assert np.array_equal(first[0], first[2])
        assert np.array_equal(first[0], elsewhere[1])


class TestItActuallyDithers:
    def test_a_gradient_gains_intermediate_levels(self):
        # Arrange
        tiles = a_ramp_tile(0, 255)[None, :, :]
        plain = assigned(tiles, THREE_ENTRIES)

        # Act
        mixed = drawn(tiles, THREE_ENTRIES)

        # Assert
        assert len(np.unique(mixed)) >= len(np.unique(plain))
        assert np.count_nonzero(mixed != plain) > 0

    def test_a_colour_sitting_on_a_palette_entry_is_never_swapped(self):
        # Arrange
        flat = np.full((1, palettes.TILE_PX, palettes.TILE_PX), MID_GREY, dtype=np.uint16)

        # Act
        out = drawn(flat, THREE_ENTRIES)

        # Assert
        assert len(np.unique(out)) == 1

    def test_a_colour_no_pair_of_entries_brackets_is_drawn_from_three(self):
        # Arrange
        primaries = [RED, GREEN, BLUE]
        flat = np.full((1, palettes.TILE_PX, palettes.TILE_PX), DIM_GREY, dtype=np.uint16)

        # Act
        out = drawn(flat, primaries)

        # Assert
        assert np.unique(out).tolist() == [1, 2, 3]

    def test_leaving_it_off_changes_nothing(self):
        # Arrange
        tiles = a_ramp_tile(0, 255)[None, :, :]
        before = assigned(tiles, THREE_ENTRIES)

        # Act
        after = drawn(tiles, THREE_ENTRIES, palettes.NO_DITHER)

        # Assert
        assert np.array_equal(before, after)


def swapped_pixels(strength: float) -> int:
    tiles = a_ramp_tile(0, 255)[None, :, :]
    plain = assigned(tiles, THREE_ENTRIES)
    return int(np.count_nonzero(plain != drawn(tiles, THREE_ENTRIES, strength)))


class TestStrength:
    def test_a_weaker_dither_swaps_fewer_pixels_than_a_full_one(self):
        # Arrange
        half, full = 0.1, palettes.MAX_DITHER

        # Act
        swapped = (swapped_pixels(half), swapped_pixels(full))

        # Assert
        assert 0 < swapped[0] < swapped[1]

    def test_strength_zero_is_no_dither(self):
        # Arrange
        strength = palettes.NO_DITHER

        # Act
        swapped = swapped_pixels(strength)

        # Assert
        assert swapped == 0

    @pytest.mark.parametrize("strength", [-0.1, 1.1], ids=["negative", "past-the-maximum"])
    def test_a_strength_outside_the_range_is_refused(self, strength):
        # Arrange
        palette = a_palette_set(THREE_ENTRIES)

        # Act
        with pytest.raises(ValueError, match="dither strength") as raised:
            drawing.Drawer(palette, strength=strength)

        # Assert
        assert f"{strength:g}" in str(raised.value)
