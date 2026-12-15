# The hang in ChibiOS's reschedule path

The firmware once booted, enumerated and typed, then stopped within a second of use and came
back as Corsair's bootloader. This covers the cause, the evidence and how to reproduce it.

## Cause

ChibiOS-Contrib's LPC system timer set SysTick to a priority that does not exist on this part:

```c
#define LPC_ST_IRQ_PRIORITY    8
```

The port shifts a priority level left by `8 - CORTEX_PRIORITY_BITS`. The LPC54605 has three
priority bits (levels 0 to 7), so the shift is five, and `8 << 5 = 0x100` truncates to `0x00`,
the strongest priority. Read off the part:

| Handler | Priority |
| --- | --- |
| **SysTick** | **0x00** |
| SVCall | 0x40 |
| PendSV | 0x60 |
| USB | 0x60 |
| kernel `BASEPRI` | 0x60 |

`BASEPRI` at `0x60` does not mask priority zero, so the tick ran inside the kernel's critical
regions. The interrupt epilogue returns to thread level through an artificial exception frame
that reaches an `svc`, and must not be interrupted on the way. A tick in that stretch leaves the
stack pointer 104 bytes off, and `SVC_Handler` returns into a stale frame.

`chibios/patches/0011-systick-priority-is-a-level.patch` sets the default to
`CORTEX_MINIMUM_PRIORITY` and adds the missing check:

```c
#if !OSAL_IRQ_IS_VALID_PRIORITY(LPC_ST_IRQ_PRIORITY)
  #error "Invalid IRQ priority assigned to LPC_ST_IRQ_PRIORITY"
#endif
```

Measured after the fix: 240 s of continuous typing, 5204 key events, `bcdDevice` reading `0.01`
(this firmware at the time) at the start and at the end. Before it, typing stopped the firmware within a second.

## What it looked like

The keyboard left the bus for about a second and returned as `bcdDevice 0.0a` with Corsair's
product string: the bootloader. The application was still in flash, and
`k100-bragi exit-bootloader` started it again for a few more seconds.

The bootloader types, so keys arriving prove nothing: a sweep of 104 keys once came from the
bootloader. Read `bcdDevice`, see `recovery.md`.

## What set it off

Endpoint traffic, not time. Left alone after a hardware reset, the firmware ran 181 s without a
missed watchdog feed. It stopped within a second of typing. Earlier hangs followed
`exit-bootloader`, whose client polls the keyboard for 20 s. Every endpoint completion wakes a
thread from the USB interrupt, and every wake is another pass through the stretch a tick must not
interrupt.

## Where it stopped

At `__port_exit_from_isr + 2` in that build:

```
00010692 <__port_exit_from_isr>:
   10692:	df00      	svc	0
   10694:	e7fe      	b.n	10694 <__port_exit_from_isr+0x2>
```

The branch is an infinite loop, reached only when the `svc` does not resume elsewhere. Registers
at a breakpoint on it (first arrival):

```
pc        0x00010694     the infinite loop
lr        0x20000cb8
sp        0x20000b20     process stack
xpsr      0x01000000     thread mode, no exception active
basepri   0x00           nothing masked
primask   0x00           interrupts enabled
control   0x06           process stack in use, FPCA set
CFSR      0x00000000
HFSR      0x00000000
```

At `sp` lay a sound exception frame: `pc 0x000149b8` in `port_rt_external_counter_value`, `lr`
returning into `chSysPolledDelayX`, where the main thread spends most of its time (the matrix
scan waits 500 us per row). `SVC_Handler` adds a fixed 104 bytes (a frame with FPU state). For
the result to be `0x20000b20` and the return to land on `0x10694`, the stack pointer at the `svc`
was 104 bytes below the right frame, on a spent frame whose return address was the `svc` itself.
Interrupts kept running, the main loop never did, and the inherited watchdog reset the part into
the bootloader.

## What it was not

Each tested on the part:

| Hypothesis | Refuted by |
| --- | --- |
| A fault | `CFSR` and `HFSR` zero at the hang; 90 s with the core halting on every fault class caught none |
| The USB recovery timeout (ten seconds at the time) | `configure_state` `CONFIGURED`, `usb_was_ready` 1, `starve_watchdog` 0, `first_task_at` 0: never counting |
| Host suspend | `power/runtime_status` `active` throughout, no suspend in the kernel log, `USBD1.state` `USB_ACTIVE` |
| Watchdog feed not working | `WWDT->TV` one reload below `WWDT->TC` while running |
| Feeding too early for the window | `WWDT->WINDOW` `0x00ffffff`, its maximum |
| The vector table | `VTOR` `0x00010400`, `SVCall` entry at `0x0001042c` is `0x00013cc5`, the real handler |
| FPU settings that set the frame size | `CPACR` `0x00f00000`, `FPCCR` `0xc0000018` (`ASPEN`, `LSPEN`: ChibiOS default) |
| Stack exhaustion | process stack `0x20000400` to `0x20000c00`, pointer over 1 KB clear |
| The debugger | the catcher never halts the core to set itself up |

## Measuring trap: a reset that looks like a stall

When the watchdog resets the part, `TC` returns to the bootloader's value, and the counter can
fall below the stall threshold without any loop having stopped. The registers then read out
describe Corsair's bootloader: `VTOR` zero, a stack at `0x20028000`, a program counter far from
this image.

`catch-failure.sh` re-reads `TC` when it triggers. If it is no longer the value it set, it
reports a reset instead of printing registers.

For this investigation `--no-stretch` is the better choice. The inherited timeout (`TC` 400000,
3.2 s at the nominal watchdog clock; a stuck main loop leaves the bus after about 8 s) leaves time
to halt the core once a stall shows after a few hundred milliseconds, without touching the
watchdog.

## Reproducing it

Build with `0011-systick-priority-is-a-level.patch` removed from `chibios/patches/series`, then
on the Pi:

```sh
ssh <programmer> sudo swd/catch-failure.sh --seconds 150 --no-stretch \
    --break 0x00010694
```

`0x10694` is the address of the loop in the build above; take it from the disassembly of the
build under test. It runs only after the context switch has failed, so the breakpoint catches
the first arrival with the frames still in place. Type during the window: an idle keyboard can
run it out.
