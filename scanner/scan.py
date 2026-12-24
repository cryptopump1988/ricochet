"""Ricochet scanner. Every 15 minutes, just after the candle closes (15m chart), and every hour (1h chart):
  1. downloads candles for every Binance spot USDT pair,
  2. ranks the 24h gainers at each past candle (top 15 = the watchlist),
  3. finds MA33 retests and big-pump pullbacks (rules.py),
  4. sends new ones to Telegram with a chart and writes setups.json for the app.
Everything is recomputed from candles each time, so a missed run never loses a setup.
"""
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time

import numpy as np
import requests

import rules
from chart import draw, fmt

API = 'https://data-api.binance.vision/api/v3/'
SITE = os.environ.get('SITE', 'https://cryptopump1988.github.io/ricochet/')
OUT = os.environ.get('OUT', 'data')
HOUR = 3600000
TFS = {60: '1h', 15: '15m'}
TOP, MIN_VOL, BARS = 15, 100_000, 500
PULL_HOURS = {60: 168, 15: 96}   # how long a coin stays on the pullback watchlist after leaving the top 15
LOOKBACK = {60: 168, 15: 48}     # hours of setups recomputed on every scan
ALERT_BOUNCE = {60: True, 15: False}   # 15m sends one alert, at the touch, to keep the count sane
MAX_RISK = 0.20
STABLE = {'USDC', 'FDUSD', 'TUSD', 'USDP', 'DAI', 'EUR', 'AEUR', 'USDE', 'USD1', 'XUSD', 'BFUSD', 'EURI', 'RLUSD', 'PAXG',
          'XAUT', 'USDS', 'U', 'GBP', 'AUD'}
S = requests.Session()
S.mount('https://', requests.adapters.HTTPAdapter(pool_maxsize=16))


def get(path, **q):
    for a in range(5):
        try:
            r = S.get(API + path, params=q, timeout=30)
            if r.status_code in (418, 429):
                time.sleep(int(r.headers.get('Retry-After', 20)))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            time.sleep(1 + a * 2)
    return None


def candles(sym, now, tf=60):
    j = get('klines', symbol=sym, interval=TFS[tf], limit=BARS + 1)
    if not j:
        return None
    k = np.array([[float(c[i]) for i in (0, 1, 2, 3, 4, 7)] for c in j if c[6] < now])
    return k if len(k) > 100 else None


def symbols(now):
    t = get('ticker/24hr') or []
    return [x['symbol'] for x in t if x['symbol'].endswith('USDT') and x['symbol'][:-4] not in STABLE
            and x['count'] > 0 and now - x['closeTime'] < 6 * HOUR]


def load_all(syms, now, tf):
    with cf.ThreadPoolExecutor(8) as p:
        return {s[:-4]: k for s, k in zip(syms, p.map(lambda s: candles(s, now, tf), syms)) if k is not None}


def ranks(K, last, tf):
    """rank[candle][coin] of the 24h gain, 0 = biggest gainer, for the last BARS candles."""
    D = 1440 // tf
    names = sorted(K)
    R = np.full((BARS, len(names)), -9.0)
    for j, s in enumerate(names):
        k = K[s]
        if len(k) < D + 6:
            continue
        ch = k[D:, 4] / k[:-D, 4] - 1
        cv = np.cumsum(np.r_[0, k[:, 5]])
        ch = np.where(cv[D + 1:] - cv[1:-D] >= MIN_VOL, ch, -9)
        ix = BARS - 1 - ((last - k[D:, 0]) / (tf * 60000)).astype(int)
        ok = (ix >= 0) & (ix < BARS)
        R[ix[ok], j] = ch[ok]
    rk = np.argsort(np.argsort(-R, 1, kind='stable'), 1)
    rk[R <= 0] = 9999
    return {s: rk[:, j] for j, s in enumerate(names)}, R


def outcome(k, i, s):
    """Best target reached before the stop. Stop is checked first inside a candle, so results are never flattered."""
    best, hi = 0, 0.0
    for j in range(i + 1, len(k)):
        if k[j, 3] <= s['stop']:
            return ('T%d' % best if best else 'STOP'), hi, True
        hi = max(hi, k[j, 2] / s['entry'] - 1)
        while best < 3 and k[j, 2] >= s['t%d' % (best + 1)]:
            best += 1
        if best == 3 or j - i >= 72:
            return ('T%d' % best if best else 'EXPIRED'), hi, True
    return ('T%d' % best if best else 'OPEN'), hi, False


