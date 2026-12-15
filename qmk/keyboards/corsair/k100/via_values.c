// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * What this keyboard answers on VIA's own channel.
 *
 * VIA leaves channel zero to the keyboard, and a definition can put any control
 * on it. Two things live here, and both exist because the application has no
 * way to ask for them otherwise.
 *
 * **The version.** VIA never shows a firmware version of its own accord: it
 * asks for one and uses it only to hide menu entries a firmware is too old for.
 * What it does display is a menu item of type `label` bound to a value,
 * rendered as the text the keyboard returns -- so a keyboard that wants to be
 * identified says so in a value of its own. The text is built from
 * `DEVICE_VER`, so the version is still declared exactly once; see
 * tools/generate-qmk-layout.py.
 *
 * **The LED probe**, which lights one LED by its index and nothing else. The
 * index an effect uses and the LED that lights are not known to agree on this
 * keyboard: the channel table comes from Corsair's own firmware and the
 * positions from ckb-next, and the two number the same hardware differently.
 * The right light bar is the proof -- eleven real LEDs that no effect reaches,
 * because they sit where this layout keeps its unplaced entries. Finding what
 * sits where needs a way to light one and look, which is this.
 */

#include "quantum.h"
#include "version.h"
#include "via.h"

#include "effect_colours.h"
#include "fault_log.h"
#include "k100.h"
#include "led_zones.h"
#include "lock_leds.h"
#include "via_fault_log.h"

/** Set from VIA, kept nowhere: a diagnostic that outlived a power cycle would
    be a keyboard with one white LED and no explanation for it. */
static bool    probe_lit   = false;
static uint8_t probe_index = 0;

/**
 * @brief   Writes the version as NUL-terminated text, which is what VIA decodes.
 *
 * @details `DEVICE_VER` is binary-coded decimal -- two digits for the leading
 *          number and one each for the other two -- which is why the digits are
 *          picked out rather than printed: a formatter would pull in printf for
 *          six characters.
 */
static void describe_version(uint8_t *out) {
    const uint8_t major = ((DEVICE_VER >> 12) & 0xf) * 10 + ((DEVICE_VER >> 8) & 0xf);
    uint8_t       at    = 0;

    if (major >= 10) {
        out[at++] = '0' + major / 10;
    }
    out[at++] = '0' + major % 10;
    out[at++] = '.';
    out[at++] = '0' + ((DEVICE_VER >> 4) & 0xf);
    out[at++] = '.';
    out[at++] = '0' + (DEVICE_VER & 0xf);
    out[at]   = '\0';
}

/**
 * @brief   Whether every key can be reported at once, as text for VIA to display.
 *
 * @details Fn+N toggles it, and until now nothing said which way it had gone. The honest test
 *          is still holding seven keys and counting what arrives -- the boot report has six
 *          places and that is the whole of the difference -- but "hold seven keys" is a poor
 *          way to answer "is it on", and the keyboard knows.
 *
 *          QMK's own flag rather than a copy: the keycode writes `keymap_config` and stores
 *          it, so a second variable here would be a second answer to a question that has one.
 */
static void describe_nkro(uint8_t *out) {
    const char *state = keymap_config.nkro ? "on" : "off";

    while (*state != '\0') {
        *out++ = (uint8_t)*state++;
    }
    *out = '\0';
}

/**
 * @brief   The QMK release the firmware was built on, as text for VIA to display.
 *
 * @details QMK's own QMK_VERSION, which the build gets from the release tag; see
 *          qmk/test/build-k100.sh. Cut to what fits in the reply, which is the report after
 *          its three header bytes, and always terminated.
 */
static void describe_qmk_version(uint8_t *out, uint8_t room) {
    const char *version = QMK_VERSION;
    uint8_t     at      = 0;

    while (version[at] != '\0' && at + 1 < room) {
        out[at] = (uint8_t)version[at];
        at++;
    }
    out[at] = '\0';
}

/** No LED, for a probe that is showing none. There are 190 and this is not one. */
#define PROBE_NONE UINT8_MAX

