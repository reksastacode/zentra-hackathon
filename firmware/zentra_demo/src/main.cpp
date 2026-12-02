/*
 * ZENTRA demo firmware - ESP32-S3 + ADXL345 (I2C) + MAX31865/PT100.
 *
 * Acquisition : ADXL345 FIFO at 1600 Hz, polyphase 5/8 to 1000 Hz, 5 Hz HPF.
 * Model       : 60 features -> scaler -> PCA reconstruction (K=5), provisional.
 * Publish     : MQTT 1 Hz telemetry + 1 Hz waveform, retained status + LWT.
 * Calibration : send 'c' on serial for 120 s of quiet running, 'r' to erase.
 */

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <Adafruit_MAX31865.h>
#include <mbedtls/base64.h>
#include <esp_random.h>
#include <time.h>
#include <math.h>

#include "config.h"
#include "filters.h"
#include "feature_extractor.h"
#include "pca_baseline.h"
#include "scaler_params.h"

// ---------------------------------------------------------------------------
// Constants and state
// ---------------------------------------------------------------------------

static constexpr uint8_t ADXL_ADDR = 0x53;
static constexpr uint8_t ADXL_DEVID = 0xE5;
static constexpr uint8_t ADXL_REG_DEVID = 0x00;
static constexpr uint8_t ADXL_REG_BW_RATE = 0x2C;
static constexpr uint8_t ADXL_REG_POWER_CTL = 0x2D;
static constexpr uint8_t ADXL_REG_DATA_FORMAT = 0x31;
static constexpr uint8_t ADXL_REG_DATAX0 = 0x32;
static constexpr uint8_t ADXL_REG_FIFO_CTL = 0x38;
static constexpr uint8_t ADXL_REG_FIFO_STATUS = 0x39;

static constexpr uint32_t WINDOW_BYTES = FEATURE_WINDOW_SIZE * sizeof(float);
static constexpr int WINDOW_BUFFERS = 3;
static constexpr int PENDING_MAX = 60;
static constexpr int PENDING_LEN = 512;

struct Window {
    float x[FEATURE_WINDOW_SIZE];
    float y[FEATURE_WINDOW_SIZE];
    float z[FEATURE_WINDOW_SIZE];
    uint32_t id;
};

struct BiquadState {
    float z1;
    float z2;
};

struct Resampler {
    float hx[RESAMPLE_TAPS];
    float hy[RESAMPLE_TAPS];
    float hz[RESAMPLE_TAPS];
    uint32_t count;
    uint32_t nextOut;
    bool primed;
};

static Window s_windows[WINDOW_BUFFERS];
static QueueHandle_t s_queue = nullptr;
static uint32_t s_windowSeq = 0;
static uint32_t s_bufIndex = 0;
static volatile uint32_t s_droppedWindows = 0;
static volatile bool s_sensorOk = false;

static Resampler s_rs;
static BiquadState s_hpf[3][HPF_SECTIONS];
static float s_ringX[FEATURE_WINDOW_SIZE];
static float s_ringY[FEATURE_WINDOW_SIZE];
static float s_ringZ[FEATURE_WINDOW_SIZE];
static uint16_t s_ringIdx = 0;
static uint32_t s_newSamples = 0;
static uint32_t s_totalOut = 0;
static uint32_t s_warmup = 0;

static float s_waveX[FEATURE_WINDOW_SIZE];
static float s_waveY[FEATURE_WINDOW_SIZE];
static float s_waveZ[FEATURE_WINDOW_SIZE];
static bool s_waveValid = false;

static float s_score = 0.0f;
static float s_rms[3] = {0, 0, 0};
static float s_temp = NAN;
static uint8_t s_status = 0;  // 0 NORMAL, 1 ALERT, 2 DANGER
static uint32_t s_seq = 0;
static char s_bootId[9] = "00000000";

static float s_thrAlert = PCA_THRESHOLD_ALERT;
static float s_thrDanger = PCA_THRESHOLD_DANGER;
static bool s_bench = false;

static bool s_calibActive = false;
static uint32_t s_calibStart = 0;
static uint16_t s_calibCount = 0;
static float s_calibScores[CALIB_MAX_SAMPLES];