def find(K, last, tf):
    """All setups on this timeframe whose MA33 touch is inside the lookback window."""
    rk, R = ranks(K, last, tf)
    D, ph, pr = 1440 // tf, 60 // tf, rules.RULES[tf]
    bars, track = LOOKBACK[tf] * ph, PULL_HOURS[tf] * ph
    alerts, early = [], []
    for base, k in K.items():
        if k[-1, 0] < last:
            continue
        evs = rules.scan(k, pr)
        off = len(k) - 1
        for e in evs:
            if e['stage'] != 'TOUCH' or off - e['i'] >= bars or e['i'] < D:
                continue
            i, row = e['i'], BARS - 1 - (off - e['i'])
            rank = int(rk[base][row]) + 1
            hist = rk[base][max(0, row - track):row + 1]
            in_list = rank <= TOP if e['kind'] == 'RETEST' else bool((hist < TOP).any())
            L = rules.levels(k, e, pr)
            if L['risk'] > MAX_RISK:
                continue
            s = dict(id=f"{base}-{tf}{e['kind'][0]}-{int(k[i, 0] / 1000)}", tf=tf, base=base, kind=e['kind'], stage='TOUCH', tier=e['tier'],
                     gain=round(e['gain'] * 100, 1), rank=rank if rank < 9000 else None, touch_ts=int(k[i, 0]), start_ts=int(k[e['start'], 0]),
                     chg=round((k[i, 4] / k[i - D, 4] - 1) * 100, 1), entry=L['entry'], stop=L['stop'], t1=L['t1'], t2=L['t2'], t3=L['t3'],
                     risk=round(L['risk'] * 100, 1), peak=float(e['peak']), ma33=float(rules.sma(k[:i + 1, 4], 33)[-1]))
            b = next((x for x in evs if x['stage'] == 'BOUNCE' and x['touch'] == i and x['kind'] == e['kind']), None)
            if b:
                s.update(stage='BOUNCE', bounce_ts=int(k[b['i'], 0]), bounce_price=float(k[b['i'], 4]))
            s['status'], hi, s['closed'] = outcome(k, i, s)
            s['best'] = round(hi * 100, 1)
            s['last'] = float(k[-1, 4])
            if in_list:
                alerts.append(s)
            elif e['kind'] == 'RETEST' and off - i < D:
                st = e['start']
                base_vol = np.median(k[max(0, st - 51):max(1, st - 3), 5]) + 1
                drop = 1 - k[max(0, st - 24):st + 1, 3].min() / k[max(0, st - 96):max(1, st), 2].max()
                if k[max(0, st - 3):st + 3, 5].max() / base_vol >= 2.5 and drop >= 0.09 and k[max(0, i - D + 1):i + 1, 5].sum() >= 300_000:
                    s['early'] = True
                    early.append(s)
    key = lambda s: -max(s['touch_ts'], s.get('bounce_ts', 0))
    n = min(TOP, int((R[-1] > 0).sum()))
    names = sorted(K)
    top = [dict(base=names[j], chg=round(R[-1][j] * 100, 1)) for j in np.argsort(-R[-1])[:n]]
    return sorted(alerts, key=key), sorted(early, key=key), top


def title(s):
    return 'MA33 RETEST' if s['kind'] == 'RETEST' else f"{s['tier']}%+ PUMP, BACK AT MA33"


def caption(s):
    b = s['stage'] == 'BOUNCE'
    tf = '15 MIN' if s['tf'] == 15 else '1 HOUR'
    early = s.get('early')
    head = ('🟢 <b>BOUNCE CONFIRMED</b>' if b else '🎯 <b>TOUCHING MA33</b>') + f" · <b>{s['base']}/USDT</b> (Spot)"
    if early:
        head = f"👀 <b>EARLY</b> · <b>{s['base']}/USDT</b> (Spot) is touching MA33"
    why = ('MA8 crossed above MA33, price came back and retested MA33.' if s['kind'] == 'RETEST'
           else f"Pumped {s['gain']:.0f}% and has now come down to MA33.")
    ln = [f'<b>[{tf}]</b> ' + head, title(s), '', why]
    if b:
        ln.append(f"Candle closed green back above MA33 at {fmt(s['bounce_price'])}.")
    ln += ['', f"Price: {fmt(s['last'])} · MA33 at touch: {fmt(s['ma33'])}",
           f"24h: {s['chg']:+.1f}%" + (f" · gainer rank #{s['rank']}" if s['rank'] else '') + (' · not in the top 15 yet' if early else ''),
           '', f"Entry (touch): {fmt(s['entry'])}", f"Stop: {fmt(s['stop'])} (-{s['risk']}%)",
           f"Targets: {fmt(s['t1'])} / {fmt(s['t2'])} / {fmt(s['t3'])}"]
    if b and s['status'][0] == 'T':
        ln.append(f"Note: {s['status']} was already reached before this bounce candle closed.")
    return '\n'.join(ln)


