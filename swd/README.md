<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Recovering a K100 with a Raspberry Pi

How to read, erase and rewrite the flash of a Corsair K100 that does not start, with a Raspberry
Pi as the SWD programmer. This page needs no other document from the project.

A K100 bricked on 18 October 2026 was recovered this way on 19 October, with a Pi 4, four
jumper wires and no soldering.

**Try this first:** pull both USB plugs, hold `B` and `L` and nothing else, and plug in. If the
keyboard comes up as `1b1c:1b7c` with `bcdDevice 0x000a`, Corsair's bootloader has it and no
wires are needed. See [`../docs/recovery.md`](../docs/recovery.md).

## The device

- Corsair K100 RGB, OPX optical switches, USB `1b1c:1b7c`.
- Controller: NXP LPC54605J512ET100, Cortex-M4F, 3.3 V.
- 512 KB flash at `0x00000000`, 160 KB SRAM at `0x20000000`, 32 KB SRAMX at `0x04000000`.
- Corsair's bootloader in the first 64 KB, the application from `0x00010000`.

## What was wrong with the bricked unit

A software brick: nothing was over-volted, the bootloader was never written, and the chip
attached over SWD and ran Corsair's firmware again afterwards.

The application in flash wrote to the EEPROM array at `0x40108000` while the EEPROM was powered
down (the `PWRDWN` bit at controller offset `0x18` was never cleared). The access took a bus
fault, the fault handler spun without feeding the watchdog, the watchdog reset the part, and the
bootloader started the same image again. The cycle repeated about every eleven seconds and never
reached USB, so the keyboard never appeared on the bus. Escape and G1 held at power-up changed
nothing.

## Safety rules

1. **Never connect the Pi's 3.3 V or 5 V pin to the keyboard.** The keyboard powers itself
   from USB, and two supplies tied together can damage a board that is only soft-bricked.
   Nothing here needs a supply pin.
2. **Power the keyboard from the Pi's own USB port** for the SWD work. The cable then provides
   the shared ground SWD needs, and no ground wire is required.
3. **Dump the whole flash before erasing or writing anything.** No public copy of Corsair's
   bootloader exists, and Bragi exposes no file id for it, so it cannot be read over USB. Keep
   `0x00000000` to `0x0000ffff` separately: that is the bootloader.

## What the Pi needs

```sh
sudo apt install openocd
openocd -c "adapter list" 2>&1 | grep linuxgpiod
```

The second command must print something. The scripts use `linuxgpiod`, which goes through the
kernel GPIO device, so every Pi model works with the same settings. Run everything as root,
because `/dev/gpiochip0` is root-owned.

## Wiring

On the keyboard the connection point is **`J1`**: six plated through-holes at 0.1 in pitch beside
the main controller and its crystal, pin 1 marked by a square pad and a silkscreen triangle. A
jumper wire pushed into a hole and taped down makes enough contact. Test points `TP42` to `TP45`
sit beneath pins 2 to 5.

Measured on one unit, pin 1 leftmost:

| `J1` pin | Measured | Pi GPIO (header pin) |
| --- | --- | --- |
| 1 | supply, held high | never connect |
| 2 | SWDIO | GPIO22 (15) |
| 3 | SWCLK | GPIO23 (16) |
| 4 | signal, pulled up | unused |
| 5 | signal, pulled up | unused |
| 6 | ground | not needed when powered from the Pi |

GPIO23 and GPIO22 are the defaults in `swd-session.sh`, so the scripts need no pin arguments on a
K100. `--swclk`, `--swdio` and `--srst` override them. Only pins 2 and 3 were identified by
what they do. Steps 1 and 2 re-check the header in case it differs between board revisions.

`rpi4-swd.cfg` is for running OpenOCD by hand and uses another assignment (SWCLK GPIO25,
SWDIO GPIO24, nRESET GPIO23). The scripts do not read it.

