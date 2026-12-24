#!/usr/bin/env python3
"""Corrections applied to the LCSC land patterns in lib/av.pretty (easyeda2kicad output).

- TVP7002 HTQFP-100: the LCSC exposed pad is 5.445 mm and carries 9 unnumbered, irregularly
  placed vias. The OSSC, which builds this chip in production (marqs85/ossc_pcb,
  TQFP-100_thermal), uses a 6.2 x 6.2 mm pad with a 7 x 7 grid of 0.33 mm vias at 0.8 mm
  pitch. Same here: pad 101 is 6.2 mm and the vias are numbered 101 so they join GND.
- TVP7002 exposed pad, paste (copper review): one 6.2 mm paste window over 49 open
  via holes floats the chip and wicks solder down the barrels. The datasheet (SLES206C) carries
  no device land pattern, and TI's generic PowerPAD TQFP pattern (SLMA002H fig. 11) prints the
  thermal pad at 1:1. Here the pad is mask-defined copper with no paste of its own, the via grid
  is 5 x 5 at 1.2 mm (SLMA002H's example uses 25 vias of 0.33 mm), and paste goes on as 36
  windowpanes between the via rows: 0.2 mm webs, 0.1 mm in from the pad edge, each corner next
  to a via cut at 45 degrees so no paste comes closer than 0.35 mm to a via centre (0.2 mm from
  the 0.3 mm hole). Coverage 53.7 %. The vias are not plugged. They are open on the component
  side, inside the pad, and the bottom solder mask covers them. SLMA002H warns that covering the far
  side increases voiding; keeping the paste off the holes is what limits the wicking here. At the old 0.8 mm via pitch, panes kept off the holes reach about 40 %.
- FX3 BGA-121: LCSC pads are 0.40 mm. AN70707 recommends 11 mil (0.28 mm) for pad, mask
  and paste.
- USB3-B: the shell pads are numbered 10/11; the USB3_B symbol calls the shell SH.
- XL-1615RGBC-RF: the LCSC pattern numbers the pads 1 R, 2 A, 3 B, 4 G. The datasheet (p.8)
  says 1 R, 2 A, 3 G, 4 B, with 1 and 3 on the same row. The geometry is the same, so the two
  pads on the far side swap numbers here. They also get the datasheet's 0.45 x 0.65 mm
  pattern; LCSC's leaves 0.19 mm between R and the anode.
Each edit asserts its anchor, so a changed source file fails loudly. Already-applied edits are
reported and skipped.
"""
import re
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib" / "av.pretty"


def edit(path, fn):
    s = path.read_text()
    out = fn(s)
    if out == s:
        print(f"{path.name}: already applied")
    else:
        path.write_text(out)
        print(f"{path.name}: updated")


def tvp(s):
    if "(size 6.200 6.200)" in s:
        return s
    old_ep = "(pad 101 smd rect (at 0.00 0.00 0.00) (size 5.445 5.445) (layers F.Cu F.Paste F.Mask))"
    assert old_ep in s, "TVP EP anchor"
    vias = re.findall(r'\t\(pad "" thru_hole circle [^\n]*\n', s)
    assert len(vias) == 9, f"expected 9 unnumbered vias, found {len(vias)}"
    for v in vias:
        s = s.replace(v, "", 1)
    grid = "".join(
        f'\t(pad 101 thru_hole circle (at {x * 0.8:.2f} {y * 0.8:.2f}) (size 0.60 0.60) (drill 0.30)'
        f' (layers *.Cu))\n' for y in range(-3, 4) for x in range(-3, 4))
    return s.replace(old_ep, "(pad 101 smd rect (at 0.00 0.00 0.00) (size 6.200 6.200) "
                             "(layers F.Cu F.Paste F.Mask))\n" + grid.rstrip("\n"), 1)


EP_HALF, VIA_PITCH, VIA_N, WEB, INSET, KEEP_R = 3.1, 1.2, 5, 0.2, 0.1, 0.35


def ep_panes():
    """Paste windowpanes for the 6.2 mm EP: one per cell between the via rows, corners next to a via
    cut at 45 degrees on |dx| + |dy| = KEEP_R * sqrt(2)."""
    v = [(i - (VIA_N - 1) / 2) * VIA_PITCH for i in range(VIA_N)]
    lines = [-EP_HALF] + v + [EP_HALF]
    d = KEEP_R * 2 ** 0.5
    out = []
    for i in range(len(lines) - 1):
        for j in range(len(lines) - 1):
            x0 = lines[i] + (INSET if i == 0 else WEB / 2)
            x1 = lines[i + 1] - (INSET if i == len(lines) - 2 else WEB / 2)
            y0 = lines[j] + (INSET if j == 0 else WEB / 2)
            y1 = lines[j + 1] - (INSET if j == len(lines) - 2 else WEB / 2)
            pts = []
            # corners counter-clockwise; a corner touching a via line on both axes is chamfered
            for cx, cy, vx, vy in ((x0, y0, lines[i], lines[j]), (x1, y0, lines[i + 1], lines[j]),
                                   (x1, y1, lines[i + 1], lines[j + 1]), (x0, y1, lines[i], lines[j + 1])):
                if vx in v and vy in v:
                    sx, sy = (1 if cx > vx else -1), (1 if cy > vy else -1)
                    leg = d - abs(cx - vx) - abs(cy - vy)
                    a = (cx + sx * leg, cy)
                    b = (cx, cy + sy * leg)
                    # keep the polygon order: the point along x first when walking along y=y0/y1 edges
                    pts.extend([b, a] if (cx, cy) in ((x0, y0), (x1, y1)) else [a, b])
                else:
                    pts.append((cx, cy))
            out.append(pts)
    return out