static uint8_t s_alertStreak = 0;
static uint8_t s_dangerStreak = 0;
static uint8_t s_healthyStreak = 0;

static Adafruit_MAX31865 s_max(PIN_MAX_CS);
static bool s_maxOk = false;
static Preferences s_prefs;

static WiFiClient s_wifiClient;
static PubSubClient s_mqtt(s_wifiClient);
static char s_topicTelemetry[64];
static char s_topicWaveform[64];
static char s_topicStatus[64];
static char s_clientId[48];
static char s_pending[PENDING_MAX][PENDING_LEN];
static uint8_t s_pendingHead = 0;
static uint8_t s_pendingCount = 0;

static uint32_t s_lastTelemetry = 0;
static uint32_t s_lastWifiAttempt = 0;
static uint32_t s_lastMqttAttempt = 0;
static uint32_t s_lastPrint = 0;
static bool s_wifiReported = false;

// Waveform publish buffers stay out of the 8 KB loop-task stack.
static int16_t s_waveRaw[FEATURE_WINDOW_SIZE * 3];
static char s_waveB64[4200];
static char s_waveJson[4600];

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

static const char* statusName(uint8_t status) {
    if (status == 1) return "ALERT";
    if (status == 2) return "DANGER";
    return "NORMAL";
}

static uint64_t deviceTsMs() {
    time_t now = time(nullptr);
    if (now < 1700000000) return 0;  // no NTP; the backend stamps it
    return (uint64_t)now * 1000ULL;
}

static void resetHysteresis() {
    s_alertStreak = 0;
    s_dangerStreak = 0;
    s_healthyStreak = 0;
    s_status = 0;
}

static void resetPipeline() {
    memset(&s_rs, 0, sizeof(s_rs));
    memset(s_hpf, 0, sizeof(s_hpf));
    s_ringIdx = 0;
    s_newSamples = 0;
    s_totalOut = 0;
    s_warmup = 0;
}

// ---------------------------------------------------------------------------
// ADXL345 I2C
// ---------------------------------------------------------------------------

static bool adxlWrite(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(ADXL_ADDR);
    Wire.write(reg);
    Wire.write(value);
    return Wire.endTransmission() == 0;
}

static bool adxlRead(uint8_t reg, uint8_t* data, uint8_t len) {
    Wire.beginTransmission(ADXL_ADDR);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(ADXL_ADDR, len) != len) return false;
    for (uint8_t i = 0; i < len; i++) data[i] = Wire.read();
    return true;
}

static bool adxlInit() {
    uint8_t id = 0;
    if (!adxlRead(ADXL_REG_DEVID, &id, 1) || id != ADXL_DEVID) return false;

    adxlWrite(ADXL_REG_POWER_CTL, 0x00);      // standby
    delay(5);
    adxlWrite(ADXL_REG_DATA_FORMAT, 0x0B);    // full resolution, +/-16 g
    adxlWrite(ADXL_REG_BW_RATE, 0x0F);        // 1600 Hz
    adxlWrite(ADXL_REG_FIFO_CTL, 0x00);       // bypass, flush
    delay(2);
    adxlWrite(ADXL_REG_FIFO_CTL, 0x80);       // stream
    adxlWrite(ADXL_REG_POWER_CTL, 0x08);      // measure
    delay(10);
    return true;
}

// ---------------------------------------------------------------------------
// Signal chain
// ---------------------------------------------------------------------------

static inline float biquad(float x, const float* c, BiquadState& s) {
    float y = c[0] * x + s.z1;
    s.z1 = c[1] * x - c[4] * y + s.z2;
    s.z2 = c[2] * x - c[5] * y;
    return y;
}

