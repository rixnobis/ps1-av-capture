#!/bin/bash
# Regenerate the hat schematic and run the checks; stops on the first failure.
# tools/check_netlist.py (FX3 net map) is not used: it hard-codes FX3 nets.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
python3 tools/gen_hat_sch.py
kicad-cli sch erc --format report --exit-code-violations -o build/erc.rpt ps1-av-hat.kicad_sch >/dev/null
grep 'ERC messages' build/erc.rpt
kicad-cli sch export netlist --format kicadxml -o build/netlist.xml ps1-av-hat.kicad_sch >/dev/null
python3 tools/check_hat_nets.py build/netlist.xml
python3 ../tools/check_footprints.py build/netlist.xml 2> >(grep -v "swig/python detected" >&2)
kicad-cli sch export pdf -o schematic.pdf ps1-av-hat.kicad_sch >/dev/null
python3 tools/build_hat_pcb.py 2> >(grep -v "swig/python detected" >&2)
mkdir -p renders
kicad-cli pcb export svg --layers "F.Cu,F.Silkscreen,F.Fab,F.Courtyard,Edge.Cuts" --exclude-drawing-sheet --page-size-mode 2 -o build/placement.svg ps1-av-hat.kicad_pcb >/dev/null
kicad-cli pcb export svg --layers "F.Cu,F.Silkscreen,F.Courtyard,Edge.Cuts" --exclude-drawing-sheet --page-size-mode 2 -o build/placement_cu_silk_courtyard.svg ps1-av-hat.kicad_pcb >/dev/null
if command -v rsvg-convert >/dev/null; then
  rsvg-convert -w 2400 -b white build/placement.svg -o renders/placement.png
  rsvg-convert -w 2400 -b white build/placement_cu_silk_courtyard.svg -o renders/placement_cu_silk_courtyard.png
fi
# ---- routing: one deterministic negotiated-congestion router (tools/pf_route.cpp), no Freerouting ----
# route_hat.py route lays the fixed copper (buck loop, fine-pitch fan-out), writes the router problem,
# builds and runs pf_route, reads the tracks/vias back, then draws the In1/In2/B.Cu/F.Cu zones and
# stitching. It is deterministic: the same schematic and placement give the same board, so the build
# gates on DRC (0/0/0) + check_geometry.py + the plane check, and there is no run-to-run variation.
python3 tools/route_hat.py route 2> >(grep -v "swig/python detected" >&2)
python3 tools/route_hat.py silk 2> >(grep -v "swig/python detected" >&2)     # board marking against the final copper
kicad-cli pcb drc --format report --severity-all --schematic-parity -o build/drc.rpt ps1-av-hat.kicad_pcb >/dev/null
grep -E "^\*\* Found" build/drc.rpt
kicad-cli pcb drc --format report --severity-error --schematic-parity --exit-code-violations \
  -o build/drc-errors.rpt ps1-av-hat.kicad_pcb >/dev/null || { echo "DRC errors or unconnected items: see build/drc.rpt"; DRC_FAIL=1; }
python3 ../tools/check_geometry.py ps1-av-hat.kicad_pcb > build/geometry.txt 2> >(grep -v "swig/python detected" >&2) || true
tail -1 build/geometry.txt
awk '/^(ACUTE|SHORT|NECKED|OVERLAP|DANGLING|ZERO-LEN)/ {c[$1]++} END {for (k in c) printf "  %-9s %d\n", k, c[k]}' build/geometry.txt | sort
if grep -qE '^(DANGLING|ZERO-LEN)' build/geometry.txt; then GEO_FAIL=1; fi
python3 tools/check_plane.py ps1-av-hat.kicad_pcb 2> >(grep -v "swig/python detected" >&2) || PLANE_FAIL=1
python3 tools/render_route.py 2> >(grep -v "swig/python detected" >&2)
python3 tools/check_review.py ps1-av-hat.kicad_pcb > build/review.txt 2> >(grep -v "swig/python detected" >&2) || echo "check_review.py failed: a report, not a gate"
grep -E '^\[' build/review.txt || true
python3 tools/check_tvp.py ps1-av-hat.kicad_pcb 2> >(grep -v "swig/python detected" >&2) > build/tvp.txt; cat build/tvp.txt
if [ -n "${DRC_FAIL:-}${GEO_FAIL:-}${PLANE_FAIL:-}" ]; then echo "hat build: routing gates FAILED"; exit 1; fi
echo "hat build ok"
