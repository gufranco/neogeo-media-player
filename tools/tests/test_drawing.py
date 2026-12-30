from __future__ import annotations

import numpy as np
import pytest
from fmvcore import colour
from fmvcore.testing import SEED

from neogeomedia import drawing, neocolor, palettes

HALF_GREY = 128
CELL = (np.array([2]), np.array([3]))
TWO_CELLS = (np.array([2, 5]), np.array([3, 7]))


def film(level: int) -> np.ndarray:
    return np.full((224, 320, 3), level, dtype=np.uint8)


def two_greys() -> palettes.PaletteSet:
    ends = np.array([[80, 80, 80], [176, 176, 176]], np.uint8)
    dark, light = neocolor.rgb_to_color_index(ends)
    tile = np.full((1, 16, 16), dark, dtype=np.uint16)
    tile[:, 8:] = light
    return palettes.build_palette_set(tile, count=1, base_bank=16, seed=0)


def plain_of(picture: np.ndarray, rows, columns, palette_set) -> palettes.Assignment:
    tiles = np.stack(
        [
            picture[r * 16 : r * 16 + 16, c * 16 : c * 16 + 16]
            for r, c in zip(rows, columns, strict=True)
        ]
    )
    assigner = palettes.PaletteAssigner(palette_set)
    return assigner.assign(neocolor.rgb_to_color_index(tiles))


def shown_light(nibbles: np.ndarray, plain: palettes.Assignment, palette_set) -> np.ndarray:
    inks = palette_set.colors[plain.palette_ids[0]]
    return drawing.light_of(neocolor.color_index_to_rgb(inks[nibbles[0] - 1]))


class TestDrawing:
    def test_a_grey_between_two_inks_is_mixed_until_it_looks_like_itself(self):
        # Arrange
        palette_set, picture = two_greys(), film(HALF_GREY)
        plain = plain_of(picture, *CELL, palette_set)
        wanted = drawing.light_of(picture[:1, :1]).mean()
        drawer = drawing.Drawer(palette_set, strength=1.0)

        # Act
        drawn = drawer.draw(picture, *CELL, plain)

        # Assert
        flat = abs(shown_light(plain.nibbles, plain, palette_set).mean() - wanted)
        mixed = abs(shown_light(drawn, plain, palette_set).mean() - wanted)
        assert np.unique(plain.nibbles).size == 1
        assert np.unique(drawn).size == 2
        assert mixed < flat / 5

    def test_no_strength_leaves_every_tile_as_assigned(self):
        # Arrange
        palette_set, picture = two_greys(), film(HALF_GREY)
        plain = plain_of(picture, *CELL, palette_set)
        drawer = drawing.Drawer(palette_set, strength=0.0)

        # Act
        drawn = drawer.draw(picture, *CELL, plain)

        # Assert
        assert np.array_equal(drawn, plain.nibbles)

    def test_two_cells_assigned_alike_are_drawn_as_one_tile(self):
        # Arrange
        rng = np.random.default_rng(SEED)
        palette_set = two_greys()
        picture = (film(HALF_GREY) + rng.integers(0, 3, (224, 320, 1))).astype(np.uint8)
        plain = plain_of(picture, *TWO_CELLS, palette_set)
        drawer = drawing.Drawer(palette_set, strength=1.0)

        # Act
        drawn = drawer.draw(picture, *TWO_CELLS, plain)

        # Assert
        assert np.array_equal(plain.nibbles[0], plain.nibbles[1])
        assert np.array_equal(drawn[0], drawn[1])

    def test_a_tile_met_again_keeps_the_dots_it_had(self):
        # Arrange
        palette_set = two_greys()
        plain = plain_of(film(HALF_GREY), *CELL, palette_set)
        drawer = drawing.Drawer(palette_set, strength=1.0)
        first = drawer.draw(film(HALF_GREY), *CELL, plain)

        # Act
        again = drawer.draw(film(HALF_GREY + 2), *CELL, plain)

        # Assert
        assert np.array_equal(again, first)

    def test_dots_that_no_longer_suit_the_film_are_drawn_again(self):
        # Arrange
        palette_set = two_greys()
        plain = plain_of(film(HALF_GREY), *CELL, palette_set)
        drawer = drawing.Drawer(palette_set, strength=1.0)
        first = drawer.draw(film(HALF_GREY), *CELL, plain)
        held = int(plain.nibbles[0, 0, 0])
        level = int(neocolor.color_index_to_rgb(palette_set.colors[0, held - 1])[0])

        # Act
        again = drawer.draw(film(level), *CELL, plain)

        # Assert
        assert not np.array_equal(again, first)
        assert np.array_equal(again, plain.nibbles)

    def test_a_darker_scene_never_borrows_the_dots_of_a_lighter_one(self):
        # Arrange
        palette_set = two_greys()
        near, far = film(HALF_GREY - 4), film(HALF_GREY - 18)
        plain = plain_of(near, *CELL, palette_set)
        drawer = drawing.Drawer(palette_set, strength=1.0)
        lighter = drawer.draw(near, *CELL, plain)

        # Act
        darker = drawer.draw(far, *CELL, plain)

        # Assert
        assert np.array_equal(plain.nibbles, plain_of(far, *CELL, palette_set).nibbles)
        assert shown_light(darker, plain, palette_set).mean() < (
            shown_light(lighter, plain, palette_set).mean()
        )


class TestHowFarApartTwoPicturesLook:
    def test_a_picture_is_no_distance_from_itself(self):
        # Arrange
        picture = np.random.default_rng(SEED).integers(0, 256, (224, 320, 3), dtype=np.uint8)

        # Act
        apart = drawing.look_apart(picture, picture)

        # Assert
        assert apart.shape == (224, 320)
        assert float(apart.max()) == 0.0

    def test_flat_pictures_are_apart_by_their_colour_and_a_tenth_of_it_again(self):
        # Arrange
        dark, light = film(40), film(200)
        step = np.diff(colour.srgb_to_oklab(np.array([[40] * 3, [200] * 3]) / 255.0), axis=0)

        # Act
        apart = drawing.look_apart(dark, light)

        # Assert
        assert apart == pytest.approx(1.1 * float((step**2).sum()), rel=1e-4)
