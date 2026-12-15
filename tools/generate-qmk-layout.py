#!/usr/bin/env python3
"""Generates the QMK keyboard definition and VIA layout for the K100.

Three sources are joined:

  * the **electrical matrix**, read from an official firmware image by `k100_firmware.py`:
    8 strobes x 18 senses, with each populated position's HID usage code or Bragi key index;
  * the **physical geometry**, dumped by `tools/extract-ckb-keymap`, which links against
    ckb-next's own keymap implementation rather than transcribing it; and
  * the **LED ordering**, from ckb-next's `keymap_bragi` array, whose index *is* the LED index.

Earlier versions of this generator invented a *logical* matrix, because the electrical one
was unknown. It is known now, so the matrix positions emitted here are the real
`(strobe, sense)` pairs and the custom matrix driver has nothing to translate.

See docs/pin-mapping.md and docs/qmk-layout.md.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from itertools import pairwise
from pathlib import Path

from k100_firmware import (
    BRAGI_NAMES, QMK_KEYCODES, SENSES, STROBES, STROBE_PIN_BASE, Firmware, Led,
)
from k100_bar_animations import Bar, BarAnimation, build_bar_animations_h, find_bars
from k100_rain_paths import Light, build_rain_columns_h, find_rain_paths
from k100_via import via_value

# QMK keycodes for the keys that have no HID usage code of their own.
#
# G1-G6 are the first six of VIA's macros, which is what the keys are for: six keys with
# nothing printed on them but a number, beside an application that records macros and stores
# them on the keyboard. They sent F13-F18 before, the conventional stand-in for a macro key,
# which only stood in -- nothing was listening, and the keyboard had no way to say what G3
# should do. `MC_0` is the macro VIA calls M0, so G1 is its first row and G6 its sixth. A
# macro that has not been recorded is empty, and an empty one does nothing when the key is
# pressed.
#
# `lock` is the Windows lock key the manual names, between the iCUE wheel and the macro keys,
# and GU_TOGG is QMK's own version of it: it suppresses the GUI keys, which is what the key is
# for and what the Win Lock icon above the keys reports. `profswitch` cycles the profiles the
# stock firmware stores on the keyboard, which this one has no equivalent of; it turns the
# lighting off and on instead, which is the nearest thing the keyboard has to a profile and
# sits beside the wheel that sets the brightness.
#
# `ctrlwheelb` is the button in the middle of the iCUE wheel. It used to carry
# KC_MUTE, which is what the mute key beside it already does -- two keys for one
# thing, and nothing for the wheel. It now steps the lighting effect; see
# qmk/keyboards/corsair/k100/lighting_keys.c.
NON_HID_KEYCODES = {
    "g1": "MC_0", "g2": "MC_1", "g3": "MC_2",
    "g4": "MC_3", "g5": "MC_4", "g6": "MC_5",
    "fn": "MO(1)",
    "profswitch": "K100_LIGHTS_TOGGLE", "lock": "GU_TOGG",
    "mute": "KC_MUTE", "ctrlwheelb": "K100_RGB_EFFECT",
    "stop": "KC_MSTP", "prev": "KC_MPRV", "play": "KC_MPLY", "next": "KC_MNXT",
    "volup": "KC_VOLU", "voldn": "KC_VOLD", "ctrlwheelcw": "RM_VALU", "ctrlwheelccw": "RM_VALD",
}

# How VIA names this keyboard's own keycodes.
#
# VIA knows every standard QMK keycode and none of these, so without an entry here the key
# reads as a bare `0x7e00` in the app and cannot be picked from the list at all -- it has to be
# typed as a hex code into `Any`.
#
# Keyed by the C name rather than ordered, because the order VIA needs is k100.h's: its
# `customKeycodes` array is positional, entry 0 being the first `QK_KB` keycode. Taking the
# order from the header instead of from here is what stops the two drifting apart, and a
# drifted order is silent -- the app would simply label the wrong keycode.
CUSTOM_KEYCODE_LABELS = {
    "K100_RGB_EFFECT": {
        "name": "LED Effect",
        "title": "Steps the lighting through the effects this firmware has",
        "shortName": "Effect",
    },
    "K100_LIGHTS_TOGGLE": {
        "name": "Lights",
        "title": "Turns the key lighting off and on. The status icons stay lit.",
        "shortName": "Light",
    },
    "K100_MATRIX_TEST": {
        "name": "Matrix Test",
        "title": "Lets the key tester read the switches until a minute passes with no key "
                 "pressed. Any program on the computer can read them while it is open.",
        "shortName": "Matrix",
    },
}

@dataclass(frozen=True)
class Click:
    """The key pressing a rotary control clicks, and how many key units wide VIA draws it."""

    name: str
    width: float


@dataclass(frozen=True)
class Encoder:
    """A rotary control: the pins QMK reads it on, the geometry's names for its two turns, the
    matrix positions each turn is put on, how many key units wide VIA draws each turn, and the
    key pressing it clicks, if any."""

    label: str
    pin_a: str
    pin_b: str
    counterclockwise: str
    clockwise: str
    counterclockwise_at: tuple[int, int]
    clockwise_at: tuple[int, int]
    turn_width: float
    click: Click | None


# The two rotary controls. Neither rotation is matrix-scanned, so they are encoders; the
# wheel's *button* is in the matrix.
#
# The pins come from the stock firmware's INPUTMUX configuration, which attaches exactly four
# pins to pin interrupts -- P1_28 to P1_31, all outside the matrix, which is what two
# quadrature encoders need. The pairing below groups them adjacently, which is how the
# firmware's own index-to-channel table groups them, and turning them confirmed it: the first
# pair is the iCUE wheel and the second the volume roller.
#
# The roller's pins are named B first. Rolled away from the user, the direction that raises
# the volume, it reports anticlockwise on P1_30/P1_31 -- measured -- and QMK's
# ENCODER_DIRECTION_FLIP would turn the wheel round with it. Swapped, clockwise means away
# from the user on both.
#
# Each turn is a key, on a matrix position the stock firmware's table leaves empty, and a turn
# taps it; see encoder_keys.c. VIA shows an encoder as a knob whose turns can only be typed in
# as keycodes, and a key gets its keycode picker.
#
# The widths fit the default keycode's label in VIA's font: "RM Bright +" needs 1.5 units,
# "Effect" one.
ENCODERS = [
    Encoder("iCUE dial", pin_a="P1_28", pin_b="P1_29",
            counterclockwise="ctrlwheelccw", clockwise="ctrlwheelcw",
            counterclockwise_at=(7, 6), clockwise_at=(7, 7), turn_width=1.5,
            click=Click("ctrlwheelb", width=1.0)),
    Encoder("volume roller", pin_a="P1_31", pin_b="P1_30",
            counterclockwise="voldn", clockwise="volup",
            counterclockwise_at=(7, 5), clockwise_at=(7, 4), turn_width=1.5, click=None),
]

# Keys the Fn layer does not pass through, by the name the geometry knows them by.
#
# Names rather than matrix positions, because a pair of numbers says nothing about which key
# it is and the generator already knows where each name sits. A name no key has stops the
# build; see build_keymap_c().
#
# **Fn+Esc has to reach QK_BOOT.** QMK does not speak Bragi, so once this firmware runs there
# is no vendor interface left to flash the keyboard through -- the keymap is one of the three
# ways back to Corsair's bootloader, and the only one a user can reach deliberately while the
# keyboard is working. See qmk/keyboards/corsair/k100/bootloader.c.
#
# **Fn+Backspace** clears the settings QMK keeps in the part's EEPROM. Those outlive a
# reflash, which is the point of keeping them and also means a changed default here reaches a
# keyboard that has never had settings written, and no other.
#
# **Fn+N** turns NKRO off and on. This firmware reports all keys at once, which is what the
# keyboard is for, and a host that cannot read that reads nothing at all -- a BIOS or a boot
# menu, where there is no application to fix it with and the keyboard is the only way in.
#
# **Fn+Left and Fn+Right** set the effect speed, which is the one lighting value with no
# control of its own on the keyboard: the wheel sets the brightness, the button beside it steps
# the effect, and the key beside that turns the lighting off.
#
# **Fn+3 and Fn+4** switch the third and fourth layer on and off, which nothing else reaches.
# The number is the layer's, counted from one. Both keys pass through those layers, so the same
# keys switch them off again. Fn stays MO(1) rather than QMK's tri-layer lower key: with the
# third layer switched on, holding that key would read as both tri-layer keys held and switch
# the fourth on too.
#
# **Fn+M** opens VIA's matrix test, which QMK keeps shut unless it is opened at the keyboard;
# see matrix_test.c. The key it sits on turns red while the test is open.
FN_OVERRIDES = {
    "esc": "QK_BOOT",
    "bspace": "EE_CLR",
    "n": "NK_TOGG",
    "left": "RM_SPDD",
    "right": "RM_SPDU",
    "3": "TG(2)",
    "4": "TG(3)",
    "m": "K100_MATRIX_TEST",
}

# The RGB effects this firmware is built with, in the order QMK numbers them.
#
# The order is not ours to pick. QMK numbers the effects it compiles in the order its own
# rgb_matrix_effects.inc includes them, starting at 1, and that number is what VIA's menu
# sends. Checked against the built firmware rather than assumed.
#
# Effects that read a position were left out while the LED positions were not known to agree
# with the LEDs they are attached to. Every slot is measured now, so one that sweeps across
# the keyboard is built.
#
# What each one responds to decides which controls VIA offers alongside it. `colour` is
# whether the effect reads the stored hue and saturation at all, and only the effect that
# *is* a colour does: QMK's own rainbows keep the saturation they are handed, which made a
# keyboard set to white paint white rainbows, so this keyboard has rainbows of its own that
# paint their hues fully saturated. One colour that reached across three effects was the
# fault; see rgb_matrix_kb.inc.
#
# `custom` marks the keyboard's own, in rgb_matrix_kb.inc, which QMK numbers after every
# built-in and enables through rules.mk rather than through keyboard.json -- so each is
# keyed by the name its own kind is known by: a built-in by the lowercase name
# keyboard.json takes, ours by the C name the effect is declared with. Only the plain
# colour is a built-in here, which is why everything after it carries that mark.
#
# `always_built` marks a built-in QMK compiles whatever keyboard.json says. The plain colour
# is one, and keyboard.json may not list it: QMK rejects the whole file if it does.
#
# `speed` is what the one speed slider means to each. For the rainbows it is how fast the
# hues move; for the reactive pair it is how long a press takes to fade and how fast a
# splash crosses the keyboard, which is one length in effects/reactive.inc; for the heatmap
# it is how long a key takes to cool, in effects/heatmap.inc.
#
# `own_colour` is the hue and saturation an effect starts with when it has a colour of its
# own: one stored for it alone, shown in VIA beside it and read by nothing else, because an
# effect that took Solid Color's colour or Per Key's would be two effects on one control. The
# firmware stores them in the order they are listed here; see build_effect_colours_h().
#
# `reacts` is whether the effect lights a key because it was pressed, which is what decides
# whether the controls for the reaction's own colour are worth showing. `travels` is whether
# it moves across the keyboard while doing so, which is the only way a light that is not a key
# -- a bar, the logo -- can be part of it at all.
ANIMATIONS = {
    "solid_color": {"label": "Solid Color", "colour": True, "speed": False, "reacts": False,
                    "travels": False, "always_built": True},
    "K100_RAINBOW": {"label": "Rainbow", "colour": False, "speed": True, "reacts": False,
                     "travels": False, "custom": True},
    "K100_RAINBOW_SWEEP": {"label": "Rainbow Sweep", "colour": False, "speed": True,
                           "reacts": False, "travels": False, "custom": True},
    "K100_LIGHTS_OFF": {"label": "Off", "colour": False, "speed": False, "reacts": False,
                        "travels": False, "custom": True},
    "K100_PER_KEY": {"label": "Per Key", "colour": False, "speed": False, "reacts": False,
                     "travels": False, "custom": True},
    "K100_REACTIVE": {"label": "Reactive", "colour": False, "speed": True, "reacts": True,
                      "travels": False, "custom": True},
    "K100_REACTIVE_SPLASH": {"label": "Reactive Splash", "colour": False, "speed": True,
                             "reacts": True, "travels": True, "custom": True},
    "K100_BREATHING": {"label": "Breathing", "colour": False, "speed": True, "reacts": False,
                       "travels": False, "custom": True, "own_colour": (160, 255)},
    "K100_STARLIGHT": {"label": "Starlight", "colour": False, "speed": True, "reacts": False,
                       "travels": False, "custom": True, "own_colour": (32, 255)},
    "K100_RAINDROPS": {"label": "Raindrops", "colour": False, "speed": True, "reacts": False,
                       "travels": False, "custom": True, "own_colour": (124, 255)},
    "K100_SPIRAL": {"label": "Rainbow Spiral", "colour": False, "speed": True, "reacts": False,
                    "travels": False, "custom": True},
    "K100_PINWHEEL": {"label": "Rainbow Pinwheel", "colour": False, "speed": True,
                      "reacts": False, "travels": False, "custom": True},
    "K100_OUT_IN": {"label": "Rainbow Out-In", "colour": False, "speed": True, "reacts": False,
                    "travels": False, "custom": True},
    "K100_GRADIENT": {"label": "Rainbow Gradient", "colour": False, "speed": False,
                      "reacts": False, "travels": False, "custom": True},
    "K100_JELLYBEAN_RAINDROPS": {"label": "Jellybean Raindrops", "colour": False, "speed": True,
                                 "reacts": False, "travels": False, "custom": True},
    "K100_DIGITAL_RAIN": {"label": "Digital Rain", "colour": False, "speed": True,
                          "reacts": False, "travels": False, "custom": True},
    "K100_TYPING_HEATMAP": {"label": "Typing Heatmap", "colour": False, "speed": True,
                            "reacts": False, "travels": False, "custom": True},
    "K100_REACTIVE_CROSS": {"label": "Reactive Cross", "colour": False, "speed": True,
                            "reacts": True, "travels": True, "custom": True},
    "K100_REACTIVE_NEXUS": {"label": "Reactive Nexus", "colour": False, "speed": True,
                            "reacts": True, "travels": True, "custom": True},
}

# QMK's channel for the RGB matrix and the prefix VIA's own menu gives its four values,
# from `enum via_channel_id` and `enum via_qmk_rgb_matrix_value`. The names are VIA's to
# recognise; the numbers are what reaches the firmware.
# This keyboard's own channel -- `id_custom_channel`, the one VIA leaves to keyboards -- and
# the prefix the application knows its values by. The numbers on it are read from the
# keyboard's own header; see via_value().
K100_CHANNEL = 0
K100_VALUE = "id_k100_"

RGB_MATRIX_CHANNEL = 3
RGB_MATRIX_VALUE = "id_qmk_rgb_matrix_"
EFFECT_VALUE = f"{RGB_MATRIX_VALUE}effect"

LED_FLAG_NONE = 0x00
LED_FLAG_UNDERGLOW = 0x02
LED_FLAG_KEYLIGHT = 0x04

# What an entry carries when nothing places it. Its flags keep every effect
# away, so the coordinates are not wrong -- nothing reads them.
UNPLACED_POSITION = (0, 0)

# What each of the firmware's 190 LED slots lights.
#
# Measured, one slot at a time, with the LED probe in VIA's Diagnostics menu: each index was
# lit on its own and what came up was written down. Nothing here is derived, and nothing in
# this project could have derived it -- the order is Corsair's wiring and agrees with neither
# the key matrix nor the way the keys are laid out. Three derivations were tried before this
# was measured and all three were wrong.
#
# `None` is a slot with nothing fitted, which still takes its number: 14 is the space between
# F12 and Print. A name twice over is a light with two LEDs, which the three buttons along the
# top and the wheel's centre have.
#
# Worth knowing before changing any of it:
#
#   * The keys fill 0 to 119 in six rows of 22, each row starting with a macro key, crossing
#     the main block and then taking that row's share of the navigation and number pads.
#   * The media keys sit in the top row, where they are printed, rather than with the other
#     keys of their strobe.
#   * The number pad's 1, 2, 3 and its enter key come before its 4, 5, 6, all in the row that
#     carries A to Ä.
#   * The top bar is not in order: its twelfth to fifteenth segments are at 150, 149, 152 and
#     151, in that sequence, between its eleventh at 141 and its sixteenth at 142.
#   * 173 to 178 are the six single-colour status icons. They are left unplaced on purpose --
#     indicators.c drives them by index, and no effect should reach them.
#
# All three bars were walked segment by segment, which is why the top bar's order is in here
# with four of its segments out of sequence -- nobody writes 150, 149, 152, 151 down from a
# range. The side bars came out in plain ascending runs, 157 to 167 and 179 to 189, and that
# is the order they light in, not a range somebody assumed. The ring was walked too, and
# agrees with ckb-next, which names its segments by angle: 22.5 degrees through 337.5,
# clockwise from the top.
#
# Which end each run starts at was measured too, and asked for rather than assumed: the side
# bars were written down from top to bottom and the top bar from left to right. So 157 and 179
# are the topmost segments of their bars and 131 is the leftmost of the top one, which is also
# where ckb-next puts leftbar1, rightbar1 and topbar1. Nothing in the lighting is inferred any
# more.
LED_SLOTS = (
    "g1", "esc", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    None, "prtscn", "scroll", "pause", "stop", "prev", "play", "next",

    "g2", "grave", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "minus", "equal",
    "bspace", "ins", "home", "pgup", "numlock", "numslash", "numstar", "numminus",

    "g3", "tab", "q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "lbrace", "rbrace",
    None, "del", "end", "pgdn", "num7", "num8", "num9", "numplus",

    "g4", "caps", "a", "s", "d", "f", "g", "h", "j", "k", "l", "colon", "quote", "hash",
    "enter", "num1", "num2", "num3", "numenter", "num4", "num5", "num6",

    "g5", "lshift", "bslash_iso", "z", "x", "c", "v", "b", "n", "m", "comma", "dot", "slash",
    None, "rshift", "up", "left", "down", "right", "num0", "numdot",

    "g6", "lctrl", "lwin", "lalt", None, "space", None, "ralt", "fn", "rmenu", "rctrl",

    # The wheel: eight around its rim, clockwise from the top, then two in its centre, which
    # are the button's own light.
    "ctrlwheel1", "ctrlwheel2", "ctrlwheel3", "ctrlwheel4",
    "ctrlwheel5", "ctrlwheel6", "ctrlwheel7", "ctrlwheel8",
    "ctrlwheelb", "ctrlwheelb",

    None,

    # The top bar, left to right, with the four out of sequence in the middle.
    "topbar1", "topbar2", "topbar3", "topbar4", "topbar5", "topbar6", "topbar7", "topbar8",
    "topbar9", "topbar10", "topbar11",
    "topbar16", "topbar17", "topbar18", "topbar19", "topbar20", "topbar21", "topbar22",
    "topbar13", "topbar12", "topbar15", "topbar14",

    # The two buttons beside the wheel, two LEDs each.
    "profswitch", "profswitch", "lock", "lock",

    "leftbar1", "leftbar2", "leftbar3", "leftbar4", "leftbar5", "leftbar6",
    "leftbar7", "leftbar8", "leftbar9", "leftbar10", "leftbar11",

    "mute", "mute",

    "logoleft", "logo", "logoright",

    # The status icons, driven by index from indicators.c.
    None, None, None, None, None, None,

    "rightbar1", "rightbar2", "rightbar3", "rightbar4", "rightbar5", "rightbar6",
    "rightbar7", "rightbar8", "rightbar9", "rightbar10", "rightbar11",
)

QMK_MAX_X, QMK_MAX_Y = 224, 64

# This firmware's version, declared once and nowhere else.
#
# Three readers want it and all three have to agree, so all three are fed from here. QMK builds
# it into the USB descriptor as `DEVICE_VER`, which is the only thing that tells this firmware
# apart from Corsair's. The keyboard's config.h hands the same macro to VIA as its firmware
# version. And `tools/k100_usb.py` reads it back out of the generated keyboard.json, both to
# recognise that number on the bus and for `tools/pack-firmware.py` to put in the container
# header, which is what Corsair's bootloader reads.
#
# Changing this means adding the number it replaces to `EARLIER` in `tools/k100_usb.py`, because
# nothing else records what has shipped and a keyboard still running it has to stay recognised.
#
# QMK encodes it as BCD: 1.0.1 becomes 0x0101, which is what the host reads and VIA displays.
# Corsair's container has no field for the leading number at all -- see tools/k100_container.py --
# so it carries the minor and the patch and says so, rather than printing a major it never held.
FIRMWARE_VERSION = "1.2.0"

# One key unit in ckb-next's 16ths-of-an-inch grid.
UNIT = 12

# Past the bottom of the board, so that slots with no position sort after everything that has
# one rather than among the keys at the top edge.
UNREADABLE = 1 << 20

# The one key ckb-next cannot describe. An ISO enter is two rectangles, 1.5 units wide in the
# row above and 1.25 in the row below, where the key beside it tucks under the overhang --
# measured, not assumed: `hash` ends 0.25 units past where the enter's box begins. ckb-next
# stores the box around the pair, which is why the application drew a plain tall block.
#
# KLE says it with a second rectangle. `indent` moves the key's own rectangle right to where
# the narrow part starts, and `x2` reaches back out for the wide one. Keyed by ckb-next's
# name, and only the VIA definition carries it: QMK's layout has no second rectangle, and
# nothing in the firmware looks at a key's shape.
L_SHAPED = {
    "enter": {"indent": 0.25, "props": {"w": 1.25, "w2": 1.5, "h2": 1, "x2": -0.25}},
}


@dataclass
class Key:
    """A physical key, from ckb-next's geometry."""

    name: str
    label: str
    x: int
    y: int
    width: int
    height: int
    has_led: bool
    has_scan: bool
    led: int | None = None
    matrix: tuple[int, int] | None = field(default=None)

    # ckb-next positions a key by its **centre**, which is what `x` and `y` are
    # here. QMK's layout and KLE both position one by its top left corner, so
    # the two have to be told apart: `cx`/`cy` for where the LED sits, and
    # `left`/`top` for where the key starts.
    #
    # Read off the map rather than assumed: adjacent keys differ by half of
    # both widths, not by the left one's. `lctrl` at 25 is 16 wide and `lwin`
    # at 39 is 12, and 39 - 25 is 14, which is (16 + 12) / 2.

    @property
    def cx(self) -> float:
        return float(self.x)

    @property
    def cy(self) -> float:
        return float(self.y)

    @property
    def left(self) -> float:
        return self.x - self.width / 2

    @property
    def top(self) -> float:
        return self.y - self.height / 2


