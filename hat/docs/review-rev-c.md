# Rev C review notes

Rev C drops all USB from the hat and brings the line audio in through a TI PCM1860 ADC over I2S, so sound
leaves on the same USB 3 cable as the video. The TVP7002 and the video routing are rev B's.

The gerbers and drill files are in `hat/fab/ps1-av-hat-gerbers.zip`. The renders are in `hat/renders/`, the schematic is
`hat/schematic.pdf` and the priced parts list is `hat/docs/bom.md`.

## Audio ADC: PCM1860

- The first candidate, the PCM1808, needs 4.5-5.5 V on VCC, and the dev board's 5 V header rail has not been
  measured under load. Every PCM1860 supply is 3.0-3.6 V (SLAS831D 7.3), so that question goes away. AVDD
  comes from the hat's own 3.3 V analog LDO (+3V3A) through a ferrite bead.
- Full-scale input is 2.1 Vrms single-ended, which is 5.9 Vpp (SLAS831D 7.5), from a 3.3 V supply. Rev B's
  codec reached full scale at 2.6 Vpp after its divider, so this input has 7 dB more room and no divider.
- The PS1's loudest sine is 1.13 Vrms on an SCPH-1001 and at most 1.20 Vrms on an SCPH-7001, read with a multimeter
  at the console's audio plug (315 Hz at 97 % of the SPU's range). At full range that is 1.23 Vrms, 4.6 dB under
  the input's limit, so no divider is needed at R21 and R22.
- ESD on the audio inputs is one bidirectional part per channel (PESD5V0U1BL, 5 V both ways), in front of the
  coupling capacitors. Rev B's TPD4E05U06 conducts one way at about -0.6 V. On the PCM1860's biased input it would
  have clipped anything above about 4.5 Vpp, short of the 5.9 Vpp range.
- Hardware-controlled master mode: MD1:MD0 = 01 (512 fs), MD4 low (I2S), MD3 low (FIR), MD6:MD5:MD2 = 000
  (VINL1/VINR1 at 0 dB). SCKI comes from a 24.576 MHz oscillator, 512 x 48 kHz.

## I2S word clock delay

The CH32H417's SAI block, receiving as a slave, only locks when the word clock changes after the bit clock has
fallen. Measured on a CH32H417 with the pins this hat uses (PF6, PF8, PF9): 10 ns after works, at the same time or
earlier gives a frame error on every frame and no data at all. The data line has no such limit. The PCM1860 changes
LRCK between 10 ns before and 20 ns after the falling edge (SLAS831D 7.12), so a direct connection is not safe.

R20 is therefore 2k with 33 pF to ground on the MCU side, about 90 ns with the two MCU pins on the net. With logic
thresholds anywhere from 30 to 70 % of 3.3 V, LRCK arrives 20 to 130 ns after the falling edge, inside the 163 ns
half period of BCK. The timestamp input PA7 sees the same constant delay.

The same test ran the receiver at 46 to 48 kHz stereo beside a 16-bit video intake at up to 131 MB/s, 10 seconds per
setting: every word in sequence, no overruns, and a control with one flipped bit per 60 words reported each of them.
A real PCM1860, and USB 3 transmitting at the same time, have not been tested.

## Decoupling and grounds, against SLAS831D Table 25, Figure 64 and section 12

Distances are pad centre to pin centre, all on the ADC's own layer.

| Pin | Datasheet | Fitted | Distance |
|---|---|---|---|
| AVDD (8) | 0.1 uF + 10 uF | C52 100n, C51 10u, behind bead FB4 | 2.1, 1.8 mm |
| DVDD (13), IOVDD (14) | 0.1 uF + 10 uF on DVDD | C57 100n, C56 10u, shared by both pins | 1.9, 2.9 mm |
| LDO (11) | 0.1 uF + 10 uF (pin table) | C55 100n, C54 10u | 1.9, 3.9 mm |
| VREF (6) | 1 uF (pin table), 2.2 uF (Figure 64) | C53 1u | 1.8 mm |

DVDD and IOVDD are neighbouring pins on the same rail and share one pair of capacitors. AGND and DGND go to
the one ground plane, as section 12.1.1 asks.

## Buck and oscillator proximity

The datasheet gives no distances. It asks for analog traces away from digital ones, digital return currents
away from AGND and the inputs, and one shared ground plane.

