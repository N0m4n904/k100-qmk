# Recovering the K100

How to get the keyboard back to Corsair's bootloader, the two rules that keep that possible, and
what the one brick taught. Re-read this before any write to the keyboard.

Evidence from Corsair's updater bundle and from ckb-next is described in `firmware-format.md`
and `bragi-firmware-update.md`.

## Hold B and L while plugging in

Pull both USB plugs, hold `B` and `L` and nothing else, and plug in while holding. The keyboard
comes up as Corsair's bootloader (`bcdDevice 0x000a`), and `k100-bragi flash` can replace
whatever firmware was on it. This needs no tool, no programmer and no working firmware, only an
intact bootloader, which Rule 1 protects.

Measured on the keyboard:

```
[ 29.193s] GONE      10-2  1b1c:1b7c
[ 54.912s] APPEARED  10-2  1b1c:1b7c  bcdDevice=000a
           product='CORSAIR K100 RGB Optical-Mechanical Gaming Keyboard'
```

### The decoded decision

The bootloader registers a callback at `0x330` and runs its own matrix scan at `0x1e38`. The
scan sets up eighteen sense lines, masks each row to the positions that carry a key, and calls
the callback with `row * 18 + col`. The callback sets one flag per position below:

| Flag | Position | Matrix | Key |
| --- | --- | --- | --- |
| `0x200002a6` | `1` | row 0, column 1 | Esc |
| `0x200002a7` | `0x4f` | row 4, column 7 | B |
| `0x200002a8` | `0x40` | row 3, column 10 | L |
| `0x200002a5` | anything else | | |

The decision at `0x444` stays in the bootloader (`0x458`) only when B is down, L is down,
nothing else is down and Esc is **not** down. Otherwise it starts the application. Holding
Escape therefore guarantees the application starts. The positions are this keyboard's own
matrix and map through `qmk/keyboards/corsair/k100/keyboard.json`.

## Layers of recovery

### Layer 1: the Bragi bootloader

Software only, and the primary route.

- The bootloader is a separate, independently versioned flash region. Bragi reports
  `BOOTLOADER_VERSION` apart from `FIRMWARE_VERSION`, and this keyboard reports
  `fw 0.32.6, bld 0.10.45` (stock), matching ckb-next's record of a real K100.
- The image-type enum lists `FIRMWARE = 1` and `BOOTLOADER = 2` as separate types.
- Corsair's updater treats a device in bootloader mode as a supported state: it always offers an
  update (`let needs = !!device.inBootloader; ...`) and adds a "Bootloader Notice" step.
- That updater is a web page using WebHID, which cannot write to the Bragi interface on Linux
  (see `bragi-firmware-update.md` and `udev/README.md`). From Linux, `k100-bragi` does the same
  transitions over usbdevfs. Otherwise arrange a Windows machine before the keyboard goes into
  bootloader mode.

### Layer 2: the LPC54605 ROM ISP

The boot ROM is mask ROM and survives anything in flash, including the bootloader. ISP is
selected by pin state at reset: the ISP pin together with `PIO0_4` and `PIO0_5`. The K100 has no
ISP pinhole, so this needs the case open. The ROM then speaks UART (`lpc21isp`, NXP `blhost`).
Its USB ISP mode uses the full-speed controller, and the keyboard connector is wired to the
high-speed one (`pin-mapping.md`), so USB ISP cannot be reached through the keyboard cable.

#### Lead: extra contacts at the USB passthrough connector

Unverified and secondhand. Source: CAC2244, "K100: Removal of original thick cord to use USB
pass-through port as input!", <https://www.youtube.com/watch?v=MEwbK5u6r_k> (channel
<https://www.youtube.com/@cac2244>).

The video reports an additional connector inside the passthrough port along with a ground
contact, and its author speculates it relates to reset. If those contacts are reset, the ISP
pins and ground, Layer 2 becomes reachable without a full teardown. They could equally be a
shield ground, a data pair or a manufacturing fixture.

Checks, cheapest first:

1. Photograph the passthrough connector and count the contacts.
2. Continuity-test each contact against ground, the MCU reset and `PIO0_4` / `PIO0_5`.
3. If a reset line is confirmed, hold it while plugging in and check whether the ROM ISP
   answers.

