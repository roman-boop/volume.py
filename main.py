

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Обновлённая стратегия:
1. Скрипт ждёт открытия новой дневной свечи (в 00:00 UTC).
2. В момент открытия новой свечи проверяет предыдущую свечу:
   - если она красная (close < open)
   - и объём >= 2 × среднего за 60 предыдущих свечей
   -> открывает LONG (market) в текущий момент (открытие новой свечи).
3. Держим позицию до открытия следующей дневной свечи (00:00 UTC следующего дня),
   затем закрываем (market).
"""

import time
import requests
import datetime as dt
from decimal import Decimal
from bingx_client import BingxClient  # твой клиент BingX

# --------------- Конфигурация -----------------

API_KEY = ""
API_SECRET = ""

SYMBOL = "ETHUSDT"
VOLUME_LOOKBACK = 60
VOLUME_MULTIPLIER = 2.0

QTY = 0.05
QTY_USDT = None  # можно вместо QTY указать сумму в USDT

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
# ------------------------------------------------


def fetch_daily_klines(symbol: str, limit: int = 61):
    params = {"symbol": symbol, "interval": "1d", "limit": limit}
    r = requests.get(BINANCE_KLINES_URL, params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def parse_kline(k):
    return {
        "open_time": int(k[0]),
        "open": float(k[1]),
        "close": float(k[4]),
        "volume": float(k[5]),
        "close_time": int(k[6]),
    }


def average_volume(klines):
    vols = [k["volume"] for k in klines]
    return sum(vols) / len(vols) if vols else 0


def is_red_candle(k):
    return k["close"] < k["open"]


def seconds_until_next_daily_open(now_utc=None):
    """Возвращает количество секунд до следующего 00:00 UTC"""
    if now_utc is None:
        now_utc = dt.datetime.utcnow()
    tomorrow = (now_utc + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    delta = (tomorrow - now_utc).total_seconds()
    return max(0, delta)


def wait_until_daily_open():
    """Ждём до следующего 00:00 UTC"""
    secs = seconds_until_next_daily_open()
    if secs > 0:
        print(f"Ждём до открытия следующей дневной свечи ({secs:.0f} сек)...")
        time.sleep(secs + 2)  # +2 сек для уверенности


def compute_qty_from_usdt(bx: BingxClient, symbol: str, qty_usdt: float):
    mark = bx.get_mark_price(symbol)
    if not mark:
        raise RuntimeError("Не удалось получить mark price")
    qty = float(qty_usdt) / float(mark)
    qty = float(Decimal(qty).quantize(Decimal("0.000001")))
    return qty


def main():
    bx = BingxClient(api_key=API_KEY, api_secret=API_SECRET, symbol=SYMBOL)
    print("Запуск стратегии. Ожидаем открытия новой дневной свечи...")

    while True:
        try:
            # Ждём до открытия новой свечи
            wait_until_daily_open()

            # Когда новая свеча открылась — берём последние 61 свечу
            raw = fetch_daily_klines(SYMBOL, limit=61)
            parsed = [parse_kline(k) for k in raw]

            last_closed = parsed[-2]  # предыдущая (закрытая) свеча
            prev_60 = parsed[-2 - VOLUME_LOOKBACK:-2]

            avg_vol = average_volume(prev_60)
            is_red = is_red_candle(last_closed)
            vol_ok = last_closed["volume"] >= VOLUME_MULTIPLIER * avg_vol

            print(
                f"[{dt.datetime.utcnow().isoformat()}] Проверка предыдущей свечи:"
                f" open={last_closed['open']} close={last_closed['close']} "
                f"vol={last_closed['volume']:.2f} (avg={avg_vol:.2f})"
            )

            if is_red and vol_ok:
                print("Условие выполнено — открываем LONG.")

                qty_to_use = QTY
                if qty_to_use is None and QTY_USDT:
                    qty_to_use = compute_qty_from_usdt(bx, SYMBOL, QTY_USDT)
                    print(f"Рассчитанное qty из {QTY_USDT} USDT: {qty_to_use}")
                if qty_to_use <= 0:
                    print("Ошибка: qty <= 0, не открываем сделку.")
                    continue

                bx.place_market_order(side="long", qty=qty_to_use, symbol=SYMBOL)
                print("LONG открыт.")

                # Ждём до следующего открытия дневной свечи (т.е. 24 часа)
                secs = seconds_until_next_daily_open()
                print(f"Ждём до закрытия позиции ({secs / 3600:.2f} часов)...")
                time.sleep(secs + 2)

                # Закрываем (market SELL)
                bx.place_market_order(side="short", qty=qty_to_use, symbol=SYMBOL)
                print("Позиция закрыта на открытии следующей свечи.")
            else:
                print("Условие не выполнено. Ждём следующего дня.")

        except Exception as e:
            print("Ошибка:", e)
            time.sleep(60)


if __name__ == "__main__":
    main()

