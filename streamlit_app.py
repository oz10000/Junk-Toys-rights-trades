import streamlit as st
import pandas as pd
from datetime import datetime
from data_engine import DataEngine
from signal_engine import generate_signal, rank_signals

st.set_page_config(page_title="Junk Toys - Radar de Oportunidades", layout="wide")
st.title("📊 Radar de Señales - Top 10 Long / Top 10 Short")

# Inicializar DataEngine (con caché para no reconectar cada vez)
@st.cache_resource
def init_data_engine():
    return DataEngine()

try:
    data_engine = init_data_engine()
except ConnectionError as e:
    st.error(f"❌ Error de conexión: {e}. Verifica tu internet o que Binance esté accesible.")
    st.stop()

# Parámetros ajustables
MIN_SCORE = 0.25
ADX_THRESHOLD = 18
KER_THRESHOLD = 0.35
TIMEFRAME = '5m'
LIMIT = 300
MAX_PAIRS = 50  # Aumenta si quieres más, pero cuidado con rate limit

if st.button("🔄 Generar ranking ahora"):
    with st.spinner(f"Analizando hasta {MAX_PAIRS} pares..."):
        symbols = data_engine.get_usdt_pairs(min_volume_usd=500000, max_pairs=MAX_PAIRS)
        st.info(f"📈 Analizando {len(symbols)} pares...")
        all_signals = []
        progress_bar = st.progress(0)

        for i, symbol in enumerate(symbols):
            progress_bar.progress((i + 1) / len(symbols))
            try:
                df, exchange = data_engine.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=LIMIT)
                if df is not None and len(df) >= 60:
                    sig = generate_signal(symbol, df, min_score=MIN_SCORE,
                                          adx_threshold=ADX_THRESHOLD,
                                          ker_threshold=KER_THRESHOLD)
                    if sig:
                        all_signals.append(sig)
            except Exception as e:
                # Solo mostramos warning en el log, no en la interfaz para no saturar
                # st.warning(f"Error con {symbol}: {e}")  # opcional
                continue

        # Separar long y short
        long_signals = [s for s in all_signals if s.get('direction') == 'long']
        short_signals = [s for s in all_signals if s.get('direction') == 'short']

        # Ordenar
        long_signals.sort(key=lambda x: x['score'], reverse=True)
        short_signals.sort(key=lambda x: x['score'])  # más negativo = mejor short

        top_long = long_signals[:10]
        top_short = short_signals[:10]

        st.session_state['top_long'] = top_long
        st.session_state['top_short'] = top_short
        st.session_state['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state['total_signals'] = len(all_signals)

# Mostrar resultados
if 'top_long' in st.session_state:
    st.success(f"✅ Última actualización: {st.session_state['last_update']} - Señales totales: {st.session_state['total_signals']}")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🟢 TOP 10 LONG")
        if st.session_state['top_long']:
            df_long = pd.DataFrame(st.session_state['top_long'])
            # Columnas a mostrar
            cols = ['symbol', 'score', 'entry', 'stop_loss', 'take_profit', 'regime', 'adx', 'ker']
            df_long = df_long[[c for c in cols if c in df_long.columns]]
            df_long = df_long.round(3) if not df_long.empty else df_long
            st.dataframe(df_long, use_container_width=True)
        else:
            st.info("No se encontraron señales LONG")

    with col2:
        st.subheader("🔴 TOP 10 SHORT")
        if st.session_state['top_short']:
            df_short = pd.DataFrame(st.session_state['top_short'])
            cols = ['symbol', 'score', 'entry', 'stop_loss', 'take_profit', 'regime', 'adx', 'ker']
            df_short = df_short[[c for c in cols if c in df_short.columns]]
            df_short = df_short.round(3) if not df_short.empty else df_short
            st.dataframe(df_short, use_container_width=True)
        else:
            st.info("No se encontraron señales SHORT")

else:
    st.info("Presiona 'Generar ranking ahora' para obtener las señales.")
