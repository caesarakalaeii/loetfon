"""
Kit phone: every part, its LCSC number and its pin nets. gen_schematic.py draws
the schematic from this, board.py lays it out.

Parts with a STEP are soldered by the kids and stay out of JLC's assembly files:
  1  power, speaker, LEDs, call and hang-up: 25 joints, then the phone can take and make calls
  2  the twelve number keys: 48 joints, of which 24 are enough
  3  the display: 4 joints
That is 49 to 77 joints for a one-hour workshop. The Blinkenrocket Mini has about 30 for 20 to 40 minutes.
D1 would exist as a THT part too, but the boards are flashed over USB before the workshop and need it for that.
Everything else is SMD and comes assembled.

Pins are keyed by symbol pin name (all pins of that name) or number; None marks
a no-connect. Two-pin parts list their nets as (pin 1, pin 2).
"""
import os
from dataclasses import dataclass, field

# "kit": the board for the workshop. "mx": a longer one with hot-swap sockets for MX keyboard switches, for the team.
# Same circuit, same library; the generated files go to pcb/ and pcb/mx/.
MX = {"kit": False, "mx": True}[os.environ.get("VARIANT", "kit")]
NAME, FOLDER = ("phone-mx", "mx") if MX else ("phone", ".")

SHEETS = [("smd", "Assembled by JLCPCB (SMD)"), ("kit", "Soldered by the kids (THT)")]
NOTES = {}


@dataclass
class Part:
    ref: str
    sym: str  # source "Lib:Name" (build_lib.py copies it into phone.kicad_sym)
    fp: str  # source "Lib:Name" footprint
    value: str
    sheet: str
    pins: dict
    fields: dict = field(default_factory=dict)

    @property
    def symbol(self):
        return self.sym.split(":")[1]

    @property
    def footprint(self):
        return self.fp.split(":")[1] if self.fp else ""


PARTS = []
_sheet = None


def sheet(name, *notes):
    global _sheet
    _sheet = name
    NOTES[name] = notes


def add(ref, sym, fp, value, pins, **fields):
    if isinstance(pins, tuple):
        pins = {str(i + 1): n for i, n in enumerate(pins)}
    PARTS.append(Part(ref, sym, fp, value, _sheet, pins, fields))


def flag(*nets):
    """PWR_FLAG: tells ERC these rails are driven."""
    for net in nets:
        n = sum(p.ref.startswith("#FLG") for p in PARTS) + 1
        PARTS.append(Part(f"#FLG{n:02d}", "power:PWR_FLAG", "", "PWR_FLAG", _sheet, {"1": net}))


# JLC basic parts only
RES = {"5.1k": "C23186", "10k": "C25804"}
CAP = {"100nF": ("0603_1608", "C14663"), "1uF": ("0603_1608", "C15849"), "22uF": ("0805_2012", "C45783")}


def R(ref, value, a, b):
    add(ref, "Device:R", "Resistor_SMD:R_0603_1608Metric", value, (a, b), LCSC=RES[value])


def C(ref, value, net):
    size, lcsc = CAP[value]
    add(ref, "Device:C", f"Capacitor_SMD:C_{size}Metric", value, (net, "GND"), LCSC=lcsc)


# ------------------------------------------------------------------ assembled
sheet("smd", "3x AA (3.3-4.8 V) or USB-C power VSYS: Q1 disconnects the battery while USB is plugged in and blocks a reversed",
      "battery. R3 is low enough that D1's leakage cannot turn Q1 off on battery. USB does not charge anything.",
      "GPIO0, 3, 45 and 46 are boot straps and stay free. TP1 to GND at power-up starts the USB bootloader by hand.")
# S = *, H = #. The right column sits on the module's right side. GPIO35-37 are free on the N8R2 (quad PSRAM),
# but not on the R8 modules (octal).
DIGITS = {"1": "IO4", "2": "IO5", "3": "IO41", "4": "IO7", "5": "IO15", "6": "IO37", "7": "IO17", "8": "IO18",
          "9": "IO36", "S": "IO11", "0": "IO12", "H": "IO35"}
add("U1", "RF_Module:ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N8R2", {
    "GND": "GND", "3V3": "+3V3", "EN": "ESP_EN", "USB_D-": "USB_DN", "USB_D+": "USB_DP", "IO0": "BOOT",
    **{pin: f"KEY_{k}" for k, pin in DIGITS.items()}, "IO47": "KEY_CALL", "IO48": "KEY_END",
    "IO1": "SDA", "IO2": "SCL", "IO10": "MIC_CLK", "IO14": "MIC_DATA",
    "IO39": "AMP_BCLK", "IO40": "AMP_LRC", "IO42": "AMP_DIN", "IO21": "LED_GREEN", "IO38": "LED_RED",
    **{n: None for n in ("IO3", "IO46", "IO9", "IO45", "IO6", "IO16", "IO8", "IO13", "RXD0", "TXD0")}},
    LCSC="C2913204")
