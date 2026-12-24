#!/usr/bin/env python3
"""TVP7002 section against SLES206C (datasheet) and SLEA084 (layout guidelines): one measured line per rule.

usage: check_tvp.py [board.kicad_pcb]     (prints a report; build.sh keeps it in build/tvp.txt)
Lengths are routed copper between the two pads named, spacing is edge to edge on one layer. "Fan-out" is the
copper within 3.5 mm of the TVP7002's pin row, where the 0.5 mm pin pitch sets the spacing.
"""
import math
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew
from pcbnew import ToMM as T

HAT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HAT / "tools"))
from check_review import _pd  # noqa: E402

VIDEO = [f"TVP_{c}{i}" for c, i in (("RIN", 1), ("GIN", 1), ("BIN", 1), ("SOGIN", 1), ("GIN", 2), ("SOGIN", 2), ("GIN", 3), ("SOGIN", 3))]
INPUTS = ["VIN_R", "VIN_G", "VIN_B", "VIN_Y", "VIN_CVBS"]


# typed from SLES206C Table 1, not taken from the generator's pin table
PINS = {str(k): v for v, ks in {
    "TVP_AVDD": (4, 6, 7, 19), "+3V3A": (13, 14, 93, 94), "TVP_PLLVDD": (84, 85), "+1V9D": (39, 69), "+3V3": (26, 41, 53, 66),
    "GND": (3, 5, 8, 20, 21, 91, 12, 15, 92, 95, 83, 86, 90, 40, 68, 27, 42, 54, 60, 67, 72, 73, 76, 77, 78, 79, 81, 82, 101),
    "TVP_RIN1": (11,), "TVP_RIN2": (10,), "TVP_RIN3": (9,), "TVP_GIN1": (2,), "TVP_GIN2": (100,), "TVP_GIN3": (98,), "TVP_GIN4": (96,),
    "TVP_BIN1": (18,), "TVP_BIN2": (17,), "TVP_BIN3": (16,), "TVP_SOGIN1": (1,), "TVP_SOGIN2": (99,), "TVP_SOGIN3": (97,),
    "TVP_FILT1": (87,), "TVP_FILT2": (88,), "TVP_PLLF": (89,), "TVP_EXTCLK": (80,), "TVP_DATACLK": (28,), "TVP_PWDN": (70,),
    "TVP_RESETn": (71,), "I2C_SCL": (74,), "I2C_SDA": (75,), "TVP_FIDOUT": (22,), "TVP_VSOUT": (23,), "TVP_HSOUT": (24,),
    "TVP_SOGOUT": (25,)}.items() for k in ks}
PINS |= {str(29 + i): f"TVP_B{9 - i}" for i in range(8)} | {str(43 + i): f"TVP_G{9 - i}" for i in range(8)}


