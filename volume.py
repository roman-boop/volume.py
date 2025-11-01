#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Бэктест стратегии:
Если дневная свеча (t) красная и её объём >= 2× среднего объёма за 60 предыдущих свечей,
то покупаем на открытии следующей свечи (t+1) и выходим на её закрытии.

Без lookahead: проверяем свечу t, входим в t+1.
"""

import requests
import pandas as pd
import matplotlib.pyplot as plt
from binance.client import Client 
import time
SYMBOL = "BTCUSDT"
LIMIT = 2500          # число свечей для загрузки
VOLUME_LOOKBACK = 60
VOLUME_MULTIPLIER = 2.0

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"


def fetch_klines(symbol='BTCUSDT', interval='5m', total_bars=1200, client=None):
    if client is None:
        client = Client()

    limit = 1000
    data = []
    end_time = None

    while len(data) < total_bars:
        bars_to_fetch = min(limit, total_bars - len(data))

        try:
            klines = client.futures_klines(
                symbol=symbol,
                interval=interval,
                limit=bars_to_fetch,
                endTime=end_time
            )
        except Exception as e:
            print("Binance API Error:", e)
            break

        if not klines:
            break

        data = klines + data
        end_time = klines[0][0] - 1
        time.sleep(0.1)

    df = pd.DataFrame(data, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume',
        'close_time', 'quote_asset_volume', 'number_of_trades',
        'taker_buy_base', 'taker_buy_quote', 'ignore'
    ])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
    df = df.drop_duplicates('timestamp')
    df = df.sort_values('timestamp').reset_index(drop=True)
    return df


def backtest(df):
    results = []
    for i in range(VOLUME_LOOKBACK, len(df) - 1):
        prev_60 = df.iloc[i - VOLUME_LOOKBACK:i]
        cur = df.iloc[i]
        next_bar = df.iloc[i + 1]

        avg_vol = prev_60["volume"].mean()
        is_red = cur["close"] < cur["open"]
        vol_ok = cur["volume"] >= VOLUME_MULTIPLIER * avg_vol

        if is_red and vol_ok:
            entry = next_bar["open"]
            exit_ = next_bar["close"]
            ret = (exit_ - entry) / entry * 100.0  # проценты
            results.append({
                "signal_time": cur["timestamp"],
                "entry_time": next_bar["open"],
                "entry": entry,
                "exit": exit_,
                "ret_%": ret,
            })
    return pd.DataFrame(results)


def main():
    df = fetch_klines(SYMBOL, "1d", 2500)
    bt = backtest(df)

    if bt.empty:
        print("Сигналов не найдено.")
        return

    print(f"Сделок: {len(bt)}")
    wins = (bt["ret_%"] > 0).sum()
    losses = (bt["ret_%"] <= 0).sum()
    total = bt["ret_%"].sum()
    print(f"Побед: {wins}, поражений: {losses}, общая доходность: {total:.2f}%")

    bt["equity_%"] = bt["ret_%"].cumsum()
    bt[["signal_time", "ret_%", "equity_%"]].tail(10).to_string(index=False)
    print(bt[["signal_time", "ret_%", "equity_%"]].tail(10))

    plt.figure(figsize=(10, 5))
    plt.plot(bt["signal_time"], bt["equity_%"], label="Equity (%)")
    plt.title(f"Backtest {SYMBOL} | {len(bt)} trades")
    plt.xlabel("Date")
    plt.ylabel("Equity %")
    plt.grid(True)
    plt.legend()
    plt.show()


if __name__ == "__main__":
    main()
