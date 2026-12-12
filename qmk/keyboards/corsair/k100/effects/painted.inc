// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **The painted one** is what makes VIA's key painter visible: it gives every
 * LED the colour stored for it, at the brightness the wheel sets. The light bars
 * take theirs with the animation chosen for each; see bar_animations.inc.
 */

/**
 * @brief   What the key painter put on one LED, as light.
 *
 * @details The colours come from lighting_store.c, which is where they are
 *          stored and how the application sets them. Each carries its own
 *          brightness, and the wheel's scales it rather than replacing it: the
 *          whole keyboard dims together, a key set to half stays half of
 *          whatever that is, and a key set to zero is off at any setting.
 *
 *          A key nobody has painted is white and fully lit, which is the same
 *          thing the keyboard shows with no per-key colour set at all.
 *
 *          Every effect that lights in a stored colour starts here, which is what
 *          stops them disagreeing about what the wheel's brightness means.
 */
static hsv_t k100_light(k100_colour_t colour) {
    return (hsv_t){.h = colour.hue, .s = colour.sat,
                   .v = scale8(colour.val, rgb_matrix_config.hsv.v)};
}

bool K100_PER_KEY(effect_params_t* params) {
    RGB_MATRIX_USE_LIMITS(led_min, led_max);

    for (uint8_t i = led_min; i < led_max; i++) {
        RGB_MATRIX_TEST_LED_FLAGS();

        const rgb_t rgb = rgb_matrix_hsv_to_rgb(k100_bar_look(k100_light(k100_per_key_colour(i)), i));

        rgb_matrix_set_color(i, rgb.r, rgb.g, rgb.b);
    }

    return rgb_matrix_check_finished_leds(led_max);
}
