# Building

How to generate the layout, keymap and VIA definition, build the firmware and the host tools,
run the checks, and pack a build into the container Corsair's bootloader starts.

## Dev shells

`flake.nix` has one shell per job:

| Shell | For |
| --- | --- |
| `nix develop` | Rust and Python host tools, `k100-bragi` |
| `nix develop .#keymap` | Qt, for `tools/extract-ckb-keymap` |
| `nix develop .#firmware` | the ARM toolchain, for the ChibiOS port checks and demo |
| `nix develop .#qmk` | the QMK CLI and the ARM toolchain, for the keyboard firmware |
| `nix develop .#usb-test` | 32-bit GCC, for the host test of the USB driver (x86_64 only) |

## Generating the layout, keymap and VIA definition

`qmk/keyboards/corsair/k100/` and `via/k100-iso-de.json` are generated from two inputs that are
not in this repository:

- ckb-next's source, for where each key and light physically is (GPL, somebody else's project)
- one of Corsair's firmware images, for the matrix and LED tables read out of it (copyrighted)

```sh
git clone https://github.com/ckb-next/ckb-next ../ckb-next
python3 tools/fetch-firmware.py --out firmware/
python3 tools/generate-qmk-layout.py --ckb ../ckb-next \
    --firmware firmware/Heracles_Application_Firmware_v0.35.288.bin
```

- **Reproducibility check:** a fresh run leaves the working tree unchanged. `git status`
  afterwards is the test.
- **Measured data:** which LED index lights which key, measured one at a time, is in
  `LED_SLOTS` in `tools/generate-qmk-layout.py`, with the reasoning beside it.
- **Geometry:** the generator reads `tools/extract-ckb-keymap/k100-de.json` by default. To dump
  it again, build the extractor in `nix develop .#keymap` with `tools/extract-ckb-keymap/Makefile`.
- **VIA definition check:** runs the definition through the reader the VIA application uses:

  ```sh
  npm install --prefix tools/via-definition-check
  node tools/via-definition-check/check.mjs
  ```

## Building the firmware

```sh
nix develop .#qmk --command qmk/test/build-k100.sh ../k100-build
```

- The script fetches QMK 0.35.2, its ChibiOS forks and NXP's device headers, checks each against
  `qmk/test/downloads.sha256`, applies `qmk/patches`, places the port and the keyboard, and
  builds. Downloads are cached in the work directory.
- The image is `../k100-build/qmk_firmware/.build/corsair_k100_default.bin`, next to its `.elf`.
- `LDSCRIPT=LPC546xx_sram` links an image that runs from SRAM, for loading with a debugger.
- `qmk/test/build-k100-variants.sh <work-dir>` builds the normal, hang and USB diagnostic
  configurations and keeps each image under `<work-dir>/images/`.

## Checks

| Command | Shell | Checks |
| --- | --- | --- |
| `chibios/test/check-registers.sh` | `.#firmware` | register fields of the port against NXP's device header |
| `chibios/test/check-vectors.sh` | any | interrupt vector names against IRQ numbers |
| `chibios/test/build-demo.sh [work-dir]` | `.#firmware` | the ChibiOS port builds on its own |
| `chibios/test/test-usb-interrupt.sh <work-dir>` | `.#usb-test` | the patched USB interrupt handler, on the host, after `build-k100.sh` |
| `qmk/test/test-fault-log.sh` | `.#qmk` | the fault log against an EEPROM in an array |
| `qmk/test/test-usb-recovery.sh` | any with `cc` | the USB recovery decision |
| `python3 tools/check-licensing.py` | any | SPDX headers against `LICENSING.md` |

## Building the host tools

`tools/k100-update.py` runs the release build of `k100-bragi`:

```sh
nix develop --command cargo build --release --manifest-path tools/k100-bragi/Cargo.toml
```

## Packing the image

A QMK build is a bare `.bin`. The K100 bootloader reads an entry address from a `0x2c`-byte
header in front of the application, so the build has to be wrapped in Corsair's container:

```sh
python3 tools/fetch-firmware.py --out firmware/
python3 tools/pack-firmware.py --verify firmware/Heracles_Application_Firmware_*.bin
python3 tools/pack-firmware.py ../k100-build/qmk_firmware/.build/corsair_k100_default.bin \
    --elf ../k100-build/qmk_firmware/.build/corsair_k100_default.elf --out k100.bin
python3 tools/pack-firmware.py --check k100.bin
```

- `--verify` rebuilds each official image from its own payload and compares it byte for byte,
  which proves the writer's layout, CRC and length.
- `--elf` supplies the entry point; `--entry` sets it by hand instead.
- `--version` defaults to the version the keyboard declares to USB, from `keyboard.json`.
- `--check` validates a container as far as is possible without flashing. Run it before going
  near the keyboard.

Install the result as described in [the README](../README.md#install). Talking to the keyboard
without root needs `udev/99-corsair-k100.rules`; [`udev/README.md`](../udev/README.md) also
records why Corsair's web updater cannot be used on Linux.
