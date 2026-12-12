# QMK layout and LED definition (K100 OPX, ISO DE)

Generated, not hand-written. Regenerate with:

```sh
nix develop .#keymap
make -C tools/extract-ckb-keymap CKB=/path/to/ckb-next
tools/extract-ckb-keymap/extract-ckb-keymap k100 de > tools/extract-ckb-keymap/k100-de.json
python3 tools/fetch-firmware.py --out /tmp/k100-fw
python3 tools/generate-qmk-layout.py --ckb /path/to/ckb-next \
    --firmware /tmp/k100-fw/Heracles_Application_Firmware_v0.35.288.bin
```

Outputs:

| File | Contents |
| --- | --- |
| `qmk/keyboards/corsair/k100/keyboard.json` | `LAYOUT_k100_iso_de`, matrix size, `rgb_matrix.layout` |
| `qmk/keyboards/corsair/k100/keymaps/default/keymap.c` | Default keymap plus the Fn layer |
| `qmk/keyboards/corsair/k100/led_zones.h` | the lights that are not keys, as runs of LED indices |
| `qmk/keyboards/corsair/k100/lock_leds.h` | which LED sits under each lock key |
| `qmk/keyboards/corsair/k100/button_leds.h` | the lights under the four buttons above the keys |
| `qmk/keyboards/corsair/k100/follower_leds.h` | lights that are not keys but light with one |
| `qmk/keyboards/corsair/k100/rain_columns.h` | for each light, the light Digital Rain falls to next |
| `qmk/keyboards/corsair/k100/layout_scale.h` | one key across and down in the lighting layout's units |
| `qmk/keyboards/corsair/k100/bar_animations.h` | the bars' animations, and how far along its bar each light sits |
| `via/k100-iso-de.json` | VIA v3 definition: layout, the labels for the keycodes this keyboard adds, and the lighting menu |

A fresh run leaves the working tree unchanged, which is the point of generating them and is
worth checking rather than believing: `git status` after that is the test.

## Where the data comes from

Four sources, joined:

- **The electrical matrix**, read from an official firmware image by `tools/k100_firmware.py`,
  which both this generator and `extract-matrix-map.py` share.

- **Geometry** from ckb-next, via `tools/extract-ckb-keymap`. The K100 map is produced by a
  chain of C++ transformations off the K95 Platinum (`KeyMap::getMap`), so rather than
  reimplement that chain the extractor **links against ckb-next's own implementation** and
  asks it for the finished map. No transcription, no drift.
- **LED ordering for the keys**, from the keyboard itself. Every key LED was lit on its own
  through the probe and the key that came up was written down, 120 slots of it, and that table
  is in the generator. It had to be measured: Corsair's order agrees with nothing else here.
  See "What the LED order turned out to be" below.
- **LED ordering for everything that is not a key**, measured the same way and no longer
  taken from ckb-next's `keymap_bragi` array: the wheel's ring, all three bars of the
  LightEdge, the logo and the six status icons were each lit on their own and written down.
  The right bar lit for the first time in the process -- it had been sitting where the layout
  kept its unplaced entries, so no effect had ever reached it. Which end of each bar its run
  starts at was asked for rather than assumed.
- **The keycodes this keyboard adds**, from `enum k100_keycodes` in the keyboard's own
  `k100.h`, read for the order it declares them in. VIA's `customKeycodes` is positional --
  its first entry labels the first `QK_KB` keycode -- so the enum is what fixes that order,
  and taking it from the header is what keeps the two from drifting apart. A keycode declared
  there with no label in the generator stops it, rather than reaching the app as a bare hex
  code nobody can pick from a list.

The generator refuses to emit anything if a key lacks a QMK keycode or an LED index, so
silent gaps are not possible.

## The electrical matrix

QMK's layout needs `matrix: [row, col]` for every key, and these are the keyboard's **real**
strobe and sense lines, read out of its own firmware:

- **rows are strobes**, `P1_18` to `P1_25`, open-drain outputs
- **columns are senses**, `P1_0` to `P1_17`, inputs with optional pull-ups
- **119 populated positions** for ISO, of which 104 carry a HID usage code

So `matrix_scan_custom()` has nothing to translate: it reports positions in the same
coordinates the layout declares. How the tables were found, and the full decoded matrix, are
in `docs/pin-mapping.md`; `tools/extract-matrix-map.py` prints it.

An earlier version of this document described a **logical** 7x22 matrix invented here, which
was the right call while the electrical one was unknown. It is gone.

### Two encoders, not keys

Four keys that ckb-next lists as scanning are absent from the matrix: `ctrlwheelccw`,
`ctrlwheelcw`, `voldn` and `volup`. Those are the rotations of the **iCUE dial** and the
**volume roller**, so both are encoders. The wheel's *button* is a matrix key, at strobe 7
sense 1; only the rotations are not.

The generator asserts this rather than trusting it: if the set of scanning keys missing from
the matrix is ever anything other than exactly those four rotations, it refuses to emit. That
is what catches a silently dropped key.

Their pins are `P1_28`/`P1_29` and `P1_30`/`P1_31`, read out of the stock firmware's
`INPUTMUX` configuration, where they are attached to four pin interrupts and sit outside the
matrix. The generator emits an `encoder` block for both pairs.

**Which pair is which was settled by turning them**, which is the only way it could be: the
first pair is the iCUE wheel and the second the volume roller, as the order above guessed.

Each turn is a key in VIA. VIA shows an encoder as a knob whose turns can only be typed in as
keycodes, labelled clockwise and anticlockwise, which a roller does not have. So each turn is a
key on a matrix position that holds no switch, where ckb-next places it: the wheel's
`ctrlwheelccw` at 7,6 and `ctrlwheelcw` at 7,7 either side of its button, and the roller's
`volup` at 7,4 over `voldn` at 7,5. `encoder_keys.c` taps the key on every turn, so the keymap
maps it like any other key, per layer, with `RM_VALD`/`RM_VALU` and `KC_VOLU`/`KC_VOLD` by
default. ckb-next draws a control's keys overlapping, so the VIA definition lays them out
itself: the wheel's side by side, each wide enough for its default label, with the keys level
with them moved aside, and the roller's stacked in the room between its neighbours. They are
drawn in VIA's accent colour. VIA's reader gives that colour to the rarest of three, so the
modifiers carry a second, and the generator stops if the counts would swap the roles.

`matrix.c` lets through only the positions that hold a switch, which the generator writes to
`matrix_switches.h`. Row 7, senses 4 to 12, reads as permanently pressed, and a turn key there
would otherwise be held down for good.

The directions had to be measured the same way, and only one of them was right: rolling the
volume roller away from the user reports *anticlockwise* on `P1_30`/`P1_31`, so its pins are
emitted B first. QMK's `ENCODER_DIRECTION_FLIP` is no use for that, because it would turn the
wheel round with it. Clockwise means away from the user on both: the wheel's right-hand key and
the roller's upper one.

## ISO DE specifics

Confirmed by diffing the DE map against US rather than assumed:

| Evidence | DE | US |
| --- | --- | --- |
| `bslash_iso` (key beside Left Shift) | present | absent |
| `hash` (key beside Enter) | present | absent |
| `bslash` (ANSI, above Enter) | absent | present |
| Enter | `18x24` — tall | `26x12` — wide |
| Left Shift | `14x12` — short | `26x12` |
| `y` / `z` labels | Z / Y (QWERTZ) | Y / Z |

**ckb-next names keys by US position, which is also QMK's convention.** So the key named `z`
is the one where US has Z — labelled Y on a German board — and maps to `KC_Z`. The German
labelling is a host-side concern; firmware sees positions. Only two things are genuinely
physical about ISO here: the two extra keys (`KC_NUBS`, `KC_NUHS`) and the key shapes.

