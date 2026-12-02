# ZENTRA Stage 1 — Wiring & Perfboard Build Sheet

Dokumen kerja untuk prototipe tahap 1: **ESP32-S3 N16R8 + ADXL345 I2C + MAX31865 + PT100 3-wire**.

**Rev 1.3 — 2026-11-27** — ADXL345 pindah dari SPI ke **I2C 4 kawat**; terminal J2/J3 menjadi **1×4**; MAX31865 diberi **3,3 V ke pin 3V3** (VIN = NC); pull-up I2C **2× 1 kΩ seri = 2 kΩ per jalur**; kabel sensor **4-core shielded 1–2 m**; shield dibumikan hanya di box utama.
**Rev 1.2 — 2026-11-13** — wiring PT100 3-wire dikoreksi: 2 merah → `F+` & `RTD+`, 1 biru → `RTD-`, dan `RTD-` di-jumper ke `F-`.
**Rev 1.1 — 2026-11-13** — koreksi penomoran J1, terminal J2 ADXL, dan catatan daya.

## 1. File yang Tersedia

| File | Isi |
|:---|:---|
| `zentra-stage1-schematic.svg` | Skematik vektor, bisa di-zoom |
| `zentra-stage1-schematic.pdf` | Skematik A4 landscape, siap cetak |
| `zentra-stage1-perfboard-1to1.svg` | Layout perfboard 1:1 (sumber) |
| `zentra-stage1-perfboard-1to1.pdf` | Layout A4 portrait, **cetak 100%** |
| `zentra-stage1-schematic.png` | Pratinjau skematik |
| `zentra-stage1-perfboard-1to1.png` | Pratinjau layout |
| `zentra-stage1-preview.png` | Gabungan pratinjau |

## 2. Asumsi Desain

- Board perfboard **7 × 9 cm**, pitch 2,54 mm, 27 × 35 lubang.
- ESP32-S3 DevKitC-1 N16R8 dipasang di **female header 2×22** (baris J1 dan J3).
- MAX31865 dipasang di **female header 1×8**.
- ADXL345 **remote** lewat terminal **J2 1×4, pitch 2,54 mm** di box utama.
- Di sensor box ada **J3 1×4** dengan pinout sama: `VCC / GND / SDA / SCL`.
- PT100 **3-wire** langsung ke terminal 3-pin **onboard MAX31865**.
- Kabel sensor **4-core shielded**, panjang **1–2 m**, masuk lewat **gland PG7**.
- LED indikator di tutup box lewat header 1×4 — **opsional**.
- Daya dari **USB-C 5V saja**. Pin 5V (pin 21) **tidak dipakai** karena rel 5V board lemah.
- 3,3 V dari regulator onboard ESP32.

## 3. Pinout ESP32-S3 (Header J1)

| Pin J1 | GPIO | Net | Keterangan |
|:--:|:--|:--|:--|
| 1, 2 | 3V3 | `+3V3` | Output regulator onboard |
| 4 | GPIO4 | `LED_G` | LED hijau (opsional) |
| 5 | GPIO5 | `LED_Y` | LED kuning (opsional) |
| 6 | GPIO6 | `LED_R` | LED merah (opsional) |
| 9 | GPIO9 | `CS_MAX` | CS MAX31865 |
| 10 | GPIO10 | `SDA` | I2C data ADXL345 |
| 11 | GPIO11 | `MOSI_MAX` | SPI MOSI MAX31865 |
| 12 | GPIO12 | `SCK_MAX` | SPI clock MAX31865 |
| 13 | GPIO13 | `MISO_MAX` | SPI MISO MAX31865 |
| 14 | GPIO14 | `SCL` | I2C clock ADXL345 |
| 21 | 5V | `NC` | **Jangan dipakai** |
| 22 | GND | `GND` | Star ground |

**Orientasi fisik:** dengan USB-C di kiri dan J1 sebagai baris header **atas**, pin 1 (3V3) berada di **ujung kanan** (jauh dari USB-C), sedangkan pin 22 (GND) berada di **ujung kiri** dekat USB-C. J3 adalah baris header bawah dan **tidak dipakai** di desain ini.

> Jangan memakai GPIO 26–37 (flash/PSRAM) dan hindari GPIO 0, 3, 45, 46.

## 4. Netlist Sambungan

