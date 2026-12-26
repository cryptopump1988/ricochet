"""Picture 1: a real TradingView chart, photographed in a browser. Picture 2: the levels in the report."""
import io
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analysis import sma

PAGE = """<!doctype html><body style="margin:0;background:#000"><div class="tradingview-widget-container" style="width:1280px;height:900px">
<div class="tradingview-widget-container__widget" style="height:100%%;width:100%%"></div>
<script src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>%s</script></div></body>"""
CFG = dict(width=1280, height=900, hide_top_toolbar=True, hide_volume=True, symbol='BINANCE:BTCUSDT', interval='240', timezone='Asia/Kolkata', theme='dark', style='1', locale='en',
           backgroundColor='#0b0e11', gridColor='rgba(255,255,255,0.05)', hide_side_toolbar=True, allow_symbol_change=False,
           save_image=False, support_host='https://www.tradingview.com',
           studies=[dict(id='MASimple@tv-basicstudies', inputs=dict(length=8)),
                    dict(id='MASimple@tv-basicstudies', inputs=dict(length=33)), 'RSI@tv-basicstudies'])


def tradingview():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport=dict(width=1280, height=900), device_scale_factor=1.5)
        pg.route('https://cryptopump1988.github.io/btc-chart', lambda r: r.fulfill(content_type='text/html', body=PAGE % json.dumps(CFG)))
        pg.goto('https://cryptopump1988.github.io/btc-chart')
        f = pg.frame_locator('iframe').first
        f.locator('canvas').nth(3).wait_for(timeout=45000)
        pg.wait_for_timeout(9000)                       # candles and studies finish drawing
        img = pg.screenshot(type='png')
        b.close()
    px = plt.imread(io.BytesIO(img))[..., :3]
    mid = px[200:900, 100:1700]
    if (mid.max(-1) - mid.min(-1) > .25).mean() < .004:   # no coloured candles = the chart did not load
        open('out/tv_rejected.png', 'wb').write(img)
        raise RuntimeError('TradingView chart came out empty')
    return img


def levels(h1, a, date):
    k = h1[-120:]
    m8, m33 = sma(h1[:, 4], 8)[-120:], sma(h1[:, 4], 33)[-120:]
    G, R, BG, T = '#0ecb81', '#f6465d', '#0b0e11', '#eaecef'
    plt.rcParams['font.family'] = 'DejaVu Sans'
    f, ax = plt.subplots(figsize=(12.8, 7.6), dpi=125, facecolor=BG)
    ax.set_facecolor(BG)
    x = np.arange(len(k))
    col = [G if c >= o else R for o, c in zip(k[:, 1], k[:, 4])]
    ax.vlines(x, k[:, 3], k[:, 2], color=col, lw=1)
    ax.bar(x, np.maximum(abs(k[:, 4] - k[:, 1]), a['price'] * 2e-5), .68, np.minimum(k[:, 1], k[:, 4]), color=col)
    ax.plot(x, m8, color='#f0b90b', lw=1.5, label='MA8')
    ax.plot(x, m33, color='#c77dff', lw=1.5, label='MA33')
    end = len(k) + 13
    rows = [(v, R, f'R{i + 1}') for i, v in enumerate(a['res'])] + [(v, G, f'S{i + 1}') for i, v in enumerate(a['sup'])]
    for v, c, n in rows:
        ax.hlines(v, 0, end, color=c, lw=1.3, ls=(0, (6, 4)), alpha=.9)
        ax.text(end + .5, v, f'{n}  {v:,.0f}', color=c, va='center', fontsize=13, fontweight='bold')
    ax.hlines(a['price'], len(k) - 1, end, color=T, lw=1)
    close = min(abs(v - a['price']) for v, _, _ in rows)
    lo, hi = min(k[:, 3].min(), a['sup'][1]), max(k[:, 2].max(), a['res'][1])
    pad = (hi - lo) * .06
    if close > (hi - lo) * .035:
        ax.text(end + .5, a['price'], f"{a['price']:,.0f}", color=BG, va='center', fontsize=13, fontweight='bold',
                bbox=dict(fc=T, ec='none', pad=3))
    ax.set_xlim(-1, end + 14)
    ax.set_ylim(lo - pad, hi + pad)
    import datetime as dt
    tk = [i for i in range(len(k)) if (k[i, 0] / 3.6e6) % 24 == 0]
    ax.set_xticks(tk, [dt.datetime.fromtimestamp(k[i, 0] / 1000, dt.timezone.utc).strftime('%d %b') for i in tk])
    ax.tick_params(colors='#848e9c', labelsize=11, length=0)
    ax.yaxis.set_major_formatter(lambda v, _: f'{v:,.0f}')
    ax.grid(color='#1e2329', lw=.7)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.legend(loc='upper left', facecolor=BG, edgecolor='#2b3139', labelcolor=T, fontsize=11, ncol=2)
    ax.set_title(f'BTC/USDT  1H  |  levels for the next 24-48 hours  |  {date}', color=T, fontsize=15, loc='left', pad=14, fontweight='bold')
    b = io.BytesIO()
    f.savefig(b, facecolor=BG, bbox_inches='tight', pad_inches=.25)
    plt.close(f)
    return b.getvalue()
