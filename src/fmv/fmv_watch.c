#include "fmv_watch.h"

#include "fmv_menu.h"
#include "fmv_play.h"
#include "hw.h"
#include "timeline.h"

#define MENU_HOLD_FIELDS       180
#define MENU_REDRAW_MASK       0x07u
#define DEBUG_ROW_MASK         0x0Fu
#define REWIND_FIELDS_PER_STEP 6

static const uint16_t speed_ladder[] = {2, 5, 10};
#define SPEED_STEPS ((uint16_t)(sizeof(speed_ladder) / sizeof(speed_ladder[0])))

typedef struct {
    fmv_player video;
    transport_state state;
    uint16_t speed_index;
    uint16_t speed;
    uint16_t menu_timer;
    uint16_t rewind_countdown;
    uint16_t field;
    uint8_t menu_visible;
    uint8_t debug_visible;
    uint8_t stopped;
    debug_stats diag;
} session;

static void play_normally(session *s)
{
    s->state = TRANSPORT_PLAY;
    s->speed = 1;
    fmv_resume(&s->video);
}

static void seek_to(session *s, uint32_t frame)
{
    fmv_seek(&s->video, frame);
    s->state = TRANSPORT_PLAY;
    s->speed = 1;
}

static void play_or_restart(session *s)
{
    if (s->state == TRANSPORT_PLAY) {
        seek_to(s, 0);
    } else {
        play_normally(s);
    }
}

static void toggle_pause(session *s)
{
    if (s->state == TRANSPORT_PAUSE) {
        play_normally(s);
        return;
    }
    s->state = TRANSPORT_PAUSE;
    s->speed = 1;
    fmv_pause(&s->video);
}

static void toggle_sound(session *s)
{
    uint8_t on = (uint8_t)!s->video.options.audio;

    fmv_set_audio(&s->video, on);
    if (on && s->state == TRANSPORT_PLAY) {
        fmv_resume(&s->video);
    }
}

static void fast_forward(session *s)
{
    if (s->state != TRANSPORT_FORWARD) {
        s->speed_index = 0;
    } else if (s->speed_index + 1 < SPEED_STEPS) {
        s->speed_index++;
    }
    s->state = TRANSPORT_FORWARD;
    s->speed = speed_ladder[s->speed_index];
    fmv_pause(&s->video);
}

static void start_rewind(session *s)
{
    s->state = TRANSPORT_REWIND;
    s->speed = 1;
    s->rewind_countdown = REWIND_FIELDS_PER_STEP;
    fmv_pause(&s->video);
}

static void seek_point(session *s, int direction)
{
    const fmv_movie *movie = s->video.movie;
    timeline_seek_grid grid;
    uint32_t target;

    grid.keyframes = (const uint32_t *)movie->keyframes;
    grid.keyframe_count = movie->keyframe_count;
    grid.every = movie->seek_frames;
    grid.frames = movie->frames;
    target = timeline_seek_target(&grid, fmv_position(&s->video), direction);
    if (target != TIMELINE_SEEK_NONE) {
        seek_to(s, target);
    }
}

static void toggle_debug(session *s)
{
    s->debug_visible = (uint8_t)!s->debug_visible;
    if (!s->debug_visible) {
        fmv_menu_debug_hide();
    }
}

static void handle_transport(session *s, uint8_t pressed)
{
    if (pressed & FMV_PAD_A) {
        toggle_pause(s);
    }
    if (pressed & FMV_PAD_B) {
        play_or_restart(s);
    }
    if (pressed & FMV_PAD_RIGHT) {
        fast_forward(s);
    }
    if (pressed & FMV_PAD_LEFT) {
        start_rewind(s);
    }
    if (pressed & FMV_PAD_C) {
        seek_point(s, TIMELINE_SEEK_BACK);
    }
    if (pressed & FMV_PAD_D) {
        seek_point(s, TIMELINE_SEEK_AHEAD);
    }
}

static void handle_input(session *s, fmv_buttons pressed)
{
    if (pressed.pad || pressed.status) {
        s->menu_timer = MENU_HOLD_FIELDS;
    }
    if (pressed.status & FMV_START) {
        s->stopped = 1;
        return;
    }
    handle_transport(s, pressed.pad);
    if (pressed.pad & FMV_PAD_UP) {
        toggle_sound(s);
    }
    if (pressed.pad & FMV_PAD_DOWN) {
        fmv_set_subtitles(&s->video, !s->video.options.subtitles);
    }
    if (pressed.status & STATUS_SELECT) {
        toggle_debug(s);
    }
}

