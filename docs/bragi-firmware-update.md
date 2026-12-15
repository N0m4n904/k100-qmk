# Bragi: operating modes and firmware update

Corsair's Bragi protocol as the K100 speaks it: commands, framing, the Linux transport, operating
modes and the firmware upload. `tools/k100-bragi` implements it. The constants come from
Corsair's web firmware updater bundle (`corsair.com/firmware-updater/assets/index.*.js`), which
ships a Bragi client with named enums, cross-checked against ckb-next's `bragi_proto.h`. Byte
positions were checked on the keyboard.

Use the bundle for meaning and ckb-next for byte positions: the bundle documents a newer protocol
generation whose arguments sit one byte further along.

Only Corsair's firmware and bootloader speak Bragi. This project's firmware does not;
`k100-bragi` recognises it by its USB descriptor.

## Command opcodes

| Corsair name | Value | ckb-next name |
| --- | --- | --- |
| `SET` | `1` | `BRAGI_SET` |
| `GET` | `2` | `BRAGI_GET` |
| `UNBIND_BUFFERS` | `5` | `BRAGI_CLOSE_HANDLE` |
| `WRITE_BUFFER_BEGIN` | `6` | `BRAGI_WRITE_DATA` |
| `WRITE_BUFFER` | `7` | `BRAGI_CONTINUE_WRITE` |
| `READ_BUFFER` | `8` | `BRAGI_READ_DATA` |
| `DESCRIBE_BUFFER` | `9` | `BRAGI_PROBE_HANDLE` |
| `OPEN_FILE` | `13` | `BRAGI_OPEN_HANDLE` |
| `RESET_TO_DEFAULTS` | `15` | |
| `APPLY_FIRMWARE` | `16` | |
| `PAIRING_CONTROL` | `17` | |
| `PING` | `18` | |
| `APPLY_FIRMWARE_EXTENDED` | `22` | |
| `HOST_SOFTWARE_SESSION_CONTROL` | `27` | |

The K100 manifest asks for `apply-extended`, so this board uses `APPLY_FIRMWARE_EXTENDED` (22).

## Framing

The vendor interface declares no Report ID, so its reports are unnumbered. `0x08` (ckb-next's
"magic") is the first payload byte, and a HID API that wants a report-id byte gets `0x00` in
front of it.