def one_line(label: str) -> str:
    """Collapses a caption onto one line.

    ckb-next spells two-legend keys across two lines, as "Print Screen\nSysRq".
    QMK's keyboard.json schema requires labels to match ^[^\n]*$ and discards
    the whole file otherwise, reporting it as a keyboard with no layouts at all.
    """
    return " ".join(label.split())


def read_geometry(path: Path) -> dict[str, Key]:
    raw = json.loads(path.read_text())
    return {
        k["name"]: Key(k["name"], one_line(k["label"]), k["x"], k["y"],
                       k["width"], k["height"], k["has_led"], k["has_scan"])
        for k in raw["keys"]
    }


def read_led_indices(keymap_c: Path) -> dict[str, int]:
    """The array index into ckb-next's `keymap_bragi` is the Bragi LED index."""
    source = keymap_c.read_text()
    start = source.index("const key keymap_bragi[")
    body = source[source.index("{", start) + 1: source.index("\n};", start)]

    entry = re.compile(r'\{\s*(?:"([^"]*)"|0)\s*,\s*(-?\w+)\s*,\s*([A-Za-z0-9_|\s]+?)\s*\}')
    return {m.group(1): index for index, m in enumerate(entry.finditer(body)) if m.group(1)}


def join_matrix(keys: dict[str, Key], firmware: Firmware, layout: str) -> list[Key]:
    """Attaches each firmware matrix position to the physical key that sits there.

    A position with a HID usage code is matched by inverting the geometry's keycode mapping;
    one without is named directly by its Bragi key index.
    """
    by_keycode: dict[str, list[str]] = {}
    for name in keys:
        code = QMK_KEYCODES_BY_NAME.get(name)
        if code:
            by_keycode.setdefault(code, []).append(name)

    placed = []
    for position in firmware.positions(layout):
        if position.hid:
            keycode = QMK_KEYCODES.get(position.hid)
            if keycode is None:
                raise SystemExit(f"no QMK keycode for HID {position.hid:#04x} at "
                                 f"{position.strobe_pin}/{position.sense_pin}")
            candidates = by_keycode.get(keycode, [])
            if len(candidates) != 1:
                raise SystemExit(
                    f"{keycode} at {position.strobe_pin}/{position.sense_pin} matches "
                    f"{len(candidates)} geometry keys ({', '.join(candidates) or 'none'}); "
                    "the join is ambiguous"
                )
            name = candidates[0]
        else:
            name = BRAGI_NAMES.get(position.bragi)
            if name is None:
                raise SystemExit(f"unknown Bragi key id {position.bragi} at "
                                 f"{position.strobe_pin}/{position.sense_pin}")

        key = keys.get(name)
        if key is None:
            raise SystemExit(f"matrix names {name!r}, absent from the geometry")
        if key.matrix is not None:
            raise SystemExit(f"{name!r} appears at two matrix positions")

        key.matrix = (position.strobe, position.sense)
        placed.append(key)
    return placed


