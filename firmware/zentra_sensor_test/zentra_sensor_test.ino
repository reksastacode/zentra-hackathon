/*
  ZENTRA Stage 1 — Tes gabungan MAX31865 + PT100 dan ADXL345 I2C
  Board: ESP32-S3 DevKitC-1 N16R8

  MAX31865 (SPI):
    CLK  -> GPIO12
    SDI  -> GPIO11
    SDO  -> GPIO13
    CS   -> GPIO9
    GND  -> GND
    Daya : 3,3 V ke pin 3V3; VIN = NC
           Jangan memberi 5 V ke VIN saat 3V3 terhubung.

  PT100 3-wire:
    Merah 1 -> F+
    Merah 2 -> RTD+
    Biru    -> RTD-
    F-      -> jumper ke RTD-

  ADXL345 (I2C):
    VCC -> 3.3V
    GND -> GND
    SDA -> GPIO10
    SCL -> GPIO14
    CS  -> 3.3V
    SDO -> GND
    INT1/INT2 -> NC

  Serial 115200
  Perintah:
    h = help          s = scan I2C
    i = DEVID         m = baca MAX/PT100
    a = baca ADXL     t = uji 100/200/400 kHz
    p = pause stream  1/2/3 = set clock 100/200/400 kHz
*/

#include <SPI.h>
#include <Wire.h>
#include <Adafruit_MAX31865.h>

// ---------------- MAX31865 ----------------
static const int PIN_MAX_CS   = 9;
static const int PIN_MAX_SCK  = 12;
static const int PIN_MAX_MISO = 13;
static const int PIN_MAX_MOSI = 11;

static const float RNOMINAL = 100.0f;
static const float RREF_130 = 130.0f;
static const float RREF_430 = 430.0f;

// Pakai hardware SPI. SPI.begin() dipanggil eksplisit di setup() dengan
// CS = GPIO9 supaya pin SS default (GPIO10, dipakai sebagai SDA) tidak disentuh.
Adafruit_MAX31865 max31865(PIN_MAX_CS);
bool maxOk = false;

// ---------------- ADXL345 ----------------
static const int PIN_SDA = 10;
static const int PIN_SCL = 14;
static const uint8_t ADXL_ADDR  = 0x53;
static const uint8_t ADXL_DEVID = 0xE5;

static uint32_t i2cClock = 100000;
static bool adxlOk = false;
static bool streaming = true;
static uint32_t lastMax = 0;
static uint32_t lastAdxl = 0;
static uint32_t i2cErrors = 0;

// ---------------- MAX31865 ----------------
void printFault(uint8_t fault) {
  if (fault == 0) return;
  Serial.printf("  FAULT 0x%02X:\n", (unsigned)fault);
  if (fault & MAX31865_FAULT_HIGHTHRESH) Serial.println("    RTD high threshold");
  if (fault & MAX31865_FAULT_LOWTHRESH)  Serial.println("    RTD low threshold");
  if (fault & MAX31865_FAULT_REFINLOW)   Serial.println("    REFIN- low");
  if (fault & MAX31865_FAULT_REFINHIGH)  Serial.println("    REFIN- high");
  if (fault & MAX31865_FAULT_RTDINLOW)   Serial.println("    RTDIN- low (cek RTD-/F-/jumper)");
  if (fault & MAX31865_FAULT_OVUV)       Serial.println("    over/under voltage");
}

void readMAX() {
  uint16_t rtd = max31865.readRTD();

  float r130 = (float)rtd / 32768.0f * RREF_130;
  float r430 = (float)rtd / 32768.0f * RREF_430;
  float t130 = max31865.calculateTemperature(rtd, RNOMINAL, RREF_130);
  float t430 = max31865.calculateTemperature(rtd, RNOMINAL, RREF_430);

  Serial.printf("MAX: RTD=%5u  R130=%7.2f ohm  T130=%7.2f C  |  R430=%7.2f ohm  T430=%7.2f C\n",
                (unsigned)rtd, r130, t130, r430, t430);

  printFault(max31865.readFault());
}

