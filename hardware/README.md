# ZENTRA Stage 1 — Hardware Documentation

Paket gambar kerja untuk prototipe **ZENTRA Stage 1**:

- **ESP32-S3 DevKitC-1 N16R8**
- **ADXL345 I2C 4-kawat** (remote, kabel 4-core shielded 1–2 m)
- **MAX31865 + PT100 3-wire** (2 merah + 1 biru), RREF **130 Ω**
- Perfboard **70 × 90 mm**, pitch **2,54 mm**
- Terminal **J2/J3 1×4**: `VCC / GND / SDA / SCL`

**Rev 1.3 — 2026-11-27** — ADXL345 pindah ke **I2C** (`SDA=GPIO10`, `SCL=GPIO14`), terminal J2/J3 menjadi **1×4**, MAX31865 diberi **3,3 V ke pin 3V3** (VIN = NC), pull-up I2C **2× 1 kΩ seri = 2 kΩ per jalur**, kabel sensor **4-core shielded**.
**Rev 1.2 — 2026-11-13** — wiring PT100 3-wire disesuaikan dengan terminal **F+ / RTD+ / RTD- / F-** (2 merah + 1 biru).
**Rev 1.1 — 2026-11-13** — koreksi penomoran J1, terminal J2 ADXL, dan catatan daya.

## File

| File | Isi | Pakai untuk |
|:--|:--|:--|
| `zentra-stage1-schematic.pdf` | Skematik A4 landscape | Baca saat wiring |
| `zentra-stage1-schematic.svg` | Skematik vektor (editable) | Edit / zoom |
| `zentra-stage1-perfboard-1to1.pdf` | Layout A4 portrait, **1:1** | **Cetak & tempel ke perfboard** |
| `zentra-stage1-perfboard-1to1.svg` | Layout vektor (editable) | Edit / zoom |
| `zentra-stage1-schematic.png` | Pratinjau skematik | Lihat cepat |
| `zentra-stage1-perfboard-1to1.png` | Pratinjau layout | Lihat cepat |
| `zentra-stage1-preview.png` | Gabungan keduanya | Lampiran / presentasi |
| `zentra-stage1-wiring.md` | Netlist, pinout, urutan solder, tes | Panduan build lengkap |

## Cetak Layout 1:1

1. Buka `zentra-stage1-perfboard-1to1.pdf` (A4 portrait).
2. Pilih **Actual size / 100%** — **jangan** “Fit to page” / “Shrink to fit”.
3. Cetak, lalu ukur:
   - garis skala 50 mm harus **tepat 50 mm**;
   - outline board harus **70 × 90 mm**.
4. Jika meleset, periksa setting printer (scaling 100%, margin none) dan cetak ulang.
5. Tempel cetakan ke perfboard, tandai lubang dengan jarum/pena.

PDF sudah diverifikasi: halaman A4 210 × 297 mm, outline board **70,0 × 90,0 mm**,
dan garis skala **50,0 mm**.

## Isi Board

| Zona | Komponen |
|:--|:--|
| Kiri atas | Terminal **J2** ADXL **1×4** (pitch 2,54 mm): `VCC / GND / SDA / SCL` |
| Kanan atas | Modul MAX31865 + terminal PT100 3-wire (2 merah + 1 biru) |
| Tengah kiri | **R1a/R1b + R2a/R2b (4× 1 kΩ)**, R8–R10 (330 Ω, opsional), C1, C2, C4 |
| Bawah | ESP32-S3 DevKitC-1 (female header 2×22), USB-C di kiri |
| Atas ESP32 | Header LED 1×4 dan test point 1×8 |

**Orientasi:** J1 adalah baris header atas; dengan USB-C di kiri, **pin 1 ada di kanan** (jauh dari USB-C) dan pin 22 di kiri. J3 adalah baris bawah dan tidak dipakai. J2 adalah terminal ADXL; terminal PT100 menyatu di modul MAX31865. J3 di sensor box memakai pinout yang sama dengan J2.