void k100_led_probe_paint(void) {
#ifdef RGB_MATRIX_ENABLE
    /*
     * The probe puts back what it lit before moving on, which matters for
     * exactly the LEDs this exists to find. An effect repaints every LED it
     * owns on the next frame, so a probed key cleans itself up -- but the LEDs
     * no effect reaches are the ones with no flags, and nothing ever paints
     * over those. Without this, sweeping the slider across them leaves a trail
     * that only a restart clears, which is how the right light bar came to be
     * permanently on.
     */
    static uint8_t showing = PROBE_NONE;

    const uint8_t wanted = probe_lit ? probe_index : PROBE_NONE;

    if (showing != wanted) {
        if (showing != PROBE_NONE) {
            rgb_matrix_set_color(showing, 0, 0, 0);
        }
        showing = wanted;
    }

    // Painted after the effect, like the status icons, so it shows under
    // whatever the lighting is doing -- including nothing at all.
    if (showing != PROBE_NONE) {
        rgb_matrix_set_color(showing, UINT8_MAX, UINT8_MAX, UINT8_MAX);
    }
#endif
}

void via_custom_value_command_kb(uint8_t *data, uint8_t length) {
    // data = [ command_id, channel_id, value_id, value_data ]
    uint8_t *command_id = &data[0];
    uint8_t *channel_id = &data[1];
    uint8_t *value_id   = &data[2];
    uint8_t *value_data = &data[3];

    if (*channel_id != id_custom_channel) {
        *command_id = id_unhandled;
        return;
    }

    // The zone controls are a run of values rather than one each, so they are taken before
    // the switch: two per zone, a colour and a brightness, from K100_VIA_ZONE_FIRST in the
    // order led_zones.h lists them. That base and that order are the only things the
    // firmware and the generated definition share.
    if (*value_id >= K100_VIA_ZONE_FIRST &&
        *value_id < K100_VIA_ZONE_FIRST + 2 * K100_ZONE_COUNT) {
        const uint8_t offset = *value_id - K100_VIA_ZONE_FIRST;
        const uint8_t zone   = offset / 2;
        const bool    colour = offset % 2 == 0;

        if (*command_id == id_custom_get_value) {
            if (colour) {
                k100_zone_colour_get(zone, value_data);
            } else {
                k100_zone_value_get(zone, value_data);
            }
            return;
        }
        if (*command_id == id_custom_set_value) {
            if (colour) {
                k100_zone_colour_set(zone, value_data);
            } else {
                k100_zone_value_set(zone, value_data);
            }
            return;
        }
    }

    // The lock colours are a second such run, and read the same way: a colour at an even
    // offset from K100_VIA_LOCK_FIRST and a brightness at the odd one after it, in the order
    // lock_leds.h lists the locks.
    if (*value_id >= K100_VIA_LOCK_FIRST &&
        *value_id < K100_VIA_LOCK_FIRST + 2 * K100_LOCK_COUNT) {
        const uint8_t offset = *value_id - K100_VIA_LOCK_FIRST;
        const uint8_t lock   = offset / 2;
        const bool    colour = offset % 2 == 0;

        if (*command_id == id_custom_get_value) {
            if (colour) {
                k100_lock_colour_get(lock, value_data);
            } else {
                k100_lock_value_get(lock, value_data);
            }
            return;
        }
        if (*command_id == id_custom_set_value) {
            if (colour) {
                k100_lock_colour_set(lock, value_data);
            } else {
                k100_lock_value_set(lock, value_data);
            }
            return;
        }
    }

    // And a third, one value per effect colour from K100_VIA_EFFECT_COLOUR_FIRST, in the order
    // effect_colours.h lists them. A colour only: what the effect makes of it is its own.
    if (*value_id >= K100_VIA_EFFECT_COLOUR_FIRST &&
        *value_id < K100_VIA_EFFECT_COLOUR_FIRST + K100_EFFECT_COLOUR_COUNT) {
        const uint8_t effect = *value_id - K100_VIA_EFFECT_COLOUR_FIRST;

        if (*command_id == id_custom_get_value) {
            k100_effect_colour_get(effect, value_data);
            return;
        }
        if (*command_id == id_custom_set_value) {
            k100_effect_colour_set(effect, value_data);
            return;
        }
    }

    // And a fourth, one animation per light bar from K100_VIA_BAR_ANIMATION_FIRST, in the order
    // bar_animations.h lists the bars.
    if (*value_id >= K100_VIA_BAR_ANIMATION_FIRST &&
        *value_id < K100_VIA_BAR_ANIMATION_FIRST + K100_BAR_COUNT) {
        const uint8_t bar = *value_id - K100_VIA_BAR_ANIMATION_FIRST;

        if (*command_id == id_custom_get_value) {
            k100_bar_animation_get(bar, value_data);
            return;
        }
        if (*command_id == id_custom_set_value) {
            k100_bar_animation_set(bar, value_data);
            return;
        }
    }

    switch (*command_id) {
        case id_custom_get_value:
            switch (*value_id) {
                case K100_VIA_PER_KEY_COLOUR:
                    k100_per_key_colour_get(value_data);
                    return;
                case K100_VIA_VERSION:
                    describe_version(value_data);
                    return;
                case K100_VIA_QMK_VERSION:
                    describe_qmk_version(value_data, length - (uint8_t)(value_data - data));
                    return;
                case K100_VIA_LED_PROBE:
                    value_data[0] = probe_lit ? 1 : 0;
                    return;
                case K100_VIA_LED_INDEX:
                    value_data[0] = probe_index;
                    return;
                case K100_VIA_PAINT_VALUE:
                    k100_paint_value_get(value_data);
                    return;
                case K100_VIA_LIGHTING_RATE:
                    k100_lighting_rate_get(value_data);
                    return;
                case K100_VIA_REACTION_COLOUR:
                    k100_reaction_colour_get(value_data);
                    return;
                case K100_VIA_BUTTONS_REACT:
                    k100_buttons_react_get(value_data);
                    return;
                case K100_VIA_LIGHTS_REACT:
                    k100_lights_react_get(value_data);
                    return;
                case K100_VIA_SLEEP_AFTER:
                    k100_sleep_after_get(value_data);
                    return;
                case K100_VIA_BAR_SPEED:
                    k100_bar_speed_get(value_data);
                    return;
                case K100_VIA_NKRO:
                    describe_nkro(value_data);
                    return;
                case K100_VIA_LAST_CRASH:
                    k100_via_last_crash_get(value_data);
                    return;
                case K100_VIA_LAST_USB_EVENT:
                    k100_via_last_event_get(value_data);
                    return;
                case K100_VIA_LOG_EVENT:
                    k100_via_log_event_get(value_data);
                    return;
                case K100_VIA_LOG_CRASH:
                    k100_via_log_crash_get(value_data);
                    return;
                case K100_VIA_LOG_CLEAR:
                    value_data[0] = k100_log_clear_is_running() ? 1 : 0;
                    return;
            }
            break;

        case id_custom_set_value:
            switch (*value_id) {
                case K100_VIA_PER_KEY_COLOUR:
                    k100_per_key_colour_set(value_data);
                    return;
                // The version is not ours to be told, and nor is the frame rate:
                // a measurement is something the keyboard answers.
                case K100_VIA_LED_PROBE:
                    probe_lit = value_data[0] != 0;
                    return;
                case K100_VIA_LED_INDEX:
                    probe_index = value_data[0];
                    return;
                case K100_VIA_PAINT_VALUE:
                    k100_paint_value_set(value_data);
                    return;
                case K100_VIA_REACTION_COLOUR:
                    k100_reaction_colour_set(value_data);
                    return;
                case K100_VIA_BUTTONS_REACT:
                    k100_buttons_react_set(value_data);
                    return;
                case K100_VIA_LIGHTS_REACT:
                    k100_lights_react_set(value_data);
                    return;
                case K100_VIA_SLEEP_AFTER:
                    k100_sleep_after_set(value_data);
                    return;
                case K100_VIA_BAR_SPEED:
                    k100_bar_speed_set(value_data);
                    return;
                case K100_VIA_LOG_CLEAR:
                    k100_log_clear();
                    return;
#ifdef K100_DIAGNOSTIC_HANG
                case K100_VIA_DIAGNOSTIC_HANG:
                    if (!k100_diagnostic_request_hang(value_data[0])) {
                        break;
                    }
                    return;
#endif
            }
            break;

        case id_custom_save:
            // Answered rather than refused. What is stored on this channel is
            // written as it arrives -- see lighting_store.c, which the part's
            // one-word-at-a-time EEPROM makes the simpler of the two -- and the
            // application sends a save after every change, so refusing would
            // fill its error log with failures that are not failures.
            return;
    }

    *command_id = id_unhandled;
}
