#ifndef FMV_MENU_H
#define FMV_MENU_H

#include "fmv.h"

typedef enum {
    TRANSPORT_PLAY,
    TRANSPORT_PAUSE,
    TRANSPORT_FORWARD,
    TRANSPORT_REWIND
} transport_state;

typedef struct {
    uint32_t frame;
    uint16_t epoch;
    uint16_t updates;
    uint16_t peak_updates;
    uint16_t bank;
    uint16_t audio_page;
    uint16_t overruns;
} debug_stats;

typedef struct {
    transport_state state;
    uint16_t speed;
    uint8_t sound_on;
    uint32_t frame;
} menu_view;

void fmv_menu_draw(const fmv_movie *movie, const menu_view *view);
void fmv_menu_hide(void);
void fmv_menu_debug_row(const fmv_movie *movie, const debug_stats *stats, uint16_t slot);
void fmv_menu_debug_hide(void);

#endif