def attach_turn_keys(keys: dict[str, Key], placed: list[Key]) -> list[Key]:
    """Puts each control's turn keys on the matrix positions it names, which no switch may
    already hold, and returns the matrix keys with them in matrix order -- the order the
    layout lists its keys in, which is the order keymap.c's LAYOUT arguments are taken in."""
    taken = {key.matrix for key in placed}
    attached = list(placed)
    for e in ENCODERS:
        for name, position in ((e.counterclockwise, e.counterclockwise_at),
                               (e.clockwise, e.clockwise_at)):
            row, col = position
            if not (0 <= row < STROBES and 0 <= col < SENSES):
                raise SystemExit(f"{name} is put at {row},{col}, outside the matrix")
            if position in taken:
                raise SystemExit(f"{name} is put at {row},{col}, which a switch already holds")
            taken.add(position)
            keys[name].matrix = position
            attached.append(keys[name])
    return sorted(attached, key=lambda key: key.matrix)


def build_switches_h(switches: list[Key]) -> str:
    """Where a switch sits, row by row, as the bits matrix.c lets through."""
    rows = [0] * STROBES
    for key in switches:
        row, col = key.matrix
        rows[row] |= 1 << col
    width = (SENSES + 3) // 4
    masks = "\n".join(f"    0x{mask:0{width}x},  // P1_{STROBE_PIN_BASE + row}"
                      for row, mask in enumerate(rows))

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The positions that hold a switch, from the stock firmware's matrix table. A position without
// one reads whatever its sense line floats to, and several read as permanently pressed.

#pragma once

#include "matrix.h"

static const matrix_row_t k100_switch_rows[MATRIX_ROWS] = {{
{masks}
}};
"""


def build_encoder_keys_h() -> str:
    """The key each turn of each control taps, as encoder_keys.c reads them."""
    def at(position: tuple[int, int]) -> str:
        row, col = position
        return f"{{.row = {row}, .col = {col}}}"

    entries = "\n".join(
        f"    [{index}] = {{.clockwise = {at(e.clockwise_at)}, "
        f".counterclockwise = {at(e.counterclockwise_at)}}},  // {e.label}"
        for index, e in enumerate(ENCODERS))

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The key each turn of each rotary control taps, on a matrix position no switch uses, so that
// the keymap maps it like any other key. See ENCODERS in the generator.

#pragma once

#include "encoder.h"
#include "keyboard.h"

typedef struct {{
    keypos_t clockwise;
    keypos_t counterclockwise;
}} k100_encoder_keys_t;

static const k100_encoder_keys_t k100_encoder_keys[NUM_ENCODERS] = {{
{entries}
}};
"""


def keycode_for(key: Key) -> str:
    if key.name in NON_HID_KEYCODES:
        return NON_HID_KEYCODES[key.name]
    code = QMK_KEYCODES_BY_NAME.get(key.name)
    if code is None:
        raise SystemExit(f"no QMK keycode for {key.name!r}")
    return code


@dataclass(frozen=True)
class QmkScale:
    """Maps ckb-next's grid onto QMK's rgb_matrix space, preserving the bounding box."""

    min_x: float
    min_y: float
    span_x: float
    span_y: float

    @classmethod
    def of(cls, keys: list[Key]) -> QmkScale:
        lit = [k for k in keys if k.has_led]
        min_x, max_x = min(k.cx for k in lit), max(k.cx for k in lit)
        min_y, max_y = min(k.cy for k in lit), max(k.cy for k in lit)
        return cls(min_x=min_x, min_y=min_y, span_x=max_x - min_x, span_y=max_y - min_y)

    def position(self, key: Key) -> tuple[int, int]:
        return (round((key.cx - self.min_x) / self.span_x * QMK_MAX_X),
                round((key.cy - self.min_y) / self.span_y * QMK_MAX_Y))

    @property
    def key_size(self) -> tuple[int, int]:
        """One key unit across and down, in QMK's units, which are not square on this board."""
        return (round(UNIT / self.span_x * QMK_MAX_X), round(UNIT / self.span_y * QMK_MAX_Y))


@dataclass(frozen=True)
class Slot:
    """One LED the firmware has: what drives it, and what the measurement found behind it."""

    led: Led
    key: "Key | None"

    @property
    def index(self) -> int:
        return self.led.index

    @property
    def label(self) -> str:
        """What the probe calls it. An empty slot and a status icon are not the same thing:
        the icons have one channel instead of three, which the firmware's own table says."""
        if self.key:
            return self.key.name
        return "empty" if self.led.is_rgb else "status icon"


def led_order(lit: list[Key], leds: list[Led]) -> list[Slot]:
    """What each LED index belongs to, out of the measured table.

    One place, because two things need it and they must agree: the table QMK is built with,
    and the list the LED probe offers in VIA. A probe that offered a different order from the
    one under test would prove nothing at all.

    Everything here is a lookup. What is worth having is the three ways it refuses: a name the
    geometry does not know, a key with no slot at all, and a slot count that is not the
    firmware's. Each of those used to be a silent shift of every LED after it.
    """
    if len(LED_SLOTS) != len(leds):
        raise SystemExit(f"the LED table has {len(LED_SLOTS)} slots and the firmware's map "
                         f"has {len(leds)}")

    by_name = {key.name: key for key in lit}
    named = {name for name in LED_SLOTS if name}

    unknown = sorted(named - set(by_name))
    if unknown:
        raise SystemExit(f"the geometry has no {', '.join(unknown)}, which the LED table names")

    dark = sorted({key.name for key in lit if key.matrix} - named)
    if dark:
        raise SystemExit(f"keys the LED table gives no slot: {', '.join(dark)}")

    return [Slot(led, by_name[name] if name else None)
            for led, name in zip(leds, LED_SLOTS)]


def rgb_layout(slots: list[Slot], to_qmk) -> list[dict]:
    """The lighting table: one entry per LED the firmware has, in the firmware's order.

    Every index comes from LED_SLOTS, which was measured on the keyboard. The table is as long
    as the firmware's own LED map, because QMK addresses nothing past its end and the keyboard
    lights some things ckb-next's geometry never places. Stopping at what has coordinates
    instead would make the length a number someone chose, and a chosen length drifts.

    A slot with a key behind it carries that key's matrix position and a keylight flag, so
    per-key effects and the reactive ones find it. A slot with a light carries the underglow
    flag. A slot with nothing carries no flags at all: no effect writes it, so the position it
    is given is never read.

    Two rules here are checks rather than corrections, and both guard something the firmware
    reads this table to find out.

    The single-colour rule is the first. is31fl3743b_leds.c is indexed
    by the firmware's LED index, and six of those LEDs have one channel instead of three --
    the status icons, which are on or off and mean whatever the keyboard is reporting, so
    colouring one is meaningless. The measurement already leaves exactly those six unplaced,
    and if it ever stopped doing so the two would have to be reconciled by hand rather than by
    quietly clearing a flag here.
    """
    coloured = [slot for slot in slots if slot.key and not slot.led.is_rgb]
    if coloured:
        raise SystemExit("single-channel LEDs the measured table places: " + ", ".join(
            f"{slot.index} ({slot.key.name})" for slot in coloured))

    def entry(key: Key) -> dict:
        x, y = to_qmk(key)
        if key.matrix:
            return {"matrix": list(key.matrix), "x": x, "y": y, "flags": LED_FLAG_KEYLIGHT}
        return {"x": x, "y": y, "flags": LED_FLAG_UNDERGLOW}

    unplaced_x, unplaced_y = UNPLACED_POSITION
    table = [entry(slot.key) if slot.key else
             {"x": unplaced_x, "y": unplaced_y, "flags": LED_FLAG_NONE}
             for slot in slots]

    # Two key LEDs at one position have to be two lights under one key, because that is how
    # the firmware finds them: VIA's key painter writes one index and lighting_store.c gives
    # the colour to every other LED at the same place. Two different keys landing on one
    # position would quietly take each other's colour, which is what this refuses.
    together: dict[tuple[int, int], list[int]] = {}
    for index, slot in enumerate(table):
        if slot["flags"] == LED_FLAG_KEYLIGHT:
            together.setdefault((slot["x"], slot["y"]), []).append(index)

    confused = {at: shared for at, shared in together.items()
                if len({tuple(table[i]["matrix"]) for i in shared}) > 1}
    if confused:
        raise SystemExit("LEDs of different keys share a position: " + "; ".join(
            f"{at} has {', '.join(str(i) for i in shared)}"
            for at, shared in sorted(confused.items())))

    return table


