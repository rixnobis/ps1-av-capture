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
- The hat plugs onto the dev board through two 3x19 2.54 mm female sockets (J4 = board U12, J5 = board
  U13). The dev board's male header pins point DOWN from its underside, so the hat mounts UNDERNEATH the
  dev board (hat face up, sockets on the hat's top side), about 8.5 mm below it. It does NOT sit above the
  board. The pad-to-pin map is verified correct for this (43/43, see docs/review-rev-b.md). OPEN, for the
  review: in this under-board stack J1 (AV in), J3 (USB-C) and D3 (LED) land in the ~8.5 mm inter-board
  gap and are not reachable where they sit now; relocating them is a rev-C decision, not settled here.
  Geometry comes from the board DXF (`tools/mg_dxf_geometry.json`, `tools/extract_mg_dxf.py`). J4 = U12
  confirmed on the dev board's underside silkscreen.
- The outline keeps 1 mm clear of the dev board's tall parts (barrel jack, screw terminal, RJ45,
  USB-A). The headers run to x = -37.5 (DXF) but the RJ45 starts at -43.1, so the outline is
  notched between two ears; the ears carry the two right-hand mounting holes.
- All four M3 holes of the dev board fall inside the hat outline (H1-H4 match them, 3.2 mm).
  Use standoffs of the socket-stack height; the sockets are not the only support.
- J1 (the AV pigtail header) is hand-fitted from the hat's UNDERSIDE, so it faces outward away from the
  dev board. Viewed from that side its two rows are left-right mirrored relative to the footprint; solder
  by pad number (unchanged), and the pin-1 mark and the AL/AR/Y/CV/G/R/B labels are on B.SilkS for it.
  The socket-side notes (sockets here, J4=U12, J5=U13) are on F.SilkS, the face that mates to the board.
