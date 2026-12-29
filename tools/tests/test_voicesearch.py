from __future__ import annotations

import numpy as np
import pytest
from fmvcore.testing import SEED

from neogeomedia import adpcmb, voicesearch

RATE_HZ = 22050
HEARD_AFTER_A_RESTART = 32


def music(count: int, *, amplitude: int = 9000) -> np.ndarray:
    seconds = np.arange(count) / RATE_HZ
    notes = sum(np.sin(2.0 * np.pi * hertz * seconds) for hertz in (220.0, 554.4, 1318.5))
    hiss = np.random.default_rng(SEED).normal(0.0, 0.05, size=count)
    return np.rint(amplitude * (notes + hiss) / 3.0).astype(np.int16)


def played(codes: np.ndarray) -> np.ndarray:
    level, step, heard = 0, 127, []
    for code in codes.tolist():
        delta = (2 * (code & 7) + 1) * step // 8
        level = max(-32768, min(32767, level - delta if code & 8 else level + delta))
        step = max(127, min(24576, step * (57, 57, 57, 57, 77, 102, 128, 153)[code & 7] // 64))
        heard.append(level)
    return np.array(heard)


def step_after(codes: np.ndarray) -> int:
    step = 127
    for code in codes.tolist():
        step = max(127, min(24576, step * (57, 57, 57, 57, 77, 102, 128, 153)[code & 7] // 64))
    return step


class TestTheLookAhead:
    def test_it_beats_taking_the_nearest_nibble_each_time(self):
        # Arrange
        source = music(8192)
        nearest = nearest_nibbles(source)

        # Act
        codes = voicesearch.nibbles(source, restarts=[])

        # Assert
        ahead = np.square(played(codes) - source).mean()
        greedy = np.square(played(nearest) - source).mean()
        assert ahead < 0.85 * greedy

    def test_the_loudest_sound_never_reaches_the_rail(self):
        # Arrange
        source = np.tile(np.repeat(np.array([32767, -32768]), 40), 20)

        # Act
        codes = voicesearch.nibbles(source, restarts=[])

        # Assert
        assert int(np.abs(played(codes)).max()) <= voicesearch.SAFE_PEAK

    def test_the_same_sound_gives_the_same_nibbles(self):
        # Arrange
        source = music(4096)
        first = voicesearch.nibbles(source, restarts=[1024])

        # Act
        second = voicesearch.nibbles(source, restarts=[1024])

        # Assert
        assert np.array_equal(second, first)


class TestRestarting:
    @pytest.mark.parametrize("at", [512, 2048, 5120])
    def test_the_step_is_the_chips_starting_step(self, at):
        # Arrange
        source = music(8192)

        # Act
        codes = voicesearch.nibbles(source, restarts=[512, 2048, 5120])

        # Assert
        assert step_after(codes[:at]) == voicesearch.STEP_MIN

    @pytest.mark.parametrize("at", [512, 2048, 5120])
    def test_starting_there_sounds_as_playing_through(self, at):
        # Arrange
        source = music(8192)

        # Act
        codes = voicesearch.nibbles(source, restarts=[512, 2048, 5120])

        # Assert
        apart = np.abs(played(codes[at:]) - played(codes)[at:])
        assert int(apart.max()) <= HEARD_AFTER_A_RESTART

    def test_many_restarts_do_not_add_up_to_a_drift(self):
        # Arrange
        source = music(512 * 80)
        restarts = list(range(512, source.size, 512))

        # Act
        codes = voicesearch.nibbles(source, restarts=restarts)

        # Assert
        last = restarts[-1]
        assert abs(int(played(codes)[last - 1])) <= HEARD_AFTER_A_RESTART

    @pytest.mark.parametrize("restarts", [[0], [600, 512], [4096], [512, 512]])
    def test_restarts_out_of_order_or_outside_are_refused(self, restarts):
        # Arrange
        source = music(4096)

        # Act
        with pytest.raises(ValueError, match="restarts must rise") as raised:
            voicesearch.nibbles(source, restarts=restarts)

        # Assert
        assert str(restarts) in str(raised.value)


class TestTheStepCeiling:
    def test_it_falls_from_the_largest_step_to_the_smallest_in_time(self):
        # Arrange
        ceilings = voicesearch.step_ceilings()[::-1]

        # Act
        steps = [voicesearch.STEP_MAX]
        for _ in ceilings:
            steps.append(max(127, steps[-1] * 57 // 64))

        # Assert
        assert steps[-1] == voicesearch.STEP_MIN
        assert all(step <= top for step, top in zip(steps[1:], ceilings, strict=True))


def nearest_nibbles(source: np.ndarray) -> np.ndarray:
    level, step, codes = 0, 127, []
    for wanted in source.tolist():
        gap = wanted - level
        size = min(7, max(0, (abs(gap) * 8 // step - 1 + 1) // 2))
        code = size | (8 if gap < 0 else 0)
        delta = (2 * size + 1) * step // 8
        level = max(-32768, min(32767, level - delta if gap < 0 else level + delta))
        step = max(127, min(24576, step * (57, 57, 57, 57, 77, 102, 128, 153)[size] // 64))
        codes.append(code)
    return np.array(codes)


class TestTheDecoderAgrees:
    def test_the_payload_plays_as_the_search_expected(self):
        # Arrange
        source = music(2048)

        # Act
        encoded = adpcmb.encode(source, rate_hz=RATE_HZ, restarts=[1024])

        # Assert
        codes = voicesearch.nibbles(source, restarts=[1024])
        assert np.array_equal(adpcmb.decode(encoded.payload, sample_count=2048), played(codes))
