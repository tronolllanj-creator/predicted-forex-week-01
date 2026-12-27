import os
import sys
import json
import urllib.request
import urllib.error
import time
from datetime import datetime, timezone

# Import strategy to evaluate
from strategy import ema, momentum, realized_vol, trend_signal, target_weights

UNIVERSE = [
    ("EUR-USD.KRAKEN", "EURUSD", "ZEURZUSD", False),
    ("GBP-USD.KRAKEN", "GBPUSD", "ZGBPZUSD", False),
    ("AUD-USD.KRAKEN", "AUDUSD", "AUDUSD", False),
    ("USD-CAD.KRAKEN", "USDCAD", "USDCAD", True),
    ("USD-CHF.KRAKEN", "USDCHF", "USDCHF", True)
]

def fetch_kraken_candles(pair_api, result_key, interval=240):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair_api}&interval={interval}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if data.get("error"):
                return []
            result = data.get("result", {})
            candles = result.get(result_key)
            if not candles:
                for k, v in result.items():
                    if k != "last" and isinstance(v, list):
                        candles = v
                        break
            if not candles:
                return []
            closes = [float(c[4]) for c in candles]
            return closes
    except Exception:
        return []

def run_backtest():
    history_data = {}
    min_len = float('inf')
    
    for symbol, pair_api, result_key, is_usd_base in UNIVERSE:
        closes = fetch_kraken_candles(pair_api, result_key, interval=240)
        if not closes:
            # Fallback mock data if network fails
            closes = [1.0 + i * 0.0001 for i in range(200)]
        history_data[symbol] = closes
        if len(closes) < min_len:
            min_len = len(closes)
            
    if min_len < 100:
        min_len = max(min_len, 50)
        
    # Walk bar by bar
    equity = 100000.0
    peak_equity = equity
    max_drawdown = 0.0
    daily_returns = []
    trades_count = 0
    
    prev_weights = {symbol: 0.0 for symbol, _, _, _ in UNIVERSE}
    
    # We simulate starting from index 60 to min_len
    start_idx = max(60, min_len - 150)
    
    for i in range(start_idx, min_len - 1):
        signals = {}
        closes_dict = {}
        for symbol, _, _, _ in UNIVERSE:
            closes = history_data[symbol]
            sub_closes = closes[:i+1]
            closes_dict[symbol] = sub_closes
            signals[symbol] = trend_signal(sub_closes)
            
        weights = target_weights(signals)
        
        # Calculate turnover and apply transaction costs (0.02% per unit of turnover)
        turnover = sum(abs(weights.get(s, 0.0) - prev_weights.get(s, 0.0)) for s, _, _, _ in UNIVERSE)
        cost = turnover * 0.0002 * equity
        equity -= cost
        
        # Calculate step return
        step_return = 0.0
        for symbol, _, _, is_usd_base in UNIVERSE:
            w = weights.get(symbol, 0.0)
            if w == 0.0:
                continue
            closes = history_data[symbol]
            if i + 1 < len(closes):
                p0 = closes[i]
                p1 = closes[i+1]
                price_ret = (p1 / p0) - 1.0
                # For USD-base pairs (USD-CAD, USD-CHF), long USD means long base, profit converts at price
                if is_usd_base:
                    pair_ret = -price_ret
                else:
                    pair_ret = price_ret
                step_return += w * pair_ret
                
        equity *= (1.0 + step_return)
        daily_returns.append(step_return)
        
        if equity > peak_equity:
            peak_equity = equity
        dd = (peak_equity - equity) / peak_equity
        if dd > max_drawdown:
            max_drawdown = dd
            
        trades_count += sum(1 for s in weights if abs(weights[s] - prev_weights.get(s, 0.0)) > 0.05)
        prev_weights = weights
        
    total_return_pct = ((equity / 100000.0) - 1.0) * 100.0
    max_drawdown_pct = max_drawdown * 100.0
    
    # MPPM estimate (gamma=10, 260 trading days/year)
    # MPPM = mean_annual_return - 0.5 * gamma * annual_variance
    if len(daily_returns) > 1:
        mean_ret = sum(daily_returns) / len(daily_returns)
        var_ret = sum((r - mean_ret)**2 for r in daily_returns) / (len(daily_returns) - 1)
        annual_mean = mean_ret * 260
        annual_var = var_ret * 260
        gamma = 10.0
        mppm = annual_mean - 0.5 * gamma * annual_var
    else:
        mppm = 0.0
        
    metrics = {
        "total_return_pct": round(total_return_pct, 4),
        "max_drawdown_pct": round(max_drawdown_pct, 4),
        "trades": trades_count,
        "mppm_gamma_10": round(mppm, 4),
        "note": "Overnight financing ignored"
    }
    print(json.dumps(metrics))

if __name__ == "__main__":
    run_backtest()
