# ChibiOS LPC546xx port

A ChibiOS-Contrib family port for NXP's LPC546xx, the MCU in the K100. QMK reaches ARM parts
through ChibiOS, and new MCU families go into ChibiOS or ChibiOS-Contrib, not into QMK.
ChibiOS-Contrib already has an LPC port made of a shared driver pool plus thin per-family
directories, so this is one more family directory and a few patches to the shared drivers.

## Files

Paths mirror their upstream locations, so they can be copied into a ChibiOS-Contrib checkout
and submitted from there.

```
chibios/os/hal/ports/LPC/LPC546xx/
    hal_lld.c, hal_lld.h        clock tree, derived frequencies, flash wait states
    lpc546xx_pll.c              system PLL divider encoders (NXP's, BSD-3-Clause)
    hal_pal_lld.c, .h           pad and direction programming, line identifiers
    hal_spi_lld.c, .h           Flexcomm SPI: clocking, FIFO, transfers
    lpc546xx_usb.c, .h          USB clocking, transceiver power, endpoint memory
    lpc546xx_usb_compat.h       LPC11Uxx USB register names, mapped to USBHSD
    lpc546xx_eeprom.c, .h       the on-chip EEPROM, one word at a time
    lpc546xx_wwdt.c, .h         the windowed watchdog, for an application that inherits one
    lpc546xx_rit.c, .h          the repetitive interrupt timer, used as the realtime counter
    lpc546xx_crash.c, .h        where the core was when it faulted or the watchdog was about to fire
    lpc_registry.h              sub-family detection, capabilities, interrupt vectors
    platform.mk                 sources and the shared drivers pulled in
chibios/os/common/startup/ARMCMx/
    devices/LPC546xx/cmparams.h             core model, vector count, FPU and MPU
    devices/LPC546xx/lpc546xx_cpu_init.c    clocks the SRAM banks before anything touches RAM
    compilers/GCC/ld/LPC546xx_512k_160k.ld  the whole part, from address zero
    compilers/GCC/ld/LPC546xx_app_at_64k.ld behind a 64 KB bootloader: the keyboard
    compilers/GCC/ld/LPC546xx_sram.ld       all in SRAM, loaded and started by a debugger
    compilers/GCC/mk/startup_lpc546xx.mk    Cortex-M4F startup and the NXP headers
chibios/os/hal/boards/LPCXPRESSO54628/      board file for NXP's devboard
chibios/demos/LPC/LPC54605_GENERIC/         a demo that builds the port without QMK
chibios/patches/                            changes to shared ChibiOS code, listed in series
chibios/test/                               checks, the demo build, the USB interrupt test
```

Licences follow the upstream neighbours, not the repository's GPL-3: Apache-2.0 for the HAL
port, boards and demo, GPL-3 for `cmparams.h` and the startup makefile, MIT for the linker
scripts, and BSD-3-Clause for `lpc546xx_pll.c`. [`LICENSING.md`](../LICENSING.md) says why.

## Status

The port runs the K100 from flash: QMK on top of it types, drives all 190 LEDs, reads both
rotaries and talks to VIA ([`qmk/README.md`](../qmk/README.md)).

| Piece | State |
| --- | --- |
| Clock tree, FRO at 48 MHz | runs the keyboard |
| Clock tree, PLL at 180 MHz | builds; not used by the keyboard |
| PAL / GPIO | runs the keyboard's matrix |
| SPI | runs the keyboard's three LED drivers |
| USB device (USBHSD) | runs the keyboard, with the patches in [`patches/`](patches/README.md) |
| EEPROM, watchdog, crash capture | run on the keyboard |
| Startup, vectors, linker scripts | boot ROM checksum checked on every built image |
| System timer (SysTick) | the shared LLD, unchanged |
| PAL events / PINT | not written; `PAL_USE_WAIT` and `PAL_USE_CALLBACKS` must be `FALSE` |

The demo has never run, on the keyboard or on the LPCXpresso54628. It is kept because it
builds the port without QMK, where a fault in the port is easiest to see.

## Clock configurations

`hal_lld.h` derives every frequency from its settings and fails the build on one it cannot
compute. Flash wait states follow `LPC_SYSCLK` and are set before the clock rises.

| | Core | USB1 | Used by |
| --- | --- | --- | --- |
| FRO, the default | 48 MHz `fro_hf` | `fro_hf` | the demo |
| FRO plus USB PLL | 48 MHz `fro_hf` | USB PLL off the 12 MHz crystal | the keyboard |
| PLL | 180 MHz: 12 MHz FRO × 30 / (1 × 2) | `fro_hf` | `CLOCK=PLL` demo build |

- `LPC_MAINCLKSELB = LPC_MAINCLKSELB_PLL` selects the system PLL. It runs from the 12 MHz FRO,
  so it needs no crystal. The stock firmware runs the core at 180 MHz; this keyboard does not
  yet, because moving it changes matrix settling and SPI dividers at once.
