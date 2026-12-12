// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **Two rainbows, because QMK's own read the stored colour.** CYCLE_ALL and
 * CYCLE_LEFT_RIGHT replace the hue -- with the clock and with the LED's
 * position -- and keep the saturation they are handed, which is the one the
 * plain colour is set to. A keyboard set to white therefore has white
 * rainbows: the effect runs, every LED is painted, and nothing about it looks
 * like a rainbow. The colour belongs to the effect that is a colour. These
 * take the hue the same way and paint it fully saturated, so the one knob the
 * application offers does not reach across them.
 *
 * **Four more by where a light sits**, each QMK's arithmetic for the effect of
 * that name, measured from the middle of the layout:
 *
 *   Spiral     arms of colour winding out from the middle, turning
 *   Pinwheel   the hues round the middle like the spokes of a wheel, turning
 *   Out-In     rings of colour moving through the middle
 *   Gradient   the hues from top to bottom, standing still
 *
 * Gradient is QMK's GRADIENT_UP_DOWN without the plain colour it starts from
 * and the speed it reads as a spread: it starts at red and runs three quarters
 * of the way round, so the top and the bottom of the keyboard are not the same
 * colour.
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

static hsv_t k100_spiral_math(hsv_t hsv, int16_t dx, int16_t dy, uint8_t dist, uint8_t time) {
    hsv.h = dist - time - atan2_8(dy, dx);
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_SPIRAL(effect_params_t* params) {
    return effect_runner_dx_dy_dist(params, &k100_spiral_math);
}

static hsv_t k100_pinwheel_math(hsv_t hsv, int16_t dx, int16_t dy, uint8_t time) {
    hsv.h = atan2_8(dy, dx) + time;
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_PINWHEEL(effect_params_t* params) {
    return effect_runner_dx_dy(params, &k100_pinwheel_math);
}

static hsv_t k100_out_in_math(hsv_t hsv, int16_t dx, int16_t dy, uint8_t dist, uint8_t time) {
    (void)dx;
    (void)dy;
    hsv.h = 3 * dist / 2 + time;
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_OUT_IN(effect_params_t* params) {
    return effect_runner_dx_dy_dist(params, &k100_out_in_math);
}

/** How far the gradient turns the hue per layout unit down the keyboard: 3 of 256 by 64 units. */
#define K100_GRADIENT_HUE_PER_UNIT 3

static hsv_t k100_gradient_math(hsv_t hsv, uint8_t i, uint8_t time) {
    (void)time;
    hsv.h = g_led_config.point[i].y * K100_GRADIENT_HUE_PER_UNIT;
    hsv.s = UINT8_MAX;
    return hsv;
}

bool K100_GRADIENT(effect_params_t* params) {
    return effect_runner_i(params, &k100_gradient_math);
}
