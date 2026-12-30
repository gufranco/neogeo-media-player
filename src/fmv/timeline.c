#include "timeline.h"

#define SUBTITLE_START_OFFSET 0u
#define SUBTITLE_END_OFFSET   4u
#define SECONDS_PER_MINUTE    60u

static uint32_t subtitle_word(const unsigned char *table, uint16_t stride, uint16_t index,
                              uint16_t offset)
{
    const unsigned char *record = table + (uint32_t)index * stride;

    return ((uint32_t)record[offset] << 24) | ((uint32_t)record[offset + 1] << 16) |
           ((uint32_t)record[offset + 2] << 8) | (uint32_t)record[offset + 3];
}

uint32_t timeline_clamp_frame(uint32_t target, uint32_t count)
{
    if (count == 0u) {
        return 0u;
    }
    if (target >= count) {
        return count - 1u;
    }
    return target;
}

uint32_t timeline_keyframe_at_or_before(const uint32_t *table, uint32_t count, uint32_t frame)
{
    uint32_t low = 0;
    uint32_t high = count;

    if (count == 0u) {
        return 0u;
    }
    while (low + 1u < high) {
        uint32_t mid = (low + high) >> 1;

        if (table[mid] <= frame) {
            low = mid;
        } else {
            high = mid;
        }
    }
    return table[low];
}

uint16_t timeline_subtitle_at(const unsigned char *table, uint16_t count, uint16_t stride,
                              uint32_t frame)
{
    uint16_t low = 0;
    uint16_t high = count;

    while (low < high) {
        uint16_t mid = (uint16_t)((low + high) >> 1);

        if (subtitle_word(table, stride, mid, SUBTITLE_START_OFFSET) > frame) {
            high = mid;
        } else {
            low = (uint16_t)(mid + 1);
        }
    }
    if (low == 0u) {
        return count;
    }
    low--;
    if (frame >= subtitle_word(table, stride, low, SUBTITLE_END_OFFSET)) {
        return count;
    }
    return low;
}

uint32_t timeline_seconds_to_frames(uint32_t seconds, uint32_t num, uint32_t den)
{
    if (den == 0u) {
        return 0u;
    }
    return (uint32_t)(((uint64_t)seconds * num) / den);
}

uint32_t timeline_frame_to_seconds(uint32_t frame, uint32_t num, uint32_t den)
{
    if (num == 0u) {
        return 0u;
    }
    return (uint32_t)(((uint64_t)frame * den) / num);
}

uint32_t timeline_frame_to_nearest_second(uint32_t frame, uint32_t num, uint32_t den)
{
    if (num == 0u) {
        return 0u;
    }
    return (uint32_t)(((uint64_t)frame * den + num / 2u) / num);
}

void timeline_clock(uint32_t seconds, uint8_t digits[TIMELINE_CLOCK_DIGITS])
{
    uint32_t minutes = seconds / SECONDS_PER_MINUTE;
    uint32_t rest = seconds % SECONDS_PER_MINUTE;

    digits[0] = (uint8_t)((minutes / 100u) % 10u);
    digits[1] = (uint8_t)((minutes / 10u) % 10u);
    digits[2] = (uint8_t)(minutes % 10u);
    digits[3] = (uint8_t)(rest / 10u);
    digits[4] = (uint8_t)(rest % 10u);
}

uint16_t timeline_audio_page(uint32_t frame, uint32_t num, uint32_t den)
{
    uint64_t scaled;

    if (den == 0u) {
        return 0u;
    }
    scaled = (uint64_t)frame * num + (den / 2u);
    return (uint16_t)(scaled / den);
}

uint16_t timeline_bar_fill(uint32_t frame, uint32_t total, uint16_t span)
{
    if (total <= 1u) {
        return 0u;
    }
    if (frame >= total - 1u) {
        return span;
    }
    return (uint16_t)((frame * span) / (total - 1u));
}

static uint32_t seek_points(const timeline_seek_grid *grid)
{
    if (grid->every == 0u || grid->frames == 0u) {
        return 1u;
    }
    return (grid->frames - 1u) / grid->every + 1u;
}

static uint32_t seek_landing(const timeline_seek_grid *grid, uint32_t point)
{
    return timeline_keyframe_at_or_before(grid->keyframes, grid->keyframe_count,
                                          point * grid->every);
}

static uint32_t seek_current(const timeline_seek_grid *grid, uint32_t position, uint32_t points)
{
    uint32_t point;

    if (position == 0u || grid->every == 0u) {
        return 0u;
    }
    point = (position - 1u) / grid->every;
    if (point >= points) {
        point = points - 1u;
    }
    while (point + 1u < points && seek_landing(grid, point + 1u) < position) {
        point++;
    }
    return point;
}

uint32_t timeline_seek_target(const timeline_seek_grid *grid, uint32_t position, int direction)
{
    const uint32_t points = seek_points(grid);
    const uint32_t current = seek_current(grid, position, points);
    const uint32_t landed = seek_landing(grid, current);

    if (direction == TIMELINE_SEEK_AHEAD) {
        return (current + 1u < points) ? (current + 1u) * grid->every : TIMELINE_SEEK_NONE;
    }
    if (current > 0u && position > landed && position - 1u - landed < TIMELINE_SEEK_GRACE) {
        return (current - 1u) * grid->every;
    }
    return current * grid->every;
}
