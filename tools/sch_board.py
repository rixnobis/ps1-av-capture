"""Sheet layout, part placement and the shared circuit blocks of gen_sch.py and hat/tools/gen_hat_sch.py.

A Board holds one schematic's sheets. heading() starts a block of parts, put() (and res, cap, bead)
places a part in the current block, write() adds the ERC power flags and writes every sheet. The
TVP7002 front end, input and audio sheets that both boards carry are functions over a Board.
"""
import csv
import re
import textwrap
from pathlib import Path

import sch_lib as L

PINS = Path(__file__).resolve().parent / "pins"
PAPER = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}

# ---------------------------------------------------------------- symbols
STK = {}


def stk(lib, name):
    return STK.setdefault((lib, name), L.stock(lib, name))


def table(name):
    return [(r[0], r[1]) for r in csv.reader(open(PINS / f"{name}.csv"))][1:]


POWER_NAMES = re.compile(r"^(VDD|VSS|AVDD|AVSS|U3\w+VDDQ|U3VSSQ|CVDDQ|VIO\d|VBUS|VBATT|"
                         r"A33VDD|A33GND|AGND|DVDD|DGND|GND|IOVDD|IOGND|PLL_AVDD|PLL_AGND|NSUB|"
                         r"VCCC|VCCP\d|VCCX|AGNDC|AGNDP|AGNDX|DGNDU)$")


def et(name):
    return "power_in" if POWER_NAMES.match(name) else "passive"


def build_tvp(footprint):
    rows = table("tvp7002")
    pwr = [(p, n) for p, n in rows if POWER_NAMES.match(n)]
    data = [(p, n) for p, n in rows if re.match(r"^[RGB]_\d$", n) or n == "DATACLK"]
    rest = [(p, n) for p, n in rows if (p, n) not in pwr and (p, n) not in data]
    pwr.append(("101", "EP"))
    ins = [r for r in rest if re.match(r"(RIN|GIN|BIN|SOGIN|HSYNC|VSYNC|CLAMP|COAST|EXT_CLK|FILT|PLL_F)", r[1])]
    ctl = [r for r in rest if r not in ins]
    u1 = {"left": [(p, n, "passive") for p, n in ins], "right": [(p, n, "passive") for p, n in ctl]}
    data.sort(key=lambda r: ("RGBD".index(r[1][0]), -int(r[1][2]) if r[1][0] in "RGB" else 0))
    h = (len(data) + 1) // 2
    u2 = {"left": [(p, n, "passive") for p, n in data[:h]], "right": [(p, n, "passive") for p, n in data[h:]]}
    pos = [(p, n, "power_in") for p, n in pwr if "VDD" in n]
    neg = [(p, n, "power_in") for p, n in pwr if "VDD" not in n]
    u3 = {"left": pos, "right": neg}
    return L.custom("TVP7002", [u1, u2, u3], footprint=footprint)


def build_pcm(footprint):
    rows = table("pcm2903c")
    left = [(p, n, et(n)) for p, n in rows if n in ("D+", "D-", "VBUS", "SEL0", "SEL1", "HID0", "HID1",
                                                    "HID2", "DIN", "DOUT", "~{SSPND}", "XTI", "XTO")]
    right = [(p, n, et(n)) for p, n in rows if (p, n, et(n)) not in left]
    return L.custom("PCM2903C", [{"left": left, "right": right}], footprint=footprint)


def build_pcm1860(footprint):
    rows = [(p, n, et(n)) for p, n in table("pcm1860")]
    return L.custom("PCM1860", [{"left": rows[:15], "right": rows[:14:-1]}], footprint=footprint)


