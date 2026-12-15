<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# USB on the LPC54605

The keyboard enumerates at 480 Mbit/s with its three HID interfaces bound: the keyboard, VIA's
raw HID interface and QMK's shared interface. The VIA application configures it over the
control endpoint. This document lists the faults found on the way, in the shared LPC USB driver
and in this port, with the fix and the patch for each. Anyone bringing up a USB device on this
family will meet the same driver faults.

## Method

Each register reading was taken over SWD from both this firmware and Corsair's, on the same
unit: run one firmware, halt it, read the registers, run the other, read the same registers,
compare. `swd/fault-report.sh --peek` and `swd/run-from-ram.sh --peek` do the reading; neither
writes to flash.

Running from SRAM gives the same results as running from flash through the boot ROM and
Corsair's bootloader. This was checked by flashing the firmware and halting it: same USB PLL
state, same `PDRUNCFG[1]`, same `DEVCMDSTAT`.

## The controller

The K100 is wired to `USBHSD`, the high-speed device controller at `0x40094000`, not `USB0`, the
full-speed one at `0x40084000`. Three facts show it:

- the stock application references `0x40094000` and never `0x40084000`;
- the keyboard negotiates high speed on every connect;
- the stock vendor endpoints are 1024 bytes, and full-speed interrupt endpoints stop at 64.

A port that brings up `USB0` initialises a controller whose pins go nowhere. It reports nothing
wrong and never enumerates. Both are the same NXP IP with identical register offsets for
everything the shared ChibiOS driver touches. What differs:

| | `USB0` | `USBHSD` |
| --- | --- | --- |
| `EPLISTSTART` | whole address, 256-aligned | bits 8–19 programmable, **20–31 fixed** |
| `DATABUFSTART` | high bits only (one 4 MB region) | whole 32-bit address |
| Endpoint list may live in | any reachable SRAM | **only the 1 MB window at `0x40100000`** |
| Clock gates | `USB0D`, `AHBCLKCTRL1` bit 25 | `USB1D` + `USB1RAM`, **`AHBCLKCTRL2`** bits 5, 6 |
| PHY power | `PDEN_USB0_PHY`, bit 21 | `PDEN_USB1_PHY` bit 0, `PDEN_USB1_PLL` bit 1, both in `PDRUNCFG1` |
| Interrupt | `USB0_IRQn` 28 → `VectorB0` | `USB1_IRQn` 47 → `VectorFC` |
| Logical endpoints | 5 | 6 |
| Endpoint entry split | 16-bit buffer offset, 10-bit length | 11-bit buffer offset, 15-bit length |

The fixed `EPLISTSTART` field puts the endpoint list in the dedicated 8 KB USB SRAM.
`lpc_registry.h` uses 2 KB of it from `0x40100000`; the stock firmware puts its list at
`0x40100a00`, `EPLISTSTART` at `0x40100b00` and `DATABUFSTART` at `0x40100b80`.

NXP's header names many bits without the register index. Bits 5 and 6 of `AHBCLKCTRL0` are
`SRAM2` and `SRAM3`; bits 0 and 1 of `PDRUNCFG0` are not the USB PHY and PLL. Take the index from
NXP's drivers: `kCLOCK_Usbd1 = CLK_GATE_DEFINE(AHB_CLK_CTRL2, 5)`,
`kPDRUNCFG_PD_USB1_PHY = MAKE_PD_BITS(PDRCFG1, 0U)`.

## Bring-up order

`lpc_usb_clock_init()` in `chibios/os/hal/ports/LPC/LPC546xx/lpc546xx_usb.c`, in this order:

1. Gate the `USB1D` clock off.
2. Power VD5 (`PDRUNCFG0` bit 28), the supply of both USB PHYs, and wait (bounded) for bit 9 of
   the undocumented word at `0x40020054`. Corsair's `POWER_SetUsbPhy` at `0x0002d0f8` does the
   same; the address is not in NXP's header.
3. Wait about 50 µs.
4. Gate `USB1D`, then `USB1RAM`, on.
5. Power the transceiver (`PDRUNCFG1` bit 0) last. Corsair's code at `0x00022940` and NXP's
   `CLOCK_EnableUsbhs0DeviceClock` both end this way.