// ---------------- ADXL345 ----------------
bool adxlWrite(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(ADXL_ADDR);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool adxlRead(uint8_t reg, uint8_t *data, uint8_t len) {
  Wire.beginTransmission(ADXL_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(ADXL_ADDR, len) != len) return false;
  for (uint8_t i = 0; i < len; i++) data[i] = Wire.read();
  return true;
}

bool setupADXL() {
  uint8_t id = 0;
  if (!adxlRead(0x00, &id, 1)) {
    Serial.println("ADXL: gagal baca DEVID");
    return false;
  }
  Serial.printf("ADXL: DEVID = 0x%02X\n", (unsigned)id);
  if (id != ADXL_DEVID) {
    Serial.println("ADXL: DEVID bukan 0xE5");
    return false;
  }

  if (!adxlWrite(0x2D, 0x00)) return false;  // standby
  if (!adxlWrite(0x31, 0x0B)) return false;  // full resolution, +/-16g
  if (!adxlWrite(0x2C, 0x0A)) return false;  // 100 Hz
  if (!adxlWrite(0x2D, 0x08)) return false;  // measure
  delay(10);
  return true;
}

void readADXL() {
  uint8_t buf[6];
  if (!adxlRead(0x32, buf, 6)) {
    i2cErrors++;
    Serial.printf("ADXL: baca gagal (total error %lu)\n", (unsigned long)i2cErrors);
    return;
  }

  int16_t x = (int16_t)((buf[1] << 8) | buf[0]);
  int16_t y = (int16_t)((buf[3] << 8) | buf[2]);
  int16_t z = (int16_t)((buf[5] << 8) | buf[4]);

  float xg = x * 0.0039f;
  float yg = y * 0.0039f;
  float zg = z * 0.0039f;
  float mag = sqrtf(xg * xg + yg * yg + zg * zg);

  Serial.printf("ADXL: X=%+.3f  Y=%+.3f  Z=%+.3f g  |a|=%.3f g\n",
                xg, yg, zg, mag);
}

// ---------------- I2C ----------------
void setClock(uint32_t hz) {
  i2cClock = hz;
  Wire.setClock(hz);
  Serial.printf("I2C clock = %lu Hz\n", (unsigned long)hz);
}

void scanBus() {
  Serial.println("Scan I2C...");
  uint8_t found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  0x%02X\n", (unsigned)addr);
      found++;
    }
  }
  if (!found) Serial.println("  tidak ada device");
}

void testI2C() {
  const uint32_t speeds[3] = {100000, 200000, 400000};
  Serial.println("Uji I2C: 200 baca 6 byte per kecepatan");

  for (uint8_t i = 0; i < 3; i++) {
    Wire.setClock(speeds[i]);
    delay(5);

    uint16_t errors = 0;
    uint32_t start = micros();

    for (uint16_t n = 0; n < 200; n++) {
      uint8_t buf[6];
      if (!adxlRead(0x32, buf, 6)) errors++;
    }

    uint32_t elapsed = micros() - start;
    Serial.printf("  %6lu Hz: %3u/200 error, %8lu us\n",
                  (unsigned long)speeds[i], (unsigned)errors,
                  (unsigned long)elapsed);
  }

  Wire.setClock(i2cClock);
}

void printHelp() {
  Serial.println("Perintah:");
  Serial.println("  h  help");
  Serial.println("  s  scan I2C");
  Serial.println("  i  baca DEVID ADXL");
  Serial.println("  m  baca MAX/PT100");
  Serial.println("  a  baca ADXL");
  Serial.println("  t  uji 100/200/400 kHz");
  Serial.println("  p  pause/resume stream");
  Serial.println("  1/2/3  set clock 100/200/400 kHz");
}

// ---------------- Setup / Loop ----------------
void setup() {
  Serial.begin(115200);
  delay(1500);

  Serial.println();
  Serial.println("=== ZENTRA Stage 1: MAX31865 + PT100 + ADXL345 I2C ===");

  // Pasang pin SPI eksplisit; jangan biarkan SS default GPIO10 dipakai.
  SPI.begin(PIN_MAX_SCK, PIN_MAX_MISO, PIN_MAX_MOSI, PIN_MAX_CS);
  maxOk = max31865.begin(MAX31865_3WIRE);
  max31865.enable50Hz(true);
  Serial.printf("MAX31865: %s (3-wire, filter 50 Hz)\n", maxOk ? "OK" : "GAGAL");

  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(i2cClock);
  delay(50);

  adxlOk = setupADXL();
  Serial.printf("ADXL345: %s\n", adxlOk ? "OK" : "GAGAL");

  printHelp();
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    switch (c) {
      case 'h': printHelp(); break;
      case 's': scanBus(); break;
      case 'i': {
        uint8_t id = 0;
        if (adxlRead(0x00, &id, 1))
          Serial.printf("DEVID = 0x%02X\n", (unsigned)id);
        else
          Serial.println("Gagal baca DEVID");
        break;
      }
      case 'm': readMAX(); break;
      case 'a': readADXL(); break;
      case 't': testI2C(); break;
      case 'p':
        streaming = !streaming;
        Serial.printf("Stream %s\n", streaming ? "ON" : "OFF");
        break;
      case '1': setClock(100000); break;
      case '2': setClock(200000); break;
      case '3': setClock(400000); break;
      default: break;
    }
  }

  if (!streaming) return;

  uint32_t now = millis();
  if (now - lastMax >= 1000) {
    lastMax = now;
    readMAX();
  }
  if (now - lastAdxl >= 250) {
    lastAdxl = now;
    readADXL();
  }
}
