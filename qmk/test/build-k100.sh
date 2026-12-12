#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Builds QMK firmware for the K100, assembling everything it needs first.
#
# Same reasoning as chibios/test/build-demo.sh: this repository carries only its
# own files, so the build has to fetch QMK, QMK's ChibiOS forks and NXP's device
# headers, patch them, drop this port in and build. Written as a script rather
# than as instructions, it either works or fails -- prose would drift.
#
#   nix develop .#qmk
#   qmk/test/build-k100.sh [work-dir] [-- extra make args]
#   LDSCRIPT=LPC546xx_sram qmk/test/build-k100.sh [work-dir]
#   qmk/test/build-k100-variants.sh <work-dir>    # every configuration, each image kept
#
# Downloads are cached in the work directory, so a second run is fast, and each
# is checked against qmk/test/downloads.sha256, so a given commit of this
# repository builds the same image.
set -euo pipefail

# The patches in qmk/patches are written against this QMK release, by its tag
# and the commit the tag names. Moving it means rebasing them onto the new tree
# and listing the new downloads in downloads.sha256.
qmk_version=0.34.8
qmk_ref=ec8a1b6549a059cac1d284ec8b6377f63af75d05
# The last mcux-sdk commit that changed devices/LPC54605.
nxp_ref=2e1294859a258352db3517083bad1a277ad5544f
part=LPC54605
keyboard=corsair/k100
keymap=${KEYMAP:-default}

# Which memory layout to link for. The default is the real one: behind Corsair's
# bootloader, in flash. LDSCRIPT=LPC546xx_sram links an image that runs out of
# SRAM instead, for loading with a debugger and starting by hand -- which leaves
# nothing behind on the part and is how boot failures are chased without
# spending a flash sector on each attempt. A command-line variable beats the
# rules.mk assignment, which is what makes this work.
ldscript=${LDSCRIPT:-LPC546xx_app_at_64k}

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
work="${1:-$(mktemp -d)}"
mkdir -p "$work"
work="$(cd "$work" && pwd)"
cache="$work/cache"

echo "work directory: $work"

sums="$here/downloads.sha256"

download() {
    local url="$1" out="$2"
    [ -s "$out" ] && return 0
    mkdir -p "$(dirname "$out")"
    curl -fsSL -o "$out" "$url"
}

# Checked on every run, a cached copy included, by the name it is cached under.
fetch() {
    local url="$1" name="$2"
    download "$url" "$cache/$name"
    local expected
    expected="$(awk -v name="$name" '$2 == name { print $1 }' "$sums")"
    if [ -z "$expected" ]; then
        echo "error: $name is not listed in $sums" >&2
        return 1
    fi
    (cd "$cache" && echo "$expected  $name" | sha256sum --check --quiet)
}

# QMK pins its submodules to exact commits, and the branch heads are not those
# commits -- using a head gets a ChibiOS whose layout QMK's build does not
# expect, which surfaces as a missing chlib.h in completely unrelated code.
# Always resolve the pinned sha, as recorded at $qmk_ref.
pinned_sha() {
    local path="$1"
    local record="$cache/sha-$path-$qmk_ref.json"
    download "https://api.github.com/repos/qmk/qmk_firmware/contents/lib/$path?ref=$qmk_ref" \
             "$record"
    python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['sha'])" \
        "$record"
}

unpack() {
    local tarball="$1" dir="$2"
    rm -rf "$dir"
    mkdir -p "$dir"
    tar xzf "$tarball" -C "$dir" --strip-components=1
}

qmk="$work/qmk_firmware"

echo "fetching QMK $qmk_version ($qmk_ref)"
fetch "https://github.com/qmk/qmk_firmware/archive/$qmk_ref.tar.gz" \
      "qmk-$qmk_ref.tar.gz"
unpack "$cache/qmk-$qmk_ref.tar.gz" "$qmk"

# Only the submodules an ARM ChibiOS build reaches. lufa is in the list because
# QMK's ChibiOS USB stack borrows LUFA's HID class headers, which is not
# obvious until it fails.
declare -A repos=(
    [chibios]=ChibiOS
    [chibios-contrib]=ChibiOS-Contrib
    [printf]=printf
    [lufa]=lufa
)
for sub in chibios chibios-contrib printf lufa; do
    sha="$(pinned_sha "$sub")"
    echo "fetching lib/$sub at ${sha:0:12}"
    fetch "https://github.com/qmk/${repos[$sub]}/archive/$sha.tar.gz" \
          "$sub-$sha.tar.gz"
    unpack "$cache/$sub-$sha.tar.gz" "$qmk/lib/$sub"
