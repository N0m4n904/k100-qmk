// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The effects whose colours are part of the effect, so there is nothing to
 * choose and nothing stored: they read the brightness and the speed and no
 * colour of anyone else's.
 *
 *   Jellybean Raindrops   each light a random hue, renewed one light at a time
 *   Digital Rain          green drops falling from each light to the one under it
 */

/** A jellybean is never paler than half saturated, as in QMK's. */
#define K100_JELLYBEAN_SAT_MIN 127

typedef struct {
    uint8_t hue;
    uint8_t sat;
} k100_jellybean_t;

static k100_jellybean_t k100_jellybean[RGB_MATRIX_LED_COUNT];

static void k100_renew_jellybean(uint8_t led) {
    k100_jellybean[led] = (k100_jellybean_t){.hue = random8(),
                                             .sat = random8_min_max(K100_JELLYBEAN_SAT_MIN, UINT8_MAX)};
}

static hsv_t k100_jellybean_look(hsv_t hsv, uint8_t led, uint8_t time) {
    (void)time;
    hsv.h = k100_jellybean[led].hue;
    hsv.s = k100_jellybean[led].sat;
    return hsv;
}

bool K100_JELLYBEAN_RAINDROPS(effect_params_t* params) {
    const bool due = scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed, 16)) % 5 == 0;

    k100_scatter(params, due, &k100_renew_jellybean);
    return effect_runner_i(params, &k100_jellybean_look);
}

_Static_assert(K100_RAIN_LED_COUNT == RGB_MATRIX_LED_COUNT,
               "rain_columns.h is for another LED map; regenerate it with tools/generate-qmk-layout.py");

/** Green, as the rain on the screens it is named after. */
#define K100_RAIN_HUE 85

/** The drop itself, nearly white, ahead of a fully green trail. */
#define K100_RAIN_HEAD_SAT 80

/** How many lights a trail covers before it has faded out. */
#define K100_RAIN_TRAIL_LIGHTS 3

/** One start in this many begins a drop each time a drop could have moved a
 *  light while the start is dark: the keyboard is never dry, and drops stay apart. */
#define K100_RAIN_DROP_CHANCE 8

/** The rain's clock runs this many ticks while a drop moves one light. */
#define K100_RAIN_TICKS_PER_LIGHT 16

/** How far a drop has got towards the light under it, in 256ths of the way. */
#define K100_RAIN_PROGRESS_PER_TICK (256 / K100_RAIN_TICKS_PER_LIGHT)

/** How much a trail fades in one tick. */
#define K100_RAIN_FADE_PER_TICK (UINT8_MAX / (K100_RAIN_TRAIL_LIGHTS * K100_RAIN_TICKS_PER_LIGHT))

/**
 * A drop on a light, gliding to the one under it. At most one per light: where
 * two paths meet, the drop further along carries on.
 */
typedef struct {
    bool    falling;
    uint8_t progress;
} k100_drop_t;

static k100_drop_t k100_drop[RGB_MATRIX_LED_COUNT];
static uint8_t     k100_trail[RGB_MATRIX_LED_COUNT];
static uint16_t    k100_rain_ticked_at;

/** @brief The rain's clock, in ticks; the speed sets how fast it runs. */
static uint16_t k100_rain_ticks(void) {
    return scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed / 4, 1));
}

static void k100_drop_arrive(uint8_t led, uint8_t progress) {
    if (!k100_drop[led].falling || k100_drop[led].progress < progress) {
        k100_drop[led] = (k100_drop_t){.falling = true, .progress = progress};
    }
    k100_trail[led] = UINT8_MAX;
}

_Static_assert(K100_RAIN_TICKS_PER_LIGHT * K100_RAIN_FADE_PER_TICK <= UINT8_MAX,
               "a light's worth of fading has to fit in one step");

/** @brief Fades the trails and moves every drop on by the ticks gone, at most a light's worth. */
static void k100_rain_glide(uint8_t ticks) {
    const uint16_t step = ticks * K100_RAIN_PROGRESS_PER_TICK;
    uint8_t        arrived[(RGB_MATRIX_LED_COUNT + 7) / 8] = {0};

    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        k100_trail[i] = qsub8(k100_trail[i], ticks * K100_RAIN_FADE_PER_TICK);
    }

    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        if (!k100_drop[i].falling || (arrived[i / 8] & (1 << (i % 8)))) {
            continue;
        }

        const uint16_t reached = k100_drop[i].progress + step;

        if (reached <= UINT8_MAX) {
            k100_drop[i].progress = reached;
            continue;
        }

        k100_drop[i].falling = false;

        const uint8_t under = k100_rain_below[i];
        if (under != NO_LED) {
            k100_drop_arrive(under, reached - 256 > UINT8_MAX ? UINT8_MAX : reached - 256);
            arrived[under / 8] |= 1 << (under % 8);
        }
    }
}

static void k100_rain_begin_drops(void) {
    for (uint8_t i = 0; i < K100_RAIN_START_COUNT; i++) {
        const uint8_t start = k100_rain_starts[i];

        if (!k100_drop[start].falling && k100_trail[start] == 0 && random8_max(K100_RAIN_DROP_CHANCE) == 0) {
            k100_drop_arrive(start, 0);
        }
    }
}

/** How much of a drop is on each light, worked out once a tick rather than once a light. */
static uint8_t k100_drop_level[RGB_MATRIX_LED_COUNT];

/** @brief A drop fades out of the light it is leaving as it fades into the one under it. */
static void k100_rain_settle(void) {
    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        k100_drop_level[i] = k100_drop[i].falling ? UINT8_MAX - k100_drop[i].progress : 0;
    }
    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        const uint8_t under = k100_rain_below[i];

        if (k100_drop[i].falling && under != NO_LED) {
            k100_drop_level[under] = MAX(k100_drop_level[under], k100_drop[i].progress);
        }
    }
}

static hsv_t k100_rain_look(hsv_t hsv, uint8_t led, uint8_t time) {
    (void)time;
    const uint8_t drop = k100_drop_level[led];

    hsv.h = K100_RAIN_HUE;
    hsv.s = UINT8_MAX - scale8(UINT8_MAX - K100_RAIN_HEAD_SAT, drop);
    hsv.v = scale8(hsv.v, MAX(drop, k100_trail[led]));
    return hsv;
}

bool K100_DIGITAL_RAIN(effect_params_t* params) {
    const uint16_t ticks = k100_rain_ticks();

    if (params->init) {
        memset(k100_drop, 0, sizeof(k100_drop));
        memset(k100_trail, 0, sizeof(k100_trail));
        memset(k100_drop_level, 0, sizeof(k100_drop_level));
        k100_rain_ticked_at = ticks;
    } else if (params->iter == 0 && ticks != k100_rain_ticked_at) {
        const uint16_t gone      = ticks - k100_rain_ticked_at;
        const bool     new_light = ticks / K100_RAIN_TICKS_PER_LIGHT != k100_rain_ticked_at / K100_RAIN_TICKS_PER_LIGHT;

        k100_rain_ticked_at = ticks;
        k100_rain_glide(gone > K100_RAIN_TICKS_PER_LIGHT ? K100_RAIN_TICKS_PER_LIGHT : gone);
        if (new_light) {
            k100_rain_begin_drops();
        }
        k100_rain_settle();
    }

    return effect_runner_i(params, &k100_rain_look);
}
