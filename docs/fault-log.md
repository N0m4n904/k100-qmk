# Fault log

What the keyboard records before it stops, where that record lives, how to read it, and how to
prove the log on the keyboard with the diagnostic hang build.

## Status

- Proven on the keyboard with the hang build: all three hang requests put the keyboard in the
  bootloader, and after a normal image was written over it the log showed each crash with a PC
  that resolves to the requested function. `BASEPRI` read as locked only for the locked hang.
- It has recorded a real crash: a write into flash from the USB interrupt, reported in issue #1
  and fixed in 1.1.1 by `chibios/patches/0016-endpoint-zero-states-and-serve-order.patch`.

## Design

A keyboard that stops ends with a watchdog reset into Corsair's bootloader, then a power cycle
that clears the RAM. The record therefore has to be in the EEPROM before the reset.

`fault_log.c` places two rings right after the region reserved for QMK. The shape of what QMK
stores does not change, so the log costs nobody their keymap.

| Ring | Slots | Words each | Records |
| --- | --- | --- | --- |
| events | 240 | 2 | what it was, when, how many were not written before it |
| crashes | 8 | 8 | what it was, when, PC, LR, xPSR, CFSR, the fault address, `BASEPRI`, which event it came after, the time of the last pass through the main loop |

- 544 words in all: words 544 to 1087 at the sizes set in the driver.
- Two rings, so a host that reconnects over and over cannot push out the crash the log exists
  for.
- An erased slot, a garbage slot and a write cut short all read as empty. The first failed
  write stops writing until the next boot.

### Events

- Boot, USB reset, configured, suspend and wakeup.
- The host going and coming back, as `host_presence.c` reads the frames
  (see [lighting.md](lighting.md#host-presence-read-off-the-bus)).
- This firmware jumping to the bootloader on request.

A reset the host repeats while the keyboard is already unconfigured is not recorded: QMK's hook
reports a state, and the state has not changed.

### Crashes

A crash is the watchdog warning or one of the four fault vectors. `lpc546xx_crash.c` in the
ChibiOS port has a handler for each.

- The warning comes at most 1023 watchdog ticks before the timeout, about 8 ms.
- It runs at priority zero, above the kernel's mask, so a loop stuck with the kernel locked is
  caught too. Nothing it reaches may call the kernel, including the timer QMK provides.
  `tools/check-firmware-image.py` walks the calls in the image and fails any call from the crash
  capture that reaches something outside its allowlist.
- The handler feeds the watchdog once (each EEPROM word takes milliseconds), writes the record,
  and resets through an invalid feed. `WDTOF` is then set as it would have been, and the
  keyboard still goes to the bootloader.
- A loop stuck with interrupts disabled through `PRIMASK` is reset with nothing recorded.

### How long a stall takes to show

- About 8 s, measured from the hang request to the keyboard leaving the bus.
- That is the timeout inherited from the bootloader. `TC` reads 400000; the 3.2 s that gives at
  the nominal watchdog clock is not what the part does.
- `board_init()` widens the timeout for startup and `keyboard_post_init_kb()` puts it back.
- A keyboard unplugged within those seconds records nothing.

### What counts as progress

Three things keep the main loop from coming round without it being stuck. Each step of them is
bounded, so each feeds the watchdog:

- A word programmed by QMK's EEPROM driver, in the one `program_word()` that the erase and the
  block write use, so Fn+Backspace and a keymap reset cannot outlast the timeout. The feed is in
  that driver and not in `lpcEepromWrite()`, because the crash handler calls `lpcEepromWrite()`
  and must not feed again after its one feed.
- A character of a macro, and each 100 ms of a macro delay, by
  `qmk/patches/0007-send-string-delay-tick.patch`. The main loop does not scan the matrix or
  draw the lighting until the macro has finished.
- Startup, under the widened timeout.

### Wear

- There is no head word. Each entry has a sequence number and the newest is found by reading
  them, so every slot is written once per pass through its ring.
- NXP guarantees 100000 cycles (data sheet Rev. 2.8, table 23). The sheet does not say whether
  that wears a word or its 128-byte page, so the page is what is counted.
- The write budget is set so that a host doing nothing but reconnect does not wear out the ring
  in ten years: about one event per seven minutes, after a burst of 32 that covers ordinary
  sleeping and waking.
- Events past the budget are counted: the next entry written says how many came before it, up
  to 31.
- The burst is per boot, so a hub that cuts the power to the keyboard over and over is limited
  by how fast it boots.

## Reading it

`Last crash` and `Last USB event` under Firmware, Diagnostics in VIA show the newest entry of
each ring, since a label cannot page. To print all of it, or to empty it:

```sh
python3 tools/k100-fault-log.py
python3 tools/k100-fault-log.py --clear
```

`qmk/test/test-fault-log.sh` runs the log on the host against an EEPROM in an array, and decodes
what it builds with `tools/k100-fault-log.py`.

## Proving it on the keyboard: the diagnostic hang build

The hang build stops the main loop on request, so the log can be checked without anybody
unplugging anything.

1. Build it. `qmk/test/build-k100-variants.sh <dir>` builds it as `<dir>/images/hang` next to
   the normal image. On its own:

   ```sh
   qmk/test/build-k100.sh <dir> K100_DIAGNOSTIC_HANG=yes
   ```

2. Flash it, then ask for one of three hangs:

   ```sh
   python3 tools/k100-fault-log.py --hang unlocked
   python3 tools/k100-fault-log.py --hang locked
   python3 tools/k100-fault-log.py --hang fault
   ```

   A build without `K100_DIAGNOSTIC_HANG` says so and does nothing.

3. The keyboard goes to the bootloader, after the stall time above for the first two. Write a
   normal image over it, which leaves the EEPROM alone.
4. Read the log. It has to show the crash with a PC that
   `arm-none-eabi-addr2line -fe <elf of the hang build>` puts in `hang_with_kernel_unlocked`,
   `hang_with_kernel_locked` or `fault_on_purpose`, and `BASEPRI` reading as locked only for
   `locked`.
