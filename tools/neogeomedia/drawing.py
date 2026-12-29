from __future__ import annotations

from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import colour, dither, dots

from neogeomedia import neocolor, palettes

DOT_WEIGHT: Final = 0.1
PASSES: Final = 2
BYTE_LEVELS: Final = 256
_BYTE_LIGHT: Final = colour.srgb_to_linear(np.arange(BYTE_LEVELS) / colour.BYTE_MAX)

Picks = npt.NDArray[np.uint8]
Key = tuple[int, bytes]


def light_of(rgb: npt.NDArray[np.uint8]) -> npt.NDArray[np.float64]:
    light: npt.NDArray[np.float64] = _BYTE_LIGHT[rgb]
    return light


def look_apart(
    shown: npt.NDArray[np.uint8], wanted: npt.NDArray[np.uint8]
) -> npt.NDArray[np.float64]:
    pair = light_of(np.stack([shown, wanted]))
    seen = colour.linear_to_oklab(colour.blurred(pair))
    near = colour.linear_to_oklab(pair)
    apart: npt.NDArray[np.float64] = _squared(seen) + DOT_WEIGHT * _squared(near)
    return apart


def _squared(pair: npt.NDArray[np.float32]) -> npt.NDArray[np.float64]:
    total: npt.NDArray[np.float64] = ((pair[0].astype(np.float64) - pair[1]) ** 2).sum(axis=-1)
    return total


class Drawer:
    def __init__(self, palette_set: palettes.PaletteSet, *, strength: float) -> None:
        dither.check_strength(strength)
        self._inks = light_of(neocolor.color_index_to_rgb(palette_set.colors))
        self._strength = strength
        self._known: dict[Key, Picks] = {}

    def draw(
        self,
        rgb: npt.NDArray[np.uint8],
        rows: npt.NDArray[np.int64],
        columns: npt.NDArray[np.int64],
        plain: palettes.Assignment,
    ) -> Picks:
        if self._strength <= palettes.NO_DITHER:
            return plain.nibbles
        keys = [
            (int(palette), tile.tobytes())
            for palette, tile in zip(plain.palette_ids, plain.nibbles, strict=True)
        ]
        groups = {key: group for group, key in enumerate(dict.fromkeys(keys))}
        scene = dots.cells(
            light_of(rgb),
            side=palettes.TILE_PX,
            rows=rows,
            columns=columns,
            owner=np.array([groups[key] for key in keys]),
            inks=self._inks[plain.palette_ids],
        )
        self._settle(keys, plain.nibbles, scene)
        return np.stack([self._known[key] for key in keys])

    def _settle(self, keys: list[Key], plain: Picks, scene: dots.Cells) -> None:
        weight = DOT_WEIGHT / self._strength
        missing = np.array([key not in self._known for key in keys])
        drawn = np.stack(
            [self._known.get(key, tile) for key, tile in zip(keys, plain, strict=True)]
        )
        worse = dots.look_error(drawn - 1, scene, weight=weight) > dots.look_error(
            plain - 1, scene, weight=weight
        )
        redo = np.isin(scene.owner, scene.owner[missing | worse])
        if not redo.any():
            return
        chosen = np.flatnonzero(redo)
        _, first, owner = np.unique(scene.owner[chosen], return_index=True, return_inverse=True)
        members = dots.Cells(
            owner=owner.reshape(-1),
            inks=scene.inks[chosen],
            wanted=scene.wanted[chosen],
            around=scene.around[chosen],
        )
        better = dots.refine(plain[chosen[first]] - 1, members, weight=weight, passes=PASSES) + 1
        self._known.update({keys[chosen[at]]: better[group] for group, at in enumerate(first)})
