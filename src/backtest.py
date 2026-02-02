import yfinance as yf
import pandas as pd
import numpy as np
from tabulate import tabulate

# --- CONFIGURATION (MUST MATCH v6.3) ---
PAIRS = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X"]
INITIAL_CAPITAL = 1000
RISK_PCT = 0.02
RR_RATIO = 2.0
TRAILING_TRIGGER_PIPS = 10

def run_backtest():
    print(f"⏳ Downloading 60 Days of Data for Backtesting...")
    print(f"   (This might take a minute...)")
    
    # Download bulk data
    data = yf.download(PAIRS, period="60d", interval="5m", progress=False, group_by='ticker')
    
    overall_stats = []
    
    for symbol in PAIRS:
        print(f"   👉 Testing {symbol}...")
        
        # Prepare Data
        if isinstance(data.columns, pd.MultiIndex):
            df = data[symbol].copy()
        else:
            df = data.copy()
            
        df = df.dropna()
        if len(df) < 50: continue

        # --- INDICATORS (VECTORIZED FOR SPEED) ---
        # 1. SMA
        df['SMA5'] = df['Close'].rolling(window=5).mean()
        df['SMA20'] = df['Close'].rolling(window=20).mean()
        
        # 2. Volatility
        df['VOL'] = df['Close'].pct_change().rolling(window=5).std() * 20000
        
        # 3. Strategy Logic (Simulating the Loop)
        balance = INITIAL_CAPITAL
        position = None
        trade_count = 0
        wins = 0
        losses = 0
        
        # Iterate through history (Simulate "Live")
        # Starting from index 20 to have MA data
        for i in range(20, len(df)):
            curr_candle = df.iloc[i]
            price = float(curr_candle['Close'])
            vol = float(curr_candle['VOL'])
            sma5 = float(curr_candle['SMA5'])
            sma20 = float(curr_candle['SMA20'])
            
            # --- MANAGE TRADE ---
            if position:
                result = None
                pnl = 0
                
                # Check High/Low for hits
                low = float(curr_candle['Low'])
                high = float(curr_candle['High'])
                
                if position['type'] == 'BUY':
                    # Trailing Stop Logic simulation
                    profit_pips = (high - position['entry']) * 10000
                    if profit_pips > TRAILING_TRIGGER_PIPS:
                         position['sl'] = max(position['sl'], position['entry'] + 0.0005)

                    if low <= position['sl']: result = "SL"
                    elif high >= position['tp']: result = "TP"
                    elif sma5 < sma20: result = "EXIT"
                    
                    if result:
                        exit_price = position['sl'] if result == "SL" else (position['tp'] if result == "TP" else price)
                        pnl = (exit_price - position['entry']) * position['units']
                        
                elif position['type'] == 'SELL':
                    profit_pips = (position['entry'] - low) * 10000
                    if profit_pips > TRAILING_TRIGGER_PIPS:
                         position['sl'] = min(position['sl'], position['entry'] - 0.0005)

                    if high >= position['sl']: result = "SL"
                    elif low <= position['tp']: result = "TP"
                    elif sma5 > sma20: result = "EXIT"
                    
                    if result:
                        exit_price = position['sl'] if result == "SL" else (position['tp'] if result == "TP" else price)
                        pnl = (position['entry'] - exit_price) * position['units']

                if result:
                    balance += pnl
                    trade_count += 1
                    if pnl > 0: wins += 1
                    else: losses += 1
                    position = None
                    continue

            # --- ENTRY LOGIC ---
            if position is None:
                trend_diff = abs(sma5 - sma20) * 15000
                score = trend_diff + (vol / 2)
                
                if score > 15 and vol > 8 and vol < 60:
                    signal = None
                    if sma5 > sma20: signal = "BUY"
                    elif sma5 < sma20: signal = "SELL"
                    
                    if signal:
                        risk_amt = balance * RISK_PCT
                        sl_pips = (vol * 0.001 * 1.5)
                        if sl_pips < 0.0005: sl_pips = 0.0005
                        units = risk_amt / sl_pips
                        
                        if signal == "BUY":
                            sl = price - sl_pips
                            tp = price + (sl_pips * RR_RATIO)
                        else:
                            sl = price + sl_pips
                            tp = price - (sl_pips * RR_RATIO)
                        
                        position = {
                            'type': signal,
                            'entry': price,
                            'sl': sl,
                            'tp': tp,
                            'units': units
                        }
        
        # Save Stats
        win_rate = (wins / trade_count * 100) if trade_count > 0 else 0
        net_profit = balance - INITIAL_CAPITAL
        overall_stats.append([symbol.replace("=X", ""), trade_count, f"{win_rate:.1f}%", f"${net_profit:.2f}"])

    print("\n\n📊 BACKTEST REPORT (LAST 60 DAYS - 5m Timeframe)")
    print(tabulate(overall_stats, headers=["Pair", "Trades", "Win Rate", "Net Profit"], tablefmt="fancy_grid"))

if __name__ == "__main__":
    run_backtest()
