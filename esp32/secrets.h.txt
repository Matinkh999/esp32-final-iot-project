#ifndef SECRETS_H
#define SECRETS_H

// Wi-Fi credentials (Wokwi simulation default)
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";

// Device identifier
const char* DEVICE_ID = "esp32_1";

// MQTT Broker over TLS (default Wokwi test broker)
const char* MQTT_HOST = "broker.hivemq.com";
const int   MQTT_PORT = 8883;

// Authentication placeholders (fill in for private Mosquitto VPS 45.94.215.138)
const char* MQTT_USER = ""; // e.g. "esp32_1"
const char* MQTT_PASS = ""; // e.g. "CHANGE_ME_STRONG_PASSWORD"

// Optional: Root CA certificate for strict TLS pinning on Mosquitto VPS
// const char* ROOT_CA_PEM = R"EOF(
// -----BEGIN CERTIFICATE-----
// PASTE_YOUR_CA_CERT_HERE
// -----END CERTIFICATE-----
// )EOF";

#endif
