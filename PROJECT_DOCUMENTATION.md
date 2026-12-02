# ZENTRA: Sistem Deteksi Dini Anomali Bearing Spindle Mesin CNC Berbasis Edge-TinyML

Dokumentasi komprehensif arsitektur sistem, spesifikasi perangkat keras (Bill of Materials), skema pengkabelan industri, dan implementasi algoritma TinyML pada mikrokontroler ESP32-S3.

> **Catatan Rev 1.3 (2026-11-27):** Untuk build aktual, ikuti `hardware/zentra-stage1-wiring.md`. Dokumen ini adalah arsitektur/BOM dan sudah diselaraskan dengan Rev 1.3: ADXL345 memakai **I2C 4-kawat** (`SDA=GPIO10`, `SCL=GPIO14`), terminal sensor **J2/J3 1×4** (`VCC/GND/SDA/SCL`), MAX31865 diberi **3,3 V ke pin `3V3`** (`VIN=NC`), pull-up I2C **2× 1 kΩ seri = 2 kΩ per jalur**, kabel **4-core shielded 1–2 m**, shield dibumikan hanya di box utama, dan PT100 3-wire (2 merah + 1 biru) memakai **F+ / RTD+ / RTD- / F-** dengan jumper `RTD-`–`F-`.

---

## 1. Ringkasan Eksekutif & Karakteristik Proyek

**ZENTRA** adalah sistem pemantauan kondisi (*Condition Monitoring & Predictive Maintenance*) mandiri yang dirancang khusus untuk memantau integritas mekanis dan termal bearing spindle mesin bubut/milling CNC. Sistem beroperasi sepenuhnya secara *edge computing* pada mikrokontroler **ESP32-S3 N16R8**, mengeksekusi inferensi kecerdasan buatan secara real-time tanpa ketergantungan koneksi cloud atau komputer eksternal.

```
+-----------------------------------------------------------------------------------+
|                           ZENTRA EDGE-TINYML ARCHITECTURE                         |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  [CNC Spindle Head]                                                               |
|    +-----------------------+    Kabel 4-core shielded   +----------------------+  |
|    | Sensor ADXL345 (I2C)  | =========================> |  Box Proteksi F2B    |  |
|    | Sensor PT100 (Temp)   |   1-2 m, shield 1 ujung    |  - Perfboard 7x9 cm  |  |
|    +-----------------------+                            |  - ESP32-S3 N16R8    |  |
|                                                         |  - MAX31865 RTD Amp  |  |
|                                                         |  - Power Decoupling  |  |
|                                                         +----------+-----------+  |
|                                                                    |              |
|                                              +---------------------+              |
|                                              |                                    |
|                                              v                                    |
|       +------------------------------------------------------------------+        |
|       |                     ESP32-S3 DUAL-CORE ENGINE                    |        |
|       |                                                                  |        |
|       |   [Core 0 - Deterministic I/O]    [Core 1 - DSP & TinyML]        |        |
|       |   * I2C ADXL + SPI MAX            * DC Detrend & Butterworth HPF |        |
|       |   * Double Ring Buffer (512 spl)  * 60 Features (Time/FFT/Env)   |        |
|       |   * PT100 Temperature Reading     * ISO 10816 Standby Gating     |        |
|       |                                   * PCA & INT8 TFLM Autoencoder  |        |
|       |                                   * 3-Stage Hysteresis Debounce  |        |
|       +----------------------------------+-------------------------------+        |
|                                          |                                        |
|                                          v                                        |
|                          +-------------------------------+                        |
|                          |     OUTPUT & INDIKATOR        |                        |
|                          | - LED Hijau  : NORMAL/STANDBY |                        |
|                          | - LED Kuning : ALERT          |                        |
|                          | - LED Merah  : DANGER/OVERHEAT|                        |
|                          | - Telemetri Serial/MQTT       |                        |
|                          +-------------------------------+                        |
+-----------------------------------------------------------------------------------+
```


---

## 2. Daftar Komponen Lengkap (Bill of Materials) & Fungsi Teknis

