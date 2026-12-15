# QMK layout and LED definition (K100 OPX, ISO DE)

How the layout, keymap, LED table and VIA definition are generated, what the matrix, encoders
and LED order are, which keycodes the keyboard uses, and how the definition is validated.
Lighting behaviour and stored settings are in [lighting.md](lighting.md).

## Generating

The files are generated, not hand-written; the commands are in
[`building.md`](building.md#generating-the-layout-keymap-and-via-definition).

| File | Contents |
| --- | --- |
| `qmk/keyboards/corsair/k100/keyboard.json` | `LAYOUT_k100_iso_de`, matrix size, `rgb_matrix.layout` |
| `qmk/keyboards/corsair/k100/keymaps/default/keymap.c` | default keymap and the Fn layer |
| `qmk/keyboards/corsair/k100/matrix_switches.h` | the matrix positions that hold a switch |
| `qmk/keyboards/corsair/k100/encoder_keys.h` | the key each turn of each rotary control taps |
| `qmk/keyboards/corsair/k100/matrix_test_led.h` | the LED under the matrix test key |
| `qmk/keyboards/corsair/k100/led_zones.h` | the lights that are not keys, as runs of LED indices |
| `qmk/keyboards/corsair/k100/lock_leds.h` | the LED under each lock key |
| `qmk/keyboards/corsair/k100/button_leds.h` | the LEDs under the four buttons above the keys |
| `qmk/keyboards/corsair/k100/follower_leds.h` | lights that are not keys but react with one |
| `qmk/keyboards/corsair/k100/effect_colours.h` | the effects with a colour of their own, and its default |
| `qmk/keyboards/corsair/k100/rain_columns.h` | for each light, the light Digital Rain falls to next |
| `qmk/keyboards/corsair/k100/layout_scale.h` | one key across and down, in lighting layout units |
| `qmk/keyboards/corsair/k100/bar_animations.h` | the bar animations, and each light's place along its bar |
| `via/k100-iso-de.json` | VIA v3 definition: layout, labels for this keyboard's keycodes, lighting menu |

A fresh run leaves the working tree unchanged. `git status` afterwards is the check.

## Where the data comes from

- **Electrical matrix**: read from an official firmware image by `tools/k100_firmware.py`,
  shared with `tools/extract-matrix-map.py`.
- **Geometry**: from ckb-next through `tools/extract-ckb-keymap`. ckb-next builds the K100 map
  from the K95 Platinum through a chain of C++ transformations (`KeyMap::getMap`), so the
  extractor links against ckb-next itself and asks it for the finished map.
- **LED order, keys and everything else**: measured on the keyboard, one slot at a time
  (see [LED order](#led-order)). Nothing is taken from ckb-next's `keymap_bragi` order.
- **Keycodes this keyboard adds**: `enum k100_keycodes` in `k100.h`, in declaration order.
  VIA's `customKeycodes` is positional (its first entry labels the first `QK_KB` keycode), so
  the enum fixes the order. A keycode declared there without a label in the generator stops the
  generator.

## The electrical matrix

`matrix: [row, col]` in the layout uses the keyboard's real strobe and sense lines:

- **Rows are strobes**, `P1_18` to `P1_25`.
- **Columns are senses**, `P1_0` to `P1_17`.
- **119 populated positions** on ISO, 104 of them with a HID usage code.

`matrix_scan_custom()` reports positions in the same coordinates, with nothing to translate.
`docs/pin-mapping.md` has how the tables were found and the full decoded matrix;
`tools/extract-matrix-map.py` prints it.

`matrix.c` lets through only the positions in `matrix_switches.h`. Row 7, senses 4 to 12, reads
as permanently pressed.

## Encoders

Four keys that ckb-next lists as scanning are absent from the matrix: `ctrlwheelccw`,
`ctrlwheelcw`, `voldn` and `volup`. They are the rotations of the **iCUE wheel** and the
**volume roller**, so both are encoders. The wheel's button is a matrix key at strobe 7,
sense 1.

| Control | Pins | Order |
| --- | --- | --- |
| iCUE wheel | `P1_28`/`P1_29` | A, B |
| volume roller | `P1_30`/`P1_31` | emitted B first |

- The pins come from the stock firmware's `INPUTMUX` configuration, where they are attached to
  four pin interrupts outside the matrix.
- Which pair is which, and the directions, were measured by turning them.
- Rolling the volume roller away from the user reports anticlockwise, so its pins are emitted
  B first. `ENCODER_DIRECTION_FLIP` cannot do this, because it would reverse the wheel as well.
- Clockwise means away from the user on both: the wheel's right-hand key and the roller's
  upper one.

### Each turn is a key

VIA shows an encoder as a knob whose turns can only be typed in as keycodes, labelled clockwise
and anticlockwise, which a roller does not have. So each turn is a key on a matrix position
that holds no switch, where ckb-next places it:

| Turn | Position | Default |
| --- | --- | --- |
| wheel `ctrlwheelccw` | 7,6 | `RM_VALD` |
| wheel `ctrlwheelcw` | 7,7 | `RM_VALU` |
| roller `volup` | 7,4 | `KC_VOLU` |
| roller `voldn` | 7,5 | `KC_VOLD` |

- `encoder_keys.c` taps the key on every turn, so the keymap maps it like any other key, per
  layer.
- ckb-next draws a control's keys overlapping, so the generator lays them out in the VIA
  definition: the wheel's side by side, each wide enough for its default label, with the keys
  level with them moved aside; the roller's stacked in the room between its neighbours.
- They are drawn in VIA's accent colour. VIA's reader gives that colour to the rarest of three
  key colours, so the modifiers carry a second one, and the generator stops if the counts would
  swap the roles.

The generator stops if the scanning keys missing from the matrix are ever anything other than
exactly these four rotations, which is what catches a silently dropped key.

## ISO DE specifics

Confirmed by diffing the DE map against US:

| Evidence | DE | US |
| --- | --- | --- |
| `bslash_iso` (key beside Left Shift) | present | absent |
| `hash` (key beside Enter) | present | absent |
| `bslash` (ANSI, above Enter) | absent | present |
| Enter | `18x24`, tall | `26x12`, wide |
| Left Shift | `14x12`, short | `26x12` |
| `y` / `z` labels | Z / Y (QWERTZ) | Y / Z |

- ckb-next names keys by US position, which is also QMK's convention. The key named `z` is
  labelled Y on a German board and maps to `KC_Z`. The German labels are the host's concern.
- What is physically ISO: the two extra keys (`KC_NUBS`, `KC_NUHS`) and the key shapes.
- The ISO Enter is two rectangles: 1.5 units wide in the row above, 1.25 in the row below.
  ckb-next's `18x24` is the box around both. `hash` ends exactly 0.25 units inside that box,
  which is the measured overhang, and the VIA definition carries it as KLE's second rectangle.
  QMK's layout has no such thing, and nothing in the firmware reads a key's shape.

## RGB matrix

The table has **190 entries, one per LED in the firmware's own `LedInfoMap`**. QMK does not
address an LED past the end of the table, so the length is the keyboard's count.

| Entries | Flag | What they are |
| --- | --- | --- |
| 123 | `LED_FLAG_KEYLIGHT` | under keys: 119 keys, four of which have two LEDs (wheel button, profile-switch key, lock key, mute key) |
| 55 | `LED_FLAG_UNDERGLOW` | the LightEdge bars (22 along the top, 11 down each side), the 8 around the iCUE wheel, the 3 of the logo |
| 12 | none | the six status icons, and six slots with nothing fitted |

- Positions are scaled from ckb-next's 16ths-of-an-inch grid onto QMK's 224x64 space,
  preserving the bounding box so the negative coordinates of the left and top bars land
  correctly.
- The four encoder rotations carry a scancode and no LED.
- `is31fl3743b_leds.c` is read out of the firmware's own table, so the driver and channels for
  each LED are known.

### Entries without a flag

A flag of zero keeps every effect away. These entries exist so the indices after them line up;
their coordinates are never read.

- **Six status icons.** Single-channel LEDs, on or off. `indicators.c` drives them by index and
  is the only thing that does. The channel table in `is31fl3743b_leds.c` marks which LEDs have
  one channel, so the generator finds them, and it refuses to build if the measured table ever
  places one of them.
- **Six slots with nothing fitted**: 14, 58, 101, 113, 115 and 130, found by lighting each and
  seeing nothing. 14 is the space between F12 and Print.

### LED counts: 174, 190 and 193

ckb-next's `led_bragi.c` reports **193** LEDs and its geometry names **174**. The firmware has
**190**. Cross-checking ckb-next's `keymap_bragi` against OpenRGB's `corsair_k100_layout`
(indices up to 192, so 0 to 192) accounts for the 19 between 174 and 193, in ckb-next's
numbering:

| ckb-next indices | Count | What they are |
| --- | --- | --- |
| 0–3 | 4 | padding: the first four `keymap_bragi` entries are `{0, -1, KEY_NONE}` |
| 49 | 1 | `bslash`, the ANSI backslash, absent on ISO |
| 103, 104, 112, 113, 115, 116, 127, 130 | 8 | `volup`, `voldn`, `rwin`, `light`, `ro`, `ctrlwheelcw`, `mr`, `ctrlwheelccw` |
| 117–121, 129 | 6 | unnamed in both ckb-next and OpenRGB |

- ckb-next's array has 194 entries; without the four padding entries that is 190, matching the
  firmware's `LedInfoMap`. The projects agree on how many LEDs exist, not on their order.
- OpenRGB's numbering does not match the firmware: it puts the wheel ring at 182–189 where the
  keyboard has it at 120–127. It does agree there are eight ring LEDs.
- The eight in the middle row have LED indices in `keymap_bragi` but `hasLed == false` in
  ckb-next's geometry. Lighting all 190 firmware slots one at a time settled it: 178 are a key
  or a light, and the other 12 are the six icons and six empty slots. Nothing is missing.

### LED order

Measured with the LED probe in VIA's Diagnostics menu, one slot at a time. ckb-next's order
(alphabetical by key name), the key matrix order and the physical rows all diverge from it
within twenty slots.

| Slots | What is there |
| --- | --- |
| 0–119 | the keys, in six rows of 22: each row starts with a macro key, crosses the main block, then takes that row's share of the navigation and number pads. Five slots in it have nothing fitted. |
| 120–127 | the ring around the iCUE wheel, clockwise from the top |
| 128–129 | the wheel button (two LEDs) |
| 130 | nothing fitted |
| 131–152 | the top bar, left to right, except segments 12 to 15, which are at 150, 149, 152 and 151 between the 11th at 141 and the 16th at 142 |
| 153–156 | the profile-switch key and the lock key, two LEDs each |
| 157–167 | the left bar, top to bottom |
| 168–169 | the mute key (two LEDs) |
| 170–172 | the logo: left, centre, right |
| 173–178 | the six single-colour status icons, in the order the printed icons run |
| 179–189 | the right bar, top to bottom |

Not guessable from anything else:

- The **media keys sit in the top row**, where they are printed, not with the other keys of
  their strobe.
- The **number pad's 1, 2, 3 and Enter come before 4, 5, 6**, all in the row that carries A
  to Ä.
- **Four keys have two LEDs**, which is why 119 keys take 123 slots.
- The **bars are sequences, not ranges**: the top bar's four out-of-order segments show it.
- **Which end each bar starts at** was measured: 131, 157 and 179 are the leftmost or topmost
  segments, where ckb-next puts `topbar1`, `leftbar1` and `rightbar1`. Every segment of a side
  bar has the same x, so only an effect that reads position along the bar (the bar animations)
  would show one upside down.
- The ring agrees with ckb-next's angle names, 22.5 to 337.5 degrees clockwise from the top,
  with 120 at the top and 127 to its left.

The generator refuses to emit if the measured table and the keys the matrix scans are not the
same set, so a renamed or added key stops the build.

## Keycode choices

- **G1–G6** are `MC_0`–`MC_5`, VIA's macros M0 to M5, recorded and stored on the keyboard. An
  unrecorded macro is empty, so the key does nothing.
- **The two rotations** are keys on switchless positions (see [Encoders](#encoders)): the wheel
  sets the lighting brightness and the roller the volume.
- **The wheel's button** is `K100_RGB_EFFECT`, a keycode this keyboard adds. It steps through
  the 19 built effects (Solid Color plus 18 of the keyboard's own), skipping Off because the profile-switch key turns the lighting off. It sets
  no colour, so it does not fight the configuring application for that state.
- **`lock`** is `GU_TOGG`, which suppresses the GUI keys; the Windows Lock icon above it reports
  that.
- **`profswitch`** (left of the wheel) is `K100_LIGHTS_TOGGLE`: lighting off and on. The stock
  firmware's profiles do not exist here.
- **Mouse keys** are built, with none mapped by default. VIA lists them under Special.
- **`fn`** is `MO(1)`. Layer 1 passes everything through except eight keys:

| Key | Keycode | Why |
| --- | --- | --- |
| Fn+Esc | `QK_BOOT` | the only deliberate route back to Corsair's bootloader |
| Fn+Backspace | `EE_CLR` | the only way back to the compiled defaults once something is stored over them |
| Fn+N | `NK_TOGG` | a host that cannot read an all-keys report (a BIOS, a boot menu) reads nothing |
| Fn+Left / Fn+Right | `RM_SPDD` / `RM_SPDU` | effect speed, the one lighting value without a control on the board |
| Fn+3 / Fn+4 | `TG(2)` / `TG(3)` | switch the third and fourth layer on and off; both start transparent |
| Fn+M | `K100_MATRIX_TEST` | opens VIA's matrix test |

- QMK's tri-layer keys are built because VIA turns them on, but `fn` is not one: with the third
  layer on, the lower tri-layer key held would switch the fourth on too.
- **Matrix test**: QMK answers the matrix test request with zeros unless its secure state is
  unlocked, because the answer is every switch as it is held, to any program on the host. Fn+M
  unlocks it at the keyboard. Every key press keeps it open, a minute without one closes it
  (`SECURE_IDLE_TIMEOUT`), and so does Fn+M again. M is red while it is open. See
  `matrix_test.c`.

### Watching Fn+N switch

`send_keyboard()` writes to `USB_ENDPOINT_IN_KEYBOARD` and `send_nkro()` to
`USB_ENDPOINT_IN_SHARED`, on different interfaces, so the kernel binds them as different input
devices. `tools/watch-input.py` prints the event node each press arrives on.

Measured, pressing A with Fn+N between each press:

```
event10  keycode 30  press
event7   keycode 30  press
event10  keycode 30  press
event7   keycode 30  press
event10  keycode 30  press
```

- Strictly alternating, so the switch works end to end.
- Fn+N itself produces no event: QMK consumes it.
- `NKRO` under Diagnostics in VIA reads `on` or `off` from `keymap_config.nkro`, and
  `watch-input.py` prints the same line before it starts listening.
- Without tools: hold seven keys and count what arrives. The boot report has six places.

## Validation

The generator refuses to emit if:

- a key lacks a QMK keycode or an LED index;
- a HID code matches more or fewer than one geometry key;
- a key would land at two matrix positions;
- the scanning keys missing from the matrix are anything other than the four encoder rotations;
- the measured LED table and the scanned keys differ.

The generated files are checked structurally:

- 119 layout entries with unique matrix positions, all inside 8 x 18;
- 190 RGB entries with coordinates inside 224 x 64, every `matrix` reference resolving to a
  real key;
- the VIA definition has the same position set and matrix dimensions as `keyboard.json`.

### The definition is checked with VIA's own reader

`@the-via/reader` is the package the VIA application reads definitions with:

```sh
npm ci --prefix tools/via-definition-check
node tools/via-definition-check/check.mjs
```

- It applies the three checks the application applies: the schema guard for the file; the
  transform, which checks the layout, key bounds and menus; and the guard for the transformed
  form, which is what the application stores and reads back.
- It then prints the menu and the custom keycodes as the application sees them, with the number
  each control sends. A valid definition can still send the wrong number, so read the numbers.
- ajv's strict-mode warnings concern VIA's schema, not this definition, and go to stderr.
