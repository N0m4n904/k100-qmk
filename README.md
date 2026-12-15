# k100-qmk

QMK and VIA on the Corsair K100 RGB (OPX optical, ISO DE), in place of Corsair's own firmware.

![The K100 drawn by VIA: the ISO DE layout with four layers, the media keys and the keycodes this board adds](docs/images/k100-in-via.png)

## ⚠️ Read this before writing anything to a keyboard

Using anything in this repository is entirely at your own risk.

- **This has already bricked a K100.** Holding `B` and `L` while plugging it in would have saved
  it; getting it back took an open case and a programmer. See [`docs/recovery.md`](docs/recovery.md).
- **You can permanently destroy your keyboard.** On a part with read-out protection and debug
  access disabled, a failed write cannot be recovered.
- **No warranty, no guarantee, no support**, of correctness or of fitness for anything.
- **This voids your warranty.** It is not endorsed by or affiliated with Corsair.
- **The protocol findings are reverse-engineered** from Corsair's public software and
  [ckb-next](https://github.com/ckb-next/ckb-next); some are marked unconfirmed.

If you are not willing to lose the keyboard, do not write anything to it. Read
[`docs/recovery.md`](docs/recovery.md) first.

## What works

- Typing, measured at 5204 key events in four minutes; the 8 by 18 optical matrix settles
  500 us per strobe:
  [`docs/pin-mapping.md`](docs/pin-mapping.md), [`docs/scheduler-stall.md`](docs/scheduler-stall.md)
- All 190 LEDs on three IS31FL3743B drivers, each mapped to its key or light:
  [`docs/pin-mapping.md`](docs/pin-mapping.md), [`docs/qmk-layout.md`](docs/qmk-layout.md)
- 19 lighting effects, 5 of them reacting to typing: [`docs/lighting.md`](docs/lighting.md)
- The iCUE wheel sets the brightness and the volume roller the volume; VIA maps both per layer:
  [`docs/qmk-layout.md`](docs/qmk-layout.md)
- The ring around the wheel shows the brightness while the wheel turns: [`docs/lighting.md`](docs/lighting.md)
- G1 to G6 play VIA macros 1 to 6: [`docs/qmk-layout.md`](docs/qmk-layout.md)
- The Fn layer: [`docs/qmk-layout.md`](docs/qmk-layout.md)
  - `Fn+Esc` enters Corsair's bootloader, `Fn+Backspace` clears the stored settings
  - `Fn+Left` and `Fn+Right` set the effect speed
  - `Fn+N` toggles NKRO, `Fn+3` and `Fn+4` toggle layers 3 and 4
  - `Fn+M` opens the VIA matrix test and lights M red while it is open
- Mouse keys from the Special tab in VIA move, click and scroll: [`docs/qmk-layout.md`](docs/qmk-layout.md)
- A colour for every LED, and colour, brightness and animation for the LightEdge bars, the wheel
  ring and the logo: [`docs/lighting.md`](docs/lighting.md)
- Caps, Num and Scroll Lock light their keys in a colour of your choice: [`docs/lighting.md`](docs/lighting.md)
- Num, Caps, Scroll Lock and Win Lock icons show their state; Mute stays dark:
  [`docs/lighting.md`](docs/lighting.md)
- The lighting rests while the host is gone and, if set, after an idle timeout:
  [`docs/lighting.md`](docs/lighting.md)
- A key press or a turn requests remote wakeup from a sleeping host: [`docs/lighting.md`](docs/lighting.md)
- A fault log of USB events, hangs and crashes that survives a reset: [`docs/fault-log.md`](docs/fault-log.md)
- `tools/k100-backup.py` saves the keymap, macros, colours and settings and restores them:
  [`docs/lighting.md`](docs/lighting.md)
- Remappings, macros and colours survive a firmware update: [`docs/lighting.md`](docs/lighting.md)
- VIA protocol 13 over the control endpoint: [`docs/usb-bringup.md`](docs/usb-bringup.md)
- Install over USB with the case shut, through Corsair's own update path:
  [`docs/bragi-firmware-update.md`](docs/bragi-firmware-update.md)
- Three routes back to the bootloader (`B`+`L` at plug-in, `Fn+Esc`, SWD):
  [`docs/recovery.md`](docs/recovery.md)
- Recovery over SWD with a Raspberry Pi, done once on a bricked K100: [`swd/README.md`](swd/README.md)

## Not yet watched

Built and on the keyboard, but nobody has seen these happen yet.

- The lighting going dark when the host is switched off: [`docs/lighting.md`](docs/lighting.md)
- A key press waking a sleeping host: [`docs/lighting.md`](docs/lighting.md)
- The lock keys going dark when the lighting is turned off: [`docs/lighting.md`](docs/lighting.md)
- Recovering a keyboard that really would not boot, with `B`+`L` and a USB write. Both steps
  work on their own: [`docs/recovery.md`](docs/recovery.md)

## Install

With the case shut:

```sh
python3 tools/k100-update.py k100-qmk-1.3.0.bin
```

It checks the image, hands the keyboard to Corsair's bootloader, waits for it and writes.
`--dry-run` checks the image and prints which route it would take.

- **By hand:** `python3 tools/via-bootloader.py`, then
  `k100-bragi flash <image> --device 0x1b7c --commit`. Without `--commit` it checks the image
  against the keyboard and sends nothing.
- **Permissions:** install `udev/99-corsair-k100.rules` or run as root; see
  [`udev/README.md`](udev/README.md).
- **Result:** the keyboard comes back as `bcdDevice 0130`, version 1.3.0. Keymap, lighting and
  everything else VIA stores survive, unless a release says otherwise.
- **If it does not come back:** hold `B` and `L` while plugging it in, then run the same command
  again.

## Use it in VIA

1. Open [usevia.app](https://usevia.app) in a Chromium browser. Firefox has no WebHID, and the
   desktop app (v3.0.0) does not draw this keyboard.
2. Turn on **Show Design tab** in the settings.
3. Drop `via/k100-iso-de.json` onto the Design tab. The browser keeps it across restarts.

## Report a bug

The keyboard keeps a log of USB events and of where the code was when it hung or crashed. It
survives a watchdog reset and a power cycle and records no keystrokes.

If the keyboard stops responding:

1. Wait about ten seconds. A stuck main loop takes about 8 s to be recorded.
2. Unplug it and plug it back in. If it comes back as Corsair's bootloader, a power cycle returns
   it to this firmware.
3. Print the log:

   ```sh
   python3 tools/k100-fault-log.py
   ```

4. Open a [bug report](https://github.com/N0m4n904/k100-qmk/issues/new?template=bug-report.yml)
   and paste that output into its Fault log field.

`python3 tools/k100-fault-log.py --clear` empties the log afterwards. Details:
[`docs/fault-log.md`](docs/fault-log.md).

## Build

```sh
nix develop .#qmk --command qmk/test/build-k100.sh ../k100-build
```

The script fetches QMK, ChibiOS and NXP's headers itself. Generating the layout, packing the
image for the bootloader and the checks are in [`docs/building.md`](docs/building.md).

## Hardware

Corsair K100 RGB, wired, NXP LPC54605J512 (ARM Cortex-M4, 180 MHz, 512 KB flash).

| Variant | USB ID | Platform |
| --- | --- | --- |
| OPX optical, the target | `1b1c:1b7c` | NXP LPC54605 |
| Cherry MX Speed | `1b1c:1b7d` | NXP LPC54605, byte-identical firmware |
| OPX optical, "later variant" | `1b1c:1bc5` | NXP i.MX RT, a different platform |

`1bc5` is different silicon, so none of this work applies to it: its firmware `Splinter_App`
runs from external QSPI flash, where `Heracles` on `1b7c` runs from internal flash. See
[`docs/firmware-format.md`](docs/firmware-format.md). Nothing here applies to the K100 Air either.

## Repository layout

```
docs/          reference documents; recovery.md is the one to read first
swd/           SWD with a Raspberry Pi: recovering a keyboard that will not boot
tools/
  fetch-firmware.py       downloads and verifies official firmware
  k100_container.py       Corsair's firmware container, read and written
  pack-firmware.py        wraps a build in that container; --verify proves it can
  k100-bragi/             Rust Bragi client: identify, mode transitions, flash
  k100-update.py          installs a build, bootloader trip included: one command
  k100-backup.py          the keymap, macros, colours and settings off and back on
  extract-ckb-keymap/     dumps ckb-next's authoritative layout
  generate-qmk-layout.py  generates the QMK and VIA definitions
  via-definition-check/   checks the generated definition with VIA's own reader
  k100-fault-log.py       what the keyboard recorded before it stopped
  watch-input.py          whether keystrokes reach the host, and on which device
chibios/       the ChibiOS-Contrib LPC546xx port, and its checks under test/
qmk/keyboards/corsair/k100/   generated QMK keyboard definition
via/                          generated VIA definition
udev/          rules so k100-bragi runs without root
flake.nix      dev shells: default, .#keymap, .#firmware, .#qmk, .#usb-test
```

## Documentation

| Topic | File |
| --- | --- |
| How the firmware is put together | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| Recovery, routes back to the bootloader, safety rules | [`docs/recovery.md`](docs/recovery.md) |
| Building, generating and packing | [`docs/building.md`](docs/building.md) |
| Layout, matrix, encoders, keycodes, VIA definition | [`docs/qmk-layout.md`](docs/qmk-layout.md) |
| Effects, per-LED colours, zones, resting, remote wakeup, backup | [`docs/lighting.md`](docs/lighting.md) |
| Fault log | [`docs/fault-log.md`](docs/fault-log.md) |
| Pins, matrix, LED bus, encoders | [`docs/pin-mapping.md`](docs/pin-mapping.md) |
| Bragi protocol and the firmware update | [`docs/bragi-firmware-update.md`](docs/bragi-firmware-update.md) |
| Firmware container and images | [`docs/firmware-format.md`](docs/firmware-format.md) |
| USB driver defects and fixes | [`docs/usb-bringup.md`](docs/usb-bringup.md) |
| System-timer priority stall | [`docs/scheduler-stall.md`](docs/scheduler-stall.md) |
| SWD access and recovery | [`swd/README.md`](swd/README.md) |
| ChibiOS LPC546xx port | [`chibios/README.md`](chibios/README.md) |
| QMK platform and keyboard | [`qmk/README.md`](qmk/README.md) |
| udev rules | [`udev/README.md`](udev/README.md) |
| Bragi client | [`tools/k100-bragi/README.md`](tools/k100-bragi/README.md) |
| Licences of each part | [`LICENSING.md`](LICENSING.md) |

## License

GPL-3 by `LICENSE`, except the files destined for ChibiOS-Contrib (Apache-2.0) and QMK
(GPL-2.0-or-later), the tool that links against ckb-next (GPL-2.0-or-later) and one NXP file
(BSD-3-Clause). Each file has its SPDX header. [`LICENSING.md`](LICENSING.md) explains each
exception, and `tools/check-licensing.py` fails if the files and that document disagree.

Protocol and layout knowledge derives substantially from
[ckb-next](https://github.com/ckb-next/ckb-next) and
[OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB), both GPL. Corsair firmware images are
copyrighted and not redistributed here; `tools/fetch-firmware.py` downloads them from Corsair's
public endpoint.

Hardware findings credited to others:

- **[CAC2244](https://www.youtube.com/@cac2244)**, *"K100: Removal of original thick cord to
  use USB pass-through port as input!"* ([video](https://www.youtube.com/watch?v=MEwbK5u6r_k)):
  teardown of the USB passthrough connector, and the lead that its extra contacts may carry
  reset, which would make hardware ISP reachable without a full teardown. See
  [`docs/recovery.md`](docs/recovery.md).