def build_keyboard_json(placed: list[Key], slots: list[Slot], qmk_scale: QmkScale) -> dict:

    layout = [
        {
            "matrix": list(key.matrix),
            "x": round(key.left / UNIT, 2),
            "y": round(key.top / UNIT, 2),
            "w": round(key.width / UNIT, 2),
            "h": round(key.height / UNIT, 2),
            "label": key.label,
        }
        for key in placed
    ]

    return {
        "manufacturer": "Corsair",
        "keyboard_name": "K100 RGB (OPX, ISO DE)",
        "maintainer": "k100-qmk",
        "processor": "LPC54605",
        "bootloader": "custom",
        "matrix_size": {"rows": STROBES, "cols": SENSES},
        # custom_lite: matrix.c supplies matrix_init_custom() and
        # matrix_scan_custom() and QMK keeps debounce and the rest. The schema
        # sets additionalProperties false here, so the note goes at top level --
        # a stray key in this object makes QMK discard the whole file.
        "matrix_pins": {"custom_lite": True},
        "_comment_matrix_pins": (
            f"Strobes are P1_{STROBE_PIN_BASE}..P1_{STROBE_PIN_BASE + STROBES - 1}, "
            f"push-pull outputs driven low to assert; senses are P1_0..P1_{SENSES - 1}, "
            "inputs with pull-ups. Rows are strobes, columns are senses. Driven by "
            "matrix_scan_custom() in matrix.c; see docs/pin-mapping.md."
        ),
        "features": {
            "bootmagic": False, "command": False, "console": False,
            "encoder": True,
            "extrakey": True, "mousekey": True, "nkro": True, "rgb_matrix": True,
            "via": True,
        },
        "usb": {"vid": "0x1B1C", "pid": "0x1B7C", "device_version": FIRMWARE_VERSION},
        "rgb_matrix": {
            "driver": "is31fl3743b",
            # QMK's own effects that this firmware compiles beyond the one it
            # always does. An animation a definition offers and nothing drives
            # is a claim rather than a feature. The keyboard's own are not
            # named here -- QMK takes those through rules.mk and the schema
            # knows only its own -- so this is ANIMATIONS without them and
            # without what QMK always builds; see there for what each is for,
            # and rgb_matrix_kb.inc for its own.
            "animations": {name: True for name, animation in ANIMATIONS.items()
                           if not animation.get("custom")
                           and not animation.get("always_built")},
            # White, full brightness. A stored default survives a reflash, so
            # changing this means moving EECONFIG_MAGIC_NUMBER too; that note
            # lives in the keyboard's config.h, beside the number.
            "default": {"animation": "solid_color", "hue": 0, "sat": 0, "val": 255},
            "layout": rgb_layout(slots, qmk_scale.position),
        },
        "encoder": {
            "rotary": [{"pin_a": e.pin_a, "pin_b": e.pin_b} for e in ENCODERS],
        },
        "layouts": {"LAYOUT_k100_iso_de": {"layout": layout}},
    }


# The lights that are not keys, grouped as a person sees them, and in the order the menu
# offers them. Each is a family of names out of LED_SLOTS -- the generator works out which
# indices that is, so the only thing written here is which families there are and what to
# call them.
#
# They exist because VIA's key painter cannot reach them: it paints keys, and these have no
# key to click on. A colour control each is the whole of the answer.
ZONES = [
    ("Top bar", "topbar"),
    ("Left bar", "leftbar"),
    ("Right bar", "rightbar"),
    ("Wheel ring", "ctrlwheel"),
    ("Logo", "logo"),
]


# The four buttons that sit above the keys, by their names in ckb-next's geometry.
#
# Keys, so the painter reaches them and each stores a colour like any other. What they are not
# is *typing* keys: they switch a profile, step the lighting, lock the GUI keys and mute the
# host, and they sit on their own strip above the function row where a keyboard usually puts
# its indicators. Which is why an effect that reacts to typing leaving them alone is what
# somebody wants from them, and why that is a setting rather than a rule.
#
# Two LEDs each, which is why the keyboard draws them as round buttons rather than as keys,
# and which is the measured fact this list is checked against rather than a property of the
# list. The media keys share their matrix row and are not in it: they are single-LED keys in
# the function row, where typing reaches them.
BUTTONS = [
    ("Profile switch", "profswitch"),
    ("iCUE wheel", "ctrlwheelb"),
    ("Windows lock", "lock"),
    ("Mute", "mute"),
]


# Lights that are not keys but belong to one, so that they light with it.
#
# The ring around the iCUE wheel is the only one. Eight lights in a circle around the button
# in the middle of it, close enough that the measured layout puts every one within two units
# of that button -- they are not near it, they are part of it.
#
# ckb-next names them separately and the zone list above deliberately keeps them apart,
# because a zone is one thing with one colour and the button is a key somebody presses. For a
# *reaction* that separation is wrong: a wheel whose middle lights up while the circle around
# it stays at full brightness is a wheel that is not reacting, which is what somebody looking
# at it sees. So the ring takes its presses from the button, and reacts exactly when it does.
#
# Being a follower does not take a light out of its zone. The colour is still the zone's to
# set and this is only about which press the light answers to.
FOLLOWERS = [
    ("Wheel ring", "ctrlwheel", "ctrlwheelb"),
]


# The locks a key can report, and the key that reports each.
#
# The host tells a keyboard about exactly these three, which is why there are three: a
# keyboard is told about locks and nothing else. The name is the key in ckb-next's geometry,
# and which LED sits under it comes out of the measured table like everything else.
#
# The order is the order the menu offers them in and the order the firmware builds its own
# list in -- it does that with these names as the indices, so a change here moves both.
LOCKS = [
    ("Caps Lock", "caps"),
    ("Num Lock", "numlock"),
    ("Scroll Lock", "scroll"),
]


def lock_leds(slots: list[Slot]) -> list[tuple[str, str, int]]:
    """Each lock as a label, a key name and the LED under that key."""
    under = {slot.key.name: slot.index for slot in slots if slot.key is not None}

    found = []
    for label, key in LOCKS:
        if key not in under:
            raise SystemExit(f"the {label} indicator names {key}, which has no LED")
        found.append((label, key, under[key]))
    return found


def own_colour_effects() -> list[tuple[int, str, dict]]:
    """The effects with a colour of their own: their number, their short name, their entry."""
    return [(number, name.removeprefix("K100_").lower(), animation)
            for number, (name, animation) in enumerate(ANIMATIONS.items(), start=1)
            if "own_colour" in animation]


def build_effect_colours_h(first_value: int) -> str:
    """The effects with a colour of their own, in the order the firmware stores the colours."""
    effects = own_colour_effects()
    names = "\n".join(f"#define K100_EFFECT_COLOUR_{short.upper()} {at}"
                      for at, (_, short, _) in enumerate(effects))
    rows = "\n".join(f"    [K100_EFFECT_COLOUR_{short.upper()}] = "
                     f"{{{animation['own_colour'][0]:3}, {animation['own_colour'][1]:3}}},"
                     f"  // {animation['label']}"
                     for _, short, animation in effects)

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The effects with a colour of their own, and the colour each starts with. The generated
// definition shows each beside its effect, and the numbers those are sent on are
// {first_value} upwards in the order below -- see K100_VIA_EFFECT_COLOUR_FIRST in k100.h.

#pragma once

#include <stdint.h>

typedef struct {{
    uint8_t hue;
    uint8_t sat;
}} k100_effect_colour_t;

#define K100_EFFECT_COLOUR_COUNT {len(effects)}

{names}

static const k100_effect_colour_t k100_effect_colour_defaults[K100_EFFECT_COLOUR_COUNT] = {{
{rows}
}};
"""


def build_locks_h(locks: list[tuple[str, str, int]], first_value: int) -> str:
    """The lock keys as the firmware reads them: an LED each, and a place in the order."""
    places = "\n".join(f"#define K100_LOCK_{key.upper()} {number}"
                        for number, (_, key, _) in enumerate(locks))
    leds = "\n".join(f"    [K100_LOCK_{key.upper()}] = {led},  // {label}"
                      for label, key, led in locks)

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// Which LED sits under each lock key, so that the key can show its own lock. The colours are
// the keyboard's to store and the application's to set, on the values {first_value} upwards --
// see K100_VIA_LOCK_FIRST in k100.h.
//
// The places are what keeps the firmware's list and this one in step: indicators.c builds its
// own array *at* these indices rather than in this order, so a reorder here moves it too and
// a lock that disappears from here stops the build.
//
// Derived from the same measured table the LED layout is: LED_SLOTS in the generator.

#pragma once

#include <stdint.h>

#define K100_LOCK_COUNT {len(locks)}

{places}

static const uint8_t k100_lock_leds[K100_LOCK_COUNT] = {{
{leds}
}};
"""


def matrix_test_led(slots: list[Slot]) -> tuple[str, int]:
    """The key the Fn layer gives the matrix test, and the LED under it."""
    keys = [name for name, code in FN_OVERRIDES.items() if code == "K100_MATRIX_TEST"]
    if len(keys) != 1:
        raise SystemExit(f"the Fn layer gives the matrix test to {len(keys)} keys, not one")
    under = {slot.key.name: slot.index for slot in slots if slot.key is not None}
    if keys[0] not in under:
        raise SystemExit(f"the matrix test is on {keys[0]}, which has no LED")
    return keys[0], under[keys[0]]


def build_matrix_test_led_h(key: str, led: int) -> str:
    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The LED under the key the Fn layer gives the matrix test, {key}, which turns red while the
// test is open. See matrix_test.c.

#pragma once

#define K100_MATRIX_TEST_LED {led}
"""


def led_zones(slots: list[Slot]) -> list[tuple[str, str, int, int]]:
    """Each zone as a label, a name, a first index and a count.

    A zone has to be a *run* of indices, because that is all the firmware is told -- it
    paints from the first for the count, and knows nothing else about what a zone is. Every
    one of them is a run as the keyboard is wired; a family that stops being one stops the
    build rather than being painted half.
    """
    # A zone is made of *lights*, which is what keeps the wheel's button out of the wheel's
    # ring: `ctrlwheelb` starts with `ctrlwheel` and is a key, and a key belongs to whoever
    # presses it. The name is a prefix rather than a stem with a number because the logo's
    # three are called logoleft, logo and logoright.
    lights = {slot.index: slot.key.name for slot in slots
              if slot.key is not None and slot.key.matrix is None}

    found = []
    claimed: dict[int, str] = {}
    for label, family in ZONES:
        indices = sorted(index for index, name in lights.items() if name.startswith(family))
        if not indices:
            raise SystemExit(f"the {label} zone names no LED: no light in the table is "
                             f"called {family} anything")

        if indices[-1] - indices[0] + 1 != len(indices):
            raise SystemExit(f"the {label} zone is not one run of indices: {indices}")

        for index in indices:
            if index in claimed:
                raise SystemExit(f"LED {index} is in both the {claimed[index]} and the "
                                 f"{label} zone")
            claimed[index] = label

        found.append((label, family, indices[0], len(indices)))

    # Every light belongs to a zone, or it is one the application cannot reach at all: the
    # painter paints keys, these controls paint zones, and anything in neither is a light
    # nobody can set.
    orphans = sorted(set(lights) - set(claimed))
    if orphans:
        raise SystemExit("lights in no zone, which nothing could then set: " + ", ".join(
            f"{index} ({lights[index]})" for index in orphans))

    return found


def button_leds(slots: list[Slot]) -> list[tuple[str, list[int]]]:
    """Which LEDs sit under each of the buttons above the keys.

    Checked against the measured table rather than taken from it: each of these carries two
    lights, and a name here that turns out to have one or three is a change to the keyboard
    that nobody meant to make. The count is also the reason the firmware can leave them out of
    a reaction in the first place -- both lights under a button have to agree, and a list of
    one of each would show as half a button lighting up.
    """
    keys: dict[str, list[int]] = {}
    for slot in slots:
        if slot.key is not None and slot.key.matrix is not None:
            keys.setdefault(slot.key.name, []).append(slot.index)

    found = []
    for label, name in BUTTONS:
        indices = sorted(keys.get(name, []))
        if len(indices) != 2:
            raise SystemExit(f"the {label} button is on {len(indices)} LED(s) ({indices}); "
                             f"each of the buttons above the keys carries two")
        found.append((label, indices))

    return found


def follower_leds(slots: list[Slot]) -> list[tuple[str, int, int, int]]:
    """Each follower as a label, a first index, a count and the key light it follows.

    A run, like a zone, because that is all the firmware is told. The key it follows is given
    as one LED index rather than as a position: the firmware reads the position out of the
    layout it already has, so there is no second copy of a coordinate to keep in step.
    """
    lights = {slot.index: slot.key.name for slot in slots
              if slot.key is not None and slot.key.matrix is None}
    keys = {slot.index: slot.key.name for slot in slots
            if slot.key is not None and slot.key.matrix is not None}

    found = []
    for label, family, owner in FOLLOWERS:
        indices = sorted(index for index, name in lights.items() if name.startswith(family))
        if not indices:
            raise SystemExit(f"{label} names no light: nothing in the table is called "
                             f"{family} anything")
        if indices[-1] - indices[0] + 1 != len(indices):
            raise SystemExit(f"{label} is not one run of indices: {indices}")

        follows = sorted(index for index, name in keys.items() if name == owner)
        if not follows:
            raise SystemExit(f"{label} is to follow {owner}, which is not a key in the table")

        found.append((label, indices[0], len(indices), follows[0]))

    return found


def build_followers_h(followers: list[tuple[str, int, int, int]]) -> str:
    """The followers as the firmware reads them: a run each, and the key light it answers to."""
    rows = "\n".join(f"    {{{first:3}, {count:3}, {follows:3}}},  // {label}"
                     for label, first, count, follows in followers)

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// Lights that are not keys but light with one. Only a reactive effect reads this: it decides
// which press a light answers to, and so whether a light reacts at all. The ring around the
// iCUE wheel answers to the button in the middle of it, which is the only sense in which a
// light that nobody can press has something to react to.
//
// The key is named by an LED index, not by a position: the firmware looks the position up in
// the layout it already has, so no coordinate is written down twice.
//
// A light being here does not take it out of its zone -- its colour is still the zone's to
// set, and this is only about which press it answers to.
//
// Derived from the same measured table the LED layout is: LED_SLOTS in the generator.

#pragma once

#include <stdint.h>

typedef struct {{
    uint8_t first;
    uint8_t count;
    uint8_t follows;
}} k100_follower_t;

#define K100_FOLLOWER_COUNT {len(followers)}

static const k100_follower_t k100_followers[K100_FOLLOWER_COUNT] = {{
{rows}
}};
"""


