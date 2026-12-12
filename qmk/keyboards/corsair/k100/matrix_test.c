// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The key that lets VIA's key tester read the switches.
 *
 * QMK answers VIA's matrix request with zeros unless its secure state is
 * unlocked (quantum/via.c), because the answer is every switch as it is held,
 * to any program on the host that asks. So the matrix test is opened at the
 * keyboard, by this key, and never from the host. It closes when the key is
 * pressed again, or once SECURE_IDLE_TIMEOUT passes with no key pressed; QMK
 * itself counts nothing as activity, so every press while open does here.
 *
 * While it is open, the LED under the key the Fn layer gives it is red, at
 * full brightness and under any lighting, because what it reports is who can
 * read the keyboard.
 */

#include "quantum.h"
#include "secure.h"

#include "k100.h"
#include "key_events.h"
#include "matrix_test_led.h"

bool k100_matrix_test_key(uint16_t keycode, keyrecord_t *record) {
    if (!record->event.pressed) {
        return keycode != K100_MATRIX_TEST;
    }

    if (keycode == K100_MATRIX_TEST) {
        if (secure_is_locked()) {
            secure_unlock();
        } else {
            secure_lock();
        }
        return false;
    }

    secure_activity_event();
    return true;
}

void k100_matrix_test_paint(void) {
    if (secure_is_unlocked()) {
        rgb_matrix_set_color(K100_MATRIX_TEST_LED, UINT8_MAX, 0, 0);
    }
}
