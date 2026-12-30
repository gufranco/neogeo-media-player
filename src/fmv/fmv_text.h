#ifndef FMV_TEXT_H
#define FMV_TEXT_H

#include <stdint.h>

#include "fmv_glyphs.h"
#include "hw.h"

static inline void fix_poke(uint16_t col, uint16_t row, uint16_t tile)
{
    vram_poke((uint16_t)(VRAM_FIX + col * FIX_ROWS + row),
              (uint16_t)((FIX_PALETTE << 12) | (tile & 0x0FFF)));
}

static inline void fix_clear_rows(uint16_t first, uint16_t rows)
{
    for (uint16_t col = 0; col < FIX_COLS; col++) {
        for (uint16_t row = 0; row < rows; row++) {
            fix_poke(col, (uint16_t)(first + row), FIX_TILE_BLANK);
        }
    }
}

#endif
