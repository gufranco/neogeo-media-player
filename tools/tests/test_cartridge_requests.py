from __future__ import annotations

import json
import subprocess

import pytest

from neogeomedia import cartridge, stream
from tests.bakehelp import tone_clip
from tests.cartridgehelp import header, last_report, plain, remember_rates, short_clip

SPOKEN_TOO_LONG = " ".join(["subtitle"] * 20)


@pytest.fixture(scope="module")
def movie(tmp_path_factory):
    return short_clip(tmp_path_factory.mktemp("requests") / "film.mp4")


def asked(source, build, *extra):
    fixed = ("--quality", "q17", "--denoise", "0", "--build-dir", str(build), "--bake-only")
    return [*plain(source), *fixed, *extra]


def streams_of(path):
    command = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json"]
    listed = subprocess.run([*command, str(path)], capture_output=True, check=True).stdout
    return [entry["codec_type"] for entry in json.loads(listed)["streams"]]


class TestThePictureAskedFor:
    def test_a_smaller_picture_is_baked_at_its_size(self, movie, tmp_path, capsys):
        # Arrange
        build = tmp_path / "out"

        # Act
        cartridge.main(asked(movie, build, "--rows", "10", "--columns", "16"))

        # Assert
        assert "picture    256x160 at" in capsys.readouterr().out
        assert "#define MOVIE_IMAGE_WIDTH 256\n" in header(build)
        assert "#define MOVIE_IMAGE_HEIGHT 160\n" in header(build)

    @pytest.mark.parametrize(
        ("size", "base", "count"),
        [((), "16", 240), (("--rows", "10"), "16", 239), (("--columns", "16"), "200", 55)],
        ids=["the whole screen", "fewer rows", "fewer columns above a higher base"],
    )
    def test_only_a_smaller_picture_leaves_the_backdrops_bank_alone(
        self, movie, tmp_path, size, base, count
    ):
        # Arrange
        build = tmp_path / "out"

        # Act
        cartridge.main(asked(movie, build, "--base-bank", base, *size))

        # Assert
        assert f"#define MOVIE_PALETTE_COUNT {count}\n" in header(build)

    @pytest.mark.parametrize(
        ("fps", "hold"),
        [("12", 5), ("50", 1)],
        ids=["a slower rate holds each picture", "a faster rate keeps every picture"],
    )
    def test_a_rate_becomes_a_hold(self, movie, tmp_path, fps, hold):
        # Arrange
        argv = asked(movie, tmp_path / "out", "--fps", fps)

        # Act
        cartridge.main(argv)

        # Assert
        assert last_report(tmp_path / "out")["frame_hold"] == hold

    def test_a_rung_that_does_not_exist_is_a_bad_request(self, movie, tmp_path, capsys):
        # Arrange
        argv = [str(movie), "--quality", "q99", "--build-dir", str(tmp_path / "out")]

        # Act
        code = cartridge.main(argv)

        # Assert
        assert code == 2
        assert "q99" in capsys.readouterr().err


