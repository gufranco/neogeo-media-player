from __future__ import annotations

import ctypes

import pytest

from neogeomedia import fixtiles
from tests.fmvhelp import (
    FMV_CORRUPT,
    FMV_FINISHED,
    FMV_PAD_A,
    FMV_REFUSED,
    FMV_SKIPPED,
    SOUND_PLAY,
    SOUND_STOP,
    build,
    corrupt,
    movie_for,
)
from tests.watchhelp import (
    DEBUG_ROW,
    FIX_COLS,
    FIX_ROWS,
    MENU_TEXT_ROW,
    SELECT,
    STOP,
    UPPER_CUE_ROW,
    Press,
    film,
    watch,
)

UP, DOWN, LEFT, RIGHT = 0x01, 0x02, 0x04, 0x08
A, B, C, D = FMV_PAD_A, 0x20, 0x40, 0x80
MENU_FIELDS = 180
LONG = 400
PLAY = fixtiles.GLYPHS["play"]
PAUSE = fixtiles.GLYPHS["pause"]
FORWARD = fixtiles.GLYPHS["forward"]
REWIND = fixtiles.GLYPHS["rewind"]
CUE_TILE = 700


@pytest.fixture(scope="session")
def fmv(tmp_path_factory):
    return build(tmp_path_factory, audio=True)


@pytest.fixture
def movie(fmv):
    return film(fmv)


@pytest.fixture
def long_movie(fmv):
    return film(fmv, frames=LONG)


class TestPlayingThrough:
    def test_a_film_nobody_touches_plays_once_and_finishes(self, fmv, movie):
        # Arrange
        nothing = {}

        # Act
        seen = watch(fmv, movie, nothing)

        # Assert
        assert seen.outcome == FMV_FINISHED
        assert seen.frames()[:40] == list(range(40))

    def test_a_looped_film_starts_again_from_its_first_frame(self, fmv, movie):
        # Arrange
        nothing = {}

        # Act
        seen = watch(fmv, movie, nothing, loop=1, fields=60)

        # Assert
        assert seen.frames()[38:43] == [38, 39, 0, 1, 2]

    def test_start_stops_the_film(self, fmv, movie):
        # Arrange
        presses = {5: STOP}

        # Act
        seen = watch(fmv, movie, presses)

        # Assert
        assert seen.outcome == FMV_SKIPPED
        assert seen.frames()[:6] == [0, 1, 2, 3, 4, 5]

    def test_a_corrupt_frame_ends_it_as_corrupt(self, fmv):
        # Arrange
        movie = movie_for(fmv)
        corrupt(movie, 1, runs=999)

        # Act
        seen = watch(fmv, movie, {})

        # Assert
        assert seen.outcome == FMV_CORRUPT

    def test_a_layout_the_board_cannot_hold_is_refused_apart_from_corruption(self, fmv, movie):
        # Arrange
        movie.grid_rows = 33

        # Act
        seen = watch(fmv, movie, {})

        # Assert
        assert seen.outcome == FMV_REFUSED


class TestTheMenu:
    def test_it_opens_with_the_film_and_hides_after_three_seconds(self, fmv, long_movie):
        # Arrange
        nothing = {}

        # Act
        seen = watch(fmv, long_movie, nothing, fields=MENU_FIELDS + 5)

        # Assert
        opened = [shown.menu_open() for shown in seen.fields[1:]]
        assert opened.index(False) == MENU_FIELDS

    def test_it_hides_after_three_seconds_of_a_pause_too(self, fmv, long_movie):
        # Arrange
        presses = {100: Press(A)}

        # Act
        seen = watch(fmv, long_movie, presses, fields=100 + MENU_FIELDS + 5)

        # Assert
        opened = [shown.menu_open() for shown in seen.fields[1:]]
        assert opened.index(False) == 100 + MENU_FIELDS

    def test_a_loop_does_not_open_it_again(self, fmv):
        # Arrange
        movie = film(fmv, frames=200)

        # Act
        seen = watch(fmv, movie, {}, loop=1, fields=210)

        # Assert
        assert seen.frames()[201] == 1
        assert not any(shown.menu_open() for shown in seen.fields[MENU_FIELDS + 1 :])

    def test_any_button_opens_it_again(self, fmv, long_movie):
        # Arrange
        presses = {200: Press(UP)}

        # Act
        seen = watch(fmv, long_movie, presses, fields=210)

        # Assert
        assert [shown.menu_open() for shown in seen.fields[199:203]] == [False, False, True, True]


