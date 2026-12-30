#include "fmv_menu.h"

#include "fmv_text.h"
#include "hw.h"
#include "timeline.h"

#define MENU_LAST_ROW   29
#define MENU_ROWS       5
#define MENU_TOP_ROW    (MENU_LAST_ROW - MENU_ROWS + 1)
#define MENU_COLS       40

#define MENU_EDGE_ROW   MENU_TOP_ROW
#define MENU_BAR_ROW    (MENU_TOP_ROW + 1)
#define MENU_TEXT_ROW   (MENU_TOP_ROW + 3)

#define MENU_MARGIN     2
#define MENU_BAR_COL    MENU_MARGIN
#define MENU_BAR_CELLS  (MENU_COLS - MENU_MARGIN * 2)

#define MENU_ICON_COL   MENU_MARGIN
#define MENU_SPEED_COL  (MENU_ICON_COL + 2)
#define MENU_CLOCK_CELLS 5
#define MENU_TOTAL_COL  (MENU_COLS - MENU_MARGIN - MENU_CLOCK_CELLS)
#define MENU_SLASH_COL  (MENU_TOTAL_COL - 2)
#define MENU_ELAPSED_COL (MENU_SLASH_COL - 1 - MENU_CLOCK_CELLS)
#define MENU_MUTE_COL    (MENU_SPEED_COL + 3)
#define MENU_MUTE_TEXT   "MUTE"

static void draw_digit(uint16_t col, uint16_t row, uint8_t digit)
{
    fix_poke(col, row, (uint16_t)(FIX_TILE_DIGIT0 + digit));
}

static void draw_clock(uint16_t col, uint16_t row, uint32_t seconds)
{
    uint8_t digits[TIMELINE_CLOCK_DIGITS];

    timeline_clock(seconds, digits);
    if (digits[0] != 0u) {
        draw_digit((uint16_t)(col - 1u), row, digits[0]);
    }
    draw_digit(col, row, digits[1]);
    draw_digit((uint16_t)(col + 1u), row, digits[2]);
    fix_poke((uint16_t)(col + 2u), row, FIX_TILE_COLON);
    draw_digit((uint16_t)(col + 3u), row, digits[3]);
    draw_digit((uint16_t)(col + 4u), row, digits[4]);
}

static uint16_t glyph_for(char code)
{
    if (code >= '0' && code <= '9') {
        return (uint16_t)(FIX_TILE_DIGIT0 + (code - '0'));
    }
    if (code >= 'A' && code <= 'Z') {
        return (uint16_t)(FIX_TILE_A + (code - 'A'));
    }
    switch (code) {
    case '%':
        return FIX_TILE_PERCENT;
    case '.':
        return FIX_TILE_DOT;
    case '-':
        return FIX_TILE_DASH;
    case '/':
        return FIX_TILE_SLASH;
    case ':':
        return FIX_TILE_COLON;
    default:
        return FIX_TILE_PANEL;
    }
}

static uint16_t draw_text(uint16_t col, uint16_t row, const char *text)
{
    while (*text != '\0') {
        fix_poke(col++, row, glyph_for(*text++));
    }
    return col;
}

static uint16_t state_glyph(transport_state state)
{
    switch (state) {
    case TRANSPORT_PAUSE:
        return FIX_TILE_PAUSE;
    case TRANSPORT_FORWARD:
        return FIX_TILE_FORWARD;
    case TRANSPORT_REWIND:
        return FIX_TILE_REWIND;
    case TRANSPORT_PLAY:
    default:
        return FIX_TILE_PLAY;
    }
}

void fmv_menu_hide(void)
{
    fix_clear_rows(MENU_TOP_ROW, MENU_ROWS);
}

static void draw_seek_bar(uint32_t frame, uint32_t total)
{
    uint16_t span = MENU_BAR_CELLS - 1u;
    uint16_t filled = timeline_bar_fill(frame, total, span);
    uint16_t col;

    for (col = 0; col < MENU_BAR_CELLS; col++) {
        uint16_t tile;

        if (col == filled) {
            tile = FIX_TILE_BAR_KNOB;
        } else if (col < filled) {
            tile = FIX_TILE_BAR_FILLED;
        } else if (col == 0u) {
            tile = FIX_TILE_BAR_CAP_LEFT;
        } else if (col == MENU_BAR_CELLS - 1u) {
            tile = FIX_TILE_BAR_CAP_RIGHT;
        } else {
            tile = FIX_TILE_BAR_EMPTY;
        }
        fix_poke((uint16_t)(MENU_BAR_COL + col), MENU_BAR_ROW, tile);
    }
}

static void draw_panel(void)
{
    for (uint16_t col = 0; col < MENU_COLS; col++) {
        fix_poke(col, MENU_EDGE_ROW, FIX_TILE_PANEL_TOP);
        for (uint16_t row = 1; row < MENU_ROWS; row++) {
            fix_poke(col, (uint16_t)(MENU_TOP_ROW + row), FIX_TILE_PANEL);
        }
    }
}

