import os
import sys
import json
import time
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, timezone, timedelta

# Import strategy functions (expects strategy.py in the same directory)
import strategy

# Kraken symbol mappings
KRAKEN_SYMBOLS = {
    'EUR-USD.KRAKEN': {'kraken_pair': 'EURUSD', 'base': 'EUR', 'is_usd_base': False},
    'GBP-USD.KRAKEN': {'kraken_pair': 'GBPUSD', 'base': 'GBP', 'is_usd_base': False},
    'AUD-USD.KRAKEN': {'kraken_pair': 'AUDUSD', 'base': 'AUD', 'is_usd_base': False},
    'USD-CAD.KRAKEN': {'kraken_pair': 'USDCAD', 'base': 'USD', 'is_usd_base': True},
    'USD-CHF.KRAKEN': {'kraken_pair': 'USDCHF', 'base': 'USD', 'is_usd_base': True}
}

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36'

def fetch_kraken_data():
    closes_dict = {}
    prices_dict = {}
    last_moves_dict = {}
    
    for symbol, info in KRAKEN_SYMBOLS.items():
        kpair = info['kraken_pair']
        # OHLC
        ohlc_url = f'https://api.kraken.com/0/public/OHLC?pair={kpair}&interval=60'
        req = urllib.request.Request(ohlc_url, headers={'User-Agent': USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if data.get('error'):
                    continue
                result = data.get('result', {})
                # Find the non-last key
                candles = None
                for k, v in result.items():
                    if k != 'last' and isinstance(v, list):
                        candles = v
                        break
                if not candles:
                    continue
                # Extract close prices (index 4)
                closes = [float(c[4]) for c in candles]
                closes_dict[symbol] = closes
                
                if len(closes) >= 2:
                    last_moves_dict[symbol] = (closes[-1] - closes[-2]) / closes[-2]
                else:
                    last_moves_dict[symbol] = 0.0
        except Exception as e:
            print(f'Error fetching OHLC for {symbol}: {e}', file=sys.stderr)

        # Ticker
        ticker_url = f'https://api.kraken.com/0/public/Ticker?pair={kpair}'
        req = urllib.request.Request(ticker_url, headers={'User-Agent': USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if data.get('error'):
                    continue
                result = data.get('result', {})
                for k, v in result.items():
                    if isinstance(v, dict) and 'c' in v:
                        prices_dict[symbol] = float(v['c'][0])
                        break
        except Exception as e:
            print(f'Error fetching Ticker for {symbol}: {e}', file=sys.stderr)
            
    return closes_dict, prices_dict, last_moves_dict

def api_request(method, endpoint, api_url, api_key, body=None):
    url = f'{api_url}{endpoint}'
    headers = {
        'User-Agent': USER_AGENT,
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode('utf-8'))

def load_state(state_file):
    if os.path.exists(state_file):
        try:
            with open(state_file, 'r') as f:
                return json.load(f)
        except Exception:
            pass
    return {
        'counter': 0,
        'peak_equity': 100000.0,
        'cooldowns': {},
        'fills_estimate': 0,
        'last_cycle_time': 0
    }

def save_state(state_file, state):
    try:
        with open(state_file, 'w') as f:
            json.dump(state, f)
    except Exception as e:
        print(f'Error saving state: {e}', file=sys.stderr)

def run_bot(dry_run=False, once=False):
    api_key = os.environ.get('CT_API_KEY', '')
    commit8 = os.environ.get('RACE_COMMIT8', 'abcdef01')
    api_url = os.environ.get('PREDICTED_API_URL', 'https://predicted.gg')
    state_file = os.environ.get('STATE_FILE', 'bot_state.json')
    deadline_str = os.environ.get('DEADLINE_UTC', '2027-01-04T22:00:00Z')
    
    # Parse deadline
    try:
        if deadline_str.endswith('Z'):
            deadline_str = deadline_str[:-1] + '+00:00'
        deadline_dt = datetime.fromisoformat(deadline_str)
    except Exception:
        deadline_dt = datetime(2027, 1, 4, 22, 0, tzinfo=timezone.utc)

    state = load_state(state_file)
    
    while True:
        cycle_start = time.time()
        now_dt = datetime.now(timezone.utc)
        
        # Check deadline and flattening period (90 mins before deadline)
        time_to_deadline = (deadline_dt - now_dt).total_seconds()
        flatten_mode = time_to_deadline <= 90 * 60 and time_to_deadline > 0
        is_past_deadline = time_to_deadline <= 0

        try:
            # 1. Fetch Kraken data
            closes_dict, prices_dict, last_moves_dict = fetch_kraken_data()
            
            # 2. Fetch Account & Positions from Predicted API (if not dry run)
            equity = 100000.0
            in_session = True
            positions = {}
            
            if not dry_run:
                try:
                    account_data = api_request('GET', '/v1/account', api_url, api_key)
                    domains = account_data.get('domains', [])
                    for d in domains:
                        if d.get('domain') == 'fx':
                            equity = float(d.get('domain_equity', equity))
                            in_session = bool(d.get('in_session', True))
                            break
                except Exception as e:
                    print(f'Failed to fetch account: {e}', file=sys.stderr)
                    
                try:
                    pos_data = api_request('GET', '/v1/positions', api_url, api_key)
                    for item in pos_data.get('items', []):
                        sym = item.get('symbol')
                        qty = float(item.get('qty', 0.0))
                        avg_price = float(item.get('avg_entry_price', item.get('average_price', 0.0)))
                        if sym:
                            positions[sym] = {'qty': qty, 'avg_price': avg_price}
                except Exception as e:
                    print(f'Failed to fetch positions: {e}', file=sys.stderr)

            # Peak equity guard update
            if equity > state['peak_equity']:
                state['peak_equity'] = equity
            
            peak_drawdown = (state['peak_equity'] - equity) / state['peak_equity']
            peak_guard_triggered = peak_drawdown > 0.01

            # Clean expired cooldowns
            now_ts = time.time()
            cooldowns = state.get('cooldowns', {})
            active_cooldowns = {sym: exp for sym, exp in cooldowns.items() if exp > now_ts}
            state['cooldowns'] = active_cooldowns

            # 3. Compute signals & target weights
            signals = {}
            for symbol, closes in closes_dict.items():
                if len(closes) >= 48:
                    signals[symbol] = strategy.trend_signal(closes)
                else:
                    signals[symbol] = {'direction': 0, 'strength': 0.0}

            target_weights = strategy.target_weights(signals)

            # If peak guard triggered or past deadline or flatten mode or not in session, adjust targets
            if is_past_deadline:
                target_weights = {s: 0.0 for s in KRAKEN_SYMBOLS}
            elif peak_guard_triggered or not in_session:
                target_weights = {s: 0.0 for s in KRAKEN_SYMBOLS}
            elif flatten_mode:
                target_weights = {s: 0.0 for s in KRAKEN_SYMBOLS}

            # 4. Risk check & Cooldown application
            # Check stops/takes on current positions
            orders_to_place = []
            
            for symbol, pos_info in positions.items():
                qty = pos_info['qty']
                avg_price = pos_info['avg_price']
                if abs(qty) > 1e-6 and symbol in prices_dict and avg_price > 0:
                    mark_price = prices_dict[symbol]
                    direction = 1 if qty > 0 else -1
                    # stop_pct = 0.008 (0.8%), take_pct = 0.012 (1.2%)
                    rc = strategy.risk_check(avg_price, mark_price, direction, stop_pct=0.008, take_pct=0.012)
                    if rc in ('stop', 'take'):
                        # Force target weight to 0 and trigger 12h cooldown
                        target_weights[symbol] = 0.0
                        active_cooldowns[symbol] = now_ts + 12 * 3600

            # Filter target weights by cooldowns and last hourly move rule
            for symbol in list(target_weights.keys()):
                if symbol in active_cooldowns:
                    target_weights[symbol] = 0.0
                else:
                    # Never trade a pair whose last hourly move exceeds 0.6% against the intended direction
                    intended_dir = 1 if target_weights[symbol] > 0 else (-1 if target_weights[symbol] < 0 else 0)
                    last_move = last_moves_dict.get(symbol, 0.0)
                    if intended_dir == 1 and last_move < -0.006:
                        target_weights[symbol] = 0.0
                    elif intended_dir == -1 and last_move > 0.006:
                        target_weights[symbol] = 0.0

            # Rebalance logic and quantity diffs
            total_gross = sum(abs(w) for w in target_weights.values())
            if total_gross > 1.20:
                # Scale down proportionally if over cap
                scale = 1.20 / total_gross
                target_weights = {s: w * scale for s in target_weights.items()}

            for symbol, info in KRAKEN_SYMBOLS.items():
                if symbol not in prices_dict:
                    continue
                price = prices_dict[symbol]
                weight = target_weights.get(symbol, 0.0)
                
                # Compute desired signed quantity
                if info['is_usd_base']:
                    desired_qty = equity * weight
                else:
                    desired_qty = (equity * weight) / price if price > 0 else 0.0
                
                # Round to 2 decimals
                desired_qty = round(desired_qty, 2)
                
                current_info = positions.get(symbol, {'qty': 0.0})
                current_qty = current_info['qty']
                
                diff_qty = desired_qty - current_qty
                
                # Rebalance condition: diff exceeds 20% of target quantity or position is flat (and target non-zero)
                should_rebalance = False
                if abs(current_qty) < 1e-6 and abs(desired_qty) >= 1.0:
                    should_rebalance = True
                elif abs(desired_qty) > 1e-6 and abs(diff_qty) >= 0.20 * abs(desired_qty):
                    should_rebalance = True
                elif abs(desired_qty) < 1e-6 and abs(current_qty) >= 1.0:
                    should_rebalance = True

                if should_rebalance and abs(diff_qty) >= 1.0:
                    # Slice plan: slice notional about 8000 USD, min slice notional 500 USD
                    price_val = price if price > 0 else 1.0
                    notional_diff = abs(diff_qty * price_val)
                    estimated_slices = max(1, int(notional_diff / 8000))
                    if estimated_slices > 12:
                        estimated_slices = 12
                        
                    slices = strategy.slice_plan(diff_qty, estimated_slices)
                    for s_qty in slices:
                        if abs(s_qty) >= 0.01:
                            orders_to_place.append({
                                'symbol': symbol,
                                'side': 'buy' if s_qty > 0 else 'sell',
                                'qty': round(abs(s_qty), 2)
                            })

            # Limit total orders per cycle to at most 12
            if len(orders_to_place) > 12:
                orders_to_place = orders_to_place[:12]

            # Execute orders
            if dry_run:
                print(json.dumps({
                    'equity': equity,
                    'in_session': in_session,
                    'peak_drawdown': peak_drawdown,
                    'flatten_mode': flatten_mode,
                    'target_weights': target_weights,
                    'orders_planned': orders_to_place
                }, indent=2))
            else:
                if in_session and not peak_guard_triggered:
                    for ord_info in orders_to_place:
                        state['counter'] += 1
                        client_order_id = f'mf1.{commit8}.{state["counter"]}'
                        body = {
                            'client_order_id': client_order_id,
                            'symbol': ord_info['symbol'],
                            'asset_class': 'fx',
                            'side': ord_info['side'],
                            'qty': f'{ord_info["qty"]:.2f}',
                            'type': 'market',
                            'time_in_force': 'gtc'
                        }
                        try:
                            res = api_request('POST', '/v1/orders', api_url, api_key, body)
                            if res:
                                state['fills_estimate'] += 1
                        except Exception as e:
                            print(f'Order placement failed for {ord_info}: {e}', file=sys.stderr)

            state['last_cycle_time'] = time.time()
            save_state(state_file, state)

        except Exception as e:
            print(f'Error in main loop cycle: {e}', file=sys.stderr)

        if once or is_past_deadline and not flatten_mode:
            break

        # Sleep to maintain 900s interval
        elapsed = time.time() - cycle_start
        sleep_time = max(10.0, 900.0 - elapsed)
        time.sleep(sleep_time)

def main():
    dry_run = '--dry-run' in sys.argv
    once = '--once' in sys.argv or dry_run
    run_bot(dry_run=dry_run, once=once)

if __name__ == '__main__':
    main()