def telegram(s, k):
    tok, chat = os.environ.get('TELEGRAM_BOT_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if s['tf'] == 15:                       # optional second chat, so Telegram can play its own tone for 15m
        chat = os.environ.get('TELEGRAM_CHAT_ID_15M') or chat
    if not tok or not chat:
        return False
    b = s['base']
    kb = dict(inline_keyboard=[[dict(text='📈 Open chart (MA8 + MA33)', url=f"{SITE}#s={s['id']}")],
                               [dict(text='Binance', url=f'https://www.binance.com/en/trade/{b}_USDT?type=spot'),
                                dict(text='TradingView', url=f'https://www.tradingview.com/chart/?symbol=BINANCE:{b}USDT&interval={s['tf']}')]])
    for _ in range(3):
        try:
            r = requests.post(f'https://api.telegram.org/bot{tok}/sendPhoto', timeout=40, files=dict(photo=('chart.png', draw(k, s))),
                              data=dict(chat_id=chat, caption=caption(s), parse_mode='HTML', reply_markup=json.dumps(kb)))
        except requests.RequestException:
            print('telegram: connection problem', flush=True)   # never print the exception: its URL holds the bot token
            time.sleep(3)
            continue
        if r.ok:
            return True
        print('telegram', r.status_code, r.json().get('description'), flush=True)
        if r.status_code != 429:
            return False
        time.sleep(r.json().get('parameters', {}).get('retry_after', 5))
    return False


def run_tf(old, tf, syms, now, done, first):
    """One timeframe: find setups, alert the new ones, return what the app shows."""
    bar = tf * 60000
    last = now // bar * bar - bar               # open time of the last closed candle
    K = load_all(syms, now, tf)
    if len(K) < 100:
        raise RuntimeError(f'only {len(K)} coins loaded')
    alerts, early, top = find(K, last, tf)
    fresh = lambda ts: last - ts <= 2 * bar and not first
    for s in reversed(alerts):
        for stage, ts in (('T', s['touch_ts']), ('B', s.get('bounce_ts'))):
            key = f"{s['id']}-{stage}"
            if ts is None or key in done:
                continue
            # touch and bounce both new: one message on 1h (the bounce), and on 15m the touch
            skip = stage == 'B' and not ALERT_BOUNCE[tf] or stage == 'T' and s.get('bounce_ts') and ALERT_BOUNCE[tf]
            if fresh(ts) and not skip and not s['closed']:
                print('ALERT', key, 'telegram' if telegram(s, K[s['base']]) else 'app only', flush=True)
            done.add(key)
    if tf == 60:                                # early coins: one alert, at the touch, 1h only
        for s in reversed(early[:60]):
            key = f"{s['id']}-T"
            if key not in done and fresh(s['touch_ts']) and not s['closed']:
                print('EARLY', key, 'telegram' if telegram(s, K[s['base']]) else 'app only', flush=True)
            done.add(key)
    ids = {s['id'] for s in alerts}
    age = 30 if tf == 60 else 7
    keep = [s for s in old.get('setups', []) if s.get('tf') == tf and s['id'] not in ids and now - s['touch_ts'] < age * 24 * HOUR]
    return dict(updated=now, candle=last, coins=len(K), top=top, setups=(alerts + keep)[:400], early=early[:60])


def run_once(old):
    now = int(time.time() * 1000)
    if old.get('v') != 2:
        old = {}
    first, done, syms = not old, set(old.get('sent', [])), symbols(now)
    tfs = dict(old.get('tfs', {}))
    for tf in (15, 60):                         # the hourly part only runs when a new 1h candle has closed
        if str(tf) not in tfs or tfs[str(tf)]['candle'] < now // (tf * 60000) * tf * 60000 - tf * 60000:
            tfs[str(tf)] = run_tf(old, tf, syms, now, done, first)
    flat = lambda k: [s for tf in ('60', '15') for s in (tfs[tf][k] if k in tfs[tf] else [x for x in old[k] if x['tf'] == int(tf)])]
    return dict(v=2, updated=now, coins=tfs['15']['coins'], tfs={k: {a: v[a] for a in ('updated', 'candle', 'coins', 'top')} for k, v in tfs.items()},
                setups=flat('setups'), early=flat('early'), sent=sorted(done, key=lambda x: int(x.split('-')[-2]))[-2500:])


def git(*a):
    return subprocess.run(['git', *a], cwd=OUT, capture_output=True, text=True)


def publish(d):
    with open(f'{OUT}/setups.json', 'w') as f:
        json.dump(d, f, separators=(',', ':'))
    if '--no-push' in sys.argv:
        return
    git('add', 'setups.json')
    git('commit', '--amend', '-m', 'latest setups')      # one rolling commit keeps the repo small
    for _ in range(3):
        r = git('push', '--force', 'origin', 'HEAD:data')
        if r.returncode == 0:
            return
        time.sleep(5)
    print('push failed', r.stderr[-300:], flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    end = time.time() + float(os.environ.get('RUN_MINUTES', '335')) * 60
    try:
        d = json.load(open(f'{OUT}/setups.json'))
    except (OSError, ValueError):
        d = {}
    while True:
        try:
            t = time.time()
            d = run_once(d)
            publish(d)
            print(time.strftime('%H:%M:%S'), f"{d['coins']} coins, {len(d['setups'])} setups (15m and 1h), {len(d['early'])} early, {time.time() - t:.0f}s", flush=True)
            nxt = (int(time.time()) // 900 + 1) * 900 + 5
        except Exception as e:                            # try again soon rather than lose the candle
            print('scan failed:', type(e).__name__, e, flush=True)
            nxt = time.time() + 45
        if '--once' in sys.argv or nxt > end:
            break
        time.sleep(max(1, nxt - time.time()))


if __name__ == '__main__':
    main()
