# Pin mapping and hardware, from the stock firmware

The K100's key matrix, LED drivers, pin configuration and encoders, read out of Corsair's
official firmware (`Heracles_Application_Firmware_v0.35.288`, PID `0x1b7c`) and then checked on
the keyboard with this project's firmware running. The case was never opened.

Peripheral addresses are from NXP's CMSIS header for the part
(`mcux-sdk/devices/LPC54605/LPC54605.h`). Addresses below are flash addresses.

## Load address

```
application is linked at flash 0x00010000
flash address A  <->  file offset A - 0x10000
```

The first 64 KB is the bootloader (`docs/recovery.md`).

Method: count aligned words that point at a clean NUL-terminated string under each candidate
base. Base `0x00010000` gives 272 of 635, all clean symbols (`ActionProcessTimer`,
`dialStopSemaphore`); base `0` gives 15 of 1199, all misaligned fragments. Scoring candidates by
function pointers landing on Thumb prologues does not separate the two (29.3% against 27.3%).
The mask table pointers agree: `0x0002FD04` points at file offset `0x1FD04`.

## The matrix

**8 strobe outputs and 18 sense inputs, all on GPIO port 1.** 144 positions; the ISO board uses
119.

| Role | Pins | IOCON | |
| --- | --- | --- | --- |
| Strobe | `P1_18`–`P1_25` | `0x300` | digital, input filter off, push-pull; driven low to assert |
| Sense | `P1_0`–`P1_17` | `0x120` | digital, pull-up (`0x100`, no pull, in an alternate mode) |

IOCON fields on this part: `FUNC` 3:0, `MODE` 5:4, `I2CSLEW` 6, `INVERT` 7, `DIGIMODE` 8,
`FILTEROFF` 9, `SLEW` 10, `OD` 11. Open-drain is `0x800` and is set on no matrix pin. Reading the
bit positions off the LPC11Uxx gives wrong answers (`chibios/README.md`). This project's PAL
driver produces `0x120` for `PAL_MODE_INPUT_PULLUP` and `0x300` for
`PAL_MODE_OUTPUT_PUSHPULL | MODE_FILTER_OFF`, derived from UM10912 independently.

The OPX optical switches present as an ordinary contact matrix: the detection happens in the
switch. They need time to settle after a strobe: `MATRIX_STROBE_SETTLE_US` is 500 µs, so a scan
takes 4 ms. `matrix.c` scans from the main loop.

### Initialisation, at `0x17210`

```asm
ldr   r3, [pc]              ; r3 = IOCON  (0x40001000)
mov.w r2, #0x300
str.w r2, [r3, #0xc8]       ; IOCON word 50 = P1_18
...
str.w r2, [r3, #0xe4]       ; IOCON word 57 = P1_25
ldr   r2, [pc]              ; r2 = GPIO (0x4008C000)
ldr   r1, [r2, r0]          ; r0 = 0x2004 -> GPIO->DIR[1]
orr.w r1, r1, #0x3fc0000    ; bits 18..25 -> outputs
str   r1, [r2, r0]
ldr   r1, [r2, #0x2204]     ; GPIO->SET[1]
orr.w r1, r1, #0x3fc0000
str   r1, [r2, #0x2204]     ; strobes idle high
...
cmp   r2, #1                ; flag at 0x20000158
moveq r0, #0x100            ; no pull
movne r0, #0x120            ; pull-up
; loop writes r0 to IOCON words 32..49 = P1_0 .. P1_17, then clears DIR[1] bits 0..17
```

IOCON word index is `port * 32 + pin`.

### Scan loop, at `0x170b8`

A four-state machine dispatched through `tbb`. The sampling state:

```asm
movw  r3, #0x2104           ; GPIO->PIN[1]
ldr   r4, [r1, r3]
ubfx  r4, r4, #0, #18       ; 18 sense lines
...
ldr.w r6, [r6, r7, lsl #2]  ; mask[strobe]
ands  r4, r6
...
cmp   r4, #7                ; strobes 0..7
adds  r4, #18               ; pin = strobe + 18
strb.w r4, [r1, #32]        ; GPIO->B[1][pin] = 1, deassert
```

`ubfx #0, #18`, `cmp #7` and `adds #18` fix the geometry. SRAM state: pull-up flag `0x20000158`,
state index `0x20000159`, masks `0x20001300` (8 words), an unidentified table `0x20001328`,
samples `0x2000134C`, current strobe `0x20001374`.

CTIMER4 (`0x40049000`) is referenced five times in the matrix code between `0x171fc` and
`0x17468`, so it probably times the stock scan. Not decoded.

