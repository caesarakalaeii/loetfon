#!/usr/bin/env python3
"""
Build the board from the schematic: placement, silkscreen, routing with
Freerouting and GND pours. Re-running it replaces the whole board.

Coordinates are mm from the top-left corner, seen from the front. All parts
sit on the front; the back carries nothing but the kids' solder joints, or the
key sockets of the MX variant.

Run: build.sh (sets up KiCad and Freerouting)
"""
import json
import math
import pathlib
import re
import subprocess
import tempfile

import design
import pcbnew
from sexpr import find, first, parse

HERE = pathlib.Path(__file__).resolve().parent
PCB, SCH = (HERE / design.FOLDER / f"{design.NAME}.{ext}" for ext in ("kicad_pcb", "kicad_sch"))
LONGER = 46.0 if design.MX else 0.0  # MX keys need more room: everything below the keys moves down by this
W, H, CORNER = 62.0, 135.0 + LONGER, 4.0
F, B, SILK, BSILK = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.F_SilkS, pcbnew.B_SilkS
HOLES = [(4, 66), (58, 66), (4, 131 + LONGER), (58, 131 + LONGER)]  # M3
SPEAKER = (46.5, 16.0, 14.0)  # 28 mm speaker, glued on: centre, radius

# keys: the middle of each. MX keycaps are 18 mm wide and sit at the usual 19.05 mm pitch
KEY_X, KEY_Y, CALL_Y = (13.0, 31.0, 49.0), (81.5, 91.7, 101.9, 112.1), 71.0
KEY_ORIGIN, DIGIT = (-3.25, -2.25), (7.2, 0.0, 3.0)  # the footprint's origin, and the printed digit: x, y, height
if design.MX:
    KEY_X, KEY_Y, CALL_Y = (11.95, 31.0, 50.05), (98.05, 117.1, 136.15, 155.2), 79.0
    KEY_ORIGIN, DIGIT = (0.0, 0.0), (0.0, 4.6, 2.0)  # hidden under the switch later, there is no room beside the caps
