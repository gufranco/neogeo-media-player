from __future__ import annotations

import re

import pytest
from fmvcore.exits import Exit

from neogeomedia import scout
from tests.bakehelp import break_ffmpeg, lavfi_clip

pytestmark = pytest.mark.ffmpeg

SIZE = "size=320x240:rate=24"
QUICK = ["--dither", "0", "--probe", "0.2", "--stride", "1", "--duration", "1"]


@pytest.fixture(scope="module")
def two_scenes(tmp_path_factory):
    calm_then_busy = (
        f"color=c=gray:{SIZE}:duration=1[calm];"
        f"testsrc2={SIZE}:duration=1[busy];"
        "[calm][busy]concat=n=2:v=1:a=0"
    )
    return lavfi_clip(tmp_path_factory.mktemp("scenes") / "scenes.mp4", calm_then_busy)


class TestTheWindowsOfAFilm:
    def test_the_cheapest_window_comes_first(self, two_scenes, capsys):
        # Arrange
        argv = [str(two_scenes), *QUICK]

        # Act
        code = scout.main(argv)

        # Assert
        said = capsys.readouterr().out
        assert code == Exit.DONE
        assert said.startswith("cheapest 2 of 2 windows:\n")
        assert re.findall(r"^ +(\d:\d\d) ", said, re.MULTILINE) == ["0:00", "0:01"]

    def test_the_room_is_the_character_rom_the_film_may_take(self, two_scenes, capsys):
        # Arrange
        argv = [str(two_scenes), *QUICK, "--max-banks", "3"]

        # Act
        scout.main(argv)

        # Assert
        assert " of 3 MiB" in capsys.readouterr().out

    def test_a_smaller_picture_costs_less(self, two_scenes, capsys):
        # Arrange
        argv = [str(two_scenes), *QUICK, "--begin", "1", "--max-banks", "1"]
        scout.main(argv)
        whole = capsys.readouterr().out

        # Act
        scout.main([*argv, "--rows", "2", "--columns", "2"])

        # Assert
        used = [
            float(re.findall(r", ([\d.]+) of", said)[0]) for said in (whole, capsys.readouterr()[0])
        ]
        assert used[1] < used[0]


class TestRefusals:
    def test_a_film_that_is_not_there_is_a_bad_request(self, tmp_path, capsys):
        # Arrange
        argv = [str(tmp_path / "absent.mp4")]

        # Act
        code = scout.main(argv)

        # Assert
        assert code == Exit.BAD_REQUEST
        assert "source not found" in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("flag", "named"), [("--probe", "no sample fits"), ("--duration", "no window of that")]
    )
    def test_a_length_past_the_film_says_which_one_to_lower(self, two_scenes, capsys, flag, named):
        # Arrange
        argv = [str(two_scenes), *QUICK, flag, "30"]

        # Act
        code = scout.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert code == Exit.BAD_REQUEST
        assert named in said
        assert flag in said

    def test_a_decode_that_fails_is_one_sentence_and_a_code(
        self, two_scenes, tmp_path, monkeypatch, capsys
    ):
        # Arrange
        break_ffmpeg(monkeypatch, tmp_path)

        # Act
        code = scout.main([str(two_scenes), *QUICK])

        # Assert
        said = capsys.readouterr().err
        assert code == Exit.TOOL_FAILED
        assert said.startswith("a tool failed: ")
        assert said.count("\n") == 1