The enter is the one key ckb-next cannot describe. An ISO enter is two rectangles -- 1.5 units
wide in the row above, 1.25 in the row below, with the key beside it tucking under the
overhang -- and `18x24` is the box around the pair, which is why the application drew a plain
tall block. `hash` ends exactly 0.25 units inside that box, which is the overhang measured
rather than assumed, and the VIA definition carries it as KLE's second rectangle. QMK's own
layout has no such thing, and nothing in the firmware looks at a key's shape.

## RGB matrix

The table is **190 entries long, one per LED in the firmware's own `LedInfoMap`**. QMK will
not address an LED past the end of it, and this keyboard has LEDs that ckb-next's geometry
never places, so stopping at what has coordinates would make the length a number someone
chose. It is read out of the keyboard instead.

| Entries | Flag | What they are |
| --- | --- | --- |
| 123 | `LED_FLAG_KEYLIGHT` | under keys. 119 keys, four of which have two LEDs: the wheel button, the profile-switch key, the lock key and the mute key. |
| 55 | `LED_FLAG_UNDERGLOW` | the three bars of the LightEdge (22 along the top, 11 down each side), the ring of eight around the iCUE wheel, the three of the logo |
| 12 | none | the six status icons, and six slots with nothing fitted |

Positions are scaled from ckb-next's 16ths-of-an-inch grid onto QMK's 224x64 space,
preserving the bounding box so the negative coordinates of the left bar and top bar land
correctly. Four more keys carry a scancode and no LED at all -- the two wheels' rotations,
which are encoders rather than matrix positions.

### The twelve entries that carry no flag

A flag of zero keeps every effect away, and that is what these entries are for: they exist so
that the indices after them line up, not to be drawn on. It is also why the coordinate they
carry is harmless -- nothing reads it.

**Six are the status icons.** Single-channel LEDs, on or off with nothing in between, so a
colour would be meaningless and what they mean is decided by what the keyboard is reporting.
`indicators.c` drives them by index and is the only thing that does. The channel table in
`is31fl3743b_leds.c` marks which LEDs have one channel, so the generator finds them rather
than being told, and refuses to build if the measured table ever places one of them.

**Six are slots with nothing fitted** -- 14, 58, 101, 113, 115 and 130 -- found by lighting
each one and seeing nothing come up. 14 is the space between F12 and Print.

### The 174 versus 193 question, resolved

`led_bragi.c` reports **193** LEDs while ckb-next's geometry names **174**. Cross-checking ckb-next's
`keymap_bragi` against OpenRGB master's `corsair_k100_layout` accounts for all 19, and the
count 193 is confirmed from the other side too: OpenRGB's LED indices run to a maximum of
**192**, so 0–192 inclusive.

| LED indices | Count | What they are |
| --- | --- | --- |
| 0–3 | 4 | Reserved. The first four `keymap_bragi` entries are `{0, -1, KEY_NONE}` padding. |
| 49 | 1 | `bslash`, the ANSI backslash. **Not present on an ISO board**, so correctly absent. |
| 103, 104, 112, 113, 115, 116, 127, 130 | 8 | `volup`, `voldn`, `rwin`, `light`, `ro`, `ctrlwheelcw`, `mr`, `ctrlwheelccw` |
| 117–121, 129 | 6 | Unnamed in both ckb-next and OpenRGB. Genuinely unknown. |

**So 174 is correct for this board, not deficient.** Four are padding, one is ANSI-only, and
six are unknown to every public source.

The counts also agree across the two projects, which is worth noting because they were read
from different places: ckb-next's array holds 194 entries of which the first four are
padding, leaving 190 real LEDs, and 190 is exactly what the firmware's own `LedInfoMap`
holds. The two sources agree on *how many* LEDs exist. Whether they agree **index for index**
was the open question, and the answer is no -- the four padding entries at ckb-next's head
were the first reason to doubt it, and the measurement below settled it.

The middle group raised a question that the measurement has since closed. Those eight carry
LED indices in `keymap_bragi` but are flagged `hasLed == false` in ckb-next's GUI geometry —
the two tables in the same project disagree — so `volup`, `voldn` and the two wheel-rotation
entries might have been lit in hardware and missing only from the drawing data. They are not:
all 190 slots have been lit one at a time, 178 of them turned out to be a key or a light, and
the twelve left over are the six status icons and six slots with nothing fitted. Nothing is
omitted.

OpenRGB's numbering does **not** line up with the firmware's map, which is worth knowing
before borrowing anything from it: it puts the wheel's ring at 182–189 where the keyboard has
it at 120–127. What it corroborates is the hardware rather than the order — the iCUE wheel
has eight LEDs around it, and the measurement found exactly eight.
**Which driver and channels light LED *n* is known**, because `is31fl3743b_leds.c` is read
out of the firmware's own table.

### What the LED order turned out to be

Whether entry *n*'s **coordinate** belongs to LED *n* was an open question for as long as the
answer was derived rather than looked at. Three derivations were tried and all three were
wrong: ckb-next's order, which is alphabetical by key name; the key matrix, strobe by strobe;
and the physical rows. Each matched at index 0 and diverged within twenty.

What settled it was the probe in VIA's Diagnostics menu, one slot at a time:

| Slots | What is there |
| --- | --- |
| 0–119 | the keys, in **six rows of 22**, each row starting with a macro key and running across the main block before taking that row's share of the navigation and number pads. Five slots in them have nothing fitted and still take their numbers. |
| 120–127 | the ring around the iCUE wheel, clockwise from the top. |
| 128–129 | the wheel button, which has two LEDs. |
| 130 | nothing fitted. |
| 131–152 | the top light bar, left to right -- except its 12th to 15th segments, which are at 150, 149, 152 and 151, in that order, between the 11th at 141 and the 16th at 142. |
| 153–156 | the profile-switch key and the lock key, two LEDs each. |
| 157–167 | the left light bar. |
| 168–169 | the mute key, two LEDs. |
| 170–172 | the logo: left, centre, right. |
| 173–178 | the six single-colour status icons, in the order the printed icons run. |
| 179–189 | the right light bar, which nothing reached until it was found here. |

Three things are worth knowing, because none of them is guessable. The **media keys sit in
the top row**, where they are printed, rather than with the other keys of their strobe. The
**number pad's rows are not the ones they look like**: 1, 2, 3 and its enter key come before
4, 5, 6, all in the row that carries A to Ä. And four keys -- the wheel button, the
profile-switch key, the lock key and the mute key -- have **two LEDs each**, which is why 119
keys take 123 slots.

**All three light bars were walked**, segment by segment, like everything else. The top bar
is the proof that these are sequences and not ranges: four of its segments are out of order,
at 150, 149, 152 and 151, between the eleventh at 141 and the sixteenth at 142. The side bars
came out in plain ascending runs, 157 to 167 and 179 to 189, and that is the order they light
in. The ring agrees with ckb-next, which names its segments by angle -- 22.5 degrees through
337.5, clockwise from the top -- and the walk found 120 at the top with 127 to the left of it.

Which end each run starts at is measured as well. The side bars were walked **top to bottom**
and the top bar **left to right**, so 157 and 179 are the topmost segments of their bars and
131 is the leftmost of the top one -- which is where ckb-next puts `leftbar1`, `rightbar1` and
`topbar1`, so the names and the hardware agree end to end. Nothing in the lighting is inferred
any more.

It was worth asking rather than assuming, and worth saying why: nothing this firmware draws
would have shown a side bar upside down. Every segment of one carries the same x, so a sweep
across the keyboard lights the whole bar at once either way; it would take an effect that
reads y.

The generator refuses to emit if the measured table and the keys the matrix scans are not the
same set, so a renamed or added key stops the build instead of shifting every LED after it.

## Keycode choices worth knowing

