#!/bin/bash
echo "======================================="
echo "🚀 BUILDING QUANT BOX (INDIA MODE)..."
echo "======================================="

# Install Docker
sudo apt-get update -qq
sudo apt-get install -y docker.io docker-compose -qq
sudo usermod -aG docker $USER

# Create project folders
mkdir -p src logs config

# Create the Engine (Using Yahoo Finance - No Key Needed)
cat << 'PYTHON' > src/main.py
import time
import yfinance as yf

print("\n" + "="*50)
print("   ✅ QUANT BOX IS ALIVE (Developer Mode)")
print("   📡 Data Source: Yahoo Finance (No Keys Needed)")
print("="*50)

symbols = ["EURUSD=X", "^NSEI"] # Euro and Nifty 50

while True:
    try:
        data = yf.download(symbols, period="1d", interval="1m", progress=False)
        
        # Get latest close prices
        euro_price = data['Close']['EURUSD=X'].iloc[-1]
        nifty_price = data['Close']['^NSEI'].iloc[-1]

        print(f"📊 LIVE MARKETS:")
        print(f"   🇪🇺 EUR/USD: {euro_price:.5f}")
        print(f"   🇮🇳 NIFTY 50: {nifty_price:.2f}")
        print("-" * 30)
        
    except Exception as e:
        print(f"   ⚠️  Fetching... ({str(e)[:20]})")
    
    time.sleep(10) # Update every 10 seconds
PYTHON

# Create Docker Config (With yfinance library)
cat << 'DOCKER' > docker-compose.yml
version: '3'
services:
  trader:
    image: python:3.9-slim
    volumes:
      - .:/app
    working_dir: /app
    command: sh -c "pip install yfinance > /dev/null 2>&1 && python3 -u src/main.py"
DOCKER

echo "======================================="
echo "✅ BUILD COMPLETE. NO KEYS REQUIRED."
echo "======================================="
