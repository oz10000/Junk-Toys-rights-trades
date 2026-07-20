import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime
from data_engine import DataEngine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ===== INDICADORES (con fallback dummy) =====
try:
    from signal_engine import compute_pidelta_score
    from indicators import compute_adx, compute_ker, detect_regime
except ImportError:
    def compute_pidelta_score(df):
        return np.random.uniform(-1, 1)
    def compute_adx(df):
        return np.random.uniform(10, 40)
    def compute_ker(df):
        return np.random.uniform(0.1, 0.8)
    def detect_regime(df):
        return np.random.choice(['Trend', 'Chop', 'Indefinido'])
    logger.warning("Usando funciones dummy para indicadores")

st.set_page_config(page_title="Junk Toys - Radar de Oportunidades", layout="wide")
st.title("📊 Radar de Señales - Top 10 Long / Top 10 Short")

@st.cache_resource
def init_data_engine():
    return DataEngine()

try:
    data_engine = init_data_engine()
except Exception as e:
    st.error(f"Error de conexión: {e}")
    st.stop()

# ===== PARÁMETROS SUAVES PARA PRUEBAS =====
MIN_SCORE = 0.05
ADX_THRESHOLD = 5
KER_THRESHOLD = 0.1
TIMEFRAME = '5m'
LIMIT = 300
MAX_PAIRS = 50

def analyze_symbol(symbol, df):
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

    filter_errors = []
    if abs(score) < MIN_SCORE:
        filter_errors.append(f"Score {score:.3f} < {MIN_SCORE}")
    if adx < ADX_THRESHOLD:
        filter_errors.append(f"ADX {adx:.1f} < {ADX_THRESHOLD}")
    if ker < KER_THRESHOLD:
        filter_errors.append(f"KER {ker:.3f} < {KER_THRESHOLD}")
    if regime == 'Chop':
        filter_errors.append("Régimen Chop")

    # Asignar dirección por signo del score (independientemente de EMAs)
    if score > 0:
        direction = 'long'
        ema20 = close.ewm(span=20).mean().iloc[-1]
        ema50 = close.ewm(span=50).mean().iloc[-1]
        if not (current > ema20 and current > ema50):
            filter_errors.append("Precio no confirma long (EMA20/EMA50)")
    elif score < 0:
        direction = 'short'
        ema20 = close.ewm(span=20).mean().iloc[-1]
        ema50 = close.ewm(span=50).mean().iloc[-1]
        if not (current < ema20 and current < ema50):
            filter_errors.append("Precio no confirma short (EMA20/EMA50)")
    else:
        return None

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

if st.button("🔄 Generar ranking ahora"):
    with st.spinner(f"Analizando hasta {MAX_PAIRS} pares..."):
        symbols = data_engine.get_usdt_pairs(min_volume_usd=500000, max_pairs=MAX_PAIRS)
        st.info(f"📈 Analizando {len(symbols)} pares...")
        all_results = []
        progress_bar = st.progress(0)
        for i, symbol in enumerate(symbols):
            progress_bar.progress((i+1)/len(symbols))
            try:
                df, _ = data_engine.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=LIMIT)
                if df is not None and len(df) >= 60:
                    res = analyze_symbol(symbol, df)
                    if res:
                        all_results.append(res)
            except Exception:
                continue
        long_candidates = [r for r in all_results if r['direction'] == 'long']
        short_candidates = [r for r in all_results if r['direction'] == 'short']
        long_candidates.sort(key=lambda x: x['score'], reverse=True)
        short_candidates.sort(key=lambda x: x['score'])
        st.session_state['top_long'] = long_candidates[:10]
        st.session_state['top_short'] = short_candidates[:10]
        st.session_state['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state['total_results'] = len(all_results)

if 'top_long' in st.session_state:
    st.success(f"✅ Última actualización: {st.session_state['last_update']} - Candidatos totales: {st.session_state['total_results']}")
    col1, col2 = st.columns(2)
    def mostrar_tabla(df, titulo):
        st.subheader(titulo)
        if df.empty:
            st.info(f"No se encontraron candidatos {titulo.lower()}")
            return
        df['Pasa filtros'] = df['passes_filters'].apply(lambda x: "✅ Sí" if x else "❌ No")
        df['Motivos'] = df['filter_errors'].apply(lambda x: "; ".join(x) if x else "Todos OK")
        cols = ['symbol', 'score', 'entry', 'stop_loss', 'take_profit', 'regime', 'adx', 'ker', 'Pasa filtros', 'Motivos']
        df = df[[c for c in cols if c in df.columns]]
        for c in ['score', 'entry', 'stop_loss', 'take_profit', 'adx', 'ker']:
            if c in df.columns:
                df[c] = df[c].round(3)
        st.dataframe(df, use_container_width=True)
    with col1:
        mostrar_tabla(pd.DataFrame(st.session_state['top_long']), "🟢 TOP 10 LONG")
    with col2:
        mostrar_tabla(pd.DataFrame(st.session_state['top_short']), "🔴 TOP 10 SHORT")
else:
    st.info("Presiona 'Generar ranking ahora' para obtener las señales.")