**Daya MAX31865:** beri **3,3 V ke pin `3V3`**, biarkan `VIN` **NC**. Jangan memberi 5 V ke `VIN` saat `3V3` sudah terhubung ke rail 3,3 V.

**PT100:** dua kabel merah (ujung yang sama) ke `F+` dan `RTD+`; kabel biru (ujung lain) ke `RTD-`; lalu `RTD-` di-jumper ke `F-`. Set modul dan firmware ke mode 3-wire. Modul memakai **RREF 130 Ω** (marking `1300`).

Detail netlist dan urutan solder ada di `zentra-stage1-wiring.md`.

## Regenerasi

Prasyarat: Python (dengan Pillow), Google Chrome.

```powershell
# dari folder hardware
python generate_stage1_docs.py        # schematic SVG + HTML
python generate_layout_v2.py          # layout SVG + HTML (butuh modul di atas)
```

Render PNG/PDF dengan Chrome headless:

```powershell
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"

& $chrome --headless=new --disable-gpu --hide-scrollbars --no-first-run `
  --user-data-dir="$env:TEMP\zentra-sch" `
  --window-size=1123,794 --force-device-scale-factor=2 `
  --screenshot="$PWD\zentra-stage1-schematic.png" `
  "file:///$($PWD.Path -replace '\\','/')/zentra-stage1-schematic.html"

& $chrome --headless=new --disable-gpu --hide-scrollbars --no-first-run `
  --user-data-dir="$env:TEMP\zentra-lay" `
  --window-size=794,1123 --force-device-scale-factor=2 `
  --screenshot="$PWD\zentra-stage1-perfboard-1to1.png" `
  "file:///$($PWD.Path -replace '\\','/')/zentra-stage1-perfboard-1to1.html"

& $chrome --headless=new --disable-gpu --no-first-run --no-pdf-header-footer `
  --user-data-dir="$env:TEMP\zentra-pdf-sch" `
  --print-to-pdf="$PWD\zentra-stage1-schematic.pdf" `
  "file:///$($PWD.Path -replace '\\','/')/zentra-stage1-schematic.html"

& $chrome --headless=new --disable-gpu --no-first-run --no-pdf-header-footer `
  --user-data-dir="$env:TEMP\zentra-pdf-lay" `
  --print-to-pdf="$PWD\zentra-stage1-perfboard-1to1.pdf" `
  "file:///$($PWD.Path -replace '\\','/')/zentra-stage1-perfboard-1to1.html"

python make_preview.py               # gabungan pratinjau
```

Atau langsung:

```powershell
.\build_all.ps1
```

## Catatan

- `generate_stage1_docs.py` hanya membuat skematik; layout dibuat oleh `generate_layout_v2.py`.
- Semua teks SVG dikonversi ke numeric character reference agar hasil Chrome/PDF konsisten.
- `fix_source_encoding.py` adalah utilitas satu kali untuk memperbaiki mojibake; tidak perlu dijalankan lagi.
- Jangan mengubah ukuran halaman/`@page` di HTML: ukuran itulah yang menjamin skala 1:1.
- Rev 1.3 (2026-11-27): ADXL345 I2C (`SDA=GPIO10`, `SCL=GPIO14`), J2/J3 1×4, MAX31865 dari 3,3 V (`VIN=NC`), pull-up 2 kΩ per jalur, kabel 4-core shielded dengan shield hanya di box utama.
- Rev 1.2 (2026-11-13): wiring PT100 3-wire disesuaikan dengan terminal F+/RTD+/RTD-/F- — dua merah ke F+ dan RTD+, biru ke RTD-, jumper RTD-–F-.
- Rev 1.1 (2026-11-13): pinout J1 diperbaiki, terminal ADXL menjadi J2 pitch 2,54 mm, PT100 3-wire ke terminal onboard MAX31865, dan catatan daya USB-C/pin 21 ditambahkan.