def build_layout_scale_h(qmk_scale: QmkScale) -> str:
    """How big a key is in the lighting layout's units, for effects that reach a number of keys."""
    width, height = qmk_scale.key_size

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// One key across and one key down in rgb_matrix's layout units, rounded. QMK stretches the
// board to 224 by 64, so on a board this wide the two differ, and a distance measured in
// those units has to scale its height by width over height before it means keys.

#pragma once

#define K100_KEY_WIDTH {width}
#define K100_KEY_HEIGHT {height}
"""


def build_buttons_h(buttons: list[tuple[str, list[int]]], react_value: int) -> str:
    """The buttons' LEDs as the firmware reads them: a flat list to test membership of."""
    rows = "\n".join(f"    {', '.join(str(index) for index in indices)},  // {label}"
                     for label, indices in buttons)

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The lights under the four buttons above the keys. They are keys and store a colour each
// like any other, so this is not about what colour they are: it is the one list a reactive
// effect needs in order to leave them alone, which is what they do unless the setting on
// value {react_value} says otherwise -- see K100_VIA_BUTTONS_REACT in k100.h.
//
// Two LEDs each, in the order the generator's BUTTONS lists the buttons.
//
// Derived from the same measured table the LED layout is: LED_SLOTS in the generator.

#pragma once

#include <stdint.h>

#define K100_BUTTON_LEDS {sum(len(indices) for _, indices in buttons)}

static const uint8_t k100_button_leds[K100_BUTTON_LEDS] = {{
{rows}
}};
"""


def build_zones_h(zones: list[tuple[str, str, int, int]], first_value: int) -> str:
    """The zones as the firmware reads them: a run of LEDs each, in the menu's order."""
    rows = "\n".join(f"    [K100_ZONE_{family.upper()}] = {{{first:3}, {count:3}}},  // {label}"
                     for label, family, first, count in zones)
    # Named like the locks, and for the same reason: the firmware reaches for one of these by
    # name -- the ring is what the wheel's own indicator draws on -- and a position in a list
    # that a reorder here would silently move is not a thing to index by.
    names = "\n".join(f"#define K100_ZONE_{family.upper()} {number}"
                      for number, (_, family, _, _) in enumerate(zones))

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// The lights that are not keys, as runs of LED indices. VIA's key painter cannot reach them,
// so the generated definition carries a colour control for each, and the numbers those are
// sent on are {first_value} upwards in the order below -- see K100_VIA_ZONE_FIRST in k100.h.
//
// Derived from the same measured table the LED layout is: LED_SLOTS in the generator.

#pragma once

#include <stdint.h>

typedef struct {{
    uint8_t first;
    uint8_t count;
}} k100_zone_t;

#define K100_ZONE_COUNT {len(zones)}

{names}

static const k100_zone_t k100_zones[K100_ZONE_COUNT] = {{
{rows}
}};
"""


def build_keymap_c(placed: list[Key]) -> str:
    rows: dict[int, list[Key]] = {}
    for key in placed:
        rows.setdefault(key.matrix[0], []).append(key)

    unknown = sorted(set(FN_OVERRIDES) - {key.name for key in placed})
    if unknown:
        raise SystemExit(f"the Fn layer names {', '.join(unknown)}, which no key is")

    width = max(len(keycode_for(k)) for k in placed)

    def layer(transparent: bool) -> str:
        lines = []
        for strobe in sorted(rows):
            ordered = sorted(rows[strobe], key=lambda k: k.matrix[1])
            codes = [FN_OVERRIDES.get(k.name, "KC_TRNS") if transparent
                     else keycode_for(k) for k in ordered]
            lines.append(f"        /* P1_{STROBE_PIN_BASE + strobe} */ "
                         + ", ".join(c.ljust(width) for c in codes) + ",")
        return "\n".join(lines).rstrip(",")

    encoders = "\n".join(
        f"// {e.label}: encoder {index} on {e.pin_a}/{e.pin_b}, whose turns tap the keys at "
        f"{e.clockwise_at[0]},{e.clockwise_at[1]} ({e.clockwise}) and "
        f"{e.counterclockwise_at[0]},{e.counterclockwise_at[1]} ({e.counterclockwise})"
        for index, e in enumerate(ENCODERS)
    )

    return f"""// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Generated by tools/generate-qmk-layout.py -- do not edit by hand.
