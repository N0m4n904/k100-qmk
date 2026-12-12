// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **Reactive Cross and Reactive Nexus**: a press reaches along its own row and
 * column and nowhere else, in the reaction's colour, with the same controls as
 * the reactive pair in reactive.inc.
 *
 *   Reactive Cross   the whole cross lights at once and draws back into the key
 *   Reactive Nexus   the wave runs out along the arms, as a splash does across
 *                    the keyboard
 *
 * Row and column are read from where the lights sit, as Digital Rain's paths
 * are, because the key matrix's rows are not the rows on the board. A light is
 * on a row within half a key of it, and on a column the same way across.
 */

/**
 * @brief   How far along a press's row or column an LED is, if it is on either.
 *
 * @details Heights are counted in widths, since the layout is stretched and a
 *          key is not as tall there as it is wide. See layout_scale.h.
 */
static bool k100_on_cross(uint8_t led, uint8_t hit, uint8_t *along) {
    const uint8_t dx = abs((int16_t)g_led_config.point[led].x - g_last_hit_tracker.x[hit]);
    const uint8_t dy = abs((int16_t)g_led_config.point[led].y - g_last_hit_tracker.y[hit]);

    if (dy * 2 <= K100_KEY_HEIGHT) {
        *along = dx;
        return true;
    }
    if (dx * 2 <= K100_KEY_WIDTH) {
        *along = (uint16_t)dy * K100_KEY_WIDTH / K100_KEY_HEIGHT;
        return true;
    }
    return false;
}

/** @brief The cross reaches as far as the press has yet to fade, so its arms draw back as it does. */
static uint8_t k100_cross_level(uint8_t led, const uint16_t *front) {
    uint8_t level = 0;

    for (uint8_t hit = 0; hit < g_last_hit_tracker.count; hit++) {
        uint8_t along;

        if (k100_on_cross(led, hit, &along)) {
            const uint16_t spent = front[hit] + along;

            level = qadd8(level, spent >= UINT8_MAX ? 0 : (uint8_t)(UINT8_MAX - spent));
        }
    }
    return level;
}

static uint8_t k100_nexus_level(uint8_t led, const uint16_t *front) {
    uint8_t level = 0;

    for (uint8_t hit = 0; hit < g_last_hit_tracker.count; hit++) {
        uint8_t along;

        if (k100_on_cross(led, hit, &along)) {
            level = qadd8(level, k100_wave(front[hit], along));
        }
    }
    return level;
}

bool K100_REACTIVE_CROSS(effect_params_t* params) {
    return k100_run_reactive(params, true, &k100_cross_level);
}

bool K100_REACTIVE_NEXUS(effect_params_t* params) {
    return k100_run_reactive(params, true, &k100_nexus_level);
}
