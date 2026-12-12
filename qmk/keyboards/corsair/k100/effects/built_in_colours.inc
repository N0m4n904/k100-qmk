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

/** The drop's leading light, nearly white, ahead of a fully green trail. */
#define K100_RAIN_HEAD_SAT 80

/** How many lights a trail covers before it has faded out. */
#define K100_RAIN_TRAIL_LIGHTS 6

/** One start in this many begins a drop at each fall while it is dark: the
 *  keyboard is never dry, and drops stay apart. */
#define K100_RAIN_DROP_CHANCE 8

/** What a light holds: how lit the drop on it is, with the leading light at the top. */
#define K100_RAIN_HEAD UINT8_MAX
#define K100_RAIN_FADE (K100_RAIN_HEAD / K100_RAIN_TRAIL_LIGHTS)

static uint8_t  k100_rain[RGB_MATRIX_LED_COUNT];
static uint16_t k100_rain_fallen_at;

/** @brief How many falls have been due since the clock started; the speed sets how often. */
static uint16_t k100_rain_falls(void) {
    return scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed / 4, 1)) >> 4;
}

/** @brief Moves every leading light down one and fades what it leaves behind. */
static void k100_rain_fall(void) {
    uint8_t arrived[(RGB_MATRIX_LED_COUNT + 7) / 8] = {0};

    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        if (arrived[i / 8] & (1 << (i % 8))) {
            continue;
        }
        const bool leading = k100_rain[i] == K100_RAIN_HEAD;

        k100_rain[i] = qsub8(k100_rain[i], K100_RAIN_FADE);

        const uint8_t under = k100_rain_below[i];
        if (leading && under != NO_LED) {
            k100_rain[under]          = K100_RAIN_HEAD;
            arrived[under / 8] |= 1 << (under % 8);
        }
    }
}

static void k100_rain_begin_drops(void) {
    for (uint8_t i = 0; i < K100_RAIN_START_COUNT; i++) {
        const uint8_t start = k100_rain_starts[i];

        if (k100_rain[start] == 0 && random8_max(K100_RAIN_DROP_CHANCE) == 0) {
            k100_rain[start] = K100_RAIN_HEAD;
        }
    }
}

static hsv_t k100_rain_look(hsv_t hsv, uint8_t led, uint8_t time) {
    (void)time;
    hsv.h = K100_RAIN_HUE;
    hsv.s = k100_rain[led] == K100_RAIN_HEAD ? K100_RAIN_HEAD_SAT : UINT8_MAX;
    hsv.v = scale8(hsv.v, k100_rain[led]);
    return hsv;
}

bool K100_DIGITAL_RAIN(effect_params_t* params) {
    const uint16_t falls = k100_rain_falls();

    if (params->init) {
        memset(k100_rain, 0, sizeof(k100_rain));
        k100_rain_fallen_at = falls;
    } else if (params->iter == 0 && falls != k100_rain_fallen_at) {
        k100_rain_fallen_at = falls;
        k100_rain_fall();
        k100_rain_begin_drops();
    }

    return effect_runner_i(params, &k100_rain_look);
}