static void emitSample(float x, float y, float z) {
    for (int s = 0; s < HPF_SECTIONS; s++) {
        x = biquad(x, HPF_SOS[s], s_hpf[0][s]);
        y = biquad(y, HPF_SOS[s], s_hpf[1][s]);
        z = biquad(z, HPF_SOS[s], s_hpf[2][s]);
    }

    s_ringX[s_ringIdx] = x;
    s_ringY[s_ringIdx] = y;
    s_ringZ[s_ringIdx] = z;
    s_ringIdx = (s_ringIdx + 1) & (FEATURE_WINDOW_SIZE - 1);

    if (s_warmup < 1000) {  // let the high-pass settle
        s_warmup++;
        return;
    }

    s_totalOut++;
    if (s_totalOut < FEATURE_WINDOW_SIZE) return;

    s_newSamples++;
    if (s_newSamples < WINDOW_STRIDE) return;
    s_newSamples = 0;

    Window* w = &s_windows[s_bufIndex];
    s_bufIndex = (s_bufIndex + 1) % WINDOW_BUFFERS;
    for (int i = 0; i < FEATURE_WINDOW_SIZE; i++) {
        uint16_t idx = (s_ringIdx + i) & (FEATURE_WINDOW_SIZE - 1);
        w->x[i] = s_ringX[idx];
        w->y[i] = s_ringY[idx];
        w->z[i] = s_ringZ[idx];
    }
    w->id = ++s_windowSeq;
    if (xQueueSend(s_queue, &w, 0) != pdTRUE) s_droppedWindows++;
}

static void feedSample(int16_t ix, int16_t iy, int16_t iz) {
    const float gx = ix * ADXL_SCALE_G;
    const float gy = iy * ADXL_SCALE_G;
    const float gz = iz * ADXL_SCALE_G;

    s_rs.hx[s_rs.count & (RESAMPLE_TAPS - 1)] = gx;
    s_rs.hy[s_rs.count & (RESAMPLE_TAPS - 1)] = gy;
    s_rs.hz[s_rs.count & (RESAMPLE_TAPS - 1)] = gz;
    s_rs.count++;

    if (!s_rs.primed) {
        if (s_rs.count < RESAMPLE_TAPS) return;
        s_rs.primed = true;
        s_rs.nextOut = (uint32_t)((uint64_t)(s_rs.count - 1) * 5 / 8);
    }

    while (true) {
        const uint32_t p = (uint32_t)((3ULL * s_rs.nextOut) % RESAMPLE_PHASES);
        const int32_t base = (int32_t)((8LL * s_rs.nextOut - p) / 5);
        if (base >= (int32_t)s_rs.count) break;

        const float* c = &RESAMPLE_COEFFS[p * RESAMPLE_TAPS];
        float ox = 0.0f, oy = 0.0f, oz = 0.0f;
        for (int q = 0; q < RESAMPLE_TAPS; q++) {
            const uint16_t idx = (uint16_t)(base - q) & (RESAMPLE_TAPS - 1);
            ox += c[q] * s_rs.hx[idx];
            oy += c[q] * s_rs.hy[idx];
            oz += c[q] * s_rs.hz[idx];
        }
        s_rs.nextOut++;
        emitSample(ox, oy, oz);
    }
}

// ---------------------------------------------------------------------------
// Core 0: sensor acquisition
// ---------------------------------------------------------------------------