The passthrough data path itself is not a way in: a USB stick in it reaches the host directly
and the MCU is not in that path.

#### Escape at plug-in is a settings reset

Corsair's procedure (unplug, hold Escape, plug in, hold until the lighting flashes, replug)
resets settings and clears onboard profiles, so saved lighting and hardware macros are lost. It
is not a bootloader entry: the decoded decision above starts the application whenever Escape is
down. Escape and G1 were each held through a verified power cycle for a minute with every
vendor ID watched at 20 ms, and nothing new enumerated.

### Layer 3: SWD

This is the route that recovered the bricked keyboard. A Raspberry Pi drives SWD directly
(3.3 V on both sides) through the unpopulated header `J1` beside the controller, with jumper
wires pushed into its plated holes. Debug access is enabled on this unit: the port attached
first try and all 512 KB read out. Procedure and background: [`../swd/README.md`](../swd/README.md).

## The two rules

### Rule 1: never write a bootloader image

Only write image type `FIRMWARE = 1`, never `BOOTLOADER = 2` or `FIRMWARE_WITH_BOOTLOADER = 3`.
A damaged bootloader removes Layer 1 and the B+L route and leaves only the hardware layers.

Corsair's own tool follows this rule: when a bootloader update would be needed it logs
`"Chip needs isp update which is not supported for now"` and continues without one.

### Rule 2: demonstrate recovery before it is needed

Prove the round trip with official images only, while the keyboard is healthy and before any
custom firmware is written:

