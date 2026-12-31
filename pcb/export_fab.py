#!/usr/bin/env python3
"""
Write the JLCPCB order files to pcb/fab/: phone-gerbers.zip, phone-bom.csv and
phone-cpl.csv (assembled parts only), and kit-parts.csv (the loose parts per bag).
For the MX variant: pcb/mx/fab/, with phone-mx- in front.
"""
import csv
import math
import pathlib
import shutil
import tempfile

import design
from board import PCB, kicad

OUT = PCB.parent / "fab"
LAYERS = "F.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
# JLC draws its own model of a part at the CPL position. Degrees to add, and the offset in mm
# (footprint coordinates) from KiCad's origin to JLC's. The first four come from rgb-badge
# (cad/export_fab.py), where they were checked in JLC's preview.
JLC_FIX = {
    "ESP32-S3-WROOM-1": (0, (0, 0.635)),
    "SOT-23": (180, (0, 0)),
    "SOT-23-5": (-90, (0, 0)),
    "SOT-23-6": (-90, (0, 0)),
}


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    smd = {p.ref: p for p in design.PARTS if "LCSC" in p.fields}
    with tempfile.TemporaryDirectory() as tmp:
        gerbers = pathlib.Path(tmp, "gerbers")
        gerbers.mkdir()
        kicad("pcb", "export", "gerbers", "--check-zones", "--subtract-soldermask", "-l", LAYERS, "-o", f"{gerbers}/", PCB)
        kicad("pcb", "export", "drill", "--format", "excellon", "-u", "mm", "--excellon-separate-th", "-o",
              f"{gerbers}/", PCB)
        shutil.make_archive(str(OUT / f"{design.NAME}-gerbers"), "zip", gerbers)
        pos = pathlib.Path(tmp, "pos.csv")
        kicad("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "-o", pos, PCB)
        with open(pos, newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["Ref"] in smd]
    assert {r["Ref"] for r in rows} == set(smd), "an assembled part has no position"
    assert all(r["Side"] == "top" for r in rows)

    with open(OUT / f"{design.NAME}-cpl.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in rows:
            turn, (dx, dy) = JLC_FIX.get(r["Package"], (0, (0, 0)))
            rot = float(r["Rot"])
            a, dy = math.radians(rot), -dy  # footprint y points down
            x = float(r["PosX"]) + dx * math.cos(a) - dy * math.sin(a)
            y = float(r["PosY"]) + dx * math.sin(a) + dy * math.cos(a)
            w.writerow([r["Ref"], f"{x:.4f}mm", f"{y:.4f}mm", "Top", f"{(rot + turn) % 360:g}"])

    def table(name, header, parts, key):
        groups = {}
        for p in parts:
            groups.setdefault(key(p), []).append(p.ref)
        with open(OUT / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            for k, refs in groups.items():
                w.writerow([*k[:1], ",".join(refs), *k[1:], *([len(refs)] if header[-1] == "Qty" else [])])

    table(f"{design.NAME}-bom.csv", ["Comment", "Designator", "Footprint", "LCSC Part #"], smd.values(),
          lambda p: (p.value, p.footprint, p.fields["LCSC"]))
    kit = [p for p in design.PARTS if "Step" in p.fields]
    kind = {"SW_PUSH_6mm": "tactile switch 6x6 mm THT",
            "SW_Hotswap_MX": "hot-swap socket CPG151101S11 + MX switch + 1u keycap"}
    table("kit-parts.csv", ["Part", "Designator", "Step", "Qty"], kit,
          lambda p: (kind.get(p.footprint, f"{p.value} {p.symbol}"), p.fields["Step"]))
    print(f"wrote {OUT}: {len(smd)} assembled parts, {len(kit)} kit parts")


if __name__ == "__main__":
    main()