- **G1-G6** are `MC_0`-`MC_5`, the first six of VIA's sixteen macros -- M0 to M5 in the
  application, where they are recorded and stored on the keyboard. They sent `KC_F13`-`KC_F18`
  before, the conventional stand-in for a macro key, which stood in for nothing: no host does
  anything with F13 unless something was bound to it. A macro that has not been recorded is
  empty and the key does nothing, which is the one thing to know before reporting G3 as dead.
- **The two rotations are encoders**, not matrix positions. ckb-next reports them as keys, but
  the stock firmware attaches `P1_28`-`P1_31` to pin interrupts and nothing in the matrix sees
  a turn. The iCUE wheel sets the lighting's brightness and the volume roller the volume,
  both confirmed by turning them; the roller's directions are crossed because it reports the
  opposite way round from the wheel.
- **The wheel's button** is `K100_RGB_EFFECT`, a keycode this keyboard adds, and steps
  through the effects this firmware is built with, skipping the one that paints black because
  the key beside it turns the lighting off. It sets no colour: that one piece of state belongs
  to whoever is configuring the keyboard, and a key that wrote it fought the application for
  it. It used to be `KC_MUTE`, which the mute key beside it already was.
- **`lock`** is `GU_TOGG`: it suppresses the GUI keys, which is what the Windows Lock icon
  above it reports. **`profswitch`**, left of the wheel, is `K100_LIGHTS_TOGGLE`: the profiles
  it switched belong to the stock firmware, and turning the lighting off and on is the nearest
  thing this one has, beside the wheel that sets the brightness. It was `KC_NO`, which VIA
  draws as a blank key.
- **`fn`** is `MO(1)`, and layer 1 passes everything through except eight keys. Two are there
  because the keyboard would otherwise have no way to do them at all: **Fn+Esc** is `QK_BOOT`,
  the only route back to Corsair's bootloader a user can take deliberately, and
  **Fn+Backspace** is `EE_CLR`, the only way back to the compiled defaults once something has
  been stored over them. **Fn+N** is `NK_TOGG`: this firmware reports all keys at once, and a
  host that cannot read that reads nothing -- a BIOS or a boot menu, where there is no
  application to put it right with. **Fn+Left** and **Fn+Right** are `RM_SPDD` and `RM_SPDU`,
  the effect speed, which is the one lighting value with no control of its own on the board.
  **Fn+3** and **Fn+4** are `TG(2)` and `TG(3)`, which switch the third and the fourth layer on
  and off; both start transparent. QMK's tri-layer keys are built in as well, because VIA turns
  them on, but `fn` is not one: with the third layer switched on, the lower tri-layer key held
  would switch the fourth on too. **Fn+M** is `K100_MATRIX_TEST`, which opens VIA's matrix
  test: QMK answers that request with zeros unless its secure state is unlocked, because the
  answer is every switch as it is held, to any program on the host. The key unlocks it at the
  keyboard, every key press keeps it open, and a minute with none closes it, as does the key
  again. M is red while it is open. See `matrix_test.c`.

### Watching Fn+N actually switch

It was the keycode and nothing more for a long time: stored, QMK's own, and never seen doing
anything. The keymap read back off the keyboard says `0x7013` at N on layer 1, which is
`NK_TOGG` -- but a stored keycode is not a working feature.

What makes it observable is where the reports go. `send_keyboard()` writes to
`USB_ENDPOINT_IN_KEYBOARD` and `send_nkro()` to `USB_ENDPOINT_IN_SHARED`, which are different
endpoints on different interfaces, so the kernel binds them as different input devices. Each
press of Fn+N therefore has to move the keystrokes from one event node to the other, and
`tools/watch-input.py` names the node every press arrives on.

Measured, pressing A with Fn+N between each:

```
event10  keycode 30  press
event7   keycode 30  press
event10  keycode 30  press
event7   keycode 30  press
event10  keycode 30  press
```

Strictly alternating, which is the switch working end to end. Fn+N itself produced no event,
which is also right: QMK consumes it and sends the host nothing.

Which way it went is the keyboard's to say rather than something to deduce from a node
number, so it says it: `NKRO` under Diagnostics reads `on` or `off` from `keymap_config.nkro`,
and `watch-input.py` prints the same line before it starts listening. The test without any of
this is still to hold seven keys and count what arrives -- the boot report has six places, and
that is the whole of the difference.

## The lighting menu is declared, not VIA's own

VIA ships a `qmk_rgb_matrix` menu that a definition can ask for by name, and it is the
wrong menu for this keyboard. Its effect dropdown lists all 45 effects QMK has and sends
the position in that list, while QMK numbers only the effects that are **compiled**. This
firmware compiles four, so 2 is a rainbow here and "Breathing" there. Picking breathing
would start the rainbow and nothing would say so.

The menu is therefore emitted from the same `ANIMATIONS` table the firmware's animation
list comes from. The dropdown holds exactly the effects that exist, at the numbers they
answer to, and the colour and speed controls carry a `showIf` so that each appears only
for the effects that read it.

### Why the rainbows are the keyboard's own

Five of the six effects are, and the two rainbows are there for a reason worth writing
down: **QMK's rainbows read the stored colour.** `CYCLE_ALL` and `CYCLE_LEFT_RIGHT` replace
the hue -- with the clock and with the LED's position -- and keep the saturation they are
handed, which is the saturation the *plain colour* is set to. A keyboard set to white
therefore has white rainbows. The effect runs, every LED is painted, and nothing about it
looks like a rainbow; it is indistinguishable from the solid colour, and the control that
would have put it right was hidden by the `showIf` that said rainbows read no colour.

`K100_RAINBOW` and `K100_RAINBOW_SWEEP` in `effects/rainbows.inc` take the hue the same way and
paint it fully saturated. The colour then belongs to the one effect that is a colour, which
is what the `showIf` says, and one knob no longer reaches across three effects.

### Why Digital Rain falls by position

QMK's Digital Rain moves a drop from one matrix row to the next. On this keyboard row 6 is
the number pad and row 7 the buttons along the top, so a drop would jump there from the
bottom row. `K100_DIGITAL_RAIN` in `effects/built_in_colours.inc` moves a drop to the light
under it instead, which the generator works out from the measured key centres in
`tools/k100_rain_paths.py`: the nearest light more than half a key lower and within half a
key across. Drops begin on the lights nothing falls onto -- the top bar, the wheel ring, the
tops of the side bars and the few keys with nothing above them.

Reactive Cross and Reactive Nexus in `effects/reactive_cross.inc` find a press's row and
column the same way: a light is on the row within half a key of it in height, and on the
column within half a key across.

### How the heatmap warms

`K100_TYPING_HEATMAP` in `effects/heatmap.inc` keeps a heat per light. `key_events.c` hands
it every press, and it warms only while it is the running effect, so choosing it starts a
cold keyboard. A press adds an eighth of full heat to the key and up to half that to the
lights within two keys, measured from the key each light answers to. Distances are in key
widths: the layout is stretched to 224 by 64, so a key is not as tall there as it is wide,
and `layout_scale.h` carries both sizes. The speed sets how long a key takes to cool from
fully hot to dark, 60 seconds at the slow end and 3 at the fast end.

### Why "Off" is effect 4 and not zero

VIA's own menu offers "All Off" as value zero, and zero is not an effect. It disables the
matrix, and QMK draws the status icons from inside the lighting task:

```c
rgb_task_render(effect);
if (effect) {
    rgb_matrix_indicators();
    rgb_matrix_indicators_advanced(&rgb_effect_params);
}
```

With no effect running there is no call, and the task then stops sending frames at all --
*"we only need to flush once if we are `RGB_MATRIX_NONE`"* -- so no other hook can paint
them either. Turning the key lighting off from the app would take Num Lock with it.