### Valid-position masks

A routine at `0x1758C` copies 8 words into `0x20001300` from a pointer the selector at `0x16BFC`
returns. The selector has five masks, one per physical layout (ckb-next's `LAYOUT_ANSI` to
`LAYOUT_DUBEOLSIK`):

| Pointer | Positions | Marker keys enabled | Layout |
| --- | --- | --- | --- |
| `0x0002FD84` | 118 | ANSI backslash only | ANSI |
| **`0x0002FD64`** | **119** | **ISO hash and ISO non-US backslash** | **ISO, this board** |
| `0x0002FD44` | 122 | ISO hash and all four JIS keys | JIS |
| `0x0002FD24` | 123 | ANSI, ISO hash and all four JIS | a superset |
| `0x0002FD04` | 120 | ANSI, ISO hash, ISO backslash | a superset |

The marker keys are HID `0x31` ANSI backslash, `0x32` ISO hash, `0x64` ISO non-US backslash and
`0x87`/`0x89`/`0x8A`/`0x8B` for the JIS keys. Exactly one mask has the ISO pair and nothing else.
Popcount alone does not identify the layout: 15 matrix keys carry no HID code.

- The union of all five is 124 positions. Beyond ISO it adds `KC_BSLS` and `KC_INT1`, `KC_INT3`,
  `KC_INT4`, `KC_INT5`. ANSI has one key fewer than ISO.
- No position carries a HID code or Bragi id that no mask enables.
- The numpad is identical on every layout; there is no split zero key. Strobe 6 sense 17 is
  unused.

### `HidKeyCodes`

At **`0x0002FEBD`**, 144 bytes indexed `strobe * 18 + sense`, each a HID usage code or zero.
Found through `keyToHidKeycode` in `keyToHidCodeMap.c`, which asserts
`key < ELEMENTS(HidKeyCodes)` and ends:

```asm
ldr  r3, [pc, #44]     ; r3 = 0x0002FEBD
ldrb r0, [r3, r4]      ; return HidKeyCodes[key]
```

It remaps `0x65` → `0x88` and `0x32` → `0x89` when the layout getter returns 3, so internal
layout 3 is JIS. `ProtocolKeyToHidCode` at `0x0002FF4D` (138 entries) maps Bragi key indices to
HID codes.

### The second table

At **`0x0002FDA4`**, same shape, a Bragi key index for exactly the positions `HidKeyCodes` leaves
at zero. With ckb-next's `keymap_bragi` it names all fifteen:

| Positions | Bragi ids | Keys |
| --- | --- | --- |
| strobes 0–5, sense 0 | 131–136 | G1–G6 |
| strobe 5, sense 12 | 122 | Fn |
| strobe 7, senses 0–3 | 128, 137, 114, 102 | Profile, wheel button, Win lock, Mute |
| strobe 7, senses 13–16 | 123, 126, 124, 125 | Stop, Prev, Play, Next |

All 119 ISO positions are identified. `tools/extract-matrix-map.py` prints the decoded matrix.

### Stable across firmware versions

| Table | in 0.30.257 | in 0.35.288 | sha256 of 144 bytes |
| --- | --- | --- | --- |
| Bragi key ids | `0x2F264` | `0x2FDA4` | `9b54dc6d97ff…` |
| `HidKeyCodes` | `0x2F37D` | `0x2FEBD` | `1347150ae6f9…` |

Byte-identical in images from December 2020 and August 2023, and in all four published images
across `1b7c` and `1b7d`. Both tables contain the same signature run, so find `HidKeyCodes` by
the literal `keyToHidKeycode` loads, not by searching.

### The four keys that are not matrix-scanned

The logical layout has 123 keys and the matrix 119 positions. The four left over are
`ctrlwheelccw`, `ctrlwheelcw`, `volup` and `voldn`: the rotations of the iCUE wheel and the
volume roller. The wheel's button is in the matrix (strobe 7 sense 1). The QMK port has two
encoders; `tools/generate-qmk-layout.py` refuses to emit a layout unless the scanned keys without
a matrix position are exactly these four. `docs/qmk-layout.md` has the encoder mapping.

## The RGB driver

**Three ISSI IS31FL3743B drivers on SPI3 (Flexcomm 3).** The firmware names the chip
(`is31fl3743bSetPwmChannelValue`), and its SPI HAL at `0x12510` loads `0x40089000`, Flexcomm 3.
There is one SPI master. `PWM_PAGE_SIZE` is 198, the part's 18 × 11 channels.

### Bus