static void taskAcquire(void*) {
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
    Wire.setClock(400000);

    for (;;) {
        if (!adxlInit()) {
            s_sensorOk = false;
            Serial.println("[adxl] not found, retrying in 5 s");
            vTaskDelay(pdMS_TO_TICKS(5000));
            continue;
        }

        Serial.println("[adxl] FIFO stream at 1600 Hz");
        s_sensorOk = true;
        resetPipeline();

        uint8_t errors = 0;
        while (errors < 20) {
            uint8_t status = 0;
            if (!adxlRead(ADXL_REG_FIFO_STATUS, &status, 1)) {
                errors++;
                vTaskDelay(pdMS_TO_TICKS(2));
                continue;
            }
            errors = 0;

            uint8_t entries = status & 0x3F;
            if (entries == 0) {
                vTaskDelay(pdMS_TO_TICKS(2));
                continue;
            }
            if (entries >= 32) s_droppedWindows++;  // FIFO was full: oldest samples lost

            bool readErr = false;
            for (uint8_t i = 0; i < entries; i++) {
                uint8_t b[6];
                if (!adxlRead(ADXL_REG_DATAX0, b, 6)) {
                    readErr = true;
                    errors++;
                    break;
                }
                const int16_t x = (int16_t)((b[1] << 8) | b[0]);
                const int16_t y = (int16_t)((b[3] << 8) | b[2]);
                const int16_t z = (int16_t)((b[5] << 8) | b[4]);
                feedSample(x, y, z);
            }
            if (readErr) {
                vTaskDelay(pdMS_TO_TICKS(2));
                continue;
            }
            vTaskDelay(1);
        }

        s_sensorOk = false;
        Serial.println("[adxl] read errors, reinitialising");
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

// ---------------------------------------------------------------------------
// Model
// ---------------------------------------------------------------------------

static float pcaScore(const float* x) {
    float z[ZENTRA_PCA_K];
    for (int k = 0; k < ZENTRA_PCA_K; k++) {
        const float* comp = &PCA_COMPONENTS[k * ZENTRA_PCA_D];
        float acc = 0.0f;
        for (int d = 0; d < ZENTRA_PCA_D; d++) {
            acc += (x[d] - PCA_MEAN[d]) * comp[d];
        }
        z[k] = acc;
    }

    float err = 0.0f;
    for (int d = 0; d < ZENTRA_PCA_D; d++) {
        float xHat = 0.0f;
        for (int k = 0; k < ZENTRA_PCA_K; k++) {
            xHat += z[k] * PCA_COMPONENTS[k * ZENTRA_PCA_D + d];
        }
        const float diff = (x[d] - PCA_MEAN[d]) - xHat;
        err += diff * diff;
    }
    return err;
}

static uint8_t updateHysteresis(float score) {
    if (score >= s_thrDanger) {
        s_dangerStreak++;
        s_alertStreak++;
        s_healthyStreak = 0;
    } else if (score >= s_thrAlert) {
        s_dangerStreak = 0;
        s_alertStreak++;
        s_healthyStreak = 0;
    } else {
        s_dangerStreak = 0;
        s_alertStreak = 0;
        s_healthyStreak++;
    }

    if (s_status == 0) {
        if (s_dangerStreak >= 2) s_status = 2;
        else if (s_alertStreak >= 3) s_status = 1;
    } else if (s_status == 1) {
        if (s_dangerStreak >= 2) s_status = 2;
        else if (s_healthyStreak >= 5) s_status = 0;
    } else {
        if (s_healthyStreak >= 10) s_status = 0;
        else if (s_healthyStreak >= 5) s_status = 1;
    }
    return s_status;
}

static void startCalibration() {
    if (s_calibActive) return;
    s_calibActive = true;
    s_calibStart = millis();
    s_calibCount = 0;
    Serial.printf("[calib] collecting %d s of quiet running; keep the spindle steady\n",
                  CALIB_SECONDS);
}

static int cmpFloat(const void* a, const void* b) {
    const float x = *(const float*)a;
    const float y = *(const float*)b;
    return (x > y) - (x < y);
}

static void finishCalibration() {
    s_calibActive = false;
    if (s_calibCount < 30) {
        Serial.printf("[calib] only %u samples, aborted\n", (unsigned)s_calibCount);
        return;
    }

    qsort(s_calibScores, s_calibCount, sizeof(float), cmpFloat);
    const float p99 = s_calibScores[(int)(0.99f * (s_calibCount - 1))];
    const float p999 = s_calibScores[s_calibCount - 1];
    float alert = p99 > 0.5f ? p99 : 0.5f;
    float danger = p999 > alert * 1.1f ? p999 : alert * 1.1f;

    s_thrAlert = alert;
    s_thrDanger = danger;
    s_bench = true;
    s_prefs.putFloat("thr_a", alert);
    s_prefs.putFloat("thr_d", danger);
    resetHysteresis();
    Serial.printf("[calib] done: alert=%.2f danger=%.2f from %u samples\n",
                  alert, danger, (unsigned)s_calibCount);
}

static void clearCalibration() {
    s_prefs.remove("thr_a");
    s_prefs.remove("thr_d");
    s_thrAlert = PCA_THRESHOLD_ALERT;
    s_thrDanger = PCA_THRESHOLD_DANGER;
    s_bench = false;
    resetHysteresis();
    Serial.println("[calib] erased; provisional thresholds restored");
}

static void drainWindows() {
    Window* w = nullptr;
    while (xQueueReceive(s_queue, &w, 0) == pdTRUE) {
        memcpy(s_waveX, w->x, WINDOW_BYTES);
        memcpy(s_waveY, w->y, WINDOW_BYTES);
        memcpy(s_waveZ, w->z, WINDOW_BYTES);
        s_waveValid = true;

        float raw[FEATURE_TOTAL_COUNT];
        float scaled[FEATURE_TOTAL_COUNT];
        feature_extractor_compute(w->x, w->y, w->z, raw);
        for (int i = 0; i < FEATURE_TOTAL_COUNT; i++) {
            scaled[i] = (raw[i] - SCALER_MEAN[i]) * SCALER_SCALE[i];
        }

        const float score = pcaScore(scaled);
        const float avgRms = (raw[0] + raw[20] + raw[40]) / 3.0f;
        s_rms[0] = raw[0];
        s_rms[1] = raw[20];
        s_rms[2] = raw[40];

        if (avgRms < STANDBY_RMS_G) {
            s_score = 0.0f;
            resetHysteresis();
        } else {
            s_score = score;
            updateHysteresis(score);
            if (s_calibActive && s_calibCount < CALIB_MAX_SAMPLES) {
                s_calibScores[s_calibCount++] = score;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Temperature
// ---------------------------------------------------------------------------

static void readTemperature() {
    if (!s_maxOk) {
        s_temp = NAN;
        return;
    }
    const uint16_t rtd = s_max.readRTD();
    const uint8_t fault = s_max.readFault();
    if (fault) {
        s_max.clearFault();
        s_temp = NAN;
        return;
    }
    if (rtd == 0 || rtd >= 32767) {
        s_temp = NAN;
        return;
    }
    s_temp = s_max.calculateTemperature(rtd, PT100_RNOMINAL, PT100_RREF);
}

// ---------------------------------------------------------------------------
// MQTT
// ---------------------------------------------------------------------------

static void queueTelemetry(const char* line) {
    if (s_pendingCount == PENDING_MAX) {
        s_pendingHead = (s_pendingHead + 1) % PENDING_MAX;
        s_pendingCount--;
    }
    const uint8_t slot = (s_pendingHead + s_pendingCount) % PENDING_MAX;
    strncpy(s_pending[slot], line, PENDING_LEN - 1);
    s_pending[slot][PENDING_LEN - 1] = '\0';
    s_pendingCount++;
}

static void flushPending() {
    while (s_pendingCount > 0) {
        if (!s_mqtt.publish(s_topicTelemetry, s_pending[s_pendingHead])) break;
        s_pendingHead = (s_pendingHead + 1) % PENDING_MAX;
        s_pendingCount--;
    }
}

static void publishTelemetry() {
    JsonDocument doc;
    doc["schema"] = 1;
    doc["machine_id"] = ZENTRA_MACHINE_ID;
    doc["name"] = ZENTRA_MACHINE_NAME;
    doc["boot_id"] = s_bootId;
    doc["seq"] = s_seq;
    doc["ts_device"] = deviceTsMs();
    doc["status"] = s_sensorOk ? statusName(s_status) : "UNKNOWN";
    doc["score"] = s_sensorOk ? s_score : 0.0f;
    doc["thr_alert"] = s_thrAlert;
    doc["thr_danger"] = s_thrDanger;
    JsonObject rms = doc["rms_g"].to<JsonObject>();
    rms["x"] = s_sensorOk ? s_rms[0] : 0.0f;
    rms["y"] = s_sensorOk ? s_rms[1] : 0.0f;
    rms["z"] = s_sensorOk ? s_rms[2] : 0.0f;
    if (isnan(s_temp)) {
        doc["temp_c"] = nullptr;
    } else {
        doc["temp_c"] = s_temp;
    }
    doc["rssi"] = WiFi.RSSI();
    doc["uptime_s"] = millis() / 1000;
    doc["dropped"] = s_droppedWindows;
    doc["calib"] = s_bench ? "bench" : "provisional";
    doc["fw"] = ZENTRA_FW_VERSION;

    char line[PENDING_LEN];
    const size_t len = serializeJson(doc, line, sizeof(line));
    if (len == 0) return;
    s_seq++;

    if (s_mqtt.connected()) {
        if (!s_mqtt.publish(s_topicTelemetry, line)) queueTelemetry(line);
    } else {
        queueTelemetry(line);
    }
}

static void publishWaveform() {
    if (!s_waveValid || !s_sensorOk || !s_mqtt.connected()) return;

    for (int i = 0; i < FEATURE_WINDOW_SIZE; i++) {
        s_waveRaw[i * 3 + 0] = (int16_t)lrintf(s_waveX[i] / ADXL_SCALE_G);
        s_waveRaw[i * 3 + 1] = (int16_t)lrintf(s_waveY[i] / ADXL_SCALE_G);
        s_waveRaw[i * 3 + 2] = (int16_t)lrintf(s_waveZ[i] / ADXL_SCALE_G);
    }

    size_t b64Len = 0;
    if (mbedtls_base64_encode((unsigned char*)s_waveB64, sizeof(s_waveB64), &b64Len,
                              (const unsigned char*)s_waveRaw, sizeof(s_waveRaw)) != 0) {
        return;
    }
    s_waveB64[b64Len] = '\0';

    JsonDocument doc;
    doc["schema"] = 1;
    doc["machine_id"] = ZENTRA_MACHINE_ID;
    doc["ts_device"] = deviceTsMs();
    doc["status"] = statusName(s_status);
    doc["fs"] = SAMPLE_RATE_HZ;
    doc["n"] = FEATURE_WINDOW_SIZE;
    doc["scale_g"] = ADXL_SCALE_G;
    doc["encoding"] = "int16le_b64";
    doc["data"] = s_waveB64;

    const size_t len = serializeJson(doc, s_waveJson, sizeof(s_waveJson));
    if (len == 0) return;
    s_mqtt.publish(s_topicWaveform, s_waveJson);
}

static void ensureWifi() {
    if (WiFi.status() == WL_CONNECTED) {
        if (!s_wifiReported) {
            s_wifiReported = true;
            Serial.printf("[wifi] %s  ip=%s  rssi=%d\n", ZENTRA_WIFI_SSID,
                          WiFi.localIP().toString().c_str(), WiFi.RSSI());
            configTime(0, 0, "pool.ntp.org", "time.google.com");
        }
        return;
    }

    s_wifiReported = false;
    if (millis() - s_lastWifiAttempt < 10000) return;
    s_lastWifiAttempt = millis();
    Serial.printf("[wifi] connecting to %s\n", ZENTRA_WIFI_SSID);
    WiFi.disconnect();
    WiFi.begin(ZENTRA_WIFI_SSID, ZENTRA_WIFI_PASS);
}

static void ensureMqtt() {
    if (WiFi.status() != WL_CONNECTED || s_mqtt.connected()) return;
    if (millis() - s_lastMqttAttempt < 5000) return;
    s_lastMqttAttempt = millis();

    char will[160];
    snprintf(will, sizeof(will),
             "{\"schema\":1,\"machine_id\":\"%s\",\"online\":false}", ZENTRA_MACHINE_ID);

    Serial.printf("[mqtt] connecting to %s:%d\n", ZENTRA_MQTT_HOST, ZENTRA_MQTT_PORT);
    if (!s_mqtt.connect(s_clientId, nullptr, nullptr, s_topicStatus, 1, true, will)) {
        Serial.printf("[mqtt] failed, state=%d\n", s_mqtt.state());
        return;
    }

    char online[200];
    snprintf(online, sizeof(online),
             "{\"schema\":1,\"machine_id\":\"%s\",\"name\":\"%s\",\"online\":true,"
             "\"fw\":\"%s\",\"calib\":\"%s\"}",
             ZENTRA_MACHINE_ID, ZENTRA_MACHINE_NAME, ZENTRA_FW_VERSION,
             s_bench ? "bench" : "provisional");
    s_mqtt.publish(s_topicStatus, online, true);
    flushPending();
    Serial.println("[mqtt] connected");
}

// ---------------------------------------------------------------------------
// Setup / loop
// ---------------------------------------------------------------------------

static void loadCalibration() {
    if (!s_prefs.isKey("thr_a") || !s_prefs.isKey("thr_d")) return;
    const float a = s_prefs.getFloat("thr_a", PCA_THRESHOLD_ALERT);
    const float d = s_prefs.getFloat("thr_d", PCA_THRESHOLD_DANGER);
    if (a > 0.0f && d > a) {
        s_thrAlert = a;
        s_thrDanger = d;
        s_bench = true;
    }
}

static void printInfo() {
    Serial.printf("[state] score=%.1f thr=%.1f/%.1f status=%s rms=%.3f/%.3f/%.3f "
                  "temp=%.1f calib=%s dropped=%u queued=%u\n",
                  s_score, s_thrAlert, s_thrDanger, statusName(s_status),
                  s_rms[0], s_rms[1], s_rms[2], s_temp,
                  s_bench ? "bench" : "provisional",
                  (unsigned)s_droppedWindows, (unsigned)s_pendingCount);
}

void setup() {
    Serial.begin(115200);
    delay(1500);

    snprintf(s_bootId, sizeof(s_bootId), "%08x", (unsigned)esp_random());
    snprintf(s_topicTelemetry, sizeof(s_topicTelemetry), "zentra/%s/telemetry",
             ZENTRA_MACHINE_ID);
    snprintf(s_topicWaveform, sizeof(s_topicWaveform), "zentra/%s/waveform",
             ZENTRA_MACHINE_ID);
    snprintf(s_topicStatus, sizeof(s_topicStatus), "zentra/%s/status", ZENTRA_MACHINE_ID);
    snprintf(s_clientId, sizeof(s_clientId), "zentra-%s-%s", ZENTRA_MACHINE_ID, s_bootId);

    Serial.println("\n=== ZENTRA demo firmware ===");
    Serial.printf("machine=%s boot=%s fw=%s\n", ZENTRA_MACHINE_ID, s_bootId,
                  ZENTRA_FW_VERSION);

    s_prefs.begin("zentra", false);
    loadCalibration();

    feature_extractor_init();

    SPI.begin(PIN_MAX_SCK, PIN_MAX_MISO, PIN_MAX_MOSI, PIN_MAX_CS);
    s_maxOk = s_max.begin(MAX31865_3WIRE);
    if (s_maxOk) s_max.enable50Hz(true);
    Serial.printf("[max31865] %s (RREF=%.0f ohm)\n", s_maxOk ? "ok" : "FAILED",
                  PT100_RREF);

    s_queue = xQueueCreate(2, sizeof(Window*));
    if (!s_queue) {
        Serial.println("[fatal] queue allocation failed");
        return;
    }

    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(true);
    WiFi.begin(ZENTRA_WIFI_SSID, ZENTRA_WIFI_PASS);
    s_lastWifiAttempt = millis();

    s_mqtt.setServer(ZENTRA_MQTT_HOST, ZENTRA_MQTT_PORT);
    s_mqtt.setBufferSize(6144);
    s_mqtt.setKeepAlive(30);
    s_mqtt.setSocketTimeout(5);

    xTaskCreatePinnedToCore(taskAcquire, "zentra-acq", 8192, nullptr, 5, nullptr, 0);

    Serial.printf("[cfg] %d Hz window %d stride %d, MQTT %s:%d\n", SAMPLE_RATE_HZ,
                  FEATURE_WINDOW_SIZE, WINDOW_STRIDE, ZENTRA_MQTT_HOST,
                  ZENTRA_MQTT_PORT);
    Serial.println("[cmd] c=calibrate 120 s, r=erase calibration, i=state");
}

void loop() {
    ensureWifi();
    ensureMqtt();
    s_mqtt.loop();
    drainWindows();

    while (Serial.available()) {
        const char c = (char)Serial.read();
        if (c == 'c') startCalibration();
        else if (c == 'r') clearCalibration();
        else if (c == 'i') printInfo();
    }

    if (s_calibActive && millis() - s_calibStart >= CALIB_SECONDS * 1000UL) {
        finishCalibration();
    }

    const uint32_t now = millis();
    if (now - s_lastTelemetry >= 1000) {
        s_lastTelemetry += 1000;
        if (now - s_lastTelemetry > 2000) s_lastTelemetry = now;  // recover from a stall
        readTemperature();
        publishTelemetry();
        publishWaveform();
    }

    if (now - s_lastPrint >= 5000) {
        s_lastPrint = now;
        printInfo();
    }

    delay(2);
}
