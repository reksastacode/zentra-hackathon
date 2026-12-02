# ZENTRA Sensor Test — MAX31865 + PT100 + ADXL345 I2C

Sketch: `zentra_sensor_test.ino`

Board: **ESP32-S3 DevKitC-1 N16R8**

FQBN compile yang dipakai:

```
esp32:esp32:esp32s3:FlashMode=qio,PSRAM=opi
```

> Jangan memakai `FlashMode=opi,PSRAM=disabled`; kombinasi itu menghasilkan
> `build.memory_type=opi_qspi` yang tidak tersedia di `esp32s3-libs` 3.3.12.

## Pinout

| Fungsi | GPIO | Catatan |
|:--|:--:|:--|
| MAX31865 `CLK` | 12 | Hardware SPI |
| MAX31865 `SDI` | 11 | Hardware SPI |
| MAX31865 `SDO` | 13 | Hardware SPI |
| MAX31865 `CS` | 9 | Manual CS |
| ADXL345 `SDA` | 10 | I2C, pull-up 2k ke 3V3 |
| ADXL345 `SCL` | 14 | I2C, pull-up 2k ke 3V3 |
| ADXL345 `CS` | 3V3 | Mode I2C |
| ADXL345 `SDO` | GND | Alamat `0x53` |

`SPI.begin()` dipanggil eksplisit dengan CS = GPIO9. Ini penting karena pin
`SS` default ESP32-S3 adalah GPIO10 — pin yang dipakai sebagai SDA.

## PT100 3-wire (2 merah + 1 biru)

Urutan terminal MAX31865: **`F+` · `RTD+` · `RTD-` · `F-`**

| Terminal MAX31865 | Kabel PT100 | Keterangan |
|:--|:--|:--|
| `F+` | Merah 1 | Salah satu ujung elemen |
| `RTD+` | Merah 2 | Pasangan merah yang sama |
| `RTD-` | Biru | Ujung elemen yang lain |
| `F-` | — | **Jumper ke `RTD-`** |

- Dua merah berada di ujung elemen yang sama. Ukur: merah–merah ≈ 0–2 Ω,
  merah–biru ≈ 100–110 Ω pada suhu ruang.
- Pasang jumper/solder pad modul pada posisi **3-wire**.
- Firmware memakai `MAX31865_3WIRE`.
- Jangan pakai mode 4-wire; hasilnya akan salah.

## Topologi sensor box ADXL

```
J3-1 VCC ──┬──────────────── ADXL VCC
           ├── C3 100nF ──── ADXL GND
           └── jumper ────── ADXL CS

J3-2 GND ──┬──────────────── ADXL GND
           └── jumper ────── ADXL SDO

J3-3 SDA ─────────────────── ADXL SDA

J3-4 SCL ─────────────────── ADXL SCL
```

- J3 = terminal 1×4 di sensor box.
- C3 = 100 nF keramik (104), dipasang dekat VCC/GND modul.
- Shield kabel dipotong dan diisolasi di sisi sensor; dibumikan hanya di box utama.
- `INT1`/`INT2` tidak dipakai.

## Perintah Serial (115200)

| Tombol | Fungsi |
|:--:|:--|
| `h` | Tampilkan bantuan |
| `s` | Scan bus I2C |
| `i` | Baca DEVID ADXL345 |
| `m` | Baca MAX31865/PT100 |
| `a` | Baca ADXL345 |
| `t` | Uji 100/200/400 kHz, 200 transaksi |
| `p` | Pause/resume streaming |
| `1` | Set I2C 100 kHz |
| `2` | Set I2C 200 kHz |
| `3` | Set I2C 400 kHz |

Default: streaming ON — MAX setiap 1 detik, ADXL setiap 250 ms.

## Output yang diharapkan

```
=== ZENTRA Stage 1: MAX31865 + PT100 + ADXL345 I2C ===
MAX31865: OK (3-wire, filter 50 Hz)
ADXL: DEVID = 0xE5
ADXL345: OK
...
MAX: RTD= 8123  R130=  32.24 ohm  T130= -176.xx C  |  R430= 106.64 ohm  T430=  16.9 C
ADXL: X=+0.012  Y=-0.004  Z=+1.001 g  |a|=1.001 g
```

`T130` dan `T430` dicetak bersamaan untuk membantu menentukan nilai RREF
fisik modul. Pilih salah satu yang masuk akal pada suhu ruang; jika modul
memakai 430 Ω, `T430` yang benar. Jika modul memakai 130 Ω, `T130` yang benar.

## Troubleshooting

| Gejala | Cek |
|:--|:--|
| `DEVID` gagal | CS modul harus 3,3 V; SDO harus 0 V |
| Scanner menemukan `0x54` | SDO masih HIGH; pindahkan jumper ke GND |
| `T130`/`T430` ekstrem | Jumper 3-wire, RREF fisik, atau kabel PT100 |
| Fault `RTDIN- low` | `RTD-`–`F-` belum terhubung |
| I2C error di 400 kHz | Pull-up, panjang kabel, atau ground shield |
