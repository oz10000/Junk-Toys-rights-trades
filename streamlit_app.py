import streamlit as st
import pandas as pd
from datetime import datetime
from data_engine import DataEngine
from signal_engine import generate_signal, rank_signals

st.set_page_config(page_title="Junk Toys - Radar de Oportunidades", layout="wide")
st.title("📊 Radar de Señales - Top 10 Long / Top 10 Short")

@st.cache_resource
def init_data_engine():
    return DataEngine()

data_engine = init_data_engine()

MIN_SCORE = 0.25
ADX_THRESHOLD = 18
KER_THRESHOLD = 0.35
TIMEFRAME = '5m'
LIMIT = 300

# Si el método no existe, usar lista fija
if not hasattr(data_engine, 'get_usdt_pairs'):
    # Definir una función local que devuelva pares conocidos
    def get_usdt_pairs_fallback(min_volume_usd=None, max_pairs=200):
        return ["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
                "DOGE/USDT", "ADA/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
                "MATIC/USDT", "UNI/USDT", "ATOM/USDT", "LTC/USDT", "BCH/USDT",
                "NEAR/USDT", "ALGO/USDT", "VET/USDT", "ICP/USDT", "FTM/USDT"]
    data_engine.get_usdt_pairs = get_usdt_pairs_fallback

if st.button("🔄 Generar ranking ahora"):
    with st.spinner("Analizando todos los pares..."):
        symbols = data_engine.get_usdt_pairs(min_volume_usd=500000)
        st.write(f"📈 Analizando {len(symbols)} pares...")
        all_signals = []
        progress_bar = st.progress(0)
        for i, symbol in enumerate(symbols):
            progress_bar.progress((i+1)/len(symbols))
            df, exchange = data_engine.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=LIMIT)
            if df is not None and len(df) >= 60:
                sig = generate_signal(symbol, df, min_score=MIN_SCORE,
                                      adx_threshold=ADX_THRESHOLD,
                                      ker_threshold=KER_THRESHOLD)
                if sig:
                    all_signals.append(sig)

        long_signals = [s for s in all_signals if s.get('direction') == 'long']
        short_signals = [s for s in all_signals if s.get('direction') == 'short']

        long_signals.sort(key=lambda x: x['score'], reverse=True)
        short_signals.sort(key=lambda x: x['score'])

        top_long = long_signals[:10]
        top_short = short_signals[:10]

        st.session_state['top_long'] = top_long
        st.session_state['top_short'] = top_short
        st.session_state['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state['total_signals'] = len(all_signals)

if 'top_long' in st.session_state:
    st.success(f"✅ Última actualización: {st.session_state['last_update']} - Señales totales: {st.session_state['total_signals']}")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🟢 TOP 10 LONG")
        if st.session_state['top_long']:
            df_long = pd.DataFrame(st.session_state['top_long'])
            df_long = df_long[['symbol', 'score', 'entry', 'stop_loss', 'take_profit', 'regime', 'adx', 'ker']]
            df_long['score'] = df_long['score'].round(3)
            df_long['entry'] = df_long['entry'].round(2)
            df_long['stop_loss'] = df_long['stop_loss'].round(2)
            df_long['take_profit'] = df_long['take_profit'].round(2)
            st.dataframe(df_long, use_container_width=True)
        else:
            st.info("No se encontraron señales LONG")

    with col2:
        st.subheader("🔴 TOP 10 SHORT")
        if st.session_state['top_short']:
            df_short = pd.DataFrame(st.session_state['top_short'])
            df_short = df_short[['symbol', 'score', 'entry', 'stop_loss', 'take_profit', 'regime', 'adx', 'ker']]
            df_short['score'] = df_short['score'].round(3)
            df_short['entry'] = df_short['entry'].round(2)
            df_short['stop_loss'] = df_short['stop_loss'].round(2)
            df_short['take_profit'] = df_short['take_profit'].round(2)
            st.dataframe(df_short, use_container_width=True)
        else:
            st.info("No se encontraron señales SHORT")

else:
    st.info("Presiona 'Generar ranking ahora' para obtener las señales.")
