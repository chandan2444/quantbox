import time
import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timedelta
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
balance = 1000.0
position = None
trade_history = []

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
            
            # RSI Calculation
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = float(100 - (100 / (1 + rs)).iloc[-1])

            regime = "WAIT"
            signal = "-"
            score = 0
            
            trend_strength = abs(sma_5 - sma_20) * 10000
            
            if vol > 12 or trend_strength > 15:
                regime = "TREND"
                score = trend_strength + (vol / 2)
                if sma_5 > sma_20: signal = "BUY"
                elif sma_5 < sma_20: signal = "SELL"
            else:
                regime = "RANGE"
                score = 20 - vol
                if rsi < 30: 
                    signal = "BUY"
                    score += 50
                elif rsi > 70: 
                    signal = "SELL"
                    score += 50
            
            results.append({
                "PAIR": symbol.replace("=X", ""), "PRICE": price, "VOL": vol, 
                "RSI": rsi, "REGIME": regime, "SIGNAL": signal, "SCORE": score
            })
        except: continue
    return sorted(results, key=lambda x: x['SCORE'], reverse=True)

def generate_layout(snapshot, status_msg, ist_time):
    layout = Layout()
    layout.split(Layout(name="header", size=3), Layout(name="body", ratio=1), Layout(name="status", size=3))
    layout["body"].split_row(Layout(name="scanner", ratio=2), Layout(name="details", ratio=1))
    layout["details"].split_column(Layout(name="active_trade", ratio=1), Layout(name="history", ratio=2))
    
    # Header
    header = Table.grid(expand=True)
    header.add_column(justify="left", ratio=1)
    header.add_column(justify="right")
    header.add_row(f"[bold cyan]QUANTBOX v7.2[/]", f"🕒 {ist_time} | 💰 ${balance:.2f}")
    layout["header"].update(Panel(header, style="blue on black"))
    
    # Scanner
    table = Table(box=box.SIMPLE, expand=True)
    table.add_column("PAIR", style="cyan")
    table.add_column("PRICE", justify="right")
    table.add_column("RSI", justify="center")
    table.add_column("SIG", justify="center")
    for row in snapshot:
        sig_c = "green" if row['SIGNAL'] == "BUY" else ("red" if row['SIGNAL'] == "SELL" else "dim")
        table.add_row(row['PAIR'], f"{row['PRICE']:.3f}", f"{row['RSI']:.0f}", f"[{sig_c}]{row['SIGNAL']}[/]")
    layout["scanner"].update(Panel(table, title="📡 LIVE MARKET", border_style="cyan"))
    
    # Active Trade
    content = "[dim]Scanning...[/]"
    if position:
        c = "green" if position['pnl'] >= 0 else "red"
        content = f"[bold {c}]{position['symbol']} {position['type']}[/]\nP&L: ${position['pnl']:.2f}"
    layout["active_trade"].update(Panel(Align.center(content), title="🎫 ACTIVE", border_style="green"))
    
    # History
    hist = Table.grid(expand=True)
    hist.add_column("Time"); hist.add_column("P&L", justify="right")
    for t in reversed(trade_history[-5:]):
        c = "green" if t['pnl'] > 0 else "red"
        hist.add_row(t['time'], f"[{c}]${t['pnl']:.2f}[/]")
    layout["history"].update(Panel(hist, title="📜 HISTORY"))
    
    layout["status"].update(Panel(f"[dim]{status_msg}[/]", style="black"))
    return layout

def main():
    global position, balance, trade_history
    load_data()
    with Live(refresh_per_second=2, screen=True) as live:
        while True:
            try:
                ist_time = get_ist_time()
                snapshot = analyze_pairs()
                best = snapshot[0] if snapshot else None
                msg = "Scanning..."
                
                if position:
                    curr = next((x for x in snapshot if x["PAIR"] == position['symbol']), None)
                    if curr:
                        price = curr['PRICE']
                        pnl = (price - position['entry']) * position['units'] if position['type'] == 'BUY' else (position['entry'] - price) * position['units']
                        position['pnl'] = pnl
                        if pnl < -5 or pnl > 10: # Simple TP/SL for test
                            balance += pnl
                            trade_history.append({'time': ist_time, 'pair': position['symbol'], 'pnl': pnl})
                            save_data()
                            position = None
                            
                elif best and best['SIGNAL'] in ["BUY", "SELL"] and best['SCORE'] > 20:
                    position = {'symbol': best['PAIR'], 'type': best['SIGNAL'], 'entry': best['PRICE'], 'units': 1000, 'pnl': 0}
                    msg = f"ENTERED {best['PAIR']}"

                live.update(generate_layout(snapshot, msg, ist_time))
            except Exception as e:
                pass
            time.sleep(1)

if __name__ == "__main__":
    main()
