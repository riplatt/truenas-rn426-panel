import os, sys, re
from rnpanel.gpio import DnvMmioGpio, IchPortGpio
from rnpanel.lcd import INIT_SEQ

# --------------------------------------------------------------------------
# Model table + selection. Adding a model means adding a row here plus,
# if it needs one, a new Gpio subclass in rnpanel/gpio.py -- nothing else
# changes.
# --------------------------------------------------------------------------
MODELS = {
    "rn426": {
        "backend": DnvMmioGpio,
        "geometry": (4, 132),
        "init_seq": INIT_SEQ,
        "pins": None,   # Dnv backend uses "pads" below, not gpio_ich pins
        # PADCFG_DW0 address of each signal: (community, offset). N = Denverton
        # North GPIO community (0xFDC20000), S = South (0xFDC50000). Hardware
        # confirmed on the RN426, and on an RN428 by a tester (issue #3).
        "pads": {"EN": ("N", 0x418), "CLK": ("N", 0x470), "MOSI": ("N", 0x480),
                 "RST": ("N", 0x488), "DC": ("S", 0x580), "CS": ("S", 0x5C8)},
        "int_pad": ("S", 0x570),   # MCU interrupt line, read only
        "en_can_pulse": True,      # LCD.init() may pulse EN low then high
        "buttons": "msp430",
    },
    "rn422_4": {
        # ReadyNAS RN422/RN424 (Atom C3338, same Denverton GPIO as the RN426,
        # same front board: SSD1305 128x32 and MSP430 at 0x1C). EXPERIMENTAL.
        # The pin map is from the stock NETGEAR 4.4.x kernel's OLED config for
        # this model, decoded by the reporter of GitHub issue #11 and
        # cross-checked here against the same decoding that reproduces the
        # RN426 addresses above. They have display and all five buttons working on
        # an RN424 with their own driver; not yet confirmed with this one. Note
        # DC is a North pad here, unlike the RN426.
        "backend": DnvMmioGpio,
        "geometry": (4, 132),
        "init_seq": INIT_SEQ,
        "pins": None,
        "pads": {"EN": ("N", 0x418), "CLK": ("N", 0x4A8), "MOSI": ("N", 0x4A0),
                 "RST": ("N", 0x488), "DC": ("N", 0x4D8), "CS": ("S", 0x560)},
        "int_pad": ("S", 0x570),
        # The reporter's driver never drives EN low on the RN424 and the panel
        # comes up fine, so we don't either (EN is a shared front-board line).
        "en_can_pulse": False,
        "buttons": "msp430",
    },
    "rnx26": {
        # ReadyNAS 526X/626X/528X/628X (C224 chipset, gpio_ich). EXPERIMENTAL:
        # display (INIT_SEQ + 128x32 geometry) and all five MSP430 buttons
        # (BTN_INT=2, active-low) confirmed working on a real ReadyNAS 626X by
        # a tester (issue #10). The 526X/528X/628X share the same C224 chipset
        # and rnx26/rnx28 pin map.
        "backend": IchPortGpio,
        "geometry": (4, 132),
        "init_seq": INIT_SEQ,
        # gpio_ich line numbers, rnx26 config struct (docs/porting.md).
        "pins": {"MOSI": 54, "CLK": 1, "DC": 32, "CS": 50, "EN": 6, "RST": 7, "BTN_INT": 2},
        "lpc_id": 0x8c54,   # C224 "Lynx Point" LPC bridge
        "ngpio": 76,        # gpio-ich.c ICH_V9 line count for this PCH
        "buttons": "msp430",
    },
    "rn316": {
        # RN316 (Atom D2701, ICH10 LPC 8086:3a18, gpio_ich 61 lines). Pin map
        # taken from the stock firmware rn316 config struct (docs/porting.md),
        # confirmed on real hardware (docs, .claude/advice/sx8635-re-report.md).
        # Init table is reused from the RN426 and UNVERIFIED on this panel,
        # though display output has been confirmed working on one unit.
        # Buttons are the SX8635 captouch wheel at 0x2b, not an MSP430 --
        # see Sx8635Buttons. BTN_INT=2 is its NIRQ line, active-low,
        # confirmed on real hardware (see IchPortGpio.int_active).
        "backend": IchPortGpio,
        "geometry": (4, 132),
        "init_seq": INIT_SEQ,
        "pins": {"MOSI": 21, "CLK": 19, "DC": 16, "CS": 7, "EN": 32, "RST": 24, "BTN_INT": 2},
        "lpc_id": 0x3a18,   # ICH10 LPC bridge
        "ngpio": 61,        # gpio-ich.c ICH_V5/ICH10 line count
        "buttons": "sx8635",
        "sx8635": {
            "addr": 0x2b,
            # Two SPM CapMode configurations this chip can be running under,
            # picked at startup by reading SPM block 1 (see app.py's
            # _choose_sx8635_layout / _build_buttons) -- never written by
            # this daemon; see rnpanel/sx8635_spm.py for the one write path
            # (a separate, consented tool) and
            # .claude/advice/rn316-postwrite-review.md section D for the
            # full derivation of both rows below.
            "layouts": {
                "netgear": {
                    # NETGEAR's own CapMode (0x0F 0xFF 0xF5): the whole ring,
                    # CAP2-9, is one 8-segment wheel. Confirmed on real
                    # hardware once a tester's chip carried this CapMode.
                    "wheel_range": 80,       # 8 sensors * 10 ticks/sensor; observed max 74, wraps 0<->74
                    "detent": 10,            # one electrode's worth of ticks -- 8 NEXT/PREV per lap
                    "tap_max_excursion": 4,  # ticks from landing, wrap-aware; observed tap jitter <= 2
                    "tap_max_seconds": 0.8,  # observed taps ran 0.14-0.33s
                    "keys": [
                        (0x02, "OK"),   # bit 1: centre OK pad -> refresh (unchanged from qsm)
                    ],
                    # Nearest-centre on these four points is EXACTLY the
                    # stock sx8635.ko driver's four sectionSize-20 bins
                    # (keycodes DOWN/FORWARD/UP/BACK on an 80-tick ring) --
                    # not a guess, three independent lines of evidence agree
                    # (see the advisor note). Centres observed on real
                    # hardware 2026-09-24 (issue #2, tester's OTHER phase:
                    # four still taps landed at exactly 10/30/50/70).
                    "compass": [(10, "DOWN"), (30, "RIGHT"), (50, "UP"), (70, "LEFT")],
                },
                "qsm": {
                    # The chip's factory CapMode (0xFF 0xF5 0x55): today's
                    # values, verbatim, unchanged by this change. CAP0-5 are
                    # buttons, CAP6-11 a separate, smaller wheel.
                    "wheel_range": 0x1f,   # observed raw position range per full turn (one outlier
                                           # at 0x3b seen at a wrap -- Sx8635Buttons ignores pos >= this)
                    "detent": 4,
                    # reg 0x02 bit-mask -> action, confirmed by a real-hardware
                    # mapping run (see docs/porting.md for the full table). This is
                    # an ORDERED LIST of (mask, action) pairs, not a dict, checked
                    # in order -- first whole-mask match wins, so the check order is
                    # explicit and self-describing rather than relying on dict
                    # iteration order. UP and LEFT have no button bits at all on
                    # this board: they show up purely as ring positions (~0x09 for
                    # UP, ~0x1e for LEFT), so "page back" happens by turning the
                    # ring counter-clockwise, not by pressing a button.
                    "keys": [
                        (0x02, "OK"),      # bit 1: centre OK pad -> refresh
                        # bits 2|3 are not a DOWN pad: under the chip's factory layout
                        # CAP2/CAP3 are ring segments configured as buttons, so a
                        # slide through the bottom of the ring lights this mask too.
                        # As NEXT it fired mid-scroll in either direction; "DOWN" is
                        # activity-only, so only the wheel turns pages here.
                        (0x0c, "DOWN"),
                        (0x30, "RIGHT"),   # bits 4|5: RIGHT pad -> activity-only, like the RN426's LEFT/RIGHT
                                           # (run()/_apply_actions already treats an unrecognized
                                           # action as activity-only: resets idle, wakes if asleep,
                                           # never moves a page)
                    ],
                    "compass": [],   # no taps on the factory layout -- nobody will use it, and a
                                     # UP-tap near the QSM arc's wrap-side glitch isn't worth adding
                },
            },
        },
    },
}

