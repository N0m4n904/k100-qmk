# Architecture

**K100 RGB (wired), OPX optical switches**: QMK and VIA running on the stock LPC54605J512,
behind Corsair's own bootloader. This file describes the firmware as built and the hardware facts
it rests on. The documents under `docs/` each cover one part in depth.

## Guiding principle

**Nothing K100-specific belongs in QMK core or in the ChibiOS HAL.** Both expose the interfaces
this needs:

- **ChibiOS-Contrib** takes a new MCU family as a directory of clock, PAL, SPI and USB code
  plus a makefile. The port knows nothing about keyboards.
- **QMK** takes a non-standard matrix through `matrix_init_custom()` /
  `matrix_scan_custom()`, non-standard LEDs through an `rgb_matrix` driver, and a keyboard's
  own effects through `rgb_matrix_kb.inc`. The optical front end and the three LED drivers
  sit behind those.

Editing QMK core or the ChibiOS HAL for this keyboard means something is in the wrong layer.
Each time it was needed is a patch with its reasoning, in `qmk/patches/` and
`chibios/patches/`, where `series` lists them. Most of the ChibiOS ones fix defects in the
shared LPC USB driver; none of them mentions the K100.

## How a build is assembled

There are no submodules and nothing vendored. `qmk/test/build-k100.sh` fetches QMK at the
release it names, ChibiOS and ChibiOS-Contrib at the commits QMK records for them, and NXP's
device headers. It applies the patches, copies the port and the keyboard directory into the
tree, and builds. A second run reuses the downloads. [`docs/building.md`](docs/building.md)
has the steps.

Every piece of this repository stays a change against a named upstream, which keeps it
upstreamable instead of a private fork.

```
chibios/os/hal/ports/LPC/LPC546xx/      the family port: clocks, PAL, SPI, USB, EEPROM, WWDT, crash capture
chibios/patches/                        changes to ChibiOS and ChibiOS-Contrib, listed in series
qmk/platforms/chibios/                  pin names, board definition and the EEPROM driver
qmk/drivers/led/issi/                   the IS31FL3743B driver, the SPI variant of one QMK has
qmk/keyboards/corsair/k100/             the keyboard: matrix, LEDs, effects, VIA, bootloader
qmk/patches/                            changes to QMK
qmk/test/build-k100.sh                  fetches, patches, assembles, builds, checks the image
tools/                                  the host side; see below
via/k100-iso-de.json                    the VIA definition, generated
swd/                                    recovery over SWD with a Raspberry Pi
docs/                                   one document per part, each with its measurements
```

## The layers, bottom up

**The part.** LPC54605J512ET100: Cortex-M4F up to 180 MHz, 512 KB flash and a real 2 KB
EEPROM. The first 64 KB of flash is Corsair's bootloader, which this firmware keeps. The
application links at `0x00010000` behind a `0x2c`-byte container header that the bootloader
reads and branches through. [`docs/firmware-format.md`](docs/firmware-format.md) has the
format, proven by rebuilding both of Corsair's own images byte for byte.

**The ChibiOS port.** Clock tree, PAL, SPI and the USB device driver. The keyboard runs its
core from the 48 MHz FRO; the port can also run it at 180 MHz through the PLL. USB is the
high-speed controller USBHSD, clocked from the USB PLL off the 12 MHz crystal. The USB work
was the expensive part: the controller's endpoint list, its latched status bits and its
handling of completed transfers all needed fixing in the shared LPC driver.
[`chibios/README.md`](chibios/README.md) and [`docs/usb-bringup.md`](docs/usb-bringup.md).

**The matrix.** Eight push-pull strobes on `P1_18..P1_25` against eighteen pulled-up senses
on `P1_0..P1_17`, all on GPIO port 1, read out of the stock firmware's own IOCON setup. The
senses are a contiguous block from bit 0, so one 32-bit port read is a whole row. The OPX
switches present as ordinary contacts, because the optical sensing happens inside the switch.
A strobe needs **500 µs** to settle, because it has to light an emitter and let a
phototransistor answer. Debouncing is per key, since several positions with no switch in them
flicker continuously, and the scan lets through only the positions that hold a switch.
[`docs/pin-mapping.md`](docs/pin-mapping.md).

**The lighting.** 190 LEDs across three IS31FL3743B drivers on SPI3 at 12 MHz. Which index
lights which LED is Corsair's wiring and agrees with neither the key matrix nor the physical
layout, so all 190 were measured one at a time with a probe built into the firmware.
[`docs/qmk-layout.md`](docs/qmk-layout.md).

**The keyboard.** Eighteen effects of its own beside QMK's Solid Color, five of which react to
typing. A colour and a brightness for every LED, zones for the lights that are not keys, the
locks shown on their own keys, a gauge on the ring around the wheel, the lighting resting while
the host is gone, and touching the keyboard waking a sleeping host. Whether the host is gone is
read off the bus, because a suspend may never be reported. What the keyboard remembers lives in
one EEPROM region owned by one file, `lighting_store.c`. [`docs/lighting.md`](docs/lighting.md).