| No | Dari | Ke | Komponen Perantara | Catatan |
|:--:|:---|:---|:---|:---|
| 1 | ESP32 `3V3` | Rail 3V3 | C1 100µF + C2 100nF ke GND | Power |
| 2 | Rail 3V3 | MAX31865 `3V3` | C4 100nF ke GND | **VIN = NC** |
| 3 | ESP32 `GND` | Rail GND | — | Star ground |
| 4 | GPIO12 | MAX `CLK` | — | SPI clock |
| 5 | GPIO11 | MAX `SDI` | — | SPI MOSI |
| 6 | MAX `SDO` | GPIO13 | — | SPI MISO |
| 7 | GPIO9 | MAX `CS` | — | CS aktif LOW |
| 8 | GPIO10 | ADXL `SDA` (J2 pin 3) | R1a + R1b 1 kΩ seri ke 3V3 | Pull-up 2 kΩ |
| 9 | GPIO14 | ADXL `SCL` (J2 pin 4) | R2a + R2b 1 kΩ seri ke 3V3 | Pull-up 2 kΩ |
| 10 | Rail 3V3 | ADXL `VCC` (J2 pin 1) | C3 100nF di sensor | 3,3 V |
| 11 | GND | ADXL `GND` (J2 pin 2) | Drain shield ikut pin 2 | Hanya di box utama |
| 12 | J2 pin 3 | ADXL `SDA` | — | Kabel 4-core |
| 13 | J2 pin 4 | ADXL `SCL` | — | Kabel 4-core |
| 14 | ADXL `CS` | 3V3 | — | Di sensor box |
| 15 | ADXL `SDO` | GND | — | Alamat `0x53` |
| 16 | GPIO4/5/6 | LED anoda | R8/R9/R10 330Ω | Katoda ke GND, opsional |
| 17 | USB-C 5V | Rail +5V | — | **Hanya USB-C** |

### Header MAX31865 (8-Pin, Sisi Modul)

| Pin | Label | Sambungan |
|:--:|:---|:---|
| 1 | `VIN` | **NC** — jangan diberi 5V |
| 2 | `3V3` | **+3V3** dari board (C4 100nF ke GND) |
| 3 | `GND` | GND |
| 4 | `CLK` | GPIO12 (`SCK_MAX`) |
| 5 | `SDO` | GPIO13 (`MISO_MAX`) |
| 6 | `SDI` | GPIO11 (`MOSI_MAX`) |
| 7 | `CS` | GPIO9 (`CS_MAX`) |
| 8 | `RDY` | **NC** (opsional, tidak dipakai firmware) |

> Urutan pin fisik bisa berbeda antar-clone modul. Ikuti silkscreen modul; urutan di atas adalah urutan yang dipakai di layout.

> **Penting:** modul yang dipakai diberi 3,3 V langsung ke pin `3V3`, dan `VIN` dibiarkan kosong. Jangan pernah memberi 5 V ke `VIN` saat `3V3` juga dihubungkan ke rail 3,3 V.

## 5. PT100 3-Wire — 2 Merah + 1 Biru

Urutan terminal pada modul MAX31865: **`F+` · `RTD+` · `RTD-` · `F-`**.

| Terminal | Kabel PT100 | Keterangan |
|:---|:---|:---|
| `F+` | **Merah 1** | Salah satu dari dua kabel merah (ujung elemen yang sama) |
| `RTD+` | **Merah 2** | Pasangan merah; urutan merah 1/2 bebas |
| `RTD-` | **Biru** | Kabel tunggal dari ujung elemen yang lain |
| `F-` | — | **Jumper ke `RTD-`** |

- Dua kabel merah berada di **ujung elemen yang sama**. Ukur dengan multimeter: merah–merah ≈ 0–2 Ω, merah–biru ≈ 100–110 Ω pada suhu ruang.
- Pasang **jumper/solder pad modul pada posisi 3-wire**. Jika modul tidak punya jumper 3-wire, pasang kawat pendek antara `RTD-` dan `F-`; keduanya harus terhubung.
- Modul yang dipakai memakai **RREF 130 Ω** (marking resistor `1300`). Cek marking fisik sebelum percaya angka suhu; firmware juga mencetak `T130` dan `T430` untuk identifikasi.
- Firmware memakai **MAX31865_3WIRE** dan **filter 50 Hz**.
- Terminal PT100 ada di modul MAX31865 — tidak ada konektor PT100 terpisah di perfboard.
- Gunakan kabel single-core; jangan memakai kabel thermocouple.

## 6. Terminal ADXL 1×4 (J2 di Box Utama, J3 di Sensor Box)

| Pin | Sinyal | Warna Saran | Tujuan |
|:--:|:---|:---|:---|
| 1 | VCC | Merah | 3V3 |
| 2 | GND | Hitam | GND + drain shield (hanya di box utama) |
| 3 | SDA | Biru | GPIO10 |
| 4 | SCL | Hijau | GPIO14 |