class TestTheRoomAskedFor:
    def test_the_banks_cap_the_dictionary(self, movie, tmp_path):
        # Arrange
        argv = asked(movie, tmp_path / "out", "--max-banks", "2")

        # Act
        cartridge.main(argv)

        # Assert
        assert last_report(tmp_path / "out")["most_tiles"] == 16384

    def test_a_higher_base_bank_leaves_the_film_the_banks_above_it(self, movie, tmp_path):
        # Arrange
        build = tmp_path / "out"

        # Act
        cartridge.main(asked(movie, build, "--base-bank", "250"))

        # Assert
        assert "#define MOVIE_PALETTE_BASE 250\n" in header(build)

    def test_the_highest_base_bank_still_bakes_a_smaller_picture(self, movie, tmp_path):
        # Arrange
        argv = asked(movie, tmp_path / "out", "--base-bank", "253", "--rows", "10")

        # Act
        code = cartridge.main(argv)

        # Assert
        assert code == 0
        assert "#define MOVIE_PALETTE_COUNT 2\n" in header(tmp_path / "out")

    @pytest.mark.parametrize("bank", ["1", "254"])
    def test_a_base_bank_with_no_room_is_a_bad_request(self, movie, tmp_path, bank, capsys):
        # Arrange
        argv = asked(movie, tmp_path / "out", "--base-bank", bank)

        # Act
        with pytest.raises(SystemExit) as refused:
            cartridge.main(argv)

        # Assert
        assert refused.value.code == 2
        assert "--base-bank" in capsys.readouterr().err

    def test_a_stream_past_the_program_rom_is_refused_with_no_length_to_suggest(
        self, movie, tmp_path, monkeypatch, capsys
    ):
        # Arrange
        monkeypatch.setattr(stream, "PROM_BANK_LIMIT", 0)

        # Act
        code = cartridge.main(asked(movie, tmp_path / "out"))

        # Assert
        said = capsys.readouterr().err
        assert code == 3
        assert "shorten the clip" in said
        assert "of this film fits" not in said

    def test_a_search_over_such_a_stream_says_no_tier_fits(
        self, movie, tmp_path, monkeypatch, capsys
    ):
        # Arrange
        monkeypatch.setattr(stream, "PROM_BANK_LIMIT", 0)
        store = tmp_path / "tiers.json"
        remember_rates(store, movie, 0.2, {f"q{rung:02d}": None for rung in range(1, 36)})
        argv = [*plain(movie), "--duration", "0.2", "--cache", str(store)]

        # Act
        code = cartridge.main([*argv, "--build-dir", str(tmp_path / "out")])

        # Assert
        assert code == 3
        assert "this source fits no tier\n" in capsys.readouterr().err


class TestTheSoundAskedFor:
    def test_condition_on_runs_every_stage(self, tmp_path):
        # Arrange
        source = tone_clip(tmp_path / "tone.mp4")
        argv = asked(source, tmp_path / "out", "--duration", "0.3", "--condition", "on")

        # Act
        cartridge.main(argv)

        # Assert
        assert last_report(tmp_path / "out")["audio_conditioning"] == {
            "remove_dc": True,
            "compress": True,
            "normalize": True,
            "soft_clip": True,
        }

    def test_a_video_preview_carries_the_sound(self, tmp_path):
        # Arrange
        source = tone_clip(tmp_path / "tone.mp4")
        preview = tmp_path / "preview.mkv"
        argv = asked(source, tmp_path / "out", "--duration", "0.3", "--preview", str(preview))

        # Act
        cartridge.main(argv)

        # Assert
        assert streams_of(preview) == ["video", "audio"]

    def test_a_silent_preview_is_picture_alone(self, tmp_path):
        # Arrange
        source = tone_clip(tmp_path / "tone.mp4")
        preview = tmp_path / "preview.mkv"
        argv = asked(source, tmp_path / "out", "--duration", "0.3", "--preview", str(preview))

        # Act
        cartridge.main([*argv, "--silent"])

        # Assert
        assert streams_of(preview) == ["video"]


class TestWhatTheBakerSays:
    def test_a_subtitle_found_beside_the_film_and_split_is_announced(self, tmp_path, capsys):
        # Arrange
        source = short_clip(tmp_path / "film.mp4")
        cue = f"1\n00:00:00,000 --> 00:00:00,200\n{SPOKEN_TOO_LONG}\n"
        source.with_suffix(".srt").write_text(cue)

        # Act
        cartridge.main(asked(source, tmp_path / "out"))

        # Assert
        said = capsys.readouterr().err
        assert "subtitles from film.srt\n" in said
        assert "1 long subtitle(s) split so that no word is cut\n" in said

    def test_a_length_past_the_end_bakes_to_the_end_and_says_so(self, movie, tmp_path, capsys):
        # Arrange
        argv = asked(movie, tmp_path / "out", "--duration", "9")

        # Act
        code = cartridge.main(argv)

        # Assert
        assert code == 0
        assert "the film ends at 0.2 s, so this bakes 0.2 seconds, not 9\n" in (
            capsys.readouterr().err
        )
