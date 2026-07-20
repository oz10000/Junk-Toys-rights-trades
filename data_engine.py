# data_engine.py
import ccxt
import pandas as pd
import time
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DataEngine:
    def __init__(self, exchanges=None, rate_limit=True, retries=2):
        self.exchanges = {}
        if exchanges is None:
            # Orden de preferencia: Binance (si no está bloqueado), KuCoin, Bybit
            exchanges = ['binance', 'kucoin', 'bybit']
        for ex_id in exchanges:
            for attempt in range(retries):
                try:
                    # Configuración específica por exchange
                    if ex_id == 'binance':
                        exchange = ccxt.binance({
                            'enableRateLimit': rate_limit,
                            'options': {'defaultType': 'spot'}
                        })
                    elif ex_id == 'kucoin':
                        exchange = ccxt.kucoin({
                            'enableRateLimit': rate_limit,
                        })
                    elif ex_id == 'bybit':
                        exchange = ccxt.bybit({
                            'enableRateLimit': rate_limit,
                            'options': {'defaultType': 'spot'}
                        })
                    else:
                        # Para otros exchanges, intentar genérico
                        exchange_class = getattr(ccxt, ex_id)
                        exchange = exchange_class({'enableRateLimit': rate_limit})
                    
                    # Cargar mercados (esto verifica conexión)
                    exchange.load_markets()
                    self.exchanges[ex_id] = exchange
                    logger.info(f"✅ Conectado a {ex_id}")
                    break  # salir del bucle de reintentos
                except Exception as e:
                    logger.warning(f"Intento {attempt+1}/{retries} para {ex_id} falló: {e}")
                    time.sleep(2)
            else:
                # Si después de reintentos falla, lo dejamos como None
                self.exchanges[ex_id] = None
                logger.error(f"❌ No se pudo conectar a {ex_id}")

        # Verificar que al menos uno funcione
        working_exchanges = [ex_id for ex_id, ex in self.exchanges.items() if ex is not None]
        if not working_exchanges:
            raise ConnectionError("No se pudo conectar a ningún exchange. Revisa tu conexión o prueba con otro exchange.")
        else:
            logger.info(f"Exchanges disponibles: {working_exchanges}")
            self.primary_exchange = working_exchanges[0]  # el primero que funcionó

    def get_exchange(self, exchange_id=None):
        """Devuelve un exchange funcional. Si se pasa exchange_id, intenta usarlo, si no, usa el primario."""
        if exchange_id and exchange_id in self.exchanges and self.exchanges[exchange_id] is not None:
            return self.exchanges[exchange_id], exchange_id
        # Usar el primario
        if self.primary_exchange:
            return self.exchanges[self.primary_exchange], self.primary_exchange
        # Si no, buscar cualquiera
        for ex_id, ex in self.exchanges.items():
            if ex is not None:
                return ex, ex_id
        return None, None

    def get_usdt_pairs(self, min_volume_usd=None, max_pairs=200, exchange_id=None):
        exchange, ex_id = self.get_exchange(exchange_id)
        if exchange is None:
            # Fallback a lista conocida (para que al menos funcione la UI)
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
            logger.error(f"Error obteniendo pares desde {ex_id}: {e}")
            return self.get_usdt_pairs(min_volume_usd, max_pairs, exchange_id=None)  # intenta con otro exchange

    def fetch_ohlcv(self, symbol, timeframe='5m', limit=200, exchange_id=None):
        exchange, ex_id = self.get_exchange(exchange_id)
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
            return df, ex_id
        except ccxt.NetworkError as e:
            logger.warning(f"Error de red con {symbol} en {ex_id}: {e}")
            return None, None
        except ccxt.ExchangeError as e:
            logger.warning(f"Error de exchange con {symbol} en {ex_id}: {e}")
            return None, None
        except Exception as e:
            logger.error(f"Error inesperado con {symbol} en {ex_id}: {e}")
            return None, None