class TestPausing:
    def test_a_stops_the_film_and_a_again_plays_on(self, fmv, movie):
        # Arrange
        presses = {5: Press(A), 9: Press(A)}

        # Act
        seen = watch(fmv, movie, presses, fields=12)

        # Assert
        assert seen.frames()[4:12] == [4, 5, 5, 5, 5, 5, 6, 7]

    def test_the_menu_shows_the_pause_sign(self, fmv, movie):
        # Arrange
        presses = {5: Press(A)}

        # Act
        seen = watch(fmv, movie, presses, fields=20)

        # Assert
        assert (seen.fields[4].icon(), seen.fields[19].icon()) == (PLAY, PAUSE)

    def test_b_while_paused_plays_on_from_there(self, fmv, movie):
        # Arrange
        presses = {5: Press(A), 9: Press(B)}

        # Act
        seen = watch(fmv, movie, presses, fields=12)

        # Assert
        assert seen.frames()[8:12] == [5, 5, 6, 7]

    def test_a_seek_while_paused_plays_on_from_the_point(self, fmv, movie):
        # Arrange
        presses = {5: Press(A), 9: Press(D)}

        # Act
        seen = watch(fmv, movie, presses, fields=12)

        # Assert
        assert seen.frames()[8:12] == [5, 10, 11, 12]

    def test_travel_works_from_a_pause(self, fmv, movie):
        # Arrange
        presses = {5: Press(A), 9: Press(RIGHT)}

        # Act
        seen = watch(fmv, movie, presses, fields=12)

        # Assert
        assert seen.frames()[9:12] == [5, 7, 9]


class TestPlayingAtNormalSpeed:
    def test_b_while_playing_starts_the_film_again(self, fmv, movie):
        # Arrange
        presses = {20: Press(B)}

        # Act
        seen = watch(fmv, movie, presses, fields=24)

        # Assert
        assert seen.frames()[19:24] == [19, 0, 1, 2, 3]

    def test_b_while_travelling_plays_on_at_normal_speed(self, fmv, movie):
        # Arrange
        presses = {5: Press(RIGHT), 8: Press(B)}

        # Act
        seen = watch(fmv, movie, presses, fields=12)

        # Assert
        assert seen.frames()[5:12] == [5, 7, 9, 11, 12, 13, 14]


class TestTravelling:
    def test_right_climbs_from_two_to_five_to_ten_and_stays_there(self, fmv, long_movie):
        # Arrange
        presses = {5: Press(RIGHT), 7: Press(RIGHT), 9: Press(RIGHT), 11: Press(RIGHT)}

        # Act
        seen = watch(fmv, long_movie, presses, fields=14)

        # Assert
        assert seen.frames()[5:14] == [5, 7, 9, 14, 19, 29, 39, 49, 59]
        assert seen.fields[14].icon() == FORWARD

    def test_left_walks_back_through_every_keyframe_and_plays_on_from_the_start(self, fmv, movie):
        # Arrange
        presses = {35: Press(LEFT)}

        # Act
        seen = watch(fmv, movie, presses, fields=70)

        # Assert
        walked = list(dict.fromkeys(seen.frames()[36:]))
        assert walked[:7] == [35, 30, 20, 10, 0, 1, 2]

    def test_travelling_past_the_end_of_a_looped_film_starts_it_again(self, fmv, movie):
        # Arrange
        presses = {30: Press(RIGHT)}

        # Act
        seen = watch(fmv, movie, presses, loop=1, fields=40)

        # Assert
        assert 0 in seen.frames()[32:]
        assert seen.fields[-1].sound == SOUND_STOP

    def test_travelling_past_the_end_of_a_film_played_once_finishes_it(self, fmv, movie):
        # Arrange
        presses = {30: Press(RIGHT)}

        # Act
        seen = watch(fmv, movie, presses)

        # Assert
        assert seen.outcome == FMV_FINISHED


class TestSound:
    def test_up_mutes_and_up_again_brings_the_sound_back(self, fmv, movie):
        # Arrange
        presses = {5: Press(UP), 10: Press(UP)}

        # Act
        seen = watch(fmv, movie, presses, fields=15)

        # Assert
        heard = [seen.fields[at].sound for at in (4, 6, 11)]
        assert heard == [SOUND_PLAY, SOUND_STOP, SOUND_PLAY]
        assert "MUTE" in seen.fields[10].text(MENU_TEXT_ROW)

    def test_the_choice_is_handed_back_for_the_next_playing(self, fmv, movie):
        # Arrange
        presses = {5: Press(UP), 8: Press(DOWN), 12: STOP}

        # Act
        seen = watch(fmv, movie, presses)

        # Assert
        assert (seen.options.audio, seen.options.subtitles) == (0, 0)


class TestSubtitles:
    def test_a_cue_is_drawn_for_its_frames_and_no_others(self, fmv):
        # Arrange
        movie = film(fmv, cues=[(10, 20, CUE_TILE)])

        # Act
        seen = watch(fmv, movie, {}, fields=30)

        # Assert
        drawn = [
            shown.frame for shown in seen.fields if shown.tile(19, UPPER_CUE_ROW + 2) == CUE_TILE
        ]
        assert drawn == list(range(10, 20))

    def test_both_rows_of_a_line_are_drawn(self, fmv):
        # Arrange
        movie = film(fmv, cues=[(10, 20, CUE_TILE)])

        # Act
        seen = watch(fmv, movie, {}, fields=15)

        # Assert
        rows = [seen.fields[15].tile(19, UPPER_CUE_ROW + row) for row in range(4)]
        assert rows == [0, 0, CUE_TILE, CUE_TILE + 1]

    def test_down_hides_them_and_down_again_shows_them(self, fmv):
        # Arrange
        movie = film(fmv, cues=[(0, 40, CUE_TILE)])
        presses = {5: Press(DOWN), 10: Press(DOWN)}

        # Act
        seen = watch(fmv, movie, presses, fields=15)

        # Assert
        shown = [seen.fields[at].tile(19, UPPER_CUE_ROW + 2) for at in (4, 6, 11)]
        assert shown == [CUE_TILE, 0, CUE_TILE]

    def test_the_film_leaves_no_text_behind(self, fmv):
        # Arrange
        movie = film(fmv, cues=[(0, 40, CUE_TILE)])

        # Act
        seen = watch(fmv, movie, {5: Press(status=SELECT)})

        # Assert
        blank = fixtiles.GLYPHS["blank"]
        assert {cell & 0x0FFF for cell in seen.fields[-1].cells} == {blank}


