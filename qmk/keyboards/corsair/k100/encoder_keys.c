// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The rotary controls' turns as keys.
 *
 * VIA shows an encoder as a knob whose turns can only be typed in as keycodes,
 * and labels them clockwise and anticlockwise, which a roller does not have.
 * So each turn of the wheel and the roller is a key on a matrix position no
 * switch holds, and a turn taps it the way QMK's encoder map taps its own:
 * the keymap, its layers and VIA's picker then treat it like any other key.
 */

#include "quantum.h"

#include "encoder_keys.h"

static void tap_key(keypos_t key) {
    action_exec(MAKE_KEYEVENT(key.row, key.col, true));
    action_exec(MAKE_KEYEVENT(key.row, key.col, false));
}

bool encoder_update_kb(uint8_t index, bool clockwise) {
    if (!encoder_update_user(index, clockwise)) {
        return false;
    }
    const k100_encoder_keys_t *turns = &k100_encoder_keys[index];
    tap_key(clockwise ? turns->clockwise : turns->counterclockwise);
    return true;
}
