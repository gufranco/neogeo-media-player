from __future__ import annotations

from typing import Final

import numpy as np
import numpy.typing as npt

from neogeomedia import crom, drawing, neocolor, palettes, stream
from neogeomedia.dictionary import TileRef

TILE_PX: Final = crom.TILE_PX
EMPTY_TILE: Final = -1
PATCH_PX: Final = 4
PATCHES: Final = TILE_PX // PATCH_PX
PATCH_SHARE: Final = 0.25


class Screen:
    def __init__(
        self,
        palette_set: palettes.PaletteSet,
        *,
        rows: int = stream.GRID_ROWS,
        cols: int = stream.GRID_COLS,
    ) -> None:
        self._palette_set = palette_set
        grid = (rows, cols)
        self.tile = np.full(grid, EMPTY_TILE, dtype=np.int64)
        self.palette = np.zeros(grid, dtype=np.int64)
        self.hflip = np.zeros(grid, dtype=bool)
        self.vflip = np.zeros(grid, dtype=bool)
        self.shown = np.zeros((*grid, TILE_PX, TILE_PX), dtype=np.uint16)

    def drift(
        self, film: npt.NDArray[np.uint8], targets: npt.NDArray[np.bool_]
    ) -> npt.NDArray[np.float64]:
        apart = drawing.look_apart(neocolor.color_index_to_rgb(self.colors()), film)
        rows, cols = self.tile.shape
        split = apart.reshape(rows, PATCHES, PATCH_PX, cols, PATCHES, PATCH_PX)
        patches = split.mean(axis=(2, 5))
        worst = PATCH_SHARE * patches.max(axis=(1, 3))
        cells: npt.NDArray[np.float64] = np.maximum(patches.mean(axis=(1, 3)), worst)
        return cells[targets]

    def colors(self) -> npt.NDArray[np.uint16]:
        rows, cols = self.tile.shape
        return self.shown.transpose(0, 2, 1, 3).reshape(rows * TILE_PX, cols * TILE_PX)

    def retarget(self, palette_set: palettes.PaletteSet) -> None:
        self._palette_set = palette_set

    def fidelity(self, source: npt.NDArray[np.uint16]) -> float:
        grid = palettes.oklab_grid(palettes.DEFAULT_CHROMA_WEIGHT)
        error: float = float(((grid[source] - grid[self.shown]) ** 2).sum(axis=4).mean())
        return error

    def _shows(self, row: int, col: int, ref: TileRef, bank: int) -> bool:
        return bool(
            self.tile[row, col] == ref.index
            and self.palette[row, col] == bank
            and self.hflip[row, col] == ref.hflip
            and self.vflip[row, col] == ref.vflip
        )

    def _place(self, row: int, col: int, ref: TileRef, bank: int) -> stream.SlotUpdate:
        self.tile[row, col] = ref.index
        self.palette[row, col] = bank
        self.hflip[row, col] = ref.hflip
        self.vflip[row, col] = ref.vflip
        return stream.SlotUpdate(
            col=int(col),
            row=int(row),
            tile=ref.index,
            palette=bank,
            hflip=ref.hflip,
            vflip=ref.vflip,
        )

    def commit(
        self,
        rows: npt.NDArray[np.int64],
        cols: npt.NDArray[np.int64],
        refs: list[TileRef | None],
        assignment: palettes.Assignment,
        *,
        force: bool,
    ) -> list[stream.SlotUpdate]:
        shown = assignment.rendered(self._palette_set)
        updates: list[stream.SlotUpdate] = []
        for slot, (row, col) in enumerate(zip(rows, cols, strict=True)):
            ref = refs[slot]
            if ref is None:
                continue
            bank = self._palette_set.bank_of(int(assignment.palette_ids[slot]))
            already = self._shows(row, col, ref, bank)
            self.shown[row, col] = shown[slot]
            if already and not force:
                continue
            updates.append(self._place(row, col, ref, bank))
        return updates
