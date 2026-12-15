// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * Proving the fault log on the keyboard, with nobody unplugging anything.
 *
 * Built only with K100_DIAGNOSTIC_HANG=yes, because a keyboard should not stop when a host asks it
 * to. `tools/k100-fault-log.py --hang` then stops the main loop. The watchdog warning has to find
 * the core inside one of these three functions, whichever was requested, and the keyboard has to
 * end up in the bootloader afterwards. They are separate functions and never inlined, so that a PC
 * in the log can only mean the one requested. docs/fault-log.md has the procedure.
 *
 * K100_DIAGNOSTIC_RESET_BY_TIMEOUT=yes adds three more, for measuring what Corsair's bootloader does
 * after a watchdog reset that nothing forced, with the EEPROM left as each one leaves it. In that
 * build a crash records nothing and waits for the timeout. docs/recovery.md has the procedure.
 *
 * It runs on the next pass through the main loop, so the command is answered first.
 */

#include "hal.h"

#include "fault_log.h"

static uint8_t requested_hang;

__attribute__((noinline)) static void hang_with_kernel_unlocked(void) {
    for (;;) {
    }
}

__attribute__((noinline)) static void hang_with_kernel_locked(void) {
    chSysLock();
    for (;;) {
    }
}

__attribute__((noinline)) static void fault_on_purpose(void) {
    __builtin_trap();
}

#ifdef K100_DIAGNOSTIC_RESET_BY_TIMEOUT
/* With PRIMASK set the watchdog warning cannot run, so the reset is the timeout's own. */
__attribute__((noinline)) static void hang_until_timeout(void) {
    __disable_irq();
    for (;;) {
    }
}

static volatile uint32_t *const unused_eeprom_word = (volatile uint32_t *)LPC_EEPROM_BASE + K100_EEPROM_UNUSED_WORD;

__attribute__((noinline)) static void read_eeprom_powered_down(void) {
    __disable_irq();
    lpcEepromStop();
    (void)*unused_eeprom_word;
    hang_until_timeout();
}

/* The store the image of 18 October 2026 made: one word programmed, into a cell nobody woke. */
__attribute__((noinline)) static void write_eeprom_powered_down(void) {
    __disable_irq();
    lpcEepromStop();
    EEPROM->AUTOPROG   = EEPROM_AUTOPROG_AUTOPROG(1U);
    EEPROM->INTSTATCLR = EEPROM_INTSTATCLR_PROG_CLR_ST_MASK;
    *unused_eeprom_word = 0U;
    hang_until_timeout();
}
#endif

bool k100_diagnostic_request_hang(uint8_t how) {
    switch (how) {
        case K100_HANG_UNLOCKED:
        case K100_HANG_LOCKED:
        case K100_HANG_FAULT:
#ifdef K100_DIAGNOSTIC_RESET_BY_TIMEOUT
        case K100_HANG_TIMEOUT:
        case K100_HANG_EEPROM_READ:
        case K100_HANG_EEPROM_WRITE:
#endif
            requested_hang = how;
            return true;
        default:
            return false;
    }
}

void k100_diagnostic_hang_task(void) {
    switch (requested_hang) {
        case K100_HANG_UNLOCKED:
            hang_with_kernel_unlocked();
            break;
        case K100_HANG_LOCKED:
            hang_with_kernel_locked();
            break;
        case K100_HANG_FAULT:
            fault_on_purpose();
            break;
#ifdef K100_DIAGNOSTIC_RESET_BY_TIMEOUT
        case K100_HANG_TIMEOUT:
            hang_until_timeout();
            break;
        case K100_HANG_EEPROM_READ:
            read_eeprom_powered_down();
            break;
        case K100_HANG_EEPROM_WRITE:
            write_eeprom_powered_down();
            break;
#endif
        default:
            break;
    }
}
