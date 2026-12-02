from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

d = Path(__file__).resolve().parent
sch = Image.open(d / "zentra-stage1-schematic.png").convert("RGB")
lay = Image.open(d / "zentra-stage1-perfboard-1to1.png").convert("RGB")

M, G, TOP = 60, 60, 110
W = M + sch.width + G + lay.width + M
H = TOP + max(sch.height, lay.height) + 90 + M
canvas = Image.new("RGB", (W, H), "white")
dr = ImageDraw.Draw(canvas)

f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 44)
f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)

dr.text((M, 34), "ZENTRA Stage 1 — Schematic & 1:1 Perfboard Layout",
        font=f_title, fill="#0F172A")
dr.text((M, TOP - 26), "Schematic (A4 landscape)",
        font=f_sub, fill="#475569")
dr.text((M + sch.width + G, TOP - 26), "Perfboard layout 1:1 (A4 portrait)",
        font=f_sub, fill="#475569")

canvas.paste(sch, (M, TOP))
canvas.paste(lay, (M + sch.width + G, TOP))

dr.text((M, TOP + max(sch.height, lay.height) + 24),
        "Print PDF at 100% / Actual size. Verify the 50 mm scale bar and the 70 × 90 mm board outline.",
        font=f_sub, fill="#B91C1C")

canvas.save(d / "zentra-stage1-preview.png", optimize=True)
print("preview", canvas.size)