//
// Rows are the keyboard's real strobe lines and columns its sense lines, so a position here
// is the electrical one. See docs/pin-mapping.md.
//
// The rotary controls, whose rotations are not scanned:
{encoders}
#include QMK_KEYBOARD_H

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {{
    [0] = LAYOUT_k100_iso_de(
{layer(False)}
    ),

    // The Fn layer passes everything through except eight keys, and what each of the eight
    // is for is in FN_OVERRIDES in the generator. In short:
    //
    //   Fn+Esc        the way back to Corsair's bootloader; see bootloader.c for why a
    //                 keyboard that cannot be reflashed is what this guards against.
    //   Fn+Backspace  clears the settings QMK keeps in the part's EEPROM, which is the only
    //                 way back to the defaults compiled in here once something has been
    //                 stored over them -- they outlive a reflash.
    //   Fn+N          all keys at once, or the six a host that cannot read that understands.
    //   Fn+Left/Right the effect speed, which has no control of its own on the keyboard.
    //   Fn+3, Fn+4    the third and the fourth layer, on and off.
    //   Fn+M          VIA's matrix test, open for as long as keys keep being pressed.
    [1] = LAYOUT_k100_iso_de(
{layer(True)}
    ),
}};
"""


def effect_numbers(responds_to: str) -> list[int]:
    """The effect numbers that answer to a given control."""
    return [number for number, animation in enumerate(ANIMATIONS.values(), start=1)
            if animation[responds_to]]


def effect_number(name: str) -> int:
    """The number one effect is selected by."""
    return list(ANIMATIONS).index(name) + 1


def only_for(effects: list[int]) -> dict:
    """A `showIf` restricting a control to those effects, or nothing if all of them do.

    VIA shows a control unconditionally when it carries no condition, which is the right
    answer when every effect responds to it, and keeps the condition out of the definition
    rather than emitting one that is always true.
    """
    if len(effects) == len(ANIMATIONS):
        return {}
    return {"showIf": " || ".join(f"{{{EFFECT_VALUE}}} == {number}" for number in effects)}


# How long the keyboard may be left alone before the lighting rests, as the number of minutes
# each entry sends. Zero is never and is the default, because a keyboard that goes dark on its
# own without being asked to looks broken.
#
# A list rather than a slider, for the reason the brush's brightness has one: VIA draws a
# range with no number beside it, and "how long" is a question a control has to be able to
# answer. The lighting also rests while the host is asleep, which is not a preference and so
# has no control here. See lighting_sleep.c.
SLEEP_AFTER = [("Never", 0), ("1 minute", 1), ("5 minutes", 5), ("10 minutes", 10),
               ("30 minutes", 30), ("1 hour", 60)]


# How bright a painted key is, and the one way to turn a single key off.
#
# A dropdown rather than a range, for the reason the LED probe has one: VIA draws a range with
# no number beside it, and "how bright is the brush" is a question a control has to be able to
# answer. These are the steps, as the byte each sends -- 255 is what an unpainted key already
# is, and 0 is the off this exists for.
PAINT_VALUES = [("Full", 255), ("Bright", 192), ("Half", 128), ("Dim", 64), ("Off", 0)]


def lighting_menu(per_key_value: int, paint_value: int,
                  zones: list[tuple[str, str, int, int]], zone_first: int,
                  locks: list[tuple[str, str, int]], lock_first: int,
                  reaction_colour: int, buttons_react: int,
                  lights_react: int, sleep_after: int, effect_colour_first: int,
                  bars: list[Bar], bar_speed: int, bar_animation_first: int) -> dict:
    """VIA's lighting controls, declared here rather than taken from its built-in set.

    VIA ships a `qmk_rgb_matrix` menu that a definition can ask for by name, and it is the
    wrong menu for any keyboard that does not compile every effect QMK has. Its dropdown
    lists all 45 of them and sends the position in that list, while QMK numbers only the
    effects that are *built*. With two compiled, 2 is this keyboard's rainbow and VIA's
    list has "Breathing" there, so picking breathing would silently start the rainbow.

    Declaring the menu instead means the dropdown holds exactly the effects this firmware
    has, at the numbers it answers to, and that the colour and speed controls appear only
    for the effects that read them.

    Zero is not offered at all, although VIA's own menu offers it as "All Off". Sending it
    does not select an effect, it disables the matrix, and QMK draws the status icons only
    while an effect is running -- so turning the key lighting off from the app would take
    Num Lock with it. "Off" here is an effect that paints black, in effects/off.inc, and
    the icons stay lit under it. The entries are in the order QMK numbers them, which puts
    that one last, since it is the keyboard's own.

    The palette is the second group, and it is what turns VIA's key painter on: a control of
    type `color-palette` draws the palette beside the keyboard and makes the keys paintable
    while that pane is open. It is bound to the value the application sends a painted colour
    on, which is channel zero, value one -- VIA's number, not this keyboard's, which is why
    the keyboard's own values start at two. Only the keys can be painted, because only keys
    are drawn; the bars, the logo and the wheel's ring have no key to click. See
    lighting_store.c.

    Beside it is the one thing the palette cannot send: how bright a painted key is. The
    application's palette carries a hue and a saturation, and neither can say "off" -- zero
    saturation is white. So the brightness belongs to the brush: it is picked here and every
    key painted afterwards takes it, with `Off` at the bottom of the same control, because a
    key that is off is a key whose brightness is zero.

    The third group is the lights the painter cannot reach at all: the three bars, the ring
    around the wheel and the logo have no key to click on, so each gets a colour of its own
    and takes it as a whole, with a brightness of its own beside it -- `Off` included, which is
    how one bar is turned off without touching anything else. Both act as they are set, which
    the brush does not: a zone is one thing with two properties, not a hundred keys waiting to
    be painted. Two values per zone, from K100_VIA_ZONE_FIRST in the order led_zones.h lists
    them, which the firmware relies on.

    What the two reactive effects light a key in sits in the first group too, next to the
    effect that uses it and under the same kind of condition -- because "the colour of
    whatever effect is running" is one question, and a reader looks for it in one place. It
    had a group of its own first, which is a section somebody has to find, and a section
    nobody finds is a feature that does not exist. There is still never more than one colour
    control visible: `Color` is the plain colour's and shows for that effect alone, and the
    reaction's shows for the effects that react.

    The reaction lights in that colour and in nothing else. It used to take the painted
    colours by default, with this as the alternative, which made a reactive effect an overlay
    of Per Key -- an effect of its own -- rather than an effect.

    The effects with a colour of their own each get one right below `Color`, shown for that
    effect alone, so the one colour control in sight is always the running effect's.

    What none of them is, is the *same* colour. One knob reaching across effects is the fault
    this keyboard has already had, and the reaction's colour is stored separately for that
    reason; see lighting_store.c.

    Each bar also gets an animation beside its brightness, with one speed for all three after
    the last of them. They are shown for Per Key alone, because that is the only effect that
    reads them: every other effect draws the bars its own way.

    Last of the three, whether the four buttons above the keys react at all. They are keys and
    a reaction had them flashing with the typing, which is not what a strip of mode buttons
    above the function row is for -- so by default they stay lit, and this is for somebody who
    would rather they joined in.
    """
    return {
        "label": "Lighting",
        "content": [{
            "label": "Backlight",
            "content": [
                {"label": "Brightness", "type": "range", "options": [0, 255],
                 "content": [f"{RGB_MATRIX_VALUE}brightness", RGB_MATRIX_CHANNEL, 1]},
                {"label": "Effect", "type": "dropdown",
                 "options": [[animation["label"], number] for number, animation
                             in enumerate(ANIMATIONS.values(), start=1)],
                 "content": [EFFECT_VALUE, RGB_MATRIX_CHANNEL, 2]},
                {"label": "Effect Speed", "type": "range", "options": [0, 255],
                 **only_for(effect_numbers("speed")),
                 "content": [f"{RGB_MATRIX_VALUE}effect_speed", RGB_MATRIX_CHANNEL, 3]},
                {"label": "Color", "type": "color",
                 **only_for(effect_numbers("colour")),
                 "content": [f"{RGB_MATRIX_VALUE}color", RGB_MATRIX_CHANNEL, 4]},
                *({"label": f"{animation['label']} Color", "type": "color",
                   **only_for([number]),
                   "content": [f"{K100_VALUE}{short}_colour", K100_CHANNEL,
                               effect_colour_first + at]}
                  for at, (number, short, animation) in enumerate(own_colour_effects())),
                {"label": "Reaction Color", "type": "color",
                 **only_for(effect_numbers("reacts")),
                 "content": [f"{K100_VALUE}reaction_colour", K100_CHANNEL, reaction_colour]},
                {"label": "Top buttons react", "type": "toggle",
                 **only_for(effect_numbers("reacts")),
                 "content": [f"{K100_VALUE}buttons_react", K100_CHANNEL, buttons_react]},
                # Only the splash can reach them, so the control appears only for it: a fade
                # happens on the key that was pressed and no bar is one.
                {"label": "Bars and logo react", "type": "toggle",
                 **only_for(effect_numbers("travels")),
                 "content": [f"{K100_VALUE}lights_react", K100_CHANNEL, lights_react]},
                # Unconditional, unlike the four above it: when the lighting rests is a
                # question about the keyboard rather than about whichever effect is running.
                {"label": "Lights off after", "type": "dropdown",
                 "options": [[label, minutes] for label, minutes in SLEEP_AFTER],
                 "content": [f"{K100_VALUE}sleep_after", K100_CHANNEL, sleep_after]},
            ],
        }, {
            "label": "Per Key",
            "content": [
                {"label": "Paint", "type": "color-palette",
                 "content": [f"{K100_VALUE}per_key_colour", K100_CHANNEL, per_key_value]},
                {"label": "Brightness", "type": "dropdown",
                 "options": [[label, value] for label, value in PAINT_VALUES],
                 "content": [f"{K100_VALUE}paint_value", K100_CHANNEL, paint_value]},
            ],
        }, {
            "label": "Zones",
            # A colour and a brightness each, next to each other, both acting the moment they
            # are used. Not the painter's brush: a bar is one thing with two properties, and
            # "set the brightness, then set the colour again for it to show" is a sequence
            # nobody should have to learn. Two values per zone, from zone_first, which is the
            # order the firmware reads them in.
            "content": [
                item
                for number, (label, family, _, _) in enumerate(zones)
                for item in (
                    {"label": label, "type": "color",
                     "content": [f"{K100_VALUE}zone_{family}", K100_CHANNEL,
                                 zone_first + number * 2]},
                    {"label": f"{label} brightness", "type": "dropdown",
                     "options": [[name, value] for name, value in PAINT_VALUES],
                     "content": [f"{K100_VALUE}zone_{family}_value", K100_CHANNEL,
                                 zone_first + number * 2 + 1]},
                    *bar_controls(family, bars, bar_speed, bar_animation_first),
                )
            ],
        }, {
            "label": "Locks",
            # A colour and a brightness each, like the zones and for the same reason: the key
            # that carries a lock shows it, and `Off` is how someone says they would rather
            # it did not. The status icons above the keys say the same thing in a place the
            # keyboard chose; this says it where the user is looking.
            "content": [
                item
                for number, (label, key, _) in enumerate(locks)
                for item in (
                    {"label": label, "type": "color",
                     "content": [f"{K100_VALUE}lock_{key}", K100_CHANNEL,
                                 lock_first + number * 2]},
                    {"label": f"{label} brightness", "type": "dropdown",
                     "options": [[name, value] for name, value in PAINT_VALUES],
                     "content": [f"{K100_VALUE}lock_{key}_value", K100_CHANNEL,
                                 lock_first + number * 2 + 1]},
                )
            ],
        }],
    }


def bar_controls(family: str, bars: list[Bar], speed_value: int,
                 animation_first: int) -> list[dict]:
    """The animation for the bar of this zone, if it is one, and after the last bar the speed."""
    numbers = [number for number, bar in enumerate(bars) if bar.family == family]
    if not numbers:
        return []
    number = numbers[0]
    per_key = only_for([effect_number("K100_PER_KEY")])
    controls = [{"label": f"{bars[number].label} animation", "type": "dropdown",
                 **per_key,
                 "options": [[animation.label, animation.value] for animation in BarAnimation],
                 "content": [f"{K100_VALUE}{family}_animation", K100_CHANNEL,
                             animation_first + number]}]
    if number == len(bars) - 1:
        controls.append({"label": "Bar animation speed", "type": "range", "options": [0, 255],
                         **per_key,
                         "content": [f"{K100_VALUE}bar_animation_speed", K100_CHANNEL,
                                     speed_value]})
    return controls


def reading_order(slot: Slot) -> tuple:
    """Across the keyboard, keys before the lights around them, empty slots last.

    Three groups rather than one, because the bars run down the edges: sorted by position
    alone they land between the key rows, and a list meant for walking the keys would hop to a
    bar and back on every row.

    The lights are then kept bar by bar, by their own names, for the same reason one step
    further in. Sorting those by position alternates between the left bar, the right bar and
    the top one, because that is how they are arranged -- and a bar is measured by walking it
    end to end, not by hopping around the edge of the board.
    """
    if slot.key is None:
        return (2, (UNREADABLE,), slot.index)
    if slot.key.matrix:
        return (0, (slot.key.top, slot.key.left), slot.index)

    strip = re.match(r"(\D+)(\d*)", slot.key.name)
    return (1, (strip.group(1), int(strip.group(2) or 0)), slot.index)


def diagnostics_group(probe_value: int, index_value: int, rate_value: int, nkro_value: int,
                      crash_value: int, event_value: int, slots: list[Slot]) -> dict:
    """The LED probe: light one LED by index, and see what lights.

    This is the instrument LED_SLOTS was measured with, and it is what any claim about the
    order has to be made with. The channel table comes from Corsair's firmware and the
    positions from ckb-next, and the two number the same hardware differently, so no amount of
    reading either settles which index lights what. Lighting one and looking at it does.

    A list rather than a slider, because VIA draws a slider with no number on it -- and an
    instrument with no scale measures nothing. Each entry carries what the table says is
    there and the index it sends, so picking one is a prediction and the keyboard answers
    it: choose `f11` and either F11 lights or something else does.

    **Ordered across the keyboard, not by index.** The index is Corsair's wiring and jumps
    about -- the number pad's 1, 2, 3 come before its 4, 5, 6, and the up arrow is nowhere
    near the other three. Stepping down a list in that order tells you nothing, because every
    jump looks like a mistake. In reading order the light walks the keyboard, so a jump *is*
    one, and the whole table can be checked by holding the down arrow.

    The list appears only while the probe is on, which is `showIf` pointed at this keyboard's
    own value rather than at the lighting's.

    Beside it, what the lighting is costing: the rate the whole LED map reaches the drivers at
    and the rate the main loop goes round at, which are the same loop and so the two halves of
    one answer. An effect is picked in the menu above this one and read here, which is the
    whole reason it is a number the keyboard reports rather than something to form an
    impression of. See lighting_rate.c.

    And whether NKRO is on, which Fn+N toggles and nothing showed. The honest test is still
    holding seven keys and counting what arrives -- the boot report has six places, and that
    is the whole of the difference -- but "hold seven keys" is a poor way to answer "is it
    on", and the keyboard knows the answer.

    It shows the newest line of each half of the fault log, which somebody looks at after the
    keyboard has stopped. A label shows one line and cannot page, so the whole log is read with
    tools/k100-fault-log.py. See via_fault_log.c.
    """
    return {
        "label": "Diagnostics",
        "content": [
            {"label": "LED probe", "type": "toggle",
             "content": [f"{K100_VALUE}led_probe", K100_CHANNEL, probe_value]},
            {"label": "LED index", "type": "dropdown",
             "options": [[f"{slot.label}  ({slot.index})", slot.index]
                         for slot in sorted(slots, key=reading_order)],
             "showIf": f"{{{K100_VALUE}led_probe}} == 1",
             "content": [f"{K100_VALUE}led_index", K100_CHANNEL, index_value]},
            {"label": "Lighting rate", "type": "label",
             "content": [f"{K100_VALUE}lighting_rate", K100_CHANNEL, rate_value]},
            {"label": "NKRO", "type": "label",
             "content": [f"{K100_VALUE}nkro", K100_CHANNEL, nkro_value]},
            {"label": "Last crash", "type": "label",
             "content": [f"{K100_VALUE}last_crash", K100_CHANNEL, crash_value]},
            {"label": "Last USB event", "type": "label",
             "content": [f"{K100_VALUE}last_usb_event", K100_CHANNEL, event_value]},
        ],
    }


def firmware_menu(version_value: int, qmk_version_value: int, probe_value: int,
                  index_value: int, rate_value: int,
                  nkro_value: int, crash_value: int, event_value: int,
                  slots: list[Slot]) -> dict:
    """A menu that shows which firmware is on the keyboard, asked of the keyboard.

    VIA displays no firmware version anywhere. It reads one, and uses it only to hide menu
    entries a firmware is too old for. What it does display is a `label` item bound to a
    value, which it renders as the text the keyboard returns -- so the version shown here is
    one the keyboard was asked for, not a number this file claims. A definition loaded against
    a different build says so by showing that build's version. See via_values.c.

    Below it, the QMK release the firmware was built on, asked of the keyboard the same way.
    """
    return {
        "label": "Firmware",
        "content": [
            {
                "label": "Installed",
                "content": [
                    {"label": "Version", "type": "label",
                     "content": [f"{K100_VALUE}version", K100_CHANNEL, version_value]},
                    {"label": "QMK version", "type": "label",
                     "content": [f"{K100_VALUE}qmk_version", K100_CHANNEL, qmk_version_value]},
                ],
            },
            diagnostics_group(probe_value, index_value, rate_value, nkro_value, crash_value,
                              event_value, slots),
        ],
    }


def custom_keycodes(header: Path) -> list[dict]:
    """VIA's `customKeycodes`, in the order the keyboard's enum declares them.

    The enum is the source of truth for the order because it is the source of truth for the
    keycodes: the first enumerator *is* `CUSTOM(0)`. A keycode the header declares and
    CUSTOM_KEYCODE_LABELS does not is an error rather than an unnamed entry in the app, and so
    is a label for a keycode no longer declared, which would shift every entry after it.
    """
    declaration = re.search(r"enum\s+k100_keycodes\s*\{(.*?)\}", header.read_text(), re.S)
    if declaration is None:
        raise SystemExit(f"{header} declares no enum k100_keycodes")

    declared = re.findall(r"^\s*(K100_\w+)\s*(?:=|,)", declaration.group(1), re.M)
    if not declared:
        raise SystemExit(f"{header}'s enum k100_keycodes declares nothing")

    unlabelled = [name for name in declared if name not in CUSTOM_KEYCODE_LABELS]
    if unlabelled:
        raise SystemExit(f"no VIA label for: {', '.join(unlabelled)}")

    stale = sorted(set(CUSTOM_KEYCODE_LABELS) - set(declared))
    if stale:
        raise SystemExit(f"labelled but not declared in {header.name}: {', '.join(stale)}")

    return [CUSTOM_KEYCODE_LABELS[name] for name in declared]


class KeyColour(Enum):
    """VIA's three key colours. Its reader ranks the colours a layout uses by how many keys
    carry each: the most common is Alpha, the next Mod and the rarest Accent. The theme the user
    picked paints them, so the values here only tell the three apart, and `rank` is the place
    each has to take in that count."""

    ALPHA = ("#cccccc", 0)
    MOD = ("#aaaaaa", 1)
    ACCENT = ("#e8c4b8", 2)

    def __init__(self, kle: str, rank: int):
        self.kle = kle
        self.rank = rank


# The keys VIA draws in the Mod colour, by the geometry's names.
MODIFIER_KEYS = {
    "esc", "tab", "caps", "lshift", "rshift", "lctrl", "lwin", "lalt", "ralt", "fn", "rmenu",
    "rctrl", "enter", "bspace",
}


@dataclass(frozen=True)
class ViaKey:
    """A key as VIA draws it: where it sits, in the geometry's grid, its legend and colour."""

    name: str
    left: float
    top: float
    width: float
    height: float
    legend: str
    colour: KeyColour