- `LPC_USB1CLKSEL = LPC_USB1CLKSEL_USBPLL` is what the keyboard and the stock firmware use.
  High-speed USB needs better than 500 ppm, and the FRO is a per-cent part. `hal_lld.h` fails
  the build if the USB clock does not come out at 48 MHz.
- `lpc546xx_pll.c` is BSD-3-Clause because `NDEC`, `PDEC` and `MDEC` hold a position in a
  linear feedback shift register sequence, not a divider value. The encoders are NXP's from
  `fsl_clock.c`, since an independent version would arrive at the same constants.

## PAL

PAL is family local; it does not reuse the shared `LLD/GPIO`. The GPIO block matches
LPC11Uxx (`PIN`, `SET`, `CLR`, `NOT`, `DIR`), but an `iomode_t` is mostly an IOCON word, and
LPC546xx places every IOCON field at a different bit:

| Field | LPC11Uxx | LPC546xx |
| --- | --- | --- |
| `FUNC` | bits 2:0 | bits **3:0** |
| pull mode | bits 4:3 | bits **5:4** |
| invert | bit 6 | bit **7** |
| digital (`ADMODE` / `DIGIMODE`) | bit 7 | bit **8** |
| open drain | bit 10 | bit **11** |

- IOCON is reached as `IOCON->PIO[port][pin]`, which covers all six ports where the shared
  driver stops at two.
- Direction uses the atomic `DIRSET` and `DIRCLR`, one write per pad group, so configuring one
  pad cannot lose a concurrent change to another.
- Mode names are the sibling family's (`MODE_MODE_PULL_UP`, `MODE_AD_DIGITAL`, `MODE_DIR_OUT`),
  so board files read the same. Fields this part lacks, such as separate hysteresis control,
  are absent, so asking for one fails the build.
- `PAL_NOLINE` is `0xFFFFFFFF`, because ports are small integers and line zero is `P0_0`, a
  real pin.
- `DIGIMODE` must be set for any digital use. An analogue pad reads nothing and reports no
  error, so every mode sets it and `pal-check.c` asserts that.
- `_pal_lld_init()` gates the IOCON and GPIO clocks. IOCON and GPIO0 to GPIO3 are in
  `AHBCLKCTRL0`, GPIO4 and GPIO5 in `AHBCLKCTRL2`; NXP's header does not say which register
  each `SYSCON_AHBCLKCTRL_*_MASK` belongs to.

## SPI

The shared `LLD/SPI` targets the LPC11Uxx SSP, which this part does not have. Each Flexcomm
block becomes a USART, SPI, I2C or I2S at runtime, and its SPI carries **chip select in the
data word**: each frame written to `FIFOWR` says which of four chip selects to assert, the
frame width, whether to discard the reply and whether it ends the transfer.

- `spi_lld_select()` only records which line to use. A board needs `SPI_SELECT_MODE_LLD`.
- The keyboard's settings match the stock firmware, read from its `fsl_spi` configuration:
  12 MHz, 8-bit, mode 0, MSB first, hardware chip selects active low.
  [`docs/pin-mapping.md`](../docs/pin-mapping.md).
- This ChibiOS version's SPI API cannot report an error. A FIFO overflow ends the transfer and
  the caller sees a short buffer.

## USB

The keyboard's connector goes to **USBHSD**, the high-speed device controller at
`0x40094000`, not the full-speed USB0 at `0x40084000`. The stock firmware uses only USBHSD,
and the keyboard enumerates at high speed with 1024-byte interrupt endpoints. USB0 initialises
without error on this board and never enumerates, because its pins go nowhere.

Both controllers are instances of the NXP device IP the shared `LLD/USB` driver targets.

- **Register names.** `lpc546xx_usb_compat.h` maps `LPC_USB` to `USBHSD` and the LPC11Uxx bit
  macros to NXP's `_MASK` names. LPC11Uxx's `DSUP` and this part's `DSUS` are the same bit 17.
- **Family seam.** `0001-usb-family-seam.patch` removes LPC11Uxx's SYSCON code from the shared
  driver and asks the family for `lpc_usb_clock_init()`, `lpc_usb_power_on()`,
  `lpc_usb_power_off()`, `LPC_USB_IRQ_NUMBER`, `LPC_USB_HAS_INTROUTING`, `LPC_USB_SRAM_START`
  and `LPC_USB_SRAM_END`. The LPC11Uxx family file it factors out has never been compiled here.
- **Endpoint memory** is the first 2 KB of the 8 KB USB1 SRAM at `0x40100000`. `EPLISTSTART`
  on USBHSD fixes the top twelve address bits, so main SRAM cannot hold the list.
- **Endpoint list** has 24 entries, since USBHSD has six logical endpoints, and each entry has
  an 11-bit buffer offset and a 15-bit length. The full-speed split multiplies every length by
  32 here.
- **`INTROUTING`** does not exist on this part; `LPC_USB_HAS_INTROUTING` is `FALSE`.
- **Power.** `lpc_usb_clock_init()` powers VD5, the supply for both USB PHYs, and waits on an
  undocumented ready bit at `0x40020054` (bit 9), as Corsair's `POWER_SetUsbPhy` does. The
  transceiver and its PLL are in `PDRUNCFG1`, VD5 in `PDRUNCFG0`.
