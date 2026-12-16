"""Дежурный: раз в минуту проверяет датчики в PostgreSQL и пишет агроному в Telegram.

Кнопки тревоги: «Выезжаю» и «Включить обогрев». Команда обогреву уходит в MQTT
только после нажатия человеком. Нажатия принимаются лишь из чата TELEGRAM_CHAT_ID.
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import core

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
OLLAMA = os.environ.get("OLLAMA_URL", "http://ollama:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
REPEAT_MIN = 10  # повтор тревоги, пока никто не подтвердил


def post(url, payload, timeout=20):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def telegram(method, **payload):
    return post(f"https://api.telegram.org/bot{TOKEN}/{method}", payload, timeout=40)


def summary(text):
    """Пояснение от локальной модели. Без неё тревога уходит всё равно."""
    try:
        prompt = ("Ты помощник агронома. Одним-двумя предложениями по-русски назови вероятную причину и что проверить. "
                  "Не выдумывай цифры.\n" + text)
        return post(f"{OLLAMA}/api/generate", {"model": MODEL, "prompt": prompt, "stream": False}, timeout=60)["response"].strip()
    except Exception as exc:  # модель не обязана быть доступна
        print("ollama:", type(exc).__name__, flush=True)
        return ""


def send_alert(db, sensor, result):
    keyboard = {"inline_keyboard": [[{"text": "Выезжаю", "callback_data": f"go:{sensor}"},
                                     {"text": "Включить обогрев", "callback_data": f"heat:{sensor}"}]]}
    text = core.alert_text(sensor, result)
    telegram("sendMessage", chat_id=CHAT, text=text, reply_markup=keyboard)  # сначала тревога
    db.execute("INSERT INTO alerts(sensor_id, status, message) VALUES (%s, %s, %s)", (sensor, result["status"], text))
    note = summary(text)
    if note:
        telegram("sendMessage", chat_id=CHAT, text="Сводка модели (может ошибаться): " + note[:600])


def check(db):
    now = datetime.now(timezone.utc)
    for sensor, crop in db.execute("SELECT id, crop FROM sensors").fetchall():
        rows = db.execute("SELECT ts, temp, humidity FROM readings WHERE sensor_id=%s AND ts > %s",
                          (sensor, now - timedelta(hours=1))).fetchall()
        result = core.evaluate([{"ts": t, "temp": float(v), "humidity": float(h)} for t, v, h in rows], now, crop)
        if result["status"] == "ok":
            continue
        recent = db.execute(
            "SELECT 1 FROM alerts WHERE sensor_id=%s AND status=%s AND (ts > %s OR (confirmed_by IS NOT NULL AND ts > %s))",
            (sensor, result["status"], now - timedelta(minutes=REPEAT_MIN), now - timedelta(hours=1))).fetchone()
        if not recent:
            send_alert(db, sensor, result)


def buttons(db, offset, publish):
    updates = telegram("getUpdates", offset=offset, timeout=20, allowed_updates=["callback_query"])["result"]
    for upd in updates:
        offset = upd["update_id"] + 1
        query = upd.get("callback_query")
        if not query or str(query["message"]["chat"]["id"]) != CHAT:
            continue
        action, _, sensor = query["data"].partition(":")
        who = query["from"].get("first_name", "?")
        db.execute("UPDATE alerts SET confirmed_by=%s, action=%s WHERE sensor_id=%s AND confirmed_by IS NULL",
                   (who, action, sensor))
        if action == "heat":
            publish(f"greenhouse/{sensor}/heater/cmd", "ON")
        telegram("answerCallbackQuery", callback_query_id=query["id"], text="Записано")
        telegram("sendMessage", chat_id=CHAT, text=f"{who}: {'выезжаю' if action == 'go' else 'включить обогрев'} ({sensor}).")
    return offset


def main():
    import paho.mqtt.publish as mqtt_publish
    import psycopg

    if not TOKEN or not CHAT:
        raise SystemExit("Заполните TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID в .env")
    auth = {"username": os.environ["MQTT_USER"], "password": os.environ["MQTT_PASSWORD"]}

    def publish(topic, payload):
        mqtt_publish.single(topic, payload, qos=1, hostname="mosquitto", auth=auth)

    offset, last = 0, 0.0
    while True:
        try:
            with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
                while True:
                    if time.monotonic() - last >= 60:
                        check(db)
                        last = time.monotonic()
                    offset = buttons(db, offset, publish)
        except Exception as exc:  # обрыв сети или базы: ждём и пробуем снова
            print("ошибка:", type(exc).__name__, flush=True)
            time.sleep(10)


if __name__ == "__main__":
    main()
