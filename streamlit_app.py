# streamlit_app.py
# Interfaz final para el operador manual

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from data_engine import DataEngine
from signal_engine import generate_signal, rank_signals
from risk_engine import RiskEngine
from database import get_history, get_stats, init_db

# Inicializar base de datos
init_db()

st.set_page_config(page_title="Golden Capital Engine Ω", layout="centered")
st.title("🕹🃏♥️🎲🎴 JUNK TOYS ENGINE Ω🎃🎃🎁🎎🛒📍")
st.caption("Manual Execution Terminal – Decisión instantánea")

# Configuración del usuario
capital = st.sidebar.number_input("Capital (USDT)", value=10.0, step=1.0)
max_leverage = st.sidebar.slider("Apalancamiento máximo", 1, 10, 5)
universe = st.sidebar.multiselect(
    "Activos a analizar",
    ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT", "ADA/USDT"],
    default=["SOL/USDT", "BTC/USDT", "ETH/USDT"]
)

# Estado del sistema (persistente)
if 'risk_engine' not in st.session_state:
    st.session_state.risk_engine = RiskEngine(capital, max_leverage)

# Botón de actualización
if st.button("🔄 Actualizar señal"):
    data_engine = DataEngine()
    signals = []
    for symbol in universe:
        try:
            df, ex = data_engine.fetch_ohlcv(symbol, timeframe='5m', limit=200)
            sig = generate_signal(symbol, df)
            if sig:
                signals.append(sig)
        except Exception as e:
            st.warning(f"No se pudo obtener datos de {symbol}: {e}")

    if not signals:
        st.error("⛔ No hay oportunidad con ventaja estadística en este momento.")
        st.info("Espera el siguiente análisis (5 minutos).")
    else:
        best = rank_signals(signals, max_positions=1)[0]
        # Aplicar gestión de riesgo
        risk = st.session_state.risk_engine
        if risk.is_in_cooldown():
            st.warning(f"⏳ Cooldown activo hasta {risk.cooldown_until.strftime('%H:%M')}")
            st.stop()

        leverage = risk.get_leverage(volatility_factor=best['atr'] / best['entry'] * 100)
        # Mostrar señal
        st.success(f"✅ SEÑAL ACTIVA – {best['symbol']}")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Acción", "COMPRAR LONG" if best['direction'] == 'Long' else "VENDER SHORT")
            st.metric("Precio actual", f"{best['entry']:.4f}")
            st.metric("Zona de entrada", f"{best['entry']*0.998:.4f} - {best['entry']*1.002:.4f}")
            st.metric("Tiempo disponible", f"{best['expiration_minutes']} minutos")
        with col2:
            st.metric("Apalancamiento", f"{leverage}x")
            st.metric("Take Profit", f"{best['tp']:.4f} (+{((best['tp']/best['entry']-1)*100):.2f}%)")
            st.metric("Trailing Stop", "Activ. 0.3%, Dist. 1.2 ATR")
            st.metric("Riesgo actual", "Bajo" if leverage < 3 else "Medio")

        # Instrucciones
        st.markdown("---")
        st.subheader("📋 INSTRUCCIONES DE EJECUCIÓN")
        st.markdown(f"""
        1. **Abrir orden a mercado** en {best['symbol']}
        2. **Aplicar apalancamiento {leverage}x**
        3. **Colocar Take Profit** en {best['tp']:.4f}
        4. **Colocar Stop Loss** en {best['sl']:.4f}
        5. **Configurar Trailing Stop**: activación +0.3%, distancia 1.2 ATR
        6. **Esperar resultado**. El sistema se actualizará automáticamente.
        """)

        # Estadísticas de racha
        st.markdown("---")
        st.subheader("📊 ESTADO DE RACHA")
        st.write(f"Victorias consecutivas: {risk.consecutive_wins}")
        st.write(f"Pérdidas consecutivas: {risk.consecutive_losses}")
        if risk.cooldown_until:
            st.info(f"Cooldown programado hasta {risk.cooldown_until.strftime('%H:%M')}")

# Historial y estadísticas
st.sidebar.markdown("---")
if st.sidebar.button("📈 Ver historial"):
    history = get_history(20)
    stats = get_stats()
    if not history.empty:
        st.dataframe(history[['symbol', 'direction', 'entry_price', 'exit_price', 'pnl', 'result']])
    if stats:
        st.metric("Win Rate", f"{stats.get('win_rate', 0)*100:.1f}%")
        st.metric("Profit Factor", f"{stats.get('profit_factor', 0):.2f}")
        st.metric("Total PnL", f"{stats.get('total_pnl', 0):.2f} USDT")
