# پروژه نهایی اینترنت اشیا (ESP32 + TLS MQTT + Backend + Dashboard)

این بسته شامل تمام تحویل‌های ۱۲ فاز پروژه نهایی اینترنت اشیا است که به آزمایش‌های `lab-01` تا `lab-14` نگاشت شده‌اند.

- **لینک شبیه‌سازی Wokwi تأییدشده:** https://wokwi.com/projects/484190581118867457
- **شناسه دستگاه:** `esp32_1`
- **وضعیت تست تأییدشده در Wokwi:** `RELAY_ON = HIGH`، هر دو LED در حالت آماده خاموش، دمای نمایش داده‌شده `-19.0°C`، رطوبت `76.0%` و پیام `AUTH_OK` روی پورت سریال.

## ساختار پوشه‌ها

- `esp32/`: کد نهایی `sketch.ino`، فایل تنظیمات جداگانه `secrets.h`، کتابخانه‌های `libraries.txt` و نقشه مدار `diagram.json`
- `mosquitto/`: تنظیمات TLS (`final.conf`)، سیاست دسترسی (`acl`)، اسکریپت ساخت گواهی SAN (`generate_certs.sh`) و اسکریپت فایروال (`firewall_ufw.sh`)
- `backend/`: سرویس Flask + paho-mqtt + SQLite (`app.py`) و `requirements.txt`
- `dashboard/`: داشبورد فارسی راست‌به‌چپ (`index.html`)
- `docker-compose.yml`: اجرای یکپارچه Mosquitto، Backend و Dashboard
- `docs/`: اسکرین‌شات تأییدشده Wokwi، شماتیک سیم‌کشی برچسب‌دار و انیمیشن شماتیک مسیر داده و هشدار امنیتی
- `report/`: این راهنما (`README.md`) و گزارش قابل چاپ ۱۲ فازی (`project_report.html`)

## نحوه اجرا

### ۱. شبیه‌سازی ESP32 در Wokwi
۱. پروژه [Wokwi](https://wokwi.com/projects/484190581118867457) را باز کنید یا فایل‌های پوشه `esp32/` را بارگذاری کنید.
۲. در حالت تست عمومی از `broker.hivemq.com:8883` و شبکه `Wokwi-GUEST` استفاده می‌شود.
۳. برای اتصال به سرور Mosquitto شخصی (`45.94.215.138:8883`)، مقادیر `MQTT_HOST`، `MQTT_USER`، `MQTT_PASS` و در صورت نیاز `ROOT_CA_PEM` را در `secrets.h` مقداردهی کنید.

### ۲. آماده‌سازی Mosquitto و اجرای کل پشته با Docker
```bash
cd mosquitto
chmod +x generate_certs.sh firewall_ufw.sh
./generate_certs.sh 45.94.215.138
mosquitto_passwd -c ./passwd esp32_1
mosquitto_passwd ./passwd backend_user
mosquitto_passwd ./passwd dashboard_user
cd ..
BACKEND_MQTT_PASS="STRONG_PASS" docker compose up -d
```

### ۳. اجرای مستقیم Backend بدون Docker
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
MQTT_HOST=broker.hivemq.com MQTT_PORT=8883 MQTT_USER="" MQTT_PASS="" python app.py
```

### ۴. دسترسی به داشبورد
فایل `dashboard/index.html` را در مرورگر باز کنید یا پس از اجرای Docker Compose به نشانی `http://localhost:8080` بروید.

## نقاط پایانی REST API
- `GET /api/devices/esp32_1/latest`
- `GET /api/devices/esp32_1/history?limit=50`
- `POST /api/devices/esp32_1/relay` با بدنه `{"state": "ON"}` یا `{"state": "OFF"}`
- `GET /api/devices/esp32_1/audit?limit=50`

## نحوه ضبط ویدیوی زنده از Wokwi (اختیاری)
فایل `docs/demo_animation.mp4` یک انیمیشن شماتیک تولیدشده برای نمایش معماری و جریان داده/هشدار است. در صورت نیاز به ضبط زنده از مرورگر:
1. شبیه‌سازی Wokwi را اجرا کنید و از کلیدهای `Win + G` (Xbox Game Bar) یا نرم‌افزار OBS Studio برای ضبط صفحه استفاده کنید.
2. فرمان `ON` را روی تاپیک `iot/esp32_1/relay/set` ارسال کنید تا روشن شدن LED آبی ضبط شود.
3. یک فرمان نامعتبر (مثل `TEST_BAD`) ارسال کنید تا چشمک زدن LED قرمز و ثبت `REJECTED_CMD` در Serial Monitor ثبت شود.