nRESET is optional (`--srst`). Reading flash goes through the debug port bus bridge and does not
need the core stopped.

## Step 1a: survey the header

```sh
sudo swd/identify-header.sh 24
```

Wire Pi GPIO24 to `J1` pin 1, run, note the verdict, move to the next pin. Six runs. Each pin is
read once with the Pi's pull-up and once with its pull-down. Reading is passive.

On the bricked unit pins 1 to 5 read high and pin 6 low. Pin 6 is ground, and pin 1 is the only
high pin without a test point beneath it, so pins 1 and 6 are supply and ground. **Never drive
pin 1 or pin 6.** Driving a supply rail low shorts the keyboard's regulator.

## Step 1b: check the four signals are not driven

A single reading cannot tell a pull-up resistor from a chip output. A chip in reset has every
pin high-impedance, and a failing firmware is restarted by the watchdog every eleven seconds or
so, so sample across several restarts:

```sh
sudo swd/identify-header.sh --watch 45 24
```

Run it on pins 2, 3, 4 and 5.

- **Never changes:** a resistor on the board. Safe to drive.
- **Changes at any point:** the chip drives that pin. Leave it out of step 2.

On the bricked unit pins 2 to 5 never changed in about 1300 samples across some sixteen restarts.

## Step 2: find SWDIO and SWCLK

```sh
sudo swd/find-swd.sh 24 25 23 22
```

Wire the safe pins to those GPIOs in any order. The script tries every ordered pair until the
debug port answers with its ID code. A wrong pair reads all-ones and OpenOCD gives up in under a
second. On the bricked unit `J1` pin 3 and pin 2 answered with `DPIDR 0x2ba01477` (Cortex-M4
r0p1), and the flash controller reported part id `0xfff54605`.

If nothing answers, check in this order: keyboard powered, ground shared, right header, and
last, debug access disabled on the part.

## Step 3: dump the flash

```sh
sudo swd/dump-flash.sh
```

Reads all 512 KB twice and refuses to produce a dump unless the passes agree and the result is
not a single repeated byte. Out come `k100-flash-512k.bin` and `k100-bootloader-64k.bin`.
**Copy both off the Pi.**

## Step 4: check what the first 64 KB are

With the core halted straight out of reset, the boot ROM is still mapped over the bottom
`0x200` bytes. On the bricked unit the vector table read from `0x00000000` pointed into the ROM:

```
SP     0x20003fe0
reset  0x03000137
rest   0x03000b4d, 0x03000b4f, 0x03000135, ...
```

Compare against the ROM:

```sh
sudo swd/read-memory.sh 0x03000000 0x10000 rom-64k.bin
cmp rom-64k.bin k100-bootloader-64k.bin
```

On the bricked unit they were identical for exactly `0x200` bytes and differed from byte 513
on. So `0x200` to `0xffff` is Corsair's bootloader. It contains Corsair's source names
(`bsp\SPIHal.c`, `is31fl3743b.c`, `keyboard.c`, `dataStorage.c`, ...) and NXP SDK drivers
(`fsl_eeprom.c`, `fsl_wwdt.c`). At `0x00010000` the dump held Corsair's container header
matching the last image written.

## Step 5: read the vector table the ROM was covering

`--halt-late` resets the part, lets the ROM hand over, then halts:

```sh
sudo swd/read-memory.sh --halt-late 0x00000000 0x10000 boot0-late.bin
cmp boot0-late.bin k100-bootloader-64k.bin
```

Expect differences only in the first `0x200` bytes; anything else means the part moved under
the read. The watchdog runs again by then, so if two passes do not agree, read less (`0x1000` is
enough). Splice the real `0x200` bytes into the dump. The image is complete when the word at
`0x1c` is the two's complement of the sum of the seven words before it (NXP's boot checksum).

## What to write

### Option A: erase the application and let the bootloader do the rest

This is what worked. Corsair's bootloader stays when it finds no valid application, so erasing
flash sector 2 (`0x00010000` to `0x00017fff`, which contains the container header) is enough:

