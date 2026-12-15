/*
    ChibiOS - Copyright (C) 2026 k100-qmk contributors
    SPDX-License-Identifier: Apache-2.0

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this file except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    Unless required by applicable law or agreed to in writing, software
    distributed under the License is distributed on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
    See the License for the specific language governing permissions and
    limitations under the License.
*/

/**
 * @file    LPC546xx/lpc546xx_eeprom.c
 * @brief   LPC546xx on-chip EEPROM, one word at a time.
 *
 * @details Deliberately the smallest thing that works. The array is read as
 *          ordinary memory, and a write is one word programmed by the hardware
 *          itself: @p AUTOPROG set to 1 makes a store to the array start and
 *          complete a program cycle, with no page buffer and no erase step.
 *          That is what keeps this safe to call on a part whose EEPROM already
 *          holds somebody else's data -- nothing outside the addressed word is
 *          read, rewritten or erased.
 *
 *          The one figure that cannot be chosen freely is the clock. The EEPROM
 *          requires 1.5 MHz, and @p CLKDIV divides the main clock down to it;
 *          programming it wrong does not fail cleanly, it writes badly. The
 *          divider, the rounding and the clock gate here are all taken from
 *          what the part's own stock firmware does, cross-checked against the
 *          register definitions in NXP's device header:
 *
 *          @code
 *          AHBCLKCTRLSET0 = 1 << 9          // SYSCON_AHBCLKCTRL_EEPROM_MASK
 *          CLKDIV         = DIV_ROUND(main_clock, 1500000) - 1
 *          @endcode
 *
 * @addtogroup LPC546xx_EEPROM
 * @{
 */

#include "hal.h"

#include "lpc546xx_eeprom.h"

/*===========================================================================*/
/* Driver local definitions.                                                 */
/*===========================================================================*/

/**
 * @brief   Clock the EEPROM cell needs, in Hz.
 */
#define EEPROM_CLOCK                        1500000U

/**
 * @brief   Program one word on a store to the array, rather than a page.
 *
 * @details @p AUTOPROG is a two-bit field: 0 programs nothing by itself, 1
 *          programs the word just written, 2 programs a whole page. 1 is the
 *          only value that leaves neighbouring words alone.
 */
#define EEPROM_AUTOPROG_WORD                1U

/**
 * @brief   Upper bound on the completion poll, in iterations.
 *
 * @details A safety bound, not a timing specification. A word program takes a
 *          few milliseconds; this is several times longer than that at any clock
 *          this part runs, so it cannot trip on a write that is merely slow. It
 *          exists only so that a completion flag which never arrives ends the
 *          loop instead of the boot.
 */
#define EEPROM_PROG_SPINS                   1000000U

/**
 * @brief   Spins waited after powering the cell up, before addressing it.
 * @details Generous rather than calculated: the part asks for of the order of
 *          a hundred microseconds, this is milliseconds at any clock the port
 *          runs at, and it happens once on a path that is already resetting.
 */
#define EEPROM_WAKE_SPINS                   20000U

/**
 * @brief   The array itself.
 */
#define EEPROM_ARRAY                                                        \
  ((volatile uint32_t *)LPC_EEPROM_BASE)

/*===========================================================================*/
/* Driver exported functions.                                                */
/*===========================================================================*/

/**
 * @brief   Clocks the EEPROM and sets its divider.
 *
 * @details Idempotent, and cheap enough to call before every write rather than
 *          relying on an init order. @p AHBCLKCTRLSET0 is write-one-to-set, so
 *          this disturbs no other clock.
 */