So the menu does not offer zero. Its "Off" selects `K100_LIGHTS_OFF` in
`effects/off.inc`, an effect that paints black: the task keeps running, the indicator
hook keeps being called, and the keyboard goes dark with its icons still lit. QMK numbers a
keyboard's own effects after every built-in, which makes it 4 here, and a `_Static_assert`
in `rgb_matrix_kb.inc` holds that number -- and the rainbows' 2 and 3 -- against what the generated
definition sends.

Measured on the keyboard, reading the LED output buffer over SWD while the firmware ran:
with "Off" selected the key channels hold `0x00` and the lit indicator's channel still holds
`0xff`, where before the switch both held `0xff`.

The same asymmetry works in the firmware's favour one level down. An effect's colour goes
through the brightness, so brightness zero is dark keys; the icons are written with
`rgb_matrix_set_color()`, which hands its three bytes to the driver unscaled, so they are
lit either way.

The four controls are QMK's `id_qmk_rgb_matrix_*` values on channel 3.
`tools/via-lighting.py` drives the same four, which is how the menu is checked against the
firmware without the application:

```sh
python3 tools/via-lighting.py                 # read all four
python3 tools/via-lighting.py --effect 2 --speed 200
```

Measured on the keyboard: all four are written and read back, and the four it reports
agree with the same values read out of `rgb_matrix_config` over SWD.

### Telling the application what the keyboard did

VIA reads these values when it connects and afterwards knows only what it wrote itself, so
the wheel button stepping the effect and the wheel turning the brightness happen behind its
back: the dropdown goes on naming the effect that was running when the menu loaded, and the
next change made there lands on top of a state the application no longer knows.

VIA has a way out that the keyboard drives. It passes every report that arrives on its own
through a handler looking for a **UI sync request** -- report `0x16`, version 1, then which
channel and value to read again -- and recognising one consumes the report, so it never
reaches the code that matches replies to commands. `via_ui_sync.c` sends one after each of
the three things that change the lighting without the application asking.

The request is not in QMK: its `via_command_id` stops at `0x15`, and `parseUISyncRequest` in
VIA's own bundle is what the layout follows. An application that does not know it loses
nothing by dropping it, unless it is waiting for a reply at that moment, in which case it
would take this for the reply -- which cannot be avoided from the keyboard's side, since a
keyboard cannot ask which version is listening. `tools/k100_via.py` skips these reports for
the same reason.

### A colour per LED, painted from the application

VIA can paint keys: a palette appears beside the keyboard and dragging across it sends one
colour per key, which the keyboard stores. Three things had to be true for that, and the
third is why it could not have been done before the LED order was measured.

**The definition has to name an LED for each key.** The index goes in the key's *legend*,
not in a property on it -- `l128` on the second line, where VIA's reader looks for it after
running the labels through its own alignment table. A property called `li` is what the
transformed definition carries, and a definition that writes one is rejected by the schema.
The application asks for per-key colours only if some key names an LED, and then for every
index from zero to the highest named, so this is also the switch that turns the feature on.

**The protocol is VIA's, on a number the keyboard does not choose.** Painting is
`id_custom_set_value` on channel 0, value 1, with the LED index and the colour behind it, and
reading is the same with `id_custom_get_value`. Channel 0 is the channel VIA leaves to the
keyboard, so this keyboard's own values -- the version, the LED probe, its index -- start at
**2**. The version used to be value 1, which would have answered the painter with a string.
Like the UI sync request, this is read out of VIA's bundle: `getPerKeyRGBMatrix` and
`setPerKeyRGBMatrix` in the application, with `PER_KEY_RGB_CHANNEL_COMMAND = [0, 1]`.

**The colours have to go somewhere.** `VIA_EEPROM_CUSTOM_CONFIG_SIZE` is what QMK gives a
keyboard for its own stored state, and declaring a size is what creates the region. 190 LEDs
at three bytes -- a hue, a saturation and a brightness each -- plus the lock colours, the
reaction's settings and room to grow into, which is 618 bytes in all. The region comes out of
what the dynamic keymap leaves, so the macro buffer shrinks by that much: 237 bytes, from 855.

### Turning one key off, and the brush that does it

The painter sends a hue and a saturation, and neither can say *off*: zero saturation is white.
So each stored colour carries a **brightness** of its own, and the one a painted key gets is a
property of the brush rather than of the stroke -- `K100_VIA_PAINT_VALUE`, a dropdown beside
the palette with `Full`, `Bright`, `Half`, `Dim` and `Off`. Pick one, paint, and every key
painted afterwards takes it. A dropdown and not a range for the same reason the LED probe has
one: VIA draws a range with no number beside it, and "how bright is the brush" is a question a
control has to be able to answer.

The brush is not stored. It is not a property of the keyboard, and one that came back set to
off after a power cycle would make the next stroke look like a keyboard that had stopped
working.

In the effect, a stored brightness **scales** the one the wheel sets rather than replacing it:
the wheel still dims the whole keyboard, a key set to half stays half of whatever that is, and
a key set to zero is off at any setting. The application cannot see any of this -- it reads a
hue and a saturation -- so a key that is off still shows its colour in VIA's drawing.

One consequence worth writing down: the default is no longer what an erased region reads as.
Zero bytes mean *off everywhere* now, so the defaults are written rather than assumed, in both
places that reset them.

**What a painted keyboard survives.** The colours are read back whatever VIA makes of its own
stored data. VIA's marker carries the *build date*, so a firmware built on another day resets
the keymap and the macros -- that is VIA's decision and not one a keyboard can argue with --
but nothing about a new build date makes the colours in this region wrong. They were tied to
it at first, and a painted keyboard went white on the next day's build. Only a change to the
shape of what is stored clears them now, which is the one case where what is in the region
cannot be read back, and it arrives through `eeconfig_init_kb()`.

**What shows them is an effect of the keyboard's own**, `K100_PER_KEY`, which gives every LED
the colour stored for it at the brightness the wheel sets. It is the fifth entry in the
dropdown, and it was the last one declared in `rgb_matrix_kb.inc` when it was added: the
numbers VIA sends are the order the effects are declared in, so appending is the one change
that moves nothing already in use. The two reactive effects were appended after it for the
same reason, and read the same stored colours. Painting without selecting it stores colours that nothing draws, which
is exactly what it looks like: a painter that does nothing.

**The colours are read before QMK decides to wipe the EEPROM, which cost a measurement to
find.** `via_init()` runs before `quantum_init()`, and `quantum_init()` is where QMK notices
that `EECONFIG_MAGIC_NUMBER` has moved and erases the whole EEPROM. So on the first boot of a
firmware whose stored shape changed, `via_init_kb()` has already read the region -- and what
it read was the *previous* firmware's bytes. Measured, with the table at a new address: LED 1
came back with saturation 41, which is `0x29`, which is the low byte of `KC_ESC` where the old
dynamic keymap's second keycode had been. `eeconfig_init_kb()` is the hook that runs from
inside that erase, and putting the RAM copy back in step there is the fix.

Two further details are worth knowing. **A key with two LEDs gets the colour on both**: the
application paints one index, and `lighting_store.c` gives the same colour to every other LED
at the same position -- which is how it finds them, because two lights under one key carry one
position and the generator refuses to emit a layout where two LEDs share a position without
sharing a key. And **only keys can be painted**, because only keys are drawn: the LightEdge
bars, the logo and the wheel's ring have nothing to click on. They have controls of their own
instead, below.

### The zones: what the painter cannot reach

The 55 lights that are not keys -- 22 along the top, 11 down each side, 8 around the wheel and
3 behind the logo -- get a **colour and a brightness each**, in a `Zones` group beside the
painter. Both act the moment they are set, which is the difference between a zone and a
painted key: a key is one of a hundred and takes whatever the brush was carrying, while a bar
is one thing with two properties, and a control that only takes effect the next time something
*else* is used is a control that does nothing when it is used. The brush stays with the
painter. A colour set on a zone that is off turns it on, because the alternative is a colour
field that appears to do nothing; dimming and switching off stay with the brightness beside it.