def via_legend(matrix: tuple[int, int], led: int | None) -> str:
    """The legend VIA's reader takes a key's meaning from, by line.

    Its alignment table maps line 0 to the matrix position and line 1 to `l` and an LED index.
    Not properties on the key: the schema takes no such property, and the values would be
    dropped on the way in.
    """
    lines = [f"{matrix[0]},{matrix[1]}", "" if led is None else f"l{led}"]
    return "\n".join(lines).rstrip("\n")


@dataclass(frozen=True)
class Span:
    low: float
    high: float

    @property
    def centre(self) -> float:
        return (self.low + self.high) / 2

    @property
    def length(self) -> float:
        return self.high - self.low

    def overlaps(self, other: Span) -> bool:
        return self.low < other.high and other.low < self.high

    def shifted(self, by: float) -> Span:
        return Span(self.low + by, self.high + by)

    @classmethod
    def around(cls, spans: list[Span]) -> Span:
        return cls(min(s.low for s in spans), max(s.high for s in spans))

    @classmethod
    def centred(cls, centre: float, length: float) -> Span:
        return cls(centre - length / 2, centre + length / 2)


def horizontal(key: Key) -> Span:
    return Span(key.left, key.left + key.width)


def vertical(key: Key) -> Span:
    return Span(key.top, key.top + key.height)


def control_members(e: Encoder, keys: dict[str, Key]) -> list[Key]:
    return [keys[e.counterclockwise], keys[e.clockwise]] + (
        [keys[e.click.name]] if e.click is not None else [])


def control_boxes(e: Encoder, keys: dict[str, Key],
                  placed: list[Key]) -> dict[str, tuple[Span, Span]]:
    """Where VIA draws a control's keys, as horizontal and vertical spans: its turns, and the
    button between them if it has one.

    ckb-next draws the turns overlapping the button and each other, and VIA would draw one key
    over the next. So the keys are laid out within the span around them, along the line the
    turns sit on, after it gives way to every other key it would cover. Across that line they
    are as deep as the button, or as the turns where there is none. Side by side, each is as
    wide as the encoder says and the row stays centred on that span; stacked, they share it
    evenly and are as wide as a turn.
    """
    turns = [keys[e.counterclockwise], keys[e.clockwise]]
    members = control_members(e, keys)
    sideways = abs(turns[0].x - turns[1].x) > abs(turns[0].y - turns[1].y)
    along, across = (horizontal, vertical) if sideways else (vertical, horizontal)

    depth = Span.around([across(k) for k in ([keys[e.click.name]] if e.click is not None else turns)])
    room = Span.around([along(k) for k in members])
    for other in placed:
        if other in members or not (across(other).overlaps(depth) and along(other).overlaps(room)):
            continue
        blocking = along(other)
        if blocking.centre < room.centre:
            room = Span(max(room.low, blocking.high), room.high)
        else:
            room = Span(room.low, min(room.high, blocking.low))

    ordered = sorted(members, key=lambda k: along(k).centre)
    if not sideways:
        share = room.length / len(members)
        wide = Span.centred(depth.centre, e.turn_width * UNIT)
        return {k.name: (wide, Span(room.low + i * share, room.low + (i + 1) * share))
                for i, k in enumerate(ordered)}

    widths = {k.name: (e.click.width if e.click is not None and k.name == e.click.name
                       else e.turn_width) * UNIT for k in ordered}
    low = room.centre - sum(widths.values()) / 2
    boxes = {}
    for k in ordered:
        boxes[k.name] = (Span(low, low + widths[k.name]), depth)
        low += widths[k.name]
    return boxes


def pushed_aside(boxes: dict[str, tuple[Span, Span]], others: list[Key],
                 board: Span) -> dict[str, tuple[Span, Span]]:
    """The control's boxes, and the keys beside it moved outwards until none is covered.

    The keys beside a control are those level with it. Each one in the way moves just far
    enough to clear the key before it, and if the control or a key moved left would end past
    the board's left edge, the control moves right instead.
    """
    row = Span.around([across for across, _ in boxes.values()])
    depth = Span.around([down for _, down in boxes.values()])
    level = [k for k in others if vertical(k).overlaps(depth)]
    left_of = sorted((k for k in level if horizontal(k).centre < row.centre),
                     key=lambda k: -horizontal(k).high)
    right_of = sorted((k for k in level if horizontal(k).centre >= row.centre),
                      key=lambda k: horizontal(k).low)

    def push(keys: list[Key], edge: float, outwards: int) -> dict[str, Span]:
        moved = {}
        for key in keys:
            span = horizontal(key)
            clearance = (edge - span.high) if outwards < 0 else (edge - span.low)
            if clearance * outwards > 0:
                span = span.shifted(clearance)
                moved[key.name] = span
            edge = span.low if outwards < 0 else span.high
        return moved

    left = push(left_of, row.low, outwards=-1)
    overshoot = board.low - min([row.low, *(s.low for s in left.values())])
    if overshoot > 0:
        boxes = {name: (across.shifted(overshoot), down) for name, (across, down) in boxes.items()}
        row = row.shifted(overshoot)
        left = push(left_of, row.low, outwards=-1)
    right = push(right_of, row.high, outwards=1)
    heights = {k.name: vertical(k) for k in level}
    return boxes | {name: (span, heights[name]) for name, span in (left | right).items()}


def via_keys(placed: list[Key], keys: dict[str, Key], slots: list[Slot]) -> list[ViaKey]:
    """Every key VIA draws: the matrix keys, the rotary controls' turns among them."""
    # Which LED sits under each key, which is what turns the key painter on: VIA
    # asks for per-key colours only if a key names an LED, and then for every
    # index from zero to the largest one named. The first of the two for a key
    # that has two -- the application paints one index, and the firmware gives
    # the colour to the key's other light; see lighting_store.c.
    under: dict[str, int] = {}
    for slot in slots:
        if slot.key is not None:
            under.setdefault(slot.key.name, slot.index)

    unknown = sorted(e.click.name for e in ENCODERS
                     if e.click is not None and e.click.name not in {key.name for key in placed})
    if unknown:
        raise SystemExit(f"an encoder clicks {', '.join(unknown)}, which no matrix key is")

    controls = {k.name for e in ENCODERS for k in control_members(e, keys)}
    board = Span.around([horizontal(k) for k in placed])
    boxes: dict[str, tuple[Span, Span]] = {}
    for e in ENCODERS:
        own = control_boxes(e, keys, placed)
        for name, box in pushed_aside(own, [k for k in placed if k.name not in controls],
                                      board).items():
            if name in boxes:
                raise SystemExit(f"{name} would be moved aside by two controls")
            boxes[name] = box

    def colour(key: Key) -> KeyColour:
        if key.name in controls:
            return KeyColour.ACCENT
        return KeyColour.MOD if key.name in MODIFIER_KEYS else KeyColour.ALPHA

    def drawn_key(key: Key) -> ViaKey:
        across, down = boxes.get(key.name, (horizontal(key), vertical(key)))
        return ViaKey(key.name, across.low, down.low, across.length, down.length,
                      via_legend(key.matrix, under.get(key.name)), colour(key))

    drawn = [drawn_key(key) for key in placed]
    check_colour_roles(drawn)
    return drawn


def check_colour_roles(drawn: list[ViaKey]):
    """Stops the build unless every colour is carried by fewer keys than the one ranked before
    it, which is what makes VIA's reader give each colour its role."""
    counts = {c: sum(k.colour is c for k in drawn) for c in KeyColour}
    ranked = sorted(KeyColour, key=lambda c: c.rank)
    if any(counts[a] <= counts[b] for a, b in pairwise(ranked)):
        raise SystemExit("VIA would give the key colours the wrong roles: "
                         + ", ".join(f"{c.name} on {counts[c]} keys" for c in ranked))


def build_via_json(drawn: list[ViaKey], keycodes: list[dict], values: dict[str, int],
                   slots: list[Slot], zones: list[tuple[str, str, int, int]],
                   locks: list[tuple[str, str, int]], bars: list[Bar]) -> dict:
    """VIA v3 definition. The keymap is KLE, emitted with explicit per-row offsets."""
    # By the top edge, not the centre: a key two units tall shares its top with
    # the row it starts in and its centre with nothing, and grouping by the
    # centre puts the ISO enter in a row of its own.
    rows: dict[float, list[ViaKey]] = {}
    for key in drawn:
        rows.setdefault(key.top / UNIT, []).append(key)

    kle: list = []
    previous_y = None
    # KLE carries a colour on to every key after it, and starts on Alpha's.
    colour = KeyColour.ALPHA
    for row_y in sorted(rows):
        segment: list = []
        if previous_y is not None and abs(row_y - previous_y) > 0.001:
            segment.append({"y": round(row_y - previous_y - 1, 3)})
        previous_y = row_y

        # Both edges rounded and the width taken between them, so that keys which meet in the
        # geometry still meet once rounded.
        cursor = 0.0
        for key in sorted(rows[row_y], key=lambda k: k.left):
            shape = L_SHAPED.get(key.name)
            props = {}
            left = round(key.left / UNIT, 3)
            right = round((key.left + key.width) / UNIT, 3)
            gap = left + (shape["indent"] if shape else 0.0) - cursor
            if abs(gap) > 0.001:
                props["x"] = round(gap, 3)
            if abs(right - left - 1) > 0.001:
                props["w"] = round(right - left, 3)
            if abs(key.height / UNIT - 1) > 0.001:
                props["h"] = round(key.height / UNIT, 3)
            if shape:
                props.update(shape["props"])
            if key.colour is not colour:
                props["c"] = key.colour.kle
                colour = key.colour
            if props:
                segment.append(props)
            segment.append(key.legend)
            # Past the whole key, overhang included, not past its own rectangle.
            cursor = right
        kle.append(segment)

    return {
        "name": "Corsair K100 RGB (OPX, ISO DE)",
        "vendorId": "0x1B1C",
        "productId": "0x1B7C",
        "matrix": {"rows": STROBES, "cols": SENSES},
        "layouts": {"keymap": kle},
        "customKeycodes": keycodes,
        "menus": [lighting_menu(values["K100_VIA_PER_KEY_COLOUR"],
                                values["K100_VIA_PAINT_VALUE"],
                                zones, values["K100_VIA_ZONE_FIRST"],
                                locks, values["K100_VIA_LOCK_FIRST"],
                                values["K100_VIA_REACTION_COLOUR"],
                                values["K100_VIA_BUTTONS_REACT"],
                                values["K100_VIA_LIGHTS_REACT"],
                                values["K100_VIA_SLEEP_AFTER"],
                                values["K100_VIA_EFFECT_COLOUR_FIRST"],
                                bars, values["K100_VIA_BAR_SPEED"],
                                values["K100_VIA_BAR_ANIMATION_FIRST"]),
                  firmware_menu(values["K100_VIA_VERSION"],
                                values["K100_VIA_QMK_VERSION"],
                                values["K100_VIA_LED_PROBE"],
                                values["K100_VIA_LED_INDEX"],
                                values["K100_VIA_LIGHTING_RATE"],
                                values["K100_VIA_NKRO"],
                                values["K100_VIA_LAST_CRASH"],
                                values["K100_VIA_LAST_USB_EVENT"],
                                slots)],
    }


