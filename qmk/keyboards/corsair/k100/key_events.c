// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * Where QMK hands this keyboard each key event: to the files whose keycodes
 * they are, in turn, and to the keymap's own hook if none of them consumed it.
 */

#include "quantum.h"

#include "key_events.h"

bool process_record_kb(uint16_t keycode, keyrecord_t *record) {
    return k100_matrix_test_key(keycode, record)
#ifdef RGB_MATRIX_ENABLE
           && k100_lighting_key(keycode, record)
           && k100_heatmap_key(keycode, record)
#endif
           && process_record_user(keycode, record);
}