- Pin 1 berada di **kiri** terminal (sisi gland); pin 4 di kanan.
- J2 dan J3 memakai **pinout yang sama**; kabel 4-core shielded menyambung lurus pin 1–1, 2–2, 3–3, 4–4.
- **Shield/drain**: dibumikan **hanya di box utama**, ikut J2 pin 2. Di sensor box, shield **dipotong dan diisolasi** — jangan dibumikan di kedua ujung.
- Di ujung sensor: `CS` diikat ke **3V3**, `SDO` diikat ke **GND** (alamat I2C `0x53`), `INT1`/`INT2` **NC**.
- C3 **100 nF keramik (104)** langsung antara VCC dan GND modul, sedekat mungkin dengan modul.
- Kabel masuk lewat **gland PG7**. Jangan memotong kabel USB; Serial Monitor tetap dipakai lewat port UART.

## 7. Daftar Resistor & Kapasitor

| Ref | Nilai | Fungsi |
|:--|:--|:---|
| R1a, R1b | 1 kΩ | Pull-up SDA; diseri = 2 kΩ |
| R2a, R2b | 1 kΩ | Pull-up SCL; diseri = 2 kΩ |
| R8–R10 | 330Ω | Seri LED hijau/kuning/merah (opsional) |
| C1 | 100µF/25V | Bulk 3V3, elektrolit — perhatikan polaritas |
| C2 | 100nF | Decoupling 3V3 |
| C3 | 100nF | Di ujung sensor ADXL (VCC–GND) |
| C4 | 100nF | Decoupling 3V3 dekat MAX31865 |

> Tidak ada resistor seri 47 Ω dan tidak ada pull-up 10 kΩ di desain Rev 1.3. Jalur I2C hanya memakai pull-up 2 kΩ; jalur SPI MAX langsung ke GPIO.

## 8. Kabel 4-Core Shielded — Aturan EMI

- Gunakan kabel **4-core shielded**, 24 AWG untuk sinyal, 22 AWG untuk VCC/GND bila tersedia.
- Panjang **1–2 m**. Lebih pendek lebih baik.
- Shield dibumikan **hanya di box utama** (J2 pin 2); di sensor box shield dipotong dan diisolasi.
- Jangan merutekan kabel sejajar kabel motor spindle/VFD. Beri jarak ≥ 10 cm; silang 90° jika terpaksa.
- Mulai I2C di **100 kHz**. Setelah stabil, naikkan ke **200 kHz**, lalu **400 kHz**.
- Kunci kabel dengan cable tie dan beri service loop agar solder joint tidak menahan beban.
- Gunakan gland PG7/PG9 untuk masuk box; jangan melubangi jalur USB.

## 9. Urutan Solder

1. Female header ESP32 2×22 (J1/J3) dan MAX31865 1×8 — cek tegak, tanpa bridge.
2. R1a/R1b + R2a/R2b (4× 1 kΩ) untuk pull-up I2C.
3. R8–R10 330Ω untuk LED (opsional).
4. C1 (polaritas) + C2 + C4.
5. Terminal J2 ADXL 1×4 (2,54 mm); PT100 langsung ke terminal modul MAX31865.
6. Rail 3V3/GND 22 AWG; star ground di pin GND ESP32.
7. Kabel sinyal 4-core shielded; drain shield ke J2 pin 2.
8. Header LED 1×4 dan test point 1×8.
9. Cek kontinuitas sebelum memasukkan modul.

## 10. Tes Kontinuitas (Tanpa Daya)

| Tes | Titik | Nilai Benar |
|:---|:---|:---|
| Short 3V3–GND | Rail 3V3 ↔ GND | > 1 kΩ |
| Pull-up SDA | GPIO10 ↔ 3V3 | ±2 kΩ |
| Pull-up SCL | GPIO14 ↔ 3V3 | ±2 kΩ |
| J2 pin 1 | J2 pin 1 ↔ rail 3V3 | < 1 Ω |
| J2 pin 2 | J2 pin 2 ↔ GND | < 1 Ω |
| J2 pin 3 | J2 pin 3 ↔ GPIO10 | < 1 Ω |
| J2 pin 4 | J2 pin 4 ↔ GPIO14 | < 1 Ω |
| MAX CLK | MAX `CLK` ↔ GPIO12 | < 1 Ω |
| MAX SDI | MAX `SDI` ↔ GPIO11 | < 1 Ω |
| MAX SDO | MAX `SDO` ↔ GPIO13 | < 1 Ω |
| MAX CS | MAX `CS` ↔ GPIO9 | < 1 Ω |
| MAX 3V3 | MAX `3V3` ↔ rail 3V3 | < 1 Ω |
| MAX VIN | MAX `VIN` ↔ apa pun | **terbuka** |
| LED hijau | GPIO4 ↔ anoda LED | ±330 Ω |
| PT100 merah–merah | Dua kabel merah | 0–2 Ω |
| PT100 merah–biru | Merah mana pun ↔ biru | ±100–110 Ω (suhu ruang) |
| Jumper RTD-–F- | `RTD-` ↔ `F-` di modul | < 1 Ω |
| Bridge antar pin J1 | Pin bersebelahan | Tidak ada |