- **Delays before `chSysInit()`** use a plain loop, because the DWT cycle counter is not
  running yet. On the keyboard the debug block is inaccessible, so the realtime counter comes
  from the RIT (`0002` and `0007` in `chibios/patches/`).

The remaining patches fix defects in the shared driver found on this keyboard.
[`patches/README.md`](patches/README.md) explains each one, and
[`docs/usb-bringup.md`](../docs/usb-bringup.md) has the measurements.

## Checks

```sh
nix develop .#firmware
chibios/test/check-registers.sh
chibios/test/check-vectors.sh
```

- **`register-check.c`** mirrors every SYSCON, IOCON, GPIO and USB expression the port makes
  and compiles it against NXP's device header, so an invented register name fails here.
- **`pal-check.c`** includes the real `hal_pal_lld.h` and asserts the exact IOCON word each
  pad mode produces, against bit positions restated from UM10912, not NXP's macros.
- `check-registers.sh` also verifies both checks can fail: it compiles a nonexistent register
  field and a pad field moved back to its LPC11Uxx position, and both must be rejected.
- **`check-vectors.sh`** checks every `VectorXX` name in `lpc_registry.h` against its IRQ
  number (`0x40 + 4n`). Three were wrong when it was written.
- **`test-usb-interrupt.sh`** runs the interrupt handler of the shared USB driver on the host,
  as patched by a QMK build, under AddressSanitizer and UBSan:

  ```sh
  nix develop .#qmk --command qmk/test/build-k100.sh <work-dir>
  nix develop .#usb-test --command chibios/test/test-usb-interrupt.sh <work-dir>
  ```

The checks fetch NXP's headers. They do not need a ChibiOS checkout, so they cannot reach the
patches; the demo build compiles those.

## Building the demo

```sh
nix develop .#firmware
chibios/test/build-demo.sh                              # a bare LPC54605, 48 MHz
BOARD=LPCXPRESSO54628 chibios/test/build-demo.sh        # the devboard
CLOCK=PLL chibios/test/build-demo.sh                    # 180 MHz, through the PLL
chibios/test/build-demo.sh ~/lpc546xx-build             # keep the work tree
```

The script fetches upstream ChibiOS and ChibiOS-Contrib at fixed commits on their 21.11 branches
and NXP's device headers, applies both patch trees, copies the port in and builds. Downloads are
cached in the work directory and checked against `chibios/test/downloads.sha256` on every run;
moving a commit means listing its download there. The LPC54628 has the same memory map as the LPC54605, so one linker
script serves both.

The demo reaches every layer: `halInit()` for the clock tree, `chSysInit()` and
`chThdSleep()` for the kernel and SysTick, a pad it drives and a pad it reads, `spiStart()`,
and `usbStart()` with the family's clock and power hooks. On the devboard it blinks the LED on
`P2_2` at a rate the button on `P0_6` changes.

`selftest.c` writes what the port found into one `volatile` structure a debugger reads with
`print/x selftest`: all 192 IOCON pad configurations and the GPIO direction and pin registers
before anything reconfigures them, the clock frequencies, a pad read back through its own
input, and a SPI frame sent through the peripheral's internal loopback (`SPI_CFG.LOOP`).

The script then runs `tools/check-firmware-image.py` on the image, as the QMK build does:

- **vector checksum**: the boot ROM sums the first eight vectors and silently refuses an image
  unless the sum is zero.
- **interrupt handlers**: the fault handlers, the watchdog warning and USB1 have real handlers.
- **realtime counter**: not taken from the DWT on the keyboard (`--allow-dwt` for the demo).
- **crash capture**: reaches only its own functions, the port's and the compiler's.

It also fails if link-time optimisation removed the `selftest` structure, which nothing in the
program reads.

## What the build needed that was not obvious

- **The part macro is defined twice, on the command line.** NXP's `fsl_device_registers.h`
  wants `CPU_LPC54605J512ET100`; `lpc_registry.h` wants a bare `LPC54605`. Neither can live in
  `board.h`, because `cmparams.h` is reached from `crt1.c` and `vectors_lpc.S`, where no board
  header is in scope. `board.h` `#error`s if either is missing.
- **`hal_lld.h` includes the USB compat header.** Macros in the shared driver's header expand
  inside ChibiOS's `hal_usb.c`, so the mapped names must be in scope wherever `hal.h` is.
- **`LLD/STM` needs `LPC_SYS_FREQUENCY`**, which `hal_lld.h` defines.
- **ChibiOS 21.11 needs `hal_lld_get_clock_point()`**, which returns the compile-time
  frequencies.
- **NXP's headers are vendored into the Contrib tree at build time.** `startup_lpc546xx.mk`
  looks in `os/common/ext/CMSIS/LPC/<part>/`, beside the `LPC11Uxx.h` ChibiOS-Contrib already
  keeps, and falls back to `NXP_SDK_DEVICE_DIR`. The headers are BSD-3-Clause by their own SPDX
  line, and QMK builds only against what it vendors.