def tvp_paste(s):
    if "windowpane" in s:
        return s
    old_ep = "(pad 101 smd rect (at 0.00 0.00 0.00) (size 6.200 6.200) (layers F.Cu F.Paste F.Mask))"
    assert old_ep in s, "TVP 6.2 mm EP anchor"
    old_vias = re.findall(r'\t\(pad 101 thru_hole circle [^\n]*\n', s)
    assert len(old_vias) == 49, f"expected 49 EP vias, found {len(old_vias)}"
    for o in old_vias:
        s = s.replace(o, "", 1)
    v = [(i - (VIA_N - 1) / 2) * VIA_PITCH for i in range(VIA_N)]
    vias = "".join(f'\t(pad 101 thru_hole circle (at {x:.2f} {y:.2f}) (size 0.60 0.60) (drill 0.30)'
                   f' (layers *.Cu))\n' for y in v for x in v)
    panes = ""
    for pts in ep_panes():
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        rel = " ".join(f"(xy {x - cx:.4f} {y - cy:.4f})" for x, y in pts)
        panes += (f'\t(pad "" smd custom (at {cx:.4f} {cy:.4f}) (size 0.10 0.10) (layers F.Paste)'
                  f' (options (clearance outline) (anchor circle))'
                  f' (primitives (gr_poly (pts {rel}) (width 0) (fill yes))))\n')
    new_ep = "(pad 101 smd rect (at 0.00 0.00 0.00) (size 6.200 6.200) (layers F.Cu F.Mask))"
    marker = ("\t(fp_text user windowpane (at 0 0) (layer Cmts.User) hide"
              " (effects (font (size 0.5 0.5) (thickness 0.08))))")
    return s.replace(old_ep, new_ep + "\n" + vias + panes + marker, 1)


def bga(s):
    n = s.count("(size 0.400 0.400)")
    if n == 0:
        assert s.count("(size 0.280 0.280)") == 121, "BGA neither original nor fixed"
        return s
    assert n == 121, f"expected 121 BGA pads at 0.40 mm, found {n}"
    return s.replace("(size 0.400 0.400)", "(size 0.280 0.280)")


def usb3b(s):
    if "(pad SH thru_hole" in s:
        return s
    for old in ("(pad 10 thru_hole circle (at -6.02 3.35 0.00)", "(pad 11 thru_hole circle (at 6.02 3.35 0.00)"):
        assert old in s, old
        s = s.replace(old, old.replace("(pad 10 ", "(pad SH ").replace("(pad 11 ", "(pad SH "), 1)
    return s


def rgb1615(s):
    if "(size 0.450 0.650)" in s:
        return s
    old = [
        "(pad 1 smd rect (at 0.75 0.42 180.00) (size 0.800 0.650)",
        "(pad 2 smd rect (at 0.75 -0.42 180.00) (size 0.800 0.650)",
        "(pad 3 smd rect (at -0.75 -0.42 180.00) (size 0.800 0.650)",
        "(pad 4 smd rect (at -0.75 0.42 180.00) (size 0.800 0.650)",
    ]
    new = [
        "(pad 1 smd rect (at 0.625 0.475 180.00) (size 0.450 0.650)",
        "(pad 2 smd rect (at 0.625 -0.475 180.00) (size 0.450 0.650)",
        "(pad 4 smd rect (at -0.625 -0.475 180.00) (size 0.450 0.650)",
        "(pad 3 smd rect (at -0.625 0.475 180.00) (size 0.450 0.650)",
    ]
    for o, n in zip(old, new):
        assert o in s, o
        s = s.replace(o, n, 1)
    return s


edit(LIB / "HTQFP-100_L14.0-W14.0-P0.50-LS16.0-BL-EP6.2.kicad_mod", tvp)
edit(LIB / "HTQFP-100_L14.0-W14.0-P0.50-LS16.0-BL-EP6.2.kicad_mod", tvp_paste)
edit(LIB / "BGA-121_L10.0-W10.0-R11-C11-P0.80-TL.kicad_mod", bga)
edit(LIB / "USB-B-TH_9P-L18.5-W12.0.kicad_mod", usb3b)
edit(LIB / "LED-ARRAY-SMD_4P-L1.6-W1.5-BR_XL-1615RGBC-RF.kicad_mod", rgb1615)