> Pull-up SDA/SCL memang terbaca **±2 kΩ** ke 3V3. Jika 0 Ω, ada short; jika > 10 kΩ, resistor atau jalur putus.

## 11. Power-On Bertahap

1. Pasang ESP32, **tanpa modul sensor**. USB saja: ukur 3,3 V ± 0,1 V.
2. Cek boot dan Serial Monitor ESP32 di 115200.
3. Tes LED GPIO4/5/6 bergantian (opsional).
4. Pasang MAX31865: ukur **3,3 V di pin `3V3`**; pin `VIN` harus **0 V / terbuka**.
5. Sambung ADXL: ukur **3,3 V** di VCC modul di ujung sensor.
6. Jalankan scanner I2C; ADXL harus muncul di **`0x53`**.

> Jangan memberi daya dari USB-C dan pin 21 (5V) sekaligus. Pin 21 tidak dipakai di desain ini.

## 12. Tes Fungsional

| Tes | Register / Aksi | Hasil Benar |
|:---|:---|:---|
| I2C scan | `Wire` scan 1–126 | `0x53` |
| ADXL DEVID | Baca `0x00` | `0xE5` |
| ADXL axes | Baca `0x32`–`0x37` | Berubah saat dimiringkan |
| ADXL range | Tulis `DATA_FORMAT 0x31 = 0x0B` | ±16 g, full resolution |
| ADXL ODR | Tulis `BW_RATE 0x2C = 0x0F` | 3200 Hz (butuh FIFO/timer) |
| MAX config | Baca `0x00` | Bukan `0xFF` |
| MAX fault | Baca `0x07` | `0x00` |
| PT100 ruang | Baca RTD | ±25–30 °C (100–110 Ω) |
| Kalibrasi 0 °C | Ganti PT100 dengan 100 Ω | ±0–1 °C |
| I2C 400 kHz | 200 baca 6 byte | 0 error |
| Noise floor | Spindle mati, 10 detik | Stabil, tanpa spike acak |

**Pengaturan bus:**
- MAX31865: **SPI Mode 1**, clock 1 MHz.
- ADXL345: **I2C**, mulai 100 kHz; target 400 kHz.

## 13. Catatan VCC & Daya

| Modul / Sumber | VCC | Alasan |
|:---|:---|:---|
| MAX31865 | **3,3 V ke pin `3V3`** | Board 5V lemah; `VIN` = NC |
| ADXL345 modul 3,3 V | **3,3 V** | Jangan pernah 5 V |
| ADXL345 GY-291 (LDO AMS1117) | **cek modul** | Sebagian modul butuh VIN ≥ 4,3 V; jika dipakai, jangan beri 5 V ke pin 3V3 |
| Board (USB-C) | **5 V** | Sumber utama |
| Board (pin 21) | **tidak dipakai** | Rel 5V board lemah |

## 14. Cetak Layout 1:1

1. Buka `zentra-stage1-perfboard-1to1.pdf`.
2. Pilih **Actual size / 100%**; jangan “Fit to page”.
3. Cetak di A4 portrait.
4. Ukur garis skala: **50 mm harus tepat 50 mm**.
5. Ukur outline board: **70 × 90 mm**.
6. Cek orientasi: **J1 pin 1 di kanan**, pin 22 di kiri dekat USB-C; **J2 pin 1 di kiri**.
7. Templekan cetakan ke perfboard dan tandai lubang dengan jarum/pena.

## 15. Peringatan

- Jangan memasukkan ESP32/MAX31865 sebelum tes kontinuitas rail.
- Jangan memberi daya dari USB-C dan 5V pin 21 sekaligus.
- Jangan memberi **5 V** ke pin `3V3` MAX31865 atau ke modul ADXL 3,3 V.
- Jangan menghubungkan `VIN` MAX31865 ke 5 V saat `3V3` sudah diberi 3,3 V.
- Jangan menaruh dua kabel merah di `RTD-`/`F-`; pasangan merah harus di `F+` dan `RTD+`.
- Jangan membumikan shield di kedua ujung; hanya di box utama.
- Jangan memakai GPIO 26–37 untuk sinyal apa pun.