class TestTheDiagnostics:
    def test_select_shows_nine_rows_of_figures(self, fmv, movie):
        # Arrange
        presses = {2: Press(status=SELECT)}

        # Act
        seen = watch(fmv, movie, presses, fields=30)

        # Assert
        rows = [seen.fields[29].text(DEBUG_ROW + row).split()[0] for row in range(9)]
        assert rows == [
            "WIDTH",
            "FPS",
            "TIER",
            "EPOCHS",
            "AUDIO",
            "FRAME",
            "EPOCH",
            "UPDATE",
            "APAGE",
        ]

    def test_they_read_the_figures_the_film_carries(self, fmv, movie):
        # Arrange
        presses = {2: Press(status=SELECT)}

        # Act
        seen = watch(fmv, movie, presses, fields=30)

        # Assert
        assert seen.fields[29].text(DEBUG_ROW).split() == ["WIDTH", "320", "HIGH", "224"]
        assert seen.fields[29].text(DEBUG_ROW + 2).split() == ["TIER", "Q17", "CHROMA", "100"]

    def test_select_again_hides_them(self, fmv, movie):
        # Arrange
        presses = {2: Press(status=SELECT), 25: Press(status=SELECT)}

        # Act
        seen = watch(fmv, movie, presses, fields=30)

        # Assert
        assert seen.fields[29].text(DEBUG_ROW).strip() == ""

    def test_a_field_that_misses_the_blank_is_counted(self, fmv, movie):
        # Arrange
        fmv.fmv_test_lose_blank(1)
        presses = {2: Press(status=SELECT)}

        # Act
        seen = watch(fmv, movie, presses, fields=30)

        # Assert
        overrun = seen.fields[29].text(DEBUG_ROW + 8).split()[-1]
        assert 0 < int(overrun) <= 30


class TestAFilmThatFillsThePaletteBanks:
    def test_one_epoch_of_every_free_bank_plays(self, fmv, movie):
        # Arrange
        words = (ctypes.c_uint8 * (240 * 16 * 2))()
        movie.palettes = ctypes.cast(words, ctypes.c_void_p)
        movie.palette_base, movie.epoch_palettes = 16, 240

        # Act
        seen = watch(fmv, movie, {})

        # Assert
        assert seen.outcome == FMV_FINISHED

    def test_two_epochs_that_need_more_banks_than_there_are_do_not(self, fmv, movie):
        # Arrange
        movie.palette_base, movie.epoch_palettes, movie.epoch_count = 16, 240, 2

        # Act
        seen = watch(fmv, movie, {})

        # Assert
        assert seen.outcome == FMV_REFUSED


class TestAGamesOwnText:
    def test_a_refused_film_leaves_the_text_layer_alone(self, fmv, movie):
        # Arrange
        movie.palette_base, movie.epoch_palettes, movie.epoch_count = 16, 240, 2

        # Act
        seen = watch(fmv, movie, {})

        # Assert
        assert seen.fields[-1].cells == (0,) * (FIX_COLS * FIX_ROWS)

    def test_diagnostics_nobody_opened_are_not_cleared(self, fmv, movie):
        # Arrange
        nothing = {}

        # Act
        seen = watch(fmv, movie, nothing)

        # Assert
        assert {
            seen.fields[-1].cells[column * FIX_ROWS + DEBUG_ROW] for column in range(FIX_COLS)
        } == {0}


class TestTheLibraryCall:
    def test_play_with_the_menu_option_opens_the_menu(self, fmv, movie):
        # Arrange
        options = fmv.fmv_defaults()
        options.menu, options.skip_start = 1, 0

        # Act
        outcome = fmv.fmv_play(ctypes.byref(movie), ctypes.byref(options))

        # Assert
        assert outcome == FMV_FINISHED
        assert fmv.fmv_test_palram(16 + 1) == 0x4001

    def test_a_build_without_the_menu_ignores_the_option(self, tmp_path_factory):
        # Arrange
        plain = build(tmp_path_factory, audio=False)
        options = plain.fmv_defaults()
        options.menu = 1
        film = movie_for(plain)

        # Act
        outcome = plain.fmv_play(ctypes.byref(film), ctypes.byref(options))

        # Assert
        assert outcome == FMV_FINISHED
        assert plain.fmv_test_palram(16 + 1) == 0
