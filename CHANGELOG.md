# Development log

What this project tried, what it measured, and what it rejected. The
[README](README.md) says what the cartridge is and how to build one; this
file is the record of how it got there and why it is shaped the way it is.
It is kept because the failures are the expensive part: every lever below
was paid for once and does not need paying for again.

## Contents

- [A film that fits is never coarsened](#a-film-that-fits-is-never-coarsened)
- [Fades without blocks](#fades-without-blocks)
- [Sound that looks ahead and seeks clean](#sound-that-looks-ahead-and-seeks-clean)
- [Tiles are drawn by how they look](#tiles-are-drawn-by-how-they-look)
- [The blurred error averages light](#the-blurred-error-averages-light)
- [Denoise and dither, measured on six films](#denoise-and-dither-measured-on-six-films)
- [Six films on every test run](#six-films-on-every-test-run)
- [A corrupt stream stops on red](#a-corrupt-stream-stops-on-red)
- [The timing gate reads the whole player](#the-timing-gate-reads-the-whole-player)
- [The BIOS drew its logo from film tiles](#the-bios-drew-its-logo-from-film-tiles)
- [Blanking was 40 lines, not 24](#blanking-was-40-lines-not-24)
- [A blank screen that was not the library's fault](#a-blank-screen-that-was-not-the-librarys-fault)
- [Three registers that cannot be read](#three-registers-that-cannot-be-read)
- [A verification gate that was guessing](#a-verification-gate-that-was-guessing)
- [One ladder cannot price every film](#one-ladder-cannot-price-every-film)
- [The ladder is a frontier, and now it is checked](#the-ladder-is-a-frontier-and-now-it-is-checked)
- [What did not work](#what-did-not-work)
- [Where the emulators disagree, and who wins](#where-the-emulators-disagree-and-who-wins)
- [It plays on a board](#it-plays-on-a-board)
- [What is left](#what-is-left)
- [Standing rules for this project](#standing-rules-for-this-project)

## A film that fits is never coarsened

The baker paced every film against the cartridge's size, comparing the last
few frames with an even share of the tiles left. Any scene busier than the
average looked like an overrun, so its redraw threshold climbed, up to 4,096
times, however empty the cartridge would end.

Popeye for President, 370 seconds at `q17`, ends at 530,199 tiles, half of the
character ROM. Its pacing still raised the threshold for 7.6 seconds, over 100
times for 1.5 seconds of a pan at 1:27. Rebaked at under 4 times, that pan
already showed 0.030 blurred error against 0.011 without pacing. Reaching the
ceiling also made `--quality search` refuse the rung, so films with room to
spare settled lower on the ladder than they had to.

A rung now keeps its own threshold from the first frame to the last. A film
that does not fit takes the next rung, or is refused with the duration that
fits. Pacing is left for a budget the caller sets with `--tile-budget`.

A film a few frames shorter than its file claims was refused too. The Hong Kong
clip's file says 10.615 seconds and its video ends two frames sooner, and the
baker read the missing frames as a full dictionary, with 46,129 of 1,048,576
tiles used, and wrote no bundle. Two frames are now allowed, as the decoder
already did, and with no `--duration` a bake runs to the film's last frame
however long the sound or the file goes on. A window that asks for more film
than there is stays refused, and the message says where the film ends. A decode
that fails still raises its own error.

The menu's clock also dropped the hundreds digit, so 172 minutes read 72:09. It
shows three minute digits from 100 minutes on. That change to
`src/player/menu.c` has not run on a board.

## Fades without blocks

The README demo showed square patches in Sintel's fades that no average had
caught. Three causes, all in dark or slow scenes:

- **A change was read on rounded colours.** From nearly black to black both
  round to the console's black, so the tile was never redrawn: black frames
  kept a pattern of dots and a scene fading in kept black tiles. The film's
  own pixels are compared now.
- **Different dark tones shared one drawing.** Drawings are kept apart by the
  cell's mean tone. On the second of Sintel around the black frames, blurred
  error falls another 28%.
- **The top rungs waited too long to redraw.** `q01` now redraws past 0.00003
  instead of 0.00025, and `q02` to `q16` are spaced evenly up to `q17`, which
  did not move.

At `q01`, six seconds of Sintel against the film itself: 0.0087 blurred error
with the pattern dither, 0.0062 with the dot search, 0.0041 with these three.
A film short enough for `q01` spends more tiles, 2.48 times `q17` over the six
films, and a longer one lands on whichever rung fits it, as before.

Weighing a tile's mean tone more in the redraw rule was measured and left out:
steps between tiles fell about 5% at equal tiles and the blurred error did not.

## Sound that looks ahead and seeks clean

Four things about the sound changed together.

**The encoder looks ahead.** It used to take the nearest nibble for each
sample. It now keeps the 32 best paths, because a nibble also sets the next
step. Mean segmental signal to noise over six seconds of Sintel, Popeye, the
dance and Hong Kong:

| Rate | Nearest nibble | Looking ahead |
|---|---|---|
| 5,600 Hz | 18.8 dB | 20.1 dB |
| 18,500 Hz | 26.5 dB | 28.3 dB |
| 55,555 Hz | 37.9 dB | 38.9 dB |

**A seek comes back at the right level.** The chip clears its predictor and
its step at every start, and the stream took no account of it. One second
after a start, the level was a median of 416 to 2,293 out of 32,768 wrong
depending on the film, and 8,042 at worst, which is a thump and then clipping.
The baker now ends a piece of sound in the chip's starting state before every
page a seek lands on, and at least once a second elsewhere, for a resume or
for sound turned back on. Playing from any of those pages stays within 34 of
playing through.

**The rate is exact.** ffmpeg was asked for a whole number of samples a
second and the chip plays a fraction, so the sound of a 172-minute film ended
3 seconds early.

**A late sound track stays late.** Many films start their sound a moment
after the picture. That gap was dropped, so all of the sound played early.

The search costs under a second of bake for each second of sound at the
highest rate. None of this changes the player, and it has not been heard on a
board yet.

## Tiles are drawn by how they look

Three things about the picture changed together, measured on the six
regression films at `q17` over two-second windows.

**The film's colours are read right.** ffmpeg assumes the BT.601 matrix when
nobody names one, so every HD film arrived with its greens and reds shifted.
The baker now names the film's own matrix, and it reads the film's bars,
interlacing and pixel shape once, for every decode of the bake.

**Dots are placed by a search.** The pattern dither spent sixteen picks a
colour from a fixed 8 by 8 threshold, blind to the pixels next door. The
core's dot search starts from the nearest colours and moves pixels until the
tile, blurred in linear light, sits closest to the film.

**A slot is redrawn when it looks wrong.** The redraw threshold compared the
film with the tile before its dots. It now compares what the console shows,
by the same blurred look plus a tenth of the per-pixel distance, and a
quarter of the worst 4 by 4 patch counts too.

Against the old encoder, with the fixes to fades above included. Each
cartridge is scored against the film as its own baker decoded it, in full
colour, so the better reading of the film's colours is not counted:

| Film | Blurred error | Per-pixel error | Tiles |
|---|---:|---:|---:|
| Synthetic | -36.4% | -51.6% | +12.4% |
| Sintel trailer | -40.7% | -38.8% | +1.1% |
| Popeye | -13.1% | -18.1% | +10.0% |
| Bhagoria dance | -26.1% | -20.9% | -6.9% |
| Hong Kong | -31.5% | -40.8% | +9.3% |
| Bird | -17.9% | -16.9% | +0.7% |
| Mean | -27.6% | -31.2% | +4.4% |

A two-second window baked in 119 to 127 seconds and now takes 33 to 61.

Three settings were measured and left out:

- A lighter per-pixel share in the dot search, 0.03: another 2.3% less
  blurred error for 8.3% more per-pixel error.
- Judging the redraw on the tile before its dots: a dark fade stayed on
  stale tiles, and Sintel's blurred error rose 22%.
- Charging colour error less on the cheaper rungs, which is how the ladder
  used to save tiles. Full colour weight looked closer for slightly fewer
  tiles at both `q17` and `q30`.

So the ladder has one lever down to `q30`, the redraw threshold, up to 0.012, and holds frames below that. Its costs were measured again and the
tier file moved to version 5, so a film settled before this is measured
again. The picture has been checked in the encoder's own model; nothing in
the player changed.

## The blurred error averages light

The family's blurred error now runs its low-pass on linear light and takes
the Oklab error after it. Run on Oklab values, it read a dither of black and a
dark level as darker than it looks, and on the Master System and Game Gear
regression clips it scored a flat grey of the wrong brightness above a
correct dither in every dark scene. The denoise search here scores with it,
so a bake can now pick a different denoise than before. The dither figures
in the entry below were measured with the old blur. Measured again with the
new one, dither on against off moves blurred error between -1.0% and +0.7%
across the six films, a tie where the old blur called it a loss on all six,
and displayed error still rises. It stays off by default.

## Denoise and dither, measured on six films

Every rung of the ladder ran with no denoise. The quality search now
measures the strength on the film: it encodes a two-second window from the
middle of the film at 0, 1, 2 and 4, scores each against the undenoised
source with the family's blurred error, and takes the best, a near tie going
to the setting that spends fewer tiles. On the regression set it picks 1 for
the Popeye cartoon, 1.7% lower error with fewer tiles, and 0 for the other
five, where every strength above 0 loses. One fixed strength would have been
wrong for five films out of six.

Every bake now also reports the blurred error. With it, dither loses on all
six films: displayed error 5% to 33% higher, blurred error 0.2% to 5% higher,
and more tiles on every one. It stays off by default, and the owner's verdict
on the rendered sheets decides it.

## Six films on every test run

Every encoder change here was judged on whatever clip was at hand. The
regression set now bakes six films of different kinds on every test run: a
synthetic picture, 3D animation, a hand-drawn cartoon, live action, animals
and people, the same films the Master System player uses. Each holds a
displayed-error ceiling and a tiles-a-second ceiling, set 15% above what it
measured. A golden test pins the encoder on a clip built in memory, within
0.5%, and fails on a tolerance change from 0.0005 to 0.0007.

## A corrupt stream stops on red

The player trusted every frame's run count and run lengths, so a corrupt
stream wrote wherever its bytes pointed and looped as long as they said. Each
frame is now checked against the movie's grid and its largest frame before it
is drawn. The reference bake peaks at 61 runs in a frame and nothing in the
encoder caps runs below 280, so a check inside the write loop could have cost
blanking time the budget does not have. The check reads only ROM, and it runs
for the next frame after the frame's VRAM writes. A cartridge whose first
frame claims 65,535 runs turns red in geolith; the good cartridge plays as
before.

The cartridge also gained the controls the family requires: Start stops on a
black screen and plays again from the beginning, Up turns sound on and off
with a MUTE marker on the panel, and diagnostics move to Select. A pauses, as
before. The panel's total time is rounded to the nearest second, so a
295-frame film at the vblank rate reads 00:05 rather than 00:04, and a subtitle row narrower than
the screen no longer reads past its end.

geolith kept its NVRAM between captures, so one cartridge could reach its
first frame at different times on different runs. Captures now start from a
fresh save directory. None of this has run on a board.

## The timing gate reads the whole player

The VRAM write check walked one object at a time and stopped at every call
and return, so a write in one function followed by a write in the function
it called, returned to or jumped into was never measured. It also skipped
the audio object.

It now reads all five objects together, disassembled with relocations so an
unlinked `jsr` names its callee, and walks them as one program through the
family's shared walker, the same one the Master System player's gate uses.
Of the 180 write pairs it measures, 30 cross a section or an object. All of
them clear the floor: the tightest data-to-data and data-to-address pairs
are 20 cycles against 12 and 16, the same figure as before. The gate also
runs in CI now, after the end-to-end cartridge build.

## The BIOS drew its logo from film tiles

The cartridge header asked the BIOS to draw its own boot logo. ngdevkit's
link script sets the eye-catcher byte at 0x114 to 0, "done by BIOS", unless
the project overrides it, and this one never did. That mode draws the logo
from fixed sprite tiles in the cartridge's C-ROM, and here every one of those
slots holds a film tile. Before the film, the screen showed a band of
noise and a scrambled text line.

No earlier check saw it. The MAME captures started the clip after boot, and
the demo window starts twenty seconds in. A headless geolith run through
`fmvcore.libretro` sampled the whole boot and showed it at once.

The link now sets the mode to 2, none, and the build fails if the header byte
reads anything else. Before the change, frames 360 and 720 showed the
noise and frame 1,200 the film; after it, frame 360 already shows the film.
Captured in geolith with the Universe BIOS. Not yet run on
a board, and a board run with the stock AES BIOS is the check that settles
it.

## Blanking was 40 lines, not 24

The player treated line-counter values 0x100 to 0x1EF as drawn, 240 lines,
so it counted 24 blank lines and budgeted 18,432 cycles a frame. The visible
picture is 224 lines. MAME's screen is 264 lines visible from 0x010 to 0x0EF,
with the line counter at the screen line plus 0x100, wrapping to 0xF8, and
geolith shows the same 224 lines. So the 16 top-border lines, counter 0x100
to 0x10F, are blank too, and the window is 40 lines, 30,720 cycles.

The budget is now 39 of those lines, 29,952 cycles, leaving out 0x10F,
during which the video chip prepares the first visible line. Nothing in the
player waited on the old figure: `wait_vblank` already started at the
beginning of blanking, and the budget was only reported. What changed is
the overrun counter, which no longer counts the top border as late, and
what the larger window allows: a full palette set, about 17,900 cycles, now
fits in one window on its own. Whether it also fits beside a keyframe's
rewrite of all 280 slots decides whether an epoch can use all 240 palettes
instead of half of them, and that is the next measurement. Not yet run on
a board.

## A blank screen that was not the library's fault

The integration guide told a developer how to package a cartridge by hand,
and the steps were wrong. The containers take a single program ROM holding
the fixed megabyte followed by every switchable bank, which is how this
repository's own build writes it. An ngdevkit project builds those as two
files. The steps copied the first and never mentioned the second.

The result is a cartridge that boots, plays its soundtrack, and shows a
blank screen, because the movie's command stream was never in it. Every
part looks healthy: the ROM images are all present and correct sizes, the
sound driver is byte-identical to the one that works, and the cartridge
runs to completion and returns to the caller's screen on time.

Two things made this expensive to find.

The acceptance check could not see it. It asserted that the caller's screen
settles after the cutscene and no longer matches any frame of the movie. A
screen that never drew passes both. The check now captures mid-playback and
requires a movie frame to be on screen, which is the assertion whose absence
allowed a broken guide to be called proven.

And the first diagnosis was wrong. The blank was blamed on the audio path,
because the failing run had sound and the working ones did not. The working
ones were also packaged by a different tool, and that was the variable. Six
experiments were run before anyone compared the two cartridges directly, at
which point every ROM region turned out identical and the fault had to be
outside the cartridge. Diffing the artifacts is cheaper than reasoning about
them, and it should have come first.

The steps are gone. The bundle carries a script that assembles the ROM set,
so the part that is easy to get wrong is not asked of anyone.

## Three registers that cannot be read

Splitting the renderer into a library meant it had to give the machine back,
so `fmv_open` saved the LSPC mode, the fix-source latch and the palette-bank
latch, and `fmv_close` wrote them back. That is the obvious shape and it is
wrong: none of the three can be read.

| Register | What a read returns |
|---|---|
| `0x3A001B` fix source, `0x3A001F` palette bank | MAME maps the whole `0x3A0000` range to a handler documented as returning the last word on the bus, "almost always the opcode of the next instruction due to prefetch". geolith has no read case for the range at all |
| `0x3C0006` LSPC mode | The raster line counter. geolith's own comment gives the layout: line counter in bits 15 to 7, the 60/50 Hz flag in bit 3, the auto-animation counter in bits 2 to 0 |

So every movie was writing a prefetched opcode into two latches on its way
out, and a raster-derived word into the register whose high byte is the
auto-animation speed. A caller that never touched those registers still got
them scrambled, which is worse than not restoring them at all.

The fix is to stop pretending. The four values live in `fmv_options` now,
defaulted to what a plain cartridge uses, and `fmv_close` writes what the
caller declared. The requirement changed with it: the library restores the
state you name, not the state it found.

What made this findable was building the acceptance test rather than the
feature. The host tests that came out of it model the latches the way the
board does, with no read path at all, so the original code no longer
compiles against them:

```
fmv.c:217:23: error: use of undeclared identifier 'REG_CRTFIX'
```

A stub that let a read succeed would have let the defect pass.

## A verification gate that was guessing

The MAME check returned 1.5658, 1.5929, 1.5696 and 27.8718 on four
consecutive runs of a cartridge that had not changed. The last one is a
failure, and any of them would have been reported as the number.

Two separate causes, one found and one only cornered.

The matcher took the best-scoring frame by `argmin` and reported it with no
measure of how much better it was than the next. A movie repeats each source
frame about two and a half times and holds still for long stretches, so
several frames score within noise of each other. `measure_drift.py` already
carried a guard for exactly this; the tool the build gate runs did not. It
now sets aside the run of identically scoring frames around the best, finds
the closest genuine rival, and refuses rather than choosing when the margin
is under `--min-separation`. On the reference clip the match wins by 7.83 of
255.

The capture itself was also varying. Giving MAME a real render target with
`-window -nomaximize` stopped it, and twenty-odd consecutive runs have agreed
since, against four different readings in four before. That is evidence, not
a mechanism, and it is recorded as such: the emulation is deterministic, so
what varied was which rendered frame reached the snapshot, and no reading of
MAME's source has been done to confirm it.

## One ladder cannot price every film

The rungs are priced by a single table of relative costs, and measurement says
that table cannot be right for everything. What a colour reduction saves
depends on what is on screen, and it varies enough to swamp the ladder.

Four rungs, baked on the animated reference film and on a grainy live-action
broadcast sequence, each cost expressed against `q01` on the same clip:

| Rung | Animation | Live action | What the ladder says |
|:-----|----------:|------------:|---------------------:|
| `q01` | 1.000 | 1.000 | 1.000 |
| `q09` | 0.620 | 0.895 | 0.809 |
| `q17` | 0.426 | 0.752 | 0.654 |
| `q25` | 0.297 | 0.557 | 0.489 |

The ladder sits between the two, which means it is wrong in both directions at
once. On animation it charges 53% more for `q17` than the rung actually costs,
so the plan promises less runtime than the cartridge has and picks a lower rung
than it needs to. On live action it charges 13% less than the rung costs, so
the plan promises runtime that is not there.

The reason is visible in the mechanism. Cheaper rungs save by letting more
tiles quantise alike, and film grain perturbs almost every tile whatever the
palette precision, so there is far less to collapse. The saving is a property
of the content, not of the setting.

Two things followed. `--quality auto`, since removed, said this about itself in
the plan it printed, rather than presenting a number it could not support. And a bake that
overruns fails instead of shipping a cartridge that silently stops tracking the
source, so the optimistic direction costs a wasted bake rather than a bad cart.

The measured path has none of this problem. `--quality search` bakes from `q01`
down and takes the first rung that fits, so it never consults the table at all.

## The ladder is a frontier, and now it is checked

The claim above, that no rung costs as much as another while looking no
better, went untested for most of this project's life.
[`sweep_ladder.py`](tools/scripts/sweep_ladder.py) bakes one window at every
reachable rung and checks it. Each bake gets the whole tile budget for a short
window so the rate controller never engages and every rung reports its natural
cost rather than what a controller squeezed it into.

On a 45 second window, 34 rungs measured: cost falls monotonically, error
rises monotonically, and **no rung is dominated**. The claim holds.

The same sweep found two defects that the declared costs had been hiding.

**The frame-hold rungs were costed optimistically.** Calibration anchors the
ladder onto the source's own cost curve, and all three anchors were chroma
values at hold 1, so the hold rungs were extrapolated rather than measured.
Every chroma rung came out conservative by 2% to 9%, which is the safe
direction. Every hold rung came out optimistic:

| Tier | Planner implied | Measured | Planner was |
|---|---:|---:|---|
| q30 | 0.652 | 0.618 | 5.1% conservative |
| q32 | 0.521 | 0.568 | 9.0% optimistic |
| q33 | 0.444 | 0.503 | 13.3% optimistic |
| q34 | 0.395 | 0.480 | 21.6% optimistic |
| q35 | 0.350 | 0.441 | 26.0% optimistic |

Optimistic is the direction that hurts: the planner promises runtime the
cartridge cannot hold, the dictionary reaches its cap, and the last minutes
freeze. A fourth anchor now sits on a hold rung, so that range is measured
rather than guessed. It is skipped on a source too slow for the hold to drop
any frame, where it would measure nothing.

**A rung was being offered that could never be baked.** For a 24 fps source
`q31` holds each frame for two refreshes, which still shows every frame the
source had, so it saves no tiles and the baker refuses it outright. The
planner listed it as fitting anyway. `survey` and `select` now take the
source's frame rate and leave out rungs the baker would refuse.

Correcting both moved the choice for the reference film from `q17` to `q16`
without trimming a second.

**The exchange rate is not uniform, and that is what sets the step count.**
Measured across the ladder, a step at the top saves about 4,100 tiles for
0.00001 error, while a step at the bottom saves about 1,900 for 0.00026: a
65x spread. Steps near `q01` are nearly free in quality, steps near `q30`
are not. A ladder with uniform percentage steps would be too fine at the top,
where nothing visible changes, and too coarse at the bottom, where each step
costs the most.

**Calibration accuracy comes from window count, not sample length.** A
feature varies enormously in difficulty from scene to scene, so a handful of
windows lands wherever it happens to land. Measured against a known full
bake, 3 windows read 0.62 times the true rate, 6 read 1.58, and 12 read
0.91, while total sampled time barely mattered. Coverage of the content is
what converges. The default of 24 short windows lands within a percent, for
72 seconds of sampling.

<details>
<summary><strong>Per-scene palettes, rate control, and colour</strong></summary>

<br>

## What did not work

Negative results, kept because they cost real time to find.

**Frame blending.** The error metric ranked it the strongest lever
available, cutting error from 23.33 to 9.11 at a fixed frame hold. On the
cartridge it reads as a smear and was rejected on sight. The metric scores a
blended frame as closer to the source sequence, because an average of the
surrounding frames genuinely is closer by that measure than a stale frame
is, while the eye reads the same average as an artifact. Removing it made
the picture sharper *and* the movie slightly longer, since the blend was
adding tiles.

**Motion masking.** Raising the error budget where the picture moves is
sound in a codec with residuals, and is roughly what Angel Studios did by
degrading backgrounds in busy scenes. Across factors from 20 to 3000 the
tile count here did not move by one entry while error rose fourfold. A
deferred correction still has to point at a tile, so the tile is interned
later regardless, just against a picture that has drifted further.

**A narrower raster.** Real cartridges run 304 or 288 pixels wide instead of
320, and dropping 32 columns removes a tenth of the slots, so a tenth of the
tile budget looked like it should come back. Blanking the outer 16 pixels on
each side of a 40 second window moved the tile count from 35,136 to 35,779:
it went *up*. Blanking the same 32 pixels down the middle instead took it to
30,098. The same area is worth 14% of the dictionary in the centre and less
than nothing at the edges, because cost follows novel detail and framing puts
the detail in the middle. A narrower raster buys a smaller picture and no
budget, so width stays at 320.

**Flip deduplication.** 67 saved tiles out of 81,044. Exact 16x16 mirrors
essentially do not occur in photographed or rendered material.

**Compressing the command stream, and auto-animation.** Both save stream
bytes. The stream used 4.5 MB of 8 MiB, so stream bytes are not scarce.

**Palette-only fades.** Across a whole movie, 35.7% of frames change at all
and only 4.6% of those are explained by a single global brightness scale.

**Sprite-position motion compensation.** The grid tiles the raster, so
moving a sprite shifts a whole 16 pixel column, and content almost never
pans by exactly one tile.

**Near-duplicate merging in the dictionary.** The obvious attack on the
binding constraint, and it does not pay. At thresholds fine enough to be
imperceptible it collapses 1 to 3% of the dictionary; only signatures coarse
enough to visibly destroy detail reach 48%. Tiles genuinely differ.

**A richer tier than `q17` on this film.** Every rung is a row of settings
rather than something to build, and all 34 reachable ones bake, so this was
only ever a question of which to ship. Baked full length, `q16` fits easily
at 82% of the C-ROM with the dictionary never full, and returns nothing for
it: `displayed_error` is identical to six decimals and `mean_error` is 4.9%
worse, for 12,697 more tiles.

The reason is the rate controller rather than the cartridge. Its multiplier
is capped at 4096, and `q16` pinned it there while `q17` peaked at 314. The
richer tier spends faster, the controller ratchets up to compensate, runs out
of room to tighten, and hands back later exactly what the tier bought early.
With 18% of the C-ROM still free, the binding constraint at the top of the
ladder is the controller's ceiling, not character ROM.

**Dithering the source before quantisation.** No measurable effect, because
the banding comes from the 15 colours a tile may use rather than from the
15-bit colour word. Dithering inside palette assignment would be the real
lever and has not been built.

Two measurement traps also worth recording. Counting the *number* of slots
that differ is useless as a scene-cut test on photographed material, where
grain perturbs nearly every slot every frame: it fired on 22% of all frames,
and each false cut rewrote all 280 slots. And a metric that averages the
error of tiles the encoder *wrote* improves whenever the encoder skips more
work, so it rewards doing less; the fidelity number here charges every slot
of every frame against the true source frame instead.

### Ordered dithering, which costs nothing and changes nothing

Gradient blocking is visible on flat areas, and dithering the source before
quantisation does nothing about it, because the banding comes from the fifteen
colours a tile may use rather than from the colour word. Dithering where pixels
are matched to a palette is the version that could work, and the dictionary
rules out the obvious form of it. Error diffusion makes a tile's output depend
on its neighbours, so two identical source tiles stop quantising alike and stop
interning as one, which spends the C-ROM the whole design is short of.

An ordered threshold has neither problem. The matrix is 8x8 and a tile is
16x16, so the field depends only on where a pixel sits inside its own tile and
still runs continuously across tile boundaries. It is built as a second-nearest
palette entry and a blend fraction beside the nearest one already precomputed
per palette and colour, and it is live behind `--dither`.

The interning worry was unfounded, and measurably so. On a 30-second window at
`q17` the dictionary moved from 54,250 tiles to 54,192, which is 0.11% and in
the cheaper direction. Identical tiles still collapse to one entry, which the
tests pin directly rather than inferring from the count.

It also does not help. Per-pixel error rose 0.6% and `displayed_error` rose
12.3%, which is what a metric that ranks noise harshly is expected to say about
added noise and is not on its own a verdict. The verdict is that at 7x zoom on
the closing card and on the opening sky, the dithered and undithered frames are
not distinguishable. The reason is visible in the mechanism: palettes are
refitted every epoch against the tiles actually on screen, so in a flat region
the nearest entry is already close, the blend fraction sits near zero, and the
threshold almost never fires. The dither has little left to do because the
palette fitting already did it.

So it ships off. The flag stays because the cost is zero and a source with
harsher gradients than this one may yet want it, but nothing here argues for
turning it on, and a knob that is on by default should have evidence behind it.

## Where the emulators disagree, and who wins

- **Program-ROM banking.** MAME masks the bank register with `0x07`, giving
  8 banks of 1 MiB, which matches the three-bit latch on the board. geolith
  derives its mask from the ROM size and allows up to 8 bits. A stream
  needing more than 8 banks works in geolith and reads the wrong bank on
  hardware, so the baker enforces MAME's limit.
- **C-ROM banking does not exist**, as the README's [ceilings table](README.md#hardware-ceilings) records.
  Both emulators agree by omission: neither implements it on any board.

</details>

<details>
<summary><strong>Prior art the design draws on</strong></summary>

<br>

- **Resident Evil 2 on the Nintendo 64.** Angel Studios fit a two-CD, 1.2 GB
  game into 64 MiB with 15 minutes of video in a 24 MiB budget, a 165:1
  ratio, decoded in software with no video hardware. Chroma subsampling is
  the technique this project inherits, as the chroma weight on the shared
  Oklab metric.
  [Modern Vintage Gamer](https://www.youtube.com/watch?v=BaX5YUZ5FLk),
  [Hackaday](https://hackaday.com/2026/02/03/how-resident-evil-2-for-the-n64-kept-its-fmv-cutscenes/),
  [Angel Studios postmortem](https://www.gamedeveloper.com/programming/postmortem-angel-studios-i-resident-evil-2-i-n64-version-)
- **RoQ**, used by The 11th Hour and Quake III: a motion-compensating vector
  quantizer with per-frame codebooks capped at 256 entries, so a bounded
  number of new fragments enter per frame. This is the shape of the baker's
  tile dictionary with a per-frame cap.
  [MultimediaWiki](https://wiki.multimedia.cx/index.php/RoQ)
- **Bad Apple on the Neo Geo** by HPMAN: 320x224, 13,167 frames, about four
  minutes in roughly 3 MB. One bit and one palette, so tile dedup is
  best-case, but it proves tile-streamed video with synced audio on real
  hardware. [yAronet](https://www.yaronet.com/topics/188010-bad-apple-demo-datlibdatimageneosoundbuilder)

</details>

## It plays on a board

The build carrying both of this session's timing fixes has run from a NeoSD
flash cart on a real AES and a real MVS, full length, with no defect seen.
That closes the question the project could not answer for its whole life, and
it is written up with its limits under
[On real hardware](README.md#on-real-hardware).

## What is left

Gradient blocking was answered, though not the way the entry expected; what
the ordered threshold turned out to be is written up under
[What did not work](#what-did-not-work). The changes [AGENTS.md](AGENTS.md)
lists ran on a board on 2026-10-17 with no defect seen. The dither default was
settled on 2026-11-02: it is on, through sixteen pattern picks, because every
default in the family is the best picture.

## Standing rules for this project

Requests that outlive any single change.

- **Nothing hardcoded that the source can decide.** Hardware limits are
  fixed; anything else is measured. The audit of which is which is under
  [How the picture is judged](README.md#how-the-picture-is-judged), and the values the
  reference bake derived are under [The reference cartridge](README.md#the-reference-cartridge).
- **The code never trims.** Shortening a film is the owner's decision and
  not the baker's. A source that fits nowhere is refused with the exact
  figure that would have to come out, and a source too long for the voice
  ROM gives up sample rate rather than its tail. No path shortens a movie
  to make it fit, and tests hold that.
- **Extract the maximum quality the hardware allows,** losing only what a
  viewer cannot perceive. Every lever that was tried and failed is under
  [What did not work](#what-did-not-work), so it is not tried twice.
- **Give the decision to the operator.** The plan prints every rung with its
  exact overshoot so trimming stays a choice made with numbers in view.
- **Motion blur stays out.** Revisiting it was considered and declined. It
  cannot help the blocking, which has spatial causes, and blending at full
  frame rate reads as a smear. The only defensible case would be shutter
  blending at `frame_hold > 1`, which no current bake uses.
- **Judge picture quality by eye, not by the metric.** `displayed_error`
  ranked frame blending the strongest lever available and it looked awful on
  the cartridge. Numbers decide cost; a person decides quality.
- **Verify deep frames from the on-screen counters.** See
  [A verification gate that was guessing](#a-verification-gate-that-was-guessing). Reporting a regression that a stale capture
  invented happened twice in one session.
