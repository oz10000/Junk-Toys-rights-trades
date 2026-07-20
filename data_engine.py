# data_engine.py
# Descarga de datos históricos y en tiempo real desde exchanges públicos

import ccxt
import pandas as pd
import time
from datetime import datetime, timedelta

class DataEngine:
    def __init__(self, exchanges=['binance', 'okx', 'bybit']):
        self.exchanges = {}
        for ex in exchanges:
            try:
                if ex == 'binance':
                    self.exchanges[ex] = ccxt.binance({'enableRateLimit': True})
                elif ex == 'okx':
                    self.exchanges[ex] = ccxt.okx({'enableRateLimit': True})
                elif ex == 'bybit':
                    self.exchanges[ex] = ccxt.bybit({'enableRateLimit': True})
                self.exchanges[ex].load_markets()
            except Exception:
                self.exchanges[ex] = None

    def fetch_ohlcv(self, symbol, timeframe='5m', limit=200):
        """Obtiene velas OHLCV del primer exchange disponible."""
        for ex_id, exchange in self.exchanges.items():
            if exchange is None:
                continue
            try:
                ohlcv = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
                df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
                df.set_index('timestamp', inplace=True)
                return df, ex_id
            except Exception:
                continue
        # Si falla todo, lanzar excepción (sin datos sintéticos)
        raise ConnectionError(f"No se pudo obtener datos de {symbol} en ningún exchange.")

    def fetch_historical(self, symbol, start_date, end_date, timeframe='5m'):
        """Descarga un período histórico completo."""
        # Implementación con paginación
        df_list = []
        current = start_date
        while current < end_date:
            df, _ = self.fetch_ohlcv(symbol, timeframe, limit=1000)
            if df is None or len(df) == 0:
                break
            df_list.append(df)
            current = df.index[-1] + timedelta(minutes=5)
            time.sleep(0.5)
        if not df_list:
            return None
        return pd.concat(df_list).drop_duplicates().sort_index()
