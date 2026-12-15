#!/usr/bin/env python3
"""Watches the keyboard leave the bus and says what it came back as, and after how long.

Start it, then trigger the reset: Fn+Esc, VIA's Bootloader Jump, or a hang from
`tools/k100-fault-log.py --hang` in a build that has them. Fn+Esc forces a
watchdog reset, which leaves WDTOF set, and Corsair's bootloader keeps the
keyboard when it finds that flag; see docs/recovery.md.

    the keyboard comes back as the bootloader   it kept the keyboard
    the keyboard comes back as this firmware    the bootloader started it again
    the keyboard does not come back             nothing reached the bus in time
    the keyboard never leaves                   nothing reset

    python3 tools/watch-bootloader-route.py --seconds 60
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from k100_usb import (  # noqa: E402
    ABSENT,
    BOOTLOADER,
    is_ours,
    PRODUCT,
    VENDOR,
    device,
    identity,
    program,
)

# Enumeration takes far longer than this, so nothing that reaches the bus can
# slip between two polls -- and the gap is worth measuring, because a reset the
# firmware asked for is immediate where one the watchdog imposed is not.
INTERVAL = 0.02


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vid", default=VENDOR, help="USB vendor id, hex")
    parser.add_argument("--pid", default=PRODUCT, help="USB product id, hex")
    parser.add_argument("--seconds", type=float, default=60.0,
                        help="how long to wait for the attempt")
    args = parser.parse_args()

    before = identity(device(args.vid, args.pid))
    if before[0] == ABSENT:
        print(f"no {args.vid}:{args.pid} on the bus to watch.", file=sys.stderr)
        return 1

    # Refused rather than reported, because the question has no meaning from
    # anywhere else: the bootloader cannot hand itself to the bootloader, and
    # the stock application has Bragi and does not need this route.
    if not is_ours(before[0]):
        print(f"the keyboard is running {program(before[0])}, and this route "
              f"only exists in this project's firmware. Start it first.",
              file=sys.stderr)
        return 1

    print(f"running  bcdDevice {before[0]}  {before[1]}")
    print(f"trigger the reset now; watching for {args.seconds:.0f}s")

    deadline = time.monotonic() + args.seconds
    left_at = None

    while time.monotonic() < deadline:
        time.sleep(INTERVAL)
        now = identity(device(args.vid, args.pid))

        if left_at is None:
            if now[0] == ABSENT:
                left_at = time.monotonic()
                print("  left the bus")
            continue

        if now[0] == ABSENT:
            continue

        away = time.monotonic() - left_at
        print(f"  back after {away:.2f}s as bcdDevice {now[0]}  {now[1]}")

        if now[0] == BOOTLOADER:
            print("\nThe bootloader kept the keyboard. Write an image from here "
                  "with tools/k100-update.py.")
            return 0

        if is_ours(now[0]):
            print("\nThe bootloader started this firmware again.")
            return 1

        print(f"\nIt came back as {program(now[0])}, which is neither this "
              f"firmware nor the bootloader.")
        return 1

    if left_at is not None:
        print("\nIt left the bus and did not come back inside the window. "
              "Unplug both cables and plug them back in; if it still does not "
              "come back, hold B and L while plugging in. See docs/recovery.md.")
        return 1

    print("\nIt never left the bus, so nothing reset.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
