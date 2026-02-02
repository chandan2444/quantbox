import time
import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timedelta

# --- RICH UI IMPORTS ---
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.align import Align
from rich.console import Console
from rich import box

# --- CONFIGURATION ---
PAIRS = ["USDJPY=X", "GBPJPY=X", "EURUSD=X", "GBPUSD=X", "AUDUSD=X"] 
RISK_PCT = 0.02
RR_RATIO = 1.5 
DB_FILE = "database.json"
TRAILING_TRIGGER_PIPS = 10 

# --- STATE ---
balance = 1000.0
position = None
trade_history = []
console = Console()

def load_data():
    global balance, trade_history
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r') as f:
                data = json.load(f)
                balance = data.get('balance', 1000.0)
                trade_history = data.get('history', [])
        except: pass

def save_data():
    with open(DB_FILE, 'w') as f:
        json.dump({'balance': balance, 'history': trade_history}, f, indent=4)

def get_ist_time():
    utc_now = datetime.utcnow()
    ist_now = utc_now + timedelta(hours=5, minutes=30)
    return ist_now.strftime('%H:%M:%S')

def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def analyze_pairs():
    results = []
    
    for symbol in PAIRS:
        try:
            df = yf.download(symbol, period="5d", interval="5m", progress=False)
            if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.droplevel(1)
            if df.empty or len(df) < 50: continue

            close = df['Close']
            price = float(close.iloc[-1])
            vol = float(close.pct_change().rolling(window=5).std().iloc[-1] * 10000)
            sma_5 = float(close.rolling(window=5).mean().iloc[-1])
            sma_20 = float(close.rolling(window=20).mean().iloc[-1])
            rsi = float(calculate_rsi(close).iloc[-1])
            
            regime = "WAIT"
            signal = "-"
            strategy = "-"
            score = 0
            
            # LOGIC
            trend_strength = abs(sma_5 - sma_20) * 10000
            
            if vol > 15 or trend_strength > 20:
                regime = "TREND"
                strategy = "BREAKOUT"
                score = trend_strength + (vol / 2)
                if sma_5 > sma_20: signal = "BUY"
                elif sma_5 < sma_20: signal = "SELL"
            else:
                regime = "RANGE"
                strategy = "REVERSAL"
                score = 20 - vol
                if rsi < 30: 
                    signal = "BUY"
                    score += 50
                elif rsi > 70: 
                    signal = "SELL"
                    score += 50
            
            results.append({
                "PAIR": symbol.replace("=X", ""),
                "PRICE": price,
                "VOL": vol,
                "RSI": rsi,
                "REGIME": regime,
                "STRAT": strategy,
                "SIGNAL": signal,
                "SCORE": score
            })
        except: continue
            
    return sorted(results, key=lambda x: x['SCORE'], reverse=True)

# --- THE CALM UI LAYOUT ---
def make_layout():
    layout = Layout()
    layout.split(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1),
        Layout(name="status", size=3)
    )
    layout["body"].split_row(
        Layout(name="scanner", ratio=2),
        Layout(name="details", ratio=1)
    )
    layout["details"].split_column(
        Layout(name="active_trade", ratio=1),
        Layout(name="history", ratio=2)
    )
    return layout

def update_ui(layout, snapshot, ist_time, status_msg):
    # 1. HEADER
    header_table = Table.grid(expand=True)
    header_table.add_column(justify="left", ratio=1)
    header_table.add_column(justify="right")
    header_table.add_row(
        f"[bold cyan]QUANTBOX v7.1[/] | [dim]HYDERABAD HUB[/]",
        f"🕒 {ist_time} | [bold yellow]💰 ${balance:.2f}[/]"
    )
    layout["header"].update(Panel(header_table, style="blue on black"))

    # 2. SCANNER (Left Side)
    table = Table(box=box.SIMPLE, expand=True, show_edge=False)
    table.add_column("PAIR", style="bold cyan")
    table.add_column("PRICE", justify="right")
    table.add_column("REGIME", justify="center")
    table.add_column("RSI", justify="center")
    table.add_column("SCORE", justify="right")
    table.add_column("ACTION", justify="center")

    for row in snapshot:
        # Subtle coloring
        regime_c = "blue" if row['REGIME']=="TREND" else "magenta"
        rsi_c = "green" if row['RSI'] < 30 else ("red" if row['RSI'] > 70 else "dim white")
        act_c = "green" if row['SIGNAL']=="BUY" else ("red" if row['SIGNAL']=="SELL" else "dim")
        
        table.add_row(
            row['PAIR'],
            f"{row['PRICE']:.3f}",
            f"[{regime_c}]{row['REGIME']}[/]",
            f"[{rsi_c}]{row['RSI']:.0f}[/]",
            f"{row['SCORE']:.0f}",
            f"[{act_c}]{row['SIGNAL']}[/]"
        )
    layout["scanner"].update(Panel(table, title="📡 LIVE MARKET", border_style="cyan"))

    # 3. ACTIVE TRADE (Top Right)
    if position:
        c = "green" if position['pnl'] >= 0 else "red"
        content = f"""
[bold {c}]{position['symbol']} {position['type']}[/]
Amt: {position['lots']:.2f} Lots
[bold {c}]P&L: ${position['pnl']:.2f}[/]
SL:  {position['sl']:.4f}
"""
        layout["active_trade"].update(Panel(Align.center(content), title="🎫 ACTIVE", border_style="green"))
    else:
        layout["active_trade"].update(Panel(Align.center("[dim]Scanning...[/]"), title="🎫 ACTIVE", border_style="dim white"))

    # 4. HISTORY (Bottom Right)
    hist_table = Table.grid(expand=True)
    hist_table.add_column("Time")
    hist_table.add_column("Pair")
    hist_table.add_column("P&L", justify="right")
    
    for t in reversed(trade_history[-6:]):
        c = "green" if t['pnl'] > 0 else "red"
        hist_table.add_row(
            f"[dim]{t['time']}[/]",
            t['pair'],
            f"[{c}]${t['pnl']:.2f}[/]"
        )
    layout["history"].update(Panel(hist_table, title="📜 HISTORY", border_style="white"))

    # 5. STATUS BAR
    layout["status"].update(Panel(f"[dim]{status_msg}[/]", style="black"))

    return layout

