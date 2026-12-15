# K100 firmware distribution and image format

Where Corsair publish K100 firmware, what the image container looks like and how the bootloader
starts an application. Everything here was read from Corsair's public firmware storage and
checked by computation. `tools/fetch-firmware.py` downloads and verifies the images.

## Where official firmware lives

Corsair's web firmware updater (`corsair.com/firmware-updater`) names its backend in
`config.js`:

```js
API_URL: "https://www.corsair.com/firmware-storage/firmware/public/"
```

All endpoints are unauthenticated HTTP GETs:

| Endpoint | Returns |
| --- | --- |
| `mapping.json` | index of every supported device (82 entries) |
| `manifests/<slug>_<vid>_<pid>_manifest.json` | per-device capabilities |
| `fw/<package>.json` and `fw/<file>.zip` | firmware descriptors and packages |

The index entry for this board:

```json
{ "usb-vid": 6940, "usb-pid": 7036, "type": "keyboard", "model-name": "K100 RGB",
  "manifest-url":  "/manifests/k100-rgb_1b1c_1b7c_manifest.json",
  "firmware-url":  "/fw/k100-rgb_1b1c_1b7c.json" }
```

`6940`/`7036` are `0x1b1c`/`0x1b7c`, the OPX optical K100. The mechanical SKU (`0x1b7d`) and the
later optical variant (`0x1bc5`) are listed too.

## The device manifest

`manifests/k100-rgb_1b1c_1b7c_manifest.json`, in full:

```json
{
  "usb-vid": 6940, "usb-pid": 7036,
  "type": "keyboard", "model-name": "K100 RGB",
  "proto": "bragi",
  "bragi-props": {
    "fwupd": {
      "apply-fw-timeout": 8000,
      "update-time-estimate": 300,
      "img-fw-options": [{
        "type": "firmware",
        "command": "apply-extended",
        "checksum-validation": "crc32-mpeg2",
        "reboot": true,
        "operating-modes": ["host-controlled", "bootloader"]
      }]
    }
  }
}
```

- `bragi-props.fwupd` is present, which the updater requires before it writes firmware.
- `"operating-modes"` lists `bootloader`, so a bootloader mode is reachable over Bragi.
- `"command": "apply-extended"` names the Bragi apply command.
- `"checksum-validation": "crc32-mpeg2"`: images are checked by CRC, with no signature.

`docs/bragi-firmware-update.md` has what each field means for the update protocol.

## Packages

From `fw/k100-rgb_1b1c_1b7c.json`:

| Package | Application version | File |
| --- | --- | --- |
| `K100RGB_v1b1c-p1b7c-0.32.262` | 0.35.288 | `K100RGB_v1b1c-p1b7c_0.35.288.zip` |
| `K100RGB_v1b1c-p1b7c-0.30.257` | 0.30.257 | `K100RGB_v1b1c-p1b7c_0.30.257.zip` |

Each carries an SRI `sha512-…` hash. The 0.35.288 package is 101,835 bytes and matches its hash.
It contains:

```
    486  Heracles_Application_Firmware_v0.35.288.json
 150908  Heracles_Application_Firmware_v0.35.288.bin
```

"Heracles" is Corsair's codename for the K100. The JSON repeats `"protocol": "bragi"`,
`vid 1b1c`, `pid 1b7c`, and adds `"protocol-version": "137"`.

The 0.30.257 file is byte-identical under `1b7c` and `1b7d` (sha256 `316319e65a42…`): Corsair ship
one image for the OPX and the Cherry MX variants.

## `1bc5` is a different platform

`1b7c` and `1b7d` share the Heracles container. `1bc5` does not: fetching `--pid 1bc5` returns
`Splinter_App_v1.15.61.bin`, which `tools/fetch-firmware.py` reports as `INVALID` because it is
another format.

| Offset | Contents | Meaning |
| --- | --- | --- |
| `0x0000` | `46 43 46 42` then `00 04 01 56` | FlexSPI Configuration Block, tag "FCFB", version `0x56010400` |
| `0x1000` | `d1 00 20 41` | i.MX Image Vector Table: tag `0xD1`, length 32, version `0x41` |
| `0x2000` | initial SP `0x20010000`, reset `0x60022415` | the application's vector table |

The IVT has `self = 0x60021000` and `entry = 0x60022000`, so the image base is `0x60020000` and
the first 128 KB of flash is the bootloader. `0x60000000` is where i.MX RT parts map FlexSPI NOR,
and FCFB at 0, IVT at `0x1000`, application at `0x2000` is NXP's XIP boot layout. **`1bc5` is an
i.MX RT executing in place from external QSPI flash.**

Further evidence:

- The Heracles image is full of NXP LPC SDK paths (`fsl_flexcomm.c`, `fsl_spi.c`, `fsl_spifi.c`,
  `fsl_ctimer.c`, `fsl_pint.c`); the Splinter image has no `fsl_` string.
