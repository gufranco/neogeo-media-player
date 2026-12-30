from __future__ import annotations

from pathlib import Path

from fmvcore import contract
from fmvcore.exits import Exit

from neogeomedia import bundle, fixtiles, flags
from tests.fmvhelp import build
from tests.watchhelp import FIX_COLS, Field, film, watch

ROOT = Path(__file__).resolve().parents[2]
PLAYER = "neogeo"
HEADER = (ROOT / "src" / "fmv" / "fmv.h").read_text()
README = (ROOT / "README.md").read_text()
FRAGMENT = Path(bundle.__file__).parent / "templates" / "fmv.mk"
MENU_ROWS = range(25, 30)


def part(shown: Field, row: int) -> str:
    tiles = {shown.tile(column, row) for column in range(FIX_COLS)}
    marks = {"panel_top": "edge", "bar_knob": "bar", "play": "text"}
    found = [name for mark, name in marks.items() if fixtiles.GLYPHS[mark] in tiles]
    return found[0] if found else "panel"


class TestTheContract:
    def test_the_cartridge_command_takes_the_shared_flags(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        apart = contract.flags(PLAYER, parser)

        # Assert
        assert apart == []

    def test_the_commands_end_with_the_shared_exit_codes(self):
        # Arrange
        codes = Exit

        # Act
        apart = contract.exits(PLAYER, codes)

        # Assert
        assert apart == []

    def test_a_film_ends_with_the_shared_results(self):
        # Arrange
        header = HEADER

        # Act
        apart = contract.results(PLAYER, header)

        # Assert
        assert apart == []

    def test_the_library_offers_the_shared_functions(self):
        # Arrange
        header = HEADER

        # Act
        apart = contract.functions(PLAYER, header)

        # Assert
        assert apart == []

    def test_the_library_takes_the_shared_options(self):
        # Arrange
        header = HEADER

        # Act
        apart = contract.options(PLAYER, header)

        # Assert
        assert apart == []

    def test_the_readme_lists_the_shared_controls(self):
        # Arrange
        readme = README

        # Act
        apart = contract.controls(PLAYER, readme)

        # Assert
        assert apart == []

    def test_the_readme_has_the_shared_sections_in_order(self):
        # Arrange
        readme = README

        # Act
        apart = contract.headings(PLAYER, readme)

        # Assert
        assert apart == []

    def test_a_games_build_has_the_shared_switches(self):
        # Arrange
        fragment = FRAGMENT.read_text().replace("{audio}", "yes")

        # Act
        apart = contract.switches(PLAYER, fragment)

        # Assert
        assert apart == []

    def test_the_menu_draws_the_shared_parts_in_order(self, tmp_path_factory):
        # Arrange
        fmv = build(tmp_path_factory, audio=True)
        shown = watch(fmv, film(fmv), {}, fields=5).fields[4]

        # Act
        apart = contract.menu(PLAYER, [part(shown, row) for row in MENU_ROWS])

        # Assert
        assert apart == []
