// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * **Typing Heatmap**: every press warms the key and the lights around it, and
 * everything cools with time. Cold is dark, then blue, green and red as a light
 * warms, fully saturated -- QMK's own takes the saturation from the plain
 * colour, which is Solid Color's. Nothing is stored: choosing the effect starts
 * a cold keyboard, and presses while another effect runs leave no heat.
 *
 * Presses arrive from key_events.c, which hands each one to k100_heatmap_key().
 */

/** A press is an eighth of full heat. */
#define K100_HEAT_PER_PRESS (UINT8_MAX / 8)

/** Lights up to this many keys from a press warm with it, less the further out. */
#define K100_HEAT_REACH_KEYS 2

/** A neighbour gets at most half of what the key pressed gets. */
#define K100_HEAT_NEIGHBOUR_MAX (K100_HEAT_PER_PRESS / 2)

/** Below this a light dims towards dark, blue all the way; above it the hue runs from blue to red. */
#define K100_HEAT_GLOW 85

#define K100_HEAT_COLD_HUE 170

/*
 * How long a key takes to cool from fully hot to dark, which is what the speed
 * control sets: from a glance at what was just typed to a minute of it.
 */
#define K100_HEAT_COOL_FASTEST_MS 3000
#define K100_HEAT_COOL_SLOWEST_MS 60000

static uint8_t  k100_heat[RGB_MATRIX_LED_COUNT];
static uint16_t k100_heat_cooled_at;

static uint16_t k100_heat_cool_ms(void) {
    const uint16_t span = K100_HEAT_COOL_SLOWEST_MS - K100_HEAT_COOL_FASTEST_MS;

    return K100_HEAT_COOL_SLOWEST_MS -
           (uint16_t)((uint32_t)rgb_matrix_config.speed * span / UINT8_MAX);
}

/**
 * @brief   How far apart two points are, in the layout's units across.
 *
 * @details The layout is stretched to 224 by 64, so a key is not as tall as it
 *          is wide there; the height is scaled to widths before the two meet.
 */
static uint16_t k100_heat_away(led_point_t a, led_point_t b) {
    const int32_t  dx = (int32_t)a.x - b.x;
    const int32_t  dy = ((int32_t)a.y - b.y) * K100_KEY_WIDTH / K100_KEY_HEIGHT;
    const uint32_t square = (uint32_t)(dx * dx + dy * dy);

    return sqrt16(square > UINT16_MAX ? UINT16_MAX : (uint16_t)square);
}

static uint8_t k100_heat_from(uint16_t away) {
    const uint16_t reach = K100_HEAT_REACH_KEYS * K100_KEY_WIDTH;

    if (away == 0) {
        return K100_HEAT_PER_PRESS;
    }
    if (away >= reach) {
        return 0;
    }
    return (uint8_t)((uint32_t)K100_HEAT_NEIGHBOUR_MAX * (reach - away) / reach);
}

/**
 * @brief   Warms the key pressed and every light near it.
 *
 * @details Measured from the key each light answers to, so both lights under a
 *          key with two get the full press, and the ring around the wheel warms
 *          exactly as the button in its middle does. See followers.inc.
 */
static void k100_warm(led_point_t pressed) {
    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        if (g_led_config.flags[i] == LED_FLAG_NONE) {
            continue;
        }

        const uint16_t away = k100_heat_away(g_led_config.point[k100_answers_to(i)], pressed);

        k100_heat[i] = qadd8(k100_heat[i], k100_heat_from(away));
    }
}

bool k100_heatmap_key(uint16_t keycode, keyrecord_t *record) {
    (void)keycode;

    if (!record->event.pressed || !IS_KEYEVENT(record->event) || !rgb_matrix_is_enabled() ||
        rgb_matrix_get_mode() != RGB_MATRIX_CUSTOM_K100_TYPING_HEATMAP) {
        return true;
    }

    const uint8_t led = g_led_config.matrix_co[record->event.key.row][record->event.key.col];

    if (led != NO_LED) {
        k100_warm(g_led_config.point[led]);
    }
    return true;
}

/** @brief Takes off the heat the time since the last cooling is worth, and keeps the remainder. */
static void k100_cool(void) {
    const uint16_t ms_per_degree = k100_heat_cool_ms() / UINT8_MAX;
    const uint16_t degrees       = timer_elapsed(k100_heat_cooled_at) / ms_per_degree;

    if (degrees == 0) {
        return;
    }

    k100_heat_cooled_at += degrees * ms_per_degree;

    const uint8_t drop = degrees > UINT8_MAX ? UINT8_MAX : (uint8_t)degrees;

    for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
        k100_heat[i] = qsub8(k100_heat[i], drop);
    }
}

static hsv_t k100_heat_look(hsv_t hsv, uint8_t led, uint8_t time) {
    (void)time;
    const uint8_t heat = k100_heat[led];

    hsv.h = K100_HEAT_COLD_HUE - qsub8(heat, K100_HEAT_GLOW);
    hsv.s = UINT8_MAX;
    hsv.v = scale8(heat < K100_HEAT_GLOW ? heat * (UINT8_MAX / K100_HEAT_GLOW) : UINT8_MAX, hsv.v);
    return hsv;
}

bool K100_TYPING_HEATMAP(effect_params_t* params) {
    if (params->init) {
        memset(k100_heat, 0, sizeof(k100_heat));
        k100_heat_cooled_at = timer_read();
    } else if (params->iter == 0) {
        k100_cool();
    }

    return effect_runner_i(params, &k100_heat_look);
}