From `SPI_MasterInit` at `0x124ac`. The firmware uses NXP's `fsl_spi`, and its wrapper sets
`kSPI_FrameAssert` (`0x100000`), so chip select is released at the end of each transfer.

| Setting | Value | Where |
| --- | --- | --- |
| Peripheral | `0x40089000`, Flexcomm 3 | literal at `0x124fc` |
| Bit rate | 12 MHz | literal at `0x12500` |
| Frame | 8 bits | `dataWidth = 7` |
| Chip select | hardware `SSEL0`–`SSEL2`, driver *n* on `SSEL`*n* | table at `0x30052`, loop at `0x177a2` |
| Polarity | chip select active low; SPI mode 0 | `GetDefaultConfig` values |

### Protocol

Frame, from the builder at `0x1523c`:

```
byte 0   0x50 | page
byte 1   register; for PWM and scaling, channel + 1
byte 2+  values, at most 198
```

The header sits right before the page in a 204-byte per-driver allocation, so a page is sent
from where it was built.

### Function registers

| Page | Register | Value | What |
| --- | --- | --- | --- |
| 0 | channel + 1 | PWM | brightness, 198 channels |
| 1 | channel + 1 | `0xFF` | scaling (current limit) |
| 2 | `0x00` | `0x09` / `0x08` | configuration: running / software shutdown |
| 2 | `0x01` | `0xFF` | global current |
| 2 | `0x25` | `0x80`, `0x80`, `0xC0` | per driver; purpose not identified |
| 2 | `0x2F` | `0xAE` | reset |

`0x01` and the per-driver `0x25` values were found by measurement: a hardware breakpoint on the
builder while Corsair's firmware lit the keyboard. The first writes to each driver are `0x2F` ←
`0xAE`, `0x01` ← `0xFF`, `0x25` ← its value. Static reading found five callers of the builder
and missed the `0x01` write.

- Without `0x01` nothing lights: reset leaves global current at zero.
- `0x25` differs for the last driver. These parts can take their scan timing from one of their
  number; with all three at `0x80` nothing lights. `IS31FL3743B_UNDOCUMENTED_VALUES` in
  `qmk/drivers/led/issi/is31fl3743b.h` sets it per keyboard.
- `0x09` and `0x08` differ in the software-shutdown bit. The other set bit is reproduced, not
  interpreted.
- The page numbers and reset magic match the IS31FL3743A, the I2C sibling QMK already drives.

Each of these was a reason the keyboard stayed dark with the bus working: the scaling page left
unset, `0x01` not written, the enable outputs left low, `0x25` the same for all three, and two LED
tables of different lengths.

### Bus pins

| Pin | Signal |
| --- | --- |
| `P0_0` | SCK |
| `P0_3` | MOSI |
| `P0_1`, `P0_7`, `P0_9` | chip selects |
| `P0_2` | the sixth bus pin (FUNC1); signal not assigned |
| `P0_8`, `P0_29` | driver enables, GPIO, held high |

Identified by sampling port 0 while Corsair's firmware lit the keyboard (600 samples): SCK high
2 times, MOSI 522, the chip selects 598–599. A mode-0 clock rests low; a chip select rests high.
Which of `P0_1`, `P0_7`, `P0_9` is which `SSEL` is not assigned.

`P0_13` is an open-drain output the stock firmware pulses (552 of 600 high). This firmware never
drives it, and the lighting works without it. Purpose unknown.

Under this firmware, QMK sends a driver's page only when a colour in it changed, so sparse bus
activity on a static effect is expected.

### `LedInfoMap`

At **`0x00030159`**, **190 entries of 7 bytes**: three `(chip, channel)` pairs and an `isRgb`
flag. `ledDriverSetLedColorChannel` loads the address and bounds it with `cmp r0, #189`:

```asm
ldr  r4, [pc, #96]     ; r4 = 0x00030159 = LedInfoMap
lsls r3, r0, #3
subs r5, r3, r0        ; led * 7
...
ldrb r1, [r3, #2]      ; chip
ldrb r0, [r3, #3]      ; channel
movs r4, #198          ; PWM_PAGE_SIZE
mla  r3, r4, r1, r3    ; buffer + 198 * chip
strb r2, [r3, r0]
```

| | |
| --- | --- |
| LEDs | 190: 184 RGB, 6 single colour |
| chip 0 | 198 of 198 channels used |
| chip 1 | 195 of 198 |
| chip 2 | 165 of 198 |

