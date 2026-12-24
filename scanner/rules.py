"""MA8 / MA33 setup rules for 15-minute and 1-hour candles. Used by both the live scanner and the backtest.

Candles k: rows of [open_time_ms, open, high, low, close, quote_volume], closed candles only.
scan(k) walks every candle once and returns events; the live scanner acts on events of the last candle.

RETEST    MA8 crosses above MA33 after a downtrend, price runs away from MA33, comes back and touches it.
PULLBACK  price pumped 50% / 100% / 150%+ and comes down to MA33 for the first time since the high.
Each setup has two stages: TOUCH (price is at MA33) and BOUNCE (a candle closes green, back above MA33).
"""
import numpy as np

P = dict(fast=8, slow=33, tol_min=0.010, tol_atr=0.35, tol_max=0.03, below=14, run=0.02, life=72,
         pump_win=72, pump_life=168, confirm=8, fail=0.03)
# 15m candles are smaller, so a touch must be closer. Pumps are still measured over days, not candles.
P15 = dict(P, tol_min=0.005, tol_max=0.02, run=0.012, pump_win=192, pump_life=288, fail=0.02)
RULES = {60: P, 15: P15}


def sma(x, n):
    o = np.full(len(x), np.nan)
    if len(x) >= n:
        s = np.cumsum(np.r_[0.0, x])
        o[n - 1:] = (s[n:] - s[:-n]) / n
    return o


def atr_pct(h, l, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    return sma(np.maximum(h, pc) - np.minimum(l, pc), n) / c


def indicators(k, p=P):
    o, h, l, c = k[:, 1], k[:, 2], k[:, 3], k[:, 4]
    a = atr_pct(h, l, c)
    return dict(m8=sma(c, p['fast']), m33=sma(c, p['slow']), atr=a,
                tol=np.clip(np.nan_to_num(a * p['tol_atr']), p['tol_min'], p['tol_max']))


def tier(gain):
    return 150 if gain >= 1.5 else 100 if gain >= 1.0 else 50


def scan(k, p=P):
    n = len(k)
    ev = []
    if n < p['slow'] + 4:
        return ev
    ind = indicators(k, p)
    m8, m33, tol, atr = ind['m8'], ind['m33'], ind['tol'], ind['atr']
    o, h, l, c = k[:, 1], k[:, 2], k[:, 3], k[:, 4]
    A = None   # retest state
    B = None   # pullback state
    wait = []  # touches waiting for a bounce
    for i in range(p['slow'], n):
        up = m8[i] > m33[i]
        near = l[i] <= m33[i] * (1 + tol[i])
        slope = m33[i] / m33[i - 3] - 1 if i >= p['slow'] + 2 else 0.0

        # confirm or cancel earlier touches first, so a touch and its bounce are never the same candle
        keep = []
        for w in wait:
            w['low'] = min(w['low'], l[i])
            if c[i] < m33[i] * (1 - p['fail']) or i - w['i'] > p['confirm']:
                continue
            if c[i] > m33[i] and c[i] > o[i] and c[i] > w['close']:
                ev.append(dict(i=i, kind=w['kind'], stage='BOUNCE', gain=w['gain'], tier=w['tier'],
                               low=w['low'], peak=w['peak'], start=w['start'], touch=w['i']))
                continue
            keep.append(w)
        wait = keep

        def touch(kind, gain, t, peak, start):
            ev.append(dict(i=i, kind=kind, stage='TOUCH', gain=gain, tier=t, low=l[i], peak=peak, start=start, touch=i))
            wait.append(dict(i=i, kind=kind, gain=gain, tier=t, low=l[i], peak=peak, start=start, close=c[i]))

        # big pump: high against the lowest low of the 72 hours before it
        lo = l[max(0, i - p['pump_win']):i + 1].min()
        g = h[i] / lo - 1
        if g >= 0.5 and (B is None or h[i] > B['peak']):
            B = dict(peak=h[i], gain=g, i=i)
        hitB = False
        if B:
            if i - B['i'] > p['pump_life']:
                B = None
            elif i > B['i'] and near:
                if c[i] >= m33[i] * (1 - p['fail']):
                    touch('PULLBACK', B['gain'], tier(B['gain']), B['peak'], B['i'])
                    hitB = True
                B = None

        # crossover then retest
        if up and not (m8[i - 1] > m33[i - 1]):
            j = max(p['slow'] - 1, i - 24)
            below = int(np.sum(m8[j:i] <= m33[j:i]))
            if below >= min(p['below'], i - j):
                A = dict(x=i, peak=h[i], left=False)
        elif not up:
            A = None
        if A:
            A['peak'] = max(A['peak'], h[i])
            if i - A['x'] > p['life']:
                A = None
            elif A['left'] and near:
                if slope >= -0.0015 and c[i] >= m33[i] * (1 - p['fail']) and not hitB:
                    touch('RETEST', A['peak'] / m33[A['x']] - 1, 0, A['peak'], A['x'])
                A['left'] = False
            elif h[i] >= m33[i] * (1 + max(p['run'], 1.5 * tol[i])) and not near:
                A['left'] = True
    return ev


def levels(k, e, p=P):
    """Entry, stop and targets for an event. Stop sits half an ATR under the retest low / MA33."""
    ind = indicators(k[:e['i'] + 1], p)
    c = k[e['i'], 4]
    a = ind['atr'][-1] * c
    stop = min(e['low'], ind['m33'][-1]) - 0.5 * a
    r = c - stop
    return dict(entry=c, stop=stop, t1=c + r, t2=c + 2 * r, t3=c + 3 * r, risk=r / c)
