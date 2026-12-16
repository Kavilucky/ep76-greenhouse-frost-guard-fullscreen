"""Правила тревоги для теплиц. Только стандартная библиотека.

Проба без сервера:  python core.py
Решение принимают эти правила, а не языковая модель.
"""
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

# Пороги-примеры, °C. Настраивает агроном под свои культуры.
THRESHOLDS = {"tomato": 8.0, "cucumber": 12.0, "seedling": 14.0}
DEFAULT_THRESHOLD = 8.0
WINDOW_MIN = 15        # окно, по которому считается скорость падения
STALE_MIN = 5          # дольше без пакета: тревога «нет связи»
DROP_PER_HOUR = 3.0    # быстрое падение, °C в час
HORIZON_MIN = 60       # будим, если порог будет пройден за это время
MIN_SPAN_MIN = 5       # на более коротком отрезке скорость не считаем


def dew_point(temp_c, humidity):
    """Точка росы по формуле Магнуса."""
    rh = min(max(float(humidity), 1.0), 100.0)
    gamma = math.log(rh / 100.0) + 17.62 * temp_c / (243.12 + temp_c)
    return 243.12 * gamma / (17.62 - gamma)


def rate_per_hour(points):
    """Наклон температуры методом наименьших квадратов, °C в час."""
    if len(points) < 2:
        return None
    t0 = points[0][0]
    xs = [(t - t0).total_seconds() / 3600 for t, _ in points]
    if (xs[-1] - xs[0]) * 60 < MIN_SPAN_MIN:
        return None
    ys = [v for _, v in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else None


def evaluate(readings, now, crop="tomato"):
    """readings: список словарей {ts, temp, humidity} одного датчика.

    Возвращает статус: stale (нет связи), frost (ниже порога),
    falling (порог скоро будет пройден) или ok.
    """
    threshold = THRESHOLDS.get(crop, DEFAULT_THRESHOLD)
    rows = sorted((r for r in readings if r["ts"] <= now), key=lambda r: r["ts"])
    if not rows or now - rows[-1]["ts"] > timedelta(minutes=STALE_MIN):
        age = None if not rows else int((now - rows[-1]["ts"]).total_seconds() // 60)
        return {"status": "stale", "age_min": age, "threshold": threshold,
                "temp": rows[-1]["temp"] if rows else None, "rate": None, "dew_point": None, "eta_min": None}
    last = rows[-1]
    window = [(r["ts"], r["temp"]) for r in rows if r["ts"] >= now - timedelta(minutes=WINDOW_MIN)]
    rate = rate_per_hour(window)
    eta = None
    if rate is not None and rate < 0 and last["temp"] > threshold:
        eta = (last["temp"] - threshold) / -rate * 60
    if last["temp"] <= threshold:
        status = "frost"
    elif rate is not None and rate <= -DROP_PER_HOUR and eta is not None and eta <= HORIZON_MIN:
        status = "falling"
    else:
        status = "ok"
    return {"status": status, "age_min": 0, "threshold": threshold, "temp": last["temp"],
            "rate": None if rate is None else round(rate, 2),
            "dew_point": round(dew_point(last["temp"], last["humidity"]), 1),
            "eta_min": None if eta is None else int(eta)}


def alert_text(sensor, result):
    """Короткий текст тревоги без участия модели."""
    if result["status"] == "stale":
        age = "данных ещё не было" if result["age_min"] is None else f"нет пакетов {result['age_min']} мин"
        return f"Датчик {sensor}: {age}. Последнее значение не считать актуальным."
    head = "ниже порога" if result["status"] == "frost" else "быстро холодает"
    text = f"Датчик {sensor}: {head}. {result['temp']} °C, порог {result['threshold']} °C"
    if result["rate"] is not None:
        text += f", скорость {result['rate']} °C/ч"
    if result["status"] == "falling":
        text += f", до порога около {result['eta_min']} мин"
    return text + f". Точка росы {result['dew_point']} °C."


def load_sample(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    now = datetime.fromisoformat(data["now"])
    for sensor in data["sensors"]:
        sensor["readings"] = [dict(r, ts=datetime.fromisoformat(r["ts"])) for r in sensor["readings"]]
    return now, data["sensors"]


def main():
    now, sensors = load_sample(Path(__file__).with_name("sample_data") / "night.json")
    for s in sensors:
        result = evaluate(s["readings"], now, s["crop"])
        print(f"{s['id']:<10} {result['status']:<8}", "" if result["status"] == "ok" else alert_text(s["id"], result))


if __name__ == "__main__":
    main()
