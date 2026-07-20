import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime
from data_engine import DataEngine

# Intentamos importar las funciones de indicadores
try:
    from signal_engine import generate_signal, rank_signals, compute_pidelta_score
    from indicators import compute_adx, compute_ker, detect_regime
except ImportError:
    # Si no existen, creamos versiones dummy (debes reemplazar con las reales)
    def compute_pidelta_score(df):
        return 0.0
    def compute_adx(df):
        return 20.0
    def compute_ker(df):
        return 0.5
    def detect_regime(df):
        return 'Trend'

st.set_page_config(page_title="Junk Toys - Radar de Oportunidades", layout="wide")
st.title("📊 Radar de Señales - Top 10 Long / Top 10 Short")

@st.cache_resource
def init_data_engine():
    return DataEngine()

try:
    data_engine = init_data_engine()
except Exception as e:
    st.error(f"❌ Error de conexión: {e}. Verifica tu red.")
    st.stop()

# ===== PARÁMETROS =====
MIN_SCORE = 0.25
ADX_THRESHOLD = 18
KER_THRESHOLD = 0.35
TIMEFRAME = '5m'
LIMIT = 300          # velas para tener datos suficientes
MAX_PAIRS = 50       # cuántos pares analizar

def analyze_symbol(symbol, df):
    """
    Analiza un símbolo y devuelve un diccionario con todos los indicadores
    y una lista de incumplimientos de filtros.
    """
    if df is None or len(df) < 60:
        return None

    close = df['close']
    current = close.iloc[-1]

    try:
        score = compute_pidelta_score(df)
        adx = compute_adx(df)
        ker = compute_ker(df)
        regime = detect_regime(df)
    except Exception:
        return None

    # Lista de errores de filtros
    filter_errors = []

    # Filtros absolutos (sin dirección)
    if abs(score) < MIN_SCORE:
        filter_errors.append(f"Score {score:.3f} < {MIN_SCORE}")
    if adx < ADX_THRESHOLD:
        filter_errors.append(f"ADX {adx:.1f} < {ADX_THRESHOLD}")
    if ker < KER_THRESHOLD:
        filter_errors.append(f"KER {ker:.3f} < {KER_THRESHOLD}")
    if regime == 'Chop':
        filter_errors.append("Régimen Chop")

    # Confirmación de tendencia
    ema20 = df['close'].ewm(span=20).mean().iloc[-1]
    ema50 = df['close'].ewm(span=50).mean().iloc[-1]

    direction = None
    if score > 0 and current > ema20 and current > ema50:
        direction = 'long'
    elif score < 0 and current < ema20 and current < ema50:
        direction = 'short'
    else:
        if score > 0:
            filter_errors.append("Precio < EMA20 o EMA50 (no confirma long)")
        elif score < 0:
            filter_errors.append("Precio > EMA20 o EMA50 (no confirma short)")
        else:
            filter_errors.append("Score neutral (no hay dirección clara)")

    if direction is None:
        return None

    # Niveles de entrada, stop y take (usando ATR)
    atr = (df['high'] - df['low']).rolling(14).mean().iloc[-1]
    if direction == 'long':
        entry = current
        stop_loss = current - atr * 1.5
        take_profit = current + atr * 2.5
    else:
        entry = current
        stop_loss = current + atr * 1.5
        take_profit = current - atr * 2.5

    return {
        'symbol': symbol,
        'score': score,
        'direction': direction,
        'entry': entry,
        'stop_loss': stop_loss,
        'take_profit': take_profit,
        'regime': regime,
        'adx': adx,
        'ker': ker,
        'passes_filters': len(filter_errors) == 0,
        'filter_errors': filter_errors,
        'current_price': current
    }

# ===== BOTÓN PRINCIPAL =====
if st.button("🔄 Generar ranking ahora"):
    with st.spinner(f"Analizando hasta {MAX_PAIRS} pares..."):
        symbols = data_engine.get_usdt_pairs(min_volume_usd=500000, max_pairs=MAX_PAIRS)
        st.info(f"📈 Analizando {len(symbols)} pares...")

        all_results = []
        progress_bar = st.progress(0)

        for i, symbol in enumerate(symbols):
            progress_bar.progress((i + 1) / len(symbols))
            try:
                df, exchange = data_engine.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=LIMIT)
                if df is not None and len(df) >= 60:
                    result = analyze_symbol(symbol, df)
                    if result:
                        all_results.append(result)
            except Exception:
                continue  # ignoramos errores individuales

        # Separar long y short
        long_candidates = [r for r in all_results if r['direction'] == 'long']
        short_candidates = [r for r in all_results if r['direction'] == 'short']

        # Ordenar: long por score descendente, short por score ascendente (más negativo = mejor)
        long_candidates.sort(key=lambda x: x['score'], reverse=True)
        short_candidates.sort(key=lambda x: x['score'])

        top_long = long_candidates[:10]
        top_short = short_candidates[:10]

        st.session_state['top_long'] = top_long
        st.session_state['top_short'] = top_short
        st.session_state['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state['total_results'] = len(all_results)

# ===== MOSTRAR RESULTADOS =====
if 'top_long' in st.session_state:
    st.success(f"✅ Última actualización: {st.session_state['last_update']} - Candidatos totales: {st.session_state['total_results']}")

    col1, col2 = st.columns(2)

    def mostrar_tabla(df, titulo):
        st.subheader(titulo)
        if df.empty:
            st.info(f"No se encontraron candidatos {titulo.lower()}")
            return
        # Añadir columnas de estado
        df['Pasa filtros'] = df['passes_filters'].apply(lambda x: "✅ Sí" if x else "❌ No")
        df['Motivos'] = df['filter_errors'].apply(lambda x: "; ".join(x) if x else "Todos OK")
        # Seleccionar y ordenar columnas
        cols = ['symbol', 'score', 'entry', 'stop_loss', 'take_profit',
                'regime', 'adx', 'ker', 'Pasa filtros', 'Motivos']
        df = df[[c for c in cols if c in df.columns]]
        # Redondear numéricos
        for c in ['score', 'entry', 'stop_loss', 'take_profit', 'adx', 'ker']:
            if c in df.columns:
                df[c] = df[c].round(3)
        st.dataframe(df, use_container_width=True)

    with col1:
        df_long = pd.DataFrame(st.session_state['top_long'])
        mostrar_tabla(df_long, "🟢 TOP 10 LONG")

    with col2:
        df_short = pd.DataFrame(st.session_state['top_short'])
        mostrar_tabla(df_short, "🔴 TOP 10 SHORT")

else:
    st.info("Presiona 'Generar ranking ahora' para obtener las señales.")
