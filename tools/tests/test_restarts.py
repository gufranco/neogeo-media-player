from __future__ import annotations

from fractions import Fraction

import numpy as np
import pytest

from neogeomedia import restarts
from tests.timelinehelp import keyframe_table

PAGE = 512
RATE_HZ = 5600.0
LOUD = 8000
PAGES_PER_FRAME = Fraction(5600, 512) / Fraction(24)


class TestSeekLandings:
    def test_each_seek_point_lands_on_the_keyframe_the_player_finds(self, timeline):
        # Arrange
        keyframes = [0, 90, 180, 270, 600]
        table, count = keyframe_table(keyframes)

        # Act
        found = restarts.landings(keyframes, every=100, frames=700)

        # Assert
        assert found == [
            timeline.timeline_keyframe_at_or_before(table, count, point)
            for point in range(0, 700, 100)
        ]

    @pytest.mark.parametrize("frame", [0, 1, 59, 1183, 60_000])
    def test_a_frame_starts_on_the_page_the_player_asks_for(self, timeline, frame):
        # Arrange
        top, bottom = PAGES_PER_FRAME.numerator, PAGES_PER_FRAME.denominator

        # Act
        page = restarts.page_at(frame, PAGES_PER_FRAME)

        # Assert
        assert page == timeline.timeline_audio_page(frame, top, bottom)


class TestChoosingRestarts:
    def test_no_gap_is_longer_than_a_second(self):
        # Arrange
        samples = np.full(PAGE * 100, LOUD, dtype=np.int16)

        # Act
        chosen = restarts.restart_samples(samples, required=[], rate_hz=RATE_HZ)

        # Assert
        gaps = np.diff([0, *chosen, samples.size])
        assert int(gaps.max()) <= RATE_HZ

    def test_the_quietest_page_in_reach_is_taken(self):
        # Arrange
        samples = np.full(PAGE * 12, LOUD, dtype=np.int16)
        samples[PAGE * 7 - 64 : PAGE * 7] = 0

        # Act
        chosen = restarts.restart_samples(samples, required=[], rate_hz=RATE_HZ)

        # Assert
        assert chosen == [PAGE * 7]

    def test_every_seek_landing_is_kept(self):
        # Arrange
        samples = np.full(PAGE * 30, LOUD, dtype=np.int16)

        # Act
        chosen = restarts.restart_samples(samples, required=[0, 13, 13, 29, 30], rate_hz=RATE_HZ)

        # Assert
        assert {PAGE * 13, PAGE * 29} <= set(chosen)
        assert chosen == sorted(set(chosen))
        assert PAGE * 30 not in chosen