6. Route the port to the device controller: clock the host controller (`USB1H`), wait (bounded)
   for `USB1CLKSTAT.HOST_NEED_CLKST` to clear, write `PORTMODE.DEV_ENABLE`, gate the host clock
   off again. Read from Corsair's code at `0x000128ec`; none of it is in NXP's SDK.

The bootloader hands over with the transceiver off. Halted at the stock application's entry,
`0x00012568`, `DEVCMDSTAT` reads `0x00400800` with `VBUS_DEBOUNCED` clear and `PDRUNCFG1` bit 0
set. The application has to power it itself.

`lpc_usb_power_off()` does nothing on purpose: this port cannot repeat the voltage-domain
sequence, so powering the PHY down would leave USB dead until the next reset.

The clock is the 48 MHz FRO. Corsair clocks USB from the USB PLL on the 12 MHz crystal (also
48 MHz); switching this firmware to that PLL before USB init changed nothing.

## Faults in this port

### The port was routed to the host controller

- **Symptom.** The controller accepted `DEV_EN` and `DCON`, and the host saw nothing at all: no
  descriptor read, no error, nothing in the kernel log.
- **Cause.** This part has one high-speed port and two controllers behind it. `PORTMODE.DEV_ENABLE`
  (bit 16 of `0x400A3050`, in the host controller's block) decides which one the port reaches,
  and out of reset it is the host. `PORTMODE` cannot be written while the host block is
  unclocked, which is why the stock firmware turns that clock on for the one write.
- **Fix.** Step 6 of the bring-up order.

Before the fix, against the stock firmware:

| `USBHSD` register | Corsair | this firmware |
| --- | --- | --- |
| `DEVCMDSTAT` | `0x10813090` | `0x00410880` |
| → `DEV_ADDR` | 16, assigned by the host | 0 |
| → `DEV_EN`, `DCON` | set | set |
| → `VBUS_DEBOUNCED` | **set** | **clear** |
| `INFO` frame number | counting | 0 |
| `INTSTAT` | `0x40000008` | `0x00000000` |
| `USB1CLKSTAT` (SYSCON) | `0x1` | `0x3`, `HOST_NEED_CLKST` stuck |

After it, with nothing else changed: `DEVCMDSTAT 0x1283088e` (address assigned, VBUS set),
`INFO 0x02003212` (frame counter moving), and the host logged a new high-speed device.

`host_presence.c` relies on the `INFO` frame number behaving as this table shows: it counts while
a host sends frames and stands still when the controller does not see a bus.

### Power bits written to the wrong register

The transceiver and PLL power bits were written to `PDRUNCFG0` instead of `PDRUNCFG1`. That
powered two unrelated blocks and left the PHY off. Fixed in `lpc546xx_usb.c`.

### Gates and transceiver power in the wrong order

The port powered the transceiver first and clocked the controller afterwards, the reverse of
both Corsair's code and NXP's SDK. Fixed (step 4 before step 5). It was not what kept USB off
the bus.

## Faults in the shared LPC USB driver

The driver in ChibiOS-Contrib was written for the full-speed LPC11Uxx controller. The patches are
in `chibios/patches/`, applied in the order `series` lists. `chibios/patches/README.md` explains
`0001`, the seam through which a family supplies clocking, power and endpoint memory.

| Patch | Symptom | Cause | Fix |
| --- | --- | --- | --- |
| `0003-bound-usb-controller-waits` | `usbStart()` can hang with nothing in place to report it | unbounded waits on `EPSKIP` and the setup buffer | each wait gives up after `USB_EPSKIP_SPINS` |
| `0004-usb-reset-before-irq` | null dereference in the handler on a bus with a host | the interrupt was enabled before `usb_lld_reset()` installed the endpoint list and EP0 configuration | reset first, then enable the vector |
| `0005-eplist-size-from-controller` | the controller acts on whatever the first endpoint buffer contains | the list was sized for 5 logical endpoints; `USBHSD` has 6, so the sixth endpoint's entries sat under the first buffer | `LPC_USB_EPLIST_ENTRIES` (24 here) |
| `0006-eplist-buffer-base` | buffer addresses point outside endpoint memory | `USBHSD` takes a full 32-bit `DATABUFSTART`, so an entry holds an offset from it, not address bits 21:6 | `LPC_USB_EPLIST_ADDR_BASE` |
| `0009-eplist-nbytes-position` | `SET_ADDRESS` works, then `device descriptor read/all, error -75` (`EOVERFLOW`) | length written at bit 16, read by the controller at bit 11, so 32 times too long; zero-length transfers survive | `LPC_USB_EPLIST_NBYTES_POS` 11, `_BITS` 15; split from TinyUSB's driver for this IP |
| `0010-devcmdstat-latched-bits` | connect, suspend, reset and SETUP events lost | `DEVCMDSTAT` written with `\|=`, which writes the write-one-to-clear bits back as ones; `DSUS_C` was also never acknowledged | `usb_lld_devcmdstat_write()` masks the latched bits; Corsair's code masks with `bic #0xef000000` before every write |
| `0012-endpoint-memory-granules` | one endpoint refuses every packet | two endpoints got the same buffer: the allocator advanced by the bytes asked for, and a zero-size reservation did not advance at all | every reservation takes whole 64-byte granules, at least one |
| `0013-completed-out-transfer-is-not-an-error` | an interrupt OUT endpoint answers exactly once | a completed OUT transfer raised STALL, which halts the endpoint until the host clears it; EP0 was exempt, so the LED report worked | leave the entry inactive, so the endpoint NAKs until re-armed |
| `0014-disable-endpoints-with-entry-bits` | endpoints stay enabled, pointing two granules below their buffer | `usb_lld_disable_endpoints()` used ChibiOS's status enum (`EP_STATUS_ACTIVE` 2) as entry bits | use `EPLIST_ENTRY_ACTIVE` and `EPLIST_ENTRY_DISABLE` |
| `0015-clearing-a-halt-resets-the-toggle` | packets not taken after a halt is cleared, with every register looking right | the data toggle was not reset to DATA0, as the specification requires | set `EPLIST_ENTRY_TOGGLE_RESET` on clear |
| `0016-endpoint-zero-states-and-serve-order` | the USB interrupt crashed in `memcpy` (imprecise bus fault) while a hub switched the keyboard between two hosts; recorded twice by the fault log | EP0 kept its IN and OUT state in one union, the OUT bit was served before the IN bit, and an empty status packet was taken as 64 bytes, so 64 bytes were copied into a descriptor in flash | separate IN and OUT state, IN served first, a bit served only while a transfer is started, SETUP only on EP0 |

`chibios/test/test-usb-interrupt.sh` runs the handler on the host against memory mapped at the
controller's addresses and covers the `0016` crash. The fix has not yet been watched on the
keyboard switching between hosts.

The other patches in `series` (`0002`, `0007`, `0008`, `0011`) are kernel and timer fixes; see
`chibios/patches/README.md` and `docs/scheduler-stall.md`.

## The interrupt OUT endpoint never gives the host an acknowledgement

VIA's raw HID interface was the first on this driver to need an OUT endpoint. With `0013` to
`0015` applied, the keyboard receives each packet and answers it, and the host still fails every
write with `ETIMEDOUT` or `EPROTO`.

What was measured:

- Driver counters show one interrupt and 32 bytes per write, and a reply queued on the IN
  endpoint.
- `EPTOGGLE` is 0 after a restart and `0x60` after one exchange (bit 6 is this endpoint), so
  the keyboard advanced its toggle.
- Setting the entry's toggle-reset bit over SWD makes the next exchange work. The host is still
  at DATA0 and never accepted an acknowledgement.

Ruled out, each on the running keyboard:

- **The host HID path.** usbdevfs transfers with the kernel driver detached fail the same way.
- **The arming size.** 64 bytes instead of 32 changes nothing.
- **A shared buffer.** Pointing the OUT endpoint at an unused buffer changes nothing (the shared
  buffer was a real fault, fixed by `0012` and `0014`).
- **The endpoint type.** Corsair declare their vendor OUT endpoint as interrupt too, at 1024
  bytes, and ckb-next writes to it.
- **The endpoint number.** With `USB_ENDPOINTS_ARE_REORDERABLE`, OUT on the same number as its
  IN endpoint, as Corsair do, behaves identically.
- **Double buffering.** Corsair's bootloader runs with `EPBUFCFG = 0x0ffc`. Setting it for this
  endpoint with its second buffer entry armed, before the firmware received anything, changes
  nothing.
- **The unused direction.** Enabling the disabled IN entry of the OUT endpoint's number changes
  nothing.
- **`LPM_SUP`.** Corsair clear it before configuring; clearing it here changes nothing.
- **Bulk endpoints.** With `RAW_EPSIZE` 512 and both vendor endpoints declared bulk, the host
  never configures the device. A HID interface may not have bulk endpoints.

The handshake the device sends (ACK, NAK, NYET, STALL or nothing) is reported by neither the
controller nor the host. `usbmon` records URB completions, so it shows the same error code.
Seeing the handshake needs a hardware analyser on the bus.

## VIA over `SET_REPORT`

A control transfer carrying data works on this keyboard: it is how the host sends the lock-light
report. When a HID interface has no OUT endpoint, Linux sends an output report as `SET_REPORT`
on endpoint zero.

So the vendor interface declares no OUT endpoint. `RAW_HID_NO_OUT_ENDPOINT` in `config.h`, with
`qmk/patches/0004-raw-hid-without-an-out-endpoint.patch`, drops it from the descriptor and
accepts `HID_REQ_SetReport` for that interface. No interface has an OUT endpoint. The host side
needs no change: tools write to the hidraw node as usual.

The report is queued in the request callback and handed to `raw_hid_receive()` from the main
loop, because on a VIA build that call reads and writes EEPROM.

### The queue, and the reply-behind fault

The first version held one report. A burst of 576 exchanges that waited for each answer worked.
The VIA application does not always wait, and with one buffer:

- a second report arriving before the main loop took the first overwrote it;
- the buffer was cleared at the next SETUP, so a waiting report could be zeroed, and command
  zero is unknown to QMK, which answers `ff`.

Either puts the host one reply behind for the rest of its session. Every answer was correct and
one question late (`8 3 3` answered with `8 3 1 ff`), and the application gave up after its
retries.

The fix is a ring of eight slots (`RAW_SET_REPORT_SLOTS`) drained in a loop, as an OUT endpoint
would be. An arriving report never touches a waiting slot; when the ring is full, the newest
report is dropped. `tools/via-sequence.py --pipeline` sends six commands without reading in
between and reproduces the fault:

```
$ python3 tools/via-sequence.py --pipeline
6 commands, 4 replies
```

`tools/k100_via.py` and `tools/k100_stored.py` check that each reply echoes its command, so a
host-side reader cannot fall behind the same way.

Proven over the ordinary HID path, which the VIA application uses:

```
VIA on /dev/hidraw14, protocol 0x000d
layer 0 row 7 col 2: 0x700b          the Windows lock key, as the EEPROM has it
layer 1 row 7 col 0: 0x0001 -> 0x0004 -> read back 0x0004 -> 0x0001
```

## Tried and reverted: `USBCLKADJ`

NXP's FRO path sets `FROCTRL.USBCLKADJ`, which trims the FRO against USB start-of-frame timing.
Set on this keyboard without USB traffic, `FREQTRIM` fell from `0xaf` to `0x00` within seconds;
that is the trim for the oscillator the whole part runs from. It brought no benefit, so it is
not set. A normal boot restores `FROCTRL` to `0x40af178a`. `HSPDCLK` is already set at handover,
in both firmwares.

## Locking the USB PLL

Not used by this port, kept for anyone who switches to it. The USB PLL locks only with the analog
domains powered, and `USBPLLCTRL` only keeps a value written while the PLL is powered down.
Verified on hardware:

```
PDRUNCFGCLR[0] = 0x04500200   analog domains up (VD2_ANA, WDT_OSC, SYS_PLL, VD3)
PDRUNCFGCLR[1] = 0x08         crystal oscillator up
SYSOSCCTRL     = 0x00000000   crystal, 1-20 MHz, no bypass
PDRUNCFGSET[1] = 0x02         USB PLL down, to configure it
USBPLLCTRL     = 0x00000d3f   MSEL 63, PSEL 1, NSEL 3: 48 MHz from 12 MHz
PDRUNCFGCLR[1] = 0x02         USB PLL up
                              wait for USBPLLSTAT bit 0
USB1CLKDIV     = 0
USB1CLKSEL     = 2
```

The crystal is 12 MHz: the system PLL decodes to M=15, N=1, P=1 with the core at 180 MHz, the
part's maximum.
