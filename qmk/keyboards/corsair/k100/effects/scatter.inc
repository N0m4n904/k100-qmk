// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * What the effects that change one light at a time, at random, share: which
 * light changes, and when.
 */

/**
 * @brief   Renews every light when the effect starts, then one at random when due.
 *
 * @details Done in the first slice of a frame only, so a light changes at most
 *          once a frame however the frame is cut up.
 */
static void k100_scatter(const effect_params_t *params, bool due, void (*renew)(uint8_t led)) {
    if (params->init) {
        for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
            renew(i);
        }
    } else if (params->iter == 0 && due) {
        renew(random8_max(RGB_MATRIX_LED_COUNT));
    }
}