void lpcEepromStart(void) {

  SYSCON->AHBCLKCTRLSET[0] = SYSCON_AHBCLKCTRL_EEPROM_MASK;

  /* Wake the cell. It powers itself down, and a programming cycle started
     while it is down does nothing at all: the write is lost, END_OF_PROG never
     asserts, and the only symptom is that lpcEepromWrite() spins out its bound
     and reports failure.

     That was not a hypothetical. The keyboard this driver was written for had
     its routes back to the bootloader going through one EEPROM write, this
     register was never touched, and so no write had ever taken -- which is how
     it twice ended up running, invisible on the bus and unable to hand itself
     back. Those routes no longer use the EEPROM at all, for a different reason
     recorded in docs/recovery.md, but the trap is the cell's and remains. */
  EEPROM->PWRDWN = 0U;

  /* The cell needs time to come up before it is addressed, and this runs on a
     recovery path where a few milliseconds cost nothing. Deliberately a plain
     loop: this is reachable before the kernel is started. */
  for (volatile uint32_t spin = 0U; spin < EEPROM_WAKE_SPINS; spin++) {
  }

  /* Round to nearest, as the stock firmware does: it compares the remainder
     against half the target before incrementing. A divider one step too large
     underclocks the cell, which is the direction that corrupts a write.*/
  uint32_t divider = (LPC_SYS_FREQUENCY + (EEPROM_CLOCK / 2U)) / EEPROM_CLOCK;
  if (divider == 0U) {
    divider = 1U;
  }
  EEPROM->CLKDIV = divider - 1U;
}

/**
 * @brief   Powers the cell down.
 *
 * @details The state the cell is in when nobody has woken it. An access to the
 *          array in this state takes a bus fault, which is what makes it worth
 *          entering on purpose: it is how a diagnostic recreates that fault.
 */
void lpcEepromStop(void) {

  EEPROM->PWRDWN = EEPROM_PWRDWN_PWRDWN_MASK;
}

/**
 * @brief   Reads one word.
 *
 * @param[in] word      index into the array, not a byte offset
 * @return              the word, or zero if @p word is out of range
 */
uint32_t lpcEepromRead(uint32_t word) {

  if (word >= LPC_EEPROM_WORDS) {
    return 0U;
  }
  return EEPROM_ARRAY[word];
}

/**
 * @brief   Whether a program cycle started by this driver has not been seen to end.
 */
static volatile bool programming;

/**
 * @brief   Spins until the hardware reports the program complete, within the bound.
 */
static bool await_end_of_program(void) {

  for (uint32_t spins = EEPROM_PROG_SPINS; spins > 0U; spins--) {
    if ((EEPROM->INTSTAT & EEPROM_INTSTAT_END_OF_PROG_MASK) != 0U) {
      return true;
    }
  }

  return false;
}

/**
 * @brief   Waits for the program cycle already running, if there is one.
 *
 * @details For code that interrupted a write and must not store into the array
 *          under it.
 *
 * @return              @p false if a cycle was running and its completion flag
 *                      never arrived
 */
bool lpcEepromAwaitProgram(void) {

  return !programming || await_end_of_program();
}

/**
 * @brief   Programs one word and waits for it to complete.
 *
 * @details Polls rather than taking an interrupt: the callers that matter run
 *          either before the kernel is up or on the way to a reset, where there
 *          is nothing left to yield to.
 *
 *          The poll is **bounded**, which is the whole reason this returns a
 *          value. The stock firmware's equivalent spins forever on the same
 *          flag, and it can afford to -- it is one of many things that driver
 *          does. Here it is the recovery path: a caller programs the operating
 *          mode word and resets into the bootloader, and that caller wants to
 *          know when the write did not happen so it can avoid resetting into a
 *          loop. A spin that never ends reports nothing and simply hangs,
 *          throwing away the answer.
 *
 * @param[in] word      index into the array, not a byte offset
 * @param[in] value     the word to program
 * @return              @p true once the hardware reports the program complete;
 *                      @p false if @p word is out of range or the completion
 *                      flag never arrived
 */
bool lpcEepromWrite(uint32_t word, uint32_t value) {

  if (word >= LPC_EEPROM_WORDS) {
    return false;
  }

  lpcEepromStart();

  EEPROM->AUTOPROG = EEPROM_AUTOPROG_WORD;
  EEPROM->INTSTATCLR = EEPROM_INTSTATCLR_PROG_CLR_ST_MASK;

  programming = true;
  EEPROM_ARRAY[word] = value;

  const bool completed = await_end_of_program();
  programming = false;

  return completed;
}

/** @} */
