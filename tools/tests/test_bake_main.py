from __future__ import annotations

import json

import pytest
from fmvcore.exits import Exit

from neogeomedia import bake, bundle, soundtrack, stream
from tests.bakehelp import SYNTHETIC_FILM, break_ffmpeg, lavfi_clip, small_argv, tone_clip
from tests.cartridgehelp import header, last_report

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return tone_clip(tmp_path_factory.mktemp("tone") / "tone.mp4")


class TestCommandLine:
    def test_main_writes_a_report_and_reports_success(self, synthetic_clip, tmp_path, capsys):
        # Arrange
        report = tmp_path / "report.json"
        argv = small_argv(synthetic_clip, tmp_path / "build", "--report-json", str(report))

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert json.loads(report.read_text())["frames"] == 11
        assert "tiles, " in capsys.readouterr().out

    def test_main_writes_no_report_when_none_is_asked_for(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build")
        place = argv.index("--report-json")

        # Act
        code = bake.main([*argv[:place], *argv[place + 2 :]])

        # Assert
        assert code == 0
        assert not (tmp_path / "build" / "report.json").exists()

    def test_a_film_whose_sound_outlasts_its_picture_bakes_to_its_last_frame(self, tmp_path):
        # Arrange
        film = lavfi_clip(
            tmp_path / "tail.mp4",
            "testsrc=size=320x240:rate=24:duration=0.5",
            "sine=frequency=440:duration=1",
        )
        report, drop_in = tmp_path / "report.json", tmp_path / "drop-in"
        argv = small_argv(
            film, tmp_path / "build", "--bundle", str(drop_in), "--report-json", str(report)
        )
        window = argv.index("--duration")

        # Act
        code = bake.main([*argv[:window], *argv[window + 2 :]])

        # Assert
        assert code == 0
        assert json.loads(report.read_text())["seconds"] == pytest.approx(0.5, abs=0.05)
        assert (drop_in / "fmv.mk").is_file()

    def test_a_window_past_the_end_of_the_film_bakes_to_the_end_and_says_so(
        self, synthetic_clip, tmp_path, capsys
    ):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", duration="1.5")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert last_report(tmp_path / "build")["seconds"] == pytest.approx(1.0, abs=0.05)
        assert "the film ends at 1.0 s, so this bakes 1.0 seconds" in capsys.readouterr().err

    def test_a_picture_that_ends_before_the_sound_says_where(self, tmp_path, capsys):
        # Arrange
        film = lavfi_clip(
            tmp_path / "tail.mp4",
            "testsrc=size=320x240:rate=24:duration=0.5",
            "sine=frequency=440:duration=1",
        )

        # Act
        code = bake.main(small_argv(film, tmp_path / "build", duration="0.9"))

        # Assert
        assert code == 0
        assert "the picture ends at 0.5 s" in capsys.readouterr().err

    def test_a_start_past_the_end_is_a_bad_request(self, synthetic_clip, tmp_path, capsys):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", "--start", "9")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == Exit.BAD_REQUEST
        assert "--start 9 is past the end of the film" in capsys.readouterr().err

    def test_main_emits_a_bundle_when_asked_for_one(self, synthetic_clip, tmp_path, capsys):
        # Arrange
        drop_in = tmp_path / "drop-in"
        argv = small_argv(synthetic_clip, tmp_path / "build", "--bundle", str(drop_in))

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert (drop_in / "README.md").is_file()
        assert (drop_in / "fmv.mk").is_file()
        assert (drop_in / bundle.LIBRARY_DIR_NAME / "fmv.h").is_file()
        assert f"wrote      {drop_in}\n" in capsys.readouterr().out

    def test_the_fit_flag_is_gone_because_the_picture_always_fills(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", "--fit", "fill")

        # Act
        with pytest.raises(SystemExit) as refused:
            bake.main(argv)

        # Assert
        assert refused.value.code == 2


class TestSilent:
    def test_silent_leaves_the_soundtrack_out(self, tone, tmp_path):
        # Arrange
        build = tmp_path / "build"

        # Act
        code = bake.main(small_argv(tone, build, "--silent"))

        # Assert
        assert code == 0
        assert last_report(tmp_path / "build")["has_audio"] is False
        assert not (build / "baked" / soundtrack.VOICE_FILE).exists()

    def test_an_explicit_audio_rate_reaches_the_header(self, tone, tmp_path):
        # Arrange
        build = tmp_path / "build"

        # Act
        code = bake.main(small_argv(tone, build, "--audio-rate", "22050"))

        # Assert
        assert (code, "#define MOVIE_AUDIO_HZ 22050\n" in header(build)) == (0, True)

    def test_a_film_asked_to_be_silent_is_not_announced_as_soundless(self, tmp_path, capsys):
        # Arrange
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build", "--silent")

        # Act
        bake.main(argv)

        # Assert
        assert "carries no audio track" not in capsys.readouterr().err


class TestSeekEvery:
    @pytest.mark.parametrize(("extra", "frames"), [((), 592), (("--seek-every", "4"), 237)])
    def test_the_spacing_reaches_the_header_in_frames(
        self, synthetic_clip, tmp_path, extra, frames
    ):
        # Arrange
        build = tmp_path / "build"

        # Act
        bake.main(small_argv(synthetic_clip, build, *extra))

        # Assert
        header = (build / "generated" / "movie_data.h").read_text()
        assert f"#define MOVIE_SEEK_FRAMES {frames}u\n" in header

    @pytest.mark.parametrize("spacing", ["-1", "0"])
    def test_a_spacing_shorter_than_a_frame_is_refused(self, synthetic_clip, tmp_path, spacing):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", "--seek-every", spacing)

        # Act
        with pytest.raises(SystemExit) as refused:
            bake.main(argv)

        # Assert
        assert refused.value.code == 2


class TestDitherStrength:
    def test_a_strength_reaches_the_report(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", "--dither", "0.5")

        # Act
        bake.main(argv)

        # Assert
        assert last_report(tmp_path / "build")["dither"] == 0.5

    def test_the_default_is_full_dither(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build")

        # Act
        bake.main(argv)

        # Assert
        assert last_report(tmp_path / "build")["dither"] == 1.0

    def test_a_strength_past_the_maximum_is_refused(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build", "--dither", "1.5")

        # Act
        with pytest.raises(SystemExit) as refused:
            bake.main(argv)

        # Assert
        assert refused.value.code == 2


class TestReportNames:
    def test_shared_facts_carry_the_family_names(self, synthetic_clip, tmp_path):
        # Arrange
        argv = small_argv(synthetic_clip, tmp_path / "build")

        # Act
        bake.main(argv)

        # Assert
        report = last_report(tmp_path / "build")
        assert {"banks", "bytes", "fps", "bars", "seconds", "has_audio"} <= set(report)
        assert not {"stream_banks", "stream_bytes"} & set(report)
        assert report["fps"] == pytest.approx(59.185, abs=0.001)
        assert report["bars"] is None

    def test_an_overrun_writes_no_bundle(self, tmp_path):
        # Arrange
        drop_in = tmp_path / "drop-in"
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build", "--tile-budget", "1")

        # Act
        code = bake.main([*argv, "--bundle", str(drop_in)])

        # Assert
        assert code == bake.OVERRAN
        assert not drop_in.exists()


class TestBundleFromABake:
    def test_it_writes_a_bundle_from_a_finished_bake(self, baked, tmp_path):
        # Arrange
        target = tmp_path / "drop-in"

        # Act
        layout = bake.write_movie_bundle(target, baked)

        # Assert
        assert layout.guide.is_file()
        assert layout.makefile.is_file()
        assert (layout.library / "fmv.h").is_file()
        assert (layout.movie / "movie_data.h").is_file()

    def test_the_bundle_reports_what_the_bake_measured(self, baked, tmp_path):
        # Arrange
        stats = baked.result.stats

        # Act
        layout = bake.write_movie_bundle(tmp_path / "drop-in", baked)

        # Assert
        text = layout.guide.read_text()
        assert str(stats.max_updates) in text
        assert str(stats.tile_count) in text

    def test_the_bundle_carries_the_library_the_repository_holds(self, baked, tmp_path):
        # Arrange
        expected = (bundle.LIBRARY_ROOT / "fmv.c").read_text()

        # Act
        layout = bake.write_movie_bundle(tmp_path / "drop-in", baked)

        # Assert
        assert (layout.library / "fmv.c").read_text() == expected


class TestTheHeaderNamesTheRungActuallyUsed:
    def test_a_named_rung_is_what_the_header_records(self, tmp_path):
        # Arrange
        build = tmp_path / "build"
        argv = small_argv(SYNTHETIC_FILM, build, "--quality", "q07")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert '#define MOVIE_TIER_NAME "Q07"' in (build / "generated" / "movie_data.h").read_text()

    @pytest.mark.parametrize(("rung", "named"), [("auto", "search"), ("q99", "q99")])
    def test_a_rung_that_does_not_exist_is_refused_before_anything_is_baked(
        self, tmp_path, capsys, rung, named
    ):
        # Arrange
        build = tmp_path / "build"
        argv = small_argv(SYNTHETIC_FILM, build, "--quality", rung)

        # Act
        code = bake.main(argv)

        # Assert
        assert code == Exit.BAD_REQUEST
        assert named in capsys.readouterr().err
        assert not build.exists()


class TestAnOverrunIsAFailure:
    @pytest.mark.parametrize(
        ("report", "expected"),
        [
            ({"dictionary_full": True, "budget_exceeded": False}, True),
            ({"dictionary_full": False, "budget_exceeded": True}, True),
            ({"truncated": True}, True),
            ({"dictionary_full": False, "budget_exceeded": False}, False),
            ({}, False),
        ],
    )
    def test_only_a_bake_that_ran_out_of_room_is_an_overrun(self, report, expected):
        # Arrange
        figures = dict(report)

        # Act
        overran = bake._overran(figures)

        # Assert
        assert overran is expected

    def test_the_overrun_code_is_the_familys_for_a_film_that_does_not_fit(self):
        # Arrange
        others = {code for code in Exit if code is not Exit.DOES_NOT_FIT}

        # Act
        code = bake.OVERRAN

        # Assert
        assert code == 3
        assert code not in others

    def test_a_stream_past_the_program_rom_does_not_fit(self, tmp_path, monkeypatch, capsys):
        # Arrange
        monkeypatch.setattr(stream, "PROM_BANK_LIMIT", 0)

        # Act
        code = bake.main(small_argv(SYNTHETIC_FILM, tmp_path / "build"))

        # Assert
        assert code == bake.OVERRAN
        assert "shorten the clip" in capsys.readouterr().err

    def test_a_tile_budget_too_small_for_the_film_exits_with_the_overrun_code(self, tmp_path):
        # Arrange
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build", "--tile-budget", "1")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == bake.OVERRAN


class TestOnlyAnAskedForBudgetPaces:
    @pytest.mark.parametrize(
        ("flags", "budget"),
        [((), 0), (("--tile-budget", "50000"), 50_000)],
        ids=["the cartridge's own size", "a budget of the caller's"],
    )
    def test_a_rung_is_paced_only_by_a_budget_of_the_callers(self, tmp_path, flags, budget):
        # Arrange
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build", "--quality", "q17", *flags)

        # Act
        bake.main(argv)

        # Assert
        assert last_report(tmp_path / "build")["tile_budget"] == budget


class TestASilentSourceSaysSo:
    def test_a_source_without_a_soundtrack_is_announced(self, tmp_path, capsys):
        # Arrange
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert "silent" in capsys.readouterr().err

    def test_a_source_with_a_soundtrack_says_nothing_about_it(self, tone, tmp_path, capsys):
        # Arrange
        argv = small_argv(tone, tmp_path / "build")

        # Act
        code = bake.main(argv)

        # Assert
        assert code == 0
        assert "silent" not in capsys.readouterr().err

    def test_an_unreadable_source_is_not_called_silent(self, tmp_path, capsys):
        # Arrange
        argv = small_argv(tmp_path / "absent.mkv", tmp_path / "build")

        # Act
        code = bake.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert code == Exit.BAD_REQUEST
        assert "source not found" in said
        assert "silent" not in said


class TestAFailingTool:
    def test_a_decode_that_fails_is_one_sentence_and_a_code(self, tmp_path, monkeypatch, capsys):
        # Arrange
        break_ffmpeg(monkeypatch, tmp_path)
        argv = small_argv(SYNTHETIC_FILM, tmp_path / "build", "--silent")

        # Act
        code = bake.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert code == Exit.TOOL_FAILED
        assert said.startswith("a tool failed: ")
        assert said.count("\n") == 1
