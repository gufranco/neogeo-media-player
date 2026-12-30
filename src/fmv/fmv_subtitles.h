#ifndef FMV_SUBTITLES_H
#define FMV_SUBTITLES_H

#include "fmv.h"

#define FMV_NO_CUE 0xFFFFu

void fmv_subtitles_open(fmv_player *player);
void fmv_subtitles_follow(fmv_player *player);
void fmv_subtitles_hide(fmv_player *player);

#endif
