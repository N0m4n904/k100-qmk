// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * What a light bar does in Per Key: the animation chosen for it in VIA, in the bar's own
 * colour and brightness, so a bar set to off stays off whatever it is asked to do.
 *
 *   Steady      the colour, still
 *   Breathing   the brightness of the whole bar, rising and falling
 *   Wave        a bright band running from one end to the other and back
 *   Rainbow     the hues flowing along the bar, fully saturated
 *
 * One clock for all three bars, so bars on the same animation move together. Where each light
 * sits along its bar is generated into bar_animations.h.
 */

/** The band's brightness falls by this much for each light away from its middle. */
#define K100_WAVE_FADE_PER_LIGHT 56
/** And the rest of the bar stays this lit, so the band runs along a bar rather than alone. */
#define K100_WAVE_FLOOR 38
/** How far the hue moves from one light to the next: a full turn along the top bar. */
#define K100_RAINBOW_HUE_PER_LIGHT 12
/** Sixteenths of a light, which is how finely the band moves between lights. */
#define K100_WAVE_STEPS_PER_LIGHT 16

/** @brief The bars' clock, which goes once round in about four seconds at the default speed. */
static uint8_t k100_bar_clock(void) {
    return scale16by8(g_rgb_timer, qadd8(k100_bar_speed() / 4, 1)) >> 1;
}

/** @brief How lit one light is under the band, which goes there and back once per round. */
static uint8_t k100_wave_level(uint8_t clock, uint8_t place, uint8_t length) {
    const uint8_t  sweep  = clock < 128 ? clock * 2 : (UINT8_MAX - clock) * 2;
    const uint16_t middle = (uint16_t)sweep * (length - 1) * K100_WAVE_STEPS_PER_LIGHT / 254;
    const uint16_t here   = (uint16_t)place * K100_WAVE_STEPS_PER_LIGHT;
    const uint16_t apart  = here > middle ? here - middle : middle - here;
    const uint16_t fade   = apart * K100_WAVE_FADE_PER_LIGHT / K100_WAVE_STEPS_PER_LIGHT;

    return fade >= UINT8_MAX - K100_WAVE_FLOOR ? K100_WAVE_FLOOR : UINT8_MAX - fade;
}

/** @brief What one LED shows: its colour, animated if it is on a bar. */
static hsv_t k100_bar_look(hsv_t colour, uint8_t led) {
    const k100_bar_light_t light = k100_bar_lights[led];

    if (light.bar == K100_NO_BAR) {
        return colour;
    }

    const uint8_t clock  = k100_bar_clock();
    const uint8_t length = k100_zones[k100_bar_zones[light.bar]].count;

    switch (k100_bar_animation(light.bar)) {
        case K100_BAR_STEADY:
            break;
        case K100_BAR_BREATHING:
            colour.v = scale8(colour.v, k100_breath(clock));
            break;
        case K100_BAR_WAVE:
            colour.v = scale8(colour.v, k100_wave_level(clock, light.place, length));
            break;
        case K100_BAR_RAINBOW:
            colour.h = light.place * K100_RAINBOW_HUE_PER_LIGHT - clock;
            colour.s = UINT8_MAX;
            break;
        case K100_BAR_ANIMATION_COUNT:
            break;
    }
    return colour;
}