static void draw_state(const menu_view *view)
{
    fix_poke(MENU_ICON_COL, MENU_TEXT_ROW, state_glyph(view->state));
    if (view->speed > 1u) {
        draw_digit(MENU_SPEED_COL, MENU_TEXT_ROW, (uint8_t)((view->speed / 10u) % 10u));
        draw_digit(MENU_SPEED_COL + 1, MENU_TEXT_ROW, (uint8_t)(view->speed % 10u));
    }
    if (!view->sound_on) {
        draw_text(MENU_MUTE_COL, MENU_TEXT_ROW, MENU_MUTE_TEXT);
    }
}

void fmv_menu_draw(const fmv_movie *movie, const menu_view *view)
{
    draw_panel();
    draw_seek_bar(view->frame, movie->frames);
    draw_state(view);
    draw_clock(MENU_ELAPSED_COL, MENU_TEXT_ROW,
               timeline_frame_to_seconds(view->frame, movie->fps_num, movie->fps_den));
    fix_poke(MENU_SLASH_COL, MENU_TEXT_ROW, FIX_TILE_SLASH);
    draw_clock(MENU_TOTAL_COL, MENU_TEXT_ROW,
               timeline_frame_to_nearest_second(movie->frames, movie->fps_num, movie->fps_den));
}

#define DEBUG_TOP_ROW   2
#define DEBUG_ROWS      9
#define DEBUG_LEFT      1
#define DEBUG_RIGHT     20
#define DEBUG_FILM_ROWS 5

static uint16_t draw_number(uint16_t col, uint16_t row, uint32_t value, uint16_t digits)
{
    uint16_t index = digits;

    while (index--) {
        fix_poke((uint16_t)(col + index), row, (uint16_t)(FIX_TILE_DIGIT0 + value % 10u));
        value /= 10u;
    }
    return (uint16_t)(col + digits);
}

static void draw_field(uint16_t col, uint16_t row, const char *label, uint32_t value,
                       uint16_t digits)
{
    uint16_t cursor = draw_text(col, row, label);

    draw_number((uint16_t)(cursor + 1), row, value, digits);
}

void fmv_menu_debug_hide(void)
{
    fix_clear_rows(DEBUG_TOP_ROW, DEBUG_ROWS);
}

static void draw_film_row(const fmv_movie *movie, uint16_t slot, uint16_t row)
{
    const fmv_facts *facts = movie->facts;

    switch (slot) {
    case 0:
        draw_field(DEBUG_LEFT, row, "WIDTH", facts->image_width, 3);
        draw_field(DEBUG_RIGHT, row, "HIGH", facts->image_height, 3);
        break;
    case 1:
        draw_field(DEBUG_LEFT, row, "FPS", movie->fps_num / movie->fps_den, 2);
        draw_field(DEBUG_RIGHT, row, "HOLD", facts->frame_hold, 1);
        break;
    case 2:
        draw_text(DEBUG_LEFT, row, "TIER");
        draw_text((uint16_t)(DEBUG_LEFT + 5), row, facts->quality);
        draw_field(DEBUG_RIGHT, row, "CHROMA", facts->chroma_percent, 3);
        break;
    case 3:
        draw_field(DEBUG_LEFT, row, "EPOCHS", movie->epoch_count, 4);
        draw_field(DEBUG_RIGHT, row, "CROM", facts->crom_percent, 3);
        break;
    default:
        draw_field(DEBUG_LEFT, row, "AUDIO HZ", facts->audio_hz, 5);
        draw_field(DEBUG_RIGHT, row, "TILES", facts->tiles / 1000u, 4);
        break;
    }
}

static void draw_live_row(const fmv_movie *movie, const debug_stats *stats, uint16_t slot,
                          uint16_t row)
{
    switch (slot) {
    case 5:
        draw_field(DEBUG_LEFT, row, "FRAME", stats->frame, 6);
        draw_field(DEBUG_RIGHT, row, "OF", movie->frames, 6);
        break;
    case 6:
        draw_field(DEBUG_LEFT, row, "EPOCH", stats->epoch, 4);
        draw_field(DEBUG_RIGHT, row, "BANK", stats->bank, 1);
        break;
    case 7:
        draw_field(DEBUG_LEFT, row, "UPDATE", stats->updates, 3);
        draw_field(DEBUG_RIGHT, row, "PEAK", stats->peak_updates, 3);
        break;
    default:
        draw_field(DEBUG_LEFT, row, "APAGE", stats->audio_page, 5);
        draw_field(DEBUG_RIGHT, row, "OVERRUN", stats->overruns, 5);
        break;
    }
}

void fmv_menu_debug_row(const fmv_movie *movie, const debug_stats *stats, uint16_t slot)
{
    uint16_t row = (uint16_t)(DEBUG_TOP_ROW + slot);

    if (slot >= DEBUG_ROWS) {
        return;
    }
    for (uint16_t col = 0; col < MENU_COLS; col++) {
        fix_poke(col, row, FIX_TILE_PANEL);
    }
    if (slot < DEBUG_FILM_ROWS) {
        draw_film_row(movie, slot, row);
    } else {
        draw_live_row(movie, stats, slot, row);
    }
}