```sh
sudo swd/erase-sectors.sh 2 2
```

On the next power-up the keyboard enumerated as `1b1c:1b7c`, `bcdDevice=000a` (bootloader
0.10.45). Then write Corsair's image over USB:

```sh
tools/k100-bragi/target/release/k100-bragi info          # expect mode Bootloader
tools/k100-bragi/target/release/k100-bragi flash \
    firmware/Heracles_Application_Firmware_v0.35.288.bin --device 0x1b7c --commit
```

The image is 150908 bytes, fetched and checksum-verified by `tools/fetch-firmware.py`. The
keyboard came back `SelfOperated`, `bcdDevice=0023`, three interfaces, original serial number,
`physical layout Iso`.

Do the USB half on a properly powered host. On a Pi's own port the bootloader enumerated, then
after about 30 s dropped the port into `cannot reset (err = -71)`.

### Option A': write the application over SWD

If the bootloader will not stay, write the same file, **header included, to `0x00010000`**,
after erasing sectors 2 to 6 (`swd/erase-sectors.sh 2 6`). The bootloader reads the entry
address from the `0x2c`-byte container header, not from a vector table. Not tested.

Both options need the bootloader at `0x00000000` intact. Without it, a small shim at
`0x00000000` that branches to `0x00012569` (the entry address in the 0.35.288 header) would be
needed. Not tested.

### Option B: firmware without a bootloader

`chibios/os/common/startup/ARMCMx/compilers/GCC/ld/LPC546xx_512k_160k.ld` links an image to run
from `0x00000000` with no bootloader. This project's firmware runs on the keyboard behind
Corsair's bootloader (`LPC546xx_app_at_64k.ld`); the bootloader-less link has never run on the
keyboard.

## Flash map

```
0x00000000   Corsair's bootloader, 64 KB (sectors 0 and 1), irreplaceable, dump it
0x00010000   container header, 0x2c bytes, written to flash with the image
0x0001002c   application code
             stock entry point 0x00012569, branched to by the bootloader
0x00010400   vector table of this project's firmware
```

## ROM ISP over UART

If SWD will not attach: the LPC546xx ROM bootloader is entered by holding the ISP pin low through
reset, then speaks UART (`lpc21isp`, NXP `blhost`). It does not depend on the debug block being
unlocked. The ROM's USB ISP mode uses the full-speed controller, and the keyboard connector is
wired to the high-speed one, so USB ISP is not reachable through the keyboard cable.

## Known and unknown

Established on the recovered unit:

- Read-out protection is not set: all 512 KB read out twice, identically.
- Corsair's bootloader is dumped, 64 KB with a valid NXP vector checksum. It is Corsair's
  copyrighted code and is not in this repository.

Unknown:

- Whether Corsair's bootloader verifies anything beyond the CRC in the container header.
- Whether the stock application runs correctly when started by something other than Corsair's
  bootloader.
- Whether other units ship with debug access or ECRP locked.

## Going faster

A 512 KB dump over `linuxgpiod` takes a few minutes. `bcm2835gpio` is much faster but maps the
SoC registers directly and needs the right peripheral base: `0xFE000000` on a Pi 4,
`0x3F000000` on a Pi 2 or 3.

```tcl
adapter driver bcm2835gpio
bcm2835gpio peripheral_base 0xFE000000
bcm2835gpio speed_coeffs 236181 60
```

Use it only for repeated flash writes.

## Files

