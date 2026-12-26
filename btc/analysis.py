"""Technical read of BTC for the next 24-48 hours. Closed candles only."""
import numpy as np


def sma(x, n):
    o = np.full(len(x), np.nan)
    o[n - 1:] = np.convolve(x, np.ones(n) / n, 'valid')
    return o


def ema(x, n):
    o, a = np.array(x, float), 2 / (n + 1)
    for i in range(1, len(o)):
        o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def wilder(x, n):
    o = np.full(len(x), np.nan)
    o[n - 1] = x[:n].mean()
    for i in range(n, len(x)):
        o[i] = (o[i - 1] * (n - 1) + x[i]) / n
    return o


def rsi(c, n=14):
    d = np.diff(c)
    up, dn = wilder(np.maximum(d, 0), n), wilder(np.maximum(-d, 0), n)
    return np.r_[np.nan, 100 - 100 / (1 + up / np.maximum(dn, 1e-12))]


def atr(k, n=14):
    h, l, pc = k[1:, 2], k[1:, 3], k[:-1, 4]
    return np.r_[np.nan, wilder(np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))), n)]


def supertrend(k, n=10, m=3):
    """Direction per candle: 1 up, -1 down."""
    a, mid, c = atr(k, n), (k[:, 2] + k[:, 3]) / 2, k[:, 4]
    up, lo, d = mid + m * a, mid - m * a, np.ones(len(k), int)
    for i in range(n + 1, len(k)):
        if c[i - 1] <= up[i - 1]:
            up[i] = min(up[i], up[i - 1])
        if c[i - 1] >= lo[i - 1]:
            lo[i] = max(lo[i], lo[i - 1])
        d[i] = 1 if c[i] > up[i - 1] else -1 if c[i] < lo[i - 1] else d[i - 1]
    return d


def swings(k, w):
    """Confirmed swing highs and lows: (index, price)."""
    H, L = k[:, 2], k[:, 3]
    r = range(w, len(k) - w)
    return ([(i, H[i]) for i in r if H[i] == H[i - w:i + w + 1].max()],
            [(i, L[i]) for i in r if L[i] == L[i - w:i + w + 1].min()])


def structure(k, w=5):
    hi, lo = swings(k, w)
    (a, b), (c, d) = [p for _, p in hi[-2:]], [p for _, p in lo[-2:]]
    if b > a and d > c:
        return 1, 'higher highs and higher lows'
    if b < a and d < c:
        return -1, 'lower highs and lower lows'
    return 0, 'no clean trend, highs and lows overlap'


def levels(h1, h4, d1, price, gap):
    """Nearest supports and resistances: 4H/1H swings plus yesterday's high and low, merged within `gap`."""
    pts = []
    for k, w, wt, back in ((h4, 4, 2, 180), (h1, 6, 1, 168)):
        for side in swings(k[-back:], w):
            pts += [(p, wt) for _, p in side]
    pts += [(d1[-1, 2], 2), (d1[-1, 3], 2)]
    pts.sort()
    groups = [[pts[0]]]
    for p in pts[1:]:
        if p[0] - groups[-1][0][0] <= gap:
            groups[-1].append(p)
        else:
            groups.append([p])
    lv = [(sum(p * w for p, w in g) / sum(w for _, w in g), sum(w for _, w in g)) for g in groups]

    def pick(side):
        side = [x for x in side if x[1] >= 2]
        near = sorted(side, key=lambda x: abs(x[0] - price))
        out = []
        for x in near:                       # keep levels at least two gaps apart so S1/S2 are usable
            if all(abs(x[0] - o) >= 2 * gap for o in out):
                out.append(x[0])
        return out[:2]
    res = pick([x for x in lv if x[0] > price + gap * .4])
    sup = pick([x for x in lv if x[0] < price - gap * .4])
    step = 4 * gap
    while len(res) < 2:                      # no history on that side (new highs/lows): use ATR steps
        res.append((res[-1] if res else price) + step)
    while len(sup) < 2:
        sup.append((sup[-1] if sup else price) - step)
    r = lambda v: float(round(v / 50) * 50)
    return [r(v) for v in sup], [r(v) for v in res]


def analyse(h1, h4, d1, price):
    c4, c1, cd = h4[:, 4], h1[:, 4], d1[:, 4]
    A = float(atr(h4)[-1])
    m8, m33 = sma(c4, 8)[-1], sma(c4, 33)[-1]
    h8, h33 = sma(c1, 8)[-1], sma(c1, 33)[-1]
    d33, d200 = sma(cd, 33)[-1], sma(cd, 200)[-1]
    macd = ema(c4, 12) - ema(c4, 26)
    hist = macd - ema(macd, 9)
    r4, r1, rd = rsi(c4)[-1], rsi(c1)[-1], rsi(cd)[-1]
    st = int(supertrend(h4)[-1])
    s, stxt = structure(h4)
    sg = lambda b: 1 if b else -1
    votes = dict(h1=1 if price > h33 and h8 > h33 else -1 if price < h33 and h8 < h33 else 0, ma_cross=sg(m8 > m33), price_ma33=sg(price > m33), supertrend=st, structure=s,
                 macd=sg(hist[-1] > 0), daily=sg(price > d33), rsi=1 if r4 > 55 else -1 if r4 < 45 else 0)
    score = sum(votes.values())
    sup, res = levels(h1, h4, d1, price, A * .35)
    vol = d1[-1, 5] / d1[-21:-1, 5].mean() - 1
    return dict(price=price, atr=A, m8=m8, m33=m33, h8=h8, h33=h33, d33=d33, d200=d200, hist=hist[-1], hist_prev=hist[-2], r4=r4, r1=r1, rd=rd,
                st=st, structure=stxt, votes=votes, score=score, n=len(votes), sup=sup, res=res, vol=vol * 100,
                pdh=d1[-1, 2], pdl=d1[-1, 3], bias='Bullish' if score >= 3 else 'Bearish' if score <= -3 else 'Neutral')