def main():
    global position, balance, trade_history
    load_data()
    
    layout = make_layout()
    
    # screen=True enables the Alternate Buffer (No flickering)
    with Live(layout, refresh_per_second=2, screen=True) as live:
        while True:
            ist_time = get_ist_time()
            market_snapshot = analyze_pairs()
            best_pair = market_snapshot[0] if market_snapshot else None
            status_msg = "System Active. Scanning for setups..."
            
            # --- TRADING LOGIC ---
            if position:
                current_data = next((item for item in market_snapshot if item["PAIR"] == position['symbol']), None)
                if current_data:
                    price = current_data['PRICE']
                    pnl = 0
                    close_reason = None
                    is_jpy = "JPY" in position['symbol']
                    pip_multiplier = 100 if is_jpy else 10000
                    pip_val = 0.01 if is_jpy else 0.0001
                    
                    if position['type'] == 'BUY':
                        pnl = (price - position['entry']) * position['units']
                        if position['strat'] == "BREAKOUT":
                            profit_pips = (price - position['entry']) * pip_multiplier
                            if profit_pips > TRAILING_TRIGGER_PIPS:
                                 position['sl'] = max(position['sl'], position['entry'] + (2 * pip_val))
                        if price <= position['sl']: close_reason = "SL"
                        elif price >= position['tp']: close_reason = "TP"
                    else:
                        pnl = (position['entry'] - price) * position['units']
                        if position['strat'] == "BREAKOUT":
                            profit_pips = (position['entry'] - price) * pip_multiplier
                            if profit_pips > TRAILING_TRIGGER_PIPS:
                                 position['sl'] = min(position['sl'], position['entry'] - (2 * pip_val))
                        if price >= position['sl']: close_reason = "SL"
                        elif price <= position['tp']: close_reason = "TP"
                    
                    position['pnl'] = pnl
                    status_msg = f"Managing {position['symbol']} Trade..."
                    
                    if close_reason:
                        balance += pnl
                        trade_history.append({'id': position['id'], 'time': ist_time, 'pair': position['symbol'], 'type': position['type'], 'result': close_reason, 'pnl': pnl, 'balance': balance})
                        save_data()
                        position = None

            elif best_pair and best_pair['SCORE'] > 25:
                if best_pair['SIGNAL'] in ["BUY", "SELL"]:
                    risk_amt = balance * RISK_PCT
                    is_jpy = "JPY" in best_pair['PAIR']
                    sl_pips = (best_pair['VOL'] * (0.01 if is_jpy else 0.0001) * 2.0)
                    min_sl = 0.05 if is_jpy else 0.0005
                    if sl_pips < min_sl: sl_pips = min_sl
                    pip_val = 0.01 if is_jpy else 0.0001
                    units = risk_amt / (sl_pips / pip_val)
                    lots = units / 1000
                    price = best_pair['PRICE']
                    current_rr = RR_RATIO
                    if best_pair['STRAT'] == "REVERSAL": current_rr = 1.2
                    
                    if best_pair['SIGNAL'] == "BUY":
                        sl = price - sl_pips
                        tp = price + (sl_pips * current_rr)
                    else:
                        sl = price + sl_pips
                        tp = price - (sl_pips * current_rr)
                    
                    position = {'id': len(trade_history) + 1, 'symbol': best_pair['PAIR'], 'type': best_pair['SIGNAL'], 'strat': best_pair['STRAT'], 'entry': price, 'sl': sl, 'tp': tp, 'units': units, 'lots': lots, 'pnl': 0.0}
                    status_msg = f"EXECUTING {best_pair['SIGNAL']} on {best_pair['PAIR']}"

            # Update Layout
            update_ui(layout, market_snapshot, ist_time, status_msg)

if __name__ == "__main__":
    main()