They write the same per-LED table, so a zone costs no storage and resets nothing, and reading
one back answers with its first LED -- a zone has one colour, so its first LED is its colour.

Which LEDs a zone is made of is **generated** out of the measured table, into `led_zones.h`: a
run of indices each, in the order the menu offers them. The definition numbers its controls
from `K100_VIA_ZONE_FIRST`, two per zone, in that same order, so the firmware and the
definition share one number and one order rather than a list either could get wrong. Three
things the generator refuses, each of which would have shipped a zone that paints the wrong
lights:

- a zone that is **not one run** of indices, because a run is all the firmware is told;
- a light claimed by **two** zones;
- a light claimed by **none** -- the painter paints keys and these paint zones, so a light in
  neither is a light nothing can set.

A zone is made of **lights** rather than of names that start the same way, which is what keeps
the wheel's button out of the wheel's ring: `ctrlwheelb` starts with `ctrlwheel`, and a key
belongs to whoever presses it. The logo needed the same care from the other side -- its three
are `logoleft`, `logo` and `logoright`, so a stem with a number would have found one of them.

In Per Key each of the three bars also takes an **animation**, chosen beside its brightness:
Steady, Breathing, Wave or Rainbow, with one speed for all three. They run in the bar's own
colour and brightness, so a bar that is off stays off, and every other effect draws the bars its
own way and ignores them. An animation runs from one end of a bar to the other, and the bar's
indices do not give that order -- the top bar's middle four are wired out of it -- so
`bar_animations.h` carries each light's place along its bar, measured along whichever way the
bar is longer. They are stored after the effect colours in the slack of VIA's custom region, so
they cost nobody their keymap; an animation nobody set reads as Steady.

### A lock on the key that carries it

Caps, Num and Scroll Lock light **their own keys** while they are on, in a colour and at a
brightness picked in VIA. That is the same news the icons above the number pad carry, in the
place somebody is looking: an icon over the number pad is a long way from the key just
pressed. A brightness of zero is how to say one of them should stay out of the way. Turning
the key lighting off darkens them with every other key, from the profile-switch key and from
the menu's `Off` alike, and the icons go on reporting the locks. This is built and has not been
watched on the keyboard yet.

Which LED sits under which lock key is generated into `lock_leds.h`, and so is each lock's
*place* in the order. `indicators.c` builds its own list **at** those places rather than in
that order, with designated initialisers, so reordering the generator's list moves it too and
a lock that leaves the list stops the build. QMK's three names for the host's bits are the one
thing that cannot be generated, so they are the one thing written out.

The colours live beside the painted ones so that they survive a power cycle, which is what
makes them worth choosing at all. That is what took the region from 570 bytes to **586** --
nine for the locks and seven kept back on purpose, because growing it is the one thing left
that clears what a user has stored, and the next small feature should not cost somebody their
keymap. The macro buffer is what is left over: 269 bytes, which the keyboard reports.

### Taking it off the keyboard and putting it back

Growing that region erases it, and that is not a thing to be endured when it can be undone.
`tools/via-per-key.py --dump` reads every stored colour into a file and `--load` writes it
back; the load is grouped by brightness, so it costs one command per distinct brightness
rather than one per LED.

What makes the dump complete is one byte. A per-key read reports the brightness **after** the
hue and the saturation VIA asks for, in a byte the application never looks at -- it reads a
reply by position and ignores the rest. Without it a backup would have carried two thirds of
each colour, which is worse than none: it would have looked like a backup.

Exercised in that order, which is the whole proof: dump, flash the reshape, read back **0 of
190** colours -- it really does clear everything -- load, and `cmp` says the keyboard reads
back byte for byte identical to the dump taken before the flash.

### All four of them, in one file

The colours were the first thing worth saving and not the only thing stored. Four separate
things live in this keyboard's EEPROM because somebody chose them, and the one change that
clears them clears all four together:

| | Where it is | What reads it |
| --- | --- | --- |
| the keymap | VIA's dynamic keymap, every layer | `id_dynamic_keymap_get_buffer` |
| the macros | one packed buffer | `id_dynamic_keymap_macro_get_buffer` |
| the colours | one per LED, with its own brightness | the key painter's own value |
| the reaction | what the reactive effects do | this keyboard's own values |

```sh
python3 tools/k100-backup.py --save before.json
python3 tools/k100-backup.py --restore before.json
```

The keymap and the macros are taken as *buffers* rather than a position at a time, which is
what they are: 42 reports instead of 576 for a four-layer eight-by-eighteen keymap.

**A restore is checked rather than hoped about.** Everything is written, then read back and
compared, and the tool says which of the four match. A backup nobody has restored is a file.

Three things in it are decisions rather than mechanics:

- **The keymap is written last.** Its half-written state is the one worth least -- a keyboard
  with the wrong keycodes on some keys -- so an interrupted restore has already put the rest
  back, with the file still on disk to try again with.
- **A setting the definition no longer declares is left out**, on a restore as on a backup.
  A file from before the reaction lost its choice of the painted colours still carries that
  choice, and the firmware it goes back to has nowhere to put it.
- **A file carries the matrix and the layer count it came from**, and a restore refuses one
  that does not match. A keymap buffer written at the wrong shape is not a wrong keymap, it is
  a scrambled one.

The knowing lives in `tools/k100_stored.py` and the command is presentation on top of it, so
`via-per-key.py` and the backup cannot disagree about what is stored or where. A file written
here holds its colours under the same key the colour dump uses, so `--load` reads either.

**The macro buffer changes size, and that is the case this was built for.** It is whatever the
2 KB EEPROM has left once the dynamic keymap and the stored lighting are in it, so growing the
lighting shrinks it -- which is exactly what the reshape below did, from 269 bytes to 237. So
the macros are *fitted* to the buffer on the way back rather than written at the length they
were saved, and what is compared afterwards is their **content**, not the buffer: 269 bytes of
nothing and 237 bytes of nothing hold the same macros, and a tool that called those different
would be crying wolf about the one situation it exists for.

Fitted, not truncated. QMK skips bytes past the end of its buffer rather than writing them, so
a buffer that is too long is written safely and silently short -- which is how a restore would
drop the last macro without a word. A restore that would cut into real macro content refuses
and writes nothing.

### Growing the region on purpose

The lighting's region was `190 * 3 + 16` and had two bytes left, with every new setting
costing one. The next one would have forced a reseed anyway, at whatever moment it happened to
be wanted -- so it was done deliberately instead: `190 * 3 + 48`, which leaves thirty-three
spare after everything stored today, with `EECONFIG_MAGIC_NUMBER` moved once and
`k100-backup.py` proven around it.

Measured through the whole thing, which is the point of having the tool: save, flash the
reshape, restore, and the keyboard reads back identical in all four -- keymap, macros, colours
and settings -- across a change that also shrank the macro buffer by 32 bytes.

It costs those 32 bytes of macro space, because the region comes out of what the dynamic
keymap leaves. That is the trade, written down: a third of the spare macro buffer for a
lighting region that will not need reseeding again for a long time.

### What an update no longer throws away

VIA marks its stored data with the **build date**, to the day:

```c
char *p = QMK_BUILDDATE;  // "2026-10-24-06:27:37"
magic0 = ((p[2] & 0x0F) << 4) | (p[3] & 0x0F);   // year
magic1 = ((p[5] & 0x0F) << 4) | (p[6] & 0x0F);   // month
magic2 = ((p[8] & 0x0F) << 4) | (p[9] & 0x0F);   // day
```

So a firmware built on another calendar day resets the keymap and the macros of a keyboard
whose storage did not change at all, and two builds on one day that *do* change it keep them
-- which is the case the check exists for. It is the wrong question asked twice over.