done

echo "fetching the NXP $part device headers (${nxp_ref:0:12})"
nxp=https://raw.githubusercontent.com/nxp-mcuxpresso/mcux-sdk/$nxp_ref/devices/$part
nxp_headers="nxp-$nxp_ref/$part"
for f in fsl_device_registers.h $part.h ${part}_features.h \
         system_$part.h system_$part.c; do
    fetch "$nxp/$f" "$nxp_headers/$f"
done

contrib="$qmk/lib/chibios-contrib"

echo "applying patches"
"$repo/chibios/patches/apply-series.sh" "$contrib" contrib
git -C "$qmk" init -q .
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0001-mcu-selection-lpc546xx.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0002-main-loop-checkpoints.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0003-eeprom-lpc546xx.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0004-raw-hid-without-an-out-endpoint.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0005-lpc-pin-names-in-the-schema.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0006-via-eeprom-marker-is-not-a-date.patch"
git -C "$qmk" apply --whitespace=nowarn \
    "$repo/qmk/patches/0007-send-string-delay-tick.patch"

# ChibiOS proper, not Contrib. chibios/patches/README.md says why each patch exists.
"$repo/chibios/patches/apply-series.sh" "$qmk/lib/chibios" chibios

echo "placing the LPC546xx port into ChibiOS-Contrib"
cp -r "$repo/chibios/os/hal/ports/LPC/LPC546xx" "$contrib/os/hal/ports/LPC/"
cp -r "$repo/chibios/os/common/startup/ARMCMx/devices/LPC546xx" \
      "$contrib/os/common/startup/ARMCMx/devices/"
cp "$repo/chibios/os/common/startup/ARMCMx/compilers/GCC/ld/"*.ld \
   "$contrib/os/common/startup/ARMCMx/compilers/GCC/ld/"
cp "$repo/chibios/os/common/startup/ARMCMx/compilers/GCC/mk/"*.mk \
   "$contrib/os/common/startup/ARMCMx/compilers/GCC/mk/"

# QMK builds only against what it vendors, so the device headers go beside the
# LPC11Uxx.h that ChibiOS-Contrib already keeps there. They are BSD-3-Clause by
# their own SPDX identifier.
mkdir -p "$contrib/os/common/ext/CMSIS/LPC/$part"
cp "$cache/$nxp_headers/"* "$contrib/os/common/ext/CMSIS/LPC/$part/"

echo "placing the QMK platform support and the keyboard"
cp -r "$repo/qmk/platforms/chibios/vendors/LPC" "$qmk/platforms/chibios/vendors/"
cp -r "$repo/qmk/platforms/chibios/boards/GENERIC_LPC_LPC54605" \
      "$qmk/platforms/chibios/boards/"
cp "$repo/qmk/platforms/chibios/drivers/eeprom/"* \
   "$qmk/platforms/chibios/drivers/eeprom/"
cp -r "$repo/qmk/drivers/led/issi/." "$qmk/drivers/led/issi/"
mkdir -p "$qmk/keyboards/$keyboard"
cp -r "$repo/qmk/keyboards/$keyboard/." "$qmk/keyboards/$keyboard/"

# QMK names its own version with `git describe` in its tree, which a tarball
# does not have, and falls back to the build date. Committing what is about to
# be built and tagging it with the release gives describe that release, so
# QMK_VERSION says which QMK this is -- and the keyboard reports it to VIA.
# lib/ stays out: those are QMK's submodules, and the patch series makes one of
# them a repository of its own.
git -C "$qmk" add -A -- . ':(exclude)lib'
git -C "$qmk" -c user.name=k100-qmk -c user.email=build@localhost \
    -c commit.gpgsign=false commit -q -m "QMK $qmk_version with the K100 port"
git -C "$qmk" tag "$qmk_version"

echo "building $keyboard:$keymap, linked by $ldscript"
make -C "$qmk" "$keyboard:$keymap" MCU_LDSCRIPT="$ldscript" "${@:2}"

elf="$qmk/.build/$(echo "$keyboard" | tr / _)_$keymap.elf"
echo
echo "ok: QMK builds for the K100"
echo

# The same linker-decided properties the ChibiOS demo checks: the boot ROM image
# checksum, and the alignment, region and bus-reachability of the USB endpoint
# memory. All of them fail silently on hardware.
python3 "$repo/tools/check-firmware-image.py" "$elf"

echo
arm-none-eabi-size "$elf"
echo
echo "elf: $elf"
