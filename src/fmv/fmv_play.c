#include "fmv_play.h"

#include "fmv_watch.h"
#include "hw.h"

fmv_buttons fmv_read_buttons(void)
{
    fmv_buttons now;

    now.pad = (uint8_t)~REG_P1CNT;
    now.status = (uint8_t)(~REG_STATUS_B & (FMV_START | STATUS_SELECT));
    return now;
}

fmv_buttons fmv_newly_pressed(fmv_buttons now, fmv_buttons before)
{
    fmv_buttons pressed;

    pressed.pad = (uint8_t)(now.pad & ~before.pad);
    pressed.status = (uint8_t)(now.status & ~before.status);
    return pressed;
}

static int asks_to_skip(const fmv_options *options, fmv_buttons pressed)
{
    if (options->skip != 0) {
        return options->skip(options->skip_user);
    }
    if ((pressed.pad & options->skip_pad) != 0) {
        return 1;
    }
    return options->skip_start != 0 && (pressed.status & FMV_START) != 0;
}

static int keeps_playing(const fmv_player *player)
{
    return !player->faulted && (player->options.loop || !fmv_ended(player));
}

static void show_next(fmv_player *player)
{
    wait_vblank();
    watchdog_kick();
    if (fmv_ended(player)) {
        fmv_seek(player, 0);
    } else {
        fmv_tick(player);
    }
    fmv_prepare(player);
}

static fmv_result play_plain(const fmv_movie *movie, const fmv_options *options)
{
    fmv_player player;
    fmv_buttons before = fmv_read_buttons();
    uint8_t skipped = 0;
    fmv_result outcome;

    fmv_open(&player, movie, options);
    fmv_start(&player);
    while (!skipped && keeps_playing(&player)) {
        fmv_buttons now = fmv_read_buttons();

        skipped = (uint8_t)(asks_to_skip(options, fmv_newly_pressed(now, before)) != 0);
        before = now;
        if (!skipped) {
            show_next(&player);
        }
    }
    outcome = fmv_outcome(&player);
    fmv_close(&player);
    return skipped ? FMV_SKIPPED : outcome;
}

fmv_result fmv_play(const fmv_movie *movie, const fmv_options *options)
{
    fmv_options chosen = *options;

#ifdef FMV_MENU
    if (chosen.menu) {
        return fmv_watch(movie, &chosen);
    }
#endif
    chosen.menu = 0;
    return play_plain(movie, &chosen);
}
