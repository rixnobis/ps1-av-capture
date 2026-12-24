#!/usr/bin/env python3
"""Build ps1-av-hat.kicad_pcb: outline, headers, mounting holes, placement. No routing.

  build_hat_pcb.py            (run from anywhere; reads hat/build/netlist.xml)

Geometry comes from the dev-board DXF via tools/mg_dxf_geometry.json (tools/extract_mg_dxf.py).
Working coordinates ("h-coords") are DXF x and hy = -DXF y, i.e. KiCad's y-down orientation
with no mirroring; every KiCad position is h-coords + (OFFX, OFFY).

The hat mounts under the dev board, F.Cu up, on sockets that take the board's downward pins. The
outline is rev B's, which also stays clear of the board's tall parts (barrel jack, screw terminal, RJ45, USB-A, see KEEPOUTS_DXF). The two
sockets reach x = -35.6 but the RJ45/USB-A start at x = -43.1/-38.0, so the outline is a plain
rectangle only on the left; on the right it has a notch between two ears (the ears carry the
two right-hand M3 holes).
"""
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pcbnew

TOOLS = Path(__file__).resolve().parent
HAT = TOOLS.parent
ROOT = HAT.parent
PCB = HAT / "ps1-av-hat.kicad_pcb"
NETLIST = HAT / "build" / "netlist.xml"
LIBS = {"ps1-av-capture": ROOT / "lib" / "av.pretty", "ps1-av-hat": HAT / "lib" / "hat.pretty"}
FPDIR = Path("/usr/share/kicad/footprints")
REV_B = json.loads((TOOLS / "rev_b_copper.json").read_text())     # tools/extract_rev_b.py
GEO = json.loads((TOOLS / "mg_dxf_geometry.json").read_text())

# ---- which DXF header is the board's U12 -----------------------------------------------------
# The DXF is the component side rotated 180 degrees, so its top header is the one along the
# DC-jack edge, whose silkscreen power row (VIN/GND/5V0/3V3/GND) starts at the jack end: U12.
TOP_IS_U12 = True            # True: DXF top header = U12 = J4, bottom = U13 = J5.

OFFX, OFFY = 190.0, 0.0      # sheet offset added to h-coords (keeps the hat on the A4 page)
PITCH = 2.54
COL0_X = -83.185             # DXF x of header column 0
HDR_TOP = {"pin1_dxf_y": -76.962}
HDR_BOT = {"pin1_dxf_y": -128.651}

# ---- tall parts of the dev board, DXF coordinates (silkscreen cluster bounding boxes) --------
KEEPOUTS_DXF = {
    "barrel jack (top-left)": [-116.65, -83.40, -102.50, -74.39],
    "screw terminal (left)": [-114.81, -96.52, -107.06, -87.00],
    "USB receptacle shells (left edge, lower)": [-116.65, -124.74, -115.17, -99.54],
    "RJ45": [-43.12, -99.18, -21.52, -83.08],
    "USB-A (right edge)": [-38.04, -117.45, -21.54, -104.95],
}
CLEAR = 1.0
# hat outline in DXF coords
Y_EXTRA = 0.25                           # beyond the board outline so header copper has >= 1 mm
L_DXF = KEEPOUTS_DXF["barrel jack (top-left)"][2] + CLEAR            # -101.5
RN_DXF = KEEPOUTS_DXF["RJ45"][0] - CLEAR                             # -44.12 (notch floor)
R_EAR_DXF = -26.0                        # ears reach just past the right-hand holes
NOTCH_Y = (KEEPOUTS_DXF["USB-A (right edge)"][1] - CLEAR, KEEPOUTS_DXF["RJ45"][3] + CLEAR)  # DXF -118.45..-82.08
BOARD_Y = (GEO["outline_bbox"][1], GEO["outline_bbox"][3])            # -130.245..-70.245
CORNER_R = 1.0
EDGE = 0.7                               # parts stay this far inside the outline

GAP = 0.15                               # half the courtyard-to-courtyard spacing used by the placer
ANCHOR_SKIP = {"GND"}


def mm(v):
    return pcbnew.FromMM(float(v))


def K(hx, hy):
    return pcbnew.VECTOR2I(mm(hx + OFFX), mm(hy + OFFY))


def h(p):
    """KiCad VECTOR2I -> h-coords (mm)."""
    return pcbnew.ToMM(p.x) - OFFX, pcbnew.ToMM(p.y) - OFFY


# outline in h-coords (hy = -DXF y): top edge hy = -BOARD_Y[1] - Y_EXTRA
H_T, H_B = -BOARD_Y[1] - Y_EXTRA, -BOARD_Y[0] + Y_EXTRA
H_L, H_RN, H_R = L_DXF, RN_DXF, R_EAR_DXF
H_N0, H_N1 = -NOTCH_Y[1], -NOTCH_Y[0]    # notch spans hy 82.08..118.45


def header_centres():
    """(J4 centre, J5 centre) in h-coords; pad 1 is at (-22.86, +2.54) from the centre."""
    cx = COL0_X + 18 * PITCH / 2
    top = (cx, -HDR_TOP["pin1_dxf_y"] - PITCH)
    bot = (cx, -HDR_BOT["pin1_dxf_y"] - PITCH)
    return (top, bot) if TOP_IS_U12 else (bot, top)


J4C, J5C = header_centres()
HOLES = {"H1": (-97.845, 73.745), "H2": (-97.845, 126.745), "H3": (-29.845, 73.745), "H4": (-29.845, 126.745)}

