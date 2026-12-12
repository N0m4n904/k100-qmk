// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **Two rainbows, because QMK's own read the stored colour.** CYCLE_ALL and
 * CYCLE_LEFT_RIGHT replace the hue -- with the clock and with the LED's
 * position -- and keep the saturation they are handed, which is the one the
 * plain colour is set to. A keyboard set to white therefore has white
 * rainbows: the effect runs, every LED is painted, and nothing about it looks
 * like a rainbow. The colour belongs to the effect that is a colour. These two
 * take the hue the same way and paint it fully saturated, so the one knob the
 * application offers does not reach across all three.
 */

/** @brief The whole keyboard through the hues together, at full saturation. */
static hsv_t k100_rainbow_math(hsv_t hsv, uint8_t i, uint8_t time) {
    (void)i;
    hsv.h = time;
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_RAINBOW(effect_params_t* params) {
    return effect_runner_i(params, &k100_rainbow_math);
}

/**
 * @brief   The hues spread across the keyboard and moving, at full saturation.
 *
 * @details The one effect that reads an LED's position, which is why it is the
 *          one that shows a wrong entry in the layout at a glance: a key whose
 *          coordinate belongs to another key is a dot of the wrong colour in an
 *          otherwise even sweep. See LED_SLOTS in tools/generate-qmk-layout.py
 *          for how the positions were measured.
 */
static hsv_t k100_rainbow_sweep_math(hsv_t hsv, uint8_t i, uint8_t time) {
    hsv.h = g_led_config.point[i].x - time;
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_RAINBOW_SWEEP(effect_params_t* params) {
    return effect_runner_i(params, &k100_rainbow_sweep_math);
}