def main(path):
    b = pcbnew.LoadBoard(str(path))
    pads = defaultdict(list)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname():
                pads[p.GetNetname()].append((fp.GetReference(), p.GetNumber(), T(p.GetX()), T(p.GetY()), p))
    val = {fp.GetReference(): fp.GetValue() for fp in b.GetFootprints()}
    trk = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    via = defaultdict(int)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            via[t.GetNetname()] += 1
    ln = defaultdict(float)
    for t in trk:
        ln[t.GetNetname()] += T(t.GetLength())
    u = {p[1]: p for n in pads for p in pads[n] if p[0] == "U1"}
    net = {k: p[4].GetNetname() for k, p in u.items()}

    def near(pin, pre, value=None):
        """distance from a U1 pin to the closest pad of that net on a part with this prefix"""
        x, y = u[pin][2:4]
        c = [(math.hypot(q[2] - x, q[3] - y), q[0]) for q in pads[net[pin]] if q[0].startswith(pre) and (value is None or val[q[0]] == value)]
        return min(c) if c else (99, "-")
    bad = [(k, net.get(k), want) for k, want in PINS.items() if net.get(k) != want]
    print(f"pin map against SLES206C Table 1: {len(PINS)} pins checked, {len(bad)} wrong", bad or "")
    print("decoupling, pin centre to capacitor pad centre (SLEA084: 0.1 uF close to each power pin)")
    for name, pins in (("AVDD", (4, 6, 7, 19)), ("A33VDD", (13, 14, 93, 94)), ("PLL_AVDD", (84, 85)), ("DVDD", (39, 69)), ("IOVDD", (26, 41, 53, 66))):
        print(f"  {name:9s}", ", ".join("pin %d %s %.1f mm" % (p, r, d) for p in pins for d, r in [near(str(p), "C", "100n")]))
    print("H-PLL loop filter, pin centre to part pad (SLEA084: close to the pins)")
    for pin, pre in (("87", "R"), ("88", "C"), ("89", "C")):
        print("  pin %s %s to %s: %.1f mm, routed %.1f mm" % (pin, net[pin], near(pin, pre)[1], near(pin, pre)[0], ln[net[pin]]))
    print("series termination, pin centre to resistor pad (SLEA084: 22 ohm on every digital output, close to the pins)")
    outs = [k for k, n in net.items() if n.startswith(("TVP_B", "TVP_G")) and "IN" not in n or n in ("TVP_DATACLK", "TVP_HSOUT", "TVP_VSOUT", "TVP_FIDOUT", "TVP_SOGOUT")]
    d = {k: near(k, "R") for k in outs}
    print("  %d outputs in use, %d with a series part; %.1f to %.1f mm; vias before the resistor: %d" % (
        len(outs), sum(v[0] < 90 for v in d.values()), min(v[0] for v in d.values()), max(v[0] for v in d.values()), sum(via[net[k]] for k in outs)))
    print("coupling (SLEA084: 0.1 uF RGB, 1 nF SOG)")
    for n in VIDEO:
        k = next(k for k, m in net.items() if m == n)
        dd, r = near(k, "C")
        print(f"  {n:11s} {val[r]:5s} {r:4s} {dd:.1f} mm from the pin, {ln[n]:.1f} mm of copper, vias {via[n]}")
    print("video inputs J1 to the coupling cap")
    for n in INPUTS:
        print(f"  {n:9s} {ln[n]:5.1f} mm of copper (termination and ESD branches included), vias {via[n]}, widths {sorted({round(T(t.GetWidth()), 3) for t in trk if t.GetNetname() == n})}")
    cx, cy = T(b.FindFootprintByReference("U1").GetX()), T(b.FindFootprintByReference("U1").GetY())

    def in_fan(x, y):
        return max(abs(x - cx), abs(y - cy)) < 8.5 + 3.5

    def fan(t):
        return all(in_fan(T(q.x), T(q.y)) for q in (t.GetStart(), t.GetEnd()))

    supply = {"GND", "+3V3", "+5V", "+2V5", "+3V3A", "+1V9D", "+1V9A", "TVP_AVDD", "TVP_PLLVDD", "OSC_VDD", "AUD_AVDD", "AUD_OSC_VDD"}

    def spacing(names, want, group=()):
        """walk each net in 0.1 mm steps outside the fan-out and off every part (within 1.5 mm of a pad of the
        net the part's own pitch rules): length closer than `want` to another signal trace, and the closest"""
        out = {}
        for n in names:
            close = total = 0.0
            best = (99, "-", 0, 0)
            pp = [q[2:4] for q in pads[n]]
            for t in trk:
                if t.GetNetname() != n or fan(t):
                    continue
                x0, y0, x1, y1 = T(t.GetStart().x), T(t.GetStart().y), T(t.GetEnd().x), T(t.GetEnd().y)
                L = math.hypot(x1 - x0, y1 - y0)
                k = max(1, int(L / 0.1))
                others = [o for o in trk if o.GetLayer() == t.GetLayer() and o.GetNetname() not in supply and o.GetNetname() != n and o.GetNetname() not in group]
                for i in range(k):
                    f = (i + 0.5) / k
                    x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
                    if in_fan(x, y) or any(math.hypot(x - a, y - b) < 1.5 for a, b in pp):
                        continue
                    total += L / k
                    s = min(((_pd((x, y), (T(o.GetStart().x), T(o.GetStart().y)), (T(o.GetEnd().x), T(o.GetEnd().y))) - T(o.GetWidth() + t.GetWidth()) / 2, o.GetNetname()) for o in others), default=(99, "-"))
                    close += (L / k) * (s[0] < want)
                    if s[0] < best[0]:
                        best = (*s, x, y)
            out[n] = (total, close, *best)
        return out
    print("spacing to other signal traces, away from part pads and the fan-out (SLEA084: 10x width, 1.5 mm for 0.15 mm)")
    for n, (tot, cl, s, o, x, y) in spacing(INPUTS, 1.5).items():
        print(f"  {n:9s} {tot:5.1f} mm checked, {cl:4.1f} mm of it closer than 1.5 mm; closest {s:.2f} mm to {o} at ({x:.1f}, {y:.1f})")
    print("I2C against anything but its pair partner (10x = 2.0 mm for 0.2 mm)")
    for n, (tot, cl, s, o, x, y) in spacing(("I2C_SCL", "I2C_SDA"), 2.0, ("I2C_SCL", "I2C_SDA")).items():
        print(f"  {n:9s} {tot:5.1f} mm checked, {cl:4.1f} mm closer than 2.0 mm; closest {s:.2f} mm to {o} at ({x:.1f}, {y:.1f}); vias {via[n]}")
    print("bus after the resistors (SLEA084: short, matched, few vias)")
    bus = [n for n in ln if n.startswith(("VD_Y", "VD_C"))]
    print("  16 data lines %.1f to %.1f mm, vias %d to %d; VD_PCLK %.1f mm, vias %d" % (
        min(ln[n] for n in bus), max(ln[n] for n in bus), min(via[n] for n in bus), max(via[n] for n in bus), ln["VD_PCLK"], via["VD_PCLK"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else HAT / "ps1-av-hat.kicad_pcb")