# Hand placement: ref -> (hx, hy, angle). Everything else is placed by anchor (see place_rest).
FIXED = {
    "J4": (*J4C, 0), "J5": (*J5C, 0),
    "U1": (-70.5, 105.0, 270),    # TVP7002: analog pins (1-25) face J1 on the left, B/G data pins face J5
    "J1": (-97.0, 105.0, 90),     # AV pigtail on the left edge, on the underside, pin 1 at the bottom end, grounds on
                                  # the edge side: every signal lands on the hole it had in rev B
    "U6": (-83.0, 85.0, 90),      # PCM1860: pins 1-15 along the bottom, inputs at J1's end; I2S pins at the top towards J4
    "X2": (-75.95, 85.05, 270),    # 24.576 MHz, beside SCKI (pin 15)
    "D5": (-100.2, 84.0, 90),     # power LED at the left edge, visible from the side under the dev board
    "U7": (-88.0, 118.0, 0),      # 74LVC1G08 next to J5 pins 1-3
    "U2": (-72.0, 84.0, 0),       # buck, under J4 pins 7-9 (+5V), far from the analog input side
    "L1": (-65.0, 84.0, 0),
    "U3": (-56.0, 82.5, 0), "U4": (-56.0, 89.0, 0),     # 1V9 LDOs
    "U5": (-48.5, 86.0, 0),                              # 3V3A LDO
    "C40": (-67.0, 80.8, 0),                             # buck input cap 2: out of the SW node corridor U2.2 -> L1.1
}
FIXED.update({k: (*v, 0) for k, v in HOLES.items()})
# Hand placement by what a part connects to (references move when the schematic does):
# (prefix, value or None, nets on pads 1, 2, ...) -> (hx, hy, angle). First match in reference order.
U1X, U1Y = FIXED["U1"][:2]
HAND = [
    # 22R arrays on the output pins: same 0.5 mm pitch, so every output runs straight in. The outer two of
    # the south row stand 2 mm further out, because two arrays side by side need more than 2 mm of width.
    ("RN", None, "TVP_B2", (U1X - 1.75, U1Y + 10.0, 270)),
    ("RN", None, "TVP_B6", (U1X - 3.75, U1Y + 12.0, 270)),
    ("RN", None, "TVP_G6", (U1X + 3.25, U1Y + 10.0, 270)),
    ("RN", None, "TVP_G2", (U1X + 5.25, U1Y + 12.0, 270)),
    ("RN", None, "TVP_SOGOUT", (U1X - 10.0, U1Y + 5.25, 180)),
    ("R", "22", "TVP_DATACLK", (U1X - 5.20, U1Y + 9.95, 270)),
    # H-PLL loop filter against pins 87-89 (SLEA084: close to the pins)
    ("C", "4.7n", "TVP_FILT2", (U1X - 0.25, U1Y - 9.4, 180)),
    ("R", "1.5k", "TVP_FILT1", (U1X + 1.15, U1Y - 9.9, 90)),
    ("C", "100n", "TVP_FILT1R", (U1X - 0.25, U1Y - 10.5, 180)),
    # PLL supply: 100n on the pins, bead and 1u behind it
    ("C", "100n", "TVP_PLLVDD", (U1X + 2.10, U1Y - 9.9, 90)),
    ("C", "100n", "TVP_PLLVDD", (U1X + 3.05, U1Y - 9.9, 90)),
    ("FB", None, "+1V9A,TVP_PLLVDD", (U1X + 2.40, U1Y - 11.85, 0)),
    ("C", "1u", "TVP_PLLVDD", (U1X + 2.95, U1Y - 13.2, 180)),
    ("X", None, None, (U1X + 6.45, U1Y - 11.2, 180)),
    # analog inputs, north side: coupling caps on pins 100-96, then the 3.3 V analog pair
    ("C", "100n", "VIN_CVBS,TVP_GIN2", (U1X - 7.35, U1Y - 10.2, 270)),
    ("C", "1n", "VIN_CVBS,TVP_SOGIN2", (U1X - 6.40, U1Y - 10.2, 270)),
    ("C", "100n", "VIN_Y,TVP_GIN3", (U1X - 5.45, U1Y - 10.2, 270)),
    ("C", "1n", "VIN_Y,TVP_SOGIN3", (U1X - 4.50, U1Y - 10.2, 270)),
    ("C", "10n", "TVP_GIN4", (U1X - 3.55, U1Y - 10.2, 90)),
    ("C", "100n", "+3V3A", (U1X - 2.60, U1Y - 10.2, 90)),
    # west side, one column in pin order
    ("C", "1n", "VIN_G,TVP_SOGIN1", (U1X - 10.6, U1Y - 7.10, 0)),
    ("C", "100n", "VIN_G,TVP_GIN1", (U1X - 10.6, U1Y - 6.15, 0)),
    ("C", "100n", "TVP_AVDD", (U1X - 10.6, U1Y - 5.20, 180)),
    ("C", "100n", "TVP_AVDD", (U1X - 10.6, U1Y - 4.25, 180)),
    ("C", "10n", "TVP_RIN3", (U1X - 10.6, U1Y - 3.30, 180)),
    ("C", "10n", "TVP_RIN2", (U1X - 10.6, U1Y - 2.35, 180)),
    ("C", "100n", "VIN_R,TVP_RIN1", (U1X - 10.6, U1Y - 1.40, 0)),
    ("C", "100n", "+3V3A", (U1X - 10.6, U1Y - 0.45, 180)),
    ("C", "10n", "TVP_BIN3", (U1X - 10.6, U1Y + 0.50, 180)),
    ("C", "10n", "TVP_BIN2", (U1X - 10.6, U1Y + 1.45, 180)),
    ("C", "100n", "VIN_B,TVP_BIN1", (U1X - 10.6, U1Y + 2.40, 0)),
    ("C", "100n", "TVP_AVDD", (U1X - 10.6, U1Y + 3.35, 180)),
    # digital supply pins: south (26, 39, 41) and east (53, 66, 69)
    ("C", "100n", "+3V3", (U1X - 6.15, U1Y + 9.75, 270)),
    ("C", "100n", "+1V9D", (U1X + 0.28, U1Y + 9.75, 270)),
    ("C", "100n", "+3V3", (U1X + 1.23, U1Y + 9.75, 270)),
    ("C", "100n", "+3V3", (U1X + 9.60, U1Y + 5.00, 0)),
    ("C", "100n", "+3V3", (U1X + 9.60, U1Y - 1.30, 0)),
    ("C", "100n", "+1V9D", (U1X + 9.60, U1Y - 2.36, 0)),
    ("R", "2.2k", "TVP_PWDN", (U1X + 10.35, U1Y - 3.45, 0)),
    ("R", "2.2k", "TVP_RESETn", (U1X + 9.60, U1Y - 4.55, 0)),
    # buck bootstrap cap under U2, on the hand-routed loop
    ("C", "100n", "BST_2V5,SW_2V5", (-72.87, 86.45, 0)),
    ("C", "10u", "TVP_AVDD", (U1X - 14.5, U1Y + 8.2, 0)),      # bulk, out of the sync array's way
    ("R", "1k", "MCU_OE_N", (-87.0, 126.1, 90)),
    # ADC: one row of small capacitors on the pins, the bulk behind them
    ("C", "10n", "AUD_VINL", (-88.6, 89.6, 180)),
    ("C", "10n", "AUD_VINR", (-85.30, 90.1, 270)),
    ("C", "1u", "AUD_VREF", (-84.35, 90.1, 270)),
    ("C", "100n", "AUD_AVDD", (-81.80, 90.1, 270)),
    ("C", "100n", "AUD_LDO", (-80.85, 90.1, 270)),
    ("C", "100n", "+3V3@Audio", (-79.90, 90.1, 270)),
    ("C", "10u", "AUD_AVDD", (-83.00, 90.4, 270)),
    ("C", "10u", "AUD_LDO", (-80.60, 91.77, 0)),
    ("C", "10u", "+3V3@Audio", (-77.9, 89.9, 270)),
    ("FB", None, "+3V3A,AUD_AVDD", (-75.4, 90.1, 90)),
    ("R", "22", "AUD_OSC", (-76.6, 87.65, 180)),
    ("FB", None, "+3V3,AUD_OSC_VDD", (-75.45, 81.5, 180)),
    ("C", "100n", "AUD_OSC_VDD", (-77.45, 81.9, 90)),
    ("R", "2k", "AUD_LRCK", (-80.00, 79.5, 90)),
    ("C", "33p", "SAI_FS", (-79.00, 79.5, 270)),
    ("R", "22", "AUD_BCK", (-80.95, 79.5, 90)),
    ("R", "22", "AUD_DOUT", (-81.90, 79.5, 90)),
    ("R", "10k", "AUD_INT", (-82.85, 79.5, 90)),
    ("R", "1k", "PWR_LED_K", (-98.6, 84.0, 90)),
    # ESD beside the pigtail header, channels in header order
    ("D", None, "-,-,GND,VIN_Y", (-89.5, 96.6, 0)),
    ("D", None, "AIN_L", (-94.6, 91.5, 90)),
    ("D", None, "AIN_R", (-94.3, 95.1, 0)),
    ("D", None, "VIN_G,VIN_R", (-89.5, 102.3, 0)),
    ("C", "10u", "AIN_L", (-91.6, 92.45, 0)),
    ("C", "10u", "AIN_R", (-91.6, 94.0, 0)),
    ("R", "100", "AIN_L_C,AUD_VINL", (-87.8, 92.8, 0)),
    ("R", "100", "AIN_R_C,AUD_VINR", (-87.8, 93.8, 0)),
    # 75 ohm terminations as short stubs off each video lane
    ("R", "75", "VIN_Y", (-87.4, 95.3, 90)),
    ("R", "75", "VIN_CVBS", (-87.4, 99.1, 270)),
    ("R", "75", "VIN_G", (-85.6, 99.9, 90)),
    ("R", "75", "VIN_R", (-85.5, 104.4, 270)),
    ("R", "75", "VIN_B", (-86.5, 107.6, 270)),
]


