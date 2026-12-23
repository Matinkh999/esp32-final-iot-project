#!/usr/bin/env bash
set -euo pipefail

# Generate self-signed Root CA and Server Certificate with SAN for VPS IP 45.94.215.138
SERVER_IP="${1:-45.94.215.138}"
CERT_DIR="./certs"
mkdir -p "${CERT_DIR}"

echo "[1/4] Generating Root CA key and certificate..."
openssl genrsa -out "${CERT_DIR}/ca.key" 4096
openssl req -x509 -new -nodes -key "${CERT_DIR}/ca.key" \
  -sha256 -days 3650 \
  -subj "/CN=IoT-Final-Project-CA/O=IoT-Lab" \
  -out "${CERT_DIR}/ca.crt"

echo "[2/4] Generating Server key and CSR..."
openssl genrsa -out "${CERT_DIR}/server.key" 2048
openssl req -new -key "${CERT_DIR}/server.key" \
  -subj "/CN=${SERVER_IP}/O=IoT-Lab" \
  -out "${CERT_DIR}/server.csr"

echo "[3/4] Creating SAN extension config..."
cat > "${CERT_DIR}/san.ext" <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, nonRepudiation, keyEncipherment, dataEncipherment
subjectAltName = @alt_names

[alt_names]
IP.1 = ${SERVER_IP}
DNS.1 = localhost
IP.2 = 127.0.0.1
EOF

echo "[4/4] Signing Server Certificate with Root CA..."
openssl x509 -req -in "${CERT_DIR}/server.csr" \
  -CA "${CERT_DIR}/ca.crt" -CAkey "${CERT_DIR}/ca.key" -CAcreateserial \
  -out "${CERT_DIR}/server.crt" -days 825 -sha256 \
  -extfile "${CERT_DIR}/san.ext"

chmod 600 "${CERT_DIR}/ca.key" "${CERT_DIR}/server.key"
chmod 644 "${CERT_DIR}/ca.crt" "${CERT_DIR}/server.crt"
rm -f "${CERT_DIR}/server.csr" "${CERT_DIR}/san.ext"

echo "Done! Certificates saved in ${CERT_DIR}/"
echo "Reminder: create users with:"
echo "  mosquitto_passwd -c ./passwd esp32_1"
echo "  mosquitto_passwd ./passwd backend_user"
echo "  mosquitto_passwd ./passwd dashboard_user"
