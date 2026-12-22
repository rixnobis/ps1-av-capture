# Hat BOM, priced at 2 assembled boards

JLC live prices, read 2026-12-22. Fitted parts per board: $23.08. Extended part types: 16 (JLC charges a loading fee for each).

| Refs | Qty | Value | Footprint | Part | LCSC | Class | Stock | Unit $ | Per board $ | Purpose |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 C2 C3 C4 C5 C14 C16 C18 C19 C20 C21 C23 C24 C26 C27 C29 C30 C31 C32 C34 C35 C36 C37 C41 C42 C58 C59 C60 C61 C62 C71 C72 | 32 | 100n | C_0402_1005Metric | CL05B104KO5NNNC | C1525 | Basic | 28039600 | 0.0022 | 0.0704 | decoupling; video input coupling |
| C15 | 1 | 4.7n | C_0402_1005Metric | 0402B472K500NT | C1538 | Basic | 634460 | 0.0030 | 0.0030 | TVP7002 H-PLL filter |
| C22 C28 C33 C38 C39 C40 C52 C53 C54 C55 C56 C57 C63 C70 | 14 | 10u | C_0603_1608Metric | CL10A106KP8NNNC | C19702 | Basic | 8205660 | 0.0150 | 0.2100 | bulk |
| C25 C45 C46 C47 C48 C49 C50 C51 | 8 | 1u | C_0402_1005Metric | CL05A105KA5NQNC | C52923 | Basic | 11020070 | 0.0044 | 0.0352 | LDO input and output |
| C43 C44 | 2 | 22u | C_0805_2012Metric | CL21A226MAQNNNE | C45783 | Basic | 4178638 | 0.0513 | 0.1026 | buck output |
| C6 C7 C8 | 3 | 1n | C_0402_1005Metric | 0402B102K500NT | C1523 | Basic | 3151712 | 0.0017 | 0.0051 | sync-on-green coupling |
| C64 C65 | 2 | 33p | C_0402_1005Metric | 0402CG330J500NT | C1562 | Basic | 2333665 | 0.0016 | 0.0032 | 12 MHz crystal load |
| C66 C68 | 2 | 2.2u | C_0603_1608Metric | CL10A225KO8NNNC | C23630 | Basic | 2276725 | 0.0081 | 0.0162 | audio input coupling |
| C67 C69 | 2 | 330p | C_0402_1005Metric | CL05C331JB5NNNC | C13533 | Preferred | 236564 | 0.0173 | 0.0346 | audio input low-pass |
| C9 C10 C11 C12 C13 C17 | 6 | 10n | C_0402_1005Metric | CL05B103KB5NNNC | C15195 | Basic | 4481767 | 0.0036 | 0.0216 | unused analog inputs, oscillator bypass |
| D1 D2 | 2 | TPD4E05U06DQAR | USON-10_2.5x1.0mm_P0.5mm | TPD4E05U06DQAR | C138714 | Extended | 50420 | 0.0989 | 0.1978 | ESD on the video and audio inputs |
| D3 | 1 | GREEN | LED_0603_1608Metric | 19-217/GHC-YR1S2/6T | C2986059 | Extended | 1311914 | 0.0168 | 0.0168 | power LED |
| D4 | 1 | USBLC6-2SC6 | SOT-23-6 | USBLC6-2SC6 | C7519 | Extended | 37723 | 0.1614 | 0.1614 | ESD on the audio USB port |
| FB1 FB2 FB3 | 3 | 600R | L_0603_1608Metric | PBY160808T-601Y-N | C108301 | Extended | 562183 | 0.0111 | 0.0333 | supply beads: AVDD, PLL, oscillator |
| J1 | 1 | AV_PIGTAIL | JST_PHD_B14B-PHDSS_2x07_P2.00mm_Vertical | B14B-PHDSS(LF)(SN) | C471471 | Extended | 21640 | 0.4561 |  | AV input header, hand-soldered (not fitted by JLC) |
| J3 | 1 | USB_C_AUDIO | USB_C_Receptacle_HRO_TYPE-C-31-M-12 | TYPE-C-31-M-12 | C165948 | Extended | 204402 | 0.1860 | 0.1860 | audio USB-C port |
| J4 | 1 | MAKERGO_U12 | Socket_3x19_P2.54_MakerGo |  |  | - |  |  |  | 3x19 socket to the dev board |
| J5 | 1 | MAKERGO_U13 | Socket_3x19_P2.54_MakerGo |  |  | - |  |  |  | 3x19 socket to the dev board |
| L1 | 1 | 2.2u | L_Sunlord_SWPA4030S | SWPA4030S2R2MT | C36409 | Extended | 11508 | 0.0580 | 0.0580 | buck inductor |
| R1 R2 R3 R4 R5 | 5 | 75 | R_0402_1005Metric | 0402WGF750JTCE | C25133 | Preferred | 932222 | 0.0010 | 0.0050 | video input termination |
| R11 R18 R19 | 3 | 22 | R_0402_1005Metric | 0402WGF220JTCE | C25092 | Basic | 7010710 | 0.0010 | 0.0030 | series: DATACLK, audio USB D+/D- |
| R12 | 1 | 100k | R_0402_1005Metric | 0402WGF1003TCE | C25741 | Basic | 11575765 | 0.0009 | 0.0009 | buck enable |
| R13 | 1 | 22.6k 1% | R_0402_1005Metric | 0402WGF2262TCE | C26960 | Extended | 48993 | 0.0007 | 0.0007 | buck feedback |
| R14 R24 R25 R26 | 4 | 10k | R_0402_1005Metric | 0402WGF1002TCE | C25744 | Basic | 34761663 | 0.0009 | 0.0036 | buck feedback, audio divider, gate pull-up |
| R15 R30 R31 | 3 | 1k | R_0402_1005Metric | 0402WGF1001TCE | C11702 | Basic | 20879123 | 0.0010 | 0.0030 | LED, bus pull-ups |
| R16 R17 | 2 | 5.1k | R_0402_1005Metric | 0402WGF5101TCE | C25905 | Basic | 8951199 | 0.0008 | 0.0016 | USB-C CC pull-downs |
| R21 R22 R23 | 3 | 1M | R_0402_1005Metric | 0402WGF1004TCE | C26083 | Basic | 3162708 | 0.0009 | 0.0027 | crystal bias, codec SEL1 |
| R27 R29 | 2 | 0 | R_0402_1005Metric | 0402WGF0000TCE | C17168 | Basic | 13662177 | 0.0010 | 0.0020 | option links |
| R28 | 1 | 0 | R_0402_1005Metric | 0402WGF0000TCE | C17168 | Basic | 13662177 | 0.0010 |  | option links (not fitted by JLC) |
| R6 R20 | 2 | 1.5k | R_0402_1005Metric | 0402WGF1501TCE | C25867 | Basic | 1473819 | 0.0018 | 0.0036 | H-PLL filter; USB D+ pull-up |
| R7 R8 R9 R10 | 4 | 2.2k | R_0402_1005Metric | 0402WGF2201TCE | C25879 | Basic | 2990302 | 0.0010 | 0.0040 | I2C pull-ups, reset and PWDN pull-downs |
| RN1 RN2 RN3 RN4 RN5 | 5 | 22 x4 | R_Array_Convex_4x0402 | 4D02WGJ0220TCE | C25499 | Extended | 440301 | 0.0046 | 0.0230 | series termination on the TVP7002 data and sync outputs |
| U1 | 1 | TVP7002PZP | HTQFP-100_L14.0-W14.0-P0.50-LS16.0-BL-EP6.2 | TVP7002PZP | C3824085 | Extended | 0 | 8.9249 | 8.9249 | RGB/YPbPr video digitiser |
| U2 | 1 | TPS563201DDCR | SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR | TPS563201DDCR | C116592 | Extended | 101957 | 0.0632 | 0.0632 | buck, 5 V to 2.5 V pre-regulator |
| U3 U4 | 2 | TLV75519PDBVR | SOT-23-5 | TLV75519PDBVR | C2865381 | Extended | 0 | 0.5895 | 1.1790 | 1.9 V LDOs: TVP7002 analog, digital core |
| U5 | 1 | TLV75733PDBVR | SOT-23-5 | TLV75733PDBVR | C485517 | Extended | 52212 | 0.2031 | 0.2031 | 3.3 V LDO for TVP7002 A33VDD only |
| U6 | 1 | TLV75533PDBVR | SOT-23-5 | TLV75533PDBVR | C404027 | Extended | 13497 | 0.1212 | 0.1212 | 3.3 V LDO for the audio codec |
| U7 | 1 | PCM2903CDBR | SSOP-28_5.3x10.2mm_P0.65mm | PCM2903CDBR | C2861593 | Extended | 151 | 10.6786 | 10.6786 | USB audio codec, line in to USB |
| U8 | 1 | 74LVC1G08GV | SOT-23-5 | 74LVC1G08GV | C19829591 | Extended | 14685 | 0.0567 | 0.0567 | bus enable gate, UHSIF CS#/WR# |
| X1 | 1 | 27MHz | Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm | OT322527MJBA4SL | C725995 | Extended | 6669 | 0.5488 | 0.5488 | TVP7002 mode-detect reference |
| Y1 | 1 | 12MHz | Crystal_SMD_3225-4Pin_3.2x2.5mm | X322512MSB4SI | C9002 | Basic | 387938 | 0.0935 | 0.0935 | PCM2903C crystal |