- The buck chip U2 is 6.0 mm from the ADC and its inductor L1 is 11.5 mm (courtyard to courtyard). Both are at
  the digital end of the ADC (pins 15 and 16).
- The switch node's nearest pad is 15 mm from the inputs in use (pins 3, 4), 14 mm from VREF and 13 mm from AVDD.
- The 24.576 MHz oscillator is 1.1 mm from the ADC, at its clock input (pin 15), also the digital end.
- The inputs, VREF and AVDD face J1, so the audio traces run away from the buck and the oscillator.

The buck stays where it is: moving it means re-routing the rev B power section. Its noise in the audio has not
been measured. If it shows up on the first board, the buck is the part to move.

## The video bus pauses between lines

The CH32H417's parallel port (UHSIF) loses words whenever it moves to the next buffer, because the vendor library makes
that move in an interrupt handler. Measured on a CH32H417 with a counter on the data pins: 11 words lost per buffer
at a 6.7 MHz pixel clock, 15 at 13.3 MHz, 27 at 33 MHz and 49 at 67 MHz.

With WR# high between lines, each line ends a buffer and the move happens in the pause. A pause of 0.9 us is too
short; from 1.8 us at 13.3 MHz and 2.5 us at 33 MHz no line lost a word (312989 and 712251 lines of 768 pixels,
20 s each).

The board already had the parts for it. U7 now takes HSOUT through R25 (0R), and R24, the 0R to
+3V3, is left out. The copper is the same. Firmware has to:
- keep CAP_EN_N (PA5) high while capturing, and turn on the pull-up on PA0 (VD_HS) before the TVP7002 drives it,
- set HSOUT active high and wider than 2.5 us, inside the blanking (TVP7002 registers 0Eh, 07h, 21h),
- put PB14 (CS#) in analog mode. CS# is tied to WR# here, and if the port sees it go high as well, it ends one empty
  buffer after another for the whole pause. In analog mode the port reads CS# as low; also measured.
- make the pause long enough for the worst delay from other interrupts plus the buffer change itself, which is what the
  1.8 and 2.5 us above cover, or give this interrupt the highest priority.

## Hand-soldered pads

J1, J4 and J5 are through-hole and soldered by hand, 128 pins a board. Every ground pad on them has thermal
spokes, three or four a layer, counted on the gerbers. The one exception is J4.15, which does not touch the ground
fill on the underside at all.

The supply pins J4 7 to 12 (+5V and +3V3) have no spokes. They sit on inner strips 1.2 mm wide, narrower than the
1.65 mm pad, so they solder like a pad on a wide track. Spokes there would cut the strip and put the whole rail through
0.25 mm of copper.

## Test points

Rev B's test points on RDNE, WRNF and AF# are gone. On the underside their vias cut a 13.8 mm2 hole in the In1
ground plane between the J4 pins. Probe those nets on J4's own solder joints: 18, 20 and 24.

## Carried over from rev B, still open

- Fit 0R on the empty R39 pads of the dev board before the hat is plugged in. It ties VIO18 to 3.3 V. Without it
  VIO18 powers up at 1.83 V (measured on our Maker go), and pins on that supply take at most VIO18 + 0.3 V
  (CH32H417 datasheet V1.5, table 3-1). The hat pulls four of them to 3.3 V from power-up: PF12 and PF13 (I2C, R9 and
  R10) and PB11 and PB12 (R28 and R27). Setting VIO18 in firmware comes too late for those. The video bus needs
  3.3 V there too; the audio pins are on another supply.
- The video bus is not length matched: the 16 data lines are 6.7 to 16.6 mm and VD_PCLK is 61.7 mm with two vias,
  because the pixel clock input (PF11) is on the other header.
- Placement rotations: `tools/check_cpl.py` compares every fitted part with JLC's own footprint, pin by pin. It found
  U3 and U4 a quarter turn off, now corrected in `fab.sh`. JLC's preview then shows pin 1 of the other ICs, both
  oscillators and the LED on the board's marks. Two parts are left. U1 matches JLC's footprint but has no preview
  while it is out of stock. JLC has no footprint or model for U6 (PCM1860): order with "Confirm Parts Placement"
  and check pin 1 at the triangle.