static void step_rewind(session *s)
{
    uint32_t frame = fmv_position(&s->video);

    fmv_hold(&s->video);
    if (--s->rewind_countdown != 0) {
        return;
    }
    s->rewind_countdown = REWIND_FIELDS_PER_STEP;
    if (frame <= 1u) {
        play_normally(s);
        return;
    }
    fmv_seek(&s->video, frame - 2u);
    fmv_pause(&s->video);
}

static void step_forward(session *s)
{
    for (uint16_t step = 0; step < s->speed; step++) {
        if (fmv_ended(&s->video)) {
            if (!s->video.options.loop || fmv_faulted(&s->video)) {
                return;
            }
            fmv_seek(&s->video, 0);
            if (s->state != TRANSPORT_PLAY) {
                fmv_pause(&s->video);
            }
            return;
        }
        fmv_tick(&s->video);
    }
}

static void step_video(session *s)
{
    switch (s->state) {
    case TRANSPORT_PAUSE:
        fmv_hold(&s->video);
        break;
    case TRANSPORT_REWIND:
        step_rewind(s);
        break;
    case TRANSPORT_FORWARD:
    case TRANSPORT_PLAY:
    default:
        step_forward(s);
        break;
    }
}

static void put_menu_away(session *s)
{
    if (s->menu_visible) {
        fmv_menu_hide();
        s->menu_visible = 0;
    }
}

static void draw_menu(session *s)
{
    menu_view view;

    if (s->menu_timer == 0) {
        put_menu_away(s);
        return;
    }
    s->menu_timer--;
    if (s->menu_visible && (s->field & MENU_REDRAW_MASK) != 0) {
        return;
    }
    view.state = s->state;
    view.speed = s->speed;
    view.sound_on = s->video.options.audio;
    view.frame = fmv_position(&s->video);
    fmv_menu_draw(s->video.movie, &view);
    s->menu_visible = 1;
}

static void draw_diagnostics(session *s)
{
    const fmv_movie *movie = s->video.movie;
    uint16_t updates = fmv_last_updates(&s->video);

    if (updates > s->diag.peak_updates) {
        s->diag.peak_updates = updates;
    }
    if (!s->debug_visible) {
        return;
    }
    s->diag.frame = fmv_position(&s->video);
    s->diag.epoch = fmv_epoch(&s->video);
    s->diag.bank = fmv_stream_bank(&s->video);
    s->diag.audio_page = timeline_audio_page(s->diag.frame, movie->audio_page_num,
                                             movie->audio_page_den);
    s->diag.updates = updates;
    fmv_menu_debug_row(movie, &s->diag, (uint16_t)(s->field & DEBUG_ROW_MASK));
}

static int keeps_playing(const session *s)
{
    const fmv_options *options = &s->video.options;

    if (s->stopped || fmv_faulted(&s->video)) {
        return 0;
    }
    if (options->loop || !fmv_ended(&s->video)) {
        return 1;
    }
    return s->state == TRANSPORT_PAUSE || s->state == TRANSPORT_REWIND;
}

static void play_field(session *s, fmv_buttons pressed)
{
    const fmv_options *options = &s->video.options;

    handle_input(s, pressed);
    if (options->skip != 0 && options->skip(options->skip_user)) {
        s->stopped = 1;
    }
    if (s->stopped) {
        return;
    }
    wait_vblank();
    watchdog_kick();
    step_video(s);
    if (!in_vblank()) {
        s->diag.overruns++;
    }
    draw_menu(s);
    draw_diagnostics(s);
    fmv_prepare(&s->video);
    s->field++;
}

static fmv_result finish(session *s, fmv_options *options)
{
    fmv_result outcome = fmv_outcome(&s->video);

    options->audio = s->video.options.audio;
    options->subtitles = s->video.options.subtitles;
    put_menu_away(s);
    if (s->debug_visible) {
        fmv_menu_debug_hide();
    }
    fmv_close(&s->video);
    return s->stopped && outcome == FMV_FINISHED ? FMV_SKIPPED : outcome;
}

fmv_result fmv_watch(const fmv_movie *movie, fmv_options *options)
{
    session s = {0};
    fmv_buttons before = fmv_read_buttons();

    options->menu = 1;
    s.speed = 1;
    s.menu_timer = MENU_HOLD_FIELDS;
    fmv_open(&s.video, movie, options);
    fmv_start(&s.video);
    while (keeps_playing(&s)) {
        fmv_buttons now = fmv_read_buttons();

        play_field(&s, fmv_newly_pressed(now, before));
        before = now;
    }
    return finish(&s, options);
}
