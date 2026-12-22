#!/usr/bin/env python3
"""Measurements for the seven copper-review items plus the SLEA084 audit.

  widths   nets carrying more than one track width, and widths that are no class width
  fanout   fine-pitch parts: copper inside the mask window wider than the pad, off the pad axis,
           or joining two pads; the narrowest solder-mask dam on each side of the part
  in2      In2 zone outlines: vertices, edges off 0/45/90 degrees, B.Cu signal segments over an
           In2 split (a gap between fills of different nets, drill antipads excluded)
  silk     text items on F/B silk, a solid 10x10 mm square on B.SilkS
  bends    unfixed 2-way vertices per signal layer (a bend not at a pad or via)
  paste    TVP7002 exposed pad: paste coverage, smallest paste-to-drill distance
  fcu      F.Cu GND pour present, stitching vias inside it, USB pair to F.Cu GND fill distance
  slea084  TVP analog input spacing (10x trace width), SDA/SCL spacing, tracks under the PowerPad

Prints one block per item and exits 0; it is a census, the build gates on DRC and the plane check.
usage: check_review.py [board.kicad_pcb]
"""
import fnmatch
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew
from pcbnew import FromMM as MM, ToMM as TOMM

HAT = Path(__file__).resolve().parent.parent
L1, IN1, IN2, L4 = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
POUR = ("+3V3", "+5V", "+2V5", "+3V3A", "+1V9D", "TVP_AVDD", "AUD_AVDD", "TVP_PLLVDD", "OSC_VDD",
        "+1V9A", "AUD_OSC_VDD")
USB_NETS = ("AUD_DP", "AUD_DM", "AUD_DP_C", "AUD_DM_C")
TVP = "U1"


def class_widths(pcb):
    d = json.loads(Path(pcb).with_suffix(".kicad_pro").read_text())["net_settings"]
    widths = {c["name"]: c["track_width"] for c in d["classes"]}

    def width(net):
        for pat in d.get("netclass_patterns", []):
            if fnmatch.fnmatchcase(net, pat["pattern"]):
                return widths[pat["netclass"]]
        return widths["Default"]
    return width, set(widths.values())


def seg_shape(t):
    return pcbnew.SHAPE_SEGMENT(t.GetStart(), t.GetEnd(), t.GetWidth())


def pad_at(pads, layer, q):
    c = pcbnew.SHAPE_CIRCLE(q, 1)
    for p in pads:
        if p.IsOnLayer(layer) and p.GetBoundingBox().Contains(q) and \
                pcbnew.SHAPE.Collide(p.GetEffectiveShape(layer), c, 0):
            return p
    return None


def fine_pitch(fp):
    smd = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber()]
    if len(smd) < 8:
        return None
    best = 1e9
    for i, a in enumerate(smd):
        for b in smd[i + 1:i + 3]:
            best = min(best, TOMM((a.GetPosition() - b.GetPosition()).EuclideanNorm()))
    return best if 0.3 <= best <= 0.65 else None


