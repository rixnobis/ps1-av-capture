#!/usr/bin/env python3
"""Write tools/rev_b_copper.json: placement and routed copper of rev B, which rev C keeps.

  extract_rev_b.py <rev B hat directory with its build/ outputs>

Only needed again if rev B itself changes. route_hat.py lays the copper of every net whose pads all sit where they
sat in rev B, and build_hat_pcb.py puts every part that kept its value and nets back in its rev B place.
"""
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

SRC, OUT = Path(sys.argv[1]), Path(__file__).resolve().parent / "rev_b_copper.json"
T = pcbnew.ToMM
board = pcbnew.LoadBoard(str(SRC / "ps1-av-hat.kicad_pcb"))
sheet = {c.get("ref"): c.find("sheetpath").get("names").strip("/")
         for c in ET.parse(SRC / "build" / "netlist.xml").getroot().find("components")}
name = {i + 1: n for i, n in enumerate(sorted(str(n) for n in board.GetNetsByName() if str(n)))}
place, pads = [], {}
for fp in sorted(board.GetFootprints(), key=lambda f: (len(f.GetReference()), f.GetReference())):
    ref = fp.GetReference()
    nets = {}
    for p in fp.Pads():
        n = p.GetNetname()
        if p.GetNumber() and n and not n.startswith("unconnected"):
            nets[p.GetNumber()] = n
            pads.setdefault(n, set()).add((round(T(p.GetPosition().x), 2), round(T(p.GetPosition().y), 2)))
    if sheet[ref] != "Audio":
        place.append({"ref": ref, "value": fp.GetValue(), "nets": nets, "at": [round(T(fp.GetPosition().x), 4),
                      round(T(fp.GetPosition().y), 4), round(fp.GetOrientationDegrees(), 1)]})
segs, vias, gnd, run = [], [], [], []
gpads = [(T(p.GetPosition().x), T(p.GetPosition().y)) for fp in board.GetFootprints() for p in fp.Pads()
         if p.GetNetname() == "GND" and p.GetNumber()]
for line in (SRC / "build" / "pf.out").read_text().splitlines():
    t = line.split()
    if name[int(t[1])] == "GND":         # each ground pad has its own run of tracks ending in one via
        if t[0] == "seg":
            run.append([*map(float, t[3:])])
        else:
            x, y = run[0][1:3]
            pad = min(gpads, key=lambda q: math.hypot(q[0] - x, q[1] - y))
            gnd.append({"pad": [round(v, 2) for v in pad], "segs": run, "via": [float(t[2]), float(t[3])]})
            run = []
    elif t[0] == "seg":
        segs.append([name[int(t[1])], int(t[2]), *map(float, t[3:])])
    else:
        vias.append([name[int(t[1])], float(t[2]), float(t[3])])
data = {"place": place, "pads": {n: sorted(p) for n, p in sorted(pads.items()) if n != "GND"}, "segs": segs, "vias": vias, "gnd": gnd}
OUT.write_text("{\n" + ",\n".join(f'"{k}": ' + (("[\n" + ",\n".join(json.dumps(x) for x in v) + "\n]") if isinstance(v, list)
               else json.dumps(v)) for k, v in data.items()) + "\n}\n")
print("parts", len(place), "segments", len(segs), "vias", len(vias))
