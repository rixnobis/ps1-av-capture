#!/usr/bin/env python3
"""Generate the ps1-av-hat schematic: a one-channel daughterboard for the Maker go CH32H417QEU6.

Root sheet plus input, tvp7002, power, audio and mcu sheets. Derived from tools/gen_sch.py
(the FX3 design): the symbol/emission library tools/sch_lib.py, with its PROJECT constant
overridden, and the layout and shared circuit blocks in tools/sch_board.py. Run hat/build.sh
to regenerate, run ERC and export the PDF.
"""
import sys
from pathlib import Path

HAT = Path(__file__).resolve().parent.parent
REPO = HAT.parent
sys.path.insert(0, str(REPO / "tools"))
import sch_lib as L  # noqa: E402
import sch_board as SB  # noqa: E402
from sch_board import stk  # noqa: E402

L.PROJECT = "ps1-av-hat"
L.REV = "C"

# Deterministic UUIDs: sch_lib.uid() is random; override it at runtime with uuid5 over a stable key
# (sheet name + ref + unit for symbols, sheet name + kind for the rest, plus a per-key counter).
import uuid as _uuid
_NS = _uuid.UUID("2f0c7a54-9b1e-4d36-8a77-5c1d0e9b4a10")
_ctx = ["lib"]
_cnt = {}


def _det_uid():
    k = _ctx[-1]
    _cnt[k] = _cnt.get(k, 0) + 1
    return str(_uuid.uuid5(_NS, f"{k}#{_cnt[k]}"))


def _with_ctx(fn, keyf):
    def wrapper(self, *a, **kw):
        _ctx.append(keyf(self, *a, **kw))
        try:
            return fn(self, *a, **kw)
        finally:
            _ctx.pop()
    return wrapper


L.uid = _det_uid
_orig_init = L.Sheet.__init__


def _init(self, name, *a, **kw):
    _ctx.append(f"sheet:{name}")
    try:
        _orig_init(self, name, *a, **kw)
    finally:
        _ctx.pop()


L.Sheet.__init__ = _init
L.Sheet.place = _with_ctx(L.Sheet.place, lambda self, sym, ref, value, x, y, nets, unit=1, **kw: f"{self.name}:{ref}:u{unit}")
L.Sheet.text = _with_ctx(L.Sheet.text, lambda self, *a, **kw: f"{self.name}:text")
ROOT = HAT                      # sheets are written next to ps1-av-hat.kicad_pro
ROOT_UUID = "7b1d4e86-3a52-4c9f-8d07-1e5a9b3c6f22"

# ---------------------------------------------------------------- footprints, parts
FP = {
    "R0402": "Resistor_SMD:R_0402_1005Metric",
    "RN0402": "Resistor_SMD:R_Array_Convex_4x0402",
    "C0402": "Capacitor_SMD:C_0402_1005Metric",
    "C0603": "Capacitor_SMD:C_0603_1608Metric",
    "C0805": "Capacitor_SMD:C_0805_2012Metric",
    "FB0603": "Inductor_SMD:L_0603_1608Metric",
    "L4030": "Inductor_SMD:L_Sunlord_SWPA4030S",
    "SOT23-5": "Package_TO_SOT_SMD:SOT-23-5",
    "SOT23-6": "Package_TO_SOT_SMD:SOT-23-6",
    "BUCK": "ps1-av-capture:SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR",
    "TVP": "ps1-av-capture:HTQFP-100_L14.0-W14.0-P0.50-LS16.0-BL-EP6.2",
    "FX3": "ps1-av-capture:BGA-121_L10.0-W10.0-R11-C11-P0.80-TL",
    "PCM1860": "Package_SO:TSSOP-30_4.4x7.8mm_P0.5mm",
    "USB3B": "ps1-av-capture:USB-B-TH_9P-L18.5-W12.0",
    "USBC": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "XTAL3225": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
    "OSC3225": "Oscillator:Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm",
    "SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "USON10": "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
    "TVS1006": "Diode_SMD:D_SOD-882",
    "LED0603": "LED_SMD:LED_0603_1608Metric",
    "LED1615RGB": "ps1-av-capture:LED-ARRAY-SMD_4P-L1.6-W1.5-BR_XL-1615RGBC-RF",
    "JTAG": "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD",
    "PHD14": "Connector_JST:JST_PHD_B14B-PHDSS_2x07_P2.00mm_Vertical",
    "HDR3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "HDR2": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "SW": "Button_Switch_SMD:SW_SPST_TL3342",
    "MH": "MountingHole:MountingHole_3.2mm_M3",
    "SOCKET": "ps1-av-hat:Socket_3x19_P2.54_MakerGo",
    "TP": "TestPoint:TestPoint_Pad_D1.0mm",
}

