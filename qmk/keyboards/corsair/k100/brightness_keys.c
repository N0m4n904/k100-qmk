// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * What a brightness keycode shows and tells, wherever it is mapped.
 *
 * The wheel sets the brightness only because its turn keys default to it, and
 * VIA can put RM_VALU on any key or take it off the wheel. So the ring and
 * the application follow the keycode, not the wheel.
 *
 * Pre-processing is the one hook that sees these keycodes: QMK's own handler
 * consumes them, which skips the post-processing hook. Seeing the press just
 * before it is applied costs nothing here, because the ring reads the
 * brightness on every frame and the application reads it after this request.
 */

#include "quantum.h"
#include "via.h"

#include "k100.h"

#ifdef RGB_MATRIX_ENABLE

static bool changes_brightness(uint16_t keycode) {
    return keycode == RM_VALU || keycode == RM_VALD;
}

bool pre_process_record_kb(uint16_t keycode, keyrecord_t *record) {
    if (changes_brightness(keycode) && record->event.pressed) {
        k100_via_sync_value(id_qmk_rgb_matrix_channel, id_qmk_rgb_matrix_brightness);
        k100_wheel_turned();
    }

    return pre_process_record_user(keycode, record);
}

#endif /* RGB_MATRIX_ENABLE */