Berikut adalah rincian komponen perangkat keras yang digunakan beserta fungsi teknis spesifiknya dalam rangkaian sistem ZENTRA:

| No | Komponen | Spesifikasi / Varian | Jumlah | Fungsi Teknis dalam Sistem |
|:--:|:---|:---|:---:|:---|
| **1** | **Mikrokontroler** | **ESP32-S3-DevKitC-1 N16R8**<br>(16MB Flash, 8MB Octal PSRAM) | 1 unit | Unit pemrosesan utama. Menjalankan FreeRTOS dual-core: Core 0 untuk akuisisi sensor (I2C ADXL345 + SPI MAX31865) dan Core 1 untuk inferensi TinyML & FFT. |
| **2** | **Sensor Getaran** | **ADXL345 (3-Axis Accelerometer), modul 3,3 V** | 1 unit | Mengukur getaran radial dan aksial pada housing bearing spindle CNC dengan rentang $\pm 16g$, resolusi 13-bit, dan ODR hingga 3200 Hz. Dihubungkan lewat **I2C 4-kawat** (`SDA=GPIO10`, `SCL=GPIO14`). |
| **3** | **Sensor Suhu Presisi** | **PT100 RTD + Modul MAX31865**<br>(RREF 130 $\Omega$, filter 50 Hz) | 1 set | Mengukur suhu langsung pada blok bearing spindle dengan akurasi tinggi (kelas industri). MAX31865 bertindak sebagai ADC 15-bit delta-sigma via antarmuka SPI dan dikonfigurasi untuk **PT100 3-wire**. |
| **4** | **Resistor Pull-Up I2C** | **1 k$\Omega$ (1/4 Watt)** | 4 buah | Dua pasang seri: **R1a + R1b = 2 k$\Omega$** untuk `SDA`, dan **R2a + R2b = 2 k$\Omega$** untuk `SCL`. Total dengan pull-up onboard modul ($\pm 19$ k$\Omega$) sekitar **1,8 k$\Omega$** per jalur. |
| **5** | **Resistor Limiter LED** | **330 $\Omega$ (1/4 Watt)** | 3 buah | Membatasi arus maju (*forward current*) untuk LED indikator Hijau, Kuning, dan Merah pada kisaran aman ~4 mA per GPIO untuk melindungi pin ESP32-S3. |
| **6** | **Kapasitor Bypass HF** | **Keramik 104 (100 nF / 0.1 $\mu$F)** | 3 buah | Kapasitor *high-frequency decoupling*: **C2** di rail 3,3 V ESP32, **C4** dekat pin `3V3` MAX31865, dan **C3** di ujung sensor ADXL345. Memfilter derau frekuensi tinggi dari inverter spindle (VFD). |
| **7** | **Kapasitor Bulk Power** | **Elektrolit 100 $\mu$F 25V** | 1 buah | Buffer cadangan daya pada rel 3,3 V perfboard. Mencegah *brownout reset* pada ESP32-S3 akibat lonjakan arus saat modul RF/Wi-Fi aktif. |
| **8** | **Papan Rangkaian** | **Perfboard Double Layer 7x9 cm** (FR-4) | 1 unit | Papan sirkuit prototipe berkepadatan tinggi untuk menyolder soket female ESP32, terminal kabel, resistor, kapasitor, dan modul sensor secara rapi dan kokoh. |
| **9** | **Enclosure / Casing** | **Box Plastik F2B (158 x 90 x 60 mm)** | 1 unit | Casing pelindung industri berbahan ABS tebal. Melindungi seluruh modul sirkuit dari cipratan cairan pendingin CNC (*coolant*), serpihan gram besi/alumunium, dan debu bengkel. |
| **10** | **Konektor Kabel Box** | **Cable Gland PG7** | 2 unit | Pengunci lubang masuk kabel pada box F2B. Menyediakan proteksi regangan (*strain relief*) dan kerapatan debu/cairan (*IP rating*) untuk kabel sensor dan PT100. |
| **11** | **Kabel Sirkuit Internal** | **Kabel Single Core (Solid 22-24 AWG)** | Secukupnya | Digunakan untuk jumper pengkabelan titik-ke-titik (*point-to-point wiring*) di perfboard. Memiliki induktansi parasitik rendah dan jalur lebih kokoh dibanding kabel serabut. |
| **12** | **Indikator Visual Status** | **LED 5mm (Merah, Kuning, Hijau)** | 1 set (3 pcs) | Indikator visual sistem *Andon*: Hijau (Normal/Standby), Kuning (Alert - degradasi awal), Merah (Danger - kerusakan bearing parah atau suhu kritis). |
| **13** | **Kabel Sensor Spindle** | **4-core Shielded Cable, 22-24 AWG** | 1-2 meter | Kabel 4 inti dengan *drain/shield* yang menghubungkan box controller dengan sensor ADXL345 di kepala spindle CNC. Shield dibumikan **hanya di box utama** untuk mengurangi EMI dari motor spindle/VFD. |
| **14** | **Terminal Sensor** | **Header/Terminal 1x4, pitch 2,54 mm** | 2 buah | **J2** di box utama dan **J3** di sensor box, dengan pinout sama: `1 VCC`, `2 GND`, `3 SDA`, `4 SCL`. |
| **15** | **Header Modul** | **Female Header 2x22 dan 1x8** | 2 + 1 buah | Soket ESP32-S3 DevKitC-1 (2x22) dan soket modul MAX31865 (1x8) agar modul mudah dilepas saat pengujian. |