# LCSC numbers: tools/check_lcsc.py reads each one back from JLC and checks the
# description against the value before the BOM is trusted.
LCSC_PASSIVE = {
    ("R0402", "22"): "C25092", ("R0402", "0"): "C17168", ("R0402", "75"): "C25133", ("R0402", "200 1%"): "C25087",
    ("R0402", "1k"): "C11702", ("R0402", "100"): "C25076", ("R0402", "470"): "C25117", ("R0402", "1.5k"): "C25867", ("R0402", "2k"): "C4109",
    ("R0402", "2.2k"): "C25879", ("R0402", "5.1k"): "C25905", ("R0402", "6.04k 1%"): "C97819",
    ("R0402", "10k"): "C25744", ("R0402", "22.6k 1%"): "C26960", ("R0402", "33.2k 1%"): "C122548",
    ("R0402", "5.76k 1%"): "C5153969", ("R0402", "100k"): "C25741", ("R0402", "1M"): "C26083",
    ("C0402", "33p"): "C1562", ("C0402", "12p"): "C1547", ("C0402", "330p"): "C13533",
    ("C0402", "1n"): "C1523", ("C0402", "2.2n"): "C1531", ("C0402", "4.7n"): "C1538",
    ("C0402", "10n"): "C15195", ("C0402", "100n"): "C1525", ("C0402", "1u"): "C52923",
    ("C0603", "2.2u"): "C23630", ("C0603", "10u"): "C19702", ("C0805", "22u"): "C45783",
    ("FB0603", "600R"): "C108301", ("L4030", "2.2u"): "C36409",
}
TVP = SB.build_tvp(FP["TVP"])
ADC = SB.build_pcm1860(FP["PCM1860"])

# ---------------------------------------------------------------- sheets and placement
BOARD = SB.Board(ROOT_UUID, {
    "input": ("Input", "input.kicad_sch", "AV multi-out input, termination, ESD", "A3"),
    "tvp": ("TVP7002", "tvp7002.kicad_sch", "TVP7002 RGB digitiser", "A2"),
    "power": ("Power", "power.kicad_sch", "Power from the dev-board headers", "A2"),
    "audio": ("Audio", "audio.kicad_sch", "PCM1860 line-in ADC, I2S to the MCU", "A2"),
    "mcu": ("MCU", "mcu.kicad_sch", "CH32H417 dev-board headers and bus control", "A2"),
}, {"U": 1, "J": 5}, FP, LCSC_PASSIVE, side_text=True)  # U1 TVP7002, J1 pigtail, J4/J5 board headers are assigned by hand
heading, put, res, cap = BOARD.heading, BOARD.put, BOARD.res, BOARD.cap

# ================================================================ input sheet
# J1 and ESD channel order follow the layout: audio at the top next to the ADC, then the video inputs in
# the order the TVP7002 presents them (Y and CVBS on its north side, then G, R, B down the west side), so
# no analog trace crosses another. J1 sits on the underside and the cable plugs in from below; turned over, pin 1
# is at the bottom end of the row, so the list reads from there up. The pigtail is wired to match (hat/README.md).
SB.input_sheet(BOARD, "the FX3 project docs/design.md",
               j1=("VIN_B", "VIN_R", "VIN_G", "VIN_CVBS", "VIN_Y", "AIN_R", "AIN_L"),
               # flow-through: the clamp's NC pads 10, 9, 7, 6 carry on the channel opposite, so each trace runs
               # straight under the part instead of around it
               esd=({1: "VIN_G", 10: "VIN_G", 2: "VIN_R", 9: "VIN_R", 4: "VIN_B", 7: "VIN_B", 5: None},
                    {1: None, 2: None, 4: "VIN_Y", 7: "VIN_Y", 5: "VIN_CVBS", 6: "VIN_CVBS"}), audio_tvs=True)