`qmk/patches/0006-via-eeprom-marker-is-not-a-date.patch` lets a keyboard name the marker
instead, and this one names `EECONFIG_MAGIC_NUMBER`: the number that already moves when the
shape of what is stored changes, with every move that has happened listed beside it in
`config.h`. Keyboards that name nothing keep the build date, so the patch changes nothing for
anyone who has not asked for it.

What a keyboard stores therefore survives every update except the one that reshapes its
storage -- and that one is deliberate, in one place, for a reason written down, and can be
dumped and restored around.

### Reacting to a press, as one piece of arithmetic

Two effects react to typing, and both are the same wave. A press starts at the key it landed
on and travels outwards at a fixed speed, bright at the front and fading behind it, and an
LED is lit by how far behind that front it is:

```c
static uint8_t k100_wave(uint16_t front, uint8_t away) {
    if (front < away) {
        return 0;                        // the wave has not arrived
    }
    const uint16_t behind = front - away;
    return behind > UINT8_MAX ? 0 : (uint8_t)(UINT8_MAX - behind);
}
```

`Reactive` and `Reactive Splash` differ in one thing: what `away` is. For the fade it is
nothing on the key that was pressed and out of reach everywhere else, so the wave never
leaves the key. For the splash it is the real distance across the layout, so the wave is a
ring. That is why the front is measured in the layout's own units and why a press travels 255
of them in one reaction: the far corner of this keyboard is 233 units from the near one, so a
wave that has gone 255 has crossed all of it -- and a fade is then exactly *255 minus how far
the wave got*.

The front is worked out once per slice of a frame rather than once per LED, because it is a
fact about the press and not about any LED. 190 LEDs by eight remembered presses is the
difference between eight divisions and fifteen hundred.

**A press is matched by position, not by index.** `rgb_matrix`'s ring records the one LED the
matrix map names for a key, and four keys here have two lights -- the wheel button, the
profile-switch key, the Windows-lock key and the mute key -- so the second light would never
see the press and the key would be half lit on every stroke. Two LEDs under one key carry the
same position in the layout, and the generator refuses to emit a layout where two *keys*
share a position, so the position is the key. `lighting_store.c` pairs them off the same way.

The reaction length comes from the one speed control, between 150 ms and 1.5 s. Not QMK's own
mapping, which is `65535 / (speed + 1)` ms and reaches 65 seconds at the slow end: a fade
that outlasts the typing is a keyboard that is simply on.

**A key reacts in the reaction's own colour, and in nothing of Per Key's.** It used to take
the painted colours by default, with its own colour as the alternative, and it read the
painted brightness under either. That made a reactive effect an overlay of Per Key, which is
an effect of its own. The lights that do not react -- the bars, the logo and the buttons above
the keys while they are left out -- are lit steadily in the same colour. The byte that held
the choice is still stored, unread, so nothing after it moved.

The colour sits beside the effect because "the colour of whatever effect is running" is one
question and a reader looks for it in one place. A group of their own was the first answer and
the wrong one: a section somebody has to find is a feature that does not exist, and the
Backlight group is where a colour control has always been. There is still never more than one
visible -- `Color` shows for the plain colour alone, and the reaction's for the effects that
react.

Which is not to say it is the *same* colour. One knob reaching across effects is the fault
this keyboard has already had, and the reaction's colour is stored separately for it.

**The four buttons above the keys do not react by default.** Profile switch, the iCUE wheel's
button, the Windows lock and mute are keys -- they are pressed, they are in the matrix, the
painter reaches them -- so a reaction had them flashing along with the typing, which is not
what a strip of mode buttons above the function row is for. They stay lit as painted, and
`Top buttons react` is for somebody who would rather they joined in.

Which LEDs those are is generated into `button_leds.h` from the same measured table as
everything else. The defining property is checked rather than assumed: each of these carries
**two** lights, which is why the keyboard draws them as round buttons, and a name in the
generator's `BUTTONS` that turns out to have one or three stops the build. Their matrix row
is not the rule -- row 7 carries the four media keys as well, and those are single-LED keys
in the function row where typing reaches them.

**The ring around the wheel follows the button in the middle of it**, and so is on the same
side of that setting. It is not a key, so nothing is ever pressed on it and a reaction would
have nothing to give it -- but a wheel whose centre lights up inside a circle that stays at
full brightness is a wheel that is not reacting, which is what somebody looking at it sees.
The measured layout puts all eight of its lights within two units of the button, so they are
not near it, they are part of it.

The firmware says that once, in `k100_answers_to()`, and every other answer is then asked of
the key an LED answers to rather than of the LED -- including whether it is a key at all. One
generated row, `{120, 8, 128}` in `follower_leds.h`, and the ring needs no case of its own
anywhere. Being a follower does not take it out of its zone: the colour is still
`Lighting -> Zones -> Wheel ring`, and this is only about which press it answers to.

The three bars and the logo answer to themselves and are not keys, so only an effect that
*travels* has anything to give them: a wave crossing the keyboard reaches them, and a fade
happens on the key that was pressed, which none of them is. So `Bars and logo react` appears
for the splash alone -- the generator marks that effect `travels` and the control follows that
mark -- and it is off by default, because a bar somebody set to one colour is a choice.

### The ring is also the wheel's gauge

Eight lights in a circle around a knob that sets the brightness, and they said nothing: a
colour somebody picked, on all the time. Turning the wheel now fills the ring like a gauge and
it goes back to whatever the lighting was doing 1.5 seconds later. `wheel_ring.c`, painted
from the indicator hook so it shows under every effect including the one that paints black --
a brightness you cannot see is still a brightness you are setting.

Two things about it are deliberate and would be wrong by habit:

**It is not scaled by the brightness it shows.** Every other colour on this keyboard is dimmed
by the wheel, and a gauge dimmed by the quantity it measures is unreadable exactly when
somebody is turning it down. The status icons are already written unscaled for the same
reason.

**The volume roller gets no such thing.** The volume is the host's, and a keyboard is never
told what it is: the roller sends `KC_VOLU` and `KC_VOLD`, which asks for a change and is not
an answer. A ring filled to a level worked out by counting our own requests would be showing
what we last asked for rather than what is so, which is the same reason the mute icon above
the keys stays dark. The brightness is the keyboard's own number and is read back from it.

The gauge fills smoothly rather than in eight steps: the segment the fill stops inside is lit
by however far into it the fill got, which is what makes eight lights read as a level. It
takes the ring's own zone colour, so it is in the user's colour and not one chosen here, and
it is drawn against `RGB_MATRIX_MAXIMUM_BRIGHTNESS` rather than against 255, so a firmware
built with a lower ceiling would still have a gauge that fills.

Those three bytes -- a source and a hue and a saturation -- come out of the slack
`VIA_EEPROM_CUSTOM_CONFIG_SIZE` was given for exactly this, so adding them clears nothing.
They also need no default written: the LPC EEPROM driver's erase writes **zeros**, and zero
is "painted, white".

### When the lighting goes dark by itself

Two reasons, one mechanism, because they are the same statement -- nothing is using the
lighting, so stop drawing it:

- **no host is there.** Not a preference, and so not a setting.
- **nobody is here**, for as long as `Lights off after` says. A setting, and `Never` until
  somebody asks for it: a keyboard that goes dark on its own without being told to looks
  broken, and "it turned itself off" is a bug report rather than a feature working.

QMK has both of these already, and **neither is reachable on this keyboard.**

`suspend_power_down_kb()` is called from one place: the loop in `protocol_pre_task()` that
spins while the host is suspended. That loop is compiled out here by `NO_USB_STARTUP_CHECK`,
for a reason that is not negotiable -- it never reaches `housekeeping_task_kb()`, which is
where the watchdog inherited from Corsair's bootloader is fed and where the recovery that
hands a dead keyboard back to that bootloader lives. A keyboard that slept through its own
watchdog would reset instead of resting. So nothing told the lighting that the host had gone
to sleep, and 190 LEDs stayed lit all night.

