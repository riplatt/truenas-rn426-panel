# Porting to other ReadyNAS models

This driver targets the **RN426 / RN526 / RN626X** front board. The same approach
should work for other Denverton- or Atom-based ReadyNAS units, but the GPIO pad
addresses and possibly the display controller differ per model. Here's how to
adapt it.

> If you're looking to run a different OS (plain Debian / OMV) on this
> *same* hardware, that's not porting, see
> [`debian-omv.md`](debian-omv.md).

## 1. Confirm the display path

Two things to check on your unit:

- **`i2cdetect -y <i801-bus>`**. Is there an MCU around `0x1c` (and maybe an RTC
  at `0x44`)? That's the button/LED controller.
- Pull the official firmware for *your* model and reconstruct symbols (see
  [`reverse-engineering.md`](reverse-engineering.md)). Check whether your model
  uses the **`oled` (SSD130x SPI)** path or the **HD44780 (parallel)** path:
  - SSD130x → `oled_probe` / `spi_send` / `init_oled` (this driver's approach).
  - HD44780 → `hd44780_lcd_probe` / `lcm_write4` / `lcd_init` (a different,
    4-bit parallel bit-bang, same idea, different pins and command set).

## 2. Find your model's pad map

### Known pad maps

I extracted the OLED config structs for six models directly out of the stock
RN426 kernel's `.rodata` (ReadyNAS OS 6.10.x, the `KERNEL` file from the
internal ReadyNAS USB stick). One kernel image carries the config for the
whole product line, so you don't need your own model's firmware to get its
pin numbers, the RN426's kernel already has them.

| config    | gpiochip     | pins (MOSI/CLK/DC/CS/EN/RESET) |
|-----------|--------------|--------------------------------|
| `rn316`   | `gpio_ich`   | 21, 19, 16, 7, 32, 24          |
| `rn426_8` | `gpio_dnv.0` | 30, 28, 7, 8, 17, 31           |
| `rnx16`   | `gpio_ich`   | 54, 52, 32, 50, 6, 7           |
| `rnx24`   | `gpio_ich`   | 54, 1, 32, 50, 6, 7            |
| `rnx26`   | `gpio_ich`   | 54, 1, 32, 50, 6, 7            |
| `rnx28`   | `gpio_ich`   | 54, 1, 32, 50, 6, 7            |

Reason to trust this table: the `rn426_8` row matches the pad map this driver
already uses, and that map was derived independently, straight off this
project's own hardware, before this table existed. The two agree, so the
extraction method checks out, and that's what the other five rows are riding
on.

Each config struct is a `char *name`, then a `char *gpiochip_label`, then six
`u32` pin numbers starting at struct offset `0x10`. That matches what Step 3
of [`reverse-engineering.md`](reverse-engineering.md) already describes for
the RN426 struct on its own, it turns out the same layout holds across the
whole product line. In the kernel I pulled this from, the RN426 struct sits
at file offset `0xf65480`, and the virtual-to-file mapping was
`file = vaddr - 0xffffffff87e00000`. That specific offset and delta belong to
that one kernel build, and will be different in any other image, so treat
them as illustrative of the method, not values to hard-code.

The important caveat: the RN426 (and RN422/RN424) are the only models on
`gpio_dnv`, the Denverton GPIO controller this driver talks to via `/dev/mem`
and `PADCFG_DW0`. Every other model in the table above (`rn316`, `rnx16`,
`rnx24`, `rnx26`, `rnx28`) uses `gpio_ich` instead, Intel's older I/O-port
ICH/PCH GPIO block.

