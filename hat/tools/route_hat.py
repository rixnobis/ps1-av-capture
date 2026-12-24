#!/usr/bin/env python3
"""Routing for the hat: fixed copper, the router's problem file, and the finished board.

  route_hat.py route   - fan-out stubs, buck loop, build/pf.txt, run tools/pf_route.cpp, tracks and
                         vias back into the board, In2 power zones, GND fills, stitching, B.Cu keepouts
  route_hat.py silk    - board marking (build_hat_pcb.add_silk) against the final copper

Stackup (docs/stackup.md): L1 signals, parts and GND fill; In1 solid GND; In2 power strips in a GND
fill; B.Cu signals and GND fill. The router (pf_route.cpp) lays every net itself, power included, and
is deterministic: the same schematic and placement give the same board. Nets whose pads have not moved since
rev B are not routed again: their copper comes from tools/rev_b_copper.json (tools/extract_rev_b.py).
"""
import os
import json
import fnmatch
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pcbnew
from pcbnew import FromMM as MM, ToMM as TOMM, VECTOR2I

HAT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HAT / "tools"))

PCB = HAT / "ps1-av-hat.kicad_pcb"
BUILD = HAT / "build"
REV_B = HAT / "tools" / "rev_b_copper.json"

VIA_D, VIA_DRILL = 0.45, 0.2
CLR, GRID = 0.15, 0.05
# power nets: In2 strip width, F.Cu/B.Cu width (mm)
POWER = {"+3V3": (1.2, 0.4), "+5V": (1.2, 0.6), "+2V5": (1.2, 0.6), "+3V3A": (1.0, 0.4), "+1V9D": (1.0, 0.4),
         "TVP_AVDD": (1.0, 0.4), "AUD_AVDD": (0.8, 0.4), "AUD_OSC_VDD": (0.8, 0.4), "TVP_PLLVDD": (0.8, 0.4), "OSC_VDD": (0.8, 0.4),
         "+1V9A": (0.8, 0.4)}
POUR_NETS = list(POWER)
# video inputs, PLL filter, I2C: the router keeps other nets off them where it can (SLEA084)
QUIET = ("TVP_RIN*", "TVP_GIN*", "TVP_BIN*", "TVP_SOGIN*", "VIN_*", "AIN_*", "AUD_VIN*", "TVP_FILT*", "TVP_PLLF", "I2C_S*")
NOISY = ("VD_*", "TVP_[BG][0-9]", "TVP_*OUT", "TVP_DATACLK", "TVP_EXTCLK", "SW_2V5", "BST_2V5", "AUD_OSC", "AUD_SCKI", "AUD_BCK", "AUD_LRCK", "AUD_DOUT", "SAI_*")
L1, IN1, IN2, L4 = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
LAYER = {0: L1, 1: IN2, 2: L4}
TVP = "U1"
# pads tied together by hand_buck(): one terminal for the router
JOINED = [("U2.2", "L1.1", "C42.2"), ("U2.3", "C39.1"), ("U2.6", "C42.1")]


def v2(x, y):
    return VECTOR2I(MM(float(x)), MM(float(y)))


def class_width_fn(pcb):
    d = json.loads(Path(pcb).with_suffix(".kicad_pro").read_text())["net_settings"]
    widths = {c["name"]: c["track_width"] for c in d["classes"]}

    def width(net):
        for pat in d.get("netclass_patterns", []):
            if fnmatch.fnmatchcase(net, pat["pattern"]):
                return widths[pat["netclass"]]
        return widths["Default"]
    width.classes = set(widths.values())
    return width


STD_W = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.6)


def snap_width(w):
    """Largest standard width not above w (a pad-width neck reads 0.25, not 0.2798)."""
    return max([x for x in STD_W if x <= w + 1e-6] or [STD_W[0]])


def fine_pitch(fp):
    """Pin pitch of a fine-pitch SMD part (<= 0.65 mm), else None."""
    smd = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber()
           and TOMM(max(p.GetSize().x, p.GetSize().y)) < 3]
    if len(smd) < 8:
        return None
    best = 1e9
    for i, a in enumerate(smd):
        for b in smd[i + 1:i + 3]:
            best = min(best, TOMM((a.GetPosition() - b.GetPosition()).EuclideanNorm()))
    return best if 0.3 <= best <= 0.65 else None


def pad_axis(pad):
    """(unit outward direction along the pad's long axis, half-length mm) for a fine-pitch pin:
    outward = away from the footprint centre."""
    fc = pad.GetParentFootprint().GetPosition()
    c = pad.GetPosition()
    bb = pad.GetBoundingBox()
    if bb.GetWidth() >= bb.GetHeight():
        d = (1.0 if c.x > fc.x else -1.0, 0.0)
        half = TOMM(bb.GetWidth()) / 2
    else:
        d = (0.0, 1.0 if c.y > fc.y else -1.0)
        half = TOMM(bb.GetHeight()) / 2
    return d, half


DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7071, 0.7071), (0.7071, -0.7071),
        (-0.7071, 0.7071), (-0.7071, -0.7071)]


def seg_dist(q, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / l2)) if l2 else 0.0
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