# ================================================================ TVP7002 sheet
# Only G[9:2] (Y) and B[9:2] (C) are used; R[9:2] and all bits below 2 are left open.
tvp_nets = SB.tvp_nets("GB")
heading("tvp", "TVP7002 on 3.3 V IOVDD. The H417 VIO18 rail MUST be 3.3 V from power-up: fit 0R at "
        "R39 of the Maker go before the hat is plugged in. The VIO18 pins take at most VIO18 + 0.3 V, and "
        "R9, R10, R27 and R28 pull four of them to +3V3 before any firmware runs.")
heading("tvp", "Sync comes from SOGIN (composite or luma; the PS1 has no sync pin), so the "
        "digital HSYNC/VSYNC inputs are grounded as unused. I2C address B8h (I2CA low).")
SB.tvp_part(BOARD, TVP, tvp_nets)
SB.tvp_pll_filter(BOARD)
heading("tvp", "Control. RESETB is held low by 2.2k until the CH32H417 releases it (TVP_RESETn is an MCU "
        "GPIO, PA4), so the TVP7002 stays in reset until firmware is up (SLES206C: no I2C activity before "
        "reset completes). PWDN 2.2k to GND (Figure 8). I2C bus: 2.2k pull-ups to +3V3.")
res("tvp", "2.2k", "TVP_RESETn", "GND")
res("tvp", "2.2k", "TVP_PWDN", "GND")
res("tvp", "2.2k", "I2C_SCL", "+3V3")
res("tvp", "2.2k", "I2C_SDA", "+3V3")
SB.tvp_oscillator(BOARD)
heading("tvp", "Output bus: 22R series at the source (SLEA084), only the 16 bits used plus clock and syncs. "
        "4 x 0402 arrays: their 0.5 mm pitch is the TVP7002's, so each output runs straight into its "
        "resistor. G[9:2] -> VD_Y7..0 (luma), B[9:2] -> VD_C7..0 (chroma); R[9:2] are unconnected.")


def array4(pairs):
    """One 4 x 22R array: pairs = [(TVP net, bus net)] for elements 1-8, 2-7, 3-6, 4-5."""
    nets = {}
    for i, (a, b) in enumerate(pairs):
        nets[1 + i], nets[8 - i] = a, b
    put("tvp", stk("Device", "R_Pack04"), "RN", "22 x4", nets, "RN0402", lcsc="C25499")


# element 1 is at the right-hand end seen from the TVP7002's side of each array (hat placement)
for ch, name in (("B", "C"), ("G", "Y")):
    for bits in ((6, 7, 8, 9), (2, 3, 4, 5)):
        array4([(f"TVP_{ch}{k}", f"VD_{name}{k - 2}") for k in bits])
array4([("TVP_SOGOUT", "VD_SOG"), ("TVP_HSOUT", "VD_HS"), ("TVP_VSOUT", "VD_VS"), ("TVP_FIDOUT", "VD_FID")])
res("tvp", "22", "TVP_DATACLK", "VD_PCLK")
SB.tvp_decoupling(BOARD)

# ================================================================ power sheet
heading("power", "Power comes from the dev-board headers: +5V (J4 pins 7-9) and +3V3 (J4 pins 10-12); "
        "no USB 3 connector. +3V3 feeds TVP7002 IOVDD, the oscillator, pull-ups and the bus-control gate. "
        "+5V feeds one TPS563201 buck to 2.5 V (SLVSD90B Table 7-2: R2 = 10k, L = 2.2 uH, 2 x 22 uF out), "
        "which is the pre-regulator for the 1.9 V LDOs (OSSC pattern). EN has an internal pull-down, so it is "
        "tied up through 100k.")
