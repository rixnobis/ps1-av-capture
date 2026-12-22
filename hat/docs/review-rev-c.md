# Rev C review notes

Rev C drops all USB from the hat and brings the line audio in through a TI PCM1860 ADC over I2S, so sound
leaves on the same USB 3 cable as the video. The TVP7002 and the whole video path are rev B's, untouched.

## Audio ADC: why the PCM1860, and why 3.3 V suits the PS1

- The first plan was the PCM1808, whose analog supply (VCC) is 4.5-5.5 V. The dev board gives +5 V through
  a header after its own regulator, so holding 4.5 V under load was an open question. The PCM1860 runs its
  analog, digital and I/O rails all at 3.0-3.6 V (SLAS831D 7.3), so it drops straight onto the board's +3V3
  and the question goes away. AVDD is taken from the clean +3V3A analog LDO through a ferrite bead.
- Full-scale input is 2.1 Vrms single-ended (SLAS831D). The PS1's line audio on the multi-out is nominally
  around 2 Vpp (~0.7 Vrms), well inside 2.1 Vrms, so no attenuator or gain stage is needed: the signal is
  AC-coupled straight into VINL1/VINR1 at 0 dB (MD6:MD5:MD2 = 000). The pins self-bias to AVDD/2.
- Hardware-controlled master mode: MD1:MD0 = 01 (512 fs), MD4 low (I2S), MD3 low (FIR). SCKI is fed from a
  24.576 MHz oscillator; 512 x 48 kHz = 24.576 MHz, so the ADC clocks itself and masters BCK/LRCK to the MCU.

## Decoupling, against SLAS831D Figure 64 and Table 25

- AVDD (pin 8): 0.1 uF + 10 uF to AGND, fed through the bead. DVDD (13) and IOVDD (14): 0.1 uF + 10 uF each
  to DGND on +3V3. LDO (11, internal 1.8 V core reg): 0.1 uF + 10 uF to DGND. VREF (6): 1 uF to AGND. These
  match the datasheet's recommended set. AGND and DGND join the board's single ground plane at the part.

## Buck and oscillator proximity

- The TPS563201 buck (U2, inductor L1, switch node) sits about 11 mm from the PCM1860, on the far side of it
  from the analog inputs: VINL1/VINR1 are on the ADC's J1 side (west), the buck is east. The solid In1 ground
  plane runs between the switch-node copper (F.Cu) and everything else. The buck loop is hand-routed and tight
  (SW -> L -> out kept short), so moving it was judged not worth disturbing that loop; the distance plus the
  plane is the mitigation. The 24.576 MHz oscillator sits next to SCKI with a 22 R series source and its own
  bead-fed supply. If bench measurement later shows buck noise in the audio, the buck is the thing to move.

## Hand-soldered pads

- J1, J4 and J5 are through-hole and hand-soldered (128 socket/header pins a board). Every ground pad on them
  now has thermal-relief spokes on ALL copper layers, In1 included, not just F.Cu, so an iron can bring the
  pad up to temperature. Confirmed on the In1 gerber.
