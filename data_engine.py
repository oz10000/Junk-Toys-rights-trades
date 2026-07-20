# data_engine.py
import ccxt
import pandas as pd
import time
from datetime import datetime, timedelta
import logging

# Configurar logging básico
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DataEngine:
    def __init__(self, exchanges=None, rate_limit=True):
        """
        Inicializa el motor de datos con los exchanges especificados.
        Por defecto usa Binance, pero se pueden añadir más.
        """
        if exchanges is None:
            exchanges = ['binance']
        self.exchanges = {}
        for ex_id in exchanges:
            try:
                if ex_id == 'binance':
                    exchange = ccxt.binance({
                        'enableRateLimit': rate_limit,
                        'options': {'defaultType': 'spot'}  # solo spot para datos OHLCV
                    })
                else:
                    # Para otros exchanges, se puede extender
                    exchange_class = getattr(ccxt, ex_id)
                    exchange = exchange_class({'enableRateLimit': rate_limit})
                # Cargar mercados para validar conexión
                exchange.load_markets()
                self.exchanges[ex_id] = exchange
                logger.info(f"Exchange {ex_id} conectado correctamente.")
            except Exception as e:
                logger.error(f"Error conectando a {ex_id}: {e}")
                self.exchanges[ex_id] = None

        # Si no hay exchanges disponibles, usar un fallback manual
        if not any(self.exchanges.values()):
            logger.warning("No se pudo conectar a ningún exchange. Se usará modo offline con datos simulados.")
            # Se puede implementar un fallback con datos de muestra, pero aquí lanzamos excepción
            raise ConnectionError("No se pudo conectar a ningún exchange.")

    def get_usdt_pairs(self, min_volume_usd=None, max_pairs=200):
        """
        Obtiene todos los pares que terminan en /USDT y están activos.
        Si se especifica min_volume_usd, filtra por volumen en 24h (requiere tickers).
        Retorna una lista de símbolos.
        """
        exchange = self.exchanges.get('binance')
        if exchange is None:
            # Fallback a lista de pares principales
            fallback_pairs = [
                "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
                "DOGE/USDT", "ADA/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
                "MATIC/USDT", "UNI/USDT", "ATOM/USDT", "LTC/USDT", "BCH/USDT",
                "NEAR/USDT", "ALGO/USDT", "VET/USDT", "ICP/USDT", "FTM/USDT",
                "MANA/USDT", "SAND/USDT", "AXS/USDT", "AAVE/USDT", "MKR/USDT",
                "APE/USDT", "ARB/USDT", "OP/USDT", "SUI/USDT", "SEI/USDT"
            ]
            logger.warning("Usando lista de respaldo de pares USDT.")
            return fallback_pairs[:max_pairs]

        try:
            markets = exchange.load_markets()
            # Filtrar pares USDT activos
            usdt_pairs = []
            for symbol, market in markets.items():
                if symbol.endswith('/USDT') and market.get('active', True):
                    usdt_pairs.append(symbol)

            # Si hay filtro por volumen, obtener tickers
            if min_volume_usd is not None:
                tickers = exchange.fetch_tickers()
                filtered = []
                for symbol in usdt_pairs:
                    ticker = tickers.get(symbol)
                    if ticker and ticker.get('quoteVolume', 0) >= min_volume_usd:
                        filtered.append(symbol)
                usdt_pairs = filtered
                logger.info(f"Filtrados {len(usdt_pairs)} pares con volumen > {min_volume_usd} USD")

            # Limitar cantidad para evitar sobrecarga
            if max_pairs and len(usdt_pairs) > max_pairs:
                usdt_pairs = usdt_pairs[:max_pairs]

            return usdt_pairs
        except Exception as e:
            logger.error(f"Error obteniendo pares USDT: {e}")
            # Fallback
            return ["BTC/USDT", "ETH/USDT", "BNB/USDT"]

    def fetch_ohlcv(self, symbol, timeframe='5m', limit=200, exchange_id='binance'):
        """
        Descarga velas OHLCV para un símbolo dado.
        Retorna (DataFrame, exchange_name) o (None, None) si falla.
        """
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            # Intentar con el primer exchange disponible
            for ex_id, ex in self.exchanges.items():
                if ex is not None:
                    exchange = ex
                    exchange_id = ex_id
                    break
            else:
                logger.error(f"No hay exchanges disponibles para descargar {symbol}")
                return None, None

        try:
            ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
            if not ohlcv:
                logger.warning(f"No se obtuvieron datos para {symbol}")
                return None, None

            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            # Asegurar tipos numéricos
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            df.dropna(inplace=True)
            logger.debug(f"Descargados {len(df)} velas para {symbol} desde {exchange_id}")
            return df, exchange_id
        except Exception as e:
            logger.error(f"Error descargando {symbol} desde {exchange_id}: {e}")
            return None, None

    def fetch_historical(self, symbol, start_date, end_date, timeframe='5m', exchange_id='binance'):
        """
        Descarga datos históricos entre dos fechas (formato string 'YYYY-MM-DD').
        Retorna DataFrame con todas las velas en ese rango.
        """
        exchange = self.exchanges.get(exchange_id)
        if exchange is None:
            for ex_id, ex in self.exchanges.items():
                if ex is not None:
                    exchange = ex
                    exchange_id = ex_id
                    break
            else:
                logger.error(f"No hay exchanges disponibles para histórico de {symbol}")
                return None

        try:
            start_ts = int(datetime.strptime(start_date, '%Y-%m-%d').timestamp() * 1000)
            end_ts = int(datetime.strptime(end_date, '%Y-%m-%d').timestamp() * 1000)
            all_ohlcv = []
            since = start_ts
            # Definir límite por petición (ajustar según exchange)
            limit = 1000
            # Determinar milisegundos por vela según timeframe
            timeframe_seconds = self._timeframe_to_seconds(timeframe)
            if timeframe_seconds is None:
                raise ValueError(f"Timeframe {timeframe} no soportado")
            timeframe_ms = timeframe_seconds * 1000

            while since < end_ts:
                ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=limit)
                if not ohlcv:
                    break
                # Tomar desde el primer timestamp hasta el último
                all_ohlcv.extend(ohlcv)
                # Avanzar al siguiente bloque
                last_ts = ohlcv[-1][0]
                since = last_ts + timeframe_ms
                # Pequeña pausa para no sobrecargar
                time.sleep(exchange.rateLimit / 1000)

            if not all_ohlcv:
                return None

            df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            df.dropna(inplace=True)
            # Filtrar por fechas exactas (por si sobra)
            df = df[(df.index >= start_date) & (df.index <= end_date)]
            return df
        except Exception as e:
            logger.error(f"Error en fetch_historical para {symbol}: {e}")
            return None

    def _timeframe_to_seconds(self, timeframe):
        """Convierte timeframe tipo '1m', '5m', '1h', '1d' a segundos."""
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
        """Obtiene el precio actual de un símbolo."""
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
