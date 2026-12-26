"""Free, key-less data for the daily Bitcoin report. Every source is optional except the candles."""
import csv
import datetime as dt
import email.utils
import html
import io
import re
import time
import xml.etree.ElementTree as ET

import numpy as np
import requests

S = requests.Session()
S.headers['User-Agent'] = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36'
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
FEEDS = [('Decrypt', 'https://decrypt.co/feed'),
         ('Bitcoin Magazine', 'https://bitcoinmagazine.com/feed'),
         ('Cointelegraph', 'https://cointelegraph.com/rss/tag/bitcoin'),
         ('Federal Reserve', 'https://www.federalreserve.gov/feeds/press_monetary.xml')]


def js(url, **q):
    r = S.get(url, params=q, timeout=25)
    r.raise_for_status()
    return r.json()


def safe(name, fn):
    for a in range(2):
        try:
            v = fn()
            print('ok  ', name, flush=True)
            return v
        except Exception as e:
            err = type(e).__name__ + ' ' + str(e)[:140]
            time.sleep(2)
    print('MISS', name, err, flush=True)
    return None


def candles(tf, n=500):
    """Closed candles only: time(ms), open, high, low, close, quote volume."""
    for a in range(5):
        try:
            j = js('https://data-api.binance.vision/api/v3/klines', symbol='BTCUSDT', interval=tf, limit=n + 1)
            now = time.time() * 1000
            return np.array([[float(c[i]) for i in (0, 1, 2, 3, 4, 7)] for c in j if c[6] < now])
        except requests.RequestException:
            time.sleep(2 + 3 * a)
    raise SystemExit('Binance candles unavailable')


def ticker():
    return js('https://data-api.binance.vision/api/v3/ticker/24hr', symbol='BTCUSDT')


def fear_greed():
    d = js('https://api.alternative.me/fng/', limit=8)['data']
    return dict(now=int(d[0]['value']), label=d[0]['value_classification'], prev=int(d[1]['value']), week=int(d[7]['value']))


def funding():
    d = js('https://www.okx.com/api/v5/public/funding-rate', instId='BTC-USDT-SWAP')['data'][0]
    return float(d['fundingRate']) * 100


def open_interest():
    """OKX BTC futures + swaps open interest in USD: latest and 24h change."""
    d = js('https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume', ccy='BTC', period='1H')['data']
    now, ago = float(d[0][1]), float(d[24][1])
    return dict(usd=now, chg=(now / ago - 1) * 100)


def us10y():
    """US Treasury daily par yield curve."""
    rows = []
    y = dt.date.today().year
    for yr in (y - 1, y) if dt.date.today().month == 1 else (y,):
        r = S.get(f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all',
                  params=dict(type='daily_treasury_yield_curve', field_tdr_date_value=yr, _format='csv'), timeout=40)
        r.raise_for_status()
        for d in csv.DictReader(io.StringIO(r.text)):
            if d.get('10 Yr'):
                rows.append((dt.datetime.strptime(d['Date'], '%m/%d/%Y').date().isoformat(), float(d['10 Yr'])))
    return pair(sorted(rows))


def spx():
    """S&P 500 daily closes from Cboe."""
    d = js('https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/_SPX.json')['data']
    return pair([(x['date'][:10], float(x['close'])) for x in d[-5:]])


def eurusd():
    """ECB daily reference rate, used as the dollar gauge."""
    r = S.get('https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml', timeout=40)
    r.raise_for_status()
    p = re.findall(r'time="([\d-]+)".*?currency="USD" rate="([\d.]+)"', r.text, re.S)
    return pair([(d, float(v)) for d, v in sorted(p)])


def pair(p):
    (_, a), (d, b) = p[-2:]
    return dict(last=b, prev=a, chg=(b / a - 1) * 100, day=dt.date.fromisoformat(d).strftime('%d %b'))


def events(now):
    """High-impact US releases in the next 48 hours."""
    out = []
    for e in js('https://nfs.faireconomy.media/ff_calendar_thisweek.json'):
        if e['country'] == 'USD' and e['impact'] == 'High':
            t = dt.datetime.fromisoformat(e['date'])
            if now <= t <= now + dt.timedelta(hours=48):
                out.append(dict(t=t.astimezone(IST), title=e['title'], fc=e.get('forecast'), pv=e.get('previous')))
    return sorted(out, key=lambda e: e['t'])


KEY = re.compile(r'\b(bitcoin|btc|etfs?|fed|fomc|powell|rate cut|rate hike|inflation|cpi|strategy|miners?|treasury|tariffs?|sec)\b', re.I)
SKIP = re.compile(r'price prediction|sponsored|podcast|how to|best \w+ (coins|wallets)|newsletter', re.I)


def news(now):
    items = []
    for src, url in FEEDS:
        def one():
            r = S.get(url, timeout=25)
            r.raise_for_status()
            for i in ET.fromstring(r.content).iter('item'):
                title = html.unescape((i.findtext('title') or '').strip())
                when = email.utils.parsedate_to_datetime(i.findtext('pubDate'))
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.timezone.utc)
                link = (i.findtext('link') or '').strip().split('?')[0]
                if now - when < dt.timedelta(hours=24) and KEY.search(title) and not SKIP.search(title) and link.startswith('https://') and not re.search('/(magazine|videos)/', link):
                    items.append(dict(src=src, title=title, link=link, t=when,
                                      s=2 * bool(re.search(r'bitcoin|btc', title, re.I)) + 2 * (src == 'Federal Reserve')
                                        + bool(re.search(r'etf|fed|fomc|inflation|cpi', title, re.I))))
            return True
        safe('news ' + src, one)
    out, seen = [], []
    for i in sorted(items, key=lambda i: (-i['s'], -i['t'].timestamp())):
        w = set(re.findall(r'[a-z]{4,}', i['title'].lower())) - {'bitcoin'}
        if any(len(w & o) >= 3 for o in seen) or sum(o['src'] == i['src'] for o in out) >= 3:
            continue
        out.append(i)
        seen.append(w)
    return out[:4]
