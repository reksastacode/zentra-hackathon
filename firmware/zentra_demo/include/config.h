// ZENTRA demo firmware configuration. Edit this file before flashing.
#pragma once

// ============================================================
// ISI SEBELUM FLASH. File ini ikut dibagikan, jadi jangan
// menaruh kredensial asli di sini untuk repo publik.
// ============================================================
// Nama dan password hotspot yang dipakai ESP32.
#define ZENTRA_WIFI_SSID "GANTI_SSID_HOTSPOT"
#define ZENTRA_WIFI_PASS "GANTI_PASSWORD_HOTSPOT"

// IP PC yang menjalankan Mosquitto. Cek dengan `ipconfig`.
// - Hotspot HP              : IP Wi-Fi PC, misalnya 192.168.43.100
// - Windows Mobile Hotspot  : biasanya 192.168.137.1
// - Router                  : IP LAN PC, misalnya 192.168.1.10
#define ZENTRA_MQTT_HOST "GANTI_IP_PC"
#define ZENTRA_MQTT_PORT 1883

// --- Identity ---
#define ZENTRA_MACHINE_ID "lathe-01"
#define ZENTRA_MACHINE_NAME "Lathe 01"
#define ZENTRA_FW_VERSION "zentra-demo-0.1.0"

// --- Rev 1.3 wiring ---
#define PIN_I2C_SDA 10
#define PIN_I2C_SCL 14
#define PIN_MAX_CS 9
#define PIN_MAX_SCK 12
#define PIN_MAX_MISO 13
#define PIN_MAX_MOSI 11

// Adafruit PT100 breakout ships with 430 ohm. If yours has 130 ohm,
// change this and re-check the reading against a known thermometer.
#define PT100_RREF 130.0f
#define PT100_RNOMINAL 100.0f

// --- Signal chain ---
#define SAMPLE_RATE_HZ 1000
#define WINDOW_SIZE 512
#define WINDOW_STRIDE 256
#define ADXL_ODR_HZ 1600
#define ADXL_SCALE_G 0.0039f
#define STANDBY_RMS_G 0.08f

// --- Calibration ---
#define CALIB_SECONDS 120
#define CALIB_MAX_SAMPLES 600
