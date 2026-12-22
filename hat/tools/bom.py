#!/usr/bin/env python3
"""Priced BOM: build/netlist.xml -> docs/bom.csv and docs/bom.md, live prices and stock from JLC's parts search.

usage: bom.py [boards]      (default 2 assembled boards; price tier picked at that quantity)
Human-driven: it reads the live catalogue, so build.sh does not call it.
"""
import collections
import csv
import json
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HAT = Path(__file__).resolve().parent.parent
URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
PURPOSE = {
    "TVP7002PZP": "RGB/YPbPr video digitiser", "PCM2903CDBR": "USB audio codec, line in to USB",
    "TPS563201DDCR": "buck, 5 V to 2.5 V pre-regulator", "TLV75519PDBVR": "1.9 V LDOs: TVP7002 analog, digital core",
    "TLV75733PDBVR": "3.3 V LDO for TVP7002 A33VDD only", "TLV75533PDBVR": "3.3 V LDO for the audio codec",
    "74LVC1G08GV": "bus enable gate, UHSIF CS#/WR#", "TPD4E05U06DQAR": "ESD on the video and audio inputs",
    "USBLC6-2SC6": "ESD on the audio USB port", "27MHz": "TVP7002 mode-detect reference", "12MHz": "PCM2903C crystal",
    "GREEN": "power LED", "USB_C_AUDIO": "audio USB-C port", "AV_PIGTAIL": "AV input header, hand-soldered",
    "2.2u/L_Sunlord_SWPA4030S": "buck inductor", "600R": "supply beads: AVDD, PLL, oscillator",
    "22 x4": "series termination on the TVP7002 data and sync outputs",
    "22": "series: DATACLK, audio USB D+/D-", "75": "video input termination", "1n": "sync-on-green coupling",
    "10n": "unused analog inputs, oscillator bypass", "4.7n": "TVP7002 H-PLL filter", "330p": "audio input low-pass",
    "33p": "12 MHz crystal load", "1.5k": "H-PLL filter; USB D+ pull-up", "2.2k": "I2C pull-ups, reset and PWDN pull-downs",
    "5.1k": "USB-C CC pull-downs", "10k": "buck feedback, audio divider, gate pull-up", "22.6k 1%": "buck feedback",
    "100k": "buck enable", "1M": "crystal bias, codec SEL1", "1k": "LED, bus pull-ups", "0": "option links",
    "100n": "decoupling; video input coupling", "1u": "LDO input and output", "10u": "bulk",
    "22u": "buck output", "2.2u/C_0603_1608Metric": "audio input coupling",
    "MAKERGO_U12": "3x19 socket to the dev board", "MAKERGO_U13": "3x19 socket to the dev board",
}


def look(code):
    body = json.dumps({"currentPage": 1, "pageSize": 20, "keyword": code, "searchSource": "search"}).encode()
    rq = urllib.request.Request(URL, body, {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    rows = (json.load(urllib.request.urlopen(rq, timeout=30)).get("data") or {}).get("componentPageInfo", {}).get("list") or []
    return next((c for c in rows if c.get("componentCode") == code), None)


def main():
    boards = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    g = collections.defaultdict(list)
    for c in ET.parse(HAT / "build" / "netlist.xml").getroot().find("components"):
        f = {x.get("name"): x.text for x in c.iter("field")}
        if c.get("ref")[0] == "H" or c.get("ref").startswith("TP"):
            continue
        dnp = any(p.get("name") == "dnp" for p in c.findall("property"))
        g[(f.get("LCSC"), c.findtext("value"), (c.findtext("footprint") or "").split(":")[-1], dnp)].append(c.get("ref"))
    rows, total, ext = [], 0.0, 0
    for (code, val, fp, dnp), refs in sorted(g.items(), key=lambda t: t[1][0]):
        why = PURPOSE.get(val) or PURPOSE.get(f"{val}/{fp}")
        assert why, f"no purpose for {val} {fp}"
        c = look(code) if code else None
        if code:
            time.sleep(1.0)
            assert c, f"{code} ({val}) not found at JLC"
        n = len(refs) * boards
        price = None
        if c:
            tiers = sorted(c.get("componentPrices") or [], key=lambda t: t["startNumber"])
            price = next((t["productPrice"] for t in reversed(tiers) if t["startNumber"] <= n), tiers[0]["productPrice"] if tiers else None)
        line = None if price is None or dnp else price * len(refs)
        total += line or 0
        lib = {"base": "Basic", "expand": "Extended"}.get(c.get("componentLibraryType"), "?") if c else "-"
        if c and c.get("preferredComponentFlag"):
            lib = "Preferred"
        ext += lib == "Extended" and not dnp
        rows.append([" ".join(refs), len(refs), val, fp, c.get("componentModelEn") if c else "", code or "", lib,
                     c.get("stockCount") if c else "", "" if price is None else f"{price:.4f}", "" if line is None else f"{line:.4f}",
                     why + (" (not fitted by JLC)" if dnp else "")])
    head = ["Refs", "Qty", "Value", "Footprint", "Part", "LCSC", "Class", "Stock", "Unit $", "Per board $", "Purpose"]
    docs = HAT / "docs"
    docs.mkdir(exist_ok=True)
    with open(docs / "bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)
    md = [f"# Hat BOM, priced at {boards} assembled boards", "", f"JLC live prices, read {time.strftime('%Y-%m-%d', time.gmtime())}. "
          f"Fitted parts per board: ${total:.2f}. Extended part types: {ext} (JLC charges a loading fee for each).", "",
          "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    md += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    (docs / "bom.md").write_text("\n".join(md) + "\n")
    print(f"{len(rows)} lines, ${total:.2f} per board, {ext} extended types; low stock:",
          [(r[2], r[7]) for r in rows if r[7] != "" and int(r[7]) < 50])


if __name__ == "__main__":
    main()
