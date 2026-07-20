# data_engine.py
import ccxt
import pandas as pd
import time
from datetime import datetime, timedelta
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DataEngine:
    def __init__(self, exchanges=None, rate_limit=True):
        if exchanges is None:
            exchanges = ['binance']
        self.exchanges = {}
        for ex_id in exchanges:
            try:
                if ex_id == 'binance':
                    exchange = ccxt.binance({
                        'enableRateLimit': rate_limit,
                        'options': {'defaultType': 'spot'}
                    })
                else:
                    exchange_class = getattr(ccxt, ex_id)
                    exchange = exchange_class({'enableRateLimit': rate_limit})
                exchange.load_markets()
                self.exchanges[ex_id] = exchange
                logger.info(f"Exchange {ex_id} conectado.")
            except Exception as e:
                logger.error(f"Error conectando a {ex_id}: {e}")
                self.exchanges[ex_id] = None

        if not any(self.exchanges.values()):
            raise ConnectionError("No se pudo conectar a ningún exchange.")

    def get_usdt_pairs(self, min_volume_usd=None, max_pairs=200):
        exchange = self.exchanges.get('binance')
        if exchange is None:
            # Fallback a lista de pares conocidos
            fallback_pairs = [
                "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
                "DOGE/USDT", "ADA/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
                "MATIC/USDT", "UNI/USDT", "ATOM/USDT", "LTC/USDT", "BCH/USDT",
                "NEAR/USDT", "ALGO/USDT", "VET/USDT", "ICP/USDT", "FTM/USDT",
                "MANA/USDT", "SAND/USDT", "AXS/USDT", "AAVE/USDT", "MKR/USDT"
            ]
            logger.warning("Usando lista de respaldo de pares USDT.")
            return fallback_pairs[:max_pairs]

        try:
            markets = exchange.load_markets()
            usdt_pairs = [s for s in markets if s.endswith('/USDT') and markets[s].get('active', True)]
            if min_volume_usd is not None:
                tickers = exchange.fetch_tickers()
                usdt_pairs = [s for s in usdt_pairs if tickers.get(s, {}).get('quoteVolume', 0) >= min_volume_usd]
                logger.info(f"Filtrados {len(usdt_pairs)} pares con volumen > {min_volume_usd} USD")
            if max_pairs and len(usdt_pairs) > max_pairs:
                usdt_pairs = usdt_pairs[:max_pairs]
            return usdt_pairs
        except Exception as e:
            logger.error(f"Error obteniendo pares USDT: {e}")
            return ["BTC/USDT", "ETH/USDT", "BNB/USDT"]

    def fetch_ohlcv(self, symbol, timeframe='5m', limit=200, exchange_id='binance'):
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            for ex_id, ex in self.exchanges.items():
                if ex is not None:
                    exchange = ex
                    exchange_id = ex_id
                    break
            else:
                logger.error(f"No hay exchanges disponibles para {symbol}")
                return None, None

        try:
            ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
            if not ohlcv:
                return None, None
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            df.dropna(inplace=True)
            return df, exchange_id
        except Exception as e:
            logger.error(f"Error descargando {symbol}: {e}")
            return None, None

    def fetch_historical(self, symbol, start_date, end_date, timeframe='5m', exchange_id='binance'):
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            for ex_id, ex in self.exchanges.items():
                if ex is not None:
                    exchange = ex
                    exchange_id = ex_id
                    break
            else:
                return None
        try:
            start_ts = int(datetime.strptime(start_date, '%Y-%m-%d').timestamp() * 1000)
            end_ts = int(datetime.strptime(end_date, '%Y-%m-%d').timestamp() * 1000)
            all_ohlcv = []
            since = start_ts
            limit = 1000
            timeframe_seconds = self._timeframe_to_seconds(timeframe)
            if timeframe_seconds is None:
                raise ValueError(f"Timeframe {timeframe} no soportado")
            timeframe_ms = timeframe_seconds * 1000

            while since < end_ts:
                ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=limit)
                if not ohlcv:
                    break
                all_ohlcv.extend(ohlcv)
                last_ts = ohlcv[-1][0]
                since = last_ts + timeframe_ms
                time.sleep(exchange.rateLimit / 1000)

            if not all_ohlcv:
                return None
            df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            df.dropna(inplace=True)
            df = df[(df.index >= start_date) & (df.index <= end_date)]
            return df
        except Exception as e:
            logger.error(f"Error en fetch_historical para {symbol}: {e}")
            return None

    def _timeframe_to_seconds(self, timeframe):
        unit = timeframe[-1]
        value = int(timeframe[:-1]) if len(timeframe) > 1 else 1
        if unit == 'm':
            return value * 60
        elif unit == 'h':
            return value * 3600
        elif unit == 'd':
            return value * 86400
        elif unit == 'w':
            return value * 604800
        else:
            return None

    def get_latest_price(self, symbol, exchange_id='binance'):
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            for ex in self.exchanges.values():
                if ex is not None:
                    exchange = ex
                    break
        if exchange is None:
            return None
        try:
            ticker = exchange.fetch_ticker(symbol)
            return ticker['last']
        except Exception as e:
            logger.error(f"Error obteniendo precio para {symbol}: {e}")
            return None
