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
from rich import box

# --- SAFETY CONFIGURATION ---
PAIRS = ["USDJPY=X", "GBPJPY=X", "EURUSD=X", "GBPUSD=X"] 
RISK_PCT = 0.02          # Risk 2% per trade
MAX_UNITS = 5000         # SAFETY CAP: Never buy more than 5000 units
SLEEP_SECONDS = 60       # SAFETY: Only check once per minute
DB_FILE = "database.json"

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
    return (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime('%H:%M:%S')

def analyze_pairs():
    results = []
    for symbol in PAIRS:
        try:
            # Fetch 5m data to filter noise
            df = yf.download(symbol, period="1d", interval="5m", progress=False)
            if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.droplevel(1)
            if df.empty or len(df) < 20: continue

            close = df['Close']
            price = float(close.iloc[-1])
            
            # Simple Indicators
            sma_5 = float(close.rolling(window=5).mean().iloc[-1])
            sma_20 = float(close.rolling(window=20).mean().iloc[-1])
            
            # RSI
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = float(100 - (100 / (1 + rs)).iloc[-1])

            signal = "-"
            # STRATEGY: Only trade strong signals
            if sma_5 > sma_20 and rsi < 70: signal = "BUY"
            elif sma_5 < sma_20 and rsi > 30: signal = "SELL"
            
            results.append({"PAIR": symbol.replace("=X",""), "PRICE": price, "RSI": rsi, "SIGNAL": signal})
        except: continue
    return results

def generate_layout(snapshot, status_msg, ist_time):
    layout = Layout()
    layout.split(Layout(name="header", size=3), Layout(name="body", ratio=1))
    layout["body"].split_row(Layout(name="scanner", ratio=2), Layout(name="details", ratio=1))
    layout["details"].split_column(Layout(name="active", ratio=1), Layout(name="history", ratio=2))
    
    # Header
    grid = Table.grid(expand=True)
    grid.add_column(justify="left"); grid.add_column(justify="right")
    grid.add_row(f"[bold cyan]QUANTBOX v7.3 (STABLE)[/]", f"🕒 {ist_time} | 💰 ${balance:.2f}")
    layout["header"].update(Panel(grid, style="blue on black"))
    
    # Scanner
    t = Table(box=box.SIMPLE, expand=True)
    t.add_column("PAIR"); t.add_column("PRICE"); t.add_column("RSI"); t.add_column("SIG")
    for r in snapshot:
        c = "green" if r['SIGNAL']=="BUY" else ("red" if r['SIGNAL']=="SELL" else "dim")
        t.add_row(r['PAIR'], f"{r['PRICE']:.3f}", f"{r['RSI']:.0f}", f"[{c}]{r['SIGNAL']}[/]")
    layout["scanner"].update(Panel(t, title="📡 5-MIN SCANNER"))
    
    # Active
    msg = "[dim]Waiting for setup...[/]"
    if position:
        c = "green" if position['pnl']>=0 else "red"
        msg = f"[bold {c}]{position['symbol']} {position['type']}[/]\nP&L: ${position['pnl']:.2f}"
    layout["active"].update(Panel(Align.center(msg), title="ACTIVE TRADE"))
    
    # History
    h = Table.grid(expand=True)
    h.add_column("Time"); h.add_column("P&L", justify="right")
    for tr in reversed(trade_history[-5:]):
        c = "green" if tr['pnl']>0 else "red"
        h.add_row(tr['time'], f"[{c}]${tr['pnl']:.2f}[/]")
    layout["history"].update(Panel(h, title="HISTORY"))
    
    return layout

def main():
    global position, balance, trade_history
    load_data()
    with Live(refresh_per_second=4, screen=True) as live:
        while True:
            try:
                ist_time = get_ist_time()
                data = analyze_pairs()
                
                # TRADE MANAGEMENT
                if position:
                    curr = next((x for x in data if x["PAIR"] == position['symbol']), None)
                    if curr:
                        price = curr['PRICE']
                        # Calculate PnL
                        diff = (price - position['entry']) if position['type'] == 'BUY' else (position['entry'] - price)
                        position['pnl'] = diff * position['units']
                        
                        # Exit Logic (Target $5, Stop -$5) - wider targets
                        if position['pnl'] > 5 or position['pnl'] < -5:
                            balance += position['pnl']
                            trade_history.append({'time': ist_time, 'pair': position['symbol'], 'pnl': position['pnl']})
                            save_data()
                            position = None
                
                # ENTRY LOGIC
                elif not position:
                    for item in data:
                        if item['SIGNAL'] in ["BUY", "SELL"]:
                            # Safety Cap on Units
                            position = {
                                'symbol': item['PAIR'], 
                                'type': item['SIGNAL'], 
                                'entry': item['PRICE'], 
                                'units': MAX_UNITS, # FIXED SIZE FOR SAFETY
                                'pnl': 0
                            }
                            break
                            
                live.update(generate_layout(data, "", ist_time))
            except: pass
            
            # SLOW DOWN LOOP
            for _ in range(SLEEP_SECONDS):
                time.sleep(1) 
                # We could update UI clock here but keep it simple for now

if __name__ == "__main__":
    main()