Reports are padded to the endpoint size: **1024** bytes in the application (`USES_BRAGI_JUMBO`,
ckb-next's `BRAGI_JUMBO_SIZE`), **64** in the bootloader.

The bundle's `getHeaderLayout()` picks a four-byte header at Bragi protocol version 1.5 and a
two-byte header otherwise. The K100 is the older generation and uses the two-byte layout.
`k100-bragi` sets it rather than probing: `USB_VID` and `USB_PID` read back as `0x1b1c` and
`0x1b7c` at response offset 3.

## Linux transport

Only usbdevfs works. `k100-bragi` (`transport.rs`) opens `/dev/bus/usb/<bus>/<dev>`, detaches the
kernel driver from all three interfaces, claims them and uses `USBDEVFS_BULK` on OUT `0x01` and
IN `0x82`. Interfaces are released and the driver reattached when the handle is dropped. Typing
pauses while the interfaces are claimed; claiming fewer than all three did not work.

The application's interfaces:

| Interface | Descriptor | Endpoints |
| --- | --- | --- |
| 0 | Generic Desktop / Keyboard, report IDs 1-3 | `0x81` IN, 16 B |
| 1 | vendor page `0xFF42` usage `0x01`, 1024 B in and out, unnumbered | `0x82` IN, `0x01` OUT, 1024 B |
| 2 | vendor page `0xFF42` usage `0x02`, 64 B in only | `0x83` IN, 64 B |

Interface 1 is the Bragi command interface.

### What does not work

- **hidraw.** Every write to interface 1 fails with `ETIMEDOUT`, at 4 to 1024 bytes, with and
  without a report-id byte, before and after a power cycle. Writes to interfaces 0 and 2 report
  success and do nothing (they have no OUT endpoint, so the kernel sends `SET_REPORT`).
  `tools/probe-hidraw.py` reproduces it.
- **hidapi's libusb backend.** Fails the same way and reports every error as
  `hid_error is not implemented yet`. Building with `-DDETACH_KERNEL_DRIVER` changed nothing.
- **Corsair's web updater on Linux.** Chromium's WebHID writes through hidraw, so every command
  fails with `NotAllowedError: Failed to write the report`, also with the hidraw nodes granted
  through `udev/99-corsair-k100.rules`. An official update through Corsair's tooling needs
  Windows. The page labels its commands, which confirms `PING` 18, `GET` 2 and
  `OPERATING_MODE` 3.

Why hidraw is rejected is not known. ckb-next also avoids it (`src/daemon/usb_linux.c`).

### Root is not needed

The usbfs node carries an ACL that grants the logged-in user `rw`, as OpenRGB's and ckb-next's
udev rules arrange. `USBDEVFS_DISCONNECT` detaches the kernel driver without root; writing to
`/sys/bus/usb/drivers/usbhid/unbind` would need it. `udev/README.md` has the rules.

### The wedged endpoint

The command endpoint can stop answering: opening and claiming succeed, then every transfer on
`0x01` times out while the keyboard keeps typing. It happened right after Corsair's web updater
had fired five failed retries per command at it, so a failed HID client is enough to cause it.

- A replug clears it. **Replug before a Bragi session**, and run nothing else against the
  keyboard first.
- `k100-bragi reset` sends a USB port reset (`USBDEVFS_RESET`), which also clears it, and reads
  the mode back. It does not drop VBUS, so it does not replace a replug in every case.

## Request layouts

A command's arguments start at **byte 2**, right after the magic and the command. A property is
the first argument, as a 16-bit little-endian value (`BRAGI_PROTOCOL_VERSION` is 261 and would not
fit in a byte).

| Command | Wire bytes |
| --- | --- |
| `PING` | `08 12` |
| `GET` | `08 02 <prop16>` |
| `SET` | `08 01 <prop16> <value…>` |
| `OPEN_FILE` | `08 0D <handle> <fileId16>` |
| `UNBIND_BUFFERS` | `08 05 <count> <handle>` |
| `WRITE_BUFFER_BEGIN` | `08 06 <handle> <total32> <data…>` |
| `WRITE_BUFFER` | `08 07 <handle> <data…>` |
| `DESCRIBE_BUFFER` | `08 09 <handle>` |
| `READ_BUFFER` | `08 08 <handle>` (no offset; the device walks the buffer) |

The bundle's layout, with the payload one byte later, is rejected:

```
SET OPERATING_MODE -> HOST_CONTROLLED
  08 01 03 02 00 00 00     value right after the property byte   INVALID_STATE(3)
  08 01 03 00 02 00 00     value after the 16-bit property       SUCCESS(0), mode changed

OPEN_FILE handle 1, file 0x22
  08 0D 01 22 00           args from byte 2                      SUCCESS(0)
  08 0D 00 01 22 00        args from byte 3                      INVALID_ARGUMENT_VALUE(1)
```

OpenRGB's `CorsairPeripheralV2Controller` uses the same magic and opcodes.

## Response layout

A reply does not start with the magic:

```
[0] 0x00            meaning unknown, not checked
[1] command echo    (0x02 for GET)
[2] status          (0x00 = SUCCESS)
[3..] payload
```

## The bootloader is a different device

Entering the bootloader changes the descriptors. The product id stays `1b1c:1b7c`, so `lsusb -d`
does not show the difference.

| | Application | Bootloader |
| --- | --- | --- |
| `bcdDevice` | the firmware's minor version | its own, `0x0a` for bootloader 0.10.45 |
| Interfaces | 3 | 2 |
| Vendor endpoints | `0x01` OUT, `0x82` IN | the same two |
| `wMaxPacketSize` | **1024** | **64** |

`bcdDevice` gives Corsair's running version without a command: `0x20` on 0.32.6, `0x23` on
0.35.288, `0x0a` in the bootloader.

**Size requests from the endpoint.** A 1024-byte request to the bootloader goes out as sixteen
64-byte packets, the bootloader never sees a whole report and answers nothing, while the OUT
transfer reports success. `k100-bragi` reads `wMaxPacketSize` from sysfs for each direction.

In the bootloader `GET FIRMWARE_VERSION` and `GET BOOTLOADER_VERSION` answer, `GET OPERATING_MODE`
returns `Bootloader`, and `GET HW_LAYOUT` returns `INVALID_STATE`.

## Versions

The payload is `major, minor, patch16-le`. From `parseFirmwareVersion` in the bundle:

```js
const major = n[3], minor = n[4];
const patch = (n.length > 6 && n[6] !== 0) ? n[5] + n[6] * 256 : n[5];
```

Reading the patch as one byte works up to 255: 0.35.288 (`0x120`) would read as 0.35.32.

## The mode round trip

Proven on the keyboard, writing nothing:

```
info             SelfOperated, firmware 0.32.6, bootloader 0.10.45, layout Iso, 1024-byte reports
enter-bootloader SelfOperated -> Bootloader
info             Bootloader, 64-byte reports, firmware 0.32.6 still reported
exit-bootloader  Bootloader -> SelfOperated, 1024-byte reports, firmware 0.32.6
```

`usbhid` is bound to all three interfaces afterwards, so the keyboard types.

- **Both directions re-enumerate**, so neither request gets a reply. Release the handle before
  reopening the device.
- **Appearing in sysfs is not being ready.** The device is listed before its endpoints carry a
  transfer. Wait for a successful command, not a successful open.

## Operating modes

```
RESERVED = 0, SELF_OPERATED = 1, HOST_CONTROLLED = 2, BOOTLOADER = 3, SLEEP = 4
```

Property `OPERATING_MODE` (3), ckb-next's `BRAGI_MODE`. ckb-next knows only 1 and 2.

- `SELF_OPERATED` is the power-on state. Buffer and file commands return `INVALID_STATE(3)` in it.
- `HOST_CONTROLLED` enables them. iCUE, ckb-next and `k100-color-oxide` all switch to it first.
  `k100-bragi files` takes host control and restores the previous mode afterwards.
- No session is needed: the bundle requires `HOST_SOFTWARE_SESSION_CONTROL` only at protocol 1.5.

## Files on this keyboard

Opening handle 1 and unbinding it, in `HOST_CONTROLLED` mode:

| File ID | Name | Result |
| --- | --- | --- |
| `0x22` (34) | lighting, RGBRGB order (ckb-next's `BRAGI_RES_ALT_LIGHTING`) | **SUCCESS** |
| `0x01` (1) | lighting, RRRGGGBBB order | `INVALID_ARGUMENT_VALUE` |
| 36 | `PAIRED_SUBDEVICES_IDS` | `INVALID_ARGUMENT_VALUE` |
| 54 | `CONNECTED_SUBDEVICES_IDS` | `INVALID_ARGUMENT_VALUE` |

The failures are wireless concepts. **Always unbind**: while a handle is left bound, every
`OPEN_FILE` returns `INVALID_STATE(3)`.

### File ID enum

From `Ft` in the bundle:

| ID | Name |
| --- | --- |
| **3** | **`FIRMWARE`** |
| 5 | `PAIRING_ID` |
| 6 | `WIRELESS_ENCRYPTION_KEY` |
| 18 | `SECONDARY_CHIP_FIRMWARE` |
| 20 | `BLUETOOTH_DEVICE_ADDRESS` |
| 36 | `PAIRED_SUBDEVICES_IDS` |
| 53 | `PAIRING_ID_V2` |
| 54 | `CONNECTED_SUBDEVICES_IDS` |
| 59 | `SCREEN_MODULE_FIRMWARE` |
| 60 | `DIAL_MODULE_FIRMWARE` |

There is no bootloader file ID, so the bootloader cannot be overwritten through this interface.
`k100-bragi` opens `FIRMWARE` only to flash or to read the firmware back (`read-firmware`).

## Status codes

From the bundle's enum:

| Code | Name |
| --- | --- |
| 0 | `SUCCESS` |
| 1 | `INVALID_ARGUMENT_VALUE` |
| 2 | `INSUFFICIENT_BUFFER_SIZE` |
| 3 | `INVALID_STATE` |
| 4 | `COMMAND_NOT_SUPPORTED` |
| 5 | `PROPERTY_NOT_SUPPORTED` |
| 6 | `INVALID_DEVICE_ADDRESS` |
| 7 | `HARDWARE_ERROR` |
| 9 | `INVALID_OPERATION` |
| 10 | `INVALID_FIRMWARE_FILE` |
| 15 | `MALFORMED_REPORT` (from an earlier list; not in the bundle's enum, decoded by `k100-bragi` anyway) |

## Values read from the keyboard

Before it was updated, on Corsair's 0.32.6:

| Property | Raw reply | Meaning |
| --- | --- | --- |
| `USB_VID` (0x11) | `00 02 00 1c 1b` | `0x1b1c` |
| `USB_PID` (0x12) | `00 02 00 7c 1b` | `0x1b7c` |
| `FIRMWARE_VERSION` (0x13) | `00 02 00 00 20 06` | 0.32.6 |
| `BOOTLOADER_VERSION` (0x14) | `00 02 00 00 0a 2d` | 0.10.45 |
| `OPERATING_MODE` (0x03) | `00 02 00 01` | `SELF_OPERATED` |
| `HWLAYOUT` (0x41) | `00 02 00 02` | ISO |

ckb-next's `device_bragi.c` records a K100 at "fw 0.32.6, bld 0.10.45". `HWLAYOUT` returns
ckb-next's `LAYOUT_*` value directly (`LAYOUT_ISO = 2`), not zero-based. Different firmware and
bootloader versions on one device confirm the bootloader is a separately versioned region.

## Upload sequence

From `writeFile` in the bundle, as `k100-bragi flash` does it:

1. `OPEN_FILE` handle 1, file `FIRMWARE` (3). Non-zero status aborts.
2. `WRITE_BUFFER_BEGIN` with the total length as four little-endian bytes and the first chunk.
3. `WRITE_BUFFER` for each further chunk.
4. `UNBIND_BUFFERS`, then `APPLY_FIRMWARE_EXTENDED`.

The bundle sleeps 1 s after the begin and 500 ms after the unbind, and unbinds again on any
failure. The mode is `HOST_CONTROLLED` or `BOOTLOADER`, which the manifest both allows.

### The two chunk sizes

```
08 06 <handle> <total:4> <payload…>    overhead 7  ->  report - 7
08 07 <handle> <payload…>              overhead 3  ->  report - 3
```

| Report | First chunk | Every later chunk |
| --- | --- | --- |
| 64 (bootloader) | **57** | **61** |
| 1024 (application) | 1017 | 1021 |

The bundle reaches the same pair as `reportLength - 4 - 1 - v` and `reportLength - 1 - v`, with
`v = 2` for this protocol generation.

**The sizes must be exact.** Every report is padded to full length and nothing on the wire carries
its payload length, so the device takes each report as full. A chunk one byte short shifts the
rest of the image by one byte. `chunk_sizes` in `roundtrip.rs` is tested against both
arithmetics.

## Apply with checksum

`applyFirmwareExtended` sends ten bytes of arguments:

```
[0, 1, fileId16-le, imageType, checksumAlgorithm, checksum32-le]
```

The `1` is most likely a file count, since the plain form (16) starts with one.

The checksum is CRC-32/MPEG-2 (poly `0x04C11DB7`, init all ones, no reflection, no final XOR)
**over the whole image file, header included**. The CRC inside the container covers
`[0x04..EOF]` (`docs/firmware-format.md`), so the two values differ for the same file.

The manifest sets `reboot: true`, so a successful apply may get no reply. Only a reply with a
non-zero status is a failure. The bootloader checks nothing beyond the CRC.

What runs after the reboot is the real result:

- `SelfOperated` with a firmware version: Corsair's image was accepted and started.
- `Bootloader`: the image was programmed and not started.
- No Bragi answer and a new `bcdDevice`: this project's firmware is running.

`read-firmware` reads the image back with `DESCRIBE_BUFFER` and `READ_BUFFER`. 150908 bytes came
back identical to what was written.

## Manifest

From `/manifests/k100-rgb_1b1c_1b7c_manifest.json` (full text in `docs/firmware-format.md`):

```json
"apply-fw-timeout": 8000,
"img-fw-options": [{
  "type": "firmware",
  "command": "apply-extended",
  "checksum-validation": "crc32-mpeg2",
  "reboot": true,
  "operating-modes": ["host-controlled", "bootloader"]
}]
```

- Use the extended apply.
- A write is accepted in host-controlled mode as well as in the bootloader, and the updater
  prefers host-controlled. Entering the bootloader is not needed to flash Corsair's firmware.
- After an apply the device may be away for 8 s.

## Enumerations

Commands, file IDs, status codes and operating modes have their own sections. The rest:

```
ImageType: RESERVED=0 FIRMWARE=1 BOOTLOADER=2 FIRMWARE_WITH_BOOTLOADER=3
           SECONDARY_CHIP_FIRMWARE=4 SCREEN_MODULE_FIRMWARE=5 DIAL_MODULE_FIRMWARE=6
Checksum:  RESERVED=0 CRC32_MPEG2=1
```

There is no signature algorithm enum in the bundle.

## Properties

| Property | Value |
| --- | --- |
| `BRIGHTNESS` | 2 |
| `OPERATING_MODE` | 3 |
| `USB_VID` | 17 (`0x11`) |
| `USB_PID` | 18 (`0x12`) |
| `FIRMWARE_VERSION` | 19 (`0x13`) |
| `BOOTLOADER_VERSION` | 20 (`0x14`) |
| `HWLAYOUT` | 65 (`0x41`) |

The bundle also names `SECONDARY_CHIP_FIRMWARE_VERSION`, `SCREEN_MODULE_VERSION` and
`DIAL_MODULE_VERSION`; their values were not taken.

## How the updater enters the bootloader

```js
async setOperatingMode({mode, ...opts}) {
  if (mode < 1 || mode > 7) throw new Error("Operating mode must be between 1 and 7");
  return (await this.sendCommand(SET, OPERATING_MODE, [mode, 0, 0, 0], opts))?.payload ?? null;
}
```

On this keyboard that is `08 01 03 00 03`, padded: `SET`, property `OPERATING_MODE` (16-bit),
mode `BOOTLOADER`. The device re-enumerates instead of replying, so the updater sends it with
`expectResponse: false`. `k100-bragi enter-bootloader` sends it and confirms the mode after
re-enumeration.

## Getting back out

The updater goes `BOOTLOADER → SELF_OPERATED → HOST_CONTROLLED`, waiting for re-enumeration
between steps, and logs "Transitioning from bootloader to host controlled via self-operated
mode". `k100-bragi exit-bootloader` does the first step only and leaves the keyboard in its
power-on state.

Updater timings: `retries: 3`, `waitRequest: 50`, `waitResponse: 200`, `waitRepeat: 300` for mode
changes, and 20 s `disconnectWaitTimeMs` after an `apply-extended` reboot.

## Image types

`BOOTLOADER` (2) and `FIRMWARE_WITH_BOOTLOADER` (3) would replace the bootloader, which is the
recovery path. `ImageType::ensure_recoverable` in `k100-bragi` refuses both. Corsair's updater
refuses too, logging "Chip needs isp update which is not supported for now". See
`docs/recovery.md`, rule 1.

## Still unknown

- Byte 0 of a response.
- The numbers of the three version properties listed without one under Properties.
- Why hidraw writes to the Bragi interface are rejected.
- What leaves the command endpoint wedged.
- What `updateProtocolVersion` in the bundle tracks; the K100's firmware JSON declares
  `"protocol-version": "137"`.