All 190 channel triples are distinct. The six single-colour LEDs are chip 2 channels 174, 175,
176, 192, 193 and 194, each repeating its one channel three times in its entry.
`tools/generate-led-tables.py` writes `is31fl3743b_leds.c` from this table;
`tools/extract-matrix-map.py <image> --leds` prints it.

### The LED counts

| Count | What it is |
| --- | --- |
| **193** | the Bragi LED index space; ckb-next's count; `LedPresenceFlag` width |
| **9** | Bragi indices absent on this hardware |
| **184** | real Bragi LEDs, 193 − 9, and `LedInfoMap`'s RGB count |
| **190** | `LedInfoMap` entries: 184 RGB + 6 status LEDs; the LEDs the hardware addresses |
| **190** | entries in the generated `rgb_matrix.layout`, one per `LedInfoMap` index |
| **12** | of those with no position and no flag: 6 status icons, 6 slots with nothing fitted |

ckb-next's geometry positions 174; the generated layout no longer depends on that.

### `LedPresenceFlag`

`checkLedPresence` asserts `index < ELEMENTS(LedPresenceFlag)` with `cmp r0, #192`:

```asm
ldr  r3, [pc, #24]   ; r3 = 0x0003214A = LedPresenceFlag
ldrb r0, [r3, r0]
clz  r0, r0
lsrs r0, r0, #5      ; 1 if the byte is zero
```

The 193 bytes at **`0x0003214A`** have 9 zeros and 184 non-zeros. The absent indices are 3, 103,
104, 112, 113, 120, 121, 129 and 130; in `keymap_bragi` those are a reserved slot, `volup`,
`voldn`, `rwin`, `light`, two unnamed and `ctrlwheelccw`. The non-zero values are `0xff` (177),
`0x08` (5) and `0x0a` (2); their meaning is unknown and only zero against non-zero is used.

### Which `LedInfoMap` index lights what

**Solved by measurement.** Each of the 190 indices was lit on its own with the LED probe in VIA's
Diagnostics menu and written down. The result is `LED_SLOTS` in
`tools/generate-qmk-layout.py`; `docs/qmk-layout.md` has the order. It agrees with neither
ckb-next's Bragi order, the key matrix nor the physical rows, and no table in the firmware relates
the Bragi index to the `LedInfoMap` index.

The six single-colour LEDs are the status icons, `LedInfoMap` indices 173 to 178, which
`indicators.c` drives by index:

| Index | Icon |
| --- | --- |
| 173 | Macro |
| 174 | Mute |
| 175 | Win Lock |
| 176 | Num Lock |
| 177 | Caps Lock |
| 178 | Scroll Lock |

`tools/check-led-mapping.py` tests a candidate mapping on geometry (each driver's channels should
cover a region of the board). It rejected "the *n*th present Bragi LED is the *n*th RGB entry".

## The complete pin configuration

Three instructions in the image load the IOCON base `0x40001000`, from literals at `0x11b34`,
`0x124a4` and `0x17284` (functions at `0x11a9c`, `0x121a0` and the matrix init at `0x17214`); the
base is never built with `movw`/`movt`. Every store uses an offset from 0 to 252, so the
application configures ports 0 and 1 only.

From IOCON read back over SWD with this firmware running, the bootloader's code and the stock
application's initialisers:

| Pins | IOCON | Role |
| --- | --- | --- |
| `P0_0`, `P0_1` | `0x102`, FUNC2 | LED bus (SCK, chip select) |
| `P0_2`, `P0_3`, `P0_7`, `P0_9` | `0x101`, FUNC1 | LED bus |
| `P0_8`, `P0_29` | `0x100` | LED driver enables, GPIO |
| `P0_11`, `P0_12` | FUNC6 | where a debugger sits |
| `P0_13` | `0x900` / `0xd00` | FUNC0 with the I2C bits; pulsed by the stock firmware |
| `P0_18` | `0x110` | pull-down; purpose unknown |
| `P0_23`–`P0_28` | `0x106`, FUNC6 | SPIFI: `CSN`, `IO0`, `IO1`, `CLK`, `IO3`, `IO2` |
| `P1_0`–`P1_17` | `0x120` | matrix senses |
| `P1_18`–`P1_25` | `0x300` | matrix strobes |
| `P1_26`, `P1_27` | `0x110` | pull-down; purpose unknown |
| `P1_28`–`P1_31` | no pull | encoders |
| most others | `0x100` | GPIO |

