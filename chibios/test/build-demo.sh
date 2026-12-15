#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the LPC546xx demo, assembling everything it needs from upstream first.
#
# This repository carries only its own files. ChibiOS, ChibiOS-Contrib and NXP's
# device headers are other people's, and vendoring them would mean
# redistributing them and pinning them to whatever they happened to be on the
# day they were copied. So this script fetches them, drops this port into place,
# and builds -- which also means the build instructions cannot rot into
# something that no longer works, because they are the thing that runs.
#
#   nix develop .#firmware
#   chibios/test/build-demo.sh
#
# Downloads are cached in the work directory, so a second run is fast, and each
# is checked against chibios/test/downloads.sha256, so a given commit of this
# repository builds the same demo. Pass a directory to keep the tree somewhere
# you can poke at it:
#
#   chibios/test/build-demo.sh ~/lpc546xx-build
#
set -euo pipefail

# Upstream ChibiOS rather than QMK's forks, because upstream is where the port is
# headed. Commits on the stable_21.11.x and chibios-21.11.x branches; moving them
# means listing the new downloads in downloads.sha256.
chibios_ref=e209b17cdf7ed9b118fd87863ca92db852b151b3
contrib_ref=8543dc51196de306df32d7d166a98c7ed6c6d5c9
# The last mcux-sdk commit that changed devices/LPC54605 or devices/LPC54628.
nxp_ref=2e1294859a258352db3517083bad1a277ad5544f
# Which board to build for. The default is a bare LPC54605, the part in the
# keyboard; LPCXPRESSO54628 is the devboard recommended as the first target,
# and building both is what keeps the port from quietly depending on one.
#
#   BOARD=LPCXPRESSO54628 chibios/test/build-demo.sh
# Which clock configuration. FRO is 48 MHz straight from the on-chip
# oscillator with no PLL, which is what a first bring-up should use; PLL is
# 180 MHz, which is what the stock keyboard firmware runs at. Both are built,
# because the PLL path is otherwise never compiled.
clock="${CLOCK:-FRO}"
case "$clock" in
  FRO) clockdefs= ;;
  PLL) clockdefs="-DLPC_MAINCLKSELB=LPC_MAINCLKSELB_PLL" ;;
  *) echo "unknown CLOCK: $clock" >&2; exit 2 ;;
esac

board="${BOARD:-GENERIC}"
case "$board" in
  GENERIC)          part=LPC54605; cpu=CPU_LPC54605J512ET100; boarddir= ;;
  LPCXPRESSO54628)  part=LPC54628; cpu=CPU_LPC54628J512ET180
                    boarddir=os/hal/boards/LPCXPRESSO54628 ;;
  *) echo "unknown BOARD: $board" >&2; exit 2 ;;
esac

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/.." && pwd)"
root="$(cd "$here/../.." && pwd)"
work="${1:-$(mktemp -d)}"
mkdir -p "$work"
work="$(cd "$work" && pwd)"

echo "work directory: $work"

cache="$work/cache"
source "$root/tools/fetch-checked.sh"

fetch() {
    fetch_checked "$1" "$2" "$cache" "$here/downloads.sha256"
}

echo "fetching ChibiOS ${chibios_ref:0:12} and ChibiOS-Contrib ${contrib_ref:0:12}"
fetch "https://github.com/ChibiOS/ChibiOS/archive/$chibios_ref.tar.gz" \
      "chibios-$chibios_ref.tar.gz"
fetch "https://github.com/ChibiOS/ChibiOS-Contrib/archive/$contrib_ref.tar.gz" \
      "chibios-contrib-$contrib_ref.tar.gz"

# NXP's device headers, startup and the per-part feature list. Fetched for the
# same reason as above: they are NXP's to distribute, not this project's.
echo "building for $board, part $part, clock $clock"
echo "fetching the NXP $part device headers (${nxp_ref:0:12})"
nxp=https://raw.githubusercontent.com/nxp-mcuxpresso/mcux-sdk/$nxp_ref/devices/$part
nxp_headers="nxp-$nxp_ref/$part"
for f in fsl_device_registers.h $part.h ${part}_features.h \
         system_$part.h system_$part.c; do
    fetch "$nxp/$f" "$nxp_headers/$f"