def main(path):
    board = pcbnew.LoadBoard(str(path))
    width, cls = class_widths(path)
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [pcbnew.Cast_to_PCB_VIA(t) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}

    # ---- 1 widths
    byn = defaultdict(set)
    odd, necks = set(), 0
    for t in tracks:
        w = round(TOMM(t.GetWidth()), 4)
        want = width(t.GetNetname())
        if abs(w - want) > 0.0005:
            ends = [pad_at(pads, t.GetLayer(), q) for q in (t.GetStart(), t.GetEnd())]
            neck = any(p is not None and w <= TOMM(min(p.GetSize().x, p.GetSize().y)) + 0.0005 for p in ends)
            if neck and t.GetLength() <= MM(1.2):
                necks += 1
                continue
            if w not in cls:
                odd.add(w)
        byn[t.GetNetname()].add(w)
    multi = sorted(n for n, s in byn.items() if len(s) > 1)
    print(f"[1 widths] nets with more than one width (pad-entry necks excluded): {len(multi)}; "
          f"pad-entry necks: {necks}; non-class widths: {sorted(odd)}")
    for n in multi[:40]:
        print(f"    {n}: {sorted(byn[n])}")

    # ---- 2 fan-out and mask dams
    exp = board.GetDesignSettings().m_SolderMaskExpansion
    for ref, fp in sorted(fps.items()):
        pitch = fine_pitch(fp)
        if pitch is None:
            continue
        win = pcbnew.SHAPE_POLY_SET()
        mpads = [p for p in fp.Pads() if p.IsOnLayer(pcbnew.F_Mask) and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                 and TOMM(max(p.GetSize().x, p.GetSize().y)) < 3]
        for p in mpads:
            s = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(s, pcbnew.F_Mask, exp + p.GetLocalSolderMaskMargin() if p.GetLocalSolderMaskMargin() else exp,
                                      MM(0.005), pcbnew.ERROR_INSIDE)
            win.BooleanAdd(s)
        bad = []
        for t in tracks:
            if t.GetLayer() != L1 or not win.Collide(seg_shape(t), 0):
                continue
            ends = [pad_at(mpads, L1, q) for q in (t.GetStart(), t.GetEnd())]
            hit = [p for p in mpads if p.GetNetname() == t.GetNetname() and
                   pcbnew.SHAPE.Collide(p.GetEffectiveShape(L1), seg_shape(t), 0)]
            p0 = next((p for p in ends if p is not None), hit[0] if hit else None)
            w = TOMM(t.GetWidth())
            why = []
            if p0 is not None and w > TOMM(min(p0.GetSize().x, p0.GetSize().y)) + 0.001:
                why.append(f"width {w:.3f} > pad")
            dx, dy = t.GetEnd().x - t.GetStart().x, t.GetEnd().y - t.GetStart().y
            if p0 is not None:
                long_x = p0.GetBoundingBox().GetWidth() > p0.GetBoundingBox().GetHeight()
                if (long_x and abs(dy) > 1000) or (not long_x and abs(dx) > 1000):
                    why.append("off the pad axis")
            if len({p.GetNumber() for p in hit}) > 1:
                why.append("joins pads " + ",".join(sorted({p.GetNumber() for p in hit})))
            if why:
                bad.append((t.GetNetname(), TOMM(t.GetStart().x), TOMM(t.GetStart().y), "; ".join(why)))
        # dams: gap between neighbouring mask openings, per side of the part
        dams = defaultdict(lambda: 9.9)
        c = fp.GetPosition()
        for i, a in enumerate(mpads):
            sa = pcbnew.SHAPE_POLY_SET()
            a.TransformShapeToPolygon(sa, pcbnew.F_Mask, exp, MM(0.005), pcbnew.ERROR_INSIDE)
            for b in mpads[i + 1:]:
                if (a.GetPosition() - b.GetPosition()).EuclideanNorm() > MM(1.0):
                    continue
                sb = pcbnew.SHAPE_POLY_SET()
                b.TransformShapeToPolygon(sb, pcbnew.F_Mask, exp, MM(0.005), pcbnew.ERROR_INSIDE)
                d = math.inf
                for k in range(sb.COutline(0).PointCount()):
                    pt = sb.COutline(0).CPoint(k)
                    d = min(d, TOMM(sa.COutline(0).SquaredDistance(pt) ** 0.5))
                qx, qy = TOMM(a.GetPosition().x - c.x), TOMM(a.GetPosition().y - c.y)
                side = ("E" if qx > 0 else "W") if abs(qx) > abs(qy) else ("S" if qy > 0 else "N")
                dams[side] = min(dams[side], d)
        print(f"[2 fanout] {ref} pitch {pitch:.2f}: copper in the mask window off-spec: {len(bad)}; "
              f"min mask dam per side: " + ", ".join(f"{k} {v:.3f}" for k, v in sorted(dams.items())))
        for b in bad[:30]:
            print(f"    {b[0]} at ({b[1]:.3f},{b[2]:.3f}): {b[3]}")

    # ---- 3 In2 outlines and splits under B.Cu
    zs = [board.GetArea(i) for i in range(board.GetAreaCount())]
    in2 = [z for z in zs if z.GetLayer() == IN2 and not z.GetIsRuleArea()]
    tot_v = tot_off = tot_short = 0
    for z in in2:
        o = z.Outline()
        nv = off = short = 0
        for i in range(o.OutlineCount()):
            ch = o.COutline(i)
            n = ch.PointCount()
            nv += n
            for k in range(n):
                a, b = ch.CPoint(k), ch.CPoint((k + 1) % n)
                if (b - a).EuclideanNorm() <= MM(0.4):
                    short += 1
                ang = math.degrees(math.atan2(b.y - a.y, b.x - a.x)) % 45
                if min(ang, 45 - ang) > 0.5:
                    off += 1
        tot_v += nv
        tot_off += off
        tot_short += short
        if z.GetNetname() != "GND":
            print(f"    In2 {z.GetNetname():12s} vertices {nv:5d}, edges off 0/45/90: {off}, edges <= 0.4 mm (stair steps): {short}")
    print(f"[3 in2] In2 zone vertices {tot_v}, edges off 0/45/90 degrees: {tot_off}, edges <= 0.4 mm: {tot_short}")
    fill = pcbnew.SHAPE_POLY_SET()
    for z in in2:
        fill.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(IN2)))
    ol = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(ol, True)
    gap = pcbnew.SHAPE_POLY_SET(ol)
    gap.Inflate(MM(-0.5), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))   # the edge pull-back is no split
    gap.BooleanSubtract(fill)
    drills = pcbnew.SHAPE_POLY_SET()
    for v in vias:
        drills.BooleanAdd(_disc(v.GetPosition(), v.GetWidth(L1) // 2 + MM(0.35)))
    for p in pads:
        if p.GetDrillSize().x > 0:
            r = max(p.GetSize().x, p.GetSize().y) // 2 + MM(0.35)
            drills.BooleanAdd(_disc(p.GetPosition(), r))
    gap.BooleanSubtract(drills)
    cross = defaultdict(int)
    for t in tracks:
        if t.GetLayer() == L4 and t.GetNetname() != "GND" and gap.Collide(seg_shape(t), 0):
            cross[t.GetNetname()] += 1
    print(f"[3 in2] B.Cu signal segments over an In2 split: {sum(cross.values())} on {len(cross)} nets")
    for n, k in sorted(cross.items()):
        print(f"    {n}: {k}")

    # ---- 4 silk
    txt = defaultdict(list)
    square = 0
    for d in board.GetDrawings():
        if d.GetClass() in ("PCB_TEXT", "PCB_TEXTBOX"):
            txt[d.GetLayerName()].append(d.GetText())
        if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.B_SilkS and d.IsSolidFill():
            bb = d.GetBoundingBox()
            if TOMM(bb.GetWidth()) >= 9.99 and TOMM(bb.GetHeight()) >= 9.99:
                square += 1
    print(f"[4 silk] texts: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(txt.items())) +
          f"; solid >=10x10 squares on B.SilkS: {square}")
    for k, v in sorted(txt.items()):
        for s in v:
            print(f"    {k}: {s!r}")

    # ---- 5 bends
    nodes = defaultdict(list)
    for t in tracks:
        for q in (t.GetStart(), t.GetEnd()):
            nodes[(t.GetNetCode(), t.GetLayer(), q.x, q.y)].append(t)
    free = defaultdict(int)
    bends = []
    for (nc, lay, x, y), lst in nodes.items():
        if len(lst) != 2:
            continue
        q = pcbnew.VECTOR2I(x, y)
        if pad_at(pads, lay, q) or any((v.GetPosition() - q).EuclideanNorm() <= v.GetWidth(L1) // 2 for v in vias):
            continue
        a, b = lst
        fa = a.GetEnd() if (a.GetStart().x, a.GetStart().y) == (x, y) else a.GetStart()
        fb = b.GetEnd() if (b.GetStart().x, b.GetStart().y) == (x, y) else b.GetStart()
        cr = (fa.x - x) * (fb.y - y) - (fa.y - y) * (fb.x - x)
        if abs(cr) > 1e-4 * (fa - q).EuclideanNorm() * (fb - q).EuclideanNorm():
            bends.append((nc, lay, x, y))
            free[pcbnew.LayerName(lay) if hasattr(pcbnew, "LayerName") else board.GetLayerName(lay)] += 1
    print("[5 bends] unfixed bends: " + ", ".join(f"{k} {v}" for k, v in sorted(free.items())) +
          f"; segments: {len(tracks)}")
    # pre-prune check: which of these bends sit next to router copper the prune later removed (the
    # thing the bend went around is gone, so the bend is pointless)
    pre = HAT / "build" / "route.kicad_pcb"
    if pre.exists():
        pb = pcbnew.LoadBoard(str(pre))
        now = {(t.GetNetname(), t.GetLayer(), min((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)),
                max((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y))) for t in tracks}
        gone = [t for t in pb.GetTracks() if t.GetClass() == "PCB_TRACK" and
                (t.GetNetname(), t.GetLayer(), min((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)),
                 max((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y))) not in now and
                t.GetNetname() in ("GND",) + tuple(POUR)]
        hits = []
        for nc, lay, x, y in bends:
            q = pcbnew.VECTOR2I(x, y)
            for g in gone:
                if g.GetLayer() == lay and g.GetNetCode() != nc and \
                        pcbnew.SHAPE.Collide(seg_shape(g), pcbnew.SHAPE_CIRCLE(q, 1), MM(0.6)):
                    hits.append((board.FindNet(nc).GetNetname() if hasattr(board, "FindNet") else nc,
                                 board.GetLayerName(lay), TOMM(x), TOMM(y), g.GetNetname()))
                    break
        print(f"    pre-prune: router wires the prune removed: {len(gone)}; bends within 0.6 mm of one: {len(hits)}")
        for h in hits[:20]:
            print(f"        {h[0]} {h[1]} ({h[2]:.3f},{h[3]:.3f}) beside removed {h[4]}")

    # ---- 6 EP paste
    u = fps.get(TVP)
    if u:
        ep = [p for p in u.Pads() if p.GetNumber() == "101" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
        holes = [p for p in u.Pads() if p.GetDrillSize().x > 0]
        epa = sum(TOMM(p.GetSize().x) * TOMM(p.GetSize().y) for p in ep)
        paste = pcbnew.SHAPE_POLY_SET()
        for p in u.Pads():
            if p.IsOnLayer(pcbnew.F_Paste) and p.GetNumber() in ("101", "") and \
                    TOMM((p.GetPosition() - u.GetPosition()).EuclideanNorm()) < 4.5:
                s = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(s, pcbnew.F_Paste, p.GetLocalSolderPasteMargin() or 0, MM(0.005),
                                          pcbnew.ERROR_INSIDE)
                paste.BooleanAdd(s)
        pa = sum(abs(paste.COutline(i).Area()) for i in range(paste.OutlineCount())) / 1e12
        dmin = 9.9
        for h in holes:
            r = TOMM(h.GetDrillSize().x) / 2
            for i in range(paste.OutlineCount()):
                ch = paste.COutline(i)
                inside = ch.PointInside(h.GetPosition())
                dmin = min(dmin, -1.0 if inside else TOMM(ch.SquaredDistance(h.GetPosition()) ** 0.5) - r)
        print(f"[6 paste] {TVP} EP {epa:.2f} mm2, paste {pa:.2f} mm2 in {paste.OutlineCount()} apertures "
              f"= {100 * pa / epa if epa else 0:.1f} %; drills {len(holes)}, min paste-to-drill-edge {dmin:.3f} mm "
              f"(-1 = paste over a hole)")

    # ---- 7 F.Cu pour
    fz = [z for z in zs if z.GetLayer() == L1 and z.GetNetname() == "GND" and not z.GetIsRuleArea()]
    print(f"[7 fcu] F.Cu GND zones: {len(fz)}")
    if fz:
        ff = pcbnew.SHAPE_POLY_SET()
        for z in fz:
            ff.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(L1)))
        area = sum(abs(ff.COutline(i).Area()) for i in range(ff.OutlineCount())) / 1e12
        st = sum(1 for v in vias if v.GetNetname() == "GND" and ff.Collide(v.GetPosition(), 0))
        dmin = 9.9
        for t in tracks:
            if t.GetNetname() in USB_NETS and t.GetLayer() == L1:
                sh = seg_shape(t)
                d = next((k * 0.01 for k in range(0, 200) if ff.Collide(sh, MM(k * 0.01))), 9.9)
                dmin = min(dmin, d)
        print(f"    fill outlines {ff.OutlineCount()}, {area:.1f} mm2; GND vias in the fill {st}; "
              f"USB pair edge to F.Cu GND fill {dmin:.3f} mm")

    # ---- SLEA084
    print("[slea084]")
    tv = [t for t in tracks if t.GetNetname().startswith(("TVP_RIN", "TVP_GIN", "TVP_BIN", "TVP_SOG"))]
    worst = []
    for t in tv:
        need = 10 * TOMM(t.GetWidth())
        best = 9.9
        bn = ""
        for o in tracks:
            if o.GetLayer() != t.GetLayer() or o.GetNetname() == t.GetNetname() or o.GetNetname() == "GND":
                continue
            d = seg_dist(t, o) - (TOMM(t.GetWidth()) + TOMM(o.GetWidth())) / 2
            if d < best:
                best, bn = d, o.GetNetname()
        if best < need:
            worst.append((best, t.GetNetname(), bn, need))
    by = {}
    for d, n, o, need in sorted(worst):
        by.setdefault(n, (d, o, need))
    print(f"    (b) analog input segments closer than 10x width to another signal: {len(worst)}")
    for n, (d, o, need) in sorted(by.items()):
        print(f"        {n}: {d:.3f} mm to {o} (want {need:.2f})")
    i2c = [t for t in tracks if t.GetNetname() in ("TVP_SDA", "TVP_SCL", "SDA", "SCL", "I2C_SDA", "I2C_SCL")]
    print(f"    (c) I2C segments: {len(i2c)} on nets {sorted({t.GetNetname() for t in i2c})}")
    if u:
        epp = [p for p in u.Pads() if p.GetNumber() == "101" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD][0]
        under = [t for t in tracks if t.GetLayer() in (L1, L4) and t.GetNetname() != "GND" and
                 pcbnew.SHAPE.Collide(epp.GetEffectiveShape(L1), seg_shape(t), MM(0.1))]
        print(f"    (h) F.Cu and B.Cu non-GND tracks within 0.1 mm of the PowerPad: {len(under)}; PowerPad net {epp.GetNetname()}")
    return 0


def _pd(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def seg_dist(t, o):
    """mm between the centre lines of two track segments (0 if they cross)"""
    a, b = (TOMM(t.GetStart().x), TOMM(t.GetStart().y)), (TOMM(t.GetEnd().x), TOMM(t.GetEnd().y))
    c, d = (TOMM(o.GetStart().x), TOMM(o.GetStart().y)), (TOMM(o.GetEnd().x), TOMM(o.GetEnd().y))

    def ccw(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if ccw(a, b, c) * ccw(a, b, d) < 0 and ccw(c, d, a) * ccw(c, d, b) < 0:
        return 0.0
    return min(_pd(a, c, d), _pd(b, c, d), _pd(c, a, b), _pd(d, a, b))


def _disc(c, r, n=16):
    s = pcbnew.SHAPE_POLY_SET()
    s.NewOutline()
    rr = r / math.cos(math.pi / n)
    for k in range(n):
        a = 2 * math.pi * k / n
        s.Append(int(c.x + rr * math.cos(a)), int(c.y + rr * math.sin(a)))
    return s


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else HAT / "ps1-av-hat.kicad_pcb"))
