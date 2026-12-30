#include "fmv_subtitles.h"

#include "fmv_text.h"
#include "hw.h"
#include "timeline.h"

#define CUE_BYTES        24u
#define CUE_LINES_OFFSET 8u
#define CUE_LINE_BYTES   8u
#define CUE_LINES        2u
#define LINE_ROWS        2u
#define TOP_ROW          21u
#define WORD_BYTES       2u

static uint16_t word_at(const unsigned char *bytes)
{
    return (uint16_t)(((uint16_t)bytes[0] << 8) | bytes[1]);
}

static uint32_t long_at(const unsigned char *bytes)
{
    return ((uint32_t)word_at(bytes) << 16) | word_at(bytes + WORD_BYTES);
}

static void draw_line(const fmv_movie *movie, const unsigned char *line, uint16_t row)
{
    uint16_t column = word_at(line);
    uint16_t cells = word_at(line + WORD_BYTES);
    const unsigned char *tile = movie->subtitles + long_at(line + 2u * WORD_BYTES);

    for (uint16_t half = 0; half < LINE_ROWS; half++) {
        for (uint16_t cell = 0; cell < cells; cell++) {
            fix_poke((uint16_t)(column + cell), (uint16_t)(row + half), word_at(tile));
            tile += WORD_BYTES;
        }
    }
}

static void draw_cue(const fmv_movie *movie, uint16_t cue)
{
    const unsigned char *lines = movie->subtitles + (uint32_t)cue * CUE_BYTES + CUE_LINES_OFFSET;

    for (uint16_t line = 0; line < CUE_LINES; line++) {
        draw_line(movie, lines + line * CUE_LINE_BYTES, (uint16_t)(TOP_ROW + line * LINE_ROWS));
    }
}

static uint16_t cue_on_screen(const fmv_player *player)
{
    const fmv_movie *movie = player->movie;
    uint16_t cue;

    if (!player->options.subtitles || movie->subtitle_count == 0u || player->frame == 0u) {
        return FMV_NO_CUE;
    }
    cue = timeline_subtitle_at(movie->subtitles, movie->subtitle_count, CUE_BYTES,
                               player->frame - 1u);
    return cue < movie->subtitle_count ? cue : FMV_NO_CUE;
}

void fmv_subtitles_open(fmv_player *player)
{
    const uint16_t *source = (const uint16_t *)player->movie->text_palette;
    volatile uint16_t *target = PALRAM + FIX_PALETTE * PALETTE_WORDS;

    if (player->movie->subtitle_count == 0u && !player->options.menu) {
        return;
    }
    for (uint16_t word = 0; word < PALETTE_WORDS; word++) {
        target[word] = source[word];
    }
}

void fmv_subtitles_hide(fmv_player *player)
{
    if (player->cue == FMV_NO_CUE) {
        return;
    }
    fix_clear_rows(TOP_ROW, CUE_LINES * LINE_ROWS);
    player->cue = FMV_NO_CUE;
}

void fmv_subtitles_follow(fmv_player *player)
{
    uint16_t cue = cue_on_screen(player);

    if (cue == player->cue) {
        return;
    }
    fmv_subtitles_hide(player);
    if (cue != FMV_NO_CUE) {
        draw_cue(player->movie, cue);
        player->cue = cue;
    }
}
