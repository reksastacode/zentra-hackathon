#!/usr/bin/env python3
"""Generate the ZENTRA Stage 1 wiring schematic (SVG + HTML).

All coordinates are in millimetres.  The SVG is designed to be printed at
100% / actual size on A4 landscape.  The 1:1 perfboard layout is generated
by generate_layout_v2.py, which imports the helpers from this module.
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# tiny SVG helpers
# ---------------------------------------------------------------------------
def T(x, y, s, size=2.4, anchor="start", fill="#0F172A", weight="normal",
      family="Segoe UI, Arial, sans-serif", transform=None, opacity=None,
      letter_spacing=None):
    a = [
        f'x="{x:.2f}"', f'y="{y:.2f}"', f'font-size="{size:.2f}"',
        f'text-anchor="{anchor}"', f'fill="{fill}"', f'font-weight="{weight}"',
        f'font-family="{family}"',
    ]
    if transform:
        a.append(f'transform="{transform}"')
    if opacity is not None:
        a.append(f'opacity="{opacity}"')
    if letter_spacing is not None:
        a.append(f'letter-spacing="{letter_spacing}"')
    content = escape(str(s))
    # Keep the SVG ASCII-only so Chrome/PDF renderers never guess the encoding.
    content = "".join(ch if ord(ch) < 128 else f"&#x{ord(ch):X};" for ch in content)
    return f'<text {" ".join(a)}>{content}</text>'


def R(x, y, w, h, fill="#F8FAFC", stroke="#334155", sw=0.35, rx=1.2,
      opacity=None, dash=None):
    a = [
        f'x="{x:.2f}"', f'y="{y:.2f}"', f'width="{w:.2f}"', f'height="{h:.2f}"',
        f'rx="{rx:.2f}"', f'fill="{fill}"', f'stroke="{stroke}"',
        f'stroke-width="{sw:.2f}"',
    ]
    if opacity is not None:
        a.append(f'fill-opacity="{opacity}"')
    if dash:
        a.append(f'stroke-dasharray="{dash}"')
    return f'<rect {" ".join(a)}/>'


def L(x1, y1, x2, y2, stroke="#1D4ED8", sw=0.35, dash=None, cap="round"):
    a = [
        f'x1="{x1:.2f}"', f'y1="{y1:.2f}"', f'x2="{x2:.2f}"', f'y2="{y2:.2f}"',
        f'stroke="{stroke}"', f'stroke-width="{sw:.2f}"', f'stroke-linecap="{cap}"',
    ]
    if dash:
        a.append(f'stroke-dasharray="{dash}"')
    return f'<line {" ".join(a)}/>'


def P(d, fill="none", stroke="#1D4ED8", sw=0.35, cap="round", join="round"):
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw:.2f}" stroke-linecap="{cap}" '
            f'stroke-linejoin="{join}"/>')


def C(cx, cy, r, fill="#334155", stroke="none", sw=0.3):
    return (f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw:.2f}"/>')


def svg_open(w, h):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" '
            f'height="{h}mm" viewBox="0 0 {w} {h}">')


def frame(w, h):
    return [
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#FFFFFF"/>',
        R(5, 5, w - 10, h - 10, fill="none", stroke="#CBD5E1", sw=0.5, rx=0),
    ]


# ---------------------------------------------------------------------------
# common colours
# ---------------------------------------------------------------------------
INK = "#0F172A"
MUTED = "#64748B"
GRID = "#E2E8F0"
BLUE = "#1D4ED8"
RED = "#DC2626"
GND = "#111827"
PURPLE = "#7C3AED"
AMBER = "#D97706"
TEAL = "#0F766E"
GREEN = "#15803D"


# ---------------------------------------------------------------------------
# schematic
# ---------------------------------------------------------------------------
def resistor_row(s, y, left, ref, val, right, c_left=BLUE, c_right=BLUE):
    s.append(T(104, y + 0.9, left, 2.1, "start", c_left, "bold", "Consolas, monospace"))
    s.append(L(126, y, 132, y, BLUE, 0.35))
    s.append(R(132, y - 1.5, 8, 3, fill="#FFFFFF", stroke=BLUE, sw=0.4, rx=0.5))
    s.append(L(140, y, 146, y, BLUE, 0.35))
    s.append(T(148, y + 0.9, right, 2.1, "start", c_right, "bold", "Consolas, monospace"))
    s.append(T(136, y - 2.8, f"{ref} {val}", 1.85, "middle", BLUE, "bold"))


def capacitor_row(s, y, left, ref, val, right, c_left=BLUE, c_right=GND, polar=False):
    s.append(T(104, y + 0.9, left, 2.1, "start", c_left, "bold", "Consolas, monospace"))
    s.append(L(126, y, 132, y, BLUE, 0.35))
    s.append(L(132, y - 2.5, 132, y + 2.5, BLUE, 0.6))
    if polar:
        s.append(P(f"M 135 {y - 2.5} Q 137.5 {y} 135 {y + 2.5}", stroke=BLUE, sw=0.6))
        s.append(T(130.2, y - 1.2, "+", 2.2, "middle", RED, "bold"))
    else:
        s.append(L(135, y - 2.5, 135, y + 2.5, BLUE, 0.6))
    s.append(L(135, y, 146, y, BLUE, 0.35))
    s.append(T(148, y + 0.9, right, 2.1, "start", c_right, "bold", "Consolas, monospace"))
    s.append(T(136, y - 2.8, f"{ref} {val}", 1.8, "middle", BLUE, "bold"))


def build_schematic():
    s = [svg_open(297, 210)]
    s += frame(297, 210)

    # title
    s.append(T(10, 14, "ZENTRA — Stage 1 Prototype Wiring Schematic", 5.0, "start", INK, "bold"))
    s.append(T(10, 21, "ESP32-S3 N16R8  •  ADXL345 I2C  •  MAX31865 + PT100 3-wire  •  4-core shielded cable", 2.45, "start", "#475569"))
    s.append(T(10, 26, "Merah = daya  •  hitam = GND  •  biru = I2C/SPI  •  ungu = CS  •  kuning = LED (opsional)", 1.8, "start", MUTED))

    # title block
    s.append(R(192, 8, 97, 16, fill="#F1F5F9", stroke="#CBD5E1", sw=0.3, rx=1))
    s.append(T(196, 14, "ZENTRA Stage 1", 3.2, "start", INK, "bold"))
    s.append(T(196, 19.5, "Wiring Schematic  •  Rev 1.3  •  2026-11-27", 2.1, "start", "#475569"))
    s.append(T(283, 19.5, "Sheet 1/1", 2.1, "end", MUTED))

    # panels
    s.append(R(8, 28, 88, 150, fill="#F8FAFC", stroke="#CBD5E1", sw=0.35, rx=1.5))
    s.append(R(100, 28, 88, 150, fill="#F8FAFC", stroke="#CBD5E1", sw=0.35, rx=1.5))
    s.append(R(192, 28, 97, 176, fill="#F8FAFC", stroke="#CBD5E1", sw=0.35, rx=1.5))

    # ---------------- left: ESP32 pin table ----------------
    s.append(T(14, 38, "ESP32-S3 DevKitC-1 N16R8", 3.0, "start", INK, "bold"))
    s.append(T(14, 44, "Semua pin yang dipakai ada di header J1 (baris atas)", 1.95, "start", MUTED))
    s.append(R(12, 48, 80, 6.5, fill="#E2E8F0", stroke="none", rx=0.5))
    s.append(T(15, 52.6, "Pin J1", 2.2, "start", "#334155", "bold"))
    s.append(T(37, 52.6, "GPIO", 2.2, "start", "#334155", "bold"))
    s.append(T(59, 52.6, "Net", 2.2, "start", "#334155", "bold"))

    rows = [
        ("1,2", "3V3", "+3V3", RED),
        ("4", "GPIO4", "LED_G", AMBER),
        ("5", "GPIO5", "LED_Y", AMBER),
        ("6", "GPIO6", "LED_R", AMBER),
        ("9", "GPIO9", "CS_MAX", PURPLE),
        ("10", "GPIO10", "SDA", BLUE),
        ("11", "GPIO11", "MOSI_MAX", BLUE),
        ("12", "GPIO12", "SCK_MAX", BLUE),
        ("13", "GPIO13", "MISO_MAX", BLUE),
        ("14", "GPIO14", "SCL", BLUE),
        ("21", "5V", "NC", MUTED),
        ("22", "GND", "GND", GND),
    ]
    y0, rh = 60.0, 8.4
    for i, (pin, gpio, net, col) in enumerate(rows):
        y = y0 + i * rh
        if i % 2 == 0:
            s.append(R(12, y - 5.2, 80, rh, fill="#FFFFFF", stroke="none", rx=0))
        s.append(T(15, y, pin, 2.25, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(37, y, gpio, 2.25, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(59, y, net, 2.25, "start", col, "bold", "Consolas, monospace"))
        s.append(L(12, y + 2.2, 92, y + 2.2, GRID, 0.2))
    s.append(T(14, 162, "J1 = baris atas; pin 1 di kanan (jauh dari USB-C).", 1.6, "start", MUTED))
    s.append(T(14, 166, "J3 = baris bawah — tidak dipakai di desain ini.", 1.6, "start", MUTED))
    s.append(T(14, 170, "GPIO10/14 = I2C. GPIO9/11/12/13 = MAX31865.", 1.6, "start", MUTED))
    s.append(T(14, 174, "Pin 5V (21) tidak dipakai — board 5V lemah.", 1.6, "start", RED))

    # ---------------- middle: I2C pull-up / decoupling network ----------------
    s.append(T(106, 38, "Jaringan I2C & Decoupling", 3.0, "start", INK, "bold"))
    s.append(T(106, 44, "Pull-up 2× 1 kΩ seri = 2 kΩ per jalur", 2.0, "start", MUTED))

    resistor_row(s, 54, "+3V3", "R1", "2×1k", "SDA", RED, BLUE)
    resistor_row(s, 63, "+3V3", "R2", "2×1k", "SCL", RED, BLUE)
    s.append(T(106, 69, "R1/R2 = dua 1 kΩ seri; total eksternal 2 kΩ per jalur.", 1.55, "start", MUTED))
    s.append(L(102, 73, 186, 73, "#CBD5E1", 0.35))

    s.append(T(106, 80, "Kapasitor Decoupling", 2.6, "start", INK, "bold"))
    capacitor_row(s, 88, "+3V3", "C1", "100µF/25V", "GND", RED, GND, polar=True)
    capacitor_row(s, 97, "+3V3", "C2", "100nF", "GND", RED, GND)
    capacitor_row(s, 106, "MAX_3V3", "C4", "100nF", "GND", RED, GND)
    capacitor_row(s, 115, "ADXL_VCC", "C3", "100nF (remote)", "GND", RED, GND)
    s.append(T(106, 121, "C1/C2 dekat 3V3 ESP32; C4 dekat MAX; C3 di sensor.", 1.55, "start", MUTED))
    s.append(L(102, 125, 186, 125, "#CBD5E1", 0.35))

    s.append(T(106, 132, "Catatan I2C", 2.6, "start", INK, "bold"))
    notes = [
        "• Pull-up total: 2 kΩ eksternal ∥ 19 kΩ onboard ≈ 1,8 kΩ.",
        "• Aman untuk 100–400 kHz; kabel 4-core 1–2 m.",
        "• ADXL CS→3V3, SDO→GND → alamat 0x53.",
        "• INT1/INT2 tidak dipakai.",
        "• Tidak ada resistor seri 47 Ω di jalur I2C.",
    ]
    y = 138
    for line in notes:
        s.append(T(106, y, line, 1.55, "start", "#334155"))
        y += 4.4

    s.append(R(104, 160, 82, 12, fill="#EFF6FF", stroke="#BFDBFE", sw=0.3, rx=0.8))
    s.append(T(107, 164.5, "SPI MAX31865: Mode 1, 1 MHz.", 1.55, "start", BLUE, "bold"))
    s.append(T(107, 168.8, "I2C ADXL345: 400 kHz (mulai dari 100 kHz).", 1.55, "start", BLUE, "bold"))

    # ---------------- right: sensors ----------------
    s.append(T(198, 38, "Sensor & Output", 3.0, "start", INK, "bold"))

    # ADXL block
    s.append(R(198, 44, 85, 62, fill="#FFFFFF", stroke="#CBD5E1", sw=0.35, rx=1))
    s.append(T(202, 50, "ADXL345 (remote)", 2.8, "start", INK, "bold"))
    s.append(T(202, 54, "terminal J2 1×4 • kabel 4-core shielded 1–2 m", 1.7, "start", MUTED))
    s.append(R(200, 57, 81, 5.5, fill="#E2E8F0", stroke="none", rx=0.3))
    s.append(T(202, 60.9, "J2", 2.0, "start", "#334155", "bold"))
    s.append(T(214, 60.9, "Sinyal", 2.0, "start", "#334155", "bold"))
    s.append(T(246, 60.9, "Net", 2.0, "start", "#334155", "bold"))
    adxl_rows = [
        ("1", "VCC", "ADXL_VCC", RED),
        ("2", "GND", "GND", GND),
        ("3", "SDA", "SDA", BLUE),
        ("4", "SCL", "SCL", BLUE),
    ]
    for i, (pin, sig, net, col) in enumerate(adxl_rows):
        y = 66.5 + i * 5.0
        s.append(T(202, y, pin, 1.95, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(214, y, sig, 1.95, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(246, y, net, 1.95, "start", col, "bold", "Consolas, monospace"))
        s.append(L(200, y + 1.7, 281, y + 1.7, GRID, 0.2))
    s.append(T(198, 90, "Di sensor box: CS→3V3, SDO→GND (0x53), INT1/INT2 NC.", 1.42, "start", PURPLE))
    s.append(T(198, 94, "C3 100nF langsung di VCC–GND modul.", 1.42, "start", MUTED))
    s.append(T(198, 98, "Shield: dibumikan hanya di box utama (J2 pin 2);", 1.42, "start", MUTED))
    s.append(T(198, 102, "di sensor box shield dipotong dan diisolasi.", 1.42, "start", MUTED))

    # MAX block
    s.append(R(198, 110, 85, 62, fill="#FFFFFF", stroke="#CBD5E1", sw=0.35, rx=1))
    s.append(T(202, 116, "MAX31865 (on-board)", 2.8, "start", INK, "bold"))
    s.append(T(202, 120, "3V3 = input 3,3 V  •  VIN = NC", 1.8, "start", MUTED))
    s.append(T(202, 123.2, "Header: VIN · 3V3 · GND · CLK · SDO · SDI · CS · RDY", 1.4, "start", MUTED))
    s.append(R(200, 125.5, 81, 5.5, fill="#E2E8F0", stroke="none", rx=0.3))
    s.append(T(202, 129.4, "Pin", 2.0, "start", "#334155", "bold"))
    s.append(T(230, 129.4, "Net", 2.0, "start", "#334155", "bold"))
    max_rows = [
        ("VIN", "NC", MUTED),
        ("3V3", "+3V3", RED),
        ("GND", "GND", GND),
        ("CLK", "SCK_MAX", BLUE),
        ("SDO", "MISO_MAX", BLUE),
        ("SDI", "MOSI_MAX", BLUE),
        ("CS", "CS_MAX", PURPLE),
        ("RDY", "NC (opt)", MUTED),
    ]
    for i, (pin, net, col) in enumerate(max_rows):
        y = 135.0 + i * 4.4
        s.append(T(202, y, pin, 1.9, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(230, y, net, 1.9, "start", col, "bold", "Consolas, monospace"))
        s.append(L(200, y + 1.6, 281, y + 1.6, GRID, 0.2))
    s.append(T(202, 170.2, "RREF 130 Ω (cek marking 1300) • filter 50 Hz.", 1.45, "start", "#831843", "bold"))

    # PT100 block with 3-wire diagram (2 red + 1 blue)
    s.append(R(198, 176, 85, 28, fill="#FFFFFF", stroke="#CBD5E1", sw=0.35, rx=1))
    s.append(T(202, 180.8, "PT100 3-wire", 2.6, "start", INK, "bold"))
    s.append(T(202, 184.0, "2 merah (ujung sama) + 1 biru (ujung lain)", 1.32, "start", MUTED))
    # RTD element
    s.append(R(208.5, 186.0, 4, 8.0, fill="#FFFFFF", stroke=GND, sw=0.4, rx=0.5))
    s.append(T(206.2, 190.0, "PT100", 1.3, "middle", MUTED, "bold",
               transform="rotate(-90 206.2 190.0)"))
    # top node: two red leads (same end) to F+ and RTD+
    s.append(C(210.5, 186.0, 0.55, fill=RED, stroke=RED, sw=0.2))
    s.append(L(210.5, 186.0, 210.5, 185.0, RED, 0.4))
    s.append(L(210.5, 185.0, 222.2, 185.0, RED, 0.4))
    s.append(L(210.5, 186.0, 216.5, 186.0, RED, 0.4))
    s.append(L(216.5, 186.0, 216.5, 188.5, RED, 0.4))
    s.append(L(216.5, 188.5, 222.2, 188.5, RED, 0.4))
    # bottom node: single blue lead to RTD-
    s.append(C(210.5, 194.0, 0.55, fill=BLUE, stroke=BLUE, sw=0.2))
    s.append(L(210.5, 194.0, 218.5, 194.0, BLUE, 0.4))
    s.append(L(218.5, 194.0, 218.5, 192.0, BLUE, 0.4))
    s.append(L(218.5, 192.0, 222.2, 192.0, BLUE, 0.4))
    # terminal pins: F+ RTD+ RTD- F-
    for yy in (185.0, 188.5, 192.0, 195.5):
        s.append(C(224, yy, 1.0, fill="#FFFFFF", stroke=GND, sw=0.35))
    # jumper RTD- to F- (single-lead side)
    s.append(L(225.1, 192.0, 226.8, 192.0, GND, 0.35))
    s.append(L(226.8, 192.0, 226.8, 195.5, GND, 0.35))
    s.append(L(226.8, 195.5, 225.1, 195.5, GND, 0.35))
    s.append(T(228.0, 185.8, "F+", 1.7, "start", GND, "bold", "Consolas, monospace"))
    s.append(T(239, 185.8, "merah 1", 1.35, "start", RED, "bold"))
    s.append(T(228.0, 189.3, "RTD+", 1.7, "start", GND, "bold", "Consolas, monospace"))
    s.append(T(239, 189.3, "merah 2", 1.35, "start", RED, "bold"))
    s.append(T(228.0, 192.8, "RTD-", 1.7, "start", GND, "bold", "Consolas, monospace"))
    s.append(T(239, 192.8, "biru", 1.35, "start", BLUE, "bold"))
    s.append(T(228.0, 196.3, "F-", 1.7, "start", GND, "bold", "Consolas, monospace"))
    s.append(T(239, 196.3, "jumper ke RTD-", 1.35, "start", MUTED))
    s.append(T(202, 199.6, "2 merah = ujung sama (0–2 Ω) → F+ & RTD+; biru = ujung lain → RTD-.", 1.12, "start", MUTED))
    s.append(T(202, 202.0, "Jumper RTD-–F-; set modul + firmware ke mode 3-wire.", 1.12, "start", MUTED))

    # ---------------- bottom notes ----------------
    s.append(R(8, 182, 87, 20, fill="#FFF7ED", stroke="#FDBA74", sw=0.35, rx=1))
    s.append(T(12, 186.8, "CATATAN PENTING", 2.5, "start", "#9A3412", "bold"))
    s.append(T(12, 190.7, "• MAX: 3V3 = input 3,3 V; VIN = NC.", 1.55, "start", "#7C2D12"))
    s.append(T(12, 194.3, "• ADXL: CS→3V3; SDO→GND (0x53).", 1.55, "start", "#7C2D12"))
    s.append(T(12, 197.9, "• I2C: 2 kΩ ∥ 19 kΩ ≈ 1,8 kΩ.", 1.55, "start", "#7C2D12"))
    s.append(T(12, 201.5, "• Daya: USB-C saja; pin 5V tidak dipakai.", 1.55, "start", "#7C2D12"))

    s.append(R(100, 182, 88, 20, fill="#EFF6FF", stroke="#BFDBFE", sw=0.35, rx=1))
    s.append(T(104, 186.8, "KABEL SENSOR & SHIELD", 2.3, "start", "#1E3A8A", "bold"))
    s.append(T(104, 190.7, "• 4-core shielded, 1–2 m, masuk lewat gland PG7.", 1.45, "start", "#1E40AF"))
    s.append(T(104, 194.3, "• Drain/shield dibumikan hanya di box utama.", 1.45, "start", "#1E40AF"))
    s.append(T(104, 197.9, "• Di sensor box: shield dipotong, tidak dibumikan.", 1.45, "start", "#1E40AF"))
    s.append(T(104, 201.5, "• J3 sensor: 1 VCC, 2 GND, 3 SDA, 4 SCL.", 1.45, "start", "#1E40AF"))

    s.append("</svg>")
    return "\n".join(s)


# ---------------------------------------------------------------------------
# HTML wrappers for Chrome PDF/PNG rendering
# ---------------------------------------------------------------------------
def html_wrapper(svg, w_mm, h_mm, title):
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>{escape(title)}</title>
<style>
  @page {{ size: {w_mm}mm {h_mm}mm; margin: 0; }}
  html, body {{ margin: 0; padding: 0; width: {w_mm}mm; height: {h_mm}mm; }}
  svg {{ display: block; width: {w_mm}mm; height: {h_mm}mm; }}
</style>
</head>
<body>
{svg}
</body>
</html>
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    schematic = build_schematic()
    (OUT / "zentra-stage1-schematic.svg").write_text(schematic, encoding="utf-8")
    (OUT / "zentra-stage1-schematic.html").write_text(
        html_wrapper(schematic, 297, 210, "ZENTRA Stage 1 Schematic"), encoding="utf-8")

    print("written schematic:", len(schematic), "bytes")


if __name__ == "__main__":
    main()