- **The bootloader configures the LED bus.** Its code at `0x000009f8` in the dumped image writes
  `0x102` to `P0_0`/`P0_1`, `0x101` to `P0_2`, `P0_3`, `P0_7`, `P0_9`, `0x106` to `P0_23`–`P0_28`,
  `0x100` to `P0_8`, `P0_14`, `P0_17`, `P0_29`, `0x110` to `P0_18` and `0x120` to the senses. The
  application never writes `P0_3`, `P0_7`, `P0_9`, `P0_27`, `P0_28` or `P0_29`.
- **`P0_23`–`P0_28` are the external quad-SPI flash, not the LED bus.** NXP's SPIFI example for
  the LPCXpresso54628 configures the same six pins in that order with `IOCON_PIO_FUNC6`. The
  image contains `fsl_spifi.c` and `fsl_spifi_dma.c`.
- The application's two whole-chip initialisers (`0x11a9c`, `0x121a0`) differ in a few pins:
  `P0_0`/`P0_1` are FUNC2 in one and GPIO in the other, `P0_2` has a pull-down in one. The one
  ending at `0x124a0` also writes IOCON words 36–41 (`P1_4`–`P1_9`), which overlap the matrix
  senses. Unexplained; this firmware does not need it.

### NXP's pin lists: position is not the FUNC number

NXP's `pin_mux.c` files list each pin's functions in a `pin_signal:` string. Undefined functions
are left out, so **the position in that list is not the FUNC number**: `SPIFI_CSN` is the sixth
entry for `PIO0_23` (index 5) and is FUNC6. A FUNC table built on index = FUNC was wrong. Use the
lists to learn whether a signal exists on a pin; take the FUNC number from NXP code that
configures that signal (`IOCON_PIO_FUNCn`).

## Encoder pins: `P1_28`–`P1_31`

The rotations go through pin interrupts. The function at `0x00011a62` reaches `INPUTMUX` by
subtracting `0x87000` from the GPIO base and attaches four inputs to `PINTSEL0`–`PINTSEL3`:

| Literal | Input | Pin |
| --- | --- | --- |
| `0x0c00003f` | 63 | `P1_31` |
| `0x0c00003e` | 62 | `P1_30` |
| `0x0c00003c` | 60 | `P1_28` |
| `0x0c00003d` | 61 | `P1_29` |

The vector table at `0x00034800` gives `PIN_INT0`–`PIN_INT4` handlers of their own. With this
firmware leaving them alone, the four pins read steady levels with no pull configured, so
something drives them.

`keyboard.json` pairs `P1_28`/`P1_29` (the wheel) and `P1_31`/`P1_30` (the roller, B first so
that it turns the right way). Turning both confirmed the pairing. On another unit, watch
`PIN[1]` bits 28–31 while turning: `swd/watch-memory.sh 0x4008E104 1`.

Static searches missed these pins because the PINT base is built as an immediate
(`mov.w r0, #0x40004000` at `0x23a62`) and never stored as a literal. On Thumb-2, absence from a
literal scan is not absence from the image. The pull-down pins `P1_26`/`P1_27` and `P0_18` were
the earlier candidates; nothing routes them.

The stock encoder init reads vendor EEPROM words 10–13 (reader at `0x0001415c`:
`0x40108000 + index * 4`, bounded at index 31). The dial uses part of the reserved space, which
`LPC546XX_EEPROM_RESERVED_WORDS` keeps away from QMK.

## What static analysis left open, and what running answered

| Question | Answer | How |
| --- | --- | --- |
| Which position is which key | all 119 | `HidKeyCodes` and the Bragi id table |
| The four keys without a position | the two encoders' rotations | layout arithmetic; checked by the generator |
| LED bus and its pins | Flexcomm 3 on `P0_0`–`P0_3`, `P0_7`, `P0_9` | IOCON read back with this firmware running |
| Function registers `0x01`, `0x25` | `0xFF`; `0x80`, `0x80`, `0xC0` | breakpoint on the stock frame builder |
| Encoder pins | `P1_28`–`P1_31` | `INPUTMUX` literals, then turning them |
| Which LED index is which light | `LED_SLOTS` | lit one at a time |
| Matrix settle time | 500 µs | 20 µs, the first guess, was too short for the optical switches |

Still open, none of it needed by this firmware:

- the purpose of `P0_13`, `P0_18`, `P1_26`, `P1_27` and of register `0x25`;
- which chip select pin is which `SSEL`, and which signal `P0_2` carries;
- the IOCON writes to `P1_4`–`P1_9` in the stock initialiser;
- whether CTIMER4 times the stock scan.

## USB controller

The keyboard's USB port is on `USBHSD`, the high-speed device controller at `0x40094000`, not on
`USB0`. `docs/usb-bringup.md` has the differences and the bring-up.
