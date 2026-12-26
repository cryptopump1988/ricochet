"""Daily short-term Bitcoin report: technical + fundamental, sent to Telegram with a TradingView chart."""
import datetime as dt
import html
import io
import json
import os
import sys
import time

import requests

import charts
import data
import pdf
from analysis import analyse

e = html.escape
usd = lambda v: f'${v:,.0f}'
pct = lambda v: f'{v:+.1f}%'


def fundamentals(now):
    s = data.safe
    return dict(fng=s('fear & greed', data.fear_greed), fund=s('funding', data.funding), oi=s('open interest', data.open_interest),
                eur=s('EUR/USD', data.eurusd), y10=s('US 10Y', data.us10y), ev=s('calendar', lambda: data.events(now)), news=data.news(now))


def technical_lines(a):
    v = a['votes']
    side = lambda x, m: 'above' if x > m else 'below'
    mac = 'positive' if a['hist'] > 0 else 'negative'
    mom = 'building' if abs(a['hist']) > abs(a['hist_prev']) else 'fading'
    zone = 'overbought' if a['r4'] >= 70 else 'oversold' if a['r4'] <= 30 else 'strong' if a['r4'] > 55 else 'weak' if a['r4'] < 45 else 'neutral'
    return [f"1H trend: MA8 {usd(a['h8'])} is {side(a['h8'], a['h33'])} MA33 {usd(a['h33'])}, and price is {side(a['price'], a['h33'])} MA33",
            f"4H trend: MA8 {usd(a['m8'])} is {side(a['m8'], a['m33'])} MA33 {usd(a['m33'])}, and price is {side(a['price'], a['m33'])} MA33",
            f"4H structure: {a['structure']}",
            f"Supertrend (10,3) 4H: {'green' if v['supertrend'] > 0 else 'red'}",
            f"RSI: {a['r4']:.0f} on 4H ({zone}), {a['rd']:.0f} on daily",
            f"MACD 4H: {mac} and {mom}",
            f"Daily: price is {side(a['price'], a['d33'])} the 33-day average {usd(a['d33'])} and {side(a['price'], a['d200'])} the 200-day {usd(a['d200'])}",
            f"Volume yesterday: {abs(a['vol']):.0f}% {'above' if a['vol'] > 0 else 'below'} the 20-day average"]


def fundamental_lines(f):
    """Lines plus a small score: each reading only votes when it is clearly one-sided."""
    out, s = [], 0
    if f['fng']:
        g = f['fng']
        out.append(f"Fear &amp; Greed: {g['now']} ({e(g['label'])}); yesterday {g['prev']}, a week ago {g['week']}")
        s += (g['now'] - g['week'] >= 8) - (g['now'] - g['week'] <= -8)
    if f['fund'] is not None:
        r = f['fund']
        t = 'longs are crowded, squeeze risk is down' if r > .03 else 'shorts are paying, squeeze risk is up' if r < -.005 else 'no crowding'
        out.append(f'Funding (OKX): {r:+.4f}%, {t}')
        s += (r < -.005) - (r > .03)
    if f['oi']:
        out.append(f"Open interest (OKX): ${f['oi']['usd'] / 1e9:.2f}B, {pct(f['oi']['chg'])} in 24h")
    if f['eur']:
        d = f['eur']
        t = 'dollar weaker' if d['chg'] >= .1 else 'dollar stronger' if d['chg'] <= -.1 else 'dollar flat'
        out.append(f"EUR/USD: {d['last']:.4f} ({d['chg']:+.2f}%, ECB {d['day']}), {t}")
        s += (d['chg'] >= .4) - (d['chg'] <= -.4)
    if f['y10']:
        y = f['y10']
        bp = (y['last'] - y['prev']) * 100
        out.append(f"US 10-year yield: {y['last']:.2f}% ({bp:+.0f} bp, {y['day']} close)")
        s += (bp <= -5) - (bp >= 5)
    return out, s, 'no data today' if not out else 'Supportive' if s >= 2 else 'Against BTC' if s <= -2 else 'Mixed'