0. **Replug the keyboard**, both plugs, and run nothing else against it first. A failed HID
   client (Corsair's web updater is one) leaves the vendor command endpoint unresponsive until a
   power cycle. This is a precondition, see `bragi-firmware-update.md`.
1. Enter the bootloader: `SET OPERATING_MODE 3`.
2. Flash the older official image, 0.30.257.
3. Confirm it boots and reports the older version.
4. Flash 0.35.288 back and confirm again.
5. Exit via `BOOTLOADER → SELF_OPERATED → HOST_CONTROLLED`.

```sh
k100-bragi info                                                              # step 0, read-only
k100-bragi enter-bootloader                                                  # step 1
k100-bragi flash firmware/Heracles_Application_Firmware_v0.30.257.bin --commit  # step 2
k100-bragi exit-bootloader && k100-bragi info                                # step 3
k100-bragi flash firmware/Heracles_Application_Firmware_v0.35.288.bin --commit  # step 4
k100-bragi exit-bootloader && k100-bragi info                                # step 5
```

Steps 1 and 5 are optional. The manifest lists `"operating-modes": ["host-controlled",
"bootloader"]` for a firmware write, host-controlled first, and Corsair's updater prefers it.
`k100-bragi reset` re-enumerates the keyboard as a software stand-in for the replug.

### Rule 2 was carried out

On the keyboard, with Corsair's verified image, written from host-controlled mode:

```
before   firmware 0.32.6,  bootloader 0.10.45, SelfOperated, 1024-byte reports
         wrote 150908 bytes in 148 chunks (1017 then 1021), file id 3
         applied as Firmware with checksum 0x835570e1, acknowledged
         rebooted, back in SelfOperated
after    firmware 0.35.288, bootloader 0.10.45, SelfOperated, 1024-byte reports
         bcdDevice 0.20 -> 0.23, three interfaces, usbhid bound to all of them
```

Entering and leaving the bootloader with nothing written is also proven ("The mode round trip,
proven" in `bragi-firmware-update.md`). Both official images match Corsair's published sha512
hashes.

## What the write path refuses

`k100-bragi flash` checks the image before anything is sent. `verify-image` runs the same checks
offline.

| Refused | Why |
| --- | --- |
| Any image type but `FIRMWARE = 1` | Rule 1 |
| A declared length that differs from the file | a truncated download would look valid |
| A CRC that does not match the contents | the only integrity check the format has |
| An image larger than the application region | it would not fit behind the bootloader |
| An image for another product id | `1bc5` is a different chip |
| An even entry point | not a Thumb address, the bootloader would fault branching to it |
| An entry outside `0x1002c..0x80000` | branches into the bootloader or into nothing |
| A mode the manifest does not list | self-operated refuses file commands |
| Without `--commit` | the default is a dry run that sends nothing |

`flash` and `enter-bootloader` open exactly one product id (`0x1b7c` unless `--device` says
otherwise) and refuse an ambiguous bus. Read-only commands and `exit-bootloader` open any
Corsair device, because a keyboard in bootloader mode may report an unknown product id.

## How the bootloader is entered: WDTOF

The bootloader stays when it finds `WDTOF` set, the flag a watchdog reset leaves behind. Its
startup reads the watchdog at `0x4000C000` first:

```
0x1108   r0 = WWDT->MOD & 1            WDEN
0x1118   r0 = (WWDT->MOD >> 2) & 1     WDTOF
0x1128   WWDT->FEED = 0, twice         invalid feed: immediate watchdog reset

3ea:  bl 0x1108          WDEN set?
3ee:  cbz r0, 0x40a      no  -> carry on
3f0:  ...AIRCR SYSRESETREQ...    yes -> reset again
40a:  bl 0x1118          WDTOF set?
40e:  bne 0x49a          yes -> stay in the bootloader
412:  ...                no  -> scan the keys, check the image, launch
```

Corsair's application enters the bootloader by an invalid feed sequence at `0x12a38`
(`WWDT->FEED = 0` twice). `k100_enter_bootloader()` does the same through
`lpcWwdtForceReset()`, and needs no EEPROM, USB or matrix. It returns `false` only when no
resetting watchdog is running.

Measured before the firmware used it: those two writes made over SWD while this firmware ran
moved the keyboard from `bcdDevice 0001` to `000a`.

### Why the first reading was wrong

`SET OPERATING_MODE` (handled at `0x12f8a`) range-checks 1 to 7, then the setter at `0x1593c`
writes the mode to EEPROM word 2 (`0x40108008`) and arms a 10 ms timer that calls
`NVIC_SystemReset`. This project first copied that: write word 2, read it back, soft-reset. With
the bus watched by `tools/watch-bootloader-route.py`, `Fn+Esc` reset the keyboard and it came
back as this firmware 0.67 s later. The write and read-back had succeeded, and the bootloader
ignored them. The EEPROM word is for reporting the mode over Bragi, and `GPREG[1]`, also set by
the stock application, is read only by the Bragi property handler in the bootloader.

### Bootloader mode does not survive a power cycle

Put into bootloader mode and fully power-cycled, the keyboard came back running the
application (`bcdDevice 0x23`). A power cycle always returns to the application, so it is not a
rescue for firmware that hangs. B+L is.

Unplugging means both USB plugs: the keyboard runs on either one alone. `k100-bragi reset` is a
USB port reset that avoids reaching behind the desk.

### The EEPROM trap

| What | Where |
| --- | --- |
| EEPROM controller | `0x40014000` |
| EEPROM memory window | `0x40108000`, 16 KB, word-addressable |
| Operating mode | word 2, `0x40108008` |
| Clock gate | `AHBCLKCTRL0` bit 9 |

The cell powers itself down. An access while `PWRDWN` (controller offset `0x18`) is set takes a
bus fault, and a programming cycle started while it is down never completes. `lpcEepromStart()`
clears it. This is what bricked the keyboard (see below). `lpcEepromWrite()` polls for
completion with a bound and returns `false` instead of spinning.

## Routes back from this firmware

QMK does not implement Bragi, so once this firmware runs `k100-bragi` cannot talk to it. Each
route depends on a different part of the firmware being right:

| Route | Depends on | Covers |
| --- | --- | --- |
| B+L at plug-in | the bootloader only | anything in the application |
| `Fn+Esc` (`QK_BOOT`) or VIA's Bootloader Jump button | USB and the matrix | an ordinary reflash |
| One top-row key held at power-on | the matrix read only | USB broken, keyboard otherwise alive |
| USB recovery timeout | neither | firmware that a host cannot configure |
| Crash handler | the fault handler | a fault: it records the crash, then forces the watchdog reset |

### Which key

Any single key on the top row: Escape, G1, a function key, Print Screen. The strobe and sense
assignment was decoded from Corsair's firmware, and G1 (column 0) sits next to Escape
(column 1), so a named column would move one key over with any off-by-one.
`recovery_key_held()` instead asks whether exactly one populated sense on row 0 differs from
all the others, four samples running with the same key. That is true for either switch polarity
and pull direction, and a garbage read rarely produces exactly one odd bit out of seventeen.
Column 14 has no key on row 0 and is excluded.

### Where the key check sits

The check is the first thing `keyboard_pre_init_kb()` does, and nothing goes above it. That hook
is reached from `keyboard_setup()`, before QMK starts USB:

```c
int main(void) {
    platform_setup();     // halInit(): clocks, palInit, boardInit; then chSysInit()
    protocol_setup();     // usb_device_state_init(), trivial
    keyboard_setup();     // matrix_setup(); keyboard_pre_init_quantum() -> keyboard_pre_init_kb()
    protocol_pre_init();  // init_usb_driver()
    keyboard_init();      // matrix_init(), RGB init, ...
    while (true) { ... housekeeping_task(); }
}
```

So it runs after the clocks and the kernel, which it needs for `wait_us()`, and before the USB
driver, the matrix init and the LED driver.

### What the USB timeout must not do

It must not fire when there is no host. From inside, "no host yet" looks like "USB broken".

- The countdown starts at the first frame a host sends (`host_presence.c` reads the frame
  counter, `usb_recovery.c` decides) and runs for 30 s (`K100_USB_WATCHDOG_MS`). Only a
  configuration ends it. A host that sends frames and then gives up still triggers it.
- `qmk/test/test-usb-recovery.sh` runs the decision on the host.
- If `k100_enter_bootloader()` fails, the main loop stops feeding the watchdog, so the watchdog
  reset reaches the bootloader instead.
- Not covered: a firmware that never attaches to the bus sends nothing a host could answer.
  Use B+L or a top-row key at power-on.

History of this rule:

- Counted from boot, it fired on cold boots: the motherboard powers the keyboard at the start
  of POST, ten seconds passed before the kernel enumerated, and the host first saw
  `bcdDevice 0.0a`.
- Counted from `USB_READY`, it started at boot anyway, because `usbStart()` sets that state. A
  suspend also ended it, and QMK reports one on an idle bus 79 ms after power-up. On 2026-11-20
  a boot saw neither, and the keyboard was found in the bootloader with only `host gone` in the
  fault log.
- Under the earlier rule it caught a real failure: a build that declared the vendor endpoints as
  bulk was never configured and was found as `bcdDevice 0.0a`.

Not yet watched under the current rule: a keyboard behind a hub switched to a computer that is
off staying in this firmware for more than 30 s, and the bulk-endpoint build coming back as
`0.0a` once the host gives up.

### What the fault log records

`bootloader_jump()` and the VIA jump command log `K100_EVENT_BOOTLOADER_JUMP` before calling
`k100_enter_bootloader()`. The key route and the USB timeout log nothing, so a jump with neither
a logged event nor a crash in front of it came from one of those two. A failed or stuck log write
does not stop the jump that follows.

## The inherited watchdog

Corsair's bootloader starts the windowed watchdog before handing over, and once `WDEN` is set and
fed it runs permanently. This firmware has to feed it throughout. Unfed, the firmware looked like
an image the bootloader rejected: the keyboard came back in bootloader mode within seconds. A
marker delay that fed the watchdog ran 23 s against the 2 s of every unfed attempt, which showed
the firmware had been running.

The timeout as the bootloader leaves it: `TC` 400000, 3.2 s at the nominal watchdog clock. A
stuck main loop was measured leaving the bus after about 8 s.

| Feed | Why |
| --- | --- |
| `early_hardware_init_pre()` | before `crt0` initialises RAM |
| `board_init()` | after `halInit()`, also widens the timeout for startup |
| `keyboard_pre_init_kb()` | before QMK starts USB |
| `keyboard_post_init_kb()` | `lpcWwdtSetTimeout()` puts the inherited timeout back |
| `housekeeping_task_kb()` | every main loop pass |
| `program_word()` in the EEPROM driver | after each word, an erase or keymap reset can outlast the timeout |
| `send_string_delay_tick_kb()` | each character and each 100 ms of a macro delay |
| crash handler in `lpc546xx_crash.c` | once, to write the record before the reset |

Nothing feeds from a timer interrupt, so firmware that wedges with interrupts running is still
reset. A periodic feed on a ChibiOS virtual timer crashed when armed and was removed.

The image is accepted without a signature: an image identical to Corsair's except for its
version, checksummed by this project, boots. The container CRC is the only integrity check.

## The brick, 18 to 19 October 2026

**What was flashed.** A build meant to test `k100_enter_bootloader()` on hardware, which then
wrote the EEPROM mode word. Its boot order was:

```
bl lpcWwdtFeed
mark 0 s
mark 10 s
bl k100_enter_bootloader        <- untested call
mark 40 s
bl k100_matrix_configure_pins   <- held-key check, ~50 s into boot
```

The EEPROM write faulted on the powered-down array (`PWRDWN` never cleared, bus error at
`0x40108000`). The fault handler spun without feeding, the watchdog reset the part, and the
bootloader started the same image again, about every eleven seconds. It never reached USB.

**Why both routes were lost.** The held-key check sat behind the faulting call, and the USB
timeout needs the main loop. The keyboard then showed no enumeration attempt in the kernel log,
and Escape and G1 held through a power cycle did nothing (Escape forbids the bootloader; B+L was
not known yet).

Before that, an earlier build had reached a state no tool could reach: running, never
enumerating and feeding the watchdog, because the fallback latched instead of resetting when the
EEPROM write failed. It came back only because a power cycle ended in the bootloader. That
produced the rules above: the key check comes first, and a failed route stops feeding the
watchdog. Never flash an image whose only way back is untested.

**How it was recovered** on 19 October with a Raspberry Pi 4, four jumper wires and no
soldering (details in [`../swd/README.md`](../swd/README.md)):

1. Measured each `J1` pin with the Pi's pull-up and pull-down for 45 s across several watchdog
   restarts. Pins 2 to 5 never changed in about 1300 samples, so the chip did not drive them.
2. Swept ordered pairs of those pins. `J1` pin 3 (SWCLK) and pin 2 (SWDIO) answered with
   `DPIDR 0x2ba01477`.
3. Read all 512 KB twice with the core halted and compared the passes.
4. Re-read the first `0x200` bytes after letting the part run, because the boot ROM shadows
   them straight out of reset. The word at `0x1c` is the two's complement of the seven before
   it (NXP's boot checksum), which shows the 64 KB bootloader image is complete.
5. Erased flash sector 2 (`0x10000` to `0x17fff`) and read it back. That removed the container
   header.
6. The bootloader stayed and enumerated: `bcdDevice=000a`, original serial number.
7. `k100-bragi flash Heracles_Application_Firmware_v0.35.288.bin --commit` wrote 150908 bytes.
   The keyboard came back `SelfOperated`, firmware 0.35.288, `bcdDevice=0023`, three
   interfaces, `physical layout Iso`.

Total written through the probe: one 32 KB erase. On the Pi's own USB port the bootloader dropped
the port into `cannot reset (err = -71)` after 32 s, so do the USB half on a properly powered
host.

## Boot stages and faults

Every fault below looked the same from outside: the keyboard away for a few seconds and back in
bootloader mode. They were found by holding the keyboard off the bus for a known time at each
boot stage (`K100_USB_DIAGNOSTIC` in `bootloader.c`), feeding the watchdog while waiting, and
reading the absence on the host.

| Fault | Fix |
| --- | --- |
| Inherited watchdog never fed | the feeds above |
| `chSysPolledDelayX` used for the USB PHY delay before `chSysInit()` enables the DWT | plain loop |
| `DWT->CTRL` write faults: the DWT is not accessible on this part | `chibios/patches/0002-optional-dwt-enable.patch`, `CORTEX_ENABLE_DWT FALSE` |
| Flash wait states set for 48 MHz while still at the ~180 MHz the bootloader hands over | `lpc_clock_init()` goes to the slowest setting, changes clock, then drops |
| Periodic watchdog feed on a virtual timer crashed when armed | removed |
| USB PHY and PLL powered in `PDRUNCFG0`, belong in `PDRUNCFG1` bits 0 and 1 | correct register |
| Without the DWT, `wait_us()` never returned | RIT as the realtime counter: `lpc546xx_rit.c`, `0007-external-realtime-counter.patch` |
| `CH_CFG_ST_TIMEDELTA 2` asks SysTick for a free-running mode it cannot do, so `chThdSleep()` never returns | `CH_CFG_ST_TIMEDELTA 0` at 10 kHz, `0008-systick-freerunning-guard.patch` |
| SysTick priority 8 truncates to 0 on a part with three priority bits | `0011-systick-priority-is-a-level.patch`, see [`scheduler-stall.md`](scheduler-stall.md) |

NXP's `SYSCON_<REG>_<FIELD>` macros carry no register index. `PDRUNCFG`, `AHBCLKCTRL` and the RIT
gate (`AHBCLKCTRL1` bit 1, not `AHBCLKCTRL0` where bit 1 is `ROM`) all hit this. Take the index
from NXP's clock and power drivers. `tools/check-firmware-image.py` refuses an image that
references the DWT and requires one that references the RIT.

Lessons for reading absences:

- The marker loop costs about ten cycles per iteration, not five: a marker asking for *n* s
  keeps the keyboard off the bus about 2.28 *n* s at 48 MHz. Check a reading by lengthening one marker and
  confirming the total grows by the same amount.
- The bootloader starts a failing image once: one 10 s mark in `early_hardware_init_pre()` gave
  14.31 s against a 8.15 s baseline.
- Check an instrument can produce its signal before believing its absence. A boot counter kept
  in SRAMX survived reflashes and silently suppressed every marker, and
  `CH_CFG_SYSTEM_TICK_HOOK` is never called in tickless mode.

### Before the key check

| Stage | Unbounded waits | Confidence |
| --- | --- | --- |
| `crt0`, `__cpu_init` | none | small, needs the SRAM clock enable |
| `halInit()`: clocks, `palInit()` | two `lpc_set_divider` waits on `REQFLAG` | FRO 48 MHz to core and USB, PLL lock wait compiled out, fields checked by `chibios/test/check-registers.sh` and the PAL encoding check |
| `chSysInit()` | none | ChibiOS's own |

A hang here is beyond the firmware's own routes. B+L still covers it.

## Reading the result of a custom flash

`k100-bragi` timing out afterwards is expected: QMK has no Bragi interface. Read `bcdDevice`
instead. Vendor and product id stay `1b1c:1b7c` for all three programs.

| `bcdDevice` | Running |
| --- | --- |
| `0.23` | Corsair's application, firmware 0.35.288 |
| `0.0a` | Corsair's bootloader, 0.10.45 |
| `1.30` | this firmware, 1.3.0 (`device_version` in `keyboard.json`) |
| `1.20` `1.13` `1.12` `1.11` `1.10` `1.01` `1.00` `0.30` `0.21` `0.20` `0.10` `0.01` | earlier builds of this firmware, listed in `tools/k100_usb.py` |

Read the hex if the printed forms are easy to confuse: `0x0010` is this firmware 0.1.0, `0x000a`
is the bootloader.

After writing a custom image:

1. `lsusb -v -d 1b1c:1b7c | grep bcdDevice`: the version just written means it booted.
2. Type, and read `bcdDevice` again. Corsair's bootloader types too: a sweep of 104 keys once
   came from the bootloader while the firmware under test had been gone for minutes.
3. `0.0a` means a route back fired or the bootloader kept the keyboard. Nothing at all: B+L.

### How long a working boot takes

Applying Corsair's 0.35.288 from bootloader mode, the keyboard was gone for 0.76 s and came back
as `bcdDevice=0023`. An apply starts the image it wrote, so the mode reported afterwards shows
whether the image came up (`SelfOperated`) or not (`Bootloader`). An absence of several seconds
means something ran and stopped. One failing custom image was away 8.15 s, then sat in the
bootloader with no further bus activity for 115 s.

## What the bootloader does after an unforced watchdog reset

**Measured, still unexplained.** The brick record says the bootloader started the faulting image again after each
watchdog reset and never came onto the bus. That contradicts WDTOF: after a watchdog reset the
bootloader stays and enumerates as `0.0a`.

The bootloader touches the EEPROM before it reads WDTOF. Its main at `0x2134` runs:

| Step | Address |
| --- | --- |
| clocks and pins | `0x6ec`, `0x600` |
| EEPROM init: command 6, then an unbounded wait for `INTSTAT` bit 2 | `0x1640`, wait at `0x3c98` |
| watchdog still running: reset again | `0x3ea` |
| WDTOF set: stay; otherwise scan B+L, check the image, start it | `0x40a` |

So an EEPROM that never finishes command 6 would stop the bootloader before WDTOF and before
B+L. Two explanations fit the record:

- **A:** the EEPROM state the image left survives a watchdog reset and blocks that wait.
- **B:** the reset was not a watchdog reset, so WDTOF was clear and the bootloader started the
  image.

### Measuring it

The `hang-timeout` image (`K100_DIAGNOSTIC_HANG=yes K100_DIAGNOSTIC_RESET_BY_TIMEOUT=yes`, built
by `qmk/test/build-k100-variants.sh`) adds three hangs. In that image a crash records nothing and
waits for the watchdog, as the image of 18 October did.

| `--hang` | What the firmware does |
| --- | --- |
| `timeout` | interrupts off, loops without feeding |
| `eeprom_read` | powers the EEPROM down, reads the last word, loops |
| `eeprom_write` | powers the EEPROM down, programs the last word, loops |

The last word (4095) holds nothing: the bootloader uses words 0 to 31, this firmware 32 to 1087.

| `timeout` | `eeprom_read` or `eeprom_write` | Meaning |
| --- | --- | --- |
| `0.0a` | `0.0a` | neither; the image of 18 October differed in some other way |
| `0.0a` | nothing on the bus | A |
| `0.0a` | `1.30` | B |
| anything else | | WDTOF does not work as read above: stop |

Each step needs a way back without SWD:

- After `timeout`: `tools/k100-update.py` writes an image, or a power cycle starts this firmware.
- After the EEPROM hangs: unplug both cables and plug them back in. Without power no EEPROM
  state survives, WDTOF is clear, and the image starts normally, because it hangs only on request.
- If it does not come back: B+L at plug-in, then write 1.3.0.

Procedure, with the bus watched by `tools/watch-bootloader-route.py` throughout:

1. `tools/k100-backup.py --save`, and have the 1.3.0 image ready.
2. Write the `hang-timeout` image with `tools/k100-update.py`.
3. `tools/k100-fault-log.py --hang timeout`. Go on only if the keyboard comes back as `0.0a`.
4. Write the `hang-timeout` image again, then `--hang eeprom_read`. Run `--hang eeprom_write`,
   after writing the image once more, only if `eeprom_read` does not reproduce the brick.
5. Write 1.3.0 and `tools/k100-backup.py --restore`.

### Result, 15 December 2026

Once each, on this unit, with the time measured from leaving the bus:

| `--hang` | Came back as | After |
| --- | --- | --- |
| `timeout` | `0.0a` | 0.48 s |
| `eeprom_read` | `0.0a` | 0.65 s |
| `eeprom_write` | `0.0a` | 0.67 s |

Neither A nor B: the bootloader keeps the keyboard after an unforced watchdog reset, also with
the EEPROM left powered down, read or programmed. The image of 18 October differed in something
these hangs do not reproduce. The time before leaving the bus was not measured, so that each
reset came from the watchdog rests on the code, not on a reading.

## Remaining unknown and residual risk

- **ECRP and debug lock on other units.** This unit has neither: SWD attached and all 512 KB
  read twice. NXP community threads describe LPC546xx parts shipped with SWD disabled and ECRP
  set so a failed ISP write bricks them. Another unit may differ.
- **Whether the bootloader checks more than the CRC.** It stays when the container header is
  erased, and starts an image with a valid CRC even when that image faults.
- **Why the bootloader started the image of 18 October again.** An unforced watchdog reset
  does not do that today; see the result above.
- **The bootloader itself.** Every route except SWD and ROM ISP needs it intact, and no public
  copy exists. Rule 1 protects it, and the SWD dump (kept out of the repository in
  `firmware/`, see [`../swd/README.md`](../swd/README.md)) is the only other copy.
- The application is linked at `0x00010400`, behind the bootloader, and `swd/erase-sectors.sh`
  and `swd/write-image.sh` refuse sectors 0 and 1 without `--i-have-a-verified-dump`.
