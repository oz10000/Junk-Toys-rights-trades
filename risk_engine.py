# risk_engine.py
# Apalancamiento dinámico, cooldown, kill‑switch

import pandas as pd
from datetime import datetime, timedelta

class RiskEngine:
    def __init__(self, capital=10.0, max_leverage=5, max_daily_loss_pct=10.0):
        self.capital = capital
        self.max_leverage = max_leverage
        self.max_daily_loss_pct = max_daily_loss_pct
        self.peak_capital = capital
        self.daily_start_capital = capital
        self.consecutive_losses = 0
        self.consecutive_wins = 0
        self.last_trade_time = None
        self.cooldown_until = None
        self.kill_switch = False

    def update_capital(self, new_capital):
        self.capital = new_capital
        if new_capital > self.peak_capital:
            self.peak_capital = new_capital

    def record_trade(self, result):
        if result == 'win':
            self.consecutive_wins += 1
            self.consecutive_losses = 0
        else:
            self.consecutive_losses += 1
            self.consecutive_wins = 0
        self.last_trade_time = datetime.now()

        # Cooldown automático
        if self.consecutive_losses >= 5:
            self.cooldown_until = datetime.now() + timedelta(hours=1)
        elif self.consecutive_losses >= 3:
            self.cooldown_until = datetime.now() + timedelta(minutes=30)

        # Kill‑switch por drawdown
        if self.capital < self.peak_capital * (1 - self.max_daily_loss_pct / 100):
            self.kill_switch = True

    def is_in_cooldown(self):
        if self.kill_switch:
            return True
        if self.cooldown_until and datetime.now() < self.cooldown_until:
            return True
        return False

    def get_leverage(self, volatility_factor=1.0, base_leverage=3):
        """Retorna el apalancamiento ajustado por rachas y volatilidad."""
        adj = 1.0
        if self.consecutive_losses >= 3:
            adj = 0.4
        elif self.consecutive_losses == 2:
            adj = 0.6
        elif self.consecutive_losses == 1:
            adj = 0.8
        # Reducir en alta volatilidad
        adj *= max(0.5, min(1.0, 1.5 / volatility_factor))
        leverage = max(1, int(base_leverage * adj))
        return min(leverage, self.max_leverage)

    def reset_daily(self):
        self.daily_start_capital = self.capital
        self.kill_switch = False
        self.cooldown_until = None