# RN422/RN424 near-miss net. The stock kernel's own readynas_io table says the
# DMI product names are rn422 {"ReadyNAS 422", "RN422"} and rn424 {"ReadyNAS
# 424", "RN424"}; those four select rn422_4 exactly (see detect_model). This
# loose regex catches anything else that looks like one, so a variant string
# is refused instead of falling through to the C3xxx -> rn426 rule: a "RN" or
# "ReadyNAS" prefix, optional space or dash, then 422 or 424 not followed by
# another digit (so RN4220 and RN426/RN428 do not match; a trailing letter such
# as RN424D does). Case-insensitive.
_RN422_424_RE = re.compile(r"\b(?:RN|ReadyNAS)[\s-]*42[24](?!\d)", re.I)
_RN422_424_NAMES = ("ReadyNAS 422", "RN422", "ReadyNAS 424", "RN424")

# Rack units RR2304/2308/2312 are a different model family (rr23xx) in the
# stock kernel with no front-panel OLED entry; the RR2312 has the same C3538
# CPU as the RN426, so the C3xxx fallback must not claim it.
_RR23XX_RE = re.compile(r"\b(?:ReadyNAS|RR)[\s-]*23(?:04|08|12)\b", re.I)

def detect_model(cpuinfo_reader=None, dmi_reader=None):
    """Pick a MODELS key: RN_MODEL env wins if set, else DMI product name
    (RN422/RN424 -> rn422_4 if the CPU is also Atom C3xxx, near-misses of
    those names refused), else /proc/cpuinfo (Atom C3xxx -> rn426, except
    RR23xx rack units, which are refused), else DMI product_name (ReadyNAS
    526X/626X/528X/628X -> rnx26).
    Refuses (sys.exit) rather than guessing on unrecognized hardware: the Dnv
    backend writes hard-coded PADCFG addresses and the Ich backend writes
    hard-coded I/O ports, and on the wrong chipset either is a blind register
    poke. cpuinfo_reader/dmi_reader are injection points for tests only --
    each, if given, replaces the "read the real file" step with a callable
    returning its contents (or raising OSError to simulate a missing file)."""
    env = os.environ.get("RN_MODEL", "")
    if env:
        if env in MODELS:
            return env
        sys.exit("RN_MODEL=%s is not a known model (%s)" % (env, ", ".join(sorted(MODELS))))

    # DMI product name is read first so the RN422/RN424 rules can run
    # before the C3xxx -> rn426 rule (those boxes are Atom C3xxx too).
    read_dmi = dmi_reader or (lambda: open("/sys/class/dmi/id/product_name").read())
    try:
        product = read_dmi().strip()
    except OSError:
        product = ""

    read_cpuinfo = cpuinfo_reader or (lambda: open("/proc/cpuinfo").read())
    try:
        cpu = read_cpuinfo()
    except OSError:
        cpu = ""
    m = re.search(r"^model name\s*:\s*(.*)$", cpu, re.M)
    cpu_name = m.group(1).strip() if m else "<unknown>"
    is_c3xxx = bool(re.search(r"\bC3\d{3}\b", cpu_name))

    if product in _RN422_424_NAMES:
        if is_c3xxx:
            return "rn422_4"
        sys.exit(
            "refusing to start: DMI product is '%s', an RN422/RN424, but the CPU is\n"
            "'%s', not an Atom C3xxx. Those boxes have a C3338, so this is not\n"
            "the hardware the rn422_4 pin map was decoded for." % (product, cpu_name))
    if _RN422_424_RE.search(product):
        sys.exit(
            "refusing to start: DMI product is '%s'. That looks like an RN422/RN424\n"
            "but the product name isn't one the driver knows (ReadyNAS 422, RN422,\n"
            "ReadyNAS 424, RN424). If it is one, RN_MODEL=rn422_4 overrides this.\n"
            "Please post the product name on GitHub issue #11. They have the same\n"
            "Atom C3000 CPU as the RN426 but a different pin map, so the RN426\n"
            "pads would be driven on unknown pins. RN_MODEL=rn426 is NOT safe on\n"
            "this model, do not force it." % product)

    if is_c3xxx:
        if _RR23XX_RE.search(product):
            sys.exit(
                "refusing to start: DMI product is '%s', a ReadyNAS RR23xx rack unit.\n"
                "It has an Atom C3xxx CPU like the RN426 but is a different model family\n"
                "with no known front-panel display pin map, so the RN426 pads would be\n"
                "driven on unknown pins. RN_MODEL=rn426 is NOT safe on this model, do\n"
                "not force it." % product)
        return "rn426"

    if product in ("ReadyNAS 526X", "ReadyNAS 626X", "ReadyNAS 528X", "ReadyNAS 628X"):
        return "rnx26"
    if product == "ReadyNAS 316":
        return "rn316"

    sys.exit(
        "refusing to start: CPU is '%s', DMI product is '%s' -- neither matches\n"
        "a known ReadyNAS model (Atom C3000/Denverton for RN426/RN428 or\n"
        "RN422/RN424, a 526X/626X/528X/628X product name for the experimental\n"
        "gpio_ich path, or a ReadyNAS 316 product name for the experimental,\n"
        "display-only RN316 gpio_ich path). This driver only supports those. See\n"
        "docs/porting.md for the porting story. Set RN_MODEL=rn426,\n"
        "RN_MODEL=rn422_4, RN_MODEL=rnx26 or RN_MODEL=rn316 to override if you\n"
        "know better."
        % (cpu_name, product or "<unknown>"))
