# The quality ladder

Reference for the 35 rungs, the levers behind them, and the three mechanisms that keep a bake inside the cartridge. The README covers how a rung gets chosen; this page is the detail behind that choice.

## All 35 rungs

Cost falls strictly from each rung to the next, so a higher number is always cheaper and never looks better. The redraw threshold is the only lever until `q30`, where it reaches 0.012. Frame rate starts dropping at `q31`. The costs are the geometric mean of the six regression films over two-second windows.

| Rung | Frame rate | Redraw threshold | Cost vs `q01` | Skipped when |
|:-----|-----------:|-----------------:|--------------:|:-------------|
| `q01` | 59.2 | 0.000250 | 1.000 | never |
| `q02` | 59.2 | 0.000279 | 0.969 | never |
| `q03` | 59.2 | 0.000311 | 0.940 | never |
| `q04` | 59.2 | 0.000347 | 0.911 | never |
| `q05` | 59.2 | 0.000387 | 0.883 | never |
| `q06` | 59.2 | 0.000432 | 0.856 | never |
| `q07` | 59.2 | 0.000483 | 0.828 | never |
| `q08` | 59.2 | 0.000539 | 0.801 | never |
| `q09` | 59.2 | 0.000601 | 0.775 | never |
| `q10` | 59.2 | 0.000670 | 0.750 | never |
| `q11` | 59.2 | 0.000748 | 0.726 | never |
| `q12` | 59.2 | 0.000834 | 0.701 | never |
| `q13` | 59.2 | 0.000931 | 0.677 | never |
| `q14` | 59.2 | 0.001039 | 0.654 | never |
| `q15` | 59.2 | 0.001159 | 0.632 | never |
| `q16` | 59.2 | 0.001293 | 0.610 | never |
| `q17` | 59.2 | 0.001443 | 0.590 | never |
| `q18` | 59.2 | 0.001698 | 0.559 | never |
| `q19` | 59.2 | 0.001999 | 0.530 | never |
| `q20` | 59.2 | 0.002353 | 0.503 | never |
| `q21` | 59.2 | 0.002769 | 0.477 | never |
| `q22` | 59.2 | 0.003259 | 0.448 | never |
| `q23` | 59.2 | 0.003836 | 0.420 | never |
| `q24` | 59.2 | 0.004514 | 0.394 | never |
| `q25` | 59.2 | 0.005313 | 0.370 | never |
| `q26` | 59.2 | 0.006254 | 0.346 | never |
| `q27` | 59.2 | 0.007360 | 0.320 | never |
| `q28` | 59.2 | 0.008663 | 0.295 | never |
| `q29` | 59.2 | 0.010196 | 0.273 | never |
| `q30` | 59.2 | 0.012000 | 0.252 | never |
| `q31` | 29.6 | 0.012000 | 0.246 | source is 29.6 fps or slower |
| `q32` | 19.7 | 0.012000 | 0.227 | source is 19.7 fps or slower |
| `q33` | 14.8 | 0.012000 | 0.216 | source is 14.8 fps or slower |
| `q34` | 11.8 | 0.012000 | 0.202 | source is 11.8 fps or slower |
| `q35` | 9.9 | 0.012000 | 0.187 | source is 9.9 fps or slower |

**Redraw threshold** is how far the picture on screen may look from the film before a slot is redrawn. The distance is squared Oklab after the family's blur in linear light, plus a tenth of the per-pixel distance, averaged over the tile. A quarter of the worst 4 by 4 patch counts too when it is larger, so a small moving detail inside a still tile is not left behind.

**Skipped when** is about the source. A rung that holds each frame for two refreshes shows the movie at 29.6 fps, which against a 24 fps source drops nothing and saves nothing, so the baker refuses it rather than pretending.

The levers, in order of how much they cost perceptually:

| Lever | What it does |
|---|---|
| Redraw threshold | How far the picture may drift before a slot is rewritten |
| Frame hold | Shows each frame for N refreshes. Only worth anything when the effective rate drops below the source rate |
| Denoise | Removes grain the dictionary would otherwise have to store |
| Chroma weight | `--chroma-weight` scales the `a` and `b` axes of the palette fit and assignment. No rung uses it: at `q17` and `q30` full colour weight looked closer to the film for equal or fewer tiles |


## Per-scene palettes, rate control and colour

**Per-scene palettes.** CRAM holds 240 palettes for video, and one set stretched over a whole feature has to cover every scene in it. The baker cuts the movie into epochs and refits colours for each, which measures about 6% less error on real footage for 1.5% more tiles.

A full set is around 17,900 cycles against the 29,952 the blanking window affords, so it fits one window on its own; whether it fits alongside a keyframe's rewrite of all 280 slots is not measured yet, so epochs still alternate between the two halves of the allocation: while one half is being read, the next epoch is written into the other, a slice per frame across the hundreds of frames an epoch lasts. Seeks and rewinds have no run-up, so they make the target epoch resident at once.

Epochs never share dictionary entries. A tile stores palette indices rather than colours, so one interned while a bank held one epoch's colours draws wrong once that bank holds another's. Scenes share about 0.1% of their tiles. Set `--palette-epoch-seconds 0` for a single shared set.

**Rate control.** A rung is settled from a sample, and a sample cannot know that the third act is busier than the first. Two mechanisms keep the dictionary from running out partway through:

- The dictionary is capped at the budget, so the guarantee is structural.
- A controller keeps the cap out of reach. It compares the recent rate of tile creation against the rate the remaining budget affords, and holds a multiplier that ratchets up while spending runs hot and decays while it does not. The multiplier never falls below one, so the rung's own threshold is a floor and the controller can only tighten.

**Colour.** The Neo Geo colour word is `|D0|R1|G1|B1|R5R4R3R2|G5G4G3G2|B5B4B3B2|`: five independent bits per channel plus `D0`, a sixth bit shared across all three. That is 15-bit colour, not the 12-bit a four-bits-per-channel reading gives. The baker targets geolith's resistor-ladder DAC model of 3900, 2200, 1000, 470 and 220 ohms per channel, which reaches true black where the linear model bottoms out. Distance is measured in Oklab throughout, so palette fitting, tile assignment, dot placement, redraw decisions and the fidelity metric all agree on what close means.


