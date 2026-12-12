#!/usr/bin/env python3
"""Generate the ps1-av-capture schematic: a root sheet plus five sub-sheets.

Nets are carried by global labels on every pin stub, so a net name is the same on every
sheet. Run tools/build.sh to regenerate, run ERC and export the PDF.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sch_board as SB  # noqa: E402
import sch_lib as L  # noqa: E402
from sch_board import POWER_NAMES, et, stk, table  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROOT_UUID = "2f6a9c51-7d3e-4b08-9e1a-6c4d2b8f0a11"

# ---------------------------------------------------------------- footprints, parts
FP = {
    "R0402": "Resistor_SMD:R_0402_1005Metric",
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
    "PCM": "Package_SO:SSOP-28_5.3x10.2mm_P0.65mm",
    "USB3B": "ps1-av-capture:USB-B-TH_9P-L18.5-W12.0",
    "USBC": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "XTAL3225": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
    "OSC3225": "Oscillator:Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm",
    "SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "USON10": "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
    "LED0603": "LED_SMD:LED_0603_1608Metric",
    "LED1615RGB": "ps1-av-capture:LED-ARRAY-SMD_4P-L1.6-W1.5-BR_XL-1615RGBC-RF",
    "JTAG": "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD",
    "PHD14": "Connector_JST:JST_PHD_B14B-PHDSS_2x07_P2.00mm_Vertical",
    "HDR3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "HDR2": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "SW": "Button_Switch_SMD:SW_SPST_TL3342",
    "MH": "MountingHole:MountingHole_3.2mm_M3",
}

# LCSC numbers: tools/check_lcsc.py reads each one back from JLC and checks the
# description against the value before the BOM is trusted.
LCSC_PASSIVE = {
    ("R0402", "22"): "C25092", ("R0402", "75"): "C25133", ("R0402", "200 1%"): "C25087",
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

# ---------------------------------------------------------------- symbols
def build_fx3():
    rows = table("fx3")
    gpio = lambda b, n: (b, n, et(n))  # noqa: E731
    by = {n: [] for _, n in rows}
    for b, n in rows:
        by.setdefault(n, []).append(b)
    num = lambda n: int(re.search(r"\[(\d+)\]", n).group(1)) if "[" in n else -1  # noqa: E731
    gpif = sorted([(b, n) for b, n in rows if n.startswith("GPIO[") and num(n) <= 45], key=lambda r: num(r[1]))
    gpif.append([(b, n) for b, n in rows if n == "INT#"][0])
    misc_names = [n for _, n in rows if not n.startswith("GPIO[") and not POWER_NAMES.match(n)
                  and n != "INT#" or (n.startswith("GPIO[") and num(n) > 45)]
    misc = [(b, n) for b, n in rows if n in misc_names]
    pwr = [(b, n) for b, n in rows if POWER_NAMES.match(n)]
    assert len(gpif) + len(misc) + len(pwr) == 121, (len(gpif), len(misc), len(pwr))
    half = (len(gpif) + 1) // 2
    u1 = {"left": [gpio(b, n) for b, n in gpif[:half]], "right": [gpio(b, n) for b, n in gpif[half:]]}
    misc.sort(key=lambda r: (r[1].startswith("GPIO") or r[1].startswith("I2C"), r[1]))
    h2 = (len(misc) + 1) // 2
    u2 = {"left": [gpio(b, n) for b, n in misc[:h2]], "right": [gpio(b, n) for b, n in misc[h2:]]}
    pos = [(b, n) for b, n in pwr if not re.search("VSS|GND", n)]
    neg = [(b, n) for b, n in pwr if re.search("VSS|GND", n)]
    pos.sort(key=lambda r: r[1])
    u3 = {"left": [gpio(b, n) for b, n in pos], "right": [gpio(b, n) for b, n in neg]}
    return L.custom("CYUSB3014-BZXI", [u1, u2, u3], footprint=FP["FX3"])


FX3 = build_fx3()
TVP = SB.build_tvp(FP["TVP"])
PCM = SB.build_pcm(FP["PCM"])

# ---------------------------------------------------------------- sheets and placement
BOARD = SB.Board(ROOT_UUID, {
    "input": ("Input", "input.kicad_sch", "AV multi-out input, termination, ESD", "A3"),
    "tvp": ("TVP7002", "tvp7002.kicad_sch", "TVP7002 RGB digitiser", "A2"),
    "fx3": ("FX3", "fx3.kicad_sch", "FX3 USB 3 bridge", "A2"),
    "power": ("Power", "power.kicad_sch", "USB 3 connector and power", "A2"),
    "audio": ("Audio", "audio.kicad_sch", "PCM2903C USB audio", "A2"),
}, {"U": 2, "J": 3}, FP, LCSC_PASSIVE)  # U1 TVP7002, U2 FX3, J1-J3 connectors are assigned by hand
heading, put, res, cap, bead = BOARD.heading, BOARD.put, BOARD.res, BOARD.cap, BOARD.bead

# ================================================================ input sheet
SB.input_sheet(BOARD, "docs/design.md")

# ================================================================ TVP7002 sheet
tvp_nets = SB.tvp_nets("RGB")
heading("tvp", "TVP7002. Sync comes from SOGIN (composite or luma; the PS1 has no sync pin), so the "
        "digital HSYNC/VSYNC inputs are grounded as unused. I2C address B8h (I2CA low).")
SB.tvp_part(BOARD, TVP, tvp_nets)
SB.tvp_pll_filter(BOARD)
heading("tvp", "Control. RESETB is held low by 2.2k until the FX3 firmware releases it, so the TVP7002 "
        "stays in reset while the FX3 boots from the shared I2C bus (SLES206C: no I2C activity before "
        "reset completes). PWDN 2.2k to GND (Figure 8).")
res("tvp", "2.2k", "TVP_RESETn", "GND")
res("tvp", "2.2k", "TVP_PWDN", "GND")
SB.tvp_oscillator(BOARD)
heading("tvp", "Output bus: 22R series at the source (FX3 AN70707 checklist item 9). Top 8 bits of "
        "each channel. 4:4:4 uses DQ[23:0]; 20-bit 4:2:2 uses DQ[15:0] (Y on G, CbCr on B).")
fx3_dq = {}
for i, (ch, bit) in enumerate([(c, b) for c in "BGR" for b in range(2, 10)]):
    fx3_dq[i] = f"{ch}{bit}"
    res("tvp", "22", f"TVP_{ch}{bit}", f"VD_{ch}{bit}")
SB.tvp_sync_series(BOARD)
SB.tvp_decoupling(BOARD)

# ================================================================ FX3 sheet
fx3_nets = {}
for b, n in table("fx3"):
    g = re.match(r"^GPIO\[(\d+)\]$", n)
    if g:
        k = int(g.group(1))
        if k <= 15:
            fx3_nets[b] = "VD_" + fx3_dq[k]
        elif 33 <= k <= 40:
            fx3_nets[b] = "VD_" + fx3_dq[k - 17]
        else:
            fx3_nets[b] = {16: "VD_PCLK", 17: "VD_HS", 18: "VD_VS", 19: "VD_FID", 20: "VD_SOG",
                           30: "FX3_PMODE0", 31: "FX3_PMODE1", 32: "FX3_PMODE2", 45: "TVP_RESETn",
                           50: "LED_R", 51: "LED_G", 52: "LED_B",
                           55: "FX3_UART_TX", 56: "FX3_UART_RX"}.get(k)
        continue
    fx3_nets[b] = {
        "I2C_GPIO[58]": "I2C_SCL", "I2C_GPIO[59]": "I2C_SDA", "INT#": None, "NC": None,
        "CLKIN": None, "CLKIN_32": None, "OTG_ID": None, "TRST#": None,
        "FSLC[0]": "FX3_FSLC", "FSLC[1]": "FX3_FSLC", "FSLC[2]": "FX3_FSLC",
        "RESET#": "FX3_RESETn", "XTALIN": "FX3_XI", "XTALOUT": "FX3_XO",
        "TDI": "FX3_TDI", "TDO": "FX3_TDO", "TMS": "FX3_TMS", "TCK": "FX3_TCK",
        "DP": "USB3_DP", "DM": "USB3_DM", "SSRXM": "USB3_RXN", "SSRXP": "USB3_RXP",
        "SSTXM": "USB3_TXN_C", "SSTXP": "USB3_TXP_C", "R_USB2": "FX3_RUSB2", "R_USB3": "FX3_RUSB3",
        "VBUS": "VBUS", "VBATT": "VBUS", "VDD": "+1V2", "AVDD": "FX3_AVDD",
        "U3TXVDDQ": "FX3_U3TX", "U3RXVDDQ": "FX3_U3RX", "CVDDQ": "FX3_CVDDQ",
        "VIO1": "+3V3", "VIO2": "+3V3", "VIO3": "+3V3", "VIO4": "+3V3", "VIO5": "+3V3",
        "VSS": "GND", "AVSS": "GND", "U3VSSQ": "GND",
    }[n]
heading("fx3", "CYUSB3014. GPIF II takes the TVP7002 bus: DQ[7:0]=B[9:2], DQ[15:8]=G[9:2] (VIO1), "
        "DQ[23:16]=R[9:2] (VIO2), PCLK=DATACLK, CTL[0..3]=HS/VS/FID/SOG. All VIO at 3.3 V.")
for u in (1, 2, 3):
    put("fx3", FX3, "U", "CYUSB3014-BZXI", {k: v for k, v in fx3_nets.items()
                                             if any(pp[3] == u for pp in FX3.pins[k])},
        "FX3", unit=u, lcsc="C57294", ref="U2")
heading("fx3", "19.2 MHz crystal, FSLC[2:0]=000 through one 10k (AN70707 Figure 9). No series "
        "resistor on the crystal (AN70707). Load caps sized for a 12 pF crystal with ~5 pF stray.")
put("fx3", stk("Device", "Crystal_GND24"), "Y", "19.2MHz", {1: "FX3_XI", 3: "FX3_XO", 2: "GND", 4: "GND"},
    "XTAL3225", lcsc="C411225")
cap("fx3", "12p", "FX3_XI")
cap("fx3", "12p", "FX3_XO")
res("fx3", "10k", "FX3_FSLC", "GND")
heading("fx3", "Boot: PMODE F1F = I2C EEPROM, USB fallback (AN70707 Table 9). 10k up/down footprints "
        "on every PMODE pin, only PMODE1 up fitted. Jumper JP1 pulls PMODE0 high = F11, USB boot only.")
for i in range(3):
    res("fx3", "10k", f"FX3_PMODE{i}", "+3V3", dnp=(i != 1))
    res("fx3", "10k", f"FX3_PMODE{i}", "GND", dnp=True)
put("fx3", stk("Connector_Generic", "Conn_01x02"), "JP", "USB_BOOT", {1: "FX3_PMODE0", 2: "FX3_PMODE0_UP"}, "HDR2")
res("fx3", "1k", "FX3_PMODE0_UP", "+3V3")
heading("fx3", "Reset: RC holds RESET# low > 1 ms after power (tRPW 1 ms, tRR 5 ms with a crystal); "
        "button and the JTAG header can also pull it.")
res("fx3", "10k", "FX3_RESETn", "FX3_CVDDQ")
cap("fx3", "1u", "FX3_RESETn")
put("fx3", stk("Switch", "SW_Push"), "SW", "RESET", {1: "FX3_RESETn", 2: "GND"}, "SW", lcsc="C318884")
heading("fx3", "I2C: boot EEPROM and TVP7002 on one bus, 2k pull-ups to VIO5 (AN70707). "
        "24LC1025 A2 must be tied high; A1:A0 = 00.")
put("fx3", stk("Memory_EEPROM", "24LC1025"), "U", "24LC1025-I/SN", {
    1: "GND", 2: "GND", 3: "+3V3", 4: "GND", 5: "I2C_SDA", 6: "I2C_SCL", 7: "GND", 8: "+3V3"},
    "SOIC8", lcsc="C615697")
put("fx3", stk("Memory_EEPROM", "24LC1025"), "U", "24LC1025-I/SN", {
    1: "+3V3", 2: "GND", 3: "+3V3", 4: "GND", 5: "I2C_SDA", 6: "I2C_SCL", 7: "GND", 8: "+3V3"},
    "SOIC8", lcsc="C615697", dnp=True,
    note="Second 128 KB for a firmware image over 128 KB: AN76405 Table 17 device 2 (A2/A1/A0 = Vcc/0/1)")
cap("fx3", "100n", "+3V3")
res("fx3", "2k", "I2C_SCL", "+3V3")
res("fx3", "2k", "I2C_SDA", "+3V3")
heading("fx3", "USB reference resistors (AN70707): R_USB2 6.04k 1%, R_USB3 200R 1%.")
res("fx3", "6.04k 1%", "FX3_RUSB2", "GND")
res("fx3", "200 1%", "FX3_RUSB3", "GND")
heading("fx3", "Debug: JTAG (no external pulls; FX3 has internal ones), UART on GPIO55/56.")
put("fx3", stk("Connector", "Conn_ARM_JTAG_SWD_10"), "J", "JTAG", {
    1: "+3V3", 2: "FX3_TMS", 3: "GND", 4: "FX3_TCK", 5: "GND", 6: "FX3_TDO", 7: None, 8: "FX3_TDI",
    9: "GND", 10: "FX3_RESETn"}, "JTAG")
put("fx3", stk("Connector_Generic", "Conn_01x03"), "J", "UART", {1: "FX3_UART_TX", 2: "FX3_UART_RX", 3: "GND"}, "HDR3")
heading("fx3", "Status LED: common-anode RGB on +3V3, cathodes sunk by GPIO50/51/52 (the unused I2S "
        "balls). Pin order per the XL-1615RGBC-RF datasheet: 1 R, 2 common anode, 3 G, 4 B. "
        "States in docs/design.md.")
put("fx3", stk("Device", "LED_RAGB"), "D", "XL-1615RGBC-RF",
    {1: "LED_R_K", 2: "+3V3", 3: "LED_G_K", 4: "LED_B_K"}, "LED1615RGB", lcsc="C965840")
res("fx3", "470", "LED_R_K", "LED_R")
res("fx3", "100", "LED_G_K", "LED_G")
res("fx3", "100", "LED_B_K", "LED_B")
heading("fx3", "Decoupling per AN70707 Table 3. AVDD, U3TXVDDQ, U3RXVDDQ and CVDDQ each behind a "
        "ferrite (AN70707 Figure 1, Appendix B); 22 uF on each USB 3 supply (datasheet).")
for _ in range(8):
    cap("fx3", "100n", "+1V2")
for _ in range(4):
    cap("fx3", "10n", "+1V2")
cap("fx3", "22u", "+1V2")
bead("fx3", "+1V2", "FX3_AVDD")
cap("fx3", "2.2u", "FX3_AVDD")
cap("fx3", "100n", "FX3_AVDD")
for rail in ("FX3_U3TX", "FX3_U3RX"):
    bead("fx3", "+1V2", rail)
    cap("fx3", "22u", rail)
    cap("fx3", "100n", rail)
bead("fx3", "+3V3", "FX3_CVDDQ")
cap("fx3", "100n", "FX3_CVDDQ")
cap("fx3", "10n", "FX3_CVDDQ")
for _ in range(6):
    cap("fx3", "100n", "+3V3")
for _ in range(5):
    cap("fx3", "10n", "+3V3")
cap("fx3", "1u", "VBUS")
cap("fx3", "100n", "VBUS")

# ================================================================ power sheet
heading("power", "USB 3 Standard-B (FX3). SS TX AC-coupled with 100 nF (placement: docs/design.md). "
        "ESD on the receptacle side of the caps. Shield to GND through 100k || 2.2 nF (AN70707 Figure 35). "
        "SS RX is wired P-to-N (FX3 SSRXP to receptacle SSRX-), which AN70707 p.22 allows, so the "
        "pair reaches the receptacle without crossing.")
put("power", stk("Connector", "USB3_B"), "J", "USB3_B", {
    1: "VBUS", 2: "USB3_DM", 3: "USB3_DP", 4: "GND", 5: "USB3_TXN", 6: "USB3_TXP", 7: "GND",
    8: "USB3_RXP", 9: "USB3_RXN", "SH": "USB3_SHIELD"}, "USB3B", lcsc="C7501849", ref="J2")
cap("power", "100n", "USB3_TXN_C", "USB3_TXN")
cap("power", "100n", "USB3_TXP_C", "USB3_TXP")
put("power", stk("Power_Protection", "TPD4E05U06DQA"), "D", "TPD4E05U06DQAR",
    {1: "USB3_TXN", 2: "USB3_TXP", 4: "USB3_RXP", 5: "USB3_RXN", 3: "GND", 8: "GND",
     10: "USB3_TXN", 9: "USB3_TXP", 7: "USB3_RXP", 6: "USB3_RXN"}, "USON10", lcsc="C138714",
    note="Flow-through: each channel's NC pad opposite (10/9/7/6) carries the same net, so the trace runs straight under the part")
put("power", stk("Power_Protection", "USBLC6-2SC6"), "D", "USBLC6-2SC6",
    {1: "USB3_DP", 6: "USB3_DP", 3: "USB3_DM", 4: "USB3_DM", 2: "GND", 5: "VBUS"}, "SOT23-6", lcsc="C7519")
res("power", "100k", "USB3_SHIELD", "GND")
cap("power", "2.2n", "USB3_SHIELD")
cap("power", "10u", "VBUS")
heading("power", "Three TPS563201 bucks from VBUS (SLVSD90B Table 7-2: R2 = 10k, L = 2.2 uH, "
        "2 x 22 uF out). 3.3 V digital; 2.5 V pre-regulator for the TVP7002 1.9 V LDOs "
        "(OSSC pattern); 1.2 V FX3 core. EN has an internal pull-down, so it is tied up through 100k.")
for out, r1 in (("+3V3", "33.2k 1%"), ("+2V5", "22.6k 1%"), ("+1V2", "5.76k 1%")):
    tag = out.strip("+")
    put("power", stk("Regulator_Switching", "TPS563201"), "U", "TPS563201DDCR", {
        1: "GND", 2: f"SW_{tag}", 3: "VBUS", 4: f"FB_{tag}", 5: f"EN_{tag}", 6: f"BST_{tag}"},
        "BUCK", lcsc="C116592")
    cap("power", "10u", "VBUS")
    cap("power", "100n", "VBUS")
    res("power", "100k", "VBUS", f"EN_{tag}")
    cap("power", "100n", f"BST_{tag}", f"SW_{tag}")
    put("power", stk("Device", "L"), "L", "2.2u", {1: f"SW_{tag}", 2: out}, "L4030")
    cap("power", "22u", out)
    cap("power", "22u", out)
    res("power", r1, out, f"FB_{tag}")
    res("power", "10k", f"FB_{tag}", "GND")
heading("power", "LDOs: 2.5 V -> 1.9 V for TVP7002 AVDD/PLL and DVDD (two TLV75519, 500 mA); "
        "VBUS -> 3.3 V for TVP7002 A33VDD alone (TLV75733, 1 A), kept off the buck rail.")
for out in ("+1V9A", "+1V9D"):
    put("power", stk("Regulator_Linear", "TLV75519PDBV"), "U", "TLV75519PDBVR",
        {1: "+2V5", 2: "GND", 3: "+2V5", 4: None, 5: out}, "SOT23-5", lcsc="C2865381")
    cap("power", "1u", "+2V5")
    cap("power", "1u", out)
put("power", stk("Regulator_Linear", "TLV75733PDBV"), "U", "TLV75733PDBVR",
    {1: "VBUS", 2: "GND", 3: "VBUS", 4: None, 5: "+3V3A"}, "SOT23-5", lcsc="C485517")
cap("power", "1u", "VBUS")
cap("power", "1u", "+3V3A")
heading("power", "Power LED, mounting holes.")
put("power", stk("Device", "LED"), "D", "GREEN", {1: "PWR_LED_K", 2: "+3V3"}, "LED0603", lcsc="C2986059")
res("power", "1k", "PWR_LED_K", "GND")
for _ in range(4):
    put("power", stk("Mechanical", "MountingHole"), "H", "M3", {}, "MH")

# ================================================================ audio sheet
SB.audio_sheet(BOARD, PCM)

# ================================================================ power flags, write
BOARD.write(ROOT, "ps1-av-capture.kicad_sch", "ps1-av-capture: PS1 RGB + audio to USB",
            "ps1-av-capture, one channel. TVP7002 digitises the PS1 analog RGB, an FX3 bridges it to "
            "USB 3 (UVC firmware, AN75779 pattern),\na PCM2903C presents the line audio as a USB "
            "Audio Class device on its own port. Design notes: docs/design.md.")
