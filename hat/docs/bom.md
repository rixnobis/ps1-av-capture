# Hat BOM, priced at 2 assembled boards

JLC live prices, read 2026-12-24. Fitted parts per board: $13.92. Extended part types: 15 (JLC charges a loading fee for each).

| Refs | Qty | Value | Footprint | Part | LCSC | Class | Stock | Unit $ | Per board $ | Purpose |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 C2 C3 C4 C5 C14 C16 C18 C19 C20 C21 C23 C24 C26 C27 C29 C30 C31 C32 C34 C35 C36 C37 C41 C42 C52 C55 C57 C58 C65 C66 | 31 | 100n | C_0402_1005Metric | CL05B104KO5NNNC | C1525 | Basic | 25861356 | 0.0023 | 0.0713 | decoupling; video input coupling |
| C15 | 1 | 4.7n | C_0402_1005Metric | 0402B472K500NT | C1538 | Basic | 611165 | 0.0030 | 0.0030 | TVP7002 H-PLL filter |
| C22 C28 C33 C38 C39 C40 C51 C54 C56 C60 C62 C64 | 12 | 10u | C_0603_1608Metric | CL10A106KP8NNNC | C19702 | Basic | 7957039 | 0.0126 | 0.1512 | bulk; audio input coupling |
| C25 C45 C46 C47 C48 C49 C50 C53 | 8 | 1u | C_0402_1005Metric | CL05A105KA5NQNC | C52923 | Basic | 12108375 | 0.0040 | 0.0320 | LDO input and output |
| C43 C44 | 2 | 22u | C_0805_2012Metric | CL21A226MAQNNNE | C45783 | Basic | 3772705 | 0.0489 | 0.0978 | buck output |
| C59 | 1 | 33p | C_0402_1005Metric | 0402CG330J500NT | C1562 | Basic | 2253867 | 0.0016 | 0.0016 | I2S word clock delay |
| C6 C7 C8 | 3 | 1n | C_0402_1005Metric | 0402B102K500NT | C1523 | Basic | 4204356 | 0.0017 | 0.0051 | sync-on-green coupling |
| C9 C10 C11 C12 C13 C17 C61 C63 | 8 | 10n | C_0402_1005Metric | CL05B103KB5NNNC | C15195 | Basic | 4295749 | 0.0029 | 0.0232 | unused analog inputs, oscillator bypass, audio low-pass |
| D1 D2 | 2 | TPD4E05U06DQAR | USON-10_2.5x1.0mm_P0.5mm | TPD4E05U06DQAR | C138714 | Extended | 42053 | 0.0989 | 0.1978 | ESD on the video inputs |
| D3 D4 | 2 | PESD5V0U1BL | D_SOD-882 | PESD5V0U1BL,315 | C85389 | Extended | 683868 | 0.0167 | 0.0334 | ESD on the audio inputs, both polarities |
| D5 | 1 | GREEN | LED_0603_1608Metric | 19-217/GHC-YR1S2/6T | C2986059 | Extended | 1176472 | 0.0168 | 0.0168 | power LED |
| FB1 FB2 FB3 FB4 FB5 | 5 | 600R | L_0603_1608Metric | PBY160808T-601Y-N | C108301 | Extended | 559683 | 0.0111 | 0.0555 | supply beads: AVDD, PLL, ADC, oscillators |
| J1 | 1 | AV_PIGTAIL | JST_PHD_B14B-PHDSS_2x07_P2.00mm_Vertical | B14B-PHDSS(LF)(SN) | C471471 | Extended | 21634 | 0.4561 |  | AV input header, hand-soldered (not fitted by JLC) |
| J4 | 1 | MAKERGO_U12 | Socket_3x19_P2.54_MakerGo |  |  | - |  |  |  | 3x19 socket to the dev board |
| J5 | 1 | MAKERGO_U13 | Socket_3x19_P2.54_MakerGo |  |  | - |  |  |  | 3x19 socket to the dev board |
| L1 | 1 | 2.2u | L_Sunlord_SWPA4030S | SWPA4030S2R2MT | C36409 | Extended | 11090 | 0.0580 | 0.0580 | buck inductor |
| R1 R2 R3 R4 R5 | 5 | 75 | R_0402_1005Metric | 0402WGF750JTCE | C25133 | Preferred | 857109 | 0.0010 | 0.0050 | video input termination |
| R11 R17 R18 R19 | 4 | 22 | R_0402_1005Metric | 0402WGF220JTCE | C25092 | Basic | 6490786 | 0.0010 | 0.0040 | series: DATACLK, audio clock and I2S |
| R12 | 1 | 100k | R_0402_1005Metric | 0402WGF1003TCE | C25741 | Basic | 14951641 | 0.0009 | 0.0009 | buck enable |
| R13 | 1 | 22.6k 1% | R_0402_1005Metric | 0402WGF2262TCE | C26960 | Extended | 37729 | 0.0007 | 0.0007 | buck feedback |
| R14 R16 R23 | 3 | 10k | R_0402_1005Metric | 0402WGF1002TCE | C25744 | Basic | 37722664 | 0.0009 | 0.0027 | buck feedback, ADC INT and gate pull-ups |
| R15 R27 R28 | 3 | 1k | R_0402_1005Metric | 0402WGF1001TCE | C11702 | Basic | 20115128 | 0.0010 | 0.0030 | LED, bus pull-ups |
| R20 | 1 | 2k | R_0402_1005Metric | 0402WGF2001TCE | C4109 | Basic | 8085437 | 0.0019 | 0.0019 | I2S word clock delay |
| R21 R22 | 2 | 100 | R_0402_1005Metric | 0402WGF1000TCE | C25076 | Basic | 7912521 | 0.0011 | 0.0022 | audio low-pass |
| R24 R26 | 2 | 0 | R_0402_1005Metric | 0402WGF0000TCE | C17168 | Basic | 12894960 | 0.0010 | 0.0020 | option links |
| R25 | 1 | 0 | R_0402_1005Metric | 0402WGF0000TCE | C17168 | Basic | 12894960 | 0.0010 |  | option links (not fitted by JLC) |
| R6 | 1 | 1.5k | R_0402_1005Metric | 0402WGF1501TCE | C25867 | Basic | 1336094 | 0.0018 | 0.0018 | H-PLL filter |
| R7 R8 R9 R10 | 4 | 2.2k | R_0402_1005Metric | 0402WGF2201TCE | C25879 | Basic | 2817765 | 0.0010 | 0.0040 | I2C pull-ups, reset and PWDN pull-downs |
| RN1 RN2 RN3 RN4 RN5 | 5 | 22 x4 | R_Array_Convex_4x0402 | 4D02WGJ0220TCE | C25499 | Extended | 435779 | 0.0046 | 0.0230 | series termination on the TVP7002 data and sync outputs |
| U1 | 1 | TVP7002PZP | HTQFP-100_L14.0-W14.0-P0.50-LS16.0-BL-EP6.2 | TVP7002PZP | C3824085 | Extended | 0 | 8.9234 | 8.9234 | RGB/YPbPr video digitiser |
| U2 | 1 | TPS563201DDCR | SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR | TPS563201DDCR | C116592 | Extended | 119855 | 0.0632 | 0.0632 | buck, 5 V to 2.5 V pre-regulator |
| U3 U4 | 2 | TLV75519PDBVR | SOT-23-5 | TLV75519PDBVR | C2865381 | Extended | 12 | 0.5894 | 1.1788 | 1.9 V LDOs: TVP7002 analog, digital core |
| U5 | 1 | TLV75733PDBVR | SOT-23-5 | TLV75733PDBVR | C485517 | Extended | 46395 | 0.2031 | 0.2031 | 3.3 V analog LDO: TVP7002 A33VDD, audio ADC |
| U6 | 1 | PCM1860DBT | TSSOP-30_4.4x7.8mm_P0.5mm | PCM1860DBT | C1520799 | Extended | 178 | 1.6867 | 1.6867 | audio ADC, line in to I2S |
| U7 | 1 | 74LVC1G08GV | SOT-23-5 | 74LVC1G08GV | C19829591 | Extended | 14593 | 0.0567 | 0.0567 | bus enable gate, UHSIF CS#/WR# |
| X1 | 1 | 27MHz | Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm | OT322527MJBA4SL | C725995 | Extended | 6638 | 0.5487 | 0.5487 | TVP7002 mode-detect reference |
| X2 | 1 | 24.576MHz | Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm | OT2EL4C4JI-111OLP-24.576M | C5203547 | Extended | 8514 | 0.4624 | 0.4624 | audio ADC clock, 512 x 48 kHz |