**The fault log.** What the keyboard records about its own failures is in `fault_log.c`, in
EEPROM outside the lighting region. [`docs/fault-log.md`](docs/fault-log.md).

**VIA.** Protocol 13 over the control endpoint, because the interrupt OUT endpoint this
keyboard should use never acknowledges in a way the host accepts. The definition is generated
and declares its own lighting menu: VIA's built-in one sends a position in a list of all 45 QMK
effects, and QMK numbers only the effects a firmware is *built* with.

## Generated, not written

The layout, the keymap, the VIA definition and four small headers come from one script,
`tools/generate-qmk-layout.py`, out of ckb-next's geometry and the stock firmware's own
tables. Neither input is vendored; both are fetched.

A fresh run leaves the working tree unchanged, and that is the test. Everything the generator
knows that neither input does, such as which LED index lights which key, is a measured table
in the script with the reasoning beside it.

## The host side

`tools/` is one Rust program and a set of Python tools over three small modules: `k100_usb.py`
finds the device, `k100_via.py` speaks VIA's protocol, and `k100_stored.py` knows what the
keyboard stores and where. The rest are presentation on top.

| | |
| --- | --- |
| `k100-update.py` | installs a build: one command, including the trip through the bootloader |
| `k100-bragi` | Corsair's own update protocol, in Rust; what actually writes flash |
| `k100-backup.py` | takes the keymap, macros, colours and settings off the keyboard and puts them back |
| `pack-firmware.py` | wraps a build in Corsair's container, and proves the writer against their images |
| `generate-qmk-layout.py` | the layout, keymap, VIA definition and generated headers |
| `k100-fault-log.py` | what the keyboard recorded before it stopped, and emptying that |
| `watch-input.py` | whether keystrokes reach the host, and which device they arrive on |

## Hardware facts

| Item | Finding | Source |
| --- | --- | --- |
| Main MCU (K100 RGB, wired) | NXP LPC54605J512: Cortex-M4, 180 MHz, 512 KB flash, 200 KB SRAM | AnandTech teardown |
| Sibling boards | K65 RGB Mini and K70 RGB PRO use the same LPC54605 family; the K70 RGB PRO also has a discrete 8 MB flash for stored profiles | TechPowerUp teardowns |
| Switch variants | OPX optical-mechanical (1.0 mm actuation) and Cherry MX Speed Silver (1.2 mm) share the chassis | Corsair launch PR, support docs |
| Scan and report rate | 4000 Hz key scan and 4000 Hz HID report rate ("AXON Hyper-Processing"), as Corsair states them | Corsair tech specs |
| Other peripherals | 44-zone three-sided LightEdge, iCUE control wheel, 6 macro keys, per-key RGB | Corsair product page |

| USB ID | Device |
| --- | --- |
| `1b1c:1b7c` | K100 optical (OPX), the target |
| `1b1c:1b7d` | K100 mechanical (Cherry MX Speed), same LPC54605 |
| `1b1c:1bc5` | K100 optical, later variant: an i.MX RT part, so none of this applies ([`docs/firmware-format.md`](docs/firmware-format.md)) |

## Approaches considered and rejected

- **Controller transplant** to an RP2040 or STM32: OPX switches would need a new IR
  emitter/receiver front end, a harder problem than the port.
- **Host-side VIA layer** over Bragi: no brick risk, but it needs a running daemon, is
  OS-specific and is not firmware.

## Prior art

- **ckb-next**: `src/daemon/bragi_proto.h`, `bragi_common.c`, `device_bragi.c`, `led_bragi.c`
  and `usb.h` have the K100's USB IDs, its LED count and the Bragi command set; `nxp_proto.h`
  has the legacy protocol. Its layout geometry is an input to the generator.
- **OpenRGB issue #1519**: K100 RGB USB interface reverse engineering.
- **`Ravenslofty/corsair-re`**: Corsair HID protocol reverse-engineering tools.
- **CAC2244**, *"K100: Removal of original thick cord to use USB pass-through port as
  input!"* (<https://www.youtube.com/watch?v=MEwbK5u6r_k>): a teardown of the passthrough
  connector.

## What is not finished

- **A keyboard that will not boot has never been recovered as one.** Both halves are proven,
  including on a keyboard running this firmware, and Corsair's bootloader reads the keys that
  do it before any firmware of ours runs. Nobody has had to combine them on a keyboard that
  really would not start. [`docs/recovery.md`](docs/recovery.md).
- **One keyboard, one layout.** ISO DE, the OPX model, `1b1c:1b7c`. The Cherry MX variant
  `1b7d` runs the same silicon and has not been tried.
- **The extra contacts inside the USB passthrough connector** are unexplained. The CAC2244
  video shows an additional connector and a ground contact there, possibly carrying reset. If
  it is a factory programming header with reset and the ISP boot pins, hardware ISP would be
  reachable without a full teardown. Nothing here has needed it.
  [`docs/recovery.md`](docs/recovery.md).
