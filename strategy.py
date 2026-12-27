import math
MAX_GROSS_EXPOSURE_AFTER_LOSS = 0.5  # Cap gross exposure further following a losing day

def ema(values, period):
    if not values:
        return []
    out = []
    k = 2.0 / (period + 1.0)
    prev = values[0]
    out.append(prev)
    for v in values[1:]:
        prev = v * k + prev * (1.0 - k)
        out.append(prev)
    return out

def momentum(closes, lookback):
    if len(closes) <= lookback:
        return 0.0
    return (closes[-1] - closes[-lookback]) / closes[-lookback]

def realized_vol(closes, period=24):
    if len(closes) < 2:
        return 0.001
    rets = []
    for i in range(1, len(closes)):
        r = (closes[i] - closes[i-1]) / closes[i-1]
        rets.append(r)
    sample = rets[-period:] if len(rets) >= period else rets
    if not sample:
        return 0.001
    mean_r = sum(sample) / len(sample)
    var = sum((x - mean_r) ** 2 for x in sample) / len(sample)
    vol = math.sqrt(var)
    return max(vol, 0.0001)

def trend_signal(closes):
    if len(closes) < 48:
        return {
            'direction': 0,
            'strength': 0.0,
            'fast_ema': closes[-1] if closes else 0.0,
            'slow_ema': closes[-1] if closes else 0.0,
            'momentum': 0.0,
            'volatility': 0.001
        }
    fast_list = ema(closes, 12)
    slow_list = ema(closes, 48)
    f_val = fast_list[-1]
    s_val = slow_list[-1]
    mom24 = momentum(closes, 24)
    vol = realized_vol(closes, 24)
    
    gap = (f_val - s_val) / s_val
    norm_gap = gap / vol
    
    direction = 0
    if norm_gap > 0.5 and mom24 > 0:
        direction = 1
    elif norm_gap < -0.5 and mom24 < 0:
        direction = -1
        
    strength = min(max(abs(norm_gap) / 3.0, 0.0), 1.0)
    if abs(norm_gap) < 0.2:
        direction = 0
        strength = 0.0
        
    return {
        'direction': direction,
        'strength': strength,
        'fast_ema': f_val,
        'slow_ema': s_val,
        'momentum': mom24,
        'volatility': vol
    }

def target_weights(signals):
    syms = list(signals.keys())
    raw = {}
    for s in syms:
        sig = signals[s]
        d = sig['direction']
        st = sig['strength']
        v = sig['volatility']
        if d == 0 or st < 0.25:
            raw[s] = 0.0
        else:
            raw[s] = d * (st / v)
            
    active_count = sum(1 for s in raw if raw[s] != 0.0)
    if active_count == 0:
        return {s: 0.0 for s in syms}
        
    # Normalize raw weights to satisfy per-pair and gross constraints
    total_mag = sum(abs(w) for w in raw.values())
    scale = 1.0
    if total_mag > 1.20:
        scale = 1.20 / total_mag
        
    weights = {}
    for s in syms:
        w = raw[s] * scale
        if w > 0.35:
            w = 0.35
        elif w < -0.35:
            w = -0.35
        weights[s] = w
        
    # USD leg dampening: EUR/GBP/AUD long means short USD (+ sign for base is long base, short USD). USD-CAD/USD-CHF long means long USD.
    usd_long_exposure = 0.0
    usd_short_exposure = 0.0
    for s, w in weights.items():
        if 'USD' in s:
            if s.startswith('USD-'):
                if w > 0:
                    usd_long_exposure += w
                else:
                    usd_short_exposure += abs(w)
            else:
                # e.g. EUR-USD means base is EUR, quote is USD. Long EUR-USD = long EUR, short USD.
                if w > 0:
                    usd_short_exposure += w
                else:
                    usd_long_exposure += abs(w)
                    
    if usd_long_exposure > 0 and usd_short_exposure > 0:
        damp = 0.85
        for s in weights:
            weights[s] *= damp
            
    final_mag = sum(abs(w) for w in weights.values())
    if final_mag > 1.20:
        s_factor = 1.20 / final_mag
        for s in weights:
            weights[s] *= s_factor
            
    return weights

def slice_plan(target_qty, slices):
    if slices <= 1:
        return [round(target_qty, 2)]
    base_slice = target_qty / slices
    plan = []
    running = 0.0
    for i in range(slices - 1):
        val = round(base_slice, 2)
        plan.append(val)
        running += val
    remainder = round(target_qty - running, 2)
    plan.append(remainder)
    return plan

def risk_check(entry_price, mark_price, direction, stop_pct=0.008, take_pct=0.012):
    if entry_price <= 0:
        return 'hold'
    signed_ret = direction * (mark_price / entry_price - 1.0)
    if signed_ret <= -stop_pct:
        return 'stop'
    if signed_ret >= take_pct:
        return 'take'
    return 'hold'
