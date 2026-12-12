// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/** @brief How lit a breath is at a point in its cycle: dark at 0 and 128, full between. */
static uint8_t k100_breath(uint8_t time) {
    return abs8(sin8(time) - 128) * 2;
}
