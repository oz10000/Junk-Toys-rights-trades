# data_engine.py
import ccxt
import pandas as pd
import time
import logging
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DataEngine:
    def __init__(self, exchanges=None, rate_limit=True, retries=3):
        self.exchanges = {}
        if exchanges is None:
            exchanges = ['binance']
        for ex_id in exchanges:
            for attempt in range(retries):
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
                    logger.info(f"✅ Conectado a {ex_id}")
                    break
                except Exception as e:
                    logger.warning(f"Intento {attempt+1}/{retries} para {ex_id} falló: {e}")
                    time.sleep(2)
            else:
                self.exchanges[ex_id] = None
                logger.error(f"❌ No se pudo conectar a {ex_id}")

        # Verificar que al menos uno funcione
        if not any(self.exchanges.values()):
            raise ConnectionError("No se pudo conectar a ningún exchange. Revisa tu red o VPN.")

    def get_usdt_pairs(self, min_volume_usd=None, max_pairs=200):
        exchange = self.exchanges.get('binance')
        if exchange is None:
            # Fallback a lista conocida
            fallback = [
                "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
                "DOGE/USDT", "ADA/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
                "MATIC/USDT", "UNI/USDT", "ATOM/USDT", "LTC/USDT", "BCH/USDT",
                "NEAR/USDT", "ALGO/USDT", "VET/USDT", "ICP/USDT", "FTM/USDT"
            ]
            logger.warning("Usando lista de respaldo de pares USDT.")
            return fallback[:max_pairs]
        try:
            markets = exchange.load_markets()
            usdt_pairs = [s for s, m in markets.items() if s.endswith('/USDT') and m.get('active', True)]
            if min_volume_usd:
                tickers = exchange.fetch_tickers()
                usdt_pairs = [s for s in usdt_pairs if tickers.get(s, {}).get('quoteVolume', 0) >= min_volume_usd]
            return usdt_pairs[:max_pairs] if max_pairs else usdt_pairs
        except Exception as e:
            logger.error(f"Error obteniendo pares: {e}")
            return ["BTC/USDT", "ETH/USDT", "BNB/USDT"]

    def fetch_ohlcv(self, symbol, timeframe='5m', limit=200, exchange_id='binance'):
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            # Buscar otro exchange disponible
            for ex_id, ex in self.exchanges.items():
                if ex is not None:
                    exchange = ex
                    exchange_id = ex_id
                    break
        if exchange is None:
            logger.error(f"No hay exchange disponible para {symbol}")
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
        except ccxt.NetworkError as e:
            logger.warning(f"Error de red con {symbol}: {e}")
            return None, None
        except ccxt.ExchangeError as e:
            logger.warning(f"Error de exchange con {symbol}: {e}")
            return None, None
        except Exception as e:
            logger.error(f"Error inesperado con {symbol}: {e}")
            return None, None

    def fetch_historical(self, symbol, start_date, end_date, timeframe='5m', exchange_id='binance'):
        # Similar, pero no lo usamos en el ranking, lo dejo igual
        pass

    def get_latest_price(self, symbol, exchange_id='binance'):
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            for ex in self.exchanges.values():
                if ex:
                    exchange = ex
                    break
        if exchange is None:
            return None
        try:
            ticker = exchange.fetch_ticker(symbol)
            return ticker['last']
        except Exception:
            return None
