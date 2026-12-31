# Cutscene example

A minimal game that plays a movie and carries on. It exists to prove one
claim: that a developer can take the folder the baker emits, drop it into
a project they already have, and get their machine back afterwards.

It is built the way a developer would build it. [`build.sh`](build.sh)
fetches a stock [ngdevkit-examples](https://github.com/dciabrin/ngdevkit-examples)
project at a pinned commit, copies the emitted bundle in, applies the
edits the bundle's own guide asks for, and runs the project's own `make`.
Nothing in this directory patches a linkscript, and nothing edits a file
the baker emitted. The only files touched are the project's `Makefile`
and its `rom.mk`, which is what those files are for.

## What it does

1. Selects palette bank 0, uploads its own palette and draws its title screen.
2. Waits for Start, then plays the cutscene with `fmv_play`, skippable on
   any button or Start.
3. Draws its title screen again, reporting whether the cutscene finished,
   was skipped, was damaged or did not fit.
4. Waits for Start to play it again.

Step 3 is the part that matters. It writes fix tiles and nothing else: no
palette upload, no register setup, no re-initialisation of any kind. If
the library had left the fix source, the palette bank or the LSPC mode
anywhere other than where the caller put them, the title screen would
come back wrong or not at all.

## Building it

```bash
uv --project tools run python -m neogeomedia.cartridge my-film.mkv \
    --quality q17 --duration 30 --bake-only \
    --preview build/preview.mkv --bundle build/bundle

make example
```

`make example` runs [`build.sh`](build.sh) in the pinned toolchain image as
the calling user, and the cartridge lands in `build/example/cutscene/build/rom/`.
A movie baked with sound brings its own sound driver, and `make example
FMV_AUDIO=no` leaves that driver out. `make example FMV_MENU=yes` gives the
viewer the cartridge's menu and transport while the cutscene plays.

## Checking it

```bash
bash examples/cutscene/verify.sh
```

That plays the whole story in MAME with no window and no sound: title, play,
skip, result, replay, result. [`story.lua`](story.lua) presses the buttons and
takes a picture at each step, and the script fails unless

- the movie is on screen after Start, both times,
- none of the movie is left on the game's own screens,
- a skipped cutscene and a finished one say so, and
- the last screen stays still.

It runs on the open source BIOS that ships in the toolchain image, so it needs
none of yours, and CI runs it on every push. `BIOS_ZIP` and `BIOS_OPTION`
point it at another BIOS, `PREVIEW` at another movie, and `KEEP_SHOTS` names a
folder to keep the pictures in. It checks the build without the menu, since
with the menu A pauses the movie rather than skipping it.

## What it does not cover

The game sends the sound commands and carries the movie's driver, but the
soundtrack itself is not in the set the check plays. ngdevkit packs every
voice ROM for the wrong half of the sound chip, so a game you want to hear is
packed with the bundle's own script:

```bash
bash build/bundle/package/package.sh \
    build/example/cutscene/build/rom ngdevkit cutscene
```

MAME is not a Neo Geo. What the check proves is that the library gives the
screen back, not that a board accepts every write.