def read_netlist():
    r = ET.parse(NETLIST).getroot()
    comps = {}
    for c in r.find("components"):
        comps[c.get("ref")] = {
            "value": c.findtext("value"), "footprint": c.findtext("footprint"),
            "uuid": c.findtext("tstamps"), "part": c.find("libsource").get("part"),
            "fields": {f.get("name"): f.text for f in c.iter("field")},
            "dnp": any(p.get("name") == "dnp" for p in c.findall("property")),
            "sheet": c.find("sheetpath").get("names")}
    pads = {}
    for n in r.find("nets"):
        for node in n:
            pads[(node.get("ref"), node.get("pin"))] = n.get("name")
    return comps, pads


def on_back(fpid):
    """Parts on the underside: the AV header (cable from below)."""
    return "PHDSS" in fpid


def load_fp(fpid):
    lib, name = fpid.split(":")
    fp = pcbnew.FootprintLoad(str(LIBS.get(lib, FPDIR / f"{lib}.pretty")), name)
    assert fp is not None, fpid
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


REV = "C"            # board revision (lives in the generator, not the commit message)


MARK = (-51.5, 113.0)          # centre of the 10 x 10 mm data-matrix square; stitching vias stay out of it
SILK_TAG = "hat-silk"          # every item add_silk() makes is in a group by this name; strip_silk() takes it out