---

## 3. Skema Pengkabelan & Pinout ESP32-S3 N16R8

> [!CAUTION]
> **Aturan Kritis Pin ESP32-S3 N16R8**:
> * **JANGAN GUNAKAN GPIO 33, 34, 35, 36, 37**: Pin ini terhubung langsung ke memori internal **8 MB Octal OPI PSRAM**. Menggunakannya akan menyebabkan *hardware crash / memory corruption instant*.
> * **JANGAN GUNAKAN GPIO 26, 27, 28, 29, 30, 31, 32**: Pin ini digunakan secara internal oleh **16 MB Quad SPI Flash**.
> * **HINDARI GPIO 0, 3, 45, 46**: Merupakan *strapping pins* yang menentukan voltase bootloader dan mode flashing.

### A. Tabel Sambungan Pinout Keseluruhan

| Komponen / Modul | Pin Modul | Terhubung ke ESP32-S3 | Catatan Sirkuit & Proteksi |
|:---|:---|:---|:---|
| **Power Supply** | 3.3V | **3V3 (ESP32)** | Paralel dengan Elco 100 $\mu$F (C1) + Keramik 104 (C2) |
| | GND | **GND (ESP32)** | Jalur *Common Ground* seluruh modul |
| | 5V (pin 21) | **NC** | Tidak dipakai; daya hanya dari **USB-C** |
| **ADXL345 (I2C, J2)** | VCC (pin 1) | **3V3** | Diberi kapasitor keramik 104 (C3) ke GND di dekat sensor |
| | GND (pin 2) | **GND** | Ground referensi sinyal getaran; drain shield ikut pin ini **hanya di box utama** |
| | SDA (pin 3) | **GPIO 10** | Pull-up **2 k$\Omega$** ke 3,3 V (R1a + R1b seri) |
| | SCL (pin 4) | **GPIO 14** | Pull-up **2 k$\Omega$** ke 3,3 V (R2a + R2b seri) |
| | CS | **3V3** | Diikat di sensor box untuk mode I2C |
| | SDO | **GND** | Diikat di sensor box; alamat I2C menjadi **`0x53`** |
| | INT1 / INT2 | **NC** | Tidak dipakai pada desain ini |
| **MAX31865 (SPI)** | VIN | **NC** | **Jangan diberi 5 V**; modul diberi daya dari pin `3V3` |
| | 3V3 | **3V3** | Input 3,3 V; diberi kapasitor keramik 104 (C4) ke GND |
| | GND | **GND** | Ground referensi modul RTD |
| | CLK | **GPIO 12** | SPI clock, Mode 1, 1 MHz |
| | SDO | **GPIO 13** | SPI MISO |
| | SDI | **GPIO 11** | SPI MOSI |
| | CS | **GPIO 9** | Chip select aktif LOW |
| | RDY | **NC** | Tidak dipakai firmware |
| **LED Status Andon** | Anoda LED Hijau | **GPIO 4** | Seri dengan Resistor 330 $\Omega$ $\rightarrow$ Katoda ke GND |
| | Anoda LED Kuning | **GPIO 5** | Seri dengan Resistor 330 $\Omega$ $\rightarrow$ Katoda ke GND |
| | Anoda LED Merah | **GPIO 6** | Seri dengan Resistor 330 $\Omega$ $\rightarrow$ Katoda ke GND |

