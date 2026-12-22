# PS1 AV capture hat

One-channel PS1 capture hat for the Maker go CH32H417QEU6 dev board. Schematic: `gen_hat_sch.py`
(`tools/`); placement: `tools/build_hat_pcb.py`; routing: `tools/route_hat.py` and `tools/pf_route.cpp`.
`./build.sh` runs everything (ERC, netlist checks, placement, routing, DRC, plane and geometry checks,
renders in `renders/`) in about ten minutes. The same input gives the same board. `./fab.sh` writes the
fab files, `tools/bom.py` the priced BOM in `docs/`. Nothing in the board file is edited by hand.

## AV pigtail (J1)
Pins 1, 3, 5 ... 13: audio left, audio right, S-Video Y, composite, green, red, blue. The even pins are the
grounds beside them. This is not the order of the FX3 board's J1.

## Bus order
UHSIF D0-D7 carry chroma and D8-D15 luma, so 16-bit words land in memory as UYVY.

## Mechanics
- The hat plugs on the dev board through two 3x19 2.54 mm headers (J4 = board U12, J5 = board U13)
  and sits 8-11 mm above it. Geometry comes from the board DXF (`tools/mg_dxf_geometry.json`,
  made by `tools/extract_mg_dxf.py`). J4 = U12 was confirmed on the dev board's silkscreen.
- The outline keeps 1 mm clear of the dev board's tall parts (barrel jack, screw terminal, RJ45,
  USB-A). The headers run to x = -37.5 (DXF) but the RJ45 starts at -43.1, so the outline is
  notched between two ears; the ears carry the two right-hand mounting holes.
- All four M3 holes of the dev board fall inside the hat outline (H1-H4 match them, 3.2 mm).
  Use standoffs of the header-stack height; the headers are not the only support.
- The dev board's tact switches and LEDs near its
  lower-left corner are covered by the hat.