The `/dev/port` `gpio_ich` backend (`IchPortGpio` in `rnpanel/gpio.py`) is
now implemented and confirmed working on real hardware for both `rn316`
(issue #2) and `rnx26` (ReadyNAS 626X, display and all five MSP430 buttons,
issue #10). Adding another `gpio_ich` model (like `rnx16` or `rnx24`) is
mostly a matter of confirming its LPC PCI device ID, `gpio_ich` line count,
pin map, and button controller (`msp430` at `0x1c` vs `sx8635` at `0x2b`).

The same kernel also has config-struct names for `rn422_4`, `rn313x`,
`rn42x`, `rnx2x`, and `rnx220`, but none of them produced an OLED config in
this scan. The likely explanation is that those models use the HD44780
parallel path instead of the SSD130x path (see Section 1 above), which has
different probe symbols and wouldn't turn up in a scan built around the OLED
config struct. That's the likely explanation, not a confirmed one.

If you own one of the models above, or one of the ones missing from the
scan, run [`tools/rn-probe.sh`](../tools/rn-probe.sh) on it and open an issue
with the output, see Contributing below.

### If your model isn't in the table

In the firmware's `.rodata`, find the OLED config struct for your model. Each
gives a gpiochip label and 6 pin numbers in NETGEAR's `gpio_dnv` numbering.

Then translate those to **physical `PADCFG_DW0` addresses** using the
`gpio_dnv` driver's `table5` array and `dnv_gpio_reg` formula
(`addr = community_base + PADBAR + table5[pin]`, with `+0x30000` selecting the
South community). Read PADBAR live from the hardware. The result is your
equivalent of this table:

```
MOSI / CLK / D/C / CS / EN / RESET  ->  PADCFG_DW0 physical addresses
```

For a `gpio_dnv` model you do not write any new backend code. Put the
addresses in your model's `pads` row in `rnpanel/models.py`, one
`(community, offset)` pair per signal ("N" for the North community, "S" for
South), plus `int_pad` for the button interrupt line and `en_can_pulse`. See the
`rn426` and `rn422_4` rows for the shape. `DnvMmioGpio` in `rnpanel/gpio.py`
reads them, and checks the pads read-only before its first write. A
subclass in `rnpanel/gpio.py` is only needed for a different GPIO controller.

This only applies as-is to models on `gpio_dnv`. If your model's config
struct names a different gpiochip (`gpio_ich`, as above, or something else
entirely), see the caveat above, you're past the point this driver has
already solved.

> Models on a different SoC (older ReadyNAS on a non-Denverton chip) will have
> different GPIO community base addresses and a different P2SB/sideband scheme.
> The button side (MSP430 over SMBus) is more likely to be portable as-is.

## 3. Confirm the init sequence and geometry

Dump your firmware's `init_oled` table. If your panel is a different size
(e.g. 128×64), adjust the page count via your model's `geometry` in
`rnpanel/models.py` (`MODELS[...]["geometry"]`, e.g. `(4, 132)` -> `(8, 132)`
for `range(4)` -> `range(8)` in `LCD.show`) and the mux/addressing bytes
accordingly. Remember the table likely **omits display-on**, send `0xAF`
after init.

## 4. Buttons

`i2cfb_reporter` shows which register holds the button bitmap (`0x04` here) and
the per-button bit shifts. Confirm empirically: poll the register and press each
button. Keep the MCU **read-only** unless you've verified its control register is
safe to write (see the `reg 0x02` warning in
[`buttons-protocol.md`](buttons-protocol.md)).

## RN316 buttons (SX8635)

The RN316 front board doesn't have the RN426/RN428 family's MSP430 button
MCU. Instead it has a capacitive wheel plus an OK button driven by a
Semtech SX8635 touch controller, at i2c address 0x2b on the same i801
SMBus the RN426 boards use for their MSP430.

A few things worth knowing before you touch it:

- **rn-probe's default scan doesn't see this chip.** The `-r` (read-byte)
  scan `rn-probe.sh` runs is deliberately gentle, but the SX8635 doesn't
  answer that probe mode at all, so it shows up as absent even when it's
  there. `rn-probe.sh` now also runs one targeted default-mode (quick-write)
  probe of address 0x2b on i801 adapters, which does see it. That probe is
  restricted to just this one address, is a harmless NAK on boards that
  don't have this chip, and a full unrestricted default-mode scan has
  already been run against a real RN316 with no ill effect.

- **NIRQ is gpio_ich line 2, active-low.** Confirmed from the stock
  firmware's own GPIO request for this pin: it's requested under the name
  `"SX8635_NIRQ"` (see `.claude/advice/sx8635-re-report.md` part (c)), and
  its own NIRQ-state callback treats a raw value of 0 as asserted.

- **The stock vendor driver polls the chip rather than servicing the IRQ.**
  `sx8635.ko` never calls `request_irq`; it runs a workqueue timer and
  checks the NIRQ pin as a level gate for whether to bother reading over
  i2c that tick. GPIO 2 is wired up, but nothing in the stock kernel treats
  it as an edge-triggered interrupt source through the Linux IRQ subsystem.

- **Booting needs `acpi_mask_gpe=0x12` on the kernel cmdline.** GPE (n+0x10)
  corresponds to GPIO n, so GPE 0x12 is GPIO 2, this chip's NIRQ line. If
  NIRQ is left unserviced it level-asserts (probably from the very first
  touch or auto-compensation event after power-up) and stays asserted
  forever, which storms ACPI GPEs on a generic Linux kernel that enables
  every GPE it finds in the DSDT by default. `0x1B` has also been reported
  needing masking on some units; the reason for that one is unexplained and
  unconfirmed, but masking it is harmless either way.

- **Tracing touches.** Set `RN_SX8635_TRACE=1` (for example in start.sh or
  the unit's `Environment=`) and the driver logs one line per touch with
  what it decided (tap UP/DOWN/LEFT/RIGHT, scroll, or none), plus one line
  per button press. It only reports what the driver already knew, with no
  extra chip access. View it with `journalctl -u rn426-panel`.

- **Never write registers 0xB1 or the NVM-burn sequence (0xAC/0xAD then the
  0xA5/0x5A pulse on 0x0E).** 0xB1 is a soft reset with no real upside for
  a read-only or SPM-only path; the NVM burn is permanent (up to 3 times)
  and completely unnecessary here since the chip's working config (SPM) is
  volatile and reloads fine after a power cycle. See
  `.claude/advice/sx8635-buttons-design.md` (Q1/Q2) for the full reasoning.

- **To check the buttons on the panel itself, use the test mode.** Stop the
  service (`sudo systemctl stop rn426-panel`), run
  `sudo python3 rn426_panel.py test`, and touch the panel. Line 1 of the
  display suggests the next thing to try (`try tap UP`, `try slide CW`, then
  `all seen`) and line 2 shows what the driver decided for your last touch
  (`tap UP @50`, `CW scroll -8`, `none exc=6 .31s`, `stale latch`). Items tick
  off in any order. It finishes by itself a few seconds after everything has been seen (or press Ctrl-C): the terminal prints a summary of
  what was and was not seen, which is the part to paste into an issue. Then
  `sudo systemctl start rn426-panel`. It runs the daemon's own code path, so
  it reports what the daemon would do.

- **For live diagnosis, use `tools/sx8635-watch.py`.** It's a strictly
  read-only tool: it dumps the chip's status registers, then walks a
  tester through touch and wheel-rotation phases while tracing IrqSrc and
  the touch/slider registers, and ends with a verdict on whether the
  read-only button path already works or needs more (see the design doc's
  Q6 for the decision table it implements).

- **The reg 0x02 bit->pad mapping is now confirmed on real hardware.** A
  mapping run walked each pad and the ring and recorded which bits set in
  reg 0x02 (the touch bitmap):

  | reg 0x02 bit(s) | mask | pad          |
  |-----------------|------|--------------|
  | bit 0           | 0x01 | common "something touched" bit -- sets on almost any touch (pad or ring alike), never a button by itself |
  | bit 1           | 0x02 | OK (centre)  |
  | bits 2\|3       | 0x0c | DOWN         |
  | bits 4\|5       | 0x30 | RIGHT        |

  UP and LEFT don't have button bits at all on this board. They show up
  purely as ring positions (~0x09 for UP, ~0x1e for LEFT) with reg 0x01
  bit 0x10 (ring touched) set, not as anything in reg 0x02. So there's no
  way to get a "PREV"-style button press out of this chip's factory
  config -- paging back has to be a counter-clockwise wheel turn instead
  of a button press.

  The chip also reports which way the ring is turning in reg 0x01 itself,
  which is a handy free cross-check against the position-delta math the
  driver already does: bit 0x10 means the ring is touched, and while it's
  actually turning one of two more bits comes on with it, giving a
  combined reg 0x01 value of 0x30 turning one way and 0x50 turning the
  other. Turning clockwise is decreasing wheel position, which is already
  what the driver assumes elsewhere -- this is just another way to see
  the same thing on the wire.

- **Two SPM layouts, picked at startup, never written by the daemon.** The
  reg 0x02 table above and the bit-2..5-as-buttons behaviour are the chip's
  *factory* CapMode (SPM offsets 0x0A-0x0C = 0xFF 0xF5 0x55, "qsm" here):
  bits 2-5 are ring segments configured as buttons, so the ring is really
  two separate things -- a small 6-segment wheel (CAP6-9, plus two
  unpopulated segments) and four button pads (CAP2-5) that also happen to
  sit on the ring. That's a PCB artefact, not the intended layout: NETGEAR's
  own firmware reprograms CapMode (to 0x0F 0xFF 0xF5, "netgear" here) on
  every boot, which turns the whole ring, CAP2-9, into one 8-segment wheel,
  positions 0-79 wrapping, clockwise = decreasing position. The one write
  path for this is `tools/sx8635-spm.py`, a separate, consented tool (see
  `rnpanel/sx8635_spm.py`'s module docstring) -- the daemon itself only ever
  *reads* SPM block 1 at start, through that module's `recover()` and
  `read_block1()`, to find out which of the two CapModes the chip is
  already running under, and picks its `MODELS["rn316"]["sx8635"]["layouts"]`
  entry accordingly (`app.py`'s `_choose_sx8635_layout`). Set
  `RN_SX8635_SPM=0` to skip that read entirely and force the factory
  behaviour.

  On the netgear layout, a still tap at one of four points around the ring
  (positions 10, 30, 50, 70 -- the same four compass points, confirmed on
  real hardware, that the stock NETGEAR UI used as its own DOWN/RIGHT/UP/LEFT
  bins) turns a page instead of scrolling: DOWN pages forward, UP pages
  back, LEFT/RIGHT just count as activity. Taps only exist on the netgear
  layout; the factory layout has no compass points defined; a slide or
  scroll doesn't count as a tap.

## RN516 / RN716X (`rnx16`)

Hardware details confirmed across issues #6, #7, #10, and #13 (not yet added to
`MODELS` in `rnpanel/models.py`; tracked in issue #13):

- **Models covered:** ReadyNAS **RN516** (DMI `"ReadyNAS 516"`, stock OS6 logs
  `rn_oled_init: initializing rnx16 OLED front display`, issue #10) and
  **RN716X** (display-off via `0xAE` over `/dev/port` confirmed on real
  hardware, issue #13).
- **Chipset & GPIO:** Intel C206 PCH, LPC bridge `8086:1c56`, `gpio_ich`
  (`ICH_V5`, 76 lines), `GPIOBASE = 0x0500`. Confirmed OLED pins:
  `MOSI=54, CLK=52, DC=32, CS=50, EN=6, RST=7` (all `USE_SEL=1`, `IO_SEL=0`).
- **Buttons:** Semtech **SX8635** capacitive touch wheel at `0x2b` on the I801
  SMBus (confirmed on a stock OS6 RN516 in issue #10: `7-002b` -> `sx8635`,
  same chip as the RN316, driven by `rnpanel/sx8635.py`, not an MSP430). The
  `SX8635_NIRQ` GPIO line is not yet confirmed on C206 (`gpio_ich` line 1 is
  the reset pinhole button; line 2 is the likely candidate as on the RN316).
- **Fan / hwmon:** RN516 uses an `nct6776` Super-I/O rather than `it87`.

## Prior art: legacy models already covered elsewhere

Probe reports (issues #5 to #9) and forum links turned up existing projects
for the older units, so check these before porting anything here:

- **Pro6 / RNDU6000**: the LCD is not GPIO at all. It's a serial device on
  `/dev/ttyS1` (128x32, simple text protocol), and
  [berouques/rndu6000_lcd_status](https://github.com/berouques/rndu6000_lcd_status)
  already drives it under Debian / OMV with plain bash.
- **Ultra 4 / RNDU4000**: [fmor/rndu4000](https://github.com/fmor/rndu4000) is a
  kernel module for the LCD, LEDs and buttons (ICH9 LPC).
- **RN314**: a fork of the above,
  [psyrykh/readynas-rn314](https://github.com/psyrykh/readynas-rn314)
  (set `LPC_DEVICE_ID` to `0x3a18`).

This project stays focused on the RN42x, RN52x/62x, RN316, and (next) the
`rnx16` (RN516/RN716X) `gpio_ich` route.

## Live-boot notes for probing

- ReadyNAS OS6 is Jessie-based: no `gpiod`, no `i2c-tools` by default. Boot a
  live USB to probe properly.
- The GRML 2026 image will not legacy-BIOS boot these machines. **GRML 25.12
  works.** (Reported by portalman on the Pro6 and RN516.)
- Debian kernels (bookworm and trixie, so also TrueNAS SCALE / OMV / GRML) do
  **not ship `gpio-ich.ko`** at all. `modprobe gpio-ich` failing there is
  expected and tells you nothing about the hardware. The stock OS6 kernel does
  bind `gpio_ich`, so its dmesg is the more useful evidence.

## Contributing

Not sure yet whether your model can even use this driver, or which of the
above applies to it? Run [`tools/rn-probe.sh`](../tools/rn-probe.sh) and open
an issue with its output, that's the fastest way to get a read on it.

If you get this working on another model, please open a PR adding your pad map
and init sequence: a row in `rnpanel/models.py`'s `MODELS` table, plus a new
`Gpio` backend class in `rnpanel/gpio.py` if your chipset needs one.
