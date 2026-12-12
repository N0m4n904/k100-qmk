// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **Lighting off, as an effect rather than as an absence.** QMK already has a
 * way to have no lighting: mode zero, RGB_MATRIX_NONE, which VIA's menu
 * reaches by sending nothing more than a zero. It is the wrong one for this
 * keyboard, because it takes the six status icons with it. QMK draws
 * indicators from inside the lighting task:
 *
 *     rgb_task_render(effect);
 *     if (effect) {
 *         rgb_matrix_indicators();
 *         rgb_matrix_indicators_advanced(&rgb_effect_params);
 *     }
 *
 * and with no effect running there is no call. The task then stops sending
 * frames altogether -- "we only need to flush once if we are RGB_MATRIX_NONE"
 * -- so there is not even a window left in which another hook could paint
 * them. Num Lock going dark because the key lighting was turned off is not a
 * trade anyone asked for.
 *
 * An effect that paints black is the whole fix. The task keeps running, the
 * indicator hook keeps being called, the frames keep being sent, and what
 * reaches the keyboard is dark keys with the icons still lit. It is what the
 * "Off" entry in the VIA menu selects; see tools/generate-qmk-layout.py, which
 * emits that menu from the same table these effects are listed in.
 */

bool K100_LIGHTS_OFF(effect_params_t* params) {
    RGB_MATRIX_USE_LIMITS(led_min, led_max);

    for (uint8_t i = led_min; i < led_max; i++) {
        RGB_MATRIX_TEST_LED_FLAGS();
        rgb_matrix_set_color(i, 0, 0, 0);
    }

    return rgb_matrix_check_finished_leds(led_max);
}

bool k100_key_lighting_is_off(void) {
    return rgb_matrix_get_mode() == RGB_MATRIX_CUSTOM_K100_LIGHTS_OFF;
}
