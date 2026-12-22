#!/usr/bin/env python3
"""Routing renders: route-top/bottom/in2 at 2400 px and 600x600 crops from a 4x (9600 px) export.

kicad-cli pcb export svg + rsvg-convert, as for the placement renders. Crop centres are KiCad mm.
"""
import subprocess
import sys
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HAT = Path(__file__).resolve().parent.parent
PCB = HAT / "ps1-av-hat.kicad_pcb"
OUT = HAT / "renders"
BUILD = HAT / "build"
VIEWS = {
    "route-top": "F.Cu,F.Silkscreen,Edge.Cuts",
    "route-bottom": "B.Cu,Edge.Cuts",
    "route-in2": "In2.Cu,Edge.Cuts",
    "route-in1": "In1.Cu,Edge.Cuts",
    "fcu-pour": "F.Cu,Edge.Cuts",
    "fpaste": "F.Paste,F.Fab,Edge.Cuts",
    "bsilk": "B.Silkscreen,Edge.Cuts",
}
# name -> (layers view, centre x mm, centre y mm)
CROPS = {
    "crop-tvp-north": ("route-top", 119.5, 95.5),
    "crop-tvp-west": ("route-top", 110.0, 104.0),
    "crop-tvp-south": ("route-top", 119.5, 115.0),
    "crop-tvp-east": ("route-top", 129.0, 104.0),
    "crop-video-lanes": ("route-top", 100.5, 99.5),
    "crop-buck": ("route-top", 121.0, 83.5),
    "crop-usb-audio": ("route-top", 100.5, 84.5),
    "crop-usb-keepout": ("fcu-pour", 100.5, 84.5),
    "crop-tvp-ep-paste": ("fpaste", 119.5, 105.0),
}


def export(layers, svg):
    subprocess.run(["kicad-cli", "pcb", "export", "svg", "--layers", layers, "--exclude-drawing-sheet",
                    "--page-size-mode", "2", "-o", str(svg), str(PCB)], check=True, capture_output=True)


def main():
    OUT.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    for name, layers in VIEWS.items():
        svg = BUILD / f"{name}.svg"
        export(layers, svg)
        subprocess.run(["rsvg-convert", "-w", "2400", "-b", "white", str(svg), "-o", str(OUT / f"{name}.png")], check=True)
    import re
    for view in sorted({v for v, _, _ in CROPS.values()}):
        svg, big = BUILD / f"{view}.svg", BUILD / f"{view}-4x.png"
        subprocess.run(["rsvg-convert", "-w", "9600", "-b", "white", str(svg), "-o", str(big)], check=True)
        im = Image.open(big)
        # page-size-mode 2: page = board bbox, mm units
        vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg.read_text()[:1500]).group(1).split()]
        k = im.width / vb[2]
        for name, (v, cx, cy) in CROPS.items():
            if v == view:
                x0, y0 = int((cx - X0) * k - 700), int((cy - Y0) * k - 700)
                im.crop((x0, y0, x0 + 1400, y0 + 1400)).convert("RGB").save(OUT / f"{name}.png", optimize=True)
        big.unlink()
    for side in ("top", "bottom"):
        subprocess.run(["kicad-cli", "pcb", "render", "--side", side, "-w", "2400", "-h", "1950", "--quality", "high",
                        "--background", "opaque", "-o", str(OUT / f"3d-{side}.png"), str(PCB)], check=True, capture_output=True)


X0, Y0 = 88.475, 69.970125          # board bbox corner (KiCad mm), from the Edge.Cuts outline

if __name__ == "__main__":
    sys.exit(main())
