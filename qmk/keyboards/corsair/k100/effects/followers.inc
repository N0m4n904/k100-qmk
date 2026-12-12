// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * Which key each light answers to, for the effects that light keys because
 * they were pressed.
 */

/**
 * @brief   Which key light an LED answers to: its own, or the one it follows.
 *
 * @details The ring around the iCUE wheel is the reason this exists. Its eight
 *          lights are not keys, so nothing is ever pressed on them and a
 *          reaction would have nothing to give them -- while the button in the
 *          middle of them is a key, two layout units away. A wheel whose centre
 *          lights up inside a circle that stays at full brightness is a wheel
 *          that is not reacting, so the ring answers to that button. Everything
 *          else answers to itself, which is most of the keyboard and costs one
 *          comparison. See follower_leds.h.
 */
static uint8_t k100_answers_to(uint8_t led) {
    for (uint8_t at = 0; at < K100_FOLLOWER_COUNT; at++) {
        const k100_follower_t run = k100_followers[at];

        if (led >= run.first && led < run.first + run.count) {
            return run.follows;
        }
    }

    return led;
}