class Route:
    """Board plus the fixed copper laid before the router runs."""

    def __init__(self, board):
        self.b = board
        self.ol = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(self.ol, True)
        self.width = class_width_fn(PCB)
        self.nets = {str(n): board.FindNet(str(n)) for n in board.GetNetsByName()}
        self.power_stubs = []
        self.through = []          # pad pairs joined under an ESD array
        self.bridged = set()       # GND pads joined to a neighbour by fixed copper
        self.fixed = []            # (net, layer, a, b, width)
        self.keep_segs, self.keep_vias = [], []
        old = json.loads(REV_B.read_text())
        now = {}
        for fp, p in self.pads():
            if p.GetNumber() and wired(p) and fp.IsFlipped() and p.GetDrillSize().x == 0:
                now.setdefault(p.GetNetname(), set()).add(("back", fp.GetReference(), p.GetNumber()))   # never where rev B had it
            elif p.GetNumber() and wired(p):
                now.setdefault(p.GetNetname(), set()).add((round(TOMM(p.GetPosition().x), 2), round(TOMM(p.GetPosition().y), 2)))
        self.kept = {n for n, xy in old["pads"].items() if now.get(n) == {tuple(q) for q in xy}}
        self.keep_segs = [(n, L, w, (a, b), (c, d)) for n, L, w, a, b, c, d in old["segs"] if n in self.kept]
        self.keep_vias = [(n, x, y) for n, x, y in old["vias"] if n in self.kept]
        # +3V3 and +3V3A gained loads: their rev B tree stays, without branches to pads that are gone, and the
        # router only joins the new pads to it. self.tree: net -> (cells to join, pads already on it)
        self.tree = {}
        for net in ("+3V3", "+3V3A"):
            here = now[net] & {tuple(q) for q in old["pads"][net]}
            segs = [(L, w, (a, b), (c, d)) for n, L, w, a, b, c, d in old["segs"] if n == net]
            vias = [(x, y) for n, x, y in old["vias"] if n == net]
            pol = [(p.GetBoundingBox(), p) for fp, p in self.pads() if p.GetNetname() == net]

            def held(k, L, q):
                if any(j != k and s[0] == L and seg_dist(q, s[2], s[3]) < 0.01 for j, s in enumerate(segs)):
                    return True
                if any(math.hypot(q[0] - x, q[1] - y) < 0.01 for x, y in vias):
                    return True
                return any((L == 0 or p.GetDrillSize().x > 0) and bb.Contains(v2(*q)) for bb, p in pol) or \
                    any(math.hypot(q[0] - e[0], q[1] - e[1]) < 0.06 for e in self.stub_ends(net))
            while True:
                bad = [k for k, s in enumerate(segs) if not held(k, s[0], s[2]) or not held(k, s[0], s[3])]
                lone = [v for v in vias if len({s[0] for s in segs if seg_dist(v, *s[2:]) < 0.01}) < 2]
                if not bad and not lone:
                    break
                segs = [s for k, s in enumerate(segs) if k not in bad]
                vias = [v for v in vias if v not in lone]
            self.keep_segs += [(net, *s) for s in segs]
            self.keep_vias += [(net, *v) for v in vias]
            # the pieces the tree fell into: two tracks belong together if they touch, or meet at a via or a pad
            root = list(range(len(segs)))

            def find(i):
                while root[i] != i:
                    i = root[i]
                return i
            for i, s in enumerate(segs):
                for j in range(i):
                    t = segs[j]
                    if s[0] == t[0] and min(seg_dist(s[2], *t[2:]), seg_dist(s[3], *t[2:]), seg_dist(t[2], *s[2:]), seg_dist(t[3], *s[2:])) < 0.01:
                        root[find(i)] = find(j)
            spots = [lambda s, v=v: min(seg_dist(v, *s[2:]), 9) < 0.01 for v in vias]
            spots += [lambda s, bb=bb, p=p: (s[0] == 0 or p.GetDrillSize().x > 0) and any(bb.Contains(v2(*e)) for e in s[2:]) for bb, p in pol]
            for fp, p in self.pads():
                if fp.GetReference() == TVP and p.GetNetname() == net:
                    ends = [e for e in self.stub_ends(net) if math.hypot(e[0] - TOMM(p.GetPosition().x), e[1] - TOMM(p.GetPosition().y)) < 2]
                    spots.append(lambda s, ends=ends: s[0] == 0 and any(math.dist(e, q) < 0.06 for e in ends for q in s[2:]))
            for at in spots:
                hit = [i for i, s in enumerate(segs) if at(s)]
                for i in hit[1:]:
                    root[find(i)] = find(hit[0])
            parts = {}
            for i, (L, w, a, b) in enumerate(segs):
                parts.setdefault(find(i), set()).update({(L, *a), (L, *b)})
            self.tree[net] = ([sorted(q) for q in parts.values()], here)
            print(net, "rev B tree pieces:", len(parts))
        gp = {(round(TOMM(p.GetPosition().x), 2), round(TOMM(p.GetPosition().y), 2)) for fp, p in self.pads() if p.GetNetname() == "GND"}
        self.gnd_done = {tuple(g["pad"]) for g in old["gnd"] if tuple(g["pad"]) in gp}
        for g in old["gnd"]:
            if tuple(g["pad"]) in self.gnd_done:
                self.keep_segs += [("GND", 0, w, (a, b), (c, d)) for w, a, b, c, d in g["segs"]]
                self.keep_vias.append(("GND", *g["via"]))
        print("ground pads that keep their rev B via:", len(self.gnd_done))
        print("nets that keep their rev B copper:", len(self.kept), "; routed new:", sorted(n for n in now if n not in self.kept and n != "GND"))

    def stub_ends(self, net):
        """Where fanout() ends the stubs of a TVP7002 supply pin (both ways)."""
        for fp, p in self.pads():
            if fp.GetReference() == TVP and p.GetNetname() == net:
                (ux, uy), half = pad_axis(p)
                for s in (1, -1):
                    yield TOMM(p.GetPosition().x) + s * ux * (half + 0.22), TOMM(p.GetPosition().y) + s * uy * (half + 0.22)

    def track(self, net, a, b, w, layer, fixed=False):
        t = pcbnew.PCB_TRACK(self.b)
        t.SetStart(v2(*a))
        t.SetEnd(v2(*b))
        t.SetWidth(MM(w))
        t.SetLayer(layer)
        t.SetNet(self.nets[net])
        self.b.Add(t)
        t.thisown = 0
        if fixed:
            self.fixed.append((net, layer, a, b, w))

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(v2(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(MM(VIA_D))
        v.SetDrill(MM(VIA_DRILL))
        v.SetNet(self.nets[net])
        v.SetLayerPair(L1, L4)
        self.b.Add(v)
        v.thisown = 0

    def pads(self):
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                yield fp, p


def wired(p):
    n = p.GetNetname()
    return bool(n) and not n.startswith("unconnected")


def pad_xy(r, ref, num):
    p = next(p for p in r.b.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)
    return TOMM(p.GetPosition().x), TOMM(p.GetPosition().y)


def hand_buck(r):
    """Buck (U2 TPS563201, L1, C39, C42) on L1: SW node U2.2 -> L1.1 straight and wide, VIN U2.3 ->
    C39.1 short and wide, bootstrap cap across U2.6 / SW."""
    u2 = {n: pad_xy(r, "U2", n) for n in "236"}
    r.track("SW_2V5", u2["2"], pad_xy(r, "L1", "1"), 0.6, L1, True)
    r.track("+5V", u2["3"], pad_xy(r, "C39", "1"), 0.6, L1, True)
    r.track("BST_2V5", u2["6"], pad_xy(r, "C42", "1"), 0.25, L1, True)
    x = pad_xy(r, "C42", "2")
    r.track("SW_2V5", x, (x[0], u2["2"][1]), 0.25, L1, True)
    r.track("SW_2V5", (x[0], u2["2"][1]), u2["2"], 0.25, L1, True)


BIT = {(1, 0): 1, (1, 1): 2, (0, 1): 4, (-1, 1): 8, (-1, 0): 16, (-1, -1): 32, (0, -1): 64, (1, -1): 128}


def fanout(r):
    """Fixed fan-out of the fine-pitch parts (review note 2): straight along the pad, no wider than the
    pad, until clear of the mask window. The router starts at the end of the stub. The TVP7002's GND pins
    each run straight in to the exposed pad, its supply pins may leave either way.
    Returns {(ref, pad): [(x, y, mask)]}."""
    tips, n_ep = {}, 0
    for fp in r.b.GetFootprints():
        if not fine_pitch(fp):
            continue
        ref = fp.GetReference()
        for p in fp.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not p.GetNumber() or not wired(p) or \
                    TOMM(max(p.GetSize().x, p.GetSize().y)) >= 3:
                continue
            net = p.GetNetname()
            (ux, uy), half = pad_axis(p)
            cx, cy = TOMM(p.GetPosition().x), TOMM(p.GetPosition().y)
            narrow = TOMM(min(p.GetSize().x, p.GetSize().y))
            cls = r.width(net)
            if ref == TVP and net == "GND":
                ep = next(q for q in fp.Pads() if q.GetNumber() == "101" and q.GetDrillSize().x == 0)
                bb = ep.GetBoundingBox()
                if ux:
                    end = (TOMM(bb.GetRight() if ux > 0 else bb.GetLeft()) - ux * 0.3, cy)
                else:
                    end = (cx, TOMM(bb.GetBottom() if uy > 0 else bb.GetTop()) - uy * 0.3)
                r.track(net, (cx, cy), end, 0.2, L1, True)
                tips[(ref, p.GetNumber())] = []
                n_ep += 1
                continue
            w = min(cls, snap_width(narrow))
            if net == "GND":
                w = min(w, 0.2)        # leaves a 0.4 mm supply track room on the next pin
            out = []
            inward = net == "GND" and "TSSOP-30" in fp.GetFPIDAsString()      # the ADC's ground vias sit under its body
            for s in ((1, -1) if ref == TVP and net in POWER else (-1,) if inward else (1,)):
                e = (cx + s * ux * (half + 0.22), cy + s * uy * (half + 0.22))
                e = tuple(round(round(v / GRID) * GRID, 4) if (ux, uy)[i] else v for i, v in enumerate(e))
                if ref == TVP and net in POWER or "USON-10" in fp.GetFPIDAsString():    # drawn after routing, where the router used it
                    r.fixed.append((net, L1, (cx, cy), e, w))
                    r.power_stubs.append((net, (cx, cy), e, w))
                else:
                    r.track(net, (cx, cy), e, w, L1, True)
                out.append((*e, BIT[(int(-s * ux), int(-s * uy))]))
            tips[(ref, p.GetNumber())] = out
    # TPD4E05U06: opposite pads carry one channel, joined by a straight track under the body (flow-through)
    for fp in r.b.GetFootprints():
        if "USON-10" in fp.GetFPIDAsString():
            pn = {p.GetNumber(): p.GetNetname() for p in fp.Pads()}
            for a, b in (("1", "10"), ("2", "9"), ("3", "8"), ("4", "7"), ("5", "6")):
                if pn[a] and pn[a] == pn[b]:
                    r.track(pn[a], pad_xy(r, fp.GetReference(), a), pad_xy(r, fp.GetReference(), b), 0.25 if a == "3" else r.width(pn[a]), L1, True)
                    r.through.append((f"{fp.GetReference()}.{a}", f"{fp.GetReference()}.{b}"))
            r.bridged.add((fp.GetReference(), "3"))     # the via goes on pad 8's side, away from the live channels
    print("fan-out stubs:", sum(len(t) for t in tips.values()), "; TVP GND pins straight to the exposed pad:", n_ep)
    return tips


def ep_box(r):
    """TVP7002 PowerPad outline (mm): x0, y0, x1, y1"""
    p = next(q for q in r.b.FindFootprintByReference(TVP).Pads() if q.GetNumber() == "101" and q.GetDrillSize().x == 0)
    bb = p.GetBoundingBox()
    return tuple(TOMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))


def poly_pts(ps):
    c = ps.COutline(0)
    return [(TOMM(c.CPoint(i).x), TOMM(c.CPoint(i).y)) for i in range(c.PointCount())]


def problem(r, tips):
    """Write build/pf.txt: grid, outline, fixed copper, nets with their terminals."""
    bb = r.ol.BBox()
    ox = math.floor(TOMM(bb.GetX()) * 2) / 2 - 0.5
    oy = math.floor(TOMM(bb.GetY()) * 2) / 2 - 0.5
    W = int((TOMM(bb.GetRight()) - ox + 0.5) / GRID)
    H = int((TOMM(bb.GetBottom()) - oy + 0.5) / GRID)
    out = [f"grid {GRID} {ox} {oy} {W} {H} {CLR} 0.4",
           "outline " + " ".join(f"{x:.4f} {y:.4f}" for x, y in poly_pts(r.ol))]
    code = {n: i + 1 for i, n in enumerate(sorted(n for n in r.nets if n))}

    def shape(net, mask, extra, hole, pts):
        out.append(f"shape {code.get(net, 0)} {mask} {extra} {int(hole)} " + " ".join(f"{x:.4f} {y:.4f}" for x, y in pts))
    byn, gnd_at = {}, []
    for fp, p in r.pads():
        ref, num, net = fp.GetReference(), p.GetNumber(), p.GetNetname()
        c = (TOMM(p.GetPosition().x), TOMM(p.GetPosition().y))
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            d = TOMM(p.GetDrillSize().x)
            shape("", 7, 0.13, True, [(c[0] + d / 2 * math.cos(k * math.pi / 12), c[1] + d / 2 * math.sin(k * math.pi / 12)) for k in range(24)])
            continue
        th = p.GetDrillSize().x > 0
        back = not th and p.IsOnLayer(L4)
        if not th and not back and not p.IsOnLayer(L1):
            continue               # paste-only apertures
        s = pcbnew.SHAPE_POLY_SET()
        p.TransformShapeToPolygon(s, L4 if back else L1, 0, MM(0.005), pcbnew.ERROR_OUTSIDE)
        shape(net, 7 if th else 4 if back else 1, 0, th, poly_pts(s))
        if (ref, num) in tips:
            shape(net, 1, -1, False, poly_pts(s))
        if not wired(p):
            continue
        if (ref, num) in tips:
            cells = [(0, x, y, m) for x, y, m in tips[(ref, num)]]
        else:
            cells = [(L, *c, 0) for L in ((0, 1, 2) if th else (2,) if back else (0,))]
        if net == "GND":
            # coincident pads (USB-C A1/B12) and the far GND pad of an ESD array share one via
            twin = any(math.hypot(c[0] - x, c[1] - y) < 0.05 for x, y in gnd_at) or (ref, num) in r.bridged
            gnd_at.append(c)
            if (round(c[0], 2), round(c[1], 2)) in r.gnd_done:
                continue
            if not th and cells and num != "101" and not twin:
                byn.setdefault(net, []).append((f"{ref}.{num}", cells))
        elif net in r.tree and (round(c[0], 2), round(c[1], 2)) in r.tree[net][1]:
            continue
        else:
            byn.setdefault(net, []).append((f"{ref}.{num}", cells))
    for net, (parts, _) in r.tree.items():
        for k, cells in enumerate(parts):
            byn.setdefault(net, []).insert(k, (f"rev B tree {k}", [(*q, 0) for q in cells]))
    ep = ep_box(r)                  # SLEA084: no trace under the PowerPad
    shape("", 5, 0, False, [(ep[0], ep[1]), (ep[2], ep[1]), (ep[2], ep[3]), (ep[0], ep[3])])
    for net, layer, a, b, w in r.fixed:
        # a capsule as an octagon-ended polygon, drawn slightly outside the true outline
        s = pcbnew.SHAPE_POLY_SET(_capsule(a, b, w / 2))
        shape(net, 1, 0, False, poly_pts(s))
    for net, L, w, a, b in r.keep_segs:         # a B.Cu track and an In2 strip exclude each other, as in the router
        shape(net, 1 if L == 0 else 6, 0 if L == 0 else 0.05, False, poly_pts(_capsule(a, b, w / 2)))
    for net, x, y in r.keep_vias:
        shape(net, 7, 0, False, poly_pts(_capsule((x, y), (x, y), VIA_D / 2)))
    nn = 0
    for net, terms in sorted(byn.items()):
        if net in r.kept:
            continue
        if net == "GND":
            for name, cells in terms:
                w = 0.4 if len(cells[0]) and cells[0][3] == 0 else 0.25
                out.append(f"net GND:{name} {code[net]} 2 {w} 1 0 1 0 1 1 0 0")
                out.append("term " + " ".join(f"{L} {x:.4f} {y:.4f} {m}" for L, x, y, m in cells))
            continue
        for grp in JOINED + r.through:
            hit = [t for t in terms if t[0] in grp]
            if len(hit) > 1:
                terms = [t for t in terms if t[0] not in grp] + [(hit[0][0], [c for t in hit for c in t[1]])]
        if len(terms) < 2:
            continue
        nn += 1
        q = any(fnmatch.fnmatchcase(net, k) for k in QUIET)
        a = any(fnmatch.fnmatchcase(net, k) for k in NOISY)
        if net in POWER:
            i2, f = POWER[net]
            out.append(f"net {net} {code[net]} 1 {f} 1.2 {i2} 0.7 0 1 1.5 0 0")     # power never on B.Cu
        else:
            w = r.width(net)
            out.append(f"net {net} {code[net]} 0 {w} 1 0 1 {w} {2.0 if q else 1.05} {8.0 if net == 'VD_PCLK' else 4.0 if q or net.startswith('VD_') else 2.0} {int(q)} {int(a)}")
        for name, cells in terms:
            out.append("term " + " ".join(f"{L} {x:.4f} {y:.4f} {m}" for L, x, y, m in cells))
    (BUILD / "pf.txt").write_text("\n".join(out) + "\n")
    print("router problem:", nn, "nets,", len(byn.get("GND", [])), "GND pads to the plane")
    return {v: k for k, v in code.items()}


def _capsule(a, b, r):
    """Track a-b of half width r as a polygon with octagonal ends (sides at 0/45/90 degrees)."""
    s = pcbnew.SHAPE_POLY_SET()
    k = r * math.tan(math.pi / 8)
    octo = [(r, k), (k, r), (-k, r), (-r, k), (-r, -k), (-k, -r), (k, -r), (r, -k)]
    pts = [(a[0] + x, a[1] + y) for x, y in octo] + [(b[0] + x, b[1] + y) for x, y in octo]
    # convex hull (the capsule of a 0/45/90 degree track is one)
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))

    def half(ps):
        h = []
        for p in ps:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 1e-9:
                h.pop()
            h.append(p)
        return h[:-1]
    s.NewOutline()
    for x, y in half(pts) + half(pts[::-1]):
        s.Append(MM(x), MM(y))
    return s


