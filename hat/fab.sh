#!/bin/bash
# Fab files for JLC from the committed board: build/fab/ gerbers + drill (zip), bom.csv, cpl.csv.
# Human-driven, after build.sh passes; nothing here orders anything.
set -euo pipefail
cd "$(dirname "$0")"
rm -rf build/fab && mkdir -p build/fab/g
kicad-cli pcb export gerbers --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts \
  --subtract-soldermask -o build/fab/g/ ps1-av-hat.kicad_pcb >/dev/null
kicad-cli pcb export drill --format excellon --excellon-separate-th -o build/fab/g/ ps1-av-hat.kicad_pcb >/dev/null
(cd build/fab/g && zip -qX ../ps1-av-hat-gerbers.zip ./*)
mkdir -p fab && cp build/fab/ps1-av-hat-gerbers.zip fab/ps1-av-hat-gerbers.zip   # tracked copy for the PR, always from this board
kicad-cli pcb export pos --format csv --units mm --side front --exclude-dnp -o build/fab/pos.csv ps1-av-hat.kicad_pcb >/dev/null
python3 - <<'P'
import csv, collections, xml.etree.ElementTree as ET
lcsc, val, fp, skip = {}, {}, {}, set()
for c in ET.parse("build/netlist.xml").getroot().find("components"):
    f = {x.get("name"): x.text for x in c.iter("field")}
    r = c.get("ref")
    val[r], fp[r], lcsc[r] = c.findtext("value"), (c.findtext("footprint") or "").split(":")[-1], f.get("LCSC")
    if any(p.get("name") == "dnp" for p in c.findall("property")):
        skip.add(r)
g = collections.defaultdict(list)
for r in val:
    if lcsc[r] and r not in skip:
        g[(val[r], fp[r], lcsc[r])].append(r)
with open("build/fab/bom.csv", "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (v, p, l), rs in sorted(g.items(), key=lambda t: t[1][0]):
        w.writerow([v, ",".join(rs), p, l])
# KiCad and JLC disagree on a package's zero rotation or its origin; each was read off JLC's placement preview
ROT = {"USON-10_2.5x1.0mm_P0.5mm": -90, "SOT-23-6": -90, "SOT-23-5": -90, "R_Array_Convex_4x0402": 90}
ROT_PART = {"C404027": 180}                             # U6: this part's model starts half a turn from the other SOT-23-5s
DX = {"USB_C_Receptacle_HRO_TYPE-C-31-M-12": 1.55}      # mm along the part's insertion axis (J3 faces -x)
n = 0
with open("build/fab/pos.csv") as i, open("build/fab/cpl.csv", "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in csv.DictReader(i):
        if lcsc.get(r["Ref"]) and r["Ref"] not in skip:
            p = fp[r["Ref"]]
            w.writerow([r["Ref"], f"{float(r['PosX']) + DX.get(p, 0):.4f}", r["PosY"], "Top",
                        f"{(float(r['Rot']) + ROT_PART.get(lcsc[r['Ref']], ROT.get(p, 0))) % 360:g}"])
            n += 1
want = sum(len(v) for v in g.values())
print("fab:", len(g), "BOM lines,", want, "parts,", n, "placements")
assert n == want, "BOM and placement file disagree"
P
ls -la build/fab | tail -4