cap("power", "10u", "+5V")
for out, r1 in (("+2V5", "22.6k 1%"),):
    tag = out.strip("+")
    put("power", stk("Regulator_Switching", "TPS563201"), "U", "TPS563201DDCR", {
        1: "GND", 2: f"SW_{tag}", 3: "+5V", 4: f"FB_{tag}", 5: f"EN_{tag}", 6: f"BST_{tag}"},
        "BUCK", lcsc="C116592")
    cap("power", "10u", "+5V")
    cap("power", "100n", "+5V")
    res("power", "100k", "+5V", f"EN_{tag}")
    cap("power", "100n", f"BST_{tag}", f"SW_{tag}")
    put("power", stk("Device", "L"), "L", "2.2u", {1: f"SW_{tag}", 2: out}, "L4030")
    cap("power", "22u", out)
    cap("power", "22u", out)
    res("power", r1, out, f"FB_{tag}")
    res("power", "10k", f"FB_{tag}", "GND")
heading("power", "LDOs: 2.5 V -> 1.9 V for TVP7002 AVDD/PLL and DVDD (two TLV75519, 500 mA); "
        "+5V -> 3.3 V for TVP7002 A33VDD alone (TLV75733, 1 A), kept off the board's 3V3 rail.")
for out in ("+1V9A", "+1V9D"):
    put("power", stk("Regulator_Linear", "TLV75519PDBV"), "U", "TLV75519PDBVR",
        {1: "+2V5", 2: "GND", 3: "+2V5", 4: None, 5: out}, "SOT23-5", lcsc="C2865381")
    cap("power", "1u", "+2V5")
    cap("power", "1u", out)
put("power", stk("Regulator_Linear", "TLV75733PDBV"), "U", "TLV75733PDBVR",
    {1: "+5V", 2: "GND", 3: "+5V", 4: None, 5: "+3V3A"}, "SOT23-5", lcsc="C485517")
cap("power", "1u", "+5V")
cap("power", "1u", "+3V3A")
heading("power", "Power LED on +3V3, mounting holes.")
put("power", stk("Device", "LED"), "D", "GREEN", {1: "PWR_LED_K", 2: "+3V3"}, "LED0603", lcsc="C2986059")
res("power", "1k", "PWR_LED_K", "GND")
for _ in range(4):
    put("power", stk("Mechanical", "MountingHole"), "H", "M3", {}, "MH")

# ================================================================ audio sheet
SB.audio_i2s_sheet(BOARD, ADC)


# ================================================================ mcu sheet
# Pin -> CH32H417 port, as wired by the Maker go CH32H417QEU6 headers. Pins not listed are open.
# Column-wise numbering: column k holds pins 3k-2, 3k-1, 3k.
#   J4 (U12): 1-3 DCDC_VIN (unused)  4-6,13-16 GND  7-9 +5V  10-12 +3V3
#     17 MCU_RD_N  PB11     open: 18 RDNE PB10, 20 WRNF PE14, 24 AF# PE10
#     28 I2C_SDA   PF13     29 I2C_SCL  PF12     30 VD_PCLK  PF11
#     43 VD_HS     PA0      42 VD_VS    PA1      41 VD_FID   PA2      40 VD_SOG   PA3
#     39 TVP_RESETn PA4     38 CAP_EN_N PA5
#     54 SAI_SD    PF6      52 SAI_SCK  PF8      51 SAI_FS   PF9      36 SAI_FS   PA7 (timer capture)
#   J5 (U13): 1 MCU_OE_N PB12   2 UHSIF_WR_N PB13   3 UHSIF_CS_N PB14
#     UHSIF D0-D7 = chroma, D8-D15 = luma, so the 16-bit words land in memory as UYVY (Cb Y Cr Y). The
#     other way round (YUY2) would cross the two byte groups over each other between U1 and J5.
#     7 VD_C0 PD10   8 VD_C1 PD11   9 VD_C2 PD12   10 VD_C3 PD13   11 VD_C4 PD14   12 VD_C5 PD15
#     13 VD_C6 PF0   14 VD_C7 PF1   15 VD_Y0 PF2   16 VD_Y1 PC6    17 VD_Y2 PC7    18 VD_Y3 PC8
#     19 VD_Y4 PC9   25 VD_Y5 PA13  26 VD_Y6 PA14  27 VD_Y7 PA15
J4_NETS = {1: None, 2: None, 3: None, 4: "GND", 5: "GND", 6: "GND", 7: "+5V", 8: "+5V", 9: "+5V",
           10: "+3V3", 11: "+3V3", 12: "+3V3", 13: "GND", 14: "GND", 15: "GND", 16: "GND",
           17: "MCU_RD_N",
           28: "I2C_SDA", 29: "I2C_SCL", 30: "VD_PCLK", 43: "VD_HS", 42: "VD_VS", 41: "VD_FID",
           40: "VD_SOG", 39: "TVP_RESETn", 38: "CAP_EN_N",
           54: "SAI_SD", 52: "SAI_SCK", 51: "SAI_FS", 36: "SAI_FS"}