```
lpc54605.cfg        the target: LPC54605J512, SWD, reset via SYSRESETREQ
rpi4-swd.cfg        an adapter config for running OpenOCD by hand
swd-session.sh      sourced by the rest: the pins, and one call that opens
                    a session and reports whether the core actually stopped

finding the header
  identify-header.sh  classifies unknown header pins; --watch tells a pull-up
                      from a chip output by sampling across the reset loop
  find-swd.sh         sweeps pin pairs until the debug port answers

reading
  read-memory.sh      reads any region twice and compares before believing it
  dump-flash.sh       read-memory.sh with the flash's address and size
  flash-info.sh       asks the flash controller for its part id; writes nothing
  watch-memory.sh     samples a region while the firmware runs, reports the
                      distinct values

running firmware without touching flash
  run-from-ram.sh     loads an image into SRAM and starts it

writing
  erase-sectors.sh    erases sectors and reads them back to prove it
  write-image.sh      writes a raw binary and has the part verify it
  write-word.sh       writes one word while the firmware runs, reads it back
  write-bytes.sh      fills a run of bytes while the firmware runs
  reset.sh            resets and runs what was written

debugging
  fault-report.sh     halts where it is and says what faulted
  catch-failure.sh    watches running firmware and halts it in the act of
                      faulting or of losing its main loop
  decode-fault.py     turns the fault status registers into a sentence
```

## Reading why firmware faulted

```sh
sudo swd/fault-report.sh
```

Halts without resetting, because a reset clears the fault status registers and the stack frame.
Example output:

```
CFSR 0x00008200  HFSR 0x40000000
  BusFault: PRECISERR: a data access the bus refused; BFAR holds the address
  BusFault: the address it touched was 0x40108000
  HardFault: FORCED: a fault that escalated because its own handler was
             disabled or it happened at too high a priority
```

## Catching firmware that fails later

```sh
sudo swd/catch-failure.sh --seconds 150
```

Firmware that runs for a while and then fails is reset by the watchdog shortly after, which
clears every register that would say why. `catch-failure.sh` sets up without halting the core:
it arms the vector catch and, unless `--no-stretch`, stretches the watchdog through the debug
port while the firmware runs. It then halts on any fault, or when the watchdog counter shows the
main loop has stopped feeding, and decodes the registers. `--break <address>` halts on an
address. [`../docs/scheduler-stall.md`](../docs/scheduler-stall.md) is what it found.

## Trying firmware without writing any

```sh
LDSCRIPT=LPC546xx_sram qmk/test/build-k100.sh <work-dir>   # on the build machine
sudo swd/run-from-ram.sh corsair_k100_default.bin          # on the Pi
```

Loads the image into SRAM, arms the vector catch, starts it and reports what happened in the
same session. A separate `fault-report.sh` afterwards would find the part already reset by the
watchdog. `--no-run` loads without starting, `--watch <seconds>` sets how long to wait. Nothing
is written to flash, and the next power cycle runs flash again.

What makes it work:

- **Upper SRAM banks are not clocked out of reset.** Only the first 32 KB at `0x20000000` is
  live. The script writes `0x38` to `AHBCLKCTRLSET0` (`0x40000220`) to enable SRAM1 to SRAM3
  before loading, and `verify_image` catches a load into nothing.
- **Code must not live in `ram0`**, which `crt0` zeroes. `LPC546xx_sram.ld` puts code below
  `0x20010000` and starts `ram0` above it.
- **`VTOR` still points into flash** until `crt0` moves it. The script sets it to the loaded
  vector table before resuming.

`run-from-ram.sh` refuses a flash-linked image (reset vector in `0x0001xxxx`) and
`write-image.sh` refuses an SRAM-linked one (vectors in `0x2000xxxx`). An SRAM run does not
exercise the bootloader handover or anything that depends on code addresses, so the result still
has to work from flash.

## Limits of this route

- Proven against one failure on one unit, with the bootloader intact and the chip answering. An
  overwritten bootloader without a dump, or a damaged chip, has no route.
- Every attempt means an opened case, wires on the board and flash cycles spent.
- `erase-sectors.sh` and `write-image.sh` refuse sectors 0 and 1 unless given
  `--i-have-a-verified-dump`. `write-word.sh` and `write-bytes.sh` write wherever they are
  pointed.

Read before writing, prefer SRAM over flash, and make one change per observation.
