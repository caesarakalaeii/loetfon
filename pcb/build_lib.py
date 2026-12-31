#!/usr/bin/env python3
"""
Build the project library (phone.kicad_sym, phone.pretty/) from the parts in
design.py, so the project opens without any global library setup. Only needed
after adding a part. Taken from rgb-badge (cad/pdb).

Needs KICAD_SYMBOLS and KICAD_FOOTPRINTS (see build.sh).
"""
import os
import pathlib

import design
from sexpr import Sym, dump, find, first, parse

HERE = pathlib.Path(__file__).resolve().parent
SYM_DIRS = [pathlib.Path(os.environ["KICAD_SYMBOLS"], "share/kicad/symbols")]
FP_DIRS = [pathlib.Path(os.environ["KICAD_FOOTPRINTS"], "share/kicad/footprints")]


def pin(num, name, kind, x, y, angle, length=2.54):
    return ["pin", Sym(kind), Sym("line"), ["at", x, y, angle], ["length", length],
            ["name", name, ["effects", ["font", ["size", 1.27, 1.27]]]],
            ["number", num, ["effects", ["font", ["size", 1.27, 1.27]]]]]


def ic(name, ref, left, right, footprint, datasheet, description):
    """Box symbol: left/right are [(number, name, kind)], top to bottom; None leaves a gap."""
    rows = max(len(left), len(right))
    half = (rows - 1) * 2.54 / 2
    w = 2.54 * (4 + max(len(n or "") for side in (left, right) for _, n, _ in [s or (0, "", 0) for s in side]) // 2)
    w = round(w / 2.54) * 2.54
    pins = []
    for side, x, angle in ((left, -w / 2 - 5.08, 0), (right, w / 2 + 5.08, 180)):
        for i, p in enumerate(side):
            if p:
                pins.append(pin(p[0], p[1], p[2], x, round(half - i * 2.54, 2), angle, 5.08))
    props = [["property", k, v, ["at", 0, y, 0], ["effects", ["font", ["size", 1.27, 1.27]], *(
        [["hide", Sym("yes")]] if hide else [])]]
             for k, v, y, hide in (("Reference", ref, half + 3.81, False), ("Value", name, -half - 3.81, False),
                                   ("Footprint", footprint, 0, True), ("Datasheet", datasheet, 0, True),
                                   ("Description", description, 0, True))]
    return ["symbol", name, ["exclude_from_sim", False], ["in_bom", True], ["on_board", True], *props,
            ["symbol", f"{name}_0_1", ["rectangle", ["start", -w / 2, half + 2.54], ["end", w / 2, -half - 2.54],
                                        ["stroke", ["width", 0.254], ["type", Sym("default")]],
                                        ["fill", ["type", Sym("background")]]]],
            ["symbol", f"{name}_1_1", *pins]]


I, O, B, P, W = "input", "output", "bidirectional", "passive", "power_in"
CUSTOM = {
    # pinout from the Nsiway datasheet V1.2 (LCSC C910588), section 5
    "NS4168": lambda: ic("NS4168", "U", left=[
        ("1", "CTRL", I), ("2", "LRCLK", I), ("3", "BCLK", I), ("4", "SDATA", I)],
        right=[("8", "VoP", O), ("7", "GND", W), ("6", "VDD", W), ("5", "VoN", O), ("9", "EP", P)],
        footprint="", datasheet="https://www.lcsc.com/datasheet/C910588.pdf",
        description="2.5 W mono class D amplifier with I2S input"),
}


def slide_switch():
    """KiCad's Wuerth footprint fits the SS12D00, but numbers the middle (common) pad 1; the SPDT symbol wants 2."""
    text = (FP_DIRS[0] / "Button_Switch_THT.pretty/SW_Slide-03_Wuerth-WS-SLTV_10x2.5x6.4_P2.54mm.kicad_mod").read_text()
    fp = parse(text)
    fp[1] = "SW_Slide_SS12D00"
    for pad in find(fp, "pad"):
        pad[1] = {"1": "2", "2": "1"}.get(pad[1], pad[1])
    return fp


def mx_socket():
    """Kailh CPG151101S11 on the back, for MX switches plugged in from the front; KiCad only has soldered ones.
    Origin: middle of the switch. Holes as in Kailh's drawing, pads longer to the outside than its 2.55 mm for the iron."""
    def line(layer, width, *pts):
        return [["fp_line", ["start", *a], ["end", *b], ["stroke", ["width", width], ["type", Sym("solid")]],
                 ["layer", layer]] for a, b in zip(pts, pts[1:])]

    def box(layer, width, x0, y0, x1, y1):
        return line(layer, width, (x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))

    def hole(x, y, d):
        return ["pad", "", Sym("np_thru_hole"), Sym("circle"), ["at", x, y], ["size", d, d], ["drill", d],
                ["layers", "*.Cu", "*.Mask"]]

    def pad(num, x, y):  # zone_connect 1: thermal relief, or the iron could not heat the ground pad
        return ["pad", num, Sym("smd"), Sym("rect"), ["at", x, y], ["size", 3.2, 2.5],
                ["layers", "B.Cu", "B.Mask", "B.Paste"], ["zone_connect", 1]]

    def label(name, value, y, layer):
        return ["property", name, value, ["at", 0, y, 0], ["layer", layer],
                ["effects", ["font", ["size", 1, 1], ["thickness", 0.15]]]]

    return ["footprint", "SW_Hotswap_MX", ["version", 20241229], ["generator", "phone_build_lib"], ["layer", "F.Cu"],
            ["descr", "Hot-swap socket Kailh CPG151101S11 on the back for a Cherry MX style switch, 1u"],
            label("Reference", "REF**", -8.5, "F.SilkS"), label("Value", "SW_Hotswap_MX", 8.5, "F.Fab"),
            ["attr", Sym("smd")],
            *box("F.SilkS", 0.12, -7.1, -7.1, 7.1, 7.1), *box("F.Fab", 0.1, -7, -7, 7, 7),
            *box("F.CrtYd", 0.05, -7.25, -7.25, 7.25, 7.25), *box("B.CrtYd", 0.05, -9.25, -7.1, 8.05, -0.55),
            # the socket's outline where neither its pads nor the holes are in the way
            *line("B.SilkS", 0.15, (-6.1, -4.2), (-6.1, -5.4), (-4.6, -6.9), (4.2, -6.9)),
            *line("B.SilkS", 0.15, (4.2, -2.7), (0.2, -2.7)),
            hole(0, 0, 4), hole(-5.08, 0, 1.75), hole(5.08, 0, 1.75), hole(-3.81, -2.54, 3.05), hole(2.54, -5.08, 3.05),
            pad("1", -7.41, -2.54), pad("2", 6.17, -5.08)]


CUSTOM_FP = {"SW_Slide_SS12D00": slide_switch, "SW_Hotswap_MX": mx_socket}
# finger-friendly pads for the hand-soldered parts: footprint prefix -> minimum pad size (x, y) in mm
BIG_PADS = {"SW_PUSH_6mm": (2.4, 2.4), "SW_Slide": (1.8, 3.0), "LED_D5": (1.9, 3.0), "R_Axial": (2.6, 2.6),
            "PinHeader": (3.0, 1.9), "CP_Radial": (1.8, 3.0), "SolderWire": (3.2, 3.2)}


def enlarge(fp):
    for pad in find(fp, "pad"):  # the ESP32 module's 0.2 mm thermal vias would cost extra at JLC
        if first(pad, "drill") and first(pad, "drill")[1] == "0.2":
            first(pad, "drill")[1] = 0.3
            first(pad, "size")[1:3] = [0.6, 0.6]
    size = next((v for k, v in BIG_PADS.items() if fp[1].startswith(k)), None)
    for pad in find(fp, "pad") if size else ():
        at, s = first(pad, "at"), first(pad, "size")
        w, h = size if len(at) < 4 or float(at[3]) % 180 == 0 else size[::-1]
        s[1:3] = [w, h]
        pad[3] = Sym("rect" if pad[3] == "rect" else "oval")
        for extra in ("roundrect_rratio", "remove_unused_layers"):
            if first(pad, extra):
                pad.remove(first(pad, extra))
    return fp


def lib_symbol(source):
    lib, name = source.split(":")
    if lib == "custom":
        return CUSTOM[name]()
    for d in SYM_DIRS:
        f = d / f"{lib}.kicad_sym"
        if f.exists():
            syms = {s[1]: s for s in find(parse(f.read_text()), "symbol")}
            sym = syms[name]
            parent = first(sym, "extends")
            if parent:  # flatten: parent's graphics and pins, child's properties
                base = syms[parent[1]]
                props = {p[1]: p for p in find(sym, "property")}
                sym = [x for x in base if not (isinstance(x, list) and x[0] == "property")]
                sym[1] = name
                sym[2:2] = list(props.values())
                for unit in find(sym, "symbol"):
                    unit[1] = unit[1].replace(parent[1], name, 1)
            return sym
    raise FileNotFoundError(source)


def main():
    syms = {}
    for src in sorted({p.sym for p in design.PARTS} | {f"power:{n}" for n in ("GND", "+3V3", "VBUS", "PWR_FLAG")}):
        syms[src.split(":")[1]] = lib_symbol(src)
    lib = ["kicad_symbol_lib", ["version", 20241209], ["generator", "phone_build_lib"],
           ["generator_version", "10.0"], *syms.values()]
    (HERE / "phone.kicad_sym").write_text(dump(lib) + "\n")

    pretty = HERE / "phone.pretty"
    pretty.mkdir(exist_ok=True)
    fps = {p.fp for p in design.PARTS if p.fp} | {design.KEY_KIT, design.KEY_MX}  # both variants share the library
    fps.add("MountingHole:MountingHole_3.2mm_M3")  # board-only (board.py)
    for src in sorted(fps):
        lib, name = src.split(":")
        dst = pretty / f"{name}.kicad_mod"
        if lib == "custom":
            dst.write_text(dump(enlarge(CUSTOM_FP[name]())) + "\n")
            continue
        f = next(d / f"{lib}.pretty" / f"{name}.kicad_mod" for d in FP_DIRS
                 if (d / f"{lib}.pretty" / f"{name}.kicad_mod").exists())
        dst.write_text(dump(enlarge(parse(f.read_text()))) + "\n")
    stale = {f.stem for f in pretty.glob("*.kicad_mod")} - {s.split(":")[1] for s in fps}
    for s in stale:
        (pretty / f"{s}.kicad_mod").unlink()
    print(f"{len(syms)} symbols, {len(fps)} footprints")


if __name__ == "__main__":
    main()
