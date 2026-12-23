#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "secrets.h"

// Pins (matching esp32-final-iot Wokwi wiring)
const int DHT_PIN       = 15;
const int RELAY_PIN     = 23; // Relay IN -> Blue LED (via NO)
const int LED_SEC_ALERT = 22; // Red LED (security/invalid command alert)

// Relay logic matching verified Wokwi module
const int RELAY_ON  = HIGH;
const int RELAY_OFF = LOW;

// MQTT Topics (separate telemetry, command, status, audit)
const char* TOPIC_TELEMETRY = "iot/esp32_1/telemetry";
const char* TOPIC_RELAY_SET = "iot/esp32_1/relay/set";
const char* TOPIC_RELAY_ST  = "iot/esp32_1/relay/status";
const char* TOPIC_AUDIT     = "iot/esp32_1/audit";

// Moving average filter & calibration offset
const int SAMPLE_COUNT  = 5;
const float TEMP_OFFSET = 0.0;
float tempSamples[SAMPLE_COUNT];
int sampleIdx = 0;
bool bufferFull = false;

unsigned long lastRead = 0;
const unsigned long READ_INTERVAL_MS = 3000;
bool relayState = false;

DHT dht(DHT_PIN, DHT22);
WiFiClientSecure secureNet;
PubSubClient mqtt(secureNet);

float getFilteredTemp(float raw) {
  tempSamples[sampleIdx] = raw + TEMP_OFFSET;
  sampleIdx = (sampleIdx + 1) % SAMPLE_COUNT;
  if (sampleIdx == 0) bufferFull = true;

  int count = bufferFull ? SAMPLE_COUNT : sampleIdx;
  float sum = 0.0;
  for (int i = 0; i < count; i++) {
    sum += tempSamples[i];
  }
  return (count > 0) ? (sum / count) : (raw + TEMP_OFFSET);
}

void publishAudit(const char* eventName, const char* detail) {
  char payload[192];
  snprintf(
    payload, sizeof(payload),
    "{\"device\":\"%s\",\"event\":\"%s\",\"detail\":\"%s\"}",
    DEVICE_ID, eventName, detail
  );
  mqtt.publish(TOPIC_AUDIT, payload, false);
  Serial.print("[AUDIT] ");
  Serial.println(payload);
}

void publishRelayStatus() {
  const char* st = relayState ? "ON" : "OFF";
  mqtt.publish(TOPIC_RELAY_ST, st, true); // retained
  Serial.print("[STATUS] ");
  Serial.println(st);
}

void flashSecurityAlert(int times) {
  for (int i = 0; i < times; i++) {
    digitalWrite(LED_SEC_ALERT, HIGH);
    delay(200);
    digitalWrite(LED_SEC_ALERT, LOW);
    delay(200);
  }
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  String msg = "";
  for (unsigned int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  msg.trim();
  msg.toUpperCase();

  if (String(topic) == TOPIC_RELAY_SET) {
    // Strict ON/OFF allow-list validation
    if (msg == "ON") {
      relayState = true;
      digitalWrite(RELAY_PIN, RELAY_ON);
      publishRelayStatus();
      publishAudit("CMD_OK", "relay_set_ON");
    } else if (msg == "OFF") {
      relayState = false;
      digitalWrite(RELAY_PIN, RELAY_OFF);
      publishRelayStatus();
      publishAudit("CMD_OK", "relay_set_OFF");
    } else {
      flashSecurityAlert(3);
      publishAudit("REJECTED_CMD", "invalid_payload");
    }
  }
}

void ensureWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("[WiFi] Connecting to ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[WiFi] Connected, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("[WiFi] Connection failed, will retry.");
  }
}

void ensureMqtt() {
  if (mqtt.connected()) return;
  Serial.print("[MQTT] Connecting over TLS to ");
  Serial.print(MQTT_HOST);
  Serial.print(":");
  Serial.println(MQTT_PORT);

  String clientId = String(DEVICE_ID) + "-" + String((uint32_t)random(0xFFFF), HEX);
  bool ok = false;
  if (strlen(MQTT_USER) > 0) {
    ok = mqtt.connect(clientId.c_str(), MQTT_USER, MQTT_PASS);
  } else {
    ok = mqtt.connect(clientId.c_str());
  }

  if (ok) {
    mqtt.subscribe(TOPIC_RELAY_SET);
    publishAudit("AUTH_OK", "tls_connected");
    publishRelayStatus();
  } else {
    Serial.print("[MQTT] Failed, rc=");
    Serial.println(mqtt.state());
    flashSecurityAlert(2);
    delay(2000);
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);

  pinMode(RELAY_PIN, OUTPUT);
  pinMode(LED_SEC_ALERT, OUTPUT);
  digitalWrite(RELAY_PIN, RELAY_OFF);
  digitalWrite(LED_SEC_ALERT, LOW);

  dht.begin();
  ensureWiFi();

  // For Wokwi public HiveMQ demo use setInsecure();
  // for production Mosquitto VPS replace with secureNet.setCACert(ROOT_CA_PEM);
  secureNet.setInsecure();

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
}

void loop() {
  ensureWiFi();
  if (WiFi.status() == WL_CONNECTED) {
    ensureMqtt();
    mqtt.loop();
  }

  unsigned long now = millis();
  if (now - lastRead >= READ_INTERVAL_MS) {
    lastRead = now;
    float rawTemp = dht.readTemperature();
    float hum = dht.readHumidity();

    if (isnan(rawTemp) || isnan(hum)) {
      Serial.println("[DHT22] Read error!");
      publishAudit("SENSOR_ERR", "dht22_nan");
      return;
    }

    float avgTemp = getFilteredTemp(rawTemp);
    const char* relayStr = relayState ? "ON" : "OFF";

    char telemetry[192];
    snprintf(
      telemetry, sizeof(telemetry),
      "{\"device\":\"%s\",\"raw_temp\":%.1f,\"avg_temp\":%.1f,\"humidity\":%.1f,\"relay\":\"%s\"}",
      DEVICE_ID, rawTemp, avgTemp, hum, relayStr
    );

    if (mqtt.connected()) {
      mqtt.publish(TOPIC_TELEMETRY, telemetry, false);
    }
    Serial.println("[TELEMETRY]");
    Serial.println(telemetry);
  }
}
