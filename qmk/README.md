# QMK side

Two separate things live here: support for the LPC546xx family in QMK, which knows nothing about
this keyboard, and the K100 keyboard definition, which builds on it.

```
qmk/platforms/chibios/
    vendors/LPC/_pin_defs.h          P0_0 .. P5_31, in place of QMK's STM32 pin names
    vendors/LPC/LPC.mk               puts those pin names on QMK's include path
    boards/GENERIC_LPC_LPC54605/     board definition for a bare LPC54605J512, with its clock settings
    drivers/eeprom/eeprom_lpc546xx.* QMK's EEPROM driver over the on-chip EEPROM
qmk/drivers/led/issi/                the IS31FL3743B, the SPI variant of an ISSI driver QMK has
qmk/patches/                         changes to QMK, applied in order by the build
qmk/keyboards/corsair/k100/          the keyboard, partly generated: see docs/qmk-layout.md
qmk/test/                            the build script, its download checksums, host tests
```

## Adding an MCU family to QMK

QMK needs no build logic for a new family, only places that learn the processor's name.
`platforms/chibios/platform.mk` resolves everything from variables and searches
ChibiOS-Contrib before ChibiOS for the startup makefile and for
`os/hal/ports/$(MCU_FAMILY)/$(MCU_SERIES)/platform.mk`, so a family in Contrib is found.

| Piece | Why | Kind |
| --- | --- | --- |
| `mcu_selection.mk` entry | maps `processor: LPC54605` onto the family, startup, linker script, board and `BOOTLOADER = custom` | patch `0001` |
| `keyboard.jsonschema` processor enum | without it `keyboard.json` fails validation and is discarded whole | patch `0001` |
| `constants.py` `CHIBIOS_PROCESSORS` | how QMK decides a target is ChibiOS and not AVR | patch `0001` |
| `chibios_config.h` `CPU_CLOCK` | QMK's timer code needs it; here it is `LPC_SYSCLK` | patch `0001` |
| `definitions.jsonschema` pin pattern | accepts `P1_18`-style pin names in `keyboard.json` | patch `0005` |
| `vendors/LPC/_pin_defs.h` | QMK's default pin names are built from an STM32 GPIO base address; this part uses a port number | addition |
| `boards/GENERIC_LPC_LPC54605/` | every QMK target names a `BOARD`, and ChibiOS has no LPC546xx board | addition |

Three of the patched places fail in a way that points somewhere else:

- a missing schema entry shows as a keyboard with no layouts;
- a missing `CHIBIOS_PROCESSORS` entry ends up in the AVR bootloader makefile;
- a missing `CPU_CLOCK` is an undeclared identifier in an unrelated header.

The entry also carries two facts from the ChibiOS port:

- **The part macro is defined twice**, `CPU_LPC54605J512ET100` and bare `LPC54605`, both on the
  command line. [`chibios/README.md`](../chibios/README.md) says why.
- **`BOOTLOADER = custom`**, and `EARLY_INIT_PERFORM_BOOTLOADER_JUMP` is `FALSE`. Entering
  Corsair's bootloader is a host-side operation over Bragi
  ([`docs/bragi-firmware-update.md`](../docs/bragi-firmware-update.md)); `bootloader.c` in the
  keyboard provides the way back from a running firmware.

## The other QMK patches

| Patch | What it adds |
| --- | --- |
| `0001` | also the IS31FL3743B as an `rgb_matrix` driver |
| `0002-main-loop-checkpoints` | a weak `main_checkpoint()` hook between the init and main-loop calls |
| `0003-eeprom-lpc546xx` | selects the LPC546xx EEPROM driver |
| `0004-raw-hid-without-an-out-endpoint` | `RAW_HID_NO_OUT_ENDPOINT`, so VIA runs over the control endpoint |
| `0006-via-eeprom-marker-is-not-a-date` | VIA keeps the keymap across builds on different days |
| `0007-send-string-delay-tick` | a hook called during a macro's delay, so the watchdog is fed |

## The ChibiOS-Contrib side

QMK builds against its own forks, `qmk/ChibiOS` and `qmk/ChibiOS-Contrib`. For the LPC tree
those forks are byte-identical to upstream, so the patches in `chibios/patches/` apply to
either.

QMK builds only against what it vendors, so the build copies NXP's device headers into
`os/common/ext/CMSIS/LPC/LPC54605/` in Contrib, beside `LPC11Uxx.h`. They are BSD-3-Clause by
their own SPDX line.

## Status

The firmware runs as the keyboard: it types, drives all 190 LEDs, reads both rotaries, and VIA
configures it.

```sh
nix develop .#qmk
qmk/test/build-k100.sh                       # or: build-k100.sh ~/somewhere to keep the tree
LDSCRIPT=LPC546xx_sram qmk/test/build-k100.sh  # runs from SRAM, loaded by a debugger
qmk/test/build-k100-variants.sh <work-dir>   # every configuration, each image kept
```

The script fetches QMK, QMK's ChibiOS forks, `lib/printf`, `lib/lufa` and NXP's headers, checks
each download against `qmk/test/downloads.sha256`, applies the patches, copies the port and the
keyboard in, and builds. It then runs `tools/check-firmware-image.py` on the image, the same
checks as the ChibiOS demo build. [`docs/building.md`](../docs/building.md) covers packing the
image and the generated files.

LUFA is needed because QMK's ChibiOS USB stack uses LUFA's HID class headers, also on ARM.

### Which QMK a build is on

QMK 0.35.1, set by `qmk_version` and `qmk_ref` in `qmk/test/build-k100.sh`. The patches are
written against that release; moving it means rebasing them and listing the new downloads in
`downloads.sha256`.

QMK names its version with `git describe`, and a tarball has no history. The script commits the
patched tree and tags it with `qmk_version`, so `QMK_VERSION` is the release. The keyboard
reports it under VIA › Firmware, below its own version.

### Submodules: the pinned commits, not the branch heads

QMK pins `lib/chibios` and `lib/chibios-contrib` to exact commits, and the branch heads are not
those commits. A head gives a ChibiOS whose layout QMK's build does not expect, which shows as a
missing `chlib.h` in unrelated code. The script resolves the pinned sha at `qmk_ref` through the
GitHub API for each submodule.

A stock keyboard failing the same way proved the cause. Build one first whenever a QMK build
breaks here.

## The matrix

- **A pressed key reads low** (`MATRIX_SENSE_ACTIVE_LOW`): a strobe is driven low, the senses
  are pulled up, and a conducting switch pulls its sense down.
- **A strobe needs 500 µs to settle** (`MATRIX_STROBE_SETTLE_US` in `config.h`), because it has
  to light an emitter and let a phototransistor answer. At 20 µs a held switch never changed
  its bit and every empty position read as pressed. Eight rows cost 4 ms a scan, a 250 Hz
  matrix.
- **Debouncing is `sym_eager_pk`.** Several positions without a switch flicker continuously, so
  QMK's default `sym_defer_g`, which waits for the whole matrix to be quiet, never reports
  anything. All twenty permanently pressed positions are ones the layout leaves empty.

## RGB

`rgb_matrix` drives three IS31FL3743B chips over Flexcomm SPI3. The keyboard's half, how the
chips are reached and which channel lights which LED, is in `keyboards/corsair/k100/`.

The function register at `0x25` is written differently for one of the three chips: they take
their scan timing from one of their number, and if every chip is set to follow, the LEDs stay
dark. [`docs/pin-mapping.md`](../docs/pin-mapping.md) has the values.
