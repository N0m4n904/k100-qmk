// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The effects that light in a colour chosen for each of them.
 *
 * **Breathing, Starlight and Raindrops** are QMK's effects of those names, each
 * drawn in a colour of its own rather than in the plain colour QMK's read. The
 * colour is set in VIA beside the effect and read by nothing else: not by Solid
 * Color, and not from the painted keys, which are Per Key's. See
 * lighting_store.c. Each moves one thing about its colour and keeps the rest:
 *
 *   Breathing   the brightness of everything, together
 *   Starlight   the brightness of each light, one at a time and at random
 *   Raindrops   the hue of each light, one at a time and at random
 *
 * QMK's Starlight and Raindrops write one LED when it changes and leave the
 * rest to stay as last written. These keep what each light was given and draw
 * every light every frame, so the wheel's brightness and a newly chosen colour
 * show at once rather than one random light at a time.
 */

/** @brief What one of these effects makes of its colour on one LED. */
typedef hsv_t (*k100_look_t)(hsv_t colour, uint8_t led);

static bool k100_run_chosen_colour(effect_params_t *params, uint8_t effect, k100_look_t look) {
    RGB_MATRIX_USE_LIMITS(led_min, led_max);

    const hsv_t colour = k100_light(k100_effect_colour(effect));

    for (uint8_t i = led_min; i < led_max; i++) {
        RGB_MATRIX_TEST_LED_FLAGS();

        const rgb_t rgb = rgb_matrix_hsv_to_rgb(look(colour, i));

        rgb_matrix_set_color(i, rgb.r, rgb.g, rgb.b);
    }

    return rgb_matrix_check_finished_leds(led_max);
}

/** @brief How lit a breath is at a point in its cycle: dark at 0 and 128, full between. */
static uint8_t k100_breath(uint8_t time) {
    return abs8(sin8(time) - 128) * 2;
}

static hsv_t k100_breathing_look(hsv_t colour, uint8_t led) {
    (void)led;
    const uint8_t time = scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed / 4, 1));

    colour.v = scale8(colour.v, k100_breath(time / 2));
    return colour;
}

bool K100_BREATHING(effect_params_t* params) {
    return k100_run_chosen_colour(params, K100_EFFECT_COLOUR_BREATHING, &k100_breathing_look);
}

/**
 * @brief   Gives every light a fresh value when the effect starts, then one at random when due.
 *
 * @details Done in the first slice of a frame only, so a light changes at most
 *          once a frame however the frame is cut up.
 */
static void k100_scatter(const effect_params_t *params, uint8_t *state, bool due,
                         uint8_t (*fresh)(void)) {
    if (params->init) {
        for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
            state[i] = fresh();
        }
    } else if (params->iter == 0 && due) {
        state[random8_max(RGB_MATRIX_LED_COUNT)] = fresh();
    }
}

static uint8_t k100_star[RGB_MATRIX_LED_COUNT];

/** @brief A star lights at whatever the breath has reached when it is lit, and holds it. */
static uint8_t k100_star_level(void) {
    return k100_breath(scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed / 8, 1)));
}

static hsv_t k100_starlight_look(hsv_t colour, uint8_t led) {
    colour.v = scale8(colour.v, k100_star[led]);
    return colour;
}

bool K100_STARLIGHT(effect_params_t* params) {
    const bool due = scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed, 5)) % 5 == 0;

    k100_scatter(params, k100_star, due, &k100_star_level);
    return k100_run_chosen_colour(params, K100_EFFECT_COLOUR_STARLIGHT, &k100_starlight_look);
}

/** How far one step of a raindrop turns a hue: an eighth of the way round. */
#define K100_RAINDROP_HUE_STEP 32

/** A raindrop moves a hue by none, one or two steps. */
#define K100_RAINDROP_STEPS 3

static uint8_t k100_raindrop[RGB_MATRIX_LED_COUNT];

static uint8_t k100_raindrop_steps(void) {
    return random8_max(K100_RAINDROP_STEPS);
}

static hsv_t k100_raindrops_look(hsv_t colour, uint8_t led) {
    colour.h += k100_raindrop[led] * K100_RAINDROP_HUE_STEP;
    return colour;
}

bool K100_RAINDROPS(effect_params_t* params) {
    const bool due = scale16by8(g_rgb_timer, qadd8(rgb_matrix_config.speed, 16)) % 10 == 0;

    k100_scatter(params, k100_raindrop, due, &k100_raindrop_steps);
    return k100_run_chosen_colour(params, K100_EFFECT_COLOUR_RAINDROPS, &k100_raindrops_look);
}