C("C1", "22uF", "+3V3")
C("C2", "100nF", "+3V3")
R("R1", "10k", "+3V3", "ESP_EN")
C("C3", "1uF", "ESP_EN")
add("TP1", "Connector:TestPoint", "TestPoint:TestPoint_Pad_D1.5mm", "BOOT", {"1": "BOOT"})
add("TP2", "Connector:TestPoint", "TestPoint:TestPoint_Pad_D1.5mm", "GND", {"1": "GND"})

add("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "TYPE-C-31-M-12", {"GND": "GND", "SHIELD": "GND", "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "D+": "USB_DP",
                       "D-": "USB_DN", "SBU1": None, "SBU2": None}, LCSC="C165948")
R("R4", "5.1k", "CC1", "GND")
R("R5", "5.1k", "CC2", "GND")
add("U4", "Power_Protection:USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", "USBLC6-2SC6",
    {"I/O1": "USB_DN", "I/O2": "USB_DP", "VBUS": "VBUS", "GND": "GND"}, LCSC="C2827654")
add("D1", "Device:D_Schottky", "Diode_SMD:D_SMA", "SS34", ("VSYS", "VBUS"), LCSC="C8678")
add("Q1", "Transistor_FET:AO3401A", "Package_TO_SOT_SMD:SOT-23", "AO3401A", {"G": "VBUS", "S": "VSYS", "D": "VBAT"},
    LCSC="C15127")
R("R3", "5.1k", "VBUS", "GND")
add("U2", "Regulator_Linear:AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", "ME6217C33M5G",
    {"VIN": "VSYS", "GND": "GND", "EN": "VSYS", "NC": None, "VOUT": "+3V3"}, LCSC="C427602")
C("C4", "22uF", "VSYS")
C("C5", "22uF", "+3V3")
C("C6", "1uF", "VBUS")

add("MK1", "Sensor_Audio:SPH0641LU4H-1", "Sensor_Audio:Knowles_LGA-5_3.5x2.65mm", "MSM261DDB020",
    {"DATA": "MIC_DATA", "SEL": "GND", "GND": "GND", "CLOCK": "MIC_CLK", "VDD": "+3V3"}, LCSC="C27636198")
C("C7", "100nF", "+3V3")
add("U3", "custom:NS4168", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", "NS4168",
    {"CTRL": "+3V3", "LRCLK": "AMP_LRC", "BCLK": "AMP_BCLK", "SDATA": "AMP_DIN", "VoN": "SPK_N", "VDD": "VSYS",
     "GND": "GND", "VoP": "SPK_P", "EP": "GND"}, LCSC="C910588")  # CTRL high: right channel
C("C9", "100nF", "VSYS")
flag("VBUS", "VSYS", "GND")

# --------------------------------------------------------------- the kids' part
KEY_KIT, KEY_MX = "Button_Switch_THT:SW_PUSH_6mm", "custom:SW_Hotswap_MX"
sheet("kit", "Every key has its own GPIO with the internal pull-up, so one bad joint only costs one key.",
      "Each socket has two pads on the back; the MX switch plugs in from the front." if MX else
      "A key's two legs per side are connected inside it: it works from two good joints on.")
SW = ("Switch:SW_Push", KEY_MX if MX else KEY_KIT)
add("J2", "Connector_Generic:Conn_01x02", "Connector_Wire:SolderWire-0.5sqmm_1x02_P4.6mm_D0.9mm_OD2.1mm", "3x AA",
    ("BAT_IN", "GND"), Step="1")
add("SW15", "Switch:SW_SPDT", "custom:SW_Slide_SS12D00", "SS12D00", {"2": "VBAT", "1": "BAT_IN", "3": None}, Step="1")
add("LS1", "Connector_Generic:Conn_01x02", "Connector_Wire:SolderWire-0.5sqmm_1x02_P4.6mm_D0.9mm_OD2.1mm", "Speaker 8R",
    ("SPK_P", "SPK_N"), Step="1")
for ref, r, colour, net in (("D2", "R6", "green", "LED_GREEN"), ("D3", "R7", "red", "LED_RED")):
    add(ref, "Device:LED", "LED_THT:LED_D5.0mm", colour, ("GND", f"{net}_A"), Step="1")
    add(r, "Device:R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "330", (net, f"{net}_A"),
        Step="1")
add("C8", "Device:C_Polarized", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "100uF", ("VSYS", "GND"), Step="1")
add("SW13", *SW, "CALL", ("KEY_CALL", "GND"), Step="1")
add("SW14", *SW, "END", ("KEY_END", "GND"), Step="1")
for i, k in enumerate("123456789S0H", 1):
    add(f"SW{i}", *SW, {"S": "*", "H": "#"}.get(k, k), (f"KEY_{k}", "GND"), Step="2")
add("J3", "Connector_Generic:Conn_01x04", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "OLED SSD1306",
    ("GND", "+3V3", "SCL", "SDA"), Step="3")
flag("BAT_IN", "VBAT")
