# PS1 AV capture hat

One-channel PS1 capture hat for the Maker go CH32H417QEU6 dev board. Schematic: `gen_hat_sch.py`
(`tools/`); placement: `tools/build_hat_pcb.py`; routing: `tools/route_hat.py` and `tools/pf_route.cpp`.
`./build.sh` runs everything (ERC, netlist checks, placement, routing, DRC, plane and geometry checks,
renders in `renders/`) in about ten minutes. The same input gives the same board. `./fab.sh` writes the
fab files, `tools/bom.py` the priced BOM in `docs/`, and `tools/check_cpl.py` compares part rotations with JLC's. Nothing in the board file is edited by hand.

## AV pigtail (J1)
Pins 1, 3, 5 ... 13: blue, red, green, composite, S-Video Y, audio right, audio left. The even pins are the
grounds beside them. This is not the order of the FX3 board's J1.

## Bus order
UHSIF D0-D7 carry chroma and D8-D15 luma, so 16-bit words land in memory as UYVY.

## Mechanics
- The hat plugs onto the dev board through two 3x19 2.54 mm female sockets (J4 = board U12, J5 = board
  U13). The dev board's male header pins point DOWN from its underside, so the hat mounts UNDERNEATH the
  dev board, sockets facing up. The gap between the two boards is not measured yet; everything on the top
  face is designed for 8.5 mm. The pin map is checked against the board drawing.
- The outline keeps 1 mm clear of the dev board's tall parts (barrel jack, screw terminal, RJ45,
  USB-A). The headers run to x = -37.5 (DXF) but the RJ45 starts at -43.1, so the outline is
  notched between two ears; the ears carry the two right-hand mounting holes.
- All four M3 holes of the dev board fall inside the hat outline (H1-H4 match them, 3.2 mm).
  Use standoffs of the socket-stack height; the sockets are not the only support.
- J1 (the AV pigtail header) is on the underside and the cable plugs in from below. The unused
  UHSIF flags RDNE, WRNF and AF# can be probed there, on the J4 solder joints 18, 20 and 24. The power LED is at the left edge, so it shows from the side.
- The underside silkscreen carries the board name and the J1 signal names; the top one says which socket is
  which.

## Audio
A PCM1860 digitises the line audio and sends it to the CH32H417 over I2S, so sound leaves on the same USB 3
cable as the picture. The PCM1860 is the I2S master at 48 kHz, from its own 24.576 MHz oscillator. The MCU
receives on SAI block B: data PF6, bit clock PF8, word clock PF9 (all AF6). The word clock also goes to PA7
(TIM10_CH2), so firmware can time it against VSYNC on PA1 (TIM9_CH2) and measure the drift between sound
and picture. SAI receive beside the video port has been run on a CH32H417, with the I2S signals made inside the chip.