def build(a, f, t, now):
    ist = now.astimezone(data.IST)
    s1, s2 = a['sup']
    r1, r2 = a['res']
    fl, fs, ftxt = fundamental_lines(f)
    icon = {'Bullish': '🟢', 'Bearish': '🔴', 'Neutral': '🟡'}[a['bias']]
    agree = a['bias'] == 'Neutral' or fs == 0 or (fs > 0) == (a['score'] > 0)
    up, dn = sum(v > 0 for v in a['votes'].values()), sum(v < 0 for v in a['votes'].values())
    bl = lambda x: '\n'.join('• ' + i for i in x)
    if a['bias'] == 'Bullish':
        view = f"Buyers have control while {usd(s1)} holds. A 1H close below it ends this view."
    elif a['bias'] == 'Bearish':
        view = f"Sellers have control while {usd(r1)} caps price. A 1H close above it ends this view."
    else:
        view = f"No edge inside {usd(s1)} - {usd(r1)}. Wait for a 1H close outside the range."
    if not agree:
        view += ' Fundamentals point the other way, so expect choppier moves.'
    if f['ev']:
        view += ' US data is due, so moves around the release can be sharp.'
    m = [f"<b>₿ BITCOIN DAILY</b>  |  {ist:%d %b %Y, %I:%M %p} IST",
         f"<b>{usd(a['price'])}</b>  ({pct(float(t['priceChangePercent']))} 24h)\nDay range {usd(float(t['lowPrice']))} - {usd(float(t['highPrice']))}",
         f"{icon} <b>Short-term bias (24-48h): {a['bias']}</b>\n{up} of {a['n']} technical checks up, {dn} down. Fundamentals: {ftxt.lower()}.\n{view}",
         f"<b>LEVELS</b>\nR2 {usd(r2)}\nR1 {usd(r1)}\nS1 {usd(s1)}\nS2 {usd(s2)}\nNormal 4H move (ATR): {usd(a['atr'])}",
         f"<b>SCENARIOS</b>\n📈 1H close above {usd(r1)}: opens {usd(r2)}. Fails back below {usd(round((r1 - a['atr'] * .5) / 50) * 50)}.\n"
         f"📉 1H close below {usd(s1)}: opens {usd(s2)}. Fails back above {usd(round((s1 + a['atr'] * .5) / 50) * 50)}.",
         f"<b>TECHNICAL</b>\n{bl(technical_lines(a))}"]
    if fl:
        m.append(f"<b>FUNDAMENTAL</b>\n{bl(fl)}")
    if f['ev'] is not None:
        ev = [f"{x['t']:%a %I:%M %p} IST: {e(x['title'])}" + (f" (forecast {e(x['fc'])}, previous {e(x['pv'])})" if x['fc'] and x['pv'] else '')
              for x in f['ev'][:5]]
        m.append('<b>US DATA, NEXT 48H</b>\n' + (bl(ev) if ev else 'No high-impact release listed' +
                 (' for this week. Next week\'s list opens on Sunday.' if ist.weekday() in (4, 5) else '.')))
    else:
        m.append('<b>US DATA, NEXT 48H</b>\nCalendar did not load today. Check it before trading.')
    if f['news']:
        m.append('<b>NEWS, LAST 24H</b>\n' + bl([f"<a href=\"{e(n['link'])}\">{e(n['title'])}</a> ({n['src']})" for n in f['news']]))
    m.append('<i>Rule-based read of market data, not financial advice.</i>')
    return m


def tg(method, **kw):
    tok = os.environ['TELEGRAM_BOT_TOKEN']
    for _ in range(3):
        try:
            r = requests.post(f'https://api.telegram.org/bot{tok}/{method}', timeout=60, **kw)
        except requests.RequestException:
            print('telegram: connection problem', flush=True)      # never print the exception: its URL holds the token
            time.sleep(4)
            continue
        if r.ok:
            return True
        print('telegram', method, r.status_code, r.json().get('description'), flush=True)
        if r.status_code != 429:
            return False
        time.sleep(r.json().get('parameters', {}).get('retry_after', 5))
    return False


def send(text, pics):
    chat = os.environ['TELEGRAM_CHAT_ID']
    media = [dict(type='photo', media=f'attach://p{i}') for i in range(len(pics))]
    ok = tg('sendMediaGroup', data=dict(chat_id=chat, media=json.dumps(media)), files={f'p{i}': (f'p{i}.png', p) for i, p in enumerate(pics)}) \
        if len(pics) > 1 else tg('sendPhoto', data=dict(chat_id=chat), files=dict(photo=('c.png', pics[0])))
    kb = dict(inline_keyboard=[[dict(text='📈 Open live TradingView chart', url='https://www.tradingview.com/chart/?symbol=BINANCE:BTCUSDT&interval=240')]])
    return tg('sendMessage', json=dict(chat_id=chat, text=text, parse_mode='HTML', reply_markup=kb, link_preview_options=dict(is_disabled=True))) and ok


def main():
    now = dt.datetime.now(dt.timezone.utc)
    h1, h4, d1, t = data.candles('1h'), data.candles('4h'), data.candles('1d'), data.ticker()
    a = analyse(h1, h4, d1, float(t['lastPrice']))
    os.makedirs('out', exist_ok=True)
    parts = build(a, fundamentals(now), t, now)
    text = '\n\n'.join(parts)
    tv = data.safe('TradingView picture', charts.tradingview)
    lv = charts.levels(h1, a, f'{now.astimezone(data.IST):%d %b %Y}')
    open('out/report.html.txt', 'w').write(text)
    open('out/levels.png', 'wb').write(lv)
    if tv:
        open('out/tradingview.png', 'wb').write(tv)
    from PIL import Image
    Image.open(io.BytesIO(tv or lv)).convert('RGB').save('out/Bitcoin chart.jpg', quality=93)
    when = f'{now.astimezone(data.IST):%d %b %Y, %I:%M %p} IST'
    open('out/Bitcoin daily.pdf', 'wb').write(pdf.render(pdf.html(parts, a, t, tv, lv, when)))
    open('out/date.txt', 'w').write(f'{now.astimezone(data.IST):%Y-%m-%d}')
    print(text, f'\n[{len(text)} characters]', flush=True)
    if '--no-send' in sys.argv:
        return
    if not os.environ.get('TELEGRAM_BOT_TOKEN') or not os.environ.get('TELEGRAM_CHAT_ID'):
        print('::warning::NOT SENT: add the TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID repository secrets')
        return
    if not send(text, [p for p in (tv, lv) if p]):
        sys.exit('NOT SENT: see the telegram line above')
    print('SENT')


if __name__ == '__main__':
    main()
