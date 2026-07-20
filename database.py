# database.py
# Persistencia de operaciones y estadísticas en SQLite

import sqlite3
import pandas as pd
from datetime import datetime

DB_PATH = 'trades.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            symbol TEXT,
            direction TEXT,
            entry_price REAL,
            exit_price REAL,
            tp REAL,
            sl REAL,
            leverage INTEGER,
            pnl REAL,
            result TEXT,
            exit_reason TEXT,
            duration_min REAL
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            symbol TEXT,
            direction TEXT,
            entry_price REAL,
            tp REAL,
            sl REAL,
            score REAL,
            regime TEXT,
            expiration_min INTEGER
        )
    ''')
    conn.commit()
    conn.close()

def save_trade(trade):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT INTO trades (timestamp, symbol, direction, entry_price, exit_price, tp, sl, leverage, pnl, result, exit_reason, duration_min)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        trade['timestamp'].isoformat(),
        trade['symbol'],
        trade['direction'],
        trade['entry_price'],
        trade['exit_price'],
        trade['tp'],
        trade['sl'],
        trade['leverage'],
        trade['pnl'],
        trade['result'],
        trade['exit_reason'],
        trade['duration_min']
    ))
    conn.commit()
    conn.close()

def get_history(limit=100):
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(f'SELECT * FROM trades ORDER BY timestamp DESC LIMIT {limit}', conn)
    conn.close()
    return df

def get_stats():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query('SELECT * FROM trades', conn)
    conn.close()
    if df.empty:
        return {}
    wins = df[df['result'] == 'win']
    losses = df[df['result'] == 'loss']
    return {
        'total_trades': len(df),
        'win_rate': len(wins) / len(df) if len(df) > 0 else 0,
        'profit_factor': abs(wins['pnl'].sum()) / abs(losses['pnl'].sum()) if len(losses) > 0 and losses['pnl'].sum() != 0 else 0,
        'total_pnl': df['pnl'].sum(),
        'avg_win': wins['pnl'].mean() if len(wins) > 0 else 0,
        'avg_loss': losses['pnl'].mean() if len(losses) > 0 else 0,
        'max_win': wins['pnl'].max() if len(wins) > 0 else 0,
        'max_loss': losses['pnl'].min() if len(losses) > 0 else 0,
    }