def make_zone(board, layer, net, poly, prio, name):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetOutline(poly)
    poly.thisown = 0
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(MM(0.15))
    z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if layer != L1 else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(MM(0.2))
    z.SetThermalReliefSpokeWidth(MM(0.25))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName(name)
    board.Add(z)
    z.thisown = 0
    return z


def rule_area(board, layer, poly, name, fill_only=False):
    rz = pcbnew.ZONE(board)
    rz.SetIsRuleArea(True)
    rz.SetDoNotAllowTracks(not fill_only)
    rz.SetDoNotAllowVias(False)
    rz.SetDoNotAllowPads(False)
    rz.SetDoNotAllowFootprints(False)
    rz.SetDoNotAllowZoneFills(fill_only)
    rz.SetLayer(layer)
    rz.SetOutline(poly)
    poly.thisown = 0
    rz.SetZoneName(name)
    board.Add(rz)
    rz.thisown = 0


def stitch(r, segs, vias, pitch=5.0):
    """GND vias along the board edge and on a 5 mm grid, wherever they clear all copper by 0.25 mm: they
    tie the F.Cu, In2 and B.Cu fills to In1."""
    items = []
    for fp, p in r.pads():
        s = pcbnew.SHAPE_POLY_SET()
        p.TransformShapeToPolygon(s, L1 if p.IsOnLayer(L1) else p.GetPrincipalLayer(), 0, MM(0.01), pcbnew.ERROR_INSIDE)
        items.append(s)
    for net, L, w, a, b in segs + [(n, 0, w, a, b) for n, _, a, b, w in r.fixed]:
        items.append(_capsule(a, b, w / 2))
    for net, x, y in vias:
        items.append(_capsule((x, y), (x, y), VIA_D / 2))
    boxes = np.array([[TOMM(v) for v in (s.BBox().GetX(), s.BBox().GetY(), s.BBox().GetRight(), s.BBox().GetBottom())] for s in items])
    edge = pcbnew.SHAPE_POLY_SET(r.ol)
    edge.Inflate(MM(-0.75), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    bb = r.ol.BBox()
    X0, Y0, X1, Y1 = TOMM(bb.GetX()), TOMM(bb.GetY()), TOMM(bb.GetRight()), TOMM(bb.GetBottom())
    got = []
    import build_hat_pcb as bh
    mk = bh.K(*bh.MARK)
    mkx, mky = TOMM(mk.x), TOMM(mk.y)

    def free(x, y):
        if max(abs(x - mkx), abs(y - mky)) < 5.0 + VIA_D / 2 + 0.1:      # the data-matrix square stays solid
            return False
        if not edge.Collide(v2(x, y), 0) or any(math.hypot(x - a, y - b) < pitch * 0.55 for a, b in got):
            return False
        m = VIA_D / 2 + 0.28
        near = np.nonzero((boxes[:, 0] < x + m) & (boxes[:, 2] > x - m) & (boxes[:, 1] < y + m) & (boxes[:, 3] > y - m))[0]
        c = pcbnew.SHAPE_CIRCLE(v2(x, y), MM(VIA_D / 2))
        return not any(items[k].Collide(c, MM(0.28)) for k in near)
    cand = []
    o = pcbnew.SHAPE_POLY_SET(r.ol)
    o.Inflate(MM(-0.9), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.01))
    P = poly_pts(o)
    for (ax, ay), (bx, by) in zip(P, P[1:] + P[:1]):
        L = math.hypot(bx - ax, by - ay)
        for k in range(int(L // pitch) + 1):
            t = (k + 0.5) / (int(L // pitch) + 1)
            cand.append([(ax + (bx - ax) * t, ay + (by - ay) * t)])
    ring = sorted(((dx * 0.25, dy * 0.25) for dx in range(-6, 7) for dy in range(-6, 7)), key=lambda d: d[0] ** 2 + d[1] ** 2)
    for i in range(int((X1 - X0) / pitch) + 1):
        for j in range(int((Y1 - Y0) / pitch) + 1):
            x, y = round(X0 + (i + 0.5) * pitch, 1), round(Y0 + (j + 0.5) * pitch, 1)
            cand.append([(x + dx, y + dy) for dx, dy in ring])
    for spots in cand:
        for x, y in spots:
            if free(x, y):
                got.append((x, y))
                r.via("GND", x, y)
                break
    return got


def straighten(r, segs, vias):
    """Shorten tracks that still go round something no longer there (rev B copper kept in rev C) or that the router
    left with a needless dodge: any stretch between two corners becomes the direct way in 45 degree steps where that
    is shorter and keeps every clearance of the router problem. Pads, vias and branches stay where they are. The QUIET nets
    are left alone: the router bends those to keep them away from others."""
    name = {str(i + 1): n for i, n in enumerate(sorted(n for n in r.nets if n))}
    obst = {0: [], 2: []}           # layer -> (net, clearance, shape, box)

    def add(net, layers, clr, poly):
        bb = poly.BBox()
        box = [TOMM(v) for v in (bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom())]
        for L in layers:
            obst[L].append((net, clr, poly, box))
    for line in (BUILD / "pf.txt").read_text().splitlines():
        t = line.split()
        if t[0] == "shape" and float(t[3]) >= 0:
            poly = pcbnew.SHAPE_POLY_SET()
            poly.NewOutline()
            for x, y in zip(t[5::2], t[6::2]):
                poly.Append(MM(float(x)), MM(float(y)))
            add(name.get(t[1], ""), [L for L in (0, 2) if int(t[2]) >> L & 1], CLR + float(t[3]), poly)
    for net, x, y in vias:
        add(net, (0, 2), CLR, _capsule((x, y), (x, y), VIA_D / 2))
    for net, L, w, a, b in segs:
        if L == 1:
            add(net, (2,), CLR + 0.05, _capsule(a, b, w / 2))

    def loud(n, keys):
        return any(fnmatch.fnmatchcase(n, k) for k in keys)

    def clear(net, w, pts, room, near):
        """No obstacle too near; a quiet net and any other come no closer than room (mm)."""
        quiet = loud(net, QUIET)
        for a, b in zip(pts, pts[1:]):
            cap = _capsule(a, b, w / 2)
            box = min(a[0], b[0]) - w / 2, min(a[1], b[1]) - w / 2, max(a[0], b[0]) + w / 2, max(a[1], b[1]) + w / 2
            for n, clr, poly, o in near:
                c = max(clr, room) if n and n != "GND" and (quiet or loud(n, QUIET)) else clr
                if o[0] < box[2] + c and o[2] > box[0] - c and o[1] < box[3] + c and o[3] > box[1] - c and \
                        poly.Collide(cap, MM(c - 0.002)):
                    return False
        return True

    def length(pts):
        return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))

    def turn(a, b, c):
        """Direction change at b, degrees"""
        d = math.degrees(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]))
        return abs((d + 180) % 360 - 180)

    def direct(a, b):
        """Shortest ways from a to b in 45 degree steps: one corner, then the straight or the diagonal piece in the middle"""
        dx, dy = b[0] - a[0], b[1] - a[1]
        m, l = min(abs(dx), abs(dy)), abs(abs(dx) - abs(dy))
        d = math.copysign(1, dx), math.copysign(1, dy)
        e = (d[0], 0) if abs(dx) > abs(dy) else (0, d[1])
        for u, v, first, then in ((m, l, d, e), (l, m, e, d)):
            for t in [0.0] + [0.1 * n for n in range(1, int(u / 0.1))]:
                t = round(t / GRID) * GRID
                p = [a, (a[0] + first[0] * t, a[1] + first[1] * t)]
                p.append((p[1][0] + then[0] * v, p[1][1] + then[1] * v))
                p.append(b)
                p = [(round(x, 4), round(y, 4)) for x, y in p]
                yield [q for n, q in enumerate(p) if not n or math.dist(q, p[n - 1]) > 1e-3]
                if v < 1e-3 or u < 1e-3:
                    break
    own = {}
    for _, p in r.pads():
        for k, layer in ((0, L1), (2, L4)):
            if wired(p) and p.IsOnLayer(layer):
                own.setdefault((p.GetNetname(), k), []).append(p.GetEffectiveShape(layer))

    def touched(net, L, pts):
        """Pads of the net the centre line runs into: a track may feed a pad on its way past."""
        return {i for i, sh in enumerate(own.get((net, L), [])) for a, b in zip(pts, pts[1:])
                if pcbnew.SHAPE.Collide(sh, pcbnew.SHAPE_SEGMENT(v2(*a), v2(*b), 0), 0)}
    # chains of tracks between pads, vias and branches
    key = lambda q: (round(q[0], 3), round(q[1], 3))
    chains, other = [], []
    byn = {}
    for s in segs:
        if s[1] == 1 or s[0] == "GND" or loud(s[0], QUIET):
            other.append(s)
        else:
            byn.setdefault((s[0], s[1], s[2]), []).append((key(s[3]), key(s[4])))
    held = {(n, key((x, y))) for n, x, y in vias}
    tips = {(n, key(b)) for n, L, a, b, w in r.fixed}
    for (net, L, w), es in sorted(byn.items()):
        at = {}
        for i, (a, b) in enumerate(es):
            at.setdefault(a, []).append(i)
            at.setdefault(b, []).append(i)
        mix = {q for (n2, L2, w2), es2 in byn.items() if (n2, L2) == (net, L) and w2 != w for e in es2 for q in e}
        hit = lambda q: bool(touched(net, L, [q, q]))
        ends = {q for q, e in at.items() if len(e) != 2 or (net, q) in held or q in mix or hit(q)}
        # a branch may also start in the middle of a track
        mid = {q for q in ends for a, b in es if q not in (a, b) and seg_dist(q, a, b) < 0.01}
        used = set()
        for q0 in sorted(ends) + sorted(at):
            for i in at[q0]:
                if i in used:
                    continue
                pts, q, k = [q0], q0, i
                while True:
                    used.add(k)
                    q = es[k][1] if es[k][0] == q else es[k][0]
                    pts.append(q)
                    nx = [j for j in at[q] if j not in used]
                    if q in ends or not nx:
                        break
                    k = nx[0]
                chains.append([net, L, w, pts, {m for m in mid if any(seg_dist(m, a, b) < 0.01 for a, b in zip(pts, pts[1:]))}])
    live = {0: [], 2: []}
    for net, L, w, a, b in other:          # tracks that stay
        if L != 1:
            add(net, (L,), CLR, _capsule(a, b, w / 2))

    def relive():
        live[0], live[2] = [], []
        for net, L, w, pts, _ in chains:
            for a, b in zip(pts, pts[1:]):
                p = _capsule(a, b, w / 2)
                bb = p.BBox()
                live[L].append((net, CLR, p, [TOMM(v) for v in (bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom())]))
    relive()
    total = {}
    for _ in range(20):
        moved = False
        for c in chains:
            net, L, w, pts, mid = c
            n, best = len(pts), None
            x0, x1 = min(q[0] for q in pts) - 3.5, max(q[0] for q in pts) + 3.5
            y0, y1 = min(q[1] for q in pts) - 3.5, max(q[1] for q in pts) + 3.5
            near = [o for o in obst[L] + live[L] if (o[0] != net or not net) and o[3][0] < x1 and o[3][2] > x0 and o[3][1] < y1 and o[3][3] > y0]
            free = lambda q: (net, q) not in tips and key(q) not in {key(e) for d in chains if d is not c and d[0] == net and d[1] == L for e in (d[3][0], d[3][-1])}
            for i, j in sorted(((i, j) for i in range(n - 2) for j in range(i + 2, n)), key=lambda e: e[1] - e[0]):      # the smallest change first
                old = length(pts[i:j + 1])
                if any(seg_dist(m, a, b) < 0.01 for m in mid for a, b in zip(pts[i:j + 1], pts[i + 1:j + 1])):
                    continue
                if (i == 0 and not free(pts[0])) or (j == n - 1 and not free(pts[-1])):
                    continue
                room = None
                for new in direct(pts[i], pts[j]):
                    gain = old - length(new)
                    line = pts[max(i - 1, 0):i] + new + pts[j + 1:j + 2]
                    bends = sum(turn(*q) > 1 for q in zip(line, line[1:], line[2:]))
                    if gain < 0.1 or best and (gain < best[0] - 0.01 or gain < best[0] + 0.01 and (j - i > best[2] - best[1] or bends >= best[4])):
                        continue
                    if i and turn(pts[i - 1], *new[:2]) > 46 or j < n - 1 and turn(*new[-2:], pts[j + 1]) > 46:
                        continue
                    if not touched(net, L, pts[i:j + 1]) <= touched(net, L, new):
                        continue
                    if room is None:
                        lo, hi = 3, 60          # the room the old stretch keeps, in 0.05 mm steps
                        while lo < hi:
                            k = (lo + hi + 1) // 2
                            lo, hi = (k, hi) if clear(net, w, pts[i:j + 1], k / 20, near) else (lo, k - 1)
                        room = lo / 20
                    if clear(net, w, new, room, near):
                        best = gain, i, j, new, bends
            if best:
                g, i, j, new, _ = best
                print(f"straightened {net} {'F.Cu' if L == 0 else 'B.Cu'}: {pts[i:j + 1]} -> {new}, {g:.2f} mm shorter")
                q = pts[:i] + new + pts[j + 1:]
                c[3] = q[:1] + [b for a, b, e in zip(q, q[1:], q[2:]) if turn(a, b, e) > 1] + q[-1:]
                total[net] = total.get(net, 0) + g
                moved = True
                relive()
        if not moved:
            break
    print("nets straightened:", {k: round(v, 2) for k, v in sorted(total.items())})
    return other + [(net, L, w, a, b) for net, L, w, pts, _ in chains for a, b in zip(pts, pts[1:])]