- `1bc5`'s manifest lists only the `bootloader` operating mode.
- About 158 vector entries (roughly 142 device interrupts) place it with the RT105x/RT106x, not
  the RT1010 (~80) or RT1020 (~110). The initial SP is 64 KB of DTCM.

Neither image is encrypted (about 7 bits of entropy per byte). Splinter carries no C string
literals, so the symbol names `docs/pin-mapping.md` builds on do not exist there.

**Nothing in this repository applies to `1bc5`.** ChibiOS-Contrib has a `MIMXRT1062` HAL port and
QMK an `IC_TEENSY_4_1` board on it, so the platform side would be easier; the reverse engineering
would start without a single symbol.

## The `.bin` container

Not encrypted: 7.03 bits per byte with 9.5% zero bytes, where encrypted data would show about 8.0
and 0.4%. The header is `0x2c` bytes:

| Offset | Size | Field |
| --- | --- | --- |
| `0x00` | u32 | CRC-32/MPEG-2 over bytes `[0x04 .. EOF]` |
| `0x04` | u32 | total file length, header included (150908) |
| `0x08` | u32 | entry point, a Thumb address: `0x00012569` |
| `0x0c` | u16 | container format version, `0x0001` in both images |
| `0x0e` | 12 | ASCII build date, `"Aug 22 2023\0"` |
| `0x1a` | 9 | ASCII build time, `"14:39:00\0"` |
| `0x23` | 2 | zero in both images |
| `0x25` | u16 | USB product id, `7c 1b` |
| `0x27` | u16 | image type: `1` firmware, `2` bootloader |
| `0x29` | u8 | firmware version, minor (`35`) |
| `0x2a` | u16 | firmware version, patch (`288`) |
| `0x2c` | … | ARM Thumb payload |

The fields from `0x25` on were read by comparing the two images with each other and with what
the device reports. `0x27` is `1` in both, matching Bragi's `ImageType`. `tools/pack-firmware.py`
writes only `1`, and `k100-bragi` refuses to write anything else.

**There is no field for a major version.** The two zero bytes at `0x23` could be a major or
padding, and nothing tells them apart, so they are not read as one. Every published K100 image
has major 0. From 1.0.0 on this project's firmware does not, so `pack-firmware.py` and
`k100-bragi` report the header version as a minor and a patch. The version an image is known by
is the one in its USB descriptor, which the host reads and VIA shows.

`tools/k100_container.py` implements the layout.

### Proof

`tools/pack-firmware.py --verify` parses each official image, rebuilds the whole container from
its own payload and fields, and compares byte for byte:

```
ok   Heracles_Application_Firmware_v0.30.257.bin: rebuilt byte for byte
ok   Heracles_Application_Firmware_v0.35.288.bin: rebuilt byte for byte
```

A misread field, misplaced padding or wrong CRC detail would show as a difference. The CRC was
also computed directly:

```
CRC32/MPEG-2 (poly 0x04C11DB7, init 0xFFFFFFFF, no reflection, no final XOR)
  over bytes [0x04 .. EOF]  (150,904 bytes)
  = 0xb8fc58e7
stored at offset 0x00       = 0xb8fc58e7
```

No other start offset or length matched.

The bootloader checks nothing beyond this CRC. An image identical to Corsair's except for its
version, checksummed by this project, boots, and this project's own images run. See
`docs/recovery.md`.

## The entry point, and why there is no vector table

`0x00012569` is odd, so a Thumb address. Only one load mapping puts it on an instruction:

| Mapping | Entry lands at file offset | Bytes there |
| --- | --- | --- |
| payload `0x2c` → flash `0x10000` | `0x2595` | `04 0f 43 f8`, mid-instruction |
| **file `0x00` → flash `0x10000`** | `0x2569` | `80 b5 00 af 72 b6` |

Those are `push {r7, lr}`, `add r7, sp, #0`, `cpsid i`: a frame setup and interrupts off, the
start of an entry routine. Both images carry the same entry. So in flash:

```
0x00000000   Corsair's bootloader, 64 KB
0x00010000   the 0x2c container header, written to flash with the image
0x0001002c   the application's code
             entry at 0x00012569, branched to by the bootloader
```

**The bootloader branches to the header's entry address; it does not use a vector table.** The
image contains no Cortex-M vector table at its start. The one candidate, at file offset `0x3FFC`,
turns into RAM pointers and code after seven entries.

A custom image therefore carries this header with its own entry, and keeps its vector table where
its startup code points `VTOR` at. `tools/pack-firmware.py` links the vector table at offset
`0x400` and fills the gap after the header with a trampoline (`push {r4, lr}`, `ldr r0`, `bx r0`
to the reset handler, then Thumb `nop`s). The header's entry points at the trampoline, and
`--check` disassembles it.

## Still open

- What the two zero bytes at `0x23` are.
- Whether the bootloader looks at the instruction at the entry, or branches to the payload start
  in some case. The trampoline covers both: it starts with a `push`, as every Corsair entry does,
  and sits at the payload start.