# ---------------------------------------------------------------- sheets and placement
class Board:
    def __init__(self, root_uuid, sheets, refs, fp, lcsc_passive, side_text=False):
        """sheets: {key: (name, file, title, paper)}; refs: the last hand-assigned number per prefix;
        side_text: see sch_lib.Sheet.place."""
        self.side_text = side_text
        self.root_uuid = root_uuid
        self.sheets = {k: L.Sheet(*v) for k, v in sheets.items()}
        for s in self.sheets.values():
            s.path = f"/{root_uuid}/{s.uuid}"
            s.cx, s.cy, s.rowh = 30.0, 45.0, 0.0
            s.bx0, s.bw, s.btop, s.bbot = 20.0, 0.0, 30.0, 30.0   # current block
            s.shx, s.shy, s.shh = 20.0, 30.0, 0.0                 # current shelf of blocks
        self.refs = refs
        self.fp = fp
        self.lcsc_passive = lcsc_passive
        self.all = []  # (ref, sym, unit, nets, value)
        self.used = set()

    def nextref(self, p):
        self.refs[p] = self.refs.get(p, 0) + 1
        return f"{p}{self.refs[p]}"

    def heading(self, sheet, s, width=175.0):
        """Start a block: blocks sit side by side on a shelf, a new shelf when the page is full."""
        sh = self.sheets[sheet]
        sh.bbot = max(sh.bbot, sh.cy + sh.rowh)
        sh.shh = max(sh.shh, sh.bbot - sh.shy)
        nx = sh.bx0 + sh.bw + (8.0 if sh.bw else 0.0)
        if nx + width > PAPER[sh.paper][0] - 20:
            sh.shy, sh.shh, nx = sh.shy + sh.shh + 6.0, 0.0, 20.0
        sh.bx0, sh.bw = nx, width
        lines = textwrap.wrap(s, int(width / 1.75))
        sh.text("\n".join(lines), nx, sh.shy + 4.0, 1.8)
        sh.cx, sh.cy, sh.rowh = nx, sh.shy + 4.0 + 3.2 * len(lines) + 2.0, 0.0
        sh.bbot = sh.cy

    def put(self, sheet, sym, prefix, value, nets, fp="", unit=1, lcsc=None, dnp=False, ref=None, note=None):
        sh = self.sheets[sheet]
        x0, y0, x1, y1 = sym.bbox(unit)
        angs = {p[2] for v in sym.pins.values() for p in v if p[3] in (unit, 0)}
        margin = 24.0 if angs & {0.0, 180.0} else 4.0       # side labels need room
        vmargin = 16.0 if angs & {90.0, 270.0} else 5.0     # labels above / below
        w, h = (x1 - x0) + 2 * margin, (y1 - y0) + 2 * vmargin
        if self.side_text and angs and angs <= {90.0, 270.0}:
            w += max(0.0, 1.2 * max(len(value), 4) - 1.0)
        if sh.cx + w > sh.bx0 + max(sh.bw, w) + 0.01:
            sh.cx, sh.cy, sh.rowh = sh.bx0, sh.cy + sh.rowh, 0.0
        x, y = sh.cx + margin - x0, sh.cy + vmargin + y1
        x, y = round(x / 2.54) * 2.54, round(y / 2.54) * 2.54
        ref = ref or self.nextref(prefix)
        assert ref not in self.used or unit > 1, f"duplicate reference {ref}"
        self.used.add(ref)
        if lcsc is None and fp in ("R0402", "C0402", "C0603", "C0805", "FB0603", "L4030"):
            lcsc = self.lcsc_passive[(fp, value)]
        fields = (("LCSC", lcsc),) if lcsc else ()
        if note:
            fields += (("Note", note),)
        sh.place(sym, ref, value, x, y, {str(k): v for k, v in nets.items()}, unit=unit,
                 footprint=self.fp.get(fp, fp), fields=fields, dnp=dnp, path=sh.path, side_text=self.side_text,
                 in_bom=sym.lib_id != "Mechanical:MountingHole" and not sym.lib_id.startswith("power:"))
        sh.cx += w
        sh.rowh = max(sh.rowh, h)
        self.all.append((ref, sym, unit, nets, value))
        return ref

    def res(self, sheet, value, a, b, fp="R0402", **kw):
        return self.put(sheet, stk("Device", "R"), "R", value, {1: a, 2: b}, fp, **kw)

    def cap(self, sheet, value, a, b="GND", fp=None, **kw):
        fp = fp or ("C0805" if value == "22u" else "C0603" if value in ("10u", "2.2u") else "C0402")
        return self.put(sheet, stk("Device", "C"), "C", value, {1: a, 2: b}, fp, **kw)

    def bead(self, sheet, a, b):
        return self.put(sheet, stk("Device", "FerriteBead_Small"), "FB", "600R", {1: a, 2: b}, "FB0603")

    # ------------------------------------------------------------ power flags, write
    def overflow(self):
        out = []
        for s in self.sheets.values():
            pw, ph = PAPER[s.paper]
            body = "\n".join(s.items)
            xs = [float(m[1]) for m in re.finditer(r"\(at ([-\d.]+) [-\d.]+", body)]
            ys = [float(m[1]) for m in re.finditer(r"\(at [-\d.]+ ([-\d.]+)", body)]
            if xs and (max(xs) > pw - 12 or max(ys) > ph - 45):  # 45 mm keeps clear of the title block
                out.append(f"{s.name}: content to x={max(xs):.0f}, y={max(ys):.0f} on {s.paper}")
        return out

    def write(self, root_dir, fname, title, text):
        """Flag every power net nothing drives (on the power sheet), then write the root and sub-sheets."""
        nets_pins = {}
        for ref, sym, unit, nets, value in self.all:
            for k, v in nets.items():
                if v is None:
                    continue
                for p in sym.pins[str(k)]:
                    if p[3] in (unit, 0):
                        nets_pins.setdefault(v, []).append(p[4])
        flagged = [n for n, types in nets_pins.items() if "power_in" in types and "power_out" not in types]
        self.heading("power", "Power flags (ERC): " + ", ".join(sorted(flagged)))
        for n in sorted(flagged):
            self.put("power", stk("power", "PWR_FLAG"), "#FLG", "PWR_FLAG", {1: n})

        root = L.Sheet("root", fname, title)
        root.uuid = self.root_uuid
        root.text(text, 20, 30, 2.0)
        sheet_nodes, pages = [], []
        for i, s in enumerate(self.sheets.values()):
            x, y = 25 + (i % 3) * 75, 60 + (i // 3) * 45
            sheet_nodes.append(
                f'(sheet (at {x} {y}) (size 60 30) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)'
                f' (fields_autoplaced yes) (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0))'
                f' (uuid "{s.uuid}")'
                f' (property "Sheetname" "{s.name}" (at {x} {y - 0.7} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))'
                f' (property "Sheetfile" "{s.fname}" (at {x} {y + 30.6} 0) (effects (font (size 1.27 1.27)) (justify left top)))'
                f' (instances (project "{L.PROJECT}" (path "/{self.root_uuid}" (page "{i + 2}")))))')
            pages.append(f'(path "/{s.uuid}" (page "{i + 2}"))')
            (root_dir / s.fname).write_text(s.render(L.uid()) + ")\n")
        (root_dir / root.fname).write_text(
            root.render(self.root_uuid) + "\n".join(sheet_nodes) +
            f'\n(sheet_instances (path "/" (page "1")) {" ".join(pages)})\n(embedded_fonts no)\n)\n')
        ov = self.overflow()
        if ov:
            raise SystemExit("schematic content runs off the page: " + "; ".join(ov))
        print("parts:", len({a[0] for a in self.all}), "nets:", len(nets_pins), "flags:", len(flagged))


# ================================================================ input sheet
INPUT_J1 = ("VIN_R", "VIN_G", "VIN_B", "VIN_Y", "VIN_CVBS", "AIN_L", "AIN_R")   # J1 pins 1, 3, 5 ... 13
INPUT_ESD = ({1: "VIN_R", 2: "VIN_G", 4: "VIN_B", 5: "VIN_CVBS"},
             {1: "VIN_Y", 2: "AIN_L_C", 4: "AIN_R_C", 5: None})


def input_sheet(b, pinout, j1=INPUT_J1, esd=INPUT_ESD, audio_tvs=False):
    """pinout: where the multi-out pinout is documented, as seen from this board. j1: signals on J1's odd
    pins, in order; esd: the channel nets of the two clamps. Both follow the layout, so each board has its own."""
    b.heading("input", "PS1 AV multi-out via a short pigtail to a multi-AV male plug (pinout in "
              f"{pinout}). Multi-out +5V (pin 3) and S-Video C (pin 6) are not carried.")
    b.put("input", stk("Connector_Generic", "Conn_02x07_Odd_Even"), "J", "AV_PIGTAIL", {
        **{2 * i + 1: n for i, n in enumerate(j1)}, **{2 * i + 2: "GND" for i in range(7)}}, "PHD14", ref="J1",
        lcsc="C471471", dnp=True, note="Hand-soldered, not in the JLC assembly. JST PHD 2x7 (B14B-PHDSS), keyed and latching; each signal pairs with the ground beside it")
    b.heading("input", "75 ohm termination at the connector, then ESD, then AC coupling (TVP7002: 0.1 uF; "
              "SOG inputs: 1 nF). CVBS and Y also reach spare ADC inputs, so luma can be digitised.")
    for n in ("R", "G", "B", "CVBS", "Y"):
        b.res("input", "75", f"VIN_{n}", "GND")
    b.put("input", stk("Power_Protection", "TPD4E05U06DQA"), "D", "TPD4E05U06DQAR",
          {3: "GND", 8: "GND", 6: None, 7: None, 9: None, 10: None, **esd[0]}, "USON10", lcsc="C138714")
    b.put("input", stk("Power_Protection", "TPD4E05U06DQA"), "D", "TPD4E05U06DQAR",
          {3: "GND", 8: "GND", 6: None, 7: None, 9: None, 10: None, **esd[1]}, "USON10", lcsc="C138714",
          note=None if audio_tvs else "Audio channels sit after the coupling cap, where the signal rides on VCOM")
    if audio_tvs:
        b.heading("input", "Audio ESD before the coupling caps. The parts are bidirectional: a one-way clamp conducts at "
                  "about -0.6 V, and a full-scale input swings to -3 V here.")
        for ch in ("L", "R"):
            b.put("input", stk("Device", "D_TVS"), "D", "PESD5V0U1BL", {1: f"AIN_{ch}", 2: "GND"}, "TVS1006", lcsc="C85389")
    b.cap("input", "100n", "VIN_R", "TVP_RIN1")
    b.cap("input", "100n", "VIN_G", "TVP_GIN1")
    b.cap("input", "100n", "VIN_B", "TVP_BIN1")
    b.cap("input", "100n", "VIN_CVBS", "TVP_GIN2")
    b.cap("input", "100n", "VIN_Y", "TVP_GIN3")
    b.cap("input", "1n", "VIN_G", "TVP_SOGIN1")
    b.cap("input", "1n", "VIN_CVBS", "TVP_SOGIN2")
    b.cap("input", "1n", "VIN_Y", "TVP_SOGIN3")
    b.heading("input", "Unused TVP7002 analog inputs: 10 nF to GND (SLES206C Table 1).")
    for n in ("TVP_RIN2", "TVP_RIN3", "TVP_GIN4", "TVP_BIN2", "TVP_BIN3"):
        b.cap("input", "10n", n)


# ================================================================ TVP7002 sheet
def tvp_nets(channels):
    """TVP7002 pin -> net. Data bits 9..2 of the given channels are wired; the rest of the bus is open."""
    nets = {}
    for p, n in table("tvp7002"):
        m = re.match(r"^([RGB])_(\d)$", n)
        if m:
            bit = int(m.group(2))
            nets[p] = f"TVP_{m.group(1)}{bit}" if (bit >= 2 and m.group(1) in channels) else None
            continue
        nets[p] = {
            "RIN_1": "TVP_RIN1", "RIN_2": "TVP_RIN2", "RIN_3": "TVP_RIN3", "GIN_1": "TVP_GIN1",
            "GIN_2": "TVP_GIN2", "GIN_3": "TVP_GIN3", "GIN_4": "TVP_GIN4", "BIN_1": "TVP_BIN1",
            "BIN_2": "TVP_BIN2", "BIN_3": "TVP_BIN3", "SOGIN_1": "TVP_SOGIN1", "SOGIN_2": "TVP_SOGIN2",
            "SOGIN_3": "TVP_SOGIN3", "DATACLK": "TVP_DATACLK", "EXT_CLK": "TVP_EXTCLK",
            "PWDN": "TVP_PWDN", "RESETB": "TVP_RESETn", "TMS": "GND", "I2CA": "GND",
            "FILT1": "TVP_FILT1", "FILT2": "TVP_FILT2", "PLL_F": "TVP_PLLF", "SCL": "I2C_SCL",
            "SDA": "I2C_SDA", "CLAMP": "GND", "COAST": "GND", "VSYNC_A": "GND", "VSYNC_B": "GND",
            "HSYNC_A": "GND", "HSYNC_B": "GND", "FIDOUT": "TVP_FIDOUT", "VSOUT": "TVP_VSOUT",
            "HSOUT": "TVP_HSOUT", "SOGOUT": "TVP_SOGOUT",
            "NSUB": "GND", "A33VDD": "+3V3A", "A33GND": "GND", "AGND": "GND", "AVDD": "TVP_AVDD",
            "PLL_AVDD": "TVP_PLLVDD", "PLL_AGND": "GND", "DGND": "GND", "GND": "GND",
            "DVDD": "+1V9D", "IOGND": "GND", "IOVDD": "+3V3",
        }[n]
    nets["101"] = "GND"
    return nets


def tvp_part(b, tvp, nets):
    for u in (1, 2, 3):
        b.put("tvp", tvp, "U", "TVP7002PZP", {k: v for k, v in nets.items()
                                               if any(pp[3] == u for pp in tvp.pins[str(k)])},
              "TVP", unit=u, lcsc="C3824085", ref="U1")


def tvp_pll_filter(b):
    b.heading("tvp", "H-PLL loop filter (SLES206C Figure 4): 1.5k + 100n FILT1-PLL_F, 4.7n FILT2-PLL_F.")
    b.res("tvp", "1.5k", "TVP_FILT1", "TVP_FILT1R")
    b.cap("tvp", "100n", "TVP_FILT1R", "TVP_PLLF")
    b.cap("tvp", "4.7n", "TVP_FILT2", "TVP_PLLF")


def tvp_oscillator(b):
    b.heading("tvp", "27 MHz reference on EXT_CLK for mode detection (SLES206C recommends 27 MHz; "
              "the internal reference is about 6.5 MHz and imprecise).")
    b.put("tvp", stk("Oscillator", "ASE-xxxMHz"), "X", "27MHz", {1: "OSC_VDD", 2: "GND", 3: "TVP_EXTCLK", 4: "OSC_VDD"},
          "OSC3225", lcsc="C725995")
    b.bead("tvp", "+3V3", "OSC_VDD")
    b.cap("tvp", "100n", "OSC_VDD")
    b.cap("tvp", "10n", "OSC_VDD")


def tvp_sync_series(b):
    """22R series on the clock and sync outputs (the data bits are the caller's: the boards differ)."""
    for src, dst in (("TVP_DATACLK", "VD_PCLK"), ("TVP_HSOUT", "VD_HS"), ("TVP_VSOUT", "VD_VS"),
                     ("TVP_FIDOUT", "VD_FID"), ("TVP_SOGOUT", "VD_SOG")):
        b.res("tvp", "22", src, dst)


def tvp_decoupling(b):
    b.heading("tvp", "Supply decoupling. SLES206C gives no values; this follows the OSSC: ferrites on "
              "AVDD and PLL_AVDD, 100n per pin, bulk per rail.")
    b.bead("tvp", "+1V9A", "TVP_AVDD")
    b.bead("tvp", "+1V9A", "TVP_PLLVDD")
    for _ in range(4):
        b.cap("tvp", "100n", "TVP_AVDD")
    b.cap("tvp", "10u", "TVP_AVDD")
    for _ in range(2):
        b.cap("tvp", "100n", "TVP_PLLVDD")
    b.cap("tvp", "1u", "TVP_PLLVDD")
    for _ in range(2):
        b.cap("tvp", "100n", "+1V9D")
    b.cap("tvp", "10u", "+1V9D")
    for _ in range(4):
        b.cap("tvp", "100n", "+3V3A")
    b.cap("tvp", "10u", "+3V3A")
    for _ in range(4):
        b.cap("tvp", "100n", "+3V3")
    b.cap("tvp", "10u", "+3V3")


# ================================================================ audio sheet
def audio_sheet(b, pcm):
    b.heading("audio", "PCM2903C on its own USB 2.0 Type-C port. TI documents the PCM2903C self-powered only "
              "(SBFS038A Figure 41), so a 3.3 V LDO makes its supply from this port's VBUS.")
    b.put("audio", stk("Connector", "USB_C_Receptacle_USB2.0_16P"), "J", "USB_C_AUDIO", {
        "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "A4": "VBUS_AUD", "A9": "VBUS_AUD",
        "B4": "VBUS_AUD", "B9": "VBUS_AUD", "A5": "AUD_CC1", "B5": "AUD_CC2", "A6": "AUD_DP_C",
        "B6": "AUD_DP_C", "A7": "AUD_DM_C", "B7": "AUD_DM_C", "A8": None, "B8": None, "SH": "GND"},
        "USBC", lcsc="C165948", ref="J3")
    b.res("audio", "5.1k", "AUD_CC1", "GND")
    b.res("audio", "5.1k", "AUD_CC2", "GND")
    b.put("audio", stk("Power_Protection", "USBLC6-2SC6"), "D", "USBLC6-2SC6",
          {1: "AUD_DP_C", 6: "AUD_DP_C", 3: "AUD_DM_C", 4: "AUD_DM_C", 2: "GND", 5: "VBUS_AUD"}, "SOT23-6", lcsc="C7519")
    b.heading("audio", "D+/D-: 22R series; 1.5k D+ pull-up on the connector side (Figure 41). TI gates the "
              "pull-up with an AND of VDD and VBUS; here VDD only exists when VBUS does, so it goes to +3V3_AUD.")
    b.res("audio", "22", "AUD_DP_C", "AUD_DP")
    b.res("audio", "22", "AUD_DM_C", "AUD_DM")
    b.res("audio", "1.5k", "AUD_DP_C", "+3V3_AUD")
    b.put("audio", stk("Regulator_Linear", "TLV75533PDBV"), "U", "TLV75533PDBVR",
          {1: "VBUS_AUD", 2: "GND", 3: "VBUS_AUD", 4: None, 5: "+3V3_AUD"}, "SOT23-5", lcsc="C404027")
    b.cap("audio", "1u", "VBUS_AUD")
    b.cap("audio", "10u", "+3V3_AUD")
    b.heading("audio", "PCM2903C wiring per Figure 41: VBUS pin and SEL0 to VDD; SEL1 to the port VBUS with "
              "1M to GND; 10 uF on every supply pin and VCOM; 12 MHz crystal with 1M across it. "
              "DAC, S/PDIF and HID pins unused.")
    pcm_nets = {"1": "AUD_DP", "2": "AUD_DM", "3": "+3V3_AUD", "4": "GND", "5": None, "6": None, "7": None,
                "8": "+3V3_AUD", "9": "AUD_SEL1", "10": "+3V3_AUD", "11": "GND", "12": "AUD_VINL",
                "13": "AUD_VINR", "14": "AUD_VCOM", "15": None, "16": None, "17": "+3V3_AUD", "18": "GND",
                "19": "+3V3_AUD", "20": "AUD_XO", "21": "AUD_XI", "22": "GND", "23": "+3V3_AUD",
                "24": None, "25": None, "26": "GND", "27": "+3V3_AUD", "28": None}
    b.put("audio", pcm, "U", "PCM2903CDBR", pcm_nets, "PCM", lcsc="C2861593")
    b.res("audio", "1M", "VBUS_AUD", "AUD_SEL1")
    b.res("audio", "1M", "AUD_SEL1", "GND")
    for _ in range(5):
        b.cap("audio", "10u", "+3V3_AUD")
    for _ in range(5):
        b.cap("audio", "100n", "+3V3_AUD")
    b.cap("audio", "10u", "AUD_VCOM")
    b.put("audio", stk("Device", "Crystal_GND24"), "Y", "12MHz", {1: "AUD_XI", 3: "AUD_XO", 2: "GND", 4: "GND"},
          "XTAL3225", lcsc="C9002")
    b.res("audio", "1M", "AUD_XI", "AUD_XO")
    b.cap("audio", "33p", "AUD_XI")
    b.cap("audio", "33p", "AUD_XO")
    b.heading("audio", "Line input: 2.2 uF coupling, then 10k into the 30k ADC input (x0.75, so 2.6 Vpp "
              "maps to the 1.98 Vpp full scale) with 330 pF to GND (anti-alias pole ~48 kHz).")
    for ch in ("L", "R"):
        b.cap("audio", "2.2u", f"AIN_{ch}", f"AIN_{ch}_C")
        b.res("audio", "10k", f"AIN_{ch}_C", f"AUD_VIN{ch}")
        b.cap("audio", "330p", f"AUD_VIN{ch}")


def audio_i2s_sheet(b, adc):
    """PCM1860 line-in ADC as I2S master at 48 kHz (SLAS831D). All of it runs from 3.3 V."""
    b.heading("audio", "PCM1860 hardware-controlled ADC. AVDD comes from the 3.3 V LDO (+3V3A) through a bead, DVDD and "
              "IOVDD from the board's +3V3; no 5 V analog rail. LDO is the internal 1.8 V regulator's decoupling pin.")
    b.put("audio", adc, "U", "PCM1860DBT", {
        "1": None, "2": None, "3": "AUD_VINL", "4": "AUD_VINR", "5": None, "6": "AUD_VREF", "7": "GND",
        "8": "AUD_AVDD", "9": None, "10": "GND", "11": "AUD_LDO", "12": "GND", "13": "+3V3", "14": "+3V3",
        "15": "AUD_SCKI", "16": "AUD_LRCK", "17": "AUD_BCK", "18": "AUD_DOUT", "19": "AUD_INT", "20": "GND",
        "21": "GND", "22": "GND", "23": "GND", "24": "GND", "25": "GND", "26": "+3V3",
        "27": None, "28": None, "29": None, "30": None}, "PCM1860", lcsc="C1520799")
    b.bead("audio", "+3V3A", "AUD_AVDD")
    b.cap("audio", "10u", "AUD_AVDD")
    b.cap("audio", "100n", "AUD_AVDD")
    b.cap("audio", "1u", "AUD_VREF")
    b.cap("audio", "10u", "AUD_LDO")
    b.cap("audio", "100n", "AUD_LDO")
    b.cap("audio", "10u", "+3V3")
    b.cap("audio", "100n", "+3V3")
    b.heading("audio", "Mode pins: MD1:MD0 = 01, master at 512 fs; MD4 low, I2S format; MD3 low, FIR filter; "
              "MD6:MD5:MD2 = 000, VINL1/VINR1 single-ended at 0 dB. INT is pulled high for active mode.")
    b.res("audio", "10k", "AUD_INT", "+3V3")
    b.heading("audio", "24.576 MHz oscillator into SCKI (3.3 V CMOS): 512 fs = 48 kHz. XI is grounded and XO open, "
              "because the crystal input is not used.")
    b.put("audio", stk("Oscillator", "ASE-xxxMHz"), "X", "24.576MHz",
          {1: "AUD_OSC_VDD", 2: "GND", 3: "AUD_OSC", 4: "AUD_OSC_VDD"}, "OSC3225", lcsc="C5203547")
    b.bead("audio", "+3V3", "AUD_OSC_VDD")
    b.cap("audio", "100n", "AUD_OSC_VDD")
    b.res("audio", "22", "AUD_OSC", "AUD_SCKI")
    b.heading("audio", "I2S to the CH32H417 SAI block B, 22R at the source: SD PF6, SCK PF8, FS PF9 (all AF6). "
              "FS is delayed by about 90 ns: the SAI needs it to change after BCK falls, and the ADC may do it 10 ns before. "
              "FS also goes to PA7 (TIM10_CH2, AF9), so a timer can stamp it against VSYNC on PA1 (TIM9_CH2).")
    b.res("audio", "22", "AUD_DOUT", "SAI_SD")
    b.res("audio", "22", "AUD_BCK", "SAI_SCK")
    b.res("audio", "2k", "AUD_LRCK", "SAI_FS")
    b.cap("audio", "33p", "SAI_FS")
    b.heading("audio", "Line input: 10 uF coupling, then 100R and 10 nF at the pin (SLAS831D Figure 61). Full scale "
              "is 2.1 Vrms, so the PS1's line level goes in without a divider. The pins bias to AVDD/2.")
    for ch in ("L", "R"):
        b.cap("audio", "10u", f"AIN_{ch}", f"AIN_{ch}_C")
        b.res("audio", "100", f"AIN_{ch}_C", f"AUD_VIN{ch}")
        b.cap("audio", "10n", f"AUD_VIN{ch}")