done

chibios="$work/ChibiOS"
contrib="$work/ChibiOS-Contrib"

# Both trees are rebuilt from their tarballs every run, because both get patched
# and a second apply fails. The tarballs themselves stay cached, so this costs
# an extract rather than a download.
unpack "$cache/chibios-$chibios_ref.tar.gz" "$chibios"
unpack "$cache/chibios-contrib-$contrib_ref.tar.gz" "$contrib"

echo "applying the ChibiOS-Contrib patches"
"$repo/patches/apply-series.sh" "$contrib" contrib

# The demo's chconf.h turns the DWT off and supplies the realtime counter itself, so
# this build is where the ChibiOS-proper patches are compiled -- the register checks
# cannot reach them, and a patch nothing compiles rots against a newer ChibiOS
# without saying so.
echo "applying the ChibiOS-proper patches"
"$repo/patches/apply-series.sh" "$chibios" chibios

# Beside LPC11Uxx.h, which is where ChibiOS-Contrib already keeps an NXP device
# header. This is the path a build that cannot fetch anything has to take -- so
# it is the one exercised here, in preference to NXP_SDK_DEVICE_DIR.
echo "vendoring the NXP $part headers into the Contrib tree"
mkdir -p "$contrib/os/common/ext/CMSIS/LPC/$part"
cp "$cache/$nxp_headers/"* "$contrib/os/common/ext/CMSIS/LPC/$part/"

echo "placing the LPC546xx port"
cp -r "$repo/os/hal/ports/LPC/LPC546xx" "$contrib/os/hal/ports/LPC/"
cp -r "$repo/os/common/startup/ARMCMx/devices/LPC546xx" \
      "$contrib/os/common/startup/ARMCMx/devices/"
cp "$repo/os/common/startup/ARMCMx/compilers/GCC/ld/"*.ld \
   "$contrib/os/common/startup/ARMCMx/compilers/GCC/ld/"
cp "$repo/os/common/startup/ARMCMx/compilers/GCC/mk/"*.mk \
   "$contrib/os/common/startup/ARMCMx/compilers/GCC/mk/"
cp -r "$repo/demos/LPC/LPC54605_GENERIC" "$contrib/demos/LPC/"
mkdir -p "$contrib/os/hal/boards"
cp -r "$repo/os/hal/boards/LPCXPRESSO54628" "$contrib/os/hal/boards/"

echo "building"
make -C "$contrib/demos/LPC/LPC54605_GENERIC" \
    CHIBIOS="$chibios" \
    CHIBIOS_CONTRIB="$contrib" \
    ${boarddir:+BOARDDIR="$contrib/$boarddir"} \
    PARTDEFS="-D$cpu -D$part $clockdefs" \
    LPC_PART="$part" \
    "${@:2}"

elf="$contrib/demos/LPC/LPC54605_GENERIC/build/ch.elf"
echo
echo "ok: the port builds and links"
echo

# Two properties of the linked image that no source file can assert, because the
# linker decides them. Shared with the QMK build, which needs the same ones.
# --allow-dwt: this demo targets a devboard, whose debug block works, so it keeps
# ChibiOS's stock cycle counter. The keyboard cannot, and its build checks that.
python3 "$root/tools/check-firmware-image.py" "$elf" --allow-dwt

# The self-test structure exists only to be read by a debugger, so nothing in
# the program references it -- which means link-time optimisation will remove it
# unless it is marked used, and did exactly that once. Checked here because the
# failure is silent: the firmware still builds and runs, and the answers it
# exists to report are simply not in the image.
if ! arm-none-eabi-nm "$elf" | grep -qE ' [BbDd] selftest$'; then
    echo "selftest structure    FAIL   not in the image -- has it lost its used attribute?"
    exit 1
fi
echo "selftest structure       ok   $(arm-none-eabi-nm -S "$elf" \
    | awk '$4 == "selftest" { printf "at 0x%s, %d bytes", $1, strtonum("0x" $2) }')"

echo
arm-none-eabi-size "$elf"
echo
echo "elf: $elf"
