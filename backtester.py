# backtester.py
# Backtesting profesional con ejecución realista

import pandas as pd
import numpy as np
from datetime import timedelta
from signal_engine import generate_signal, rank_signals
from risk_engine import RiskEngine
from database import save_trade

class Backtester:
    def __init__(self, symbol, df, capital=10.0, leverage=3, commission=0.0004, slippage=0.0005):
        self.symbol = symbol
        self.df = df
        self.capital = capital
        self.leverage = leverage
        self.commission = commission
        self.slippage = slippage
        self.trades = []
        self.equity_curve = [capital]
        self.risk_engine = RiskEngine(capital)

    def run(self, min_score=0.38, adx_threshold=24, ker_threshold=0.52):
        df = self.df.copy()
        active_trade = None
        entry_price = None
        entry_time = None
        tp = None
        sl = None
        direction = None

        for i in range(len(df)):
            current = df.iloc[i]
            current_time = current.name
            current_price = current['close']

            # Si hay operación activa, gestionar trailing y salidas
            if active_trade:
                # Simular trailing stop simple (por simplicidad, trailing fijo)
                if direction == 'Long':
                    if current_price >= tp:
                        exit_price = tp
                        exit_reason = 'TP'
                        result = 'win'
                    elif current_price <= sl:
                        exit_price = sl
                        exit_reason = 'SL'
                        result = 'loss'
                    else:
                        # Trailing (actualizar SL)
                        new_sl = current_price * 0.992  # 0.8% de trailing
                        if new_sl > sl:
                            sl = new_sl
                        continue
                else:  # Short
                    if current_price <= tp:
                        exit_price = tp
                        exit_reason = 'TP'
                        result = 'win'
                    elif current_price >= sl:
                        exit_price = sl
                        exit_reason = 'SL'
                        result = 'loss'
                    else:
                        new_sl = current_price * 1.008
                        if new_sl < sl:
                            sl = new_sl
                        continue

                # Cerrar operación
                pnl = self._calculate_pnl(entry_price, exit_price, direction, self.leverage)
                pnl -= self.commission * 2 * self.leverage * entry_price  # comisiones
                duration = (current_time - entry_time).total_seconds() / 60
                trade = {
                    'timestamp': current_time,
                    'symbol': self.symbol,
                    'direction': direction,
                    'entry_price': entry_price,
                    'exit_price': exit_price,
                    'tp': tp,
                    'sl': sl,
                    'leverage': self.leverage,
                    'pnl': pnl,
                    'result': result,
                    'exit_reason': exit_reason,
                    'duration_min': duration
                }
                self.trades.append(trade)
                self.capital += pnl
                self.equity_curve.append(self.capital)
                self.risk_engine.update_capital(self.capital)
                self.risk_engine.record_trade(result)
                active_trade = False
                entry_price = None
                tp = None
                sl = None
                direction = None
                continue

            # Si no hay operación, buscar señal
            if not active_trade and not self.risk_engine.is_in_cooldown():
                signal = generate_signal(self.symbol, df.iloc[:i+1], min_score, adx_threshold, ker_threshold)
                if signal:
                    # Simular ejecución a mercado con slippage
                    entry_price = current_price * (1 + np.random.uniform(-self.slippage, self.slippage))
                    direction = signal['direction']
                    tp = signal['tp']
                    sl = signal['sl']
                    active_trade = True
                    entry_time = current_time
                    # Ajustar tamaño según capital y riesgo
                    size = (self.capital * self.leverage) / entry_price
                    # (No se almacena el tamaño en este ejemplo simplificado)

        # Cerrar posiciones abiertas al final
        if active_trade and len(df) > 0:
            last = df.iloc[-1]
            exit_price = last['close']
            pnl = self._calculate_pnl(entry_price, exit_price, direction, self.leverage)
            self.capital += pnl
            self.equity_curve.append(self.capital)

        return self._get_metrics()

    def _calculate_pnl(self, entry, exit, direction, leverage):
        if direction == 'Long':
            return (exit - entry) * leverage
        else:
            return (entry - exit) * leverage

    def _get_metrics(self):
        if not self.trades:
            return {'total_trades': 0, 'win_rate': 0, 'profit_factor': 0}
        df_trades = pd.DataFrame(self.trades)
        wins = df_trades[df_trades['result'] == 'win']
        losses = df_trades[df_trades['result'] == 'loss']
        total = len(df_trades)
        wr = len(wins) / total if total > 0 else 0
        pf = abs(wins['pnl'].sum()) / abs(losses['pnl'].sum()) if len(losses) > 0 and losses['pnl'].sum() != 0 else 0
        return {
            'total_trades': total,
            'win_rate': wr,
            'profit_factor': pf,
            'total_pnl': df_trades['pnl'].sum(),
            'max_drawdown': self._compute_drawdown(),
            'trades_df': df_trades
        }

    def _compute_drawdown(self):
        equity = np.array(self.equity_curve)
        peak = np.maximum.accumulate(equity)
        dd = (peak - equity) / peak * 100
        return dd.max()