And `RGB_MATRIX_TIMEOUT` is a compile-time constant, which cannot be a setting.

So `lighting_sleep.c` decides it instead, once per trip round the main loop, where the
watchdog keeps being fed either way. `RGB_MATRIX_SLEEP` -- which this keyboard defines -- is
what makes `rgb_matrix_set_suspend_state()` do anything at all; without it the call compiles
to nothing.

The idle side reads `last_input_activity_elapsed()`, which counts **keys and both rotaries**.
That matters on a keyboard whose wheel sets the brightness: turning it up and watching the
lighting go out a minute later would be correct and useless.

### Whether the host is gone, read off the bus

The first version of this called `usb_device_state_get_configure_state()`, which reports
`USB_DEVICE_STATE_SUSPEND` once the controller has latched a suspend, the interrupt for it has
been taken, the ChibiOS driver has raised an event and `usb_event_queue_task()` has drained it
into a state. Four links, and **a host that goes away does not always set them off.**

The case that showed it is a host switched off while its port stays powered, which is what a
self-powered hub does: the keyboard keeps running, the state never becomes `SUSPEND`, and the
lighting stays lit. The idle timeout does fire there, which is what locates the fault --
everything downstream of the question works on the hardware, and only the question was wrong.
Which of the four links fails to deliver was never measured, and now does not have to be.

`host_presence.c` reads the bus instead. A host that is there sends a frame every millisecond,
and the controller counts them in `INFO.FRAME_NR` by itself, without an interrupt to enable or
anything to acknowledge. That matters here, because QMK registers no SOF callback at all, so
the counter is the only sight this firmware has of the traffic. A frame number that
has stopped moving is the one fact common to every way a host can leave: asleep, switched off,
unplugged, or a hub that disabled the port. The controller's own `DSUS` bit is derived from
the same silence after three milliseconds; this reads the silence directly.

**That register has already been watched doing it.** The table in
[`usb-bringup.md`](usb-bringup.md) records `INFO` frame number as *counting* under Corsair's
firmware and `0` under this one while the controller never saw the bus, taken with a debug
probe on this part.

`usbGetFrameNumberX()` is plain ChibiOS HAL and the LPC driver implements it, so the keyboard
calls the HAL and touches no register. One mapping was owed to it: the LPC546xx compat header
defined `USB_INFO_FRAME_NR_POS` and left the mask to NXP's macro of the same name, which
belongs to the *other*, full-speed controller on this part. Both are `0x7ff`, so the accessor
read the right field while naming the wrong peripheral. It is stated for this controller now,
and `chibios/test/register-check.c` exercises the driver's own macro instead of a paraphrase
of it.

**The threshold is a quarter of a second**, and what sets it is the silences that are *not* a
host leaving. A bus reset is driven for at least ten milliseconds and no frame crosses it, so
a few milliseconds would put the lighting out every time a host re-enumerated the keyboard;
USB's own three milliseconds of an idle bus is the shortest anything could be. A slow trip
round the loop cannot be mistaken for silence, which is the thing to worry about on a board
whose matrix alone costs four milliseconds a scan: the deadline is consulted only when two
samples read the *same* frame number, and a trip that took longer finds the counter further
on. What bounds it from above is the counter's wrap -- eleven bits come round every 2048 ms,
and two samples exactly that far apart would read alike -- and that is out of reach, because
the trip that takes the sample is the trip that feeds the inherited watchdog, and about a
second and a half without one resets the part.

**The lighting stays on for five seconds at power-up** while nothing has answered, and only
then goes dark. Without a debug probe, 190 lit LEDs are this board's only sign that the
firmware is running at all, which is why `bootloader.c` carries a whole diagnostic channel
made of how long the keyboard stays off the bus. A keyboard that came up dark and stayed dark
would look like a dead one. A working image is back on the bus in under a second, so a host
that is there is seen long before the five seconds are up and the lighting never goes out.

### Touching the keyboard wakes a sleeping host

The other half of the same absence. QMK's configuration descriptor declares
`USB_CONFIG_ATTR_REMOTEWAKEUP`, so a host that wants the feature enables it with
`SET_FEATURE` and ChibiOS records that in `USBDriver::status`. What was missing is the
keyboard ever sending the request, and QMK sends it from exactly one place: the same
compiled-out loop as above.

`remote_wakeup.c` sends it from the main loop instead, when `last_input_activity_time()` moves
and the host has permitted it. The timestamp instead of the time since: what matters is that
it moved, where "touched within the last so many milliseconds" would send the request again on
every trip for as long as that lasted. QMK's version also scans the matrix itself and repairs
its idea of what is held down afterwards, because nothing else scans while it spins; here the
main loop is running, so the key that wakes the host is scanned, debounced and typed like on
any other keyboard. Both rotaries count as touching it, the same clock the idle timeout reads.

Whether the host is asleep is not decided there. `usbWakeupHost()` signals resume from a
driver that is suspended and does nothing otherwise, which is the right layer to settle it in:
a host that is plainly gone and never reaches that state is a port that misses the suspend, to
be found and fixed where the suspend is read. **This has not been watched working**, and it is
the one thing here that still depends on that chain, where the lighting no longer does. If a
key does not wake a sleeping host, the next step is to find out whether the controller reports
the suspend at all -- which nothing in the firmware can currently say.

The write it ends in goes through `usb_lld_devcmdstat_write()`, which clears `DSUS`. That is a
read-modify-write of a register the interrupt handler also writes, and this is the first
caller to reach it from thread context while the handler is live, so the helper now holds the
read and the write in one critical section. See `chibios/patches/0010-devcmdstat-latched-bits.patch`.

### What the lighting costs, as a number

The lighting and the keyboard are the same loop. Once around it, QMK scans the matrix, hands
what changed to the host and works out a fifth of the next lighting frame -- so an effect that
takes longer to work out does not drop frames, it slows the loop, and the keyboard types
later. This board has less headroom than most: the matrix alone costs 4 ms a scan, because an
optical switch needs 500 us per strobe before the sense line means anything.

So the keyboard counts and reports three things, in `lighting_rate.c`: how often a whole frame
reaches the LED drivers, how often the main loop goes round, and how many presses `rgb_matrix`
is still remembering. The third is what makes the first two mean anything here -- the reactive
effects work per remembered press, so an idle keyboard measures them doing nothing. The ring
holds eight and keeps a press for a minute, so the worst case is eight keys tapped once.

```sh
python3 tools/via-lighting.py --measure
```

Measured on the keyboard with the ring full:

| Effect | Frames | Main loop |
| --- | --- | --- |
| Solid Color | 29 fps | 239 Hz |
| Rainbow | 28 fps | 231 Hz |
| Rainbow Sweep | 28 fps | 230 Hz |
| Off | 30 fps | 239 Hz |
| Per Key | 29 fps | 232 Hz |
| Reactive | 28 fps | 229 Hz |
| Reactive Splash | 25 fps | 209 Hz |
| Breathing | 28 fps | 229 Hz |
| Starlight | 29 fps | 233 Hz |
| Raindrops | 29 fps | 233 Hz |
| Rainbow Spiral | 27 fps | 223 Hz |
| Rainbow Pinwheel | 29 fps | 228 Hz |
| Rainbow Out-In | 28 fps | 225 Hz |
| Rainbow Gradient | 28 fps | 231 Hz |
| Jellybean Raindrops | 29 fps | 231 Hz |
| Digital Rain | 28 fps | 228 Hz |
| Typing Heatmap | 28 fps | 230 Hz |
| Reactive Cross | 28 fps | 230 Hz |
| Reactive Nexus | 28 fps | 230 Hz |

