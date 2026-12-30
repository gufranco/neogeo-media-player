#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
WORK="${WORK:-$PWD/build/example}"
PREVIEW="${PREVIEW:-$PWD/build/preview.mkv}"
ROM_DIR="${ROM_DIR:-$WORK/cutscene/build/rom}"
TOOLCHAIN_IMAGE="${NEOGEOMEDIA_TOOLCHAIN_IMAGE:-neogeo-media-player-toolchain}"
OPEN_BIOS="/usr/share/ngdevkit/aes.zip"
BIOS_ZIP="${BIOS_ZIP:-}"
BIOS_OPTION="${BIOS_OPTION:-asia}"
BOOT_FIELDS="${BOOT_FIELDS:-600}"
SECONDS_AFTER="${SECONDS_AFTER:-10}"
FIELDS_A_SECOND=59

for tool in mame docker ffprobe uv; do
    if ! command -v "$tool" >/dev/null; then
        echo "$tool not found on PATH" >&2
        exit 1
    fi
done
for required in "$ROM_DIR/ngdevkit.zip" "$ROM_DIR/neogeo.xml" "$PREVIEW"; do
    if [[ ! -f "$required" ]]; then
        echo "missing $required; build the example first" >&2
        exit 1
    fi
done

STAGE="$(mktemp -d -t cutscene-verify-XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/roms" "$STAGE/hash" "$STAGE/shots"
SHOTS="$STAGE/shots"

if [[ -n "$BIOS_ZIP" ]]; then
    cp -f "$BIOS_ZIP" "$STAGE/roms/aes.zip"
else
    docker run --rm --platform linux/amd64 "$TOOLCHAIN_IMAGE" cat "$OPEN_BIOS" > "$STAGE/roms/aes.zip"
fi
cp -f "$ROM_DIR/ngdevkit.zip" "$STAGE/roms/"
cp -f "$ROM_DIR/neogeo.xml" "$STAGE/hash/"

FILM_FIELDS="$(ffprobe -v error -count_packets -select_streams v:0 \
    -show_entries stream=nb_read_packets -of csv=p=0 "$PREVIEW")"
FIELDS=$((BOOT_FIELDS + FILM_FIELDS * 2))
SECONDS_TO_RUN=$((FIELDS / FIELDS_A_SECOND + SECONDS_AFTER))

echo "[run] title, play, skip, result, replay: a film of $FILM_FIELDS fields"
if ! SDL_VIDEODRIVER=dummy STORY_BOOT_FIELDS="$BOOT_FIELDS" STORY_FILM_FIELDS="$FILM_FIELDS" \
        mame aes -bios "$BIOS_OPTION" -cart ngdevkit \
        -rompath "$STAGE/roms" -hashpath "$STAGE/hash" -snapshot_directory "$SHOTS" \
        -cfg_directory "$STAGE/cfg" -nvram_directory "$STAGE/nvram" -inipath "$STAGE" \
        -noreadconfig -video none -sound none -window -nomaximize -nothrottle -skip_gameinfo \
        -autoboot_delay 0 -autoboot_script "$HERE/story.lua" \
        -seconds_to_run "$SECONDS_TO_RUN" >"$STAGE/mame.log" 2>&1; then
    cat "$STAGE/mame.log" >&2
    echo "FAIL: MAME did not run the cartridge" >&2
    exit 1
fi
for shot in title playing skipped replaying finished still; do
    if [[ ! -s "$SHOTS/$shot.png" ]]; then
        cat "$STAGE/mame.log" >&2
        echo "FAIL: the run took no picture of: $shot" >&2
        exit 1
    fi
done

if [[ -n "${KEEP_SHOTS:-}" ]]; then
    mkdir -p "$KEEP_SHOTS"
    cp -f "$SHOTS"/*.png "$KEEP_SHOTS/"
fi

shows_the_film() {
    uv --project "$ROOT/tools" run python "$ROOT/tools/scripts/verify_capture.py" \
        --capture "$SHOTS/$1.png" --preview "$PREVIEW" \
        --overscan 0 --max-mean-error 8 --min-separation 0 >/dev/null 2>&1
}

for shot in playing replaying; do
    if ! shows_the_film "$shot"; then
        echo "FAIL: $shot, the screen matches no frame of the film" >&2
        exit 1
    fi
done
echo "the film is on screen after Start, both times"

for shot in title skipped finished; do
    if shows_the_film "$shot"; then
        echo "FAIL: $shot, the screen still matches a frame of the film" >&2
        exit 1
    fi
done
echo "nothing of the film is left on the game's own screens"

if cmp -s "$SHOTS/title.png" "$SHOTS/skipped.png" || cmp -s "$SHOTS/skipped.png" "$SHOTS/finished.png"; then
    echo "FAIL: the title, a skipped film and a finished one look the same" >&2
    exit 1
fi
echo "the game says whether the film was skipped or finished"

if ! cmp -s "$SHOTS/finished.png" "$SHOTS/still.png"; then
    echo "FAIL: the screen kept changing after the film returned" >&2
    exit 1
fi
echo "the game's screen is stable after the film"

echo "PASS"
