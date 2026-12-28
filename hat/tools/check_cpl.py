#!/usr/bin/env python3
"""Compare each fitted part's footprint with JLC's own (EasyEDA) one, pad number by pad number: which turn and which
origin shift take JLC's onto ours. fab.sh has to add the same turn, or the part is placed rotated.
Usage: check_cpl.py DIR    DIR holds Cxxxx.pretty per part (easyeda2kicad --footprint --lcsc_id=Cxxxx --output DIR/Cxxxx)
Exit 1 if a turn or a shift over 0.1 mm is not in fab.sh's output."""
import csv, glob, math, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__)) + "/.."
MM = pcbnew.ToMM


def pads(fp):
    out = {}
    for p in fp.Pads():
        if p.GetNumber():
            q = p.GetFPRelativePosition()
            out.setdefault(p.GetNumber(), []).append((MM(q.x), MM(q.y), MM(p.GetSizeX()) * MM(p.GetSizeY())))
    return {n: max(v, key=lambda t: t[2])[:2] for n, v in out.items()}   # a split pad counts once, by its largest piece


def turn(p, deg):                    # KiCad's sense: counter-clockwise as seen, y down
    c, s = round(math.cos(math.radians(deg))), round(math.sin(math.radians(deg)))
    return p[0] * c + p[1] * s, -p[0] * s + p[1] * c


board = pcbnew.LoadBoard(HERE + "/ps1-av-hat.kicad_pcb")
cpl = {r["Designator"]: r for r in csv.DictReader(open(HERE + "/build/fab/cpl.csv"))}
bad = 0
for row in csv.DictReader(open(HERE + "/build/fab/bom.csv")):
    code, refs = row["LCSC Part #"], row["Designator"].split(",")
    lib = f"{sys.argv[1]}/{code}.pretty"
    mods = glob.glob(lib + "/*.kicad_mod")
    if not mods:
        print(f"{code:10} {refs[0]:5} {row['Footprint']}: JLC's footprint NOT FOUND, check by eye")
        bad += 1
        continue
    theirs = pads(pcbnew.FootprintLoad(lib, os.path.basename(mods[0])[:-10]))
    fp = board.FindFootprintByReference(refs[0])
    ours = pads(fp)
    both = sorted(set(ours) & set(theirs))
    best = []
    for d in (0, 90, 180, 270):
        m = [(ours[n], turn(theirs[n], d)) for n in both]
        ox, oy = (sum(a[i] - b[i] for a, b in m) / len(m) for i in (0, 1))
        best.append((max(math.hypot(a[0] - b[0] - ox, a[1] - b[1] - oy) for a, b in m), d, ox, oy))
    err, d, ox, oy = min(best)
    worst = []
    for r in refs:
        f = board.FindFootprintByReference(r)
        have = (float(cpl[r]["Rotation"]) - f.GetOrientationDegrees()) % 360
        x, y = turn((ox, oy), f.GetOrientationDegrees())
        dx = float(cpl[r]["Mid X"]) - MM(f.GetPosition().x) - x
        dy = -float(cpl[r]["Mid Y"]) - MM(f.GetPosition().y) - y
        if have != d or math.hypot(dx, dy) > 0.1:
            worst.append(f"{r} has {have:g}, off by {dx:+.2f} {dy:+.2f}")
    sym = len(both) == 2 and row["Designator"][0] in "RCF"
    if sym or row["Footprint"].startswith("R_Array"):   # the same turned by half, and arrays are numbered differently
        half = {(d + 180) % 360, d}
        worst = [w for w in worst if float(w.split()[2].strip(",")) not in half]
    bad += bool(worst)
    print(f"{code:10} {refs[0]:5} {row['Footprint'][:34]:34} pads {len(both)}/{len(ours)}/{len(theirs)} turn {d:3} shift {ox:+.2f} {oy:+.2f} "
          f"fit {err:.2f} next best {sorted(best)[1][0]:.2f}" + (" WRONG: " + "; ".join(worst) if worst else " ok"))
print("check_cpl:", "ok" if not bad else f"{bad} to look at")
sys.exit(bool(bad))
