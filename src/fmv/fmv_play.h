#ifndef FMV_PLAY_H
#define FMV_PLAY_H

#include "fmv.h"

typedef struct {
    uint8_t pad;
    uint8_t status;
} fmv_buttons;

fmv_buttons fmv_read_buttons(void);
fmv_buttons fmv_newly_pressed(fmv_buttons now, fmv_buttons before);
fmv_result fmv_outcome(const fmv_player *player);

#endif