def place_refs(board):
    """Reference designators of the ICs, connectors and other marked parts: beside the part, clear of every pad,
    silk line and other text. One that fits nowhere goes to F.Fab."""
    T = pcbnew.ToMM

    def box(bb, m=0.0):
        return (T(bb.GetLeft()) - m, T(bb.GetTop()) - m, T(bb.GetRight()) + m, T(bb.GetBottom()) + m)
    refs = [fp for fp in board.GetFootprints() if fp.Reference().IsVisible() and fp.Reference().GetLayer() == pcbnew.F_SilkS and not fp.IsFlipped()]
    obs = []
    for fp in board.GetFootprints():
        obs += [box(p.GetBoundingBox(), 0.12) for p in fp.Pads()]
        obs += [box(g.GetBoundingBox(), 0.12) for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_SilkS]
        if fp.GetReference()[0] in "UJLXY":       # a designator under its own part is hidden once that is fitted
            obs.append(box(fp.GetCourtyard(pcbnew.F_CrtYd).BBox()))
    obs += [box(d.GetBoundingBox(), 0.12) for d in board.GetDrawings() if d.GetLayer() == pcbnew.F_SilkS]
    ob = np.array(obs)
    ol = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(ol, True)
    ol.Inflate(mm(-0.5), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.01))
    moved = []
    for fp in sorted(refs, key=lambda f: f.GetReference()):
        t, c = fp.Reference(), fp.GetPosition()
        done = False
        for size in (1.0, 0.8):
            t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
            t.SetTextThickness(mm(0.15))
            t.SetKeepUpright(True)
            t.SetTextAngleDegrees(0)
            offs = sorted(((dx * 0.25, dy * 0.25) for dx in range(-60, 61) for dy in range(-60, 61)), key=lambda d: math.hypot(*d))
            body = box(fp.GetBoundingBox(False))
            reach = max(body[2] - body[0], body[3] - body[1]) / 2 + 2.0
            if fp.GetReference() == "J1":       # below the header: beside it are its pin names
                offs, reach = [(dx * 0.25 - 1.0, 2.0 + dy * 0.25) for dy in range(12) for dx in range(-8, 9)], 99
            for dx, dy in offs:
                if math.hypot(dx, dy) > reach:
                    break
                t.SetPosition(pcbnew.VECTOR2I(c.x + mm(dx), c.y + mm(dy)))
                b = box(t.GetBoundingBox())
                if np.any((ob[:, 0] < b[2]) & (ob[:, 2] > b[0]) & (ob[:, 1] < b[3]) & (ob[:, 3] > b[1])):
                    continue
                if not all(ol.Collide(pcbnew.VECTOR2I(mm(x), mm(y)), 0) for x in (b[0], b[2]) for y in (b[1], b[3])):
                    continue
                ob = np.vstack([ob, [b[0] - 0.12, b[1] - 0.12, b[2] + 0.12, b[3] + 0.12]])
                done = True
                break
            if done:
                break
        if not done:
            t.SetLayer(pcbnew.F_Fab)
            moved.append(fp.GetReference())
    print("reference texts placed:", len(refs) - len(moved), "; to F.Fab:", moved or "none")


def strip_silk(board):
    """Remove what add_silk() made; true if there was any. Save the board and carry on in a new process:
    after a Remove() the bindings hold stale pointers and the next call can crash."""
    old = [g for g in board.Groups() if g.GetName() == SILK_TAG]
    for g in old:
        items = list(g.GetItems())
        g.RemoveAll()
        board.Remove(g)
        for it in items:
            board.Remove(it)
    return bool(old)


