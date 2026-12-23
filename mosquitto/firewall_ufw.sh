#!/usr/bin/env bash
set -euo pipefail

# Configure UFW firewall for secure MQTT deployment
echo "Applying UFW rules..."
sudo ufw default deny incoming
sudo ufw default allow outgoing

# Allow SSH so you do not lock yourself out
sudo ufw allow 22/tcp comment 'SSH access'

# Allow TLS MQTT only
sudo ufw allow 8883/tcp comment 'MQTT over TLS'

# Explicitly block plaintext MQTT
sudo ufw deny 1883/tcp comment 'Block plaintext MQTT'

# Allow HTTP for dashboard/API (put behind Nginx/TLS in production)
sudo ufw allow 5000/tcp comment 'Flask Backend API'
sudo ufw allow 8080/tcp comment 'RTL Persian Dashboard'

sudo ufw --force enable
sudo ufw status verbose
