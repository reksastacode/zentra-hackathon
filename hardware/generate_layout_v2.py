#!/usr/bin/env python3
"""ZENTRA Stage 1 - 1:1 perfboard layout sheet (A4 portrait).

The board outline is exactly 70 x 90 mm.  Print the PDF at 100% / actual size.
"""
from pathlib import Path

import generate_stage1_docs as base

T = base.T
R = base.R
L = base.L
P = base.P
C = base.C
svg_open = base.svg_open
frame = base.frame
INK = base.INK
MUTED = base.MUTED
BLUE = base.BLUE
RED = base.RED
GND = base.GND
PURPLE = base.PURPLE
AMBER = base.AMBER
GREEN = base.GREEN
GRID = base.GRID

OUT = Path(__file__).resolve().parent


def build_layout():
    s = [svg_open(210, 297)]
    s += frame(210, 297)

    # ------------------------------------------------------------------ title
    s.append(T(10, 14, "ZENTRA Stage 1 — Perfboard Layout 1:1", 4.8, "start", INK, "bold"))
    s.append(T(10, 21, "Board 70 × 90 mm  •  grid 2,54 mm  •  cetak 100% (actual size)", 2.3, "start", "#475569"))
    s.append(T(200, 14, "Rev 1.3  •  2026-11-27", 2.1, "end", MUTED))

    BX, BY, BW, BH = 20.0, 45.0, 70.0, 90.0
    s.append(R(BX, BY, BW, BH, fill="#FFFDF5", stroke=INK, sw=0.8, rx=1.0))

    # 2.54 mm hole grid: 27 columns x 35 rows, 2.54 mm inset
    for i in range(27):
        for j in range(35):
            x = BX + 2.54 + i * 2.54
            y = BY + 2.54 + j * 2.54
            s.append(C(x, y, 0.26, fill="#B8C4D6", stroke="none"))

    # ------------------------------------------------- ADXL 1x4 terminal
    s.append(R(23.6, 48.6, 10.2, 8.0, fill="#22C55E", stroke="#15803D", sw=0.55, rx=1.0, opacity=0.12))
    s.append(T(23.6, 47.3, "J2  ADXL345  (1×4, 2,54 mm)", 1.45, "start", "#166534", "bold"))
    adxl_labels = ["VCC", "GND", "SDA", "SCL"]
    for i, lab in enumerate(adxl_labels):
        x = 25.08 + i * 2.54
        s.append(C(x, 52.62, 0.80, fill="#FFFFFF", stroke="#15803D", sw=0.32))
        s.append(T(x, 50.9, str(i + 1), 1.05, "middle", "#15803D", "bold"))
        label_y = 54.7 if i % 2 == 0 else 55.7
        s.append(T(x, label_y, lab, 0.95, "middle", "#166534", "bold", "Consolas, monospace"))
    s.append(T(23.6, 58.9, "pin 1 di kiri • ke J3 sensor box", 1.2, "start", "#166534"))

    # ------------------------------------------------- MAX31865 module
    mx, my, mw, mh = 54.2, 47.4, 30.0, 23.5
    s.append(R(mx, my, mw, mh, fill="#EC4899", stroke="#BE185D", sw=0.55, rx=1.1, opacity=0.10))
    s.append(T(56.4, 53.2, "MAX31865", 2.2, "start", "#831843", "bold"))
    s.append(T(56.4, 56.6, "modul RTD + PT100 3-wire", 1.35, "start", "#9D174D"))
    max_labels = ["VIN", "3V3", "GND", "CLK", "SDO", "SDI", "CS", "RDY"]
    for i, lab in enumerate(max_labels):
        x = 55.56 + i * 2.54
        s.append(C(x, 70.40, 0.78, fill="#FFFFFF", stroke="#BE185D", sw=0.32))
        s.append(T(x, 73.2, lab, 0.90, "middle", "#9D174D", "bold", "Consolas, monospace"))

    # C4 near MAX 3V3 (non-polar: two straight plates)
    s.append(L(54.8, 77.4, 56.2, 77.4, BLUE, 0.30))
    s.append(L(56.2, 74.9, 56.2, 79.9, BLUE, 0.52))
    s.append(L(58.2, 74.9, 58.2, 79.9, BLUE, 0.52))
    s.append(L(58.2, 77.4, 59.6, 77.4, BLUE, 0.30))
    s.append(T(60.2, 78.0, "C4 100nF", 1.25, "start", BLUE, "bold"))
    s.append(T(55.2, 81.6, "3V3 = input 3,3V; VIN = NC", 1.10, "start", "#831843", "bold"))
    s.append(T(55.2, 83.8, "PT100: 2 merah → F+ & RTD+;", 1.05, "start", "#9D174D"))
    s.append(T(55.2, 86.0, "biru → RTD-; jumper RTD-–F-; 3-wire.", 1.05, "start", "#9D174D"))
    s.append(T(55.2, 88.2, "RREF 130Ω (cek marking 1300); filter 50Hz.", 1.00, "start", "#9D174D"))

    # ------------------------------------------------- resistor grid
    refs = [("R1a", "1k"), ("R1b", "1k"), ("R2a", "1k"),
            ("R2b", "1k"), ("R8", "330Ω"), ("R9", "330Ω"),
            ("R10", "330Ω")]
    pos = [(22, 64), (34, 64), (46, 64),
           (22, 72), (34, 72), (46, 72),
           (22, 80)]
    for (x, y), (ref, val) in zip(pos, refs):
        s.append(L(x, y, x + 1, y, BLUE, 0.28))
        s.append(R(x + 1, y - 1.2, 5.6, 2.4, fill="#FFFFFF", stroke=BLUE, sw=0.32, rx=0.4))
        s.append(L(x + 6.6, y, x + 7.6, y, BLUE, 0.28))
        s.append(T(x + 3.8, y - 1.75, ref, 1.35, "middle", BLUE, "bold"))
    s.append(T(22, 86.6, "R1a+R1b = 2k SDA; R2a+R2b = 2k SCL.", 1.05, "start", BLUE))

    # ------------------------------------------------- C1 / C2
    for x, lab, polar in [(22, "C1", True), (30, "C2", False)]:
        s.append(L(x, 94, x + 2, 94, BLUE, 0.28))
        s.append(L(x + 2, 91.5, x + 2, 96.5, BLUE, 0.52))
        if polar:
            s.append(P(f"M {x + 4} 91.5 Q {x + 6} 94 {x + 4} 96.5", stroke=BLUE, sw=0.52))
            s.append(T(x + 1.3, 92.5, "+", 1.5, "middle", RED, "bold"))
        else:
            s.append(L(x + 4, 91.5, x + 4, 96.5, BLUE, 0.52))
        s.append(L(x + 4, 94, x + 6, 94, BLUE, 0.28))
        s.append(T(x + 1.5, 90.2, lab, 1.40, "start", BLUE, "bold"))

    # ------------------------------------------------- LED header
    s.append(R(41.8, 91.5, 10.4, 4.8, fill="#FEF3C7", stroke="#B45309", sw=0.38, rx=0.6, opacity=0.55))
    for i in range(4):
        s.append(C(42.86 + i * 2.54, 93.26, 0.72, fill="#FFFFFF", stroke="#B45309", sw=0.28))
    s.append(T(41.8, 90.2, "LED 1×4 (opt)", 1.15, "start", "#92400E", "bold"))

    # ------------------------------------------------- test points
    s.append(R(54.8, 91.5, 20.9, 4.8, fill="#E0F2FE", stroke="#0369A1", sw=0.38, rx=0.6, opacity=0.55))
    for i in range(8):
        s.append(C(55.56 + i * 2.54, 93.26, 0.72, fill="#FFFFFF", stroke="#0369A1", sw=0.28))
    s.append(T(54.8, 90.2, "Test point 1×8", 1.15, "start", "#075985", "bold"))

    # ------------------------------------------------- ESP32-S3
    ex, ey, ew, eh = 20.25, 99.56, 63.0, 25.5
    s.append(R(ex, ey, ew, eh, fill="#0EA5E9", stroke="#0369A1", sw=0.55, rx=1.4, opacity=0.10))
    s.append(T(23, 106, "ESP32-S3-DevKitC-1 N16R8", 2.3, "start", "#0C4A6E", "bold"))
    s.append(T(23, 109.8, "female header 2×22  •  USB-C di kiri", 1.7, "start", "#075985"))
    # USB-C connector
    s.append(R(19.0, 108.2, 3.6, 7.4, fill="#CBD5E1", stroke="#475569", sw=0.38, rx=0.5))
    s.append(T(21.2, 112.0, "USB-C", 1.4, "middle", "#334155", "bold",
               transform="rotate(-90 21.2 112.0)"))

    j1y, j3y = ey + 1.32, ey + 1.32 + 22.86
    for i in range(22):
        x = 25.08 + i * 2.54
        s.append(C(x, j1y, 0.86, fill="#FFFFFF", stroke="#0369A1", sw=0.32))
        s.append(C(x, j3y, 0.86, fill="#FFFFFF", stroke="#0369A1", sw=0.32))
        pin = 22 - i  # pin 1 is at the far/right end, pin 22 near USB-C
        s.append(T(x, 98.8, str(pin), 1.15, "middle",
                   RED if pin == 1 else "#0369A1", "bold"))
    s.append(T(22.5, 97.8, "J1", 1.7, "start", "#0369A1", "bold"))
    s.append(T(22.5, 128.2, "J3", 1.7, "start", "#0369A1", "bold"))
    s.append(T(28.5, 128.2, "(tidak dipakai)", 1.25, "start", MUTED))
    s.append(C(78.42, j1y, 1.22, fill="none", stroke=RED, sw=0.48))
    s.append(T(80.0, 96.9, "J1 pin 1", 1.25, "start", RED, "bold"))
    s.append(T(23, 132, "J1 pin 1 di kanan (jauh dari USB-C); J3 tidak dipakai.", 1.25, "start", "#075985"))

    # ------------------------------------------------- gland / USB arrows
    s.append(P("M 35 45 L 35 38.5 M 35 38.5 L 33.5 40.5 M 35 38.5 L 36.5 40.5",
               stroke="#475569", sw=0.48))
    s.append(T(35, 36.4, "ke sensor box ADXL (4-core shielded, gland PG7)", 1.45, "middle", "#334155", "bold"))
    s.append(P("M 90 58 L 96 58 M 96 58 L 94 56.7 M 96 58 L 94 59.3",
               stroke="#475569", sw=0.48))
    s.append(T(93, 55.6, "ke PT100", 1.6, "middle", "#334155", "bold"))
    s.append(P("M 20 112 L 13.5 112 M 13.5 112 L 15.5 110.5 M 13.5 112 L 15.5 113.5",
               stroke="#475569", sw=0.48))
    s.append(T(12, 112.8, "USB-C", 1.8, "end", "#334155", "bold"))

    # ------------------------------------------------- 1:1 scale check
    s.append(L(20, 145, 70, 145, INK, 0.7))
    s.append(L(20, 143.5, 20, 146.5, INK, 0.7))
    s.append(L(70, 143.5, 70, 146.5, INK, 0.7))
    s.append(T(45, 150.5, "50 mm — ukur dengan penggaris", 2.2, "middle", INK, "bold"))
    s.append(T(20, 157, "Cetak PDF pada 100% / Actual size. Jangan 'Fit to page'.", 2.0, "start", RED, "bold"))
    s.append(T(20, 162, "Verifikasi: garis 50 mm harus tepat 50 mm.", 1.8, "start", "#7F1D1D"))

    # ------------------------------------------------- legend
    s.append(T(105, 51, "LEGENDA", 2.8, "start", INK, "bold"))
    legend = [
        (RED, "+3V3", "regulator ESP32"),
        (GND, "GND", "common ground"),
        (BLUE, "I2C", "SDA / SCL"),
        (PURPLE, "CS", "chip select MAX"),
        (AMBER, "LED", "indikator status (opt)"),
    ]
    y = 58
    for color, name, desc in legend:
        s.append(L(105, y, 114, y, color, 1.1))
        s.append(T(117, y + 0.75, name, 1.9, "start", color, "bold"))
        s.append(T(132, y + 0.75, desc, 1.65, "start", "#334155"))
        y += 6.5

    s.append(T(105, 96, "KOMPONEN", 2.4, "start", INK, "bold"))
    comps = [
        "U1  ESP32-S3 DevKitC-1 N16R8",
        "U2  MAX31865 + PT100 (terminal onboard)",
        "J1/J3  Female header 2×22 (ESP32)",
        "J2  Terminal ADXL 1×4 (2,54 mm)",
        "R1a/R1b, R2a/R2b  1kΩ (2 seri per jalur)",
        "R8–R10  330Ω (LED, opsional)",
        "C1 100µF/25V; C2/C4 100nF; C3 100nF di sensor",
        "LED header 1×4; test point 1×8",
    ]
    y = 103
    for line in comps:
        s.append(T(106, y, "• " + line, 1.55, "start", "#334155"))
        y += 4.6

    s.append(T(105, 145, "CATATAN", 2.4, "start", INK, "bold"))
    notes = [
        "Board 70×90 mm, 27×35 lubang, pitch 2,54 mm.",
        "J1 pin 1 di kanan (jauh dari USB-C); J3 tidak dipakai.",
        "J2 ADXL 1×4: 1 VCC, 2 GND, 3 SDA, 4 SCL.",
        "MAX31865: 3V3 = input 3,3V; VIN = NC.",
        "ADXL: CS→3V3, SDO→GND (0x53); C3 di sensor.",
        "Pull-up 2× 1k seri = 2k per jalur.",
        "Kabel 4-core shielded 1–2 m; shield hanya di box utama.",
        "Daya: USB-C saja; pin 5V tidak dipakai.",
    ]
    y = 152
    for line in notes:
        s.append(T(106, y, "• " + line, 1.45, "start", "#334155"))
        y += 4.2

    s.append(T(105, 190.5, "CEK SKALA 1:1", 2.1, "start", INK, "bold"))
    s.append(L(105, 195.5, 155, 195.5, INK, 0.7))
    s.append(L(105, 194, 105, 197, INK, 0.7))
    s.append(L(155, 194, 155, 197, INK, 0.7))
    s.append(T(130, 200.5, "50 mm", 1.9, "middle", INK, "bold"))

    # ------------------------------------------------- checklist
    s.append(T(20, 179, "CHECKLIST SOLDER", 2.5, "start", INK, "bold"))
    steps = [
        "Female header ESP32 2×22 (J1/J3) — cek tegak & tanpa bridge.",
        "Female header MAX31865 1×8.",
        "R1a/R1b + R2a/R2b = 4× 1kΩ (pull-up I2C).",
        "R8–R10 330Ω (LED, opsional).",
        "C1 100µF (polaritas) + C2/C4 100nF.",
        "Terminal J2 ADXL 1×4 (2,54 mm); PT100 ke modul MAX.",
        "Rail 3V3/GND 22 AWG; star ground di ESP32.",
        "Kabel 4-core shielded; shield ke J2 pin 2.",
        "Header LED 1×4 dan test point 1×8.",
        "Cek kontinuitas pull-up (±2k) sebelum masukkan modul.",
        "Pasang modul; tes 3V3; baru sensor.",
    ]
    y = 187
    for i, step in enumerate(steps, 1):
        s.append(T(20, y, f"{i}.", 1.7, "start", BLUE, "bold"))
        s.append(T(25, y, step, 1.55, "start", "#334155"))
        y += 8.0

    s.append(R(20, 276, 75, 11, fill="#FEF2F2", stroke="#FCA5A5", sw=0.35, rx=0.8))
    s.append(T(23, 281, "Jangan masukkan modul sebelum tes kontinuitas.", 1.45, "start", "#991B1B", "bold"))
    s.append(T(23, 285, "Daya: USB-C saja; pin 5V tidak dipakai.", 1.45, "start", "#991B1B"))

    # ------------------------------------------------- pinout ringkas
    s.append(T(105, 207, "PINOUT RINGKAS", 2.5, "start", INK, "bold"))

    # ESP32 J1 table (official DevKitC-1 numbering, ascending)
    s.append(R(105, 212, 48, 5.2, fill="#E2E8F0", stroke="none", rx=0.4))
    s.append(T(107, 215.7, "Pin J1", 1.5, "start", "#334155", "bold"))
    s.append(T(118, 215.7, "GPIO", 1.5, "start", "#334155", "bold"))
    s.append(T(137, 215.7, "Net", 1.5, "start", "#334155", "bold"))
    esp_rows = [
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
    y = 221
    for pin, gpio, net, col in esp_rows:
        s.append(T(107, y, pin, 1.40, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(118, y, gpio, 1.40, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(137, y, net, 1.40, "start", col, "bold", "Consolas, monospace"))
        s.append(L(105, y + 1.6, 153, y + 1.6, GRID, 0.18))
        y += 4.8

    # ADXL terminal table
    s.append(T(160, 212.5, "ADXL345 1×4 (J2)", 1.7, "start", "#166534", "bold"))
    s.append(R(160, 215, 40, 5.2, fill="#DCFCE7", stroke="none", rx=0.4))
    s.append(T(162, 218.7, "Pin", 1.5, "start", "#166534", "bold"))
    s.append(T(174, 218.7, "Sinyal", 1.5, "start", "#166534", "bold"))
    adxl_rows = [
        ("1", "VCC 3V3", RED), ("2", "GND", GND),
        ("3", "SDA", BLUE), ("4", "SCL", BLUE),
    ]
    y = 224
    for pin, net, col in adxl_rows:
        s.append(T(162, y, pin, 1.45, "start", "#334155", "normal", "Consolas, monospace"))
        s.append(T(174, y, net, 1.45, "start", col, "bold", "Consolas, monospace"))
        s.append(L(160, y + 1.5, 200, y + 1.5, GRID, 0.18))
        y += 5.0

    s.append(T(160, 247.5, "Pin 1 di kiri • kabel 4-core shielded.", 1.25, "start", "#166534"))
    s.append(T(160, 252.0, "J3 sensor box: pinout sama dengan J2.", 1.25, "start", "#166534"))

    # MAX note
    s.append(T(160, 259, "MAX31865 — cek silkscreen:", 1.45, "start", "#831843", "bold"))
    s.append(T(160, 263.5, "3V3 = input 3,3V; VIN = NC.", 1.40, "start", "#831843"))
    s.append(T(160, 267.5, "Header: VIN 3V3 GND CLK SDO SDI CS RDY.", 1.15, "start", "#831843"))
    s.append(T(160, 271.5, "RREF 130Ω; filter 50 Hz.", 1.30, "start", "#831843"))

    s.append(T(200, 289, "Rev 1.3  •  2026-11-27", 1.5, "end", MUTED))

    s.append("</svg>")
    return "\n".join(s)


def main():
    layout = build_layout()
    (OUT / "zentra-stage1-perfboard-1to1.svg").write_text(layout, encoding="utf-8")
    (OUT / "zentra-stage1-perfboard-1to1.html").write_text(
        base.html_wrapper(layout, 210, 297, "ZENTRA Stage 1 Perfboard Layout 1:1"),
        encoding="utf-8")
    print("written layout:", len(layout), "bytes")


if __name__ == "__main__":
    main()