KEYS = {f"SW{i + 1}": (KEY_X[i % 3], KEY_Y[i // 3]) for i in range(12)}
KEYS |= {"SW13": (KEY_X[0], CALL_Y), "SW14": (KEY_X[2], CALL_Y)}

# ref -> (x, y, rotation); KiCad's origins: pin 1 for THT parts, the middle for SMD
PLACE = {
    "U1": (15.0, 12.75, 0), "C2": (2.6, 8.9, 90), "C1": (2.6, 12.4, 90), "R1": (2.6, 16.0, 90), "C3": (2.6, 19.5, 270),
    "TP1": (28.0, 14.0, 0), "TP2": (28.0, 18.0, 0),
    # power, between module and display
    "D1": (6.0, 31.5, 180), "Q1": (12.5, 32.0, 0), "C4": (16.6, 32.0, 90), "U2": (21.0, 32.0, 0),
    "C5": (25.4, 32.0, 90),
    # amplifier next to the speaker wires
    "U3": (43.0, 33.6, 0), "C9": (47.6, 34.2, 90), "LS1": (57.0, 32.4, 270), "C8": (31.8, 31.6, 0),
    # display module: 27 x 28 mm, header on its top edge
    "J3": (27.19, 39.5, 90),
    "D2": (6.73, 46.0, 0), "R6": (8.0, 51.5, 270), "D3": (52.73, 46.0, 0), "R7": (54.0, 51.5, 270),
    # bottom edge: microphone, USB-C, battery wires, switch
    "MK1": (15.5, 129.0 + LONGER, 0), "C7": (18.8, 127.7 + LONGER, 90),
    "J1": (31.0, 131.2 + LONGER, 0), "U4": (31.0, 119.7 + LONGER, 90), "R4": (24.6, 125.0 + LONGER, 90),
    "R5": (37.2, 123.4 + LONGER, 90), "C6": (27.4, 119.4 + LONGER, 90), "R3": (22.8, 125.0 + LONGER, 90),
    "J2": (41.0, 126.4 + LONGER, 270), "SW15": (49.0, 128.6 + LONGER, 0),
}
# wired by hand on the front, Freerouting does not find these: (net, width, points, pins done with this)
PREROUTED = [
    ("+3V3", 0.5, [(6.25, 8.76), (3.9, 8.76), (2.99, 9.67), (1.2, 9.67), (1.2, 13.35), (2.6, 13.35)], "U1-2 C2-1 C1-1"),
    ("+3V3", 0.5, [(1.2, 13.35), (1.2, 16.78), (2.6, 16.78)], ""),
    ("VSYS", 0.5, [(19.86, 31.05), (18.5, 31.05), (18.5, 32.95), (19.86, 32.95)], "U2-1 U2-3"),
    ("VSYS", 0.5, [(16.6, 32.95), (18.5, 32.95)], ""),
    ("VSYS", 0.5, [(31.8, 31.6), (31.8, 29.6), (48.9, 29.6), (48.9, 34.98), (47.6, 34.98), (46.86, 34.24), (45.48, 34.24)],
     "U3-6 C9-1"),
    *((net, width, [(x, y + LONGER) for x, y in pts], pin) for net, width, pts, pin in (
        ("VBUS", 0.4, [(31.0, 118.56), (31.0, 117.3), (28.6, 117.3), (28.6, 120.18), (27.4, 120.18)], "U4-5"),
        ("USB_DN", 0.25, [(30.05, 118.56), (30.05, 120.84)], "U4-6"),
        ("USB_DP", 0.25, [(31.95, 118.56), (31.95, 120.84)], "U4-4"))),
]
# silkscreen: (text, x, y, height)
TEXT = [
    ("loetfon", 28.2, 25.4, 1.1), ("Lautsprecher", 46.5, 16.0, 1.6),
    ("+", 53.4, 32.6, 1.6), ("-", 53.6, 37.0, 1.6),
    ("DISPLAY", 31.0, 50.0, 2.0), ("STUFE 3", 31.0, 54.0, 1.6),
    ("GND VCC SCL SDA", 31.0, 43.0, 1.0),
    ("STUFE 1", 31.0, CALL_Y - 2, 1.8), ("STUFE 2", 31.0, CALL_Y + 5.2, 1.6),
    ("bereit", 8.0, 41.6, 1.2), ("klingelt", 54.0, 41.6, 1.2),
    ("330", 11.5, 56.5, 1.0), ("330", 50.5, 56.5, 1.0),
    ("ANRUF", 13.0, 65.6, 1.5), ("ENDE", 49.0, 65.6, 1.5),
    ("MIKRO", 10.6, 126.0 + LONGER, 1.2), ("AN", 45.6, 133.4 + LONGER, 1.3), ("AUS", 52.6, 133.4 + LONGER, 1.3),
    ("+", 43.8, 126.2 + LONGER, 1.6), ("-", 43.8, 131.4 + LONGER, 1.6), ("3xAA", 41.0, 122.8 + LONGER, 1.2),
    ("BOOT", 28.0, 11.9, 0.9),
]
BACK_TEXT = [("Hier wird gelötet", 31.0, 48.0, 2.2), ("ab 6 Jahren: Stufe 1", 31.0, 53.0, 1.6),
             ("Sockel hier, Tasten vorn" if design.MX else "je Taste reichen 2 Beine", 31.0, 57.0, 1.4),
             ("loetfon v1 MX" if design.MX else "loetfon v1", 31.0, 61.0, 1.2)]


def mm(v):
    return pcbnew.FromMM(float(v))


def vec(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def kicad(*args):
    r = subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)


def netlist():
    """[(ref, value, footprint, fields, path)], {(ref, pad): net} from the schematic."""
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp, "phone.net")
        kicad("sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH)
        tree = parse(out.read_text())
    comps, pads = [], {}
    for c in find(first(tree, "components"), "comp"):
        fields = {first(f, "name")[1]: f[2] for f in find(first(c, "fields") or [], "field") if len(f) > 2}
        path = first(first(c, "sheetpath"), "tstamps")[1] + first(c, "tstamps")[1]
        comps.append((first(c, "ref")[1], first(c, "value")[1], first(c, "footprint")[1], fields, path))
    for n in find(first(tree, "nets"), "net"):
        nodes = find(n, "node")
        name = first(n, "name")[1]
        assert len(nodes) > 1 or name.startswith("unconnected-"), f"net {name} has a single pin"
        for node in nodes:
            pads[(first(node, "ref")[1], first(node, "pin")[1])] = name
    return comps, pads


def footprints(board, comps, pads):
    nets = {}
    for name in sorted(set(pads.values())):
        nets[name] = pcbnew.NETINFO_ITEM(board, name)
        board.Add(nets[name])
    for ref, value, footprint, fields, path in comps:
        fp = pcbnew.FootprintLoad(str(HERE / "phone.pretty"), footprint.split(":")[1])
        fp.SetFPIDAsString(footprint)
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPath(pcbnew.KIID_PATH(path))
        fp.Reference().SetVisible(False)
        fp.SetAttributes(fp.GetAttributes() & ~pcbnew.FP_EXCLUDE_FROM_BOM)  # as in the schematic
        for k, v in fields.items():
            if k not in ("Footprint", "Datasheet", "Description"):
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pads:
                pad.SetNet(nets[pads[(ref, pad.GetNumber())]])
        board.Add(fp)
        x, y, rot = (KEYS[ref][0] + KEY_ORIGIN[0], KEYS[ref][1] + KEY_ORIGIN[1], 0) if ref in KEYS else PLACE[ref]
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
    for i, (x, y) in enumerate(HOLES, 1):
        fp = pcbnew.FootprintLoad(str(HERE / "phone.pretty"), "MountingHole_3.2mm_M3")
        fp.SetFPIDAsString("phone:MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i}")
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        fp.SetPosition(vec(x, y))
        board.Add(fp)
    return nets


def shape(board, kind, layer, width):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(kind)
    s.SetLayer(layer)
    s.SetWidth(mm(width))
    board.Add(s)
    return s


def outline(board):
    r, d = CORNER, CORNER * (1 - math.sqrt(0.5))
    for x1, y1, x2, y2 in ((r, 0, W - r, 0), (W, r, W, H - r), (W - r, H, r, H), (0, H - r, 0, r)):
        s = shape(board, pcbnew.SHAPE_T_SEGMENT, pcbnew.Edge_Cuts, 0.1)
        s.SetStart(vec(x1, y1))
        s.SetEnd(vec(x2, y2))
    for a, m, b in (((0, r), (d, d), (r, 0)), ((W - r, 0), (W - d, d), (W, r)),
                    ((W, H - r), (W - d, H - d), (W - r, H)), ((r, H), (d, H - d), (0, H - r))):
        shape(board, pcbnew.SHAPE_T_ARC, pcbnew.Edge_Cuts, 0.1).SetArcGeometry(vec(*a), vec(*m), vec(*b))


def text(board, s, x, y, size, layer=SILK):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetPosition(vec(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(max(0.15, size * 0.16)))
    t.SetMirrored(layer == BSILK)
    board.Add(t)


def silkscreen(board):
    for s, x, y, size in TEXT:
        text(board, s, x, y, size)
    for s, x, y, size in BACK_TEXT:
        text(board, s, x, y, size, BSILK)
    for i, k in enumerate("123456789*0#"):
        x, y = KEYS[f"SW{i + 1}"]
        text(board, k, x + DIGIT[0], y + DIGIT[1], DIGIT[2])
    x, y, r = SPEAKER
    c = shape(board, pcbnew.SHAPE_T_CIRCLE, SILK, 0.2)
    c.SetCenter(vec(x, y))
    c.SetEnd(vec(x + r, y))
    box = shape(board, pcbnew.SHAPE_T_RECT, SILK, 0.15)  # display module
    box.SetStart(vec(17.4, 37.4))
    box.SetEnd(vec(44.6, 64.0))


def polygon(zone, pts):
    o = zone.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(mm(x), mm(y))


def pour(board, net):
    """GND on both sides. Thermal reliefs on THT pads, or the kids' irons could not heat the ground joints."""
    for layer in (F, B):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(net)
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(mm(0.5))
        z.SetThermalReliefSpokeWidth(mm(0.5))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        polygon(z, [(0, 0), (W, 0), (W, H), (0, H)])
        board.Add(z)


def preroute(board, nets):
    for net, width, pts, _ in PREROUTED:
        for a, b in zip(pts, pts[1:]):
            track(board, nets[net], width, vec(*a), vec(*b))
    add_via(board, vec(31.0, 119.75 + LONGER), nets["GND"])  # under U4, for its pin 2
    track(board, nets["GND"], 0.3, vec(31.0, 119.75 + LONGER), vec(31.0, 120.84 + LONGER))
    anchor(board, nets["GND"])


def free(board, a, b, radius, net=None):
    """Whether a round-ended bar from a to b fits on both sides, clear of everything that is not on `net`."""
    items = [*board.GetTracks(), *(p for fp in board.GetFootprints() for p in fp.Pads())]
    bar = pcbnew.SHAPE_SEGMENT(a, b, 2 * mm(radius))
    return not any(i.GetEffectiveShape(layer).Collide(bar, mm(0.25)) for i in items if i.GetNetname() != net
                   for layer in (F, B) if i.IsOnLayer(layer))


def add_via(board, at, net):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(at)
    v.SetWidth(mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(net)
    board.Add(v)


def anchor(board, net):
    """A via next to every SMD ground pad on the front. GND is left to the pours, Freerouting never sees it."""
    for fp in board.GetFootprints():
        for pad in [p for p in fp.Pads() if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                    and p.IsOnLayer(F)]:
            c, box = pad.GetPosition(), pad.GetBoundingBox()
            rx, ry = pcbnew.ToMM(box.GetWidth()) / 2, pcbnew.ToMM(box.GetHeight()) / 2
            for d in (0.55, 0.8, 1.1, 1.5):
                spots = [pcbnew.VECTOR2I(c.x + mm(x), c.y + mm(y)) for x, y in
                         ((rx + d, 0), (-rx - d, 0), (0, ry + d), (0, -ry - d))]
                at = next((q for q in spots if mm(0.8) < q.x < mm(W - 0.8) and mm(7) < q.y < mm(H - 0.8)
                           and free(board, q, q, 0.3) and free(board, c, q, 0.15, "GND")), None)
                if at:
                    add_via(board, at, net)
                    track(board, net, 0.3, c, at)
                    break
            else:
                print(f"no room for a ground via at {fp.GetReference()} pad {pad.GetNumber()}")


def track(board, net, width, a, b):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(a)
    t.SetEnd(b)
    t.SetWidth(mm(width))
    t.SetLayer(F)
    t.SetNet(net)
    board.Add(t)


def stitch(board, net, pitch=2.5):
    """GND vias wherever the pours of both sides overlap, so no part of a pour hangs on a single pad."""
    zones = [z for z in board.Zones() if not z.GetIsRuleArea()]
    for i in range(1, int(W / pitch)):
        for j in range(1, int(H / pitch)):
            at = vec(i * pitch, j * pitch)
            around = [pcbnew.VECTOR2I(at.x + mm(0.35 * dx), at.y + mm(0.35 * dy)) for dx in (-1, 1) for dy in (-1, 1)]
            if all(z.GetFilledPolysList(z.GetLayer()).Contains(q) for z in zones for q in around) and free(
                    board, at, at, 0.3):
                add_via(board, at, net)


def keepout(layer, a, b, radius):
    """DSN polygon around the bar from a to b (um, y up)."""
    (ax, ay), (bx, by) = ((pcbnew.ToMM(p.x) * 1000, -pcbnew.ToMM(p.y) * 1000) for p in (a, b))
    r, t = radius * 1000, math.atan2(by - ay, bx - ax)
    pts = [(cx + r * math.cos(t + k * math.pi / 4), cy + r * math.sin(t + k * math.pi / 4))
           for cx, cy, ks in ((bx, by, (-2, -1, 0, 1, 2)), (ax, ay, (2, 3, 4, 5, 6))) for k in ks]
    coords = " ".join(f"{x:.0f} {y:.0f}" for x, y in pts + pts[:1])
    return f'    (keepout "" (polygon {layer} 0 {coords}))\n'


def trim(board, net, a, b, radius):
    """Move a towards b until it is clear of its own pad: Freerouting has to reach the middle of a pad."""
    pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetname() == net and p.HitTest(a)]
    length = (b - a).EuclideanNorm()
    for d in range(0, int(length), mm(0.1)):
        q = pcbnew.VECTOR2I(int(a.x + (b.x - a.x) * d / length), int(a.y + (b.y - a.y) * d / length))
        if not any(p.GetEffectiveShape(F).Collide(q, mm(radius)) for p in pads):
            return q
    return None


def autoroute(board, dsn, ses):
    """Freerouting (2.2.4) recurses endlessly over existing wires, so it gets the finished copper as keepouts.
    KiCad drops all tracks on import, so that copper goes back in afterwards."""
    assert pcbnew.ExportSpecctraDSN(board, str(dsn))
    rim = [vec(0, 0), vec(W, 0), vec(W, H), vec(0, H)]
    done, areas = [], "".join(keepout(layer, a, b, 0.4) for a, b in zip(rim, rim[1:] + rim[:1]) for layer in ("F.Cu", "B.Cu"))
    for t in board.GetTracks():
        is_via = t.GetClass() == "PCB_VIA"
        a, b, net = pcbnew.VECTOR2I(t.GetStart()), pcbnew.VECTOR2I(t.GetEnd()), t.GetNetname()
        width = 0.6 if is_via else pcbnew.ToMM(t.GetWidth())
        done.append((is_via, net, width, a, b))
        if not is_via and net != "GND":
            a, b = trim(board, net, a, b, width / 2), trim(board, net, b, a, width / 2)
            if a is None or b is None:
                continue
        areas += "".join(keepout(layer, a, b, width / 2) for layer in (("F.Cu", "B.Cu") if is_via else ("F.Cu",)))
    text = dsn.read_text()
    text, n = re.subn(r"\(net GND\s+\(pins [^)]*\)", "(net GND", text)  # the pours connect it
    assert n == 1
    for pin in " ".join(p[3] for p in PREROUTED).split():
        text, n = re.subn(rf"(\(pins [^)]*?)\b{pin}(?=[\s)])", r"\1", text)
        assert n == 1, pin
    text = re.sub(r"\(wiring\n.*?\n  \)", "(wiring\n  )", text, flags=re.S)
    text = text.replace("    (via ", areas + "    (via ", 1)
    dsn.write_text(text)
    subprocess.run(["freerouting", "--gui.enabled=false", "-de", dsn, "-do", ses, "-mp", "100"], check=True,
                   timeout=400, stdout=subprocess.DEVNULL)
    # Freerouting may write wires without points, and KiCad then rejects the whole file
    ses.write_text(re.sub(r"\(wire\s+\(path \S+ \d+\s*\)(\s*\(type \w+\))?\s*\)", "", ses.read_text()))
    assert pcbnew.ImportSpecctraSES(board, str(ses))
    for is_via, net, width, a, b in done:
        if is_via:
            add_via(board, a, board.FindNet(net))
        else:
            track(board, board.FindNet(net), width, a, b)


def route():
    board = pcbnew.LoadBoard(str(PCB))
    with tempfile.TemporaryDirectory() as tmp:
        autoroute(board, pathlib.Path(tmp, "phone.dsn"), pathlib.Path(tmp, "phone.ses"))
    pour(board, board.FindNet("GND"))
    board.Save(str(PCB))
    fill()
    board = pcbnew.LoadBoard(str(PCB))
    stitch(board, board.FindNet("GND"))
    board.Save(str(PCB))
    fill()


def fill():
    """kicad-cli fills zones like the GUI does."""
    with tempfile.TemporaryDirectory() as tmp:
        kicad("pcb", "drc", "--refill-zones", "--save-board", "-o", f"{tmp}/drc.rpt", PCB)


def build(comps, pads):
    board = pcbnew.NewBoard(str(PCB))
    board.SetCopperLayerCount(2)
    preroute(board, footprints(board, comps, pads))
    outline(board)
    silkscreen(board)
    board.Save(str(PCB))
    route()


def problems():
    """Open connections and DRC errors of the finished board."""
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp, "drc.json")
        kicad("pcb", "drc", "--severity-error", "--format", "json", "-o", out, PCB)
        report = json.loads(out.read_text())
    return len(report["unconnected_items"]) + len(report["violations"])


def main():
    comps, pads = netlist()
    assert {c[0] for c in comps} == {p.ref for p in design.PARTS if p.fp}
    for attempt in range(1, 9):  # Freerouting finds a different solution every time, and not always a complete one
        build(comps, pads)
        n = problems()
        print(f"attempt {attempt}: {n} problems", flush=True)
        if not n:
            print(f"wrote {PCB.name}: {len(comps)} parts, {W:g} x {H:g} mm")
            return
    raise SystemExit("no complete routing found")


if __name__ == "__main__":
    main()
