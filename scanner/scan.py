"""Ricochet scanner. Every hour, just after the 1h candle closes:
  1. downloads 1h candles for every Binance spot USDT pair,
  2. ranks the 24h gainers for each past hour (top 15 = the watchlist),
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
TOP, MIN_VOL, BARS = 15, 100_000, 500
PULL_TRACK = 168          # a coin stays on the pullback watchlist 7 days after its last hour in the top 15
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


def candles(sym, now):
    j = get('klines', symbol=sym, interval='1h', limit=BARS + 1)
    if not j:
        return None
    k = np.array([[float(c[i]) for i in (0, 1, 2, 3, 4, 7)] for c in j if c[6] < now])
    return k if len(k) > 60 else None


def load_all(now):
    t = get('ticker/24hr') or []
    syms = [x['symbol'] for x in t if x['symbol'].endswith('USDT') and x['symbol'][:-4] not in STABLE
            and x['count'] > 0 and now - x['closeTime'] < 6 * HOUR]
    with cf.ThreadPoolExecutor(8) as p:
        return {s[:-4]: k for s, k in zip(syms, p.map(lambda s: candles(s, now), syms)) if k is not None}


def ranks(K, last):
    """rank[hour][coin] of the 24h gain, 0 = biggest gainer, for the last BARS hours."""
    names = sorted(K)
    R = np.full((BARS, len(names)), -9.0)
    for j, s in enumerate(names):
        k = K[s]
        if len(k) < 30:
            continue
        ch = k[24:, 4] / k[:-24, 4] - 1
        cv = np.cumsum(np.r_[0, k[:, 5]])
        ch = np.where(cv[25:] - cv[1:-24] >= MIN_VOL, ch, -9)
        ix = BARS - 1 - ((last - k[24:, 0]) / HOUR).astype(int)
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


def find(K, last, hours):
    """All setups whose MA33 touch happened in the last `hours` hours."""
    rk, R = ranks(K, last)
    alerts, early = [], []
    for base, k in K.items():
        if k[-1, 0] < last:
            continue
        evs = rules.scan(k)
        off = len(k) - 1
        for e in evs:
            if e['stage'] != 'TOUCH' or off - e['i'] >= hours:
                continue
            i, row = e['i'], BARS - 1 - (off - e['i'])
            rank = int(rk[base][row]) + 1
            hist = rk[base][max(0, row - PULL_TRACK):row + 1]
            in_list = rank <= TOP if e['kind'] == 'RETEST' else bool((hist < TOP).any())
            L = rules.levels(k, e)
            if L['risk'] > MAX_RISK:
                continue
            s = dict(id=f"{base}-{e['kind'][0]}-{int(k[i, 0] / 1000)}", base=base, kind=e['kind'], stage='TOUCH', tier=e['tier'],
                     gain=round(e['gain'] * 100, 1), rank=rank if rank < 9000 else None, touch_ts=int(k[i, 0]), start_ts=int(k[e['start'], 0]),
                     chg=round((k[i, 4] / k[i - 24, 4] - 1) * 100, 1), entry=L['entry'], stop=L['stop'], t1=L['t1'], t2=L['t2'], t3=L['t3'],
                     risk=round(L['risk'] * 100, 1), peak=float(e['peak']), ma33=float(rules.sma(k[:i + 1, 4], 33)[-1]))
            b = next((x for x in evs if x['stage'] == 'BOUNCE' and x['touch'] == i and x['kind'] == e['kind']), None)
            if b:
                s.update(stage='BOUNCE', bounce_ts=int(k[b['i'], 0]), bounce_price=float(k[b['i'], 4]))
            s['status'], hi, s['closed'] = outcome(k, i, s)
            s['best'] = round(hi * 100, 1)
            s['last'] = float(k[-1, 4])
            if in_list:
                alerts.append(s)
            elif e['kind'] == 'RETEST' and off - i < 24:
                st = e['start']
                base_vol = np.median(k[max(0, st - 51):max(1, st - 3), 5]) + 1
                drop = 1 - k[max(0, st - 24):st + 1, 3].min() / k[max(0, st - 96):max(1, st), 2].max()
                if k[max(0, st - 3):st + 3, 5].max() / base_vol >= 2.5 and drop >= 0.09 and k[max(0, i - 23):i + 1, 5].sum() >= 300_000:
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
    early = s.get('early')
    head = ('🟢 <b>BOUNCE CONFIRMED</b>' if b else '🎯 <b>TOUCHING MA33</b>') + f" · <b>{s['base']}/USDT</b> (Spot)"
    if early:
        head = f"👀 <b>EARLY</b> · <b>{s['base']}/USDT</b> (Spot) is touching MA33"
    why = ('MA8 crossed above MA33, price came back and retested MA33.' if s['kind'] == 'RETEST'
           else f"Pumped {s['gain']:.0f}% and has now come down to MA33.")
    ln = [head, title(s), '', why]
    if b:
        ln.append(f"Hourly candle closed green back above MA33 at {fmt(s['bounce_price'])}.")
    ln += ['', f"Price: {fmt(s['last'])} · MA33 at touch: {fmt(s['ma33'])}",
           f"24h: {s['chg']:+.1f}%" + (f" · gainer rank #{s['rank']}" if s['rank'] else '') + (' · not in the top 15 yet' if early else ''),
           '', f"Entry (touch): {fmt(s['entry'])}", f"Stop: {fmt(s['stop'])} (-{s['risk']}%)",
           f"Targets: {fmt(s['t1'])} / {fmt(s['t2'])} / {fmt(s['t3'])}"]
    if b and s['status'][0] == 'T':
        ln.append(f"Note: {s['status']} was already reached before this bounce candle closed.")
    return '\n'.join(ln)


def telegram(s, k):
    tok, chat = os.environ.get('TELEGRAM_BOT_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if not tok or not chat:
        return False
    b = s['base']
    kb = dict(inline_keyboard=[[dict(text='📈 Open chart (MA8 + MA33)', url=f"{SITE}#s={s['id']}")],
                               [dict(text='Binance', url=f'https://www.binance.com/en/trade/{b}_USDT?type=spot'),
                                dict(text='TradingView', url=f'https://www.tradingview.com/chart/?symbol=BINANCE:{b}USDT&interval=60')]])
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


def run_once(old):
    now = int(time.time() * 1000)
    last = now // HOUR * HOUR - HOUR            # open time of the last closed candle
    K = load_all(now)
    if len(K) < 100:
        raise RuntimeError(f'only {len(K)} coins loaded')
    alerts, early, top = find(K, last, 24 * 7)
    done = set(old.get('sent', []))
    first = not old
    for s in reversed(alerts):
        for stage, ts in (('T', s['touch_ts']), ('B', s.get('bounce_ts'))):
            key = f"{s['id']}-{stage}"
            if ts is None or key in done:
                continue
            fresh = last - ts <= 2 * HOUR
            # one message when touch and bounce are both new
            if fresh and not first and not (stage == 'T' and s.get('bounce_ts')) and not s['closed']:
                print('ALERT', key, 'telegram' if telegram(s, K[s['base']]) else 'app only', flush=True)
            done.add(key)
    for s in reversed(early[:60]):               # early coins: one alert, at the touch
        key = f"{s['id']}-T"
        if key not in done and last - s['touch_ts'] <= 2 * HOUR and not first and not s['closed']:
            print('EARLY', key, 'telegram' if telegram(s, K[s['base']]) else 'app only', flush=True)
        done.add(key)
    ids = {s['id'] for s in alerts}
    keep = [s for s in old.get('setups', []) if s['id'] not in ids and now - s['touch_ts'] < 30 * 24 * HOUR]
    return dict(updated=now, candle=last, coins=len(K), top=top, setups=alerts + keep, early=early[:60],
                sent=sorted(done, key=lambda x: int(x.split('-')[-2]))[-600:])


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
            print(time.strftime('%H:%M:%S'), f"{d['coins']} coins, {len(d['setups'])} setups, {len(d['early'])} early, {time.time() - t:.0f}s", flush=True)
            nxt = (int(time.time()) // 3600 + 1) * 3600 + 8
        except Exception as e:                            # try again in 2 minutes rather than lose the hour
            print('scan failed:', type(e).__name__, e, flush=True)
            nxt = time.time() + 120
        if '--once' in sys.argv or nxt > end:
            break
        time.sleep(max(1, nxt - time.time()))


if __name__ == '__main__':
    main()
