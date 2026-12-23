import json
import os
import sqlite3
import ssl
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, request
from flask_cors import CORS

# Configuration via environment variables
DB_PATH = os.getenv("DB_PATH", "iot_data.db")
MQTT_HOST = os.getenv("MQTT_HOST", "mosquitto")
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))
MQTT_USER = os.getenv("MQTT_USER", "backend_user")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT", "")
MQTT_TLS_INSECURE = os.getenv("MQTT_TLS_INSECURE", "false").lower() == "true"
DEVICE_ID = os.getenv("DEVICE_ID", "esp32_1")

TOPIC_TELEMETRY = f"iot/{DEVICE_ID}/telemetry"
TOPIC_RELAY_SET = f"iot/{DEVICE_ID}/relay/set"
TOPIC_RELAY_STATUS = f"iot/{DEVICE_ID}/relay/status"
TOPIC_AUDIT = f"iot/{DEVICE_ID}/audit"

app = Flask(__name__)
CORS(app)

db_lock = threading.Lock()
latest_relay_status = {"device": DEVICE_ID, "relay": "OFF", "updated_at": None}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db():
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS measurements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                raw_temp REAL,
                avg_temp REAL,
                humidity REAL,
                relay TEXT,
                ts TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                event TEXT NOT NULL,
                detail TEXT,
                ts TEXT NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()


def insert_measurement(device_id, raw_temp, avg_temp, humidity, relay):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            """
            INSERT INTO measurements (device_id, raw_temp, avg_temp, humidity, relay, ts)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (device_id, raw_temp, avg_temp, humidity, relay, utc_now_iso()),
        )
        conn.commit()
        conn.close()


def insert_audit(device_id, event, detail):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            """
            INSERT INTO audit_logs (device_id, event, detail, ts)
            VALUES (?, ?, ?, ?)
            """,
            (device_id, event, detail, utc_now_iso()),
        )
        conn.commit()
        conn.close()


def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        print(f"[MQTT] Connected to {MQTT_HOST}:{MQTT_PORT}")
        client.subscribe([(TOPIC_TELEMETRY, 0), (TOPIC_RELAY_STATUS, 0), (TOPIC_AUDIT, 0)])
        insert_audit(DEVICE_ID, "BACKEND_CONNECTED", f"{MQTT_HOST}:{MQTT_PORT}")
    else:
        print(f"[MQTT] Connection failed: {reason_code}")


def on_message(client, userdata, msg):
    topic = msg.topic
    payload_str = msg.payload.decode("utf-8", errors="replace").strip()

    try:
        if topic == TOPIC_TELEMETRY:
            data = json.loads(payload_str)
            insert_measurement(
                device_id=data.get("device", DEVICE_ID),
                raw_temp=data.get("raw_temp"),
                avg_temp=data.get("avg_temp"),
                humidity=data.get("humidity"),
                relay=data.get("relay", "OFF"),
            )
            latest_relay_status["relay"] = data.get("relay", latest_relay_status["relay"])
            latest_relay_status["updated_at"] = utc_now_iso()
        elif topic == TOPIC_RELAY_STATUS:
            state = payload_str.upper()
            if state in ("ON", "OFF"):
                latest_relay_status["relay"] = state
                latest_relay_status["updated_at"] = utc_now_iso()
        elif topic == TOPIC_AUDIT:
            data = json.loads(payload_str)
            insert_audit(
                device_id=data.get("device", DEVICE_ID),
                event=data.get("event", "UNKNOWN"),
                detail=data.get("detail", payload_str),
            )
    except Exception as exc:
        print(f"[MQTT] Error handling {topic}: {exc}")
        insert_audit(DEVICE_ID, "BACKEND_PARSE_ERR", str(exc))


def build_mqtt_client():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"backend-{DEVICE_ID}")
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)

    if MQTT_PORT == 8883:
        if MQTT_CA_CERT and os.path.exists(MQTT_CA_CERT):
            client.tls_set(ca_certs=MQTT_CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        else:
            client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)
        if MQTT_TLS_INSECURE:
            client.tls_insecure_set(True)

    client.on_connect = on_connect
    client.on_message = on_message
    return client


mqtt_client = build_mqtt_client()


def mqtt_loop_worker():
    while True:
        try:
            mqtt_client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
            mqtt_client.loop_forever()
        except Exception as exc:
            print(f"[MQTT] Reconnecting after error: {exc}")
            time.sleep(5)


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "device": DEVICE_ID, "time": utc_now_iso()})


@app.route("/api/devices/<device_id>/latest", methods=["GET"])
def get_latest(device_id):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT device_id, raw_temp, avg_temp, humidity, relay, ts
            FROM measurements
            WHERE device_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (device_id,),
        ).fetchone()
        conn.close()

    if not row:
        return jsonify({"error": "no data found", "device_id": device_id}), 404
    return jsonify(dict(row))


@app.route("/api/devices/<device_id>/history", methods=["GET"])
def get_history(device_id):
    limit = min(int(request.args.get("limit", 50)), 500)
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT device_id, raw_temp, avg_temp, humidity, relay, ts
            FROM measurements
            WHERE device_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (device_id, limit),
        ).fetchall()
        conn.close()
    items = [dict(r) for r in reversed(rows)]
    return jsonify({"device_id": device_id, "count": len(items), "items": items})


@app.route("/api/devices/<device_id>/relay", methods=["POST"])
def control_relay(device_id):
    body = request.get_json(silent=True) or {}
    raw_cmd = str(body.get("state", body.get("command", ""))).strip().upper()

    if raw_cmd not in ("ON", "OFF"):
        insert_audit(device_id, "API_REJECTED_CMD", f"invalid={raw_cmd or 'empty'}")
        return jsonify({"error": "Invalid command. Allowed values: ON, OFF"}), 400

    topic = f"iot/{device_id}/relay/set"
    try:
        info = mqtt_client.publish(topic, raw_cmd, qos=1, retain=False)
        info.wait_for_publish(timeout=3)
        insert_audit(device_id, "API_CMD_SENT", f"relay={raw_cmd}")
        return jsonify({"device_id": device_id, "topic": topic, "command": raw_cmd, "status": "published"})
    except Exception as exc:
        insert_audit(device_id, "API_PUBLISH_ERR", str(exc))
        return jsonify({"error": "Failed to publish MQTT command", "detail": str(exc)}), 500


@app.route("/api/devices/<device_id>/audit", methods=["GET"])
def get_audit(device_id):
    limit = min(int(request.args.get("limit", 50)), 200)
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT device_id, event, detail, ts
            FROM audit_logs
            WHERE device_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (device_id, limit),
        ).fetchall()
        conn.close()
    return jsonify({"device_id": device_id, "count": len(rows), "items": [dict(r) for r in rows]})


if __name__ == "__main__":
    init_db()
    if os.getenv("DISABLE_MQTT", "false").lower() != "true":
        t = threading.Thread(target=mqtt_loop_worker, daemon=True)
        t.start()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
