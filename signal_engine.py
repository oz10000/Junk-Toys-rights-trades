# signal_engine.py
# Generación de señales y ranking de oportunidades

import pandas as pd
import numpy as np
from core_engine import compute_pidelta_score, adx, ker, ema, atr, classify_regime

def generate_signal(symbol, df, min_score=0.38, adx_threshold=24, ker_threshold=0.52):
    """Retorna un dict con la señal o None."""
    if df is None or len(df) < 60:
        return None

    score = compute_pidelta_score(df)
    if abs(score) < min_score:
        return None

    adx_val = adx(df, 24).iloc[-1]
    ker_val = ker(df['close'], 10).iloc[-1]
    if adx_val < adx_threshold or ker_val < ker_threshold:
        return None

    regime, reg_conf = classify_regime(df)
    if regime == 'Chop':
        return None

    # Confirmación con EMA de 15m (simulada con el mismo df)
    ema15 = ema(df['close'], 20).iloc[-1]
    direction = 'Long' if score > 0 else 'Short'
    current = df['close'].iloc[-1]
    if direction == 'Long' and current < ema15:
        return None
    if direction == 'Short' and current > ema15:
        return None

    entry = current
    atr_val = atr(df, 12).iloc[-1]
    tp_mult = 2.5 if regime in ['Tendencia Fuerte', 'Expansión'] else 2.0
    sl_mult = 1.0 if regime in ['Tendencia Fuerte', 'Expansión'] else 1.2

    if direction == 'Long':
        tp = max(entry + atr_val * tp_mult, entry * 1.005)
        sl = min(entry - atr_val * sl_mult, entry * 0.995)
    else:
        tp = min(entry - atr_val * tp_mult, entry * 0.995)
        sl = max(entry + atr_val * sl_mult, entry * 1.005)

    speed = abs(df['close'].pct_change(5).sum() * 100)
    expiration = max(5, min(30, int(20 / (speed + 0.1))))

    return {
        'symbol': symbol,
        'direction': direction,
        'entry': entry,
        'tp': tp,
        'sl': sl,
        'score': score,
        'adx': adx_val,
        'ker': ker_val,
        'regime': regime,
        'regime_conf': reg_conf,
        'expiration_minutes': expiration,
        'atr': atr_val,
        'speed': speed,
        'timestamp': pd.Timestamp.now()
    }

def rank_signals(signals, max_positions=1):
    """Ordena las señales por score y devuelve la mejor."""
    if not signals:
        return []
    # Priorizar por score y régimen
    signals.sort(key=lambda x: (x['score'], x['regime_conf']), reverse=True)
    return signals[:max_positions]