J5_NETS = {1: "MCU_OE_N", 2: "UHSIF_WR_N", 3: "UHSIF_CS_N"}
J5_NETS.update({7 + i: f"VD_C{i}" for i in range(8)})
J5_NETS.update({15 + i: f"VD_Y{i}" for i in range(5)})
J5_NETS.update({25: "VD_Y5", 26: "VD_Y6", 27: "VD_Y7"})
SOCKET_NOTE = "Female 2.54 mm 3x19 socket to be sourced (no LCSC part chosen yet); mates with the Maker go header"
for jref, jval, jnets in (("J4", "MAKERGO_U12", J4_NETS), ("J5", "MAKERGO_U13", J5_NETS)):
    heading("mcu", f"{jref}: Maker go CH32H417QEU6 header {jval[-3:]} (3x19, 2.54 mm, pins 1..57 column-wise). "
            "Pin-to-port table in gen_hat_sch.py.", width=70.0)
    put("mcu", stk("Connector_Generic", "Conn_01x57"), "J", jval,
        {i: jnets.get(i) for i in range(1, 58)}, "SOCKET", ref=jref, note=SOCKET_NOTE)
heading("mcu", "+3V3 bulk at the header: 10u + 100n.")
cap("mcu", "10u", "+3V3")
cap("mcu", "100n", "+3V3")
heading("mcu", "Bus control. UHSIF CS# and WR# (active low) are driven low together during each line: "
        "Y = CAP_EN_N AND CAP_QUAL. CAP_EN_N idles high through 10k and stays high while capturing, so HSOUT, "
        "active high, pauses the bus between lines: UHSIF drops the words that arrive while it changes buffers. "
        "The DNP 0R to +3V3 is the alternative, no pause. The 0R CS#-WR# link lets them be split.")
put("mcu", stk("74xGxx", "74LVC1G08"), "U", "74LVC1G08GV", {
    1: "CAP_EN_N", 2: "CAP_QUAL", 3: "GND", 4: "UHSIF_CS_N", 5: "+3V3"}, "SOT23-5", lcsc="C19829591")
cap("mcu", "100n", "+3V3")
res("mcu", "10k", "CAP_EN_N", "+3V3")
res("mcu", "0", "CAP_QUAL", "+3V3", dnp=True)
res("mcu", "0", "VD_HS", "CAP_QUAL")
res("mcu", "0", "UHSIF_CS_N", "UHSIF_WR_N")
heading("mcu", "MCU_OE_N and MCU_RD_N: 1k pull-ups to +3V3 (the board loads OE# with an LED to VDDIO). "
        "RDNE, WRNF and AF# are not used; probe them at the J4 solder joints 18, 20 and 24.")
res("mcu", "1k", "MCU_OE_N", "+3V3")
res("mcu", "1k", "MCU_RD_N", "+3V3")

# ================================================================ power flags, write
BOARD.write(ROOT, "ps1-av-hat.kicad_sch", "ps1-av-hat: one-channel PS1 RGB + audio hat for CH32H417",
            "ps1-av-hat, one channel. TVP7002 digitises the PS1 analog RGB (16-bit Y/C bus) into the "
            "CH32H417 dev board via two 3x19 headers,\na PCM1860 sends the line audio to the "
            "same board over I2S.")