def route():
    board = pcbnew.LoadBoard(str(PCB))
    assert not list(board.GetTracks()) and not list(board.Zones()), "route needs the unrouted board from build_hat_pcb.py"
    BUILD.mkdir(exist_ok=True)
    r = Route(board)
    hand_buck(r)
    tips = fanout(r)
    name = problem(r, tips)
    exe = BUILD / "pf_route"
    src = HAT / "tools" / "pf_route.cpp"
    if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["g++", "-O3", "-march=native", "-std=c++20", "-o", str(exe), str(src)], check=True)
    sys.stdout.flush()
    rc = subprocess.run([str(exe), str(BUILD / "pf.txt"), str(BUILD / "pf.out")]).returncode
    assert rc in (0, 3), f"pf_route exit {rc}"
    segs, vias = [], []
    for line in (BUILD / "pf.out").read_text().splitlines():
        t = line.split()
        if t[0] == "seg":
            segs.append((name[int(t[1])], int(t[2]), float(t[3]), (float(t[4]), float(t[5])), (float(t[6]), float(t[7]))))
        else:
            vias.append((name[int(t[1])], float(t[2]), float(t[3])))
    segs += r.keep_segs
    vias += r.keep_vias
    segs = straighten(r, segs, vias)
    strips = {}
    for net, L, w, a, b in segs:
        if L == 1:
            strips.setdefault(net, []).append(_capsule(a, b, w / 2))
        else:
            r.track(net, a, b, w, LAYER[L])
    for net, x, y in sorted(set(vias)):
        r.via(net, x, y)
    ends = {(n, round(x, 3), round(y, 3)) for n, L, w, a, b in segs if L == 0 for x, y in (a, b)} | \
           {(n, round(x, 3), round(y, 3)) for n, x, y in vias}
    unused = 0
    for net, a, b, w in r.power_stubs:
        if any(n == net and math.hypot(x - b[0], y - b[1]) < GRID for n, x, y in ends):
            r.track(net, a, b, w, L1)
        else:
            unused += 1
    print("supply and ESD pin stubs the router did not use:", unused)
    # the F.Cu fill stays off fine-pitch pads: their GND pins have their own stub, and a fill between two
    # pins is a pad-to-pad strap inside the mask window. The exposed pad joins the fill solidly.
    for fp in board.GetFootprints():
        if fine_pitch(fp):
            for p in fp.Pads():
                ep = p.GetNumber() == "101"
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL if ep else pcbnew.ZONE_CONNECTION_NONE)
    print("tracks", sum(1 for s in segs if s[1] != 1), "power strip segments", sum(1 for s in segs if s[1] == 1), "vias", len(set(vias)))

    # zones: In1 GND, In2 power strips over a GND fill, B.Cu and F.Cu GND fills
    gnd = r.nets["GND"]
    make_zone(board, IN1, gnd, pcbnew.SHAPE_POLY_SET(r.ol), 0, "GND_In1")
    ko = pcbnew.SHAPE_POLY_SET()
    for i, (net, parts) in enumerate(sorted(strips.items())):
        u = pcbnew.SHAPE_POLY_SET()
        for s in parts:
            u.BooleanAdd(s)
        u.Simplify()
        for k in range(u.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET()
            one.AddOutline(u.COutline(k))
            for h in range(u.HoleCount(k)):
                one.AddHole(u.CHole(k, h))
            grown = pcbnew.SHAPE_POLY_SET(one)
            grown.Inflate(MM(0.15), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.01))
            ko.BooleanAdd(grown)
            make_zone(board, IN2, r.nets[net], one, 10 + i, f"{net}_In2_{k}")
    make_zone(board, IN2, gnd, pcbnew.SHAPE_POLY_SET(r.ol), 0, "GND_In2")
    make_zone(board, L4, gnd, pcbnew.SHAPE_POLY_SET(r.ol), 0, "GND_B")
    make_zone(board, L1, gnd, pcbnew.SHAPE_POLY_SET(r.ol), 0, "GND_F")
    # DRC enforces review note 3 from here on: no B.Cu track over a power strip or its gap
    ko.Simplify()
    for i in range(ko.OutlineCount()):
        part = pcbnew.SHAPE_POLY_SET()
        part.AddOutline(ko.COutline(i))
        for h in range(ko.HoleCount(i)):
            part.AddHole(ko.CHole(i, h))
        rule_area(board, L4, part, f"B_over_In2_split_{i}")
    x0, y0, x1, y1 = ep_box(r)
    under = pcbnew.SHAPE_POLY_SET()
    under.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        under.Append(MM(x), MM(y))
    rule_area(board, L4, under, "B_under_PowerPad")
    # J1/J4/J5 are hand-soldered through-hole: thermal relief on EVERY layer (In1 included), not just F.Cu,
    # so an iron can heat the pad: make_zone gives In1/In2/B a full
    # connection by default; override per pad. The supply pins J4.7-12 stay joined to their In2 strips: a strip is 1.2 mm
    # wide, narrower than the pad, so relief would cut it and send the rail through 0.25 mm spokes.
    handTH = 0
    for fp in board.GetFootprints():
        if fp.GetReference() in ("J1", "J4", "J5"):
            for pad in fp.Pads():
                if pad.GetDrillSize().x > 0 and pad.GetNetname() == "GND":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
                    handTH += 1
    print("hand-soldered GND through-hole pads set to thermal on all layers:", handTH)
    print("GND stitching vias:", len(stitch(r, segs, vias)))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)
    # A surface GND pad the fill reaches with a single spoke is already on the plane through its own via: leave it at
    # that. A through-hole pad is on the plane through its barrel: where its spokes end on a scrap of fill that touches
    # nothing else, the fill of that layer stays off the pad.
    rpt = BUILD / "starved.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", str(rpt), str(PCB)], check=True, capture_output=True)
    ids = {(i["uuid"], re.search(r"layer ([\w.]+)", v["description"])[1])
           for v in json.loads(rpt.read_text())["violations"] if v["type"] == "starved_thermal" for i in v["items"]}
    pads = {p.m_Uuid.AsString() for fp in board.GetFootprints() for p in fp.Pads()}
    hit = sorted(f"{u}@{layer}" for u, layer in ids if u in pads)
    if hit:
        # in a process of its own: a second LoadBoard here would fill without the .kicad_dru rules
        subprocess.run([sys.executable, __file__, "starved", *hit], check=True)