> **Penting:** Jangan memberi daya dari USB-C dan pin 21 (5V) sekaligus. Jangan memberi **5 V** ke pin `3V3` MAX31865 atau ke modul ADXL345 3,3 V.

### B. Kabel 4-Core Shielded & Terminal J2/J3

Kabel sensor memakai **4-core shielded, 1–2 m**, masuk ke box melalui **gland PG7**. **J2** (box utama) dan **J3** (sensor box) adalah terminal **1×4 pitch 2,54 mm** dengan pinout yang sama:

| Pin | Sinyal | Warna Saran | Sambungan |
|:--:|:---|:---|:---|
| 1 | VCC | Merah | Rail **3,3 V** |
| 2 | GND | Hitam | **GND** + drain/shield (hanya di box utama) |
| 3 | SDA | Biru | **GPIO 10** |
| 4 | SCL | Hijau | **GPIO 14** |

Aturan EMI:

```
J2 pin 1 ──── VCC 3,3 V ──── J3 pin 1 ──── ADXL VCC
J2 pin 2 ──── GND ────────── J3 pin 2 ──── ADXL GND
J2 pin 3 ──── SDA ────────── J3 pin 3 ──── ADXL SDA
J2 pin 4 ──── SCL ────────── J3 pin 4 ──── ADXL SCL
Shield/drain ── GND (box utama)     [di sensor box: dipotong & diisolasi]
```

- **Shield/drain dibumikan hanya di box utama**, ikut J2 pin 2. Di sensor box, shield **dipotong dan diisolasi** — jangan dibumikan di kedua ujung.
- Di sensor box: `CS` diikat ke **3V3**, `SDO` diikat ke **GND** (alamat `0x53`), `INT1`/`INT2` **NC**, dan **C3 100 nF** dipasang langsung antara VCC–GND modul.
- Jangan merutekan kabel sejajar kabel motor spindle/VFD. Beri jarak ≥ 10 cm; jika terpaksa menyeberang, lakukan tegak lurus (90°).
- Mulai I2C di **100 kHz**; setelah stabil naikkan ke **200 kHz**, lalu **400 kHz**.

### C. Terminal PT100 3-Wire

Terminal PT100 berada di modul MAX31865, dengan urutan **`F+` · `RTD+` · `RTD-` · `F-`**:

| Terminal | Kabel PT100 | Keterangan |
|:---|:---|:---|
| `F+` | **Merah 1** | Salah satu dari dua kabel merah (ujung elemen yang sama) |
| `RTD+` | **Merah 2** | Pasangan merah; urutan merah 1/2 bebas |
| `RTD-` | **Biru** | Kabel tunggal dari ujung elemen yang lain |
| `F-` | — | **Jumper ke `RTD-`** |

- Dua kabel merah berada di **ujung elemen yang sama**. Ukur dengan multimeter: merah–merah ≈ 0–2 $\Omega$, merah–biru ≈ 100–110 $\Omega$ pada suhu ruang.
- Pasang jumper/solder pad modul pada posisi **3-wire**; firmware memakai `MAX31865_3WIRE`.
- Modul memakai **RREF 130 $\Omega$** (marking resistor `1300`) dan filter **50 Hz**.
- Jangan memakai mode 4-wire; hasil pembacaan akan salah.
