// A5: ESP32 + INA219 bench node. Posts 1 Hz batches + heartbeat, RAM ring buffer, backfill on reconnect.
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_INA219.h>
#include <time.h>
#include "secrets.h"

const int RING = 600, BATCH = 50, LED_G = 25, LED_R = 26;

struct Rd { uint32_t seq; int64_t ts; float mw, v, i; };
Rd ring_[RING]; int head_ = 0, count_ = 0;
uint32_t bootId, seq_ = 0, ms0 = 0, lastSync = 0, lastRecon = 0; int64_t epoch0 = 0;
Adafruit_INA219 ina;

int64_t nowMs() { return epoch0 ? epoch0 + (millis() - ms0) : 0; }   // 0 = unsynced

void syncTime() {
  configTime(0, 0, "pool.ntp.org");            // UTC epoch; no offset needed for ts
  struct tm t;
  if (getLocalTime(&t, 3000)) { time_t s; time(&s); epoch0 = (int64_t)s * 1000; ms0 = millis(); }
}

void push(Rd r) {
  if (count_ == RING) { head_ = (head_ + 1) % RING; count_--; }      // drop oldest
  ring_[(head_ + count_) % RING] = r; count_++;
}

void addAuthHeader(HTTPClient& h) {
  if (INGEST_TOKEN[0] != '\0') {
    h.addHeader("X-Ingest-Token", INGEST_TOKEN);
  }
}

void sendHeartbeat() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient h;
  h.begin(String(SERVER_BASE) + "/api/heartbeat");
  h.addHeader("Content-Type", "application/json");
  addAuthHeader(h);
  h.setTimeout(1000);
  h.POST("{\"gateway_id\":\"gw-bench-01\",\"asset_id\":\"BENCH-01\",\"ts\":" + String((long long)nowMs()) + "}");
  h.end();
}

bool flushBatch() {
  if (WiFi.status() != WL_CONNECTED || count_ == 0) return false;
  int n = min(BATCH, count_);
  String b = "{\"gateway_id\":\"gw-bench-01\",\"boot_id\":\"" + String(bootId, HEX) + "\",\"readings\":[";
  for (int k = 0; k < n; k++) {
    Rd& r = ring_[(head_ + k) % RING];
    if (k) b += ",";
    b += "{\"asset_id\":\"BENCH-01\",\"seq\":" + String(r.seq) + ",\"ts\":" + String((long long)r.ts) +
         ",\"value\":" + String(r.mw, 1) + ",\"unit\":\"mW\",\"tag\":\"MEASURED\",\"q\":\"good\"," +
         "\"extra\":{\"v_V\":" + String(r.v, 3) + ",\"i_mA\":" + String(r.i, 1) + "}}";
  }
  b += "]}";
  HTTPClient h;
  h.begin(String(SERVER_BASE) + "/ingest");
  h.addHeader("Content-Type", "application/json");
  addAuthHeader(h);
  h.setTimeout(2000);
  int code = h.POST(b);
  h.end();
  if (code == 200) { head_ = (head_ + n) % RING; count_ -= n; return true; }   // delete after 200
  return false;
}

void setup() {
  Serial.begin(115200); pinMode(LED_G, OUTPUT); pinMode(LED_R, OUTPUT);
  bootId = esp_random(); Wire.begin(21, 22);
  if (!ina.begin()) { while (1) { digitalWrite(LED_R, !digitalRead(LED_R)); delay(150); } }
  ina.setCalibration_16V_400mA();
  WiFi.begin(SSID, PASS); uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 10000) delay(200);
  if (WiFi.status() == WL_CONNECTED) syncTime();
}

void loop() {
  static uint32_t last = 0;
  if (millis() - last < 1000) return;
  last = millis();
  float v = ina.getBusVoltage_V(), i = ina.getCurrent_mA();
  push({seq_++, nowMs(), v * i, v, i});                               // V x mA = mW
  if (WiFi.status() != WL_CONNECTED && millis() - lastRecon > 5000) { WiFi.reconnect(); lastRecon = millis(); }
  if (epoch0 == 0 && WiFi.status() == WL_CONNECTED && millis() - lastSync > 10000) { syncTime(); lastSync = millis(); }
  bool ok = flushBatch();
  sendHeartbeat();
  digitalWrite(LED_G, WiFi.status() == WL_CONNECTED);
  digitalWrite(LED_R, !ok && count_ > 5);
  Serial.printf("V=%.3f I=%.1fmA P=%.1fmW buf=%d\n", v, i, v * i, count_);
}
// Verify V and I against a multimeter before trusting the calibration.
