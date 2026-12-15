# Lighting and stored settings

The lighting effects and the VIA lighting menu, per-LED colours, zones and locks, the reactive
effects and the wheel gauge, when the lighting rests by itself, how the keyboard tells whether
the host is there and wakes it, what the lighting costs, and how the stored settings are laid
out, kept across updates, backed up and restored. The LED order these build on is in
[qmk-layout.md](qmk-layout.md#led-order).

## Effects

The menu has 19 effects: QMK's Solid Color plus 18 of the keyboard's own, in `effects/` and
declared in `rgb_matrix_kb.inc`. Five react to typing: the four reactive effects and Typing
Heatmap. The number is what VIA sends.

| # | Effect | Colour | Speed | Reacts to typing |
| --- | --- | --- | --- | --- |
| 1 | Solid Color | the plain colour (`Color`) | | |
| 2 | Rainbow | full-saturation hues | yes | |
| 3 | Rainbow Sweep | full-saturation hues | yes | |
| 4 | Off | black; status icons stay lit | | |
| 5 | Per Key | painted colours, zones, bar animations | | |
| 6 | Reactive | `Reaction Color` | yes | yes |
| 7 | Reactive Splash | `Reaction Color` | yes | yes, travels |
| 8 | Breathing | `Breathing Color` | yes | |
| 9 | Starlight | `Starlight Color` | yes | |
| 10 | Raindrops | `Raindrops Color` | yes | |
| 11 | Rainbow Spiral | full-saturation hues | yes | |
| 12 | Rainbow Pinwheel | full-saturation hues | yes | |
| 13 | Rainbow Out-In | full-saturation hues | yes | |
| 14 | Rainbow Gradient | red to three quarters round the hues, top to bottom | | |
| 15 | Jellybean Raindrops | random hue per light, at least half saturated | yes | |
| 16 | Digital Rain | green | yes | |
| 17 | Typing Heatmap | dark, blue, green, red as a key warms | yes | presses warm it |
| 18 | Reactive Cross | `Reaction Color` | yes | yes, travels |
| 19 | Reactive Nexus | `Reaction Color` | yes | yes, travels |

- **New effects are appended.** VIA sends the declaration order, and a `_Static_assert` per
  effect in `rgb_matrix_kb.inc` stops the build if a number moves away from what the generated
  definition sends.
- **One colour control per effect.** The plain colour belongs to Solid Color and no other effect
  reads it. Per Key's painted colours belong to Per Key. Every other effect that lights in a
  chosen colour has one of its own.
- **The rainbows are the keyboard's own** because QMK's (`CYCLE_ALL`, `CYCLE_LEFT_RIGHT` and the
  others) replace the hue and keep the saturation of the plain colour, so a keyboard set to
  white shows white rainbows. `effects/rainbows.inc` paints the hue fully saturated. Spiral,
  Pinwheel, Out-In and Gradient use QMK's arithmetic for the effect of that name, measured from
  the middle of the layout.
- **Breathing, Starlight and Raindrops** each store a colour that is read by that effect only.
  Defaults are generated into `effect_colours.h`: Breathing 160/255, Starlight 32/255,
  Raindrops 124/255 (hue/saturation).

### Digital Rain and Reactive Cross by position

QMK's Digital Rain moves a drop from one matrix row to the next. Here row 6 is the number pad
and row 7 the buttons along the top, so drops would jump there from the bottom row.

- `K100_DIGITAL_RAIN` in `effects/built_in_colours.inc` moves a drop to the light below it.
- `tools/k100_rain_paths.py` works that out from the measured key centres: the nearest light
  more than half a key lower and within half a key across. The result is `rain_columns.h`.
- Drops start on lights that nothing falls onto: the top bar, the wheel ring, the tops of the
  side bars and the few keys with nothing above them.
- Drops glide between lights, and the rain advances once per tick of its clock; a frame only
  reads that state back.

Reactive Cross and Reactive Nexus in `effects/reactive_cross.inc` find a press's row and column
the same way: a light is on the row if it is within half a key in height, and on the column if
it is within half a key across.

### Typing Heatmap

`K100_TYPING_HEATMAP` in `effects/heatmap.inc` keeps a heat per light.

- `key_events.c` hands it every press. It warms only while it is the running effect, so choosing
  it starts a cold keyboard. Nothing is stored.
- A press adds an eighth of full heat to the key, and up to half that to lights within two keys,
  measured from the key each light answers to.
- Distances are in key widths. The layout is stretched to 224 by 64, so a key is not as tall
  there as it is wide; `layout_scale.h` has both sizes.
- The speed sets how long a key takes to cool from fully hot to dark: 60 s at the slow end, 3 s
  at the fast end.

### Off is effect 4

VIA's own menu offers "All Off" as value zero, which disables the matrix. QMK draws the status
icons from inside the lighting task, only while an effect runs:

```c
rgb_task_render(effect);
if (effect) {
    rgb_matrix_indicators();
    rgb_matrix_indicators_advanced(&rgb_effect_params);
}
```

With no effect the task also stops sending frames, so no other hook can paint the icons either.
Turning the keys off would take Num Lock with them.

- The menu does not offer zero. Its `Off` selects `K100_LIGHTS_OFF` in `effects/off.inc`, an
  effect that paints black. The task keeps running and the indicator hook keeps being called.
- Measured over SWD while the firmware ran: with `Off` the key channels are `0x00` and the lit
  indicator channel is still `0xff`.
- Brightness zero darkens the keys but not the icons: effect colours go through the brightness,
  and `rgb_matrix_set_color()` writes the icons unscaled.
- The profile-switch key (`K100_LIGHTS_TOGGLE`) selects the same effect and returns to the
  previous one.

## The lighting menu

VIA's built-in `qmk_rgb_matrix` menu lists all 45 QMK effects and sends the position in that
list. QMK numbers only the compiled effects, so that menu would select the wrong ones here.

- The menu is generated from the `ANIMATIONS` table in `tools/generate-qmk-layout.py`. The
  dropdown has exactly the effects that exist, at the numbers they answer to.
- Each colour and speed control has a `showIf`, so it appears only for the effects that read it.
- Brightness, effect, speed and colour are QMK's `id_qmk_rgb_matrix_*` values on channel 3.
  `tools/via-lighting.py` reads and writes the same four without the application:

```sh
python3 tools/via-lighting.py                 # read all four
python3 tools/via-lighting.py --effect 2 --speed 200
```

Measured: all four are written and read back, and they match `rgb_matrix_config` read over SWD.

### Telling the application what the keyboard did

VIA reads the menu values when it connects and afterwards knows only what it wrote. Three
things change them from the keyboard: the wheel button stepping the effect, the profile-switch
key turning the lighting off and on, and the wheel changing the brightness.

- `via_ui_sync.c` sends a **UI sync request** after each: report `0x16`, version 1, then the
  channel and value to read again.
- VIA passes every unsolicited report through a handler that recognises it and consumes it, so
  it never reaches the code that matches replies to commands.
- The request is not in QMK (`via_command_id` stops at `0x15`); the layout follows
  `parseUISyncRequest` in VIA's bundle.
- An application that does not know it drops it, unless it is waiting for a reply at that
  moment and takes this for the reply. The keyboard cannot ask which application is listening.
  `tools/k100_via.py` skips these reports.

## Per-LED colours

VIA's key painter sends one colour per key, and the keyboard stores it. Per Key (effect 5)
shows the stored colours at the brightness the wheel sets. Painting while another effect runs
stores colours that nothing draws.

- **The definition names an LED for each key** in the key's legend: `l128` on the second line,
  where VIA's reader looks after running labels through its alignment table. A property called
  `li` is rejected by the schema. The application asks for per-key colours only if some key names
  an LED, and then for every index from zero to the highest named.
- **The protocol is VIA's**: `id_custom_set_value` / `id_custom_get_value` on channel 0, value 1,
  with the LED index and colour (`PER_KEY_RGB_CHANNEL_COMMAND = [0, 1]`, `getPerKeyRGBMatrix`
  and `setPerKeyRGBMatrix` in VIA's bundle). This keyboard's own values on channel 0 therefore
  start at 2; see `enum k100_via_value` in `k100.h`.
- **A key with two LEDs gets the colour on both.** `lighting_store.c` copies it to every LED at
  the same position. The generator refuses a layout where two LEDs share a position without
  sharing a key.
- **Only keys can be painted**, because only keys are drawn. Bars, logo and ring use
  [zones](#zones).

### The brush and turning one key off

VIA's palette sends a hue and a saturation, and zero saturation is white. Each stored colour
therefore has a brightness of its own.

- The brightness comes from the brush: `Per Key` → `Brightness` beside the palette
  (`K100_VIA_PAINT_VALUE`), with `Full`, `Bright`, `Half`, `Dim` and `Off`. Every key painted
  afterwards takes it.
- A dropdown, because VIA draws a range without a number beside it.
- The brush is not stored. A brush that came back as `Off` after a power cycle would make the
  next stroke look like a broken keyboard.
- A stored brightness scales the wheel brightness: a key at `Half` stays half of whatever the
  wheel sets, and a key at zero is off at any setting.
- VIA reads only hue and saturation, so a key that is off still shows its colour in VIA's
  drawing.
- An erased region reads as zero, which would be off everywhere, so the defaults (white, full)
  are written in both places that reset the region.

### Zones

The 55 lights that are not keys have a colour and a brightness each, under `Lighting` →
`Zones`: top bar, left bar, right bar, wheel ring, logo.

- Both act at once on the whole zone. The brush belongs to the painter and does not apply here.
- Setting a colour on a zone that is off turns it on. Dimming and switching off are done with
  the brightness control.
- Zones write the same per-LED table, so they cost no extra storage. Reading one returns its
  first LED.
- `led_zones.h` is generated from the measured table: a run of indices per zone, in menu order.
  The definition numbers the controls from `K100_VIA_ZONE_FIRST`, two per zone, in the same
  order.
- The generator refuses a zone that is not one run, a light in two zones, and a light in no
  zone and not a key.
- Zones are made of lights, not of name prefixes: `ctrlwheelb` (the wheel button) starts with
  `ctrlwheel` but is a key, and the logo's three are `logoleft`, `logo` and `logoright`.

**Bar animations.** In Per Key each bar also has an animation: `Steady`, `Breathing`, `Wave` or
`Rainbow`, with `Bar animation speed` shared by all three.

- They run in the bar's own colour and brightness, so a bar that is off stays off.
- Every other effect draws the bars its own way and ignores these settings.
- An animation runs from one end of a bar to the other. The top bar's indices are out of order,
  so `bar_animations.h` has each light's place along its bar, along the bar's longer axis.
- An animation never set reads as `Steady`.

### Locks

Caps, Num and Scroll Lock light their own keys while on, in a colour and brightness set under
`Lighting` → `Locks`. Default: red at `Half`.

- Brightness zero keeps a lock off its key.
- Turning the lighting off (profile-switch key or the menu's `Off`) darkens the lock keys with
  the others. The icons keep reporting the locks. **Built, not yet watched on the keyboard.**
- `lock_leds.h` is generated with each lock's LED and place. `indicators.c` builds its list at
  those places with designated initialisers, so a reordered list follows and a removed lock
  stops the build. QMK's three names for the host's lock bits are the only part written by hand.

## Reacting to a press

Reactive, Reactive Splash, Reactive Cross and Reactive Nexus share one wave in
`effects/reactive.inc`. A press starts at its key and travels outward at a fixed speed, bright
at the front and fading behind it. An LED is lit by how far behind the front it is:

```c
static uint8_t k100_wave(uint16_t front, uint8_t away) {
    if (front < away) {
        return 0;                        // the wave has not arrived
    }
    const uint16_t behind = front - away;
    return behind > UINT8_MAX ? 0 : (uint8_t)(UINT8_MAX - behind);
}
```

- `away` is the only difference. Reactive: zero on the pressed key, out of reach elsewhere, so
  it fades in place. Splash: the real distance across the layout, so it is a ring. Nexus: the
  distance along the press's row or column. Cross lights the whole row and column at once and
  draws them back into the key.
- The front is in layout units and travels 255 of them per reaction. The far corner is 233 units
  from the near one, so a finished wave has crossed the whole keyboard.
- The front is computed once per press per frame slice, not per LED: 8 divisions instead of
  about 1500 for 190 LEDs and eight presses.
- The reaction lasts between 150 ms and 1.5 s, set by the speed control. QMK's own mapping,
  `65535 / (speed + 1)` ms, reaches 65 s at the slow end.

**Presses are matched by position.** `rgb_matrix` records one LED per hit, and four keys have
two. Both LEDs of a key share a position, and the generator refuses two keys at one position,
so the position identifies the key.

**Colour.** Reactive effects light in `Reaction Color` only, with nothing of Per Key's colours
or brightness. Lights that do not react are lit steadily in the same colour. The control sits in
the Backlight group beside `Color`, and only one of the two is visible at a time.

**What takes part:**

| Lights | Default | Control |
| --- | --- | --- |
| keys | react | |
| the four buttons above the keys (profile switch, wheel button, Windows lock, mute) | lit steadily | `Top buttons react` |
| the wheel ring | follows the wheel button | |
| bars and logo | lit steadily | `Bars and logo react`, shown for Splash, Cross and Nexus |

- `button_leds.h` is generated from the measured table. Each button has two LEDs, and a name in
  the generator's `BUTTONS` with one or three stops the build. Row 7 is not the rule: it also has
  the four single-LED media keys, which do react.
- The ring is not a key. `follower_leds.h` has one row, `{120, 8, 128}`, which makes the eight
  ring LEDs answer to the wheel button; `k100_answers_to()` applies it, and every other question
  is asked of the key an LED answers to. The ring keeps its zone colour.
- Bars and logo can only be reached by an effect that travels (`travels` in the generator's
  `ANIMATIONS`); the control follows that mark.

## The wheel gauge

Turning the wheel fills the ring around it like a gauge of the brightness. 1.5 s after the last
turn the ring goes back to the running effect. See `wheel_ring.c`.

- Painted from the indicator hook, so it shows under every effect, including Off.
- Not scaled by the brightness it shows, so it stays readable when turned down. The status icons
  are unscaled for the same reason.
- Fills smoothly: the segment the fill ends in is lit by how far into it the fill got.
- Drawn in the ring's zone colour, against `RGB_MATRIX_MAXIMUM_BRIGHTNESS`.
- **The volume roller has no gauge.** The roller sends `KC_VOLU`/`KC_VOLD`, and the host never
  tells the keyboard the volume. The mute icon stays dark for the same reason.

## Stored settings

The keyboard has a 2 KB EEPROM. VIA's dynamic keymap, the macro buffer and this keyboard's
region (`VIA_EEPROM_CUSTOM_CONFIG_SIZE`, `190 * 3 + 48` = 618 bytes) share it. The macro buffer
gets what is left: 237 bytes, from 855 without the region. The keyboard reports the macro
buffer size.

Layout of the region, from `lighting_store.c`:

| Bytes | Count | What |
| --- | --- | --- |
| 0–569 | 570 | hue, saturation, brightness per LED (190) |
| 570–578 | 9 | lock colours and brightness (3 locks) |
| 579–583 | 5 | reaction: retired byte, hue, saturation, top buttons, bars and logo |
| 584 | 1 | `Lights off after`, in minutes |
| 585–590 | 6 | effect colours (Breathing, Starlight, Raindrops) |
| 591–594 | 4 | bar animations (3) and bar speed |
| 595–617 | 23 | spare |

- Spare bytes read as zero. Settings added into the spare bytes are stored so that zero means
  the default: the effect colours and bar speed are stored as XOR against their defaults, and an
  animation of zero is `Steady`. Adding them cleared nothing.
- The retired reaction byte chose between painted and own colour. It is unread and kept so that
  nothing after it moves.
- `_Static_assert`s in `lighting_store.c` stop the build if the region is too small, or if the
  VIA value ranges overlap.

### What an update keeps

VIA marks its stored data with the build date, to the day:

```c
char *p = QMK_BUILDDATE;  // "2026-10-24-06:27:37"
magic0 = ((p[2] & 0x0F) << 4) | (p[3] & 0x0F);   // year
magic1 = ((p[5] & 0x0F) << 4) | (p[6] & 0x0F);   // month
magic2 = ((p[8] & 0x0F) << 4) | (p[9] & 0x0F);   // day
```

That resets keymap and macros on any update built on another day, and keeps them across two
same-day builds that do change the stored shape.

- `qmk/patches/0006-via-eeprom-marker-is-not-a-date.patch` lets a keyboard name the marker.
  This one names `EECONFIG_MAGIC_NUMBER` (`VIA_EEPROM_VERSION` in `config.h`), which moves when
  the stored shape or a default changes; every move is listed in `config.h`. Keyboards that name
  nothing keep the build date.
- Keymap, macros and all lighting settings therefore survive every update except one that moves
  `EECONFIG_MAGIC_NUMBER`. That update resets all of them through `eeconfig_init_kb()`.
- **The region is re-read inside the erase.** `via_init()` runs before `quantum_init()`, which is
  where QMK notices a moved magic number and erases the EEPROM. So `via_init_kb()` first reads
  the previous firmware's bytes; `eeconfig_init_kb()` runs inside the erase and puts the RAM copy
  back in step. Found by measurement: with the table at a new address, LED 1 read saturation 41
  (`0x29`, the low byte of `KC_ESC` from the old keymap).

### Growing the region

Growing `VIA_EEPROM_CUSTOM_CONFIG_SIZE` moves `EECONFIG_MAGIC_NUMBER` and clears what the user
stored. It was last grown deliberately, from `190 * 3 + 16` to `190 * 3 + 48`, to leave spare
bytes for new settings, at the cost of 32 bytes of macro buffer. Back up before such an update
and restore after it.

### Backup and restore

```sh
python3 tools/k100-backup.py --save before.json
python3 tools/k100-backup.py --restore before.json
```

| Saved | Where it is | Read with |
| --- | --- | --- |
| keymap | VIA's dynamic keymap, every layer | `id_dynamic_keymap_get_buffer` |
| macros | one packed buffer | `id_dynamic_keymap_macro_get_buffer` |
| colours | one per LED, with its brightness | the key painter's value |
| settings | locks, reaction, sleep, effect colours, bars | this keyboard's values |

- Keymap and macros are read as buffers: 42 reports instead of 576 for four layers of 8 x 18.
- A restore writes everything, reads it back and reports which of the four match.
- The keymap is written last: an interrupted restore has already put the rest back, and the file
  is still there to try again.
- A setting the definition no longer declares is left out, on save and on restore.
- A file records its matrix and layer count, and a restore refuses a file that does not match.
- Macros are fitted to the current buffer, and compared by content afterwards. QMK silently
  skips bytes past the end of its buffer, so a restore that would cut into real macro content
  refuses and writes nothing.
- `tools/k100_stored.py` has the stored layout; `k100-backup.py` and `via-per-key.py` both use
  it. A backup file has its colours under the same key as a colour dump, so `--load` reads either.

Colours alone:

```sh
python3 tools/via-per-key.py --dump colours.json
python3 tools/via-per-key.py --load colours.json
```

A per-key read returns the brightness after the hue and saturation, in a byte VIA ignores; the
dump depends on it. `--load` sends one command per distinct brightness.

Measured:

- `via-per-key.py`: dump, flash a region reshape, read back 0 of 190 colours, load, and `cmp`
  shows the keyboard matching the dump byte for byte.
- `k100-backup.py`: save, flash the reshape to `190 * 3 + 48` (which shrank the macro buffer by
  32 bytes), restore, and all four read back identical.

## Resting by itself

The lighting goes dark when nothing uses it:

- **The host is gone.** Not a setting.
- **Nobody is here** for as long as `Lights off after` says (`Never`, 1, 5, 10, 30 minutes,
  1 hour). Default `Never`, because a keyboard that goes dark unasked looks broken.

QMK has both, and neither is reachable here:

- `suspend_power_down_kb()` is called only from the loop in `protocol_pre_task()` that spins
  while the host is suspended. `NO_USB_STARTUP_CHECK` compiles that loop out, because it never
  reaches `housekeeping_task_kb()`, where the watchdog inherited from Corsair's bootloader is fed
  and where USB recovery lives.
- `RGB_MATRIX_TIMEOUT` is a compile-time constant and cannot be a setting.

`lighting_sleep.c` decides both once per main loop pass and calls
`rgb_matrix_set_suspend_state()` on a change. `RGB_MATRIX_SLEEP` in `config.h` is what makes that
call do anything. The idle side reads `last_input_activity_elapsed()`, which counts keys and both
rotaries, so turning the wheel counts as use.

Status: the idle side was watched on the keyboard with the host switched off. The lighting going
dark because the host is gone has not been watched yet.

### Host presence, read off the bus

`host_presence.c` reads the USB frame number. A present host sends a frame every millisecond,
and the controller counts them in `INFO.FRAME_NR` without an interrupt. A frame number that
stops moving covers every way a host leaves: asleep, switched off, unplugged, or a hub that
disabled the port.

- QMK's suspend state is not used, because a host can leave without it changing: a host switched
  off behind a self-powered hub keeps the port powered and the state never becomes `SUSPEND`.
- QMK registers no SOF callback, so the counter is the firmware's only view of the traffic.
- `usbGetFrameNumberX()` is plain ChibiOS HAL. The LPC546xx compat header defines the field mask
  for this controller, where it used to borrow NXP's mask for the full-speed controller (both
  `0x7ff`).
  `chibios/test/register-check.c` exercises the driver's macro.
- `docs/usb-bringup.md` has the `INFO` frame number counting under Corsair's firmware, measured
  with a debug probe.
- With the host present, VIA's Diagnostics reports about 28 frames a second; a resting lighting
  draws none, so the frame number is read and moving.

| Constant | Value | Why |
| --- | --- | --- |
| `K100_HOST_GONE_MS` | 250 ms | a bus reset lasts at least 10 ms with no frames, and must not put the lighting out; the counter wraps every 2048 ms, and the loop pass that samples it also feeds the watchdog, which resets the part after about 1.5 s without a feed |
| `K100_HOST_GRACE_MS` | 5000 ms | at power-up the lighting stays on this long before it can go dark, because lit LEDs are the only sign the firmware runs; a working image is on the bus in under a second |

The deadline is checked only when two samples read the same frame number, so a slow loop pass
(the matrix scan alone takes 4 ms) finds the counter further on and is not mistaken for silence.

### Waking the host

- `remote_wakeup.c` sends resume from the main loop when `last_input_activity_time()` moves (a
  key press or a turn of either rotary) and the host has enabled remote wakeup.
- QMK sends it only from its suspend loop, which this board compiles out.
- The configuration descriptor declares `USB_CONFIG_ATTR_REMOTEWAKEUP`; a host enables it with
  `SET_FEATURE`, recorded in `USBDriver::status`.
- The main loop keeps running, so the waking key is scanned, debounced and typed normally.
- `usbWakeupHost()` signals resume only from a suspended driver. **It depends on the controller
  reporting the suspend, which has not been observed on this board. Not yet watched waking a
  host.** If a key does not wake a sleeping host, check first whether the suspend is reported.
- The write goes through `usb_lld_devcmdstat_write()`, a read-modify-write of a register the
  interrupt handler also writes. It holds the read and write in one critical section:
  `chibios/patches/0010-devcmdstat-latched-bits.patch`.

## What the lighting costs

The lighting and the keyboard share one loop. Each pass scans the matrix, sends changes to the
host and renders a fifth of the next lighting frame, so a slower effect delays typing. The
matrix alone takes 4 ms per scan (500 us per strobe for the optical switches).

`lighting_rate.c` reports, under Diagnostics as `Lighting rate`: frames reaching the LED
drivers, main loop rate, and presses `rgb_matrix` remembers (up to eight, each kept for a
minute; reactive effects work per remembered press).

```sh
python3 tools/via-lighting.py --measure
```

Measured on the keyboard with eight presses remembered, except where marked:

| Effect | Frames | Main loop |
| --- | --- | --- |
| Solid Color | 29 fps | 239 Hz |
| Rainbow | 28 fps | 231 Hz |
| Rainbow Sweep | 28 fps | 230 Hz |
| Off | 30 fps | 239 Hz |
| Per Key | 29 fps | 232 Hz |
| Reactive | 28 fps | 229 Hz |
| Reactive Splash | 25 fps | 209 Hz |
| Breathing ¹ | 28 fps | 229 Hz |
| Starlight ¹ | 29 fps | 233 Hz |
| Raindrops ¹ | 29 fps | 233 Hz |
| Rainbow Spiral | 27 fps | 223 Hz |
| Rainbow Pinwheel | 29 fps | 228 Hz |
| Rainbow Out-In | 28 fps | 225 Hz |
| Rainbow Gradient | 28 fps | 231 Hz |
| Jellybean Raindrops | 29 fps | 231 Hz |
| Digital Rain | 28 fps | 228 Hz |
| Typing Heatmap ¹ | 28 fps | 230 Hz |
| Reactive Cross ¹ | 28 fps | 230 Hz |
| Reactive Nexus ¹ | 28 fps | 230 Hz |

¹ Measured with no press remembered. The rainbows by position, Jellybean Raindrops and Digital
Rain read no presses.

- Splash is the most expensive at about 12% of the loop: `sqrt16` per LED per remembered press.
  Frame rate and loop rate fall together, so the arithmetic is the cost, not frame pacing.
- Cross and Nexus with presses do what Splash does per LED and press, minus the square root.
- Spiral is the most expensive rainbow, about 3% of the loop: a square root and an arctangent
  per LED.
- Breathing, Starlight, Raindrops, Jellybean Raindrops and Digital Rain cost about what Per Key
  does.
- The heatmap warms lights once per press in the key handler; its frame only cools and draws.
