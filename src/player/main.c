#include <stdint.h>

#include "fmv.h"
#include "fmv_play.h"
#include "fmv_watch.h"
#include "hw.h"
#include "movie_data.h"

#define CORRUPT_RED     0x4F00u
#define REFUSED_BLUE    0x100Fu
#define RASTER_WIDTH    320u
#define RASTER_HEIGHT   224u
#define TILE_PIXELS     16u
#define RESTART_BUTTONS (FMV_PAD_A | FMV_PAD_B)

static void clear_vram(void)
{
    vram_fill(VRAM_SCB1, VRAM_LOWER_WORDS, 0);
    vram_fill(VRAM_SCB2, VRAM_UPPER_WORDS, 0);
}

static void clear_reserved_palettes(void)
{
    volatile uint16_t *target = PALRAM;
    uint16_t reserved = (uint16_t)(MOVIE_PALETTE_BASE * PALETTE_WORDS);

    while (reserved--) {
        *target++ = 0;
    }
    PALRAM[PALRAM_BACKDROP] = 0;
}

static void halt_on(uint16_t colour)
{
    PALRAM[PALRAM_BACKDROP] = colour;
    for (;;) {
        wait_vblank();
        watchdog_kick();
    }
}

static void wait_for_restart(void)
{
    fmv_buttons before = fmv_read_buttons();

    for (;;) {
        fmv_buttons now = fmv_read_buttons();
        fmv_buttons pressed = fmv_newly_pressed(now, before);

        if ((pressed.pad & RESTART_BUTTONS) || (pressed.status & FMV_START)) {
            return;
        }
        before = now;
        wait_vblank();
        watchdog_kick();
    }
}

static void centre(fmv_options *options, const fmv_movie *movie)
{
    options->left_pixel = (uint16_t)((RASTER_WIDTH - movie->grid_cols * TILE_PIXELS) / 2u);
    options->top_line = (uint16_t)((RASTER_HEIGHT - movie->grid_rows * TILE_PIXELS) / 2u);
}

int main(void)
{
    fmv_options options = fmv_defaults();

    options.loop = 1;
    centre(&options, &fmv_movie_data);
    clear_vram();
    watchdog_kick();
    clear_reserved_palettes();
    for (;;) {
        switch (fmv_watch(&fmv_movie_data, &options)) {
        case FMV_CORRUPT:
            halt_on(CORRUPT_RED);
            break;
        case FMV_REFUSED:
            halt_on(REFUSED_BLUE);
            break;
        case FMV_FINISHED:
        case FMV_SKIPPED:
        default:
            wait_for_restart();
            break;
        }
    }
}