def starved():
    """Take the pads named on the command line off the fill and fill again."""
    board = pcbnew.LoadBoard(str(PCB))
    pads = {p.m_Uuid.AsString(): p for fp in board.GetFootprints() for p in fp.Pads()}
    for arg in sys.argv[2:]:
        u, layer = arg.split("@")
        p = pads[u]
        name = f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
        if p.GetDrillSize().x == 0:
            p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
            print("starved GND pad left to its own via:", name)
            continue
        assert p.GetNetname() == "GND", f"{name} {p.GetNetname()} starved on {layer}: a supply pin needs its fill"
        c, rad = p.GetPosition(), max(p.GetSize().x, p.GetSize().y) / 2 + MM(0.35)
        disc = pcbnew.SHAPE_POLY_SET()
        disc.NewOutline()
        for k in range(32):
            a = 2 * math.pi * k / 32
            disc.Append(int(c.x + rad * math.cos(a)), int(c.y + rad * math.sin(a)))
        rule_area(board, board.GetLayerID(layer), disc, f"no_fill_{name}_{layer}", fill_only=True)
        print(f"starved through-hole GND pad off the {layer} fill:", name)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)


def silk():
    import build_hat_pcb as bh
    board = pcbnew.LoadBoard(str(PCB))
    if bh.strip_silk(board):
        pcbnew.SaveBoard(str(PCB), board)
        sys.stdout.flush()
        os.execv(sys.executable, [sys.executable, *sys.argv])      # start clean on the stripped board
    bh.add_silk(board)
    bh.place_refs(board)
    pcbnew.SaveBoard(str(PCB), board)
    print("silk written")


if __name__ == "__main__":
    {"silk": silk, "route": route, "starved": starved}[sys.argv[1]]()