Breathing, Starlight and Raindrops read no presses, so they were measured with the ring empty.
They cost no more than Per Key, which reads a stored colour per LED where they read one for
the whole frame.
The four rainbows that follow where a light sits read no presses either. Spiral is the
dearest of them, at about 3% of the loop: a square root and an arctangent per LED.
Jellybean Raindrops and Digital Rain read no presses and cost about what Per Key does: the
rain moves its drops and works out how much of one is on each light once per tick of its
clock, and the frame only reads that back.
Typing Heatmap was measured with no keys pressed: its frame only cools and draws, and a press
warms the lights once, in the key handler, rather than in every frame.
Reactive Cross and Reactive Nexus were measured with no press remembered, which is none of
their cost; with presses they do per LED and press what Splash does, minus the square root.

The splash costs about 12% of the loop, which is the `sqrt16` per LED per remembered press,
and it is the dearest thing this firmware draws. Both numbers fall together, which is what
says the arithmetic is the cost rather than the frame pacing: `RGB_MATRIX_LED_FLUSH_LIMIT`
would have held the frame rate still while the loop slowed.

### What happened before it stopped

**Proven on the keyboard with the hang build.** All three requests below put the keyboard in the
bootloader, and after a normal image was written over it the log held each crash with a PC that
resolves to the requested function, and the kernel read as locked only for the second. It has
since recorded a real crash: a write into flash from the USB interrupt, reported in issue #1 and
fixed in 1.1.1 by `chibios/patches/0016-endpoint-zero-states-and-serve-order.patch`.

A keyboard that stops ends with a watchdog reset into Corsair's bootloader and a power cycle
that clears the RAM, so the record of the failure has to be in the EEPROM by then. `fault_log.c`
places two rings right after the region reserved for QMK, which changes nothing about the shape
of what is stored and so costs nobody their keymap:

| Ring | Slots | Words each | Records |
| --- | --- | --- | --- |
| events | 240 | 2 | what it was, when, how many were not written before it |
| crashes | 8 | 8 | what it was, when, PC, LR, xPSR, CFSR, the fault address, `BASEPRI`, which event it came after |

That is 544 words: 544 to 1087 at the sizes set in the driver. Two rings, so that a host that
reconnects over and over cannot push out the one crash the log exists for.

**Events** are boot, USB reset, configured, suspend and wakeup, the host going and coming back
as `host_presence.c` reads the frames, and this firmware jumping to the bootloader on request. A
reset the host repeats while the keyboard is already unconfigured is not recorded, because QMK's
hook reports a state and the state has not changed.

**A crash** is the watchdog warning or one of the four fault vectors, and `lpc546xx_crash.c` in
the port has a handler for each. The warning comes at most 1023 watchdog ticks before the timeout,
about 8 ms, and runs at priority zero, above the kernel's mask, so that a loop stuck with the
kernel locked is caught too. That is why nothing it reaches may call the kernel, including the
timer QMK provides, and `tools/check-firmware-image.py` walks the calls in the image and fails one
that reaches anything else. It feeds once, since each word takes milliseconds, writes the record,
and resets through an invalid feed. So `WDTOF` is set as it would have been, and the keyboard
still goes to the bootloader. A crash records the time of the last pass through the main loop. A
loop stuck with interrupts disabled through `PRIMASK` is reset with nothing recorded.

**How long a stall takes to show.** About 8 s, measured from the request to the keyboard leaving
the bus. That is the timeout inherited from the bootloader: `TC` reads 400000, and the 3.2 s that
figure gives at a nominal watchdog clock is not what the part does.
`board_init()` widens it for startup and `keyboard_post_init_kb()` puts it back. A keyboard
unplugged within those seconds records nothing.

**What counts as progress.** Three things stop the main loop from coming round without it being
stuck, and each feeds the watchdog because each step of it is bounded:

- A word programmed by QMK's EEPROM driver, in the one `program_word()` the erase and the block
  write use, so that Fn+Backspace and a keymap reset cannot outlast the timeout. The feed is in
  that driver and not in `lpcEepromWrite()`, because the crash handler calls `lpcEepromWrite()` and
  must not feed again after its one feed.
- A character of a macro, and each 100 ms of a macro delay, by
  `qmk/patches/0007-send-string-delay-tick.patch`. The cost of a delay is the delay itself: the
  main loop does not scan the matrix or draw the lighting until the macro has finished.
- Startup, under the widened timeout.

**Wear.** There is no head word: each entry has a sequence number, and the newest is found by
reading them, so every slot is written once per pass through its ring. NXP guarantees 100000
cycles (data sheet Rev. 2.8, table 23), the sheet does not say whether that wears a word or its
128-byte page, and the page is what is counted. The interval between writes follows from those
and from one decision: a host that does nothing but reconnect does not wear out the ring for ten
years. That comes to about one event per seven minutes, after a burst of 32 that covers ordinary
sleeping and waking. **Events past the budget are counted, not lost silently**: the next entry
written says how many came before it, up to 31. The burst is per boot, so a hub that cuts the
power to the keyboard over and over is limited by how fast it boots.

An erased slot, a garbage one and a write cut short all read as empty, and the first failed write
ends writing until the next boot.

**Reading it.** `Last crash` and `Last USB event` under Firmware, Diagnostics are the newest line
of each, since a label cannot page. To print all of it, or to empty it:

```sh
python3 tools/k100-fault-log.py
python3 tools/k100-fault-log.py --clear
```

`qmk/test/test-fault-log.sh` runs the log on the host against an EEPROM in an array, and decodes
what it builds with that tool.

**Proving it, without anybody unplugging anything.** `qmk/test/build-k100-variants.sh <dir>` builds
this image as `<dir>/images/hang`, along with the normal one, and on its own it is:

```sh
qmk/test/build-k100.sh <dir> K100_DIAGNOSTIC_HANG=yes
```

Ask for one of three:

```sh
python3 tools/k100-fault-log.py --hang unlocked
python3 tools/k100-fault-log.py --hang locked
python3 tools/k100-fault-log.py --hang fault
```

The keyboard should then be in the bootloader, after the timeout above for the first two. Write
a normal image over it, which leaves the EEPROM alone, and read the log. It has to show the
crash, with a PC that `arm-none-eabi-addr2line -fe <elf of the hang build>` puts in
`hang_with_kernel_unlocked`, `hang_with_kernel_locked` or `fault_on_purpose`, and `BASEPRI`
reading as locked only for the second.

## Validation

The generated files are checked structurally, not eyeballed:

- 119 layout entries with unique matrix positions, all inside 8 x 18
- 190 RGB entries with coordinates inside QMK's 224 x 64 space, every `matrix` reference
  resolving to a real key
- the VIA definition carrying the identical position set and matrix dimensions as
  `keyboard.json`

### The definition is checked with VIA's own reader

Those checks are this project's. They say the definition agrees with the firmware; they do
not say the application will take it. `@the-via/reader` is the package the application reads
definitions with, so that question has an answer here rather than in front of an empty Design
tab:

```sh
npm ci --prefix tools/via-definition-check
node tools/via-definition-check/check.mjs
```

It applies the three gates the application applies -- the schema guard for the file, the
transform, where the layout, the key bounds and the menus are checked, and the guard for the
transformed form, which is what gets stored and read back -- and then prints the menu and the
custom keycodes as the application will see them, with the numbers each control sends. A
definition that is merely valid can still send the wrong number, so the numbers are the part
worth reading.

ajv's strict-mode warnings on the way past are about VIA's schema, not about this definition,
and go to stderr.

The generator also refuses to emit at all if a key lacks a QMK keycode or an LED index, if a
HID code matches more or fewer than one geometry key, if a key would land at two matrix
positions, or if the scanning keys missing from the matrix are anything other than the two
encoders' rotations.
