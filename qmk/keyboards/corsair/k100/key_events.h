// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The handlers key_events.c hands each key event to. Each returns false when the
 * event was its own and is done with, as QMK's process_record hooks do.
 */

#pragma once

#include "action.h"

/** @brief What the lighting keys do. See lighting_keys.c. */
bool k100_lighting_key(uint16_t keycode, keyrecord_t *record);

/** @brief Every press warming the Typing Heatmap while it runs; never consumes one. See effects/heatmap.inc. */
bool k100_heatmap_key(uint16_t keycode, keyrecord_t *record);

/** @brief What the matrix test key does, and every press keeping an open test open. See matrix_test.c. */
bool k100_matrix_test_key(uint16_t keycode, keyrecord_t *record);
