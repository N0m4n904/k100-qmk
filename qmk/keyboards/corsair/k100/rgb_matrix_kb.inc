// Copyright 2026 k100-qmk contributors
// SPDX-License-Identifier: GPL-2.0-or-later

/*
 * The effects this keyboard has of its own, in groups under effects/:
 *
 *   rainbows.inc           hues that move by the clock or by where a light sits
 *   off.inc                the keys dark and the status icons still lit
 *   painted.inc            the key painter's colours, with bar_animations.inc
 *                          animating the light bars
 *   chosen_colour.inc      a colour chosen for each effect, moving
 *   built_in_colours.inc   colours that are part of the effect
 *   reactive.inc           keys lit because they were pressed
 *   reactive_cross.inc     a press's row and column lit because it was pressed
 *   heatmap.inc            keys warmed by how often they were pressed
 *
 * **One colour knob, for one effect.** The plain colour VIA offers belongs to
 * Solid Color, the effect that *is* a colour, and no effect here reads it.
 * QMK's own effects mostly do, which is why each of these is the keyboard's own
 * rather than QMK's: a rainbow that keeps the saturation the plain colour is set
 * to is a white rainbow on a keyboard set to white, and the same holds for
 * every effect QMK draws over that colour. The painted colours are Per Key's in
 * the same way: every other effect that lights in a colour has one of its own.
 * What each of these paints is in its group.
 *
 * New effects are appended rather than inserted, because the numbers VIA sends
 * are the order these are declared in, and appending is the one change that
 * moves nothing already in use.
 *
 * The flags test is what leaves the icons alone, in all of them:
 * their layout entries carry no flags, so no effect reaches them, and
 * indicators.c is the only thing that drives them. The six slots with nothing
 * fitted are skipped for the same reason.
 */

RGB_MATRIX_EFFECT(K100_RAINBOW)
RGB_MATRIX_EFFECT(K100_RAINBOW_SWEEP)
RGB_MATRIX_EFFECT(K100_LIGHTS_OFF)
RGB_MATRIX_EFFECT(K100_PER_KEY)
RGB_MATRIX_EFFECT(K100_REACTIVE)
RGB_MATRIX_EFFECT(K100_REACTIVE_SPLASH)
RGB_MATRIX_EFFECT(K100_BREATHING)
RGB_MATRIX_EFFECT(K100_STARLIGHT)
RGB_MATRIX_EFFECT(K100_RAINDROPS)
RGB_MATRIX_EFFECT(K100_SPIRAL)
RGB_MATRIX_EFFECT(K100_PINWHEEL)
RGB_MATRIX_EFFECT(K100_OUT_IN)
RGB_MATRIX_EFFECT(K100_GRADIENT)
RGB_MATRIX_EFFECT(K100_JELLYBEAN_RAINDROPS)
RGB_MATRIX_EFFECT(K100_DIGITAL_RAIN)
RGB_MATRIX_EFFECT(K100_TYPING_HEATMAP)
RGB_MATRIX_EFFECT(K100_REACTIVE_CROSS)
RGB_MATRIX_EFFECT(K100_REACTIVE_NEXUS)

#ifdef RGB_MATRIX_CUSTOM_EFFECT_IMPLS

/*
 * For the effects' colours and settings, and inside the guard rather than at the top
 * of the file: rgb_matrix.c includes this three times, and one of those is from
 * *inside* the enum of effect names. A header included there is a declaration
 * inside an enum body, which is what "expected identifier before 'enum'" means
 * when it comes out of a file that compiles perfectly well on its own.
 */
#include "k100.h"
#include "button_leds.h"
#include "effect_colours.h"
#include "follower_leds.h"
#include "rain_columns.h"
#include "layout_scale.h"
#include "key_events.h"

/*
 * The numbers the VIA menu's entries send.
 *
 * QMK numbers the effects a build compiles, in the order it includes them, and
 * the generated VIA definition carries those numbers as literals -- it cannot
 * ask the firmware. Adding an animation ahead of these, or reordering the
 * declarations above, moves them, and the app's entries would then select
 * whatever took their numbers. This stops the build instead, which is the only
 * moment at which both can still be put right.
 */
_Static_assert(RGB_MATRIX_CUSTOM_K100_RAINBOW == 2,
               "the VIA definition sends 2 for Rainbow; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_RAINBOW_SWEEP == 3,
               "the VIA definition sends 3 for Rainbow Sweep; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_LIGHTS_OFF == 4,
               "the VIA definition sends 4 for Off; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_PER_KEY == 5,
               "the VIA definition sends 5 for Per Key; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_REACTIVE == 6,
               "the VIA definition sends 6 for Reactive; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_REACTIVE_SPLASH == 7,
               "the VIA definition sends 7 for Reactive Splash; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_BREATHING == 8,
               "the VIA definition sends 8 for Breathing; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_STARLIGHT == 9,
               "the VIA definition sends 9 for Starlight; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_RAINDROPS == 10,
               "the VIA definition sends 10 for Raindrops; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_SPIRAL == 11,
               "the VIA definition sends 11 for Rainbow Spiral; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_PINWHEEL == 12,
               "the VIA definition sends 12 for Rainbow Pinwheel; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_OUT_IN == 13,
               "the VIA definition sends 13 for Rainbow Out-In; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_GRADIENT == 14,
               "the VIA definition sends 14 for Rainbow Gradient; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_JELLYBEAN_RAINDROPS == 15,
               "the VIA definition sends 15 for Jellybean Raindrops; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_DIGITAL_RAIN == 16,
               "the VIA definition sends 16 for Digital Rain; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_TYPING_HEATMAP == 17,
               "the VIA definition sends 17 for Typing Heatmap; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_REACTIVE_CROSS == 18,
               "the VIA definition sends 18 for Reactive Cross; regenerate it with tools/generate-qmk-layout.py");
_Static_assert(RGB_MATRIX_CUSTOM_K100_REACTIVE_NEXUS == 19,
               "the VIA definition sends 19 for Reactive Nexus; regenerate it with tools/generate-qmk-layout.py");

#include "effects/rainbows.inc"
#include "effects/off.inc"
#include "effects/breath.inc"
#include "effects/bar_animations.inc"
#include "effects/painted.inc"
#include "effects/scatter.inc"
#include "effects/chosen_colour.inc"
#include "effects/built_in_colours.inc"
#include "effects/followers.inc"
#include "effects/reactive.inc"
#include "effects/reactive_cross.inc"
#include "effects/heatmap.inc"

#endif // RGB_MATRIX_CUSTOM_EFFECT_IMPLS