# ckb-next key name -> QMK keycode, for the keys that carry a HID usage code. Names are
# positional and follow the US layout, which is QMK's own convention, so `z` is the key where
# US has Z even though DE labels it Y.
QMK_KEYCODES_BY_NAME = {
    "esc": "KC_ESC", **{f"f{n}": f"KC_F{n}" for n in range(1, 13)},
    "prtscn": "KC_PSCR", "scroll": "KC_SCRL", "pause": "KC_PAUS",
    "grave": "KC_GRV", **{str(n): f"KC_{n}" for n in range(10)},
    "minus": "KC_MINS", "equal": "KC_EQL", "bspace": "KC_BSPC",
    "ins": "KC_INS", "home": "KC_HOME", "pgup": "KC_PGUP",
    "numlock": "KC_NUM", "numslash": "KC_PSLS", "numstar": "KC_PAST", "numminus": "KC_PMNS",
    "tab": "KC_TAB", **{c: f"KC_{c.upper()}" for c in "qwertyuiop"},
    "lbrace": "KC_LBRC", "rbrace": "KC_RBRC",
    "del": "KC_DEL", "end": "KC_END", "pgdn": "KC_PGDN",
    "num7": "KC_P7", "num8": "KC_P8", "num9": "KC_P9",
    "caps": "KC_CAPS", **{c: f"KC_{c.upper()}" for c in "asdfghjkl"},
    "colon": "KC_SCLN", "quote": "KC_QUOT", "hash": "KC_NUHS", "enter": "KC_ENT",
    "num4": "KC_P4", "num5": "KC_P5", "num6": "KC_P6", "numplus": "KC_PPLS",
    "lshift": "KC_LSFT", "bslash_iso": "KC_NUBS", **{c: f"KC_{c.upper()}" for c in "zxcvbnm"},
    "comma": "KC_COMM", "dot": "KC_DOT", "slash": "KC_SLSH", "rshift": "KC_RSFT",
    "up": "KC_UP", "num1": "KC_P1", "num2": "KC_P2", "num3": "KC_P3",
    "lctrl": "KC_LCTL", "lwin": "KC_LGUI", "lalt": "KC_LALT", "space": "KC_SPC",
    "ralt": "KC_RALT", "rmenu": "KC_APP", "rctrl": "KC_RCTL",
    "left": "KC_LEFT", "down": "KC_DOWN", "right": "KC_RGHT",
    "num0": "KC_P0", "numdot": "KC_PDOT", "numenter": "KC_PENT",
    "bslash": "KC_BSLS", "ro": "KC_INT1", "rwin": "KC_RGUI",
}


#: Where the keyboard lives. Both an output directory and, for the keycode enum, an input.
KEYBOARD_DIR = Path("qmk/keyboards/corsair/k100")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--firmware", type=Path, required=True,
                        help="an official firmware image, from tools/fetch-firmware.py")
    parser.add_argument("--geometry", type=Path,
                        default=Path("tools/extract-ckb-keymap/k100-de.json"))
    parser.add_argument("--ckb", type=Path, required=True, help="a ckb-next checkout")
    parser.add_argument("--layout", default="iso")
    parser.add_argument("--out", type=Path, default=KEYBOARD_DIR)
    parser.add_argument("--keycodes", type=Path, default=KEYBOARD_DIR / "k100.h",
                        help="the header declaring enum k100_keycodes, read for VIA's labels")
    parser.add_argument("--via-out", type=Path, default=Path("via/k100-iso-de.json"))
    args = parser.parse_args()

    keys = read_geometry(args.geometry)
    led_indices = read_led_indices(args.ckb / "src/daemon/keymap.c")
    for name, key in keys.items():
        key.led = led_indices.get(name)

    missing = sorted(n for n, k in keys.items() if k.has_led and k.led is None)
    if missing:
        raise SystemExit(f"no Bragi LED index for: {', '.join(missing)}")

    firmware = Firmware(args.firmware.read_bytes())
    leds = firmware.leds()
    placed = join_matrix(keys, firmware, args.layout)
    keycodes = custom_keycodes(args.keycodes)
    values = {name: via_value(args.keycodes, name) for name in
              ("K100_VIA_PER_KEY_COLOUR", "K100_VIA_VERSION",
               "K100_VIA_LED_PROBE", "K100_VIA_LED_INDEX",
               "K100_VIA_PAINT_VALUE", "K100_VIA_ZONE_FIRST",
               "K100_VIA_LOCK_FIRST", "K100_VIA_LIGHTING_RATE",
               "K100_VIA_REACTION_COLOUR",
               "K100_VIA_BUTTONS_REACT", "K100_VIA_LIGHTS_REACT",
               "K100_VIA_SLEEP_AFTER", "K100_VIA_NKRO",
               "K100_VIA_LAST_CRASH", "K100_VIA_LAST_USB_EVENT",
               "K100_VIA_EFFECT_COLOUR_FIRST", "K100_VIA_BAR_SPEED",
               "K100_VIA_BAR_ANIMATION_FIRST", "K100_VIA_QMK_VERSION")}

    # Everything that scans but did not land in the matrix must be an encoder, or the join
    # has silently dropped a key.
    expected_absent = {name for e in ENCODERS for name in (e.counterclockwise, e.clockwise)}
    absent = {n for n, k in keys.items() if k.has_scan and k.matrix is None}
    if absent != expected_absent:
        raise SystemExit(
            f"keys that scan but are not in the matrix: {', '.join(sorted(absent))}; "
            f"expected exactly the encoder rotations {', '.join(sorted(expected_absent))}"
        )
    switches = list(placed)
    placed = attach_turn_keys(keys, placed)

    slots =led_order([k for k in keys.values() if k.has_led], leds)

    zones = led_zones(slots)
    locks = lock_leds(slots)
    buttons = button_leds(slots)
    followers = follower_leds(slots)
    positioned = [Light(slot.index, slot.key.cx, slot.key.cy)
                  for slot in slots if slot.key is not None]
    rain = find_rain_paths(positioned, led_count=len(slots), key_size=UNIT)
    bars = find_bars(zones, positioned)

    qmk_scale = QmkScale.of(list(keys.values()))
    keyboard = build_keyboard_json(placed, slots, qmk_scale)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "keyboard.json").write_text(json.dumps(keyboard, indent=2) + "\n")
    (args.out / "led_zones.h").write_text(
        build_zones_h(zones, values["K100_VIA_ZONE_FIRST"]))
    (args.out / "lock_leds.h").write_text(
        build_locks_h(locks, values["K100_VIA_LOCK_FIRST"]))
    (args.out / "button_leds.h").write_text(
        build_buttons_h(buttons, values["K100_VIA_BUTTONS_REACT"]))
    (args.out / "follower_leds.h").write_text(build_followers_h(followers))
    (args.out / "rain_columns.h").write_text(build_rain_columns_h(rain))
    (args.out / "layout_scale.h").write_text(build_layout_scale_h(qmk_scale))
    (args.out / "effect_colours.h").write_text(
        build_effect_colours_h(values["K100_VIA_EFFECT_COLOUR_FIRST"]))
    (args.out / "bar_animations.h").write_text(
        build_bar_animations_h(bars, led_count=len(slots),
                               speed_value=values["K100_VIA_BAR_SPEED"],
                               animation_first=values["K100_VIA_BAR_ANIMATION_FIRST"]))
    (args.out / "encoder_keys.h").write_text(build_encoder_keys_h())
    (args.out / "matrix_switches.h").write_text(build_switches_h(switches))
    (args.out / "matrix_test_led.h").write_text(build_matrix_test_led_h(*matrix_test_led(slots)))

    keymap_dir = args.out / "keymaps" / "default"
    keymap_dir.mkdir(parents=True, exist_ok=True)
    (keymap_dir / "keymap.c").write_text(build_keymap_c(placed))

    args.via_out.parent.mkdir(parents=True, exist_ok=True)
    args.via_out.write_text(
        json.dumps(build_via_json(via_keys(placed, keys, slots), keycodes, values, slots,
                                  zones, locks, bars),
                   indent=2) + "\n")

    entries = keyboard["rgb_matrix"]["layout"]
    print(f"matrix      {STROBES} x {SENSES} electrical, {len(placed)} positions")
    print(f"encoders    {len(ENCODERS)} (rotations are not matrix-scanned), turns tapping "
          + ", ".join(f"{e.clockwise_at} and {e.counterclockwise_at}" for e in ENCODERS))
    print(f"rgb matrix  {len(entries)} LEDs in the firmware's map "
          f"({sum(1 for e in entries if e['flags'] == LED_FLAG_KEYLIGHT)} on keys, "
          f"{sum(1 for e in entries if e['flags'] == LED_FLAG_UNDERGLOW)} on lights, "
          f"{sum(1 for e in entries if e['flags'] == LED_FLAG_NONE)} unplaced)")
    print(f"locks       " + ", ".join(
        f"{label} on LED {led}" for label, _, led in locks))
    print(f"zones       " + ", ".join(
        f"{label} {first}+{count}" for label, _, first, count in zones))
    print(f"buttons     " + ", ".join(
        f"{label} on {' and '.join(str(led) for led in leds)}" for label, leds in buttons))
    print(f"followers   " + ", ".join(
        f"{label} {first}+{count} follows LED {follows}"
        for label, first, count, follows in followers))
    print(f"rain        {len(rain.starts)} lights drops start on")
    print(f"bars        " + ", ".join(
        f"{bar.label} {bar.lights[0]} to {bar.lights[-1]}" for bar in bars))
    print(f"written     {args.out / 'keyboard.json'}")
    print(f"            {args.out / 'led_zones.h'}")
    print(f"            {args.out / 'lock_leds.h'}")
    print(f"            {args.out / 'effect_colours.h'}")
    print(f"            {args.out / 'button_leds.h'}")
    print(f"            {args.out / 'follower_leds.h'}")
    print(f"            {args.out / 'rain_columns.h'}")
    print(f"            {args.out / 'layout_scale.h'}")
    print(f"            {args.out / 'bar_animations.h'}")
    print(f"            {args.out / 'encoder_keys.h'}")
    print(f"            {args.out / 'matrix_switches.h'}")
    print(f"            {args.out / 'matrix_test_led.h'}")
    print(f"            {keymap_dir / 'keymap.c'}")
    print(f"            {args.via_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
