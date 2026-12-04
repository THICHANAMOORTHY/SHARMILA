/**
 * BatteryChain AI - ESP32 WROOM-32 Telemetry & Edge Node Firmware
 * Hardware: Protected 7.4V 2200mAh 2S Li-ion + INA219 + DS18B20 + SHT31 +
 *           EM-18 125kHz RFID + SSD1306 OLED + Buzzer + TB6612FNG DC Motor Driver
 *
 * Safety: Physical BMS/protection board remains the primary electrical cutoff.
 *         Do NOT expose remote motor-control endpoints.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <esp_task_wdt.h>
#include <time.h>

#include <Adafruit_INA219.h>
#include <Adafruit_SHT31.h>
#include <Adafruit_SSD1306.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ArduinoJson.h>

#if __has_include("secrets.h")
  #include "secrets.h"
#else
  #include "secrets.h.example"
#endif

// Pin Mapping (Section 12)
static constexpr int PIN_I2C_SDA = 21;
static constexpr int PIN_I2C_SCL = 22;
static constexpr int PIN_RFID_RX = 16; // Use 5V->3.3V level shifter from EM-18 TX
static constexpr int PIN_DS18B20 = 4;  // 4.7k pull-up to 3.3V
static constexpr int PIN_IR_SENSOR = 27;
static constexpr int PIN_BUZZER = 26;
static constexpr int PIN_MOTOR_AIN1 = 18;
static constexpr int PIN_MOTOR_AIN2 = 19;
static constexpr int PIN_MOTOR_PWM = 25;
static constexpr int PIN_MOTOR_STBY = 23;

static constexpr uint32_t WDT_TIMEOUT_SEC = 30;
static constexpr size_t RING_BUFFER_CAP = 32;

struct TelemetrySample {
  char message_id[48];
  char timestamp[32];
  float voltage_v;
  float current_a;
  float batt_temp_c;
  float ambient_temp_c;
  float humidity_pct;
  bool valid_ina;
  bool valid_ds18b20;
  bool valid_sht31;
  char motor_status[16];
};

Adafruit_INA219 ina219;
Adafruit_SHT31 sht31 = Adafruit_SHT31();
Adafruit_SSD1306 display(128, 64, &Wire, -1);
OneWire oneWire(PIN_DS18B20);
DallasTemperature ds18b20(&oneWire);
HardwareSerial rfidSerial(2);

TelemetrySample ringBuffer[RING_BUFFER_CAP];
size_t bufHead = 0;
size_t bufCount = 0;

unsigned long telemetryIntervalMs = 5000;
unsigned long lastTelemetryMs = 0;
unsigned long lastHeartbeatMs = 0;
unsigned long backoffMs = 1000;
uint32_t msgSequence = 0;
bool inaReady = false;
bool shtReady = false;
bool oledReady = false;

String getIsoTimestampUtc() {
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo, 100)) {
    return String("1970-01-01T00:00:00Z");
  }
  char buf[32];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeinfo);
  return String(buf);
}

void pushRingBuffer(const TelemetrySample& s) {
  size_t idx = (bufHead + bufCount) % RING_BUFFER_CAP;
  if (bufCount == RING_BUFFER_CAP) {
    bufHead = (bufHead + 1) % RING_BUFFER_CAP;
  } else {
    bufCount++;
  }
  ringBuffer[idx] = s;
}

void ensureWifiConnected() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 8000) {
    esp_task_wdt_reset();
    delay(250);
  }
  if (WiFi.status() == WL_CONNECTED) {
    configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  }
}

void updateOled(const TelemetrySample& s) {
  if (!oledReady) return;
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.printf("BatteryChain %s\n", BATTERY_CODE);
  display.printf("V: %.2fV  I: %.2fA\n", s.voltage_v, s.current_a);
  display.printf("T: %.1fC  RH: %.0f%%\n", s.batt_temp_c, s.humidity_pct);
  display.printf("Motor: %s\n", s.motor_status);
  display.printf("WiFi: %s Buf:%u\n", WiFi.status() == WL_CONNECTED ? "OK" : "OFF", (unsigned)bufCount);
  display.display();
}

void checkBuzzerAlerts(const TelemetrySample& s) {
  // Local safety buzzer for 2S pack thresholds (BMS remains primary cutoff)
  bool alarm = (s.valid_ina && (s.voltage_v < 6.0f || s.voltage_v > 8.45f || s.current_a > 4.4f)) ||
               (s.valid_ds18b20 && s.batt_temp_c > 45.0f);
  digitalWrite(PIN_BUZZER, alarm ? HIGH : LOW);
}

bool postJson(const String& path, const String& body) {
  if (WiFi.status() != WL_CONNECTED) return false;
  HTTPClient http;
  String fullUrl = String(API_BASE_URL) + path;
  http.begin(fullUrl);
  http.setTimeout(6000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Code", DEVICE_CODE);
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  int code = http.POST(body);
  http.end();
  return (code >= 200 && code < 300);
}

void checkRfidSerial() {
  if (rfidSerial.available() >= 12) {
    String tag;
    while (rfidSerial.available() && tag.length() < 12) {
      char c = (char)rfidSerial.read();
      if (isAlphaNumeric(c)) tag += c;
    }
    if (tag.length() >= 8) {
      JsonDocument doc;
      doc["rfid_uid"] = tag;
      doc["device_id"] = DEVICE_CODE;
      doc["timestamp"] = getIsoTimestampUtc();
      String out;
      serializeJson(doc, out);
      postJson("/api/v1/iot/rfid/scan", out);
    }
  }
}

void flushRingBuffer() {
  while (bufCount > 0 && WiFi.status() == WL_CONNECTED) {
    const TelemetrySample& s = ringBuffer[bufHead];
    JsonDocument doc;
    doc["device_id"] = DEVICE_CODE;
    doc["battery_id"] = BATTERY_CODE;
    doc["message_id"] = s.message_id;
    doc["timestamp"] = s.timestamp;
    if (s.valid_ina) {
      doc["voltage_v"] = s.voltage_v;
      doc["current_a"] = s.current_a;
    }
    if (s.valid_ds18b20) doc["battery_temperature_c"] = s.batt_temp_c;
    if (s.valid_sht31) {
      doc["ambient_temperature_c"] = s.ambient_temp_c;
      doc["humidity_percent"] = s.humidity_pct;
    }
    doc["motor_status"] = s.motor_status;
    doc["sensor_status"] = (s.valid_ina && s.valid_ds18b20 && s.valid_sht31) ? "healthy" : "partial";

    String out;
    serializeJson(doc, out);
    if (postJson("/api/v1/iot/telemetry", out)) {
      bufHead = (bufHead + 1) % RING_BUFFER_CAP;
      bufCount--;
      backoffMs = 1000;
    } else {
      backoffMs = min(backoffMs * 2, (unsigned long)30000);
      break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  esp_task_wdt_init(WDT_TIMEOUT_SEC, true);
  esp_task_wdt_add(NULL);

  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_IR_SENSOR, INPUT);
  pinMode(PIN_MOTOR_AIN1, OUTPUT);
  pinMode(PIN_MOTOR_AIN2, OUTPUT);
  pinMode(PIN_MOTOR_PWM, OUTPUT);
  pinMode(PIN_MOTOR_STBY, OUTPUT);
  digitalWrite(PIN_MOTOR_STBY, LOW); // Motor disabled on boot until local demo button/logic enables it

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  inaReady = ina219.begin();
  shtReady = sht31.begin(0x44);
  oledReady = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  ds18b20.begin();
  rfidSerial.begin(9600, SERIAL_8N1, PIN_RFID_RX, -1);

  ensureWifiConnected();
}

void loop() {
  esp_task_wdt_reset();
  ensureWifiConnected();
  checkRfidSerial();

  unsigned long now = millis();
  if (now - lastTelemetryMs >= telemetryIntervalMs) {
    lastTelemetryMs = now;
    TelemetrySample s{};
    snprintf(s.message_id, sizeof(s.message_id), "%s-%lu-%u", DEVICE_CODE, (unsigned long)time(nullptr), ++msgSequence);
    String ts = getIsoTimestampUtc();
    ts.toCharArray(s.timestamp, sizeof(s.timestamp));

    if (inaReady) {
      s.voltage_v = ina219.getBusVoltage_V() + (ina219.getShuntVoltage_mV() / 1000.0f);
      s.current_a = ina219.getCurrent_mA() / 1000.0f; // Positive = discharge
      s.valid_ina = !isnan(s.voltage_v) && !isnan(s.current_a);
    }
    ds18b20.requestTemperatures();
    float tBatt = ds18b20.getTempCByIndex(0);
    if (tBatt > -40.0f && tBatt < 125.0f && tBatt != DEVICE_DISCONNECTED_C) {
      s.batt_temp_c = tBatt;
      s.valid_ds18b20 = true;
    }
    if (shtReady) {
      float tAmb = sht31.readTemperature();
      float rh = sht31.readHumidity();
      if (!isnan(tAmb) && !isnan(rh)) {
        s.ambient_temp_c = tAmb;
        s.humidity_pct = rh;
        s.valid_sht31 = true;
      }
    }

    bool motorActive = digitalRead(PIN_MOTOR_STBY) == HIGH;
    snprintf(s.motor_status, sizeof(s.motor_status), "%s", motorActive ? "running" : "idle");

    checkBuzzerAlerts(s);
    updateOled(s);
    pushRingBuffer(s);
    flushRingBuffer();
  }

  if (now - lastHeartbeatMs >= 20000) {
    lastHeartbeatMs = now;
    JsonDocument hb;
    hb["device_id"] = DEVICE_CODE;
    hb["battery_id"] = BATTERY_CODE;
    hb["firmware_version"] = "1.0.0-esp32";
    hb["sensor_status"] = (inaReady && shtReady) ? "healthy" : "partial";
    String out;
    serializeJson(hb, out);
    postJson("/api/v1/iot/heartbeat", out);
  }
}