def add_silk(board):
    """Board marking, run after routing (route_hat.py silk). The hat mounts UNDER the dev board, face up:
    F.Cu (top) mates to the board, B.Cu (bottom) is the outer, visible, reachable face. So everything a
    user reads (name, rev, repo, data-matrix square, J1 pin names and the cable pinout) goes on B.SilkS,
    where J1 and the test points are; the socket-side notes (sockets here, J4=U12, J5=U13, pin 1) go on
    F.SilkS, the face that meets the dev board."""
    grp = pcbnew.PCB_GROUP(board)
    grp.SetName(SILK_TAG)
    board.Add(grp)

    def text(layer, hx, hy, msg, size=0.8, bold=False, just=pcbnew.GR_TEXT_H_ALIGN_LEFT):
        t = pcbnew.PCB_TEXT(board)
        t.SetLayer(layer)
        t.SetText(msg)
        t.SetPosition(K(hx, hy))
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(max(0.15, size * 0.15)))
        t.SetHorizJustify(just)
        t.SetBold(bold)
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        board.Add(t)
        grp.AddItem(t)
        return t

    # nameplate block, B.SilkS, in the open lower-middle of the visible face (right of U1, above J5).
    # B.SilkS reads mirrored from below, so left-justified here renders left-to-right to the eye.
    nx, hy = -62.0, 109.0
    for msg, sz, bd in (("PS1 A/V CAPTURE", 1.0, True), ("HAT  rev " + REV, 1.0, False),
                        ("github.com/rixnobis/", 0.8, False), ("ps1-av-capture", 0.8, False)):
        text(pcbnew.B_SilkS, nx, hy, msg, sz, bd)
        hy += sz + 0.7
    # 10 x 10 mm solid square for the JLC data-matrix mark
    sq = pcbnew.PCB_SHAPE(board)
    sq.SetShape(pcbnew.SHAPE_T_RECTANGLE)
    sq.SetLayer(pcbnew.B_SilkS)
    cx, cy = MARK
    sq.SetStart(K(cx - 5, cy - 5))
    sq.SetEnd(K(cx + 5, cy + 5))
    sq.SetFilled(True)
    sq.SetWidth(mm(0.15))
    board.Add(sq)
    grp.AddItem(sq)

    # J1 pin names on B.SilkS, read off J1's own pads so they follow the part. Odd pads carry the signals;
    # the even pad beside each is its ground. Labels sit just inside the pad row (toward +x), one per signal.
    j1 = board.FindFootprintByReference("J1")
    sig = {"VIN_B": "B", "VIN_R": "R", "VIN_G": "G", "VIN_CVBS": "CV", "VIN_Y": "Y", "AIN_R": "AR", "AIN_L": "AL"}
    for pad in j1.Pads():
        n = sig.get(pad.GetNetname())
        if n:
            hx, hyp = pcbnew.ToMM(pad.GetPosition().x) - OFFX, pcbnew.ToMM(pad.GetPosition().y) - OFFY
            text(pcbnew.B_SilkS, hx + 2.6, hyp, n, 0.9, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    j1.Reference().SetLayer(pcbnew.B_Fab)            # the title below names it; the default spot is on the CV label
    text(pcbnew.B_SilkS, -95.0, 109.2, "J1 A/V IN", 0.9, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    text(pcbnew.B_SilkS, -95.0, 110.7, "outer row GND", 0.8, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)

    # pin-1 marker beside each header's pin 1, on both faces
    for jc in (J4C, J5C):
        p1x, p1y = jc[0] - 22.86, jc[1] + 2.54
        for lay in (pcbnew.B_SilkS, pcbnew.F_SilkS):
            text(lay, p1x - 1.9, p1y, "1", 1.0, True, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    d5 = board.FindFootprintByReference("D5").GetPosition()       # the power LED
    text(pcbnew.F_SilkS, pcbnew.ToMM(d5.x) - OFFX + 0.8, pcbnew.ToMM(d5.y) - OFFY + 2.3, "PWR", 0.8, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    # header power / bus column labels on B.SilkS (the reachable face), beside the socket rows
    for col, n in ((1, "GND"), (2, "5V"), (3, "3V3"), (4, "GND")):
        text(pcbnew.B_SilkS, COL0_X + PITCH * col, J4C[1] + PITCH + 1.9, n, 0.8, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    for col, n in ((0, "BUS"), (2.6, "C0-7"), (5.2, "Y0-4"), (8, "Y5-7")):
        text(pcbnew.B_SilkS, COL0_X + PITCH * col, J5C[1] - PITCH - 1.9, n, 0.8, False, pcbnew.GR_TEXT_H_ALIGN_CENTER)
    # socket-side notes on F.SilkS (meets the dev board), in the free column between U1 and the notch
    for i, msg in enumerate(("SOCKETS THIS SIDE", "J4 = board U12", "J5 = board U13")):
        text(pcbnew.F_SilkS, -58.5, 98.0 + i * 1.9, msg, 0.8)

def add_outline(board):
    def seg(a, b):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(K(*a))
        s.SetEnd(K(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.05))
        board.Add(s)

    def arc(a, m, b):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(K(*a), K(*m), K(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.05))
        board.Add(s)

    r = CORNER_R
    d = r * (1 - 2 ** -0.5)           # corner-arc midpoint offset
    seg((H_L + r, H_T), (H_R - r, H_T))
    arc((H_R - r, H_T), (H_R - d, H_T + d), (H_R, H_T + r))
    seg((H_R, H_T + r), (H_R, H_N0))
    seg((H_R, H_N0), (H_RN, H_N0))
    seg((H_RN, H_N0), (H_RN, H_N1))
    seg((H_RN, H_N1), (H_R, H_N1))
    seg((H_R, H_N1), (H_R, H_B - r))
    arc((H_R, H_B - r), (H_R - d, H_B - d), (H_R - r, H_B))
    seg((H_R - r, H_B), (H_L + r, H_B))
    arc((H_L + r, H_B), (H_L + d, H_B - d), (H_L, H_B - r))
    seg((H_L, H_B - r), (H_L, H_T + r))
    arc((H_L, H_T + r), (H_L + d, H_T + d), (H_L + r, H_T))


# ---- footprint geometry cache: box and pad offsets at each rotation -----------------------
_geo = {}


_scratch = pcbnew.BOARD()         # Flip() needs the footprint on a board


def flip(fp):
    if on_back(fp.GetFPIDAsString()):
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


def geom(fpid, ang):
    """(xmin, ymin, xmax, ymax of pads+courtyard, {padnum: (dx, dy)}) at origin, rotated."""
    key = (fpid, ang % 360)
    if key not in _geo:
        fp = load_fp(fpid)
        fp.SetPosition(pcbnew.VECTOR2I(0, 0))
        if on_back(fpid):
            _scratch.Add(fp)
            fp.thisown = 0
            flip(fp)
        fp.SetOrientationDegrees(ang)
        xs, ys, pp = [], [], {}
        for p in fp.Pads():
            b = p.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
            pp.setdefault(p.GetNumber(), []).append((pcbnew.ToMM(p.GetX()), pcbnew.ToMM(p.GetY())))
        for g in fp.GraphicalItems():
            if g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                b = g.GetBoundingBox()
                xs += [b.GetLeft(), b.GetRight()]
                ys += [b.GetTop(), b.GetBottom()]
        _geo[key] = (pcbnew.ToMM(min(xs)), pcbnew.ToMM(min(ys)), pcbnew.ToMM(max(xs)),
                     pcbnew.ToMM(max(ys)), pp)
    return _geo[key]


class Placed:
    """Collision boxes (numpy) of everything placed so far."""

    def __init__(self):
        self.b = np.zeros((0, 4))

    def add(self, box):
        self.b = np.vstack([self.b, box])

    def hit(self, box):
        b = self.b
        return bool(len(b) and np.any((box[0] < b[:, 2]) & (b[:, 0] < box[2]) & (box[1] < b[:, 3]) & (b[:, 1] < box[3])))


def in_outline(box, e=EDGE):
    x0, y0, x1, y1 = box
    if x0 < H_L + e or y0 < H_T + e or y1 > H_B - e:
        return False
    if x1 <= H_RN - e:
        return True
    return x1 <= H_R - e and (y1 <= H_N0 - e or y0 >= H_N1 + e)


def outline_mask(b, e=EDGE):
    """in_outline() for an array of boxes."""
    x1, y0, y1 = b[:, 2], b[:, 1], b[:, 3]
    ok = (b[:, 0] >= H_L + e) & (y0 >= H_T + e) & (y1 <= H_B - e)
    return ok & ((x1 <= H_RN - e) | ((x1 <= H_R - e) & ((y1 <= H_N0 - e) | (y0 >= H_N1 + e))))


def main():
    pcbnew.KIID.SeedGenerator(1)  # deterministic board item UUIDs
    comps, pads = read_netlist()
    board = pcbnew.NewBoard(str(PCB))
    board.SetCopperLayerCount(4)
    nets = {}
    for name in sorted(set(pads.values())):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
    fps = {}
    for ref, c in sorted(comps.items()):
        fp = load_fp(c["footprint"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        if c["fields"].get("LCSC"):
            fp.SetField("LCSC", c["fields"]["LCSC"])
            fp.GetField("LCSC").SetVisible(False)
        for fname, fval in c["fields"].items():     # schematic fields the footprint must carry (parity)
            if fname in ("Footprint", "Datasheet", "Description", "LCSC") or not fval:
                continue
            fp.SetField(fname, fval)
            fp.GetField(fname).SetVisible(False)
        if ref.startswith("TP"):     # in the schematic BOM; the library test point pad is excluded by default
            fp.SetAttributes(fp.GetAttributes() & ~pcbnew.FP_EXCLUDE_FROM_BOM)
        if c["dnp"]:
            fp.SetDNP(True)
        for pad in fp.Pads():
            n = pads.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(nets[n])
        board.Add(fp)
        flip(fp)
        fps[ref] = fp
    add_outline(board)

    placed = Placed()
    where = {}                          # ref -> (x, y, ang)
    boxes = {}

    def put(ref, x, y, a, margin=GAP, ring=0.0):
        fp = fps[ref]
        fp.SetOrientationDegrees(a)
        fp.SetPosition(K(x, y))
        g = geom(comps[ref]["footprint"], a)
        m = margin + ring
        box = (x + g[0] - m, y + g[1] - m, x + g[2] + m, y + g[3] + m)
        placed.add(box)
        boxes[ref] = box
        where[ref] = (x, y, a)

    def padh(ref, num):
        x, y, a = where[ref]
        return [(x + dx, y + dy) for dx, dy in geom(comps[ref]["footprint"], a)[4][num]]

    # headers first: their body (silk outline +0.5) is the keep-out band, not just the pad box
    for r in ("J4", "J5"):
        x, y, a = FIXED[r]
        put(r, x, y, a)
        placed.b = placed.b[:-1]
        body = (x - 24.19 - 0.5, y - 3.8 - 0.5, x + 24.19 + 0.5, y + 3.7 + 0.5)
        placed.add(body)
        boxes[r] = body
    for r in HOLES:
        put(r, *FIXED[r][:2], 0, margin=0.3)
    for r in ("U1", "J1", "U6", "X2", "D5", "U7", "U2", "L1", "U3", "U4", "U5", "C40"):
        put(r, *FIXED[r], ring=0.1 if r == "U1" else 0.0)
    for r, (x, y, a) in FIXED.items():
        assert in_outline(boxes[r], 0.0) or r in HOLES or r in ("J4", "J5"), ("outside outline", r, boxes[r])

    # ---- orientation assertions ---------------------------------------------------------
    u1x, u1y, _ = where["U1"]
    p13 = padh("U1", "13")[0]
    p38 = padh("U1", "38")[0]
    p80 = padh("U1", "80")[0]
    assert p13[0] < u1x - 5, ("U1 analog side not facing J1 (left)", p13)
    assert p38[1] > u1y + 5, ("U1 B/G data side not facing J5 (down)", p38)
    assert p80[1] < u1y - 5, ("U1 pin 80 (EXT_CLK) not on the north side", p80)
    j1 = {n: padh("J1", n)[0] for n in map(str, range(1, 15))}
    assert sum(j1[str(n)][0] for n in range(1, 15, 2)) > \
        sum(j1[str(n)][0] for n in range(2, 15, 2)), "J1 signals must face U1, grounds on the edge side"
    assert j1["1"][1] > j1["13"][1], "J1 pin 1 should be at the bottom end"
    print("orientation ok: U1 pin13", tuple(round(v, 2) for v in p13), "pin38", tuple(round(v, 2) for v in p38),
          "pin80", tuple(round(v, 2) for v in p80))

    # ---- parts placed by hand, found by their nets --------------------------------------
    for pre, val, nets_, (x, y, a) in HAND:
        nl, _, sheet = (nets_ or "").partition("@")       # "+3V3@Audio": only a part on that sheet
        want = nl.split(",") if nl else []
        ref = next((r for r in sorted(comps, key=lambda r: (len(r), r)) if r not in where and
                    r.rstrip("0123456789") == pre and (val is None or comps[r]["value"] == val) and sheet in comps[r]["sheet"] and
                    all(n == "-" or pads.get((r, str(i + 1))) == n for i, n in enumerate(want))), None)
        assert ref, ("no part for", pre, val, nets_)
        g0 = geom(comps[ref]["footprint"], a)
        box = (x + g0[0], y + g0[1], x + g0[2], y + g0[3])
        for o, bo in boxes.items():
            if o not in HOLES and box[0] < bo[2] - GAP and bo[0] + GAP < box[2] and box[1] < bo[3] - GAP and bo[1] + GAP < box[3]:
                print(f"  hand placement: {ref} courtyard touches {o}")
        put(ref, x, y, a, margin=0.02)
        print(f"  {ref} = {pre} {val or ''} {nets_ or ''}")
    # everything else that kept its value and nets goes back to its rev B place
    kept = 0
    for q in REV_B["place"]:
        pre = q["ref"].rstrip("0123456789")
        x, y, a = q["at"][0] - OFFX, q["at"][1] - OFFY, q["at"][2]
        ref = next((r for r in sorted(comps, key=lambda r: (len(r), r)) if r not in where and
                    r.rstrip("0123456789") == pre and comps[r]["value"] == q["value"] and
                    {k: v for (r2, k), v in pads.items() if r2 == r and not v.startswith("unconnected")} == q["nets"]), None)
        if ref is None or any(abs(x - w[0]) < 0.01 and abs(y - w[1]) < 0.01 for w in where.values()):
            continue
        if ref in FIXED or on_back(comps[ref]["footprint"]):
            continue
        put(ref, x, y, a)
        kept += 1
    print("parts back in their rev B place:", kept)
    # the video lanes from the ESD arrays to the coupling caps: the anchor placer keeps its parts out of them
    for lane in ((-96.0, 95.7, -91.0, 105.5), (-88.6, 95.6, -78.6, 98.9), (-82.0, 93.3, -74.4, 95.6), (-88.6, 101.0, -81.8, 103.8)):
        placed.add(lane)
    # ---- decoupling-cap anchors ---------------------------------------------------------
    fan = {}
    for (r, _), n in pads.items():
        fan[n] = fan.get(n, 0) + 1
    caps_on = {}

    def is_ic(r):
        return r[0] in "UXYLD" or r[:2] == "FB"

    def anchors_for(ref, fanmax=8):
        nets_ = [(p.GetNumber(), pads.get((ref, p.GetNumber()))) for p in fps[ref].Pads()]
        nets_ = [(pn, n) for pn, n in nets_ if n and n not in ANCHOR_SKIP and not n.startswith("unconnected")]
        decap = ref[0] == "C" and any(pads.get((ref, p.GetNumber())) == "GND" for p in fps[ref].Pads())
        cands = []
        for pn, n in nets_:
            for (r2, pin), n2 in pads.items():
                if n2 != n or r2 == ref or r2 not in where:
                    continue
                if decap and fan[n] > 4:
                    if not (is_ic(r2) and r2[0] in "UXY" and comps[r2]["sheet"] == comps[ref]["sheet"]):
                        continue
                if not decap and fan[n] > fanmax:
                    continue
                cands.append((caps_on.get((r2, pin), 0) if decap else 0, fan[n], r2, pin, n, pn))
        return decap, cands

    # offsets sorted by distance, 0.25 mm grid out to 16 mm
    g = np.arange(-16, 16.01, 0.25)
    gx, gy = np.meshgrid(g, g)
    offs = sorted(zip(gx.ravel(), gy.ravel()), key=lambda t: t[0] ** 2 + t[1] ** 2)
    offs = np.array([o for o in offs if o[0] ** 2 + o[1] ** 2 <= 256])

    dist_report = []

    def place_near(ref, ax, ay, my_pad, ring=0.0):
        fpid = comps[ref]["footprint"]
        best = None
        for a in (0, 90, 180, 270):
            gm = geom(fpid, a)
            dxp, dyp = gm[4][my_pad][0]
            # every offset at once (they are sorted by distance): the first free one is the nearest
            x, y = ax + offs[:, 0] - dxp, ay + offs[:, 1] - dyp          # pad lands at anchor + offset
            bx = np.stack([x + gm[0] - GAP, y + gm[1] - GAP, x + gm[2] + GAP, y + gm[3] + GAP], 1)
            ok = outline_mask(bx)
            P = placed.b
            idx = np.nonzero(ok)[0]
            free = ~np.any((bx[idx, 0, None] < P[:, 2]) & (P[:, 0] < bx[idx, 2, None]) &
                           (bx[idx, 1, None] < P[:, 3]) & (P[:, 1] < bx[idx, 3, None]), axis=1)
            idx = idx[free]
            if len(idx):
                k = idx[0]
                d = float(np.hypot(*offs[k]))
                if best is None or d < best[0] - 1e-9:
                    best = (d, float(x[k]), float(y[k]), a)
        return best

    todo = sorted((r for r in comps if r not in where), key=lambda r: (not is_ic(r), r[0] in "RC" and r[0] != "C", r))
    todo.sort(key=lambda r: (0 if is_ic(r) else 1 if r[0] == "C" else 2 if r[0] == "R" else 3))
    stuck, fanmax = 0, 8
    while todo:
        if stuck >= len(todo):
            assert fanmax < 10 ** 6, ("parts with no placed neighbour", todo)
            fanmax, stuck = 10 ** 6, 0     # last resort: anchor on big nets too
        ref = todo.pop(0)
        decap, cands = anchors_for(ref, fanmax)
        if not cands:
            todo.append(ref)
            stuck += 1
            continue
        stuck = 0
        cands.sort(key=lambda c: (c[0], c[1]))
        # try the best two anchors, keep the closer outcome
        res = None
        for c in cands[:3]:
            ax, ay = padh(c[2], c[3])[0]
            b = place_near(ref, ax, ay, c[5])
            if b and (res is None or b[0] < res[0][0]):
                res = (b, c)
        assert res, ("no room for", ref)
        (d, x, y, a), c = res
        caps_on[(c[2], c[3])] = caps_on.get((c[2], c[3]), 0) + 1
        put(ref, x, y, a)
        dist_report.append((ref, c[2], c[3], round(d, 2), c[4]))
    assert not todo, ("parts with no placed neighbour", todo)
    n_far = [d for d in dist_report if d[3] > 2.0 and comps[d[0]]["value"] in ("100n", "10n", "1n", "1u")
             and d[0][0] == "C"]
    print("placed", len(where), "parts;", len(dist_report), "by anchor;",
          "caps farther than 2 mm from their pin:", [(d[0], d[1], d[3]) for d in n_far])

    # ---- header assertions ---------------------------------------------------------------
    pad1 = {tuple(round(v, 3) for v in p) for p in GEO["header_square_pads"]}
    for jref, dy in (("J4", J4C[1]), ("J5", J5C[1])):
        # the DXF square pad this header must land on: the one whose row is the header's pin-1 row
        want = min(GEO["header_square_pads"], key=lambda p: abs(-p[1] - (dy + PITCH)))
        for n, (ex, ey) in (("1", (want[0], -want[1])), ("2", (want[0], -want[1] - PITCH)),
                            ("3", (want[0], -want[1] - 2 * PITCH))):
            p = padh(jref, n)[0]
            assert abs(p[0] - ex) < 0.01 and abs(p[1] - ey) < 0.01, (jref, n, p, (ex, ey))
        p1, p2, p3 = padh(jref, "1")[0], padh(jref, "2")[0], padh(jref, "3")[0]
        assert p1[1] > p2[1] > p3[1], "pins 2/3 must move away from the board bottom edge"
        print(f"{jref}: pad1 h=({p1[0]:.3f},{p1[1]:.3f}) = DXF ({p1[0]:.3f},{-p1[1]:.3f}) vs DXF square pad "
              f"({want[0]:.3f},{want[1]:.3f}) OK; pad2 y {p2[1]:.3f}, pad3 y {p3[1]:.3f} (DXF up: away from bottom edge) OK")
    print("TOP_IS_U12 =", TOP_IS_U12, "-> J4 on the", "top" if TOP_IS_U12 else "bottom", "header")
    print("sheet offset: KiCad = h-coords + (%.1f, %.1f); h = (DXF x, -DXF y)" % (OFFX, OFFY))
    print("outline h-coords: x %.3f..%.3f (ears %.3f), y %.3f..%.3f, notch x>%.3f for y %.3f..%.3f -> %.2f x %.2f mm"
          % (H_L, H_RN, H_R, H_T, H_B, H_RN, H_N0, H_N1, H_R - H_L, H_B - H_T))
    # reference text: passives and test points to F.Fab (silk would overlap on 1 mm spacing), holes hidden
    for r, fp in fps.items():
        if r[0] == "H":
            fp.Reference().SetVisible(False)
        elif r[0] in "RC" or r[:2] in ("FB", "TP"):
            fp.Reference().SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
    back = [r for r, fp in fps.items() if fp.GetLayer() != pcbnew.F_Cu]
    print("parts on B.Cu:", back or "none")
    board.Save(str(PCB))
    print("wrote", PCB)


if __name__ == "__main__":
    main()
