"""The same report as a PDF: page 1 view, levels and TradingView chart; page 2 the detail."""
import base64
import re

CSS = """@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;background:#0b0e11;color:#eaecef;font:11.5pt/1.5 'Liberation Sans','DejaVu Sans',Arial,sans-serif}
.p{width:210mm;height:296.5mm;padding:13mm 14mm 17mm;display:flex;flex-direction:column;background:#0b0e11;overflow:hidden;position:relative}.p+.p{break-before:page}
h1{font-size:21pt;margin:0;letter-spacing:.3px}h1 span{color:#f0b90b}h2{font-size:10.5pt;color:#f0b90b;margin:0 0 5px;letter-spacing:.6px}
.top{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:1px solid #2b3139;padding-bottom:9px}.m{color:#a3acb9}
.px{font-size:23pt;font-weight:700;line-height:1.1;text-align:right}.up{color:#0ecb81}.dn{color:#f6465d}.nu{color:#f0b90b}
.box{background:#161a1f;border-radius:7px;padding:11px 14px;margin-top:11px}.bias{font-size:16pt;font-weight:700}
.row{display:flex;gap:11px}.row>.box{flex:1}table{width:100%;border-collapse:collapse}td{padding:2.5px 0}td:last-child{text-align:right;font-weight:700}
img{width:100%;border-radius:7px;display:block;margin-top:11px}ul{margin:0;padding-left:16px}li{margin:3px 0}a{color:#8ab4f8;text-decoration:none}
img.fit{flex:1 1 0;min-height:0;object-fit:contain}.box{flex-shrink:0}.box div+div{margin-top:5px}
.f{position:absolute;bottom:8mm;left:14mm;right:14mm;font-size:9pt;color:#a3acb9}"""


def html(sections, a, t, tv, lv, when):
    """sections: the Telegram message blocks, reused so both versions always say the same thing."""
    clean = [re.sub('[₿🟢🔴🟡📈📉]\\s*', '', s) for s in sections]
    img = lambda b: 'data:image/png;base64,' + base64.b64encode(b).decode()
    bias = clean[2].split('\n')
    cls = {'Bullish': 'up', 'Bearish': 'dn', 'Neutral': 'nu'}[a['bias']]
    ch = float(t['priceChangePercent'])

    def block(s):
        head, *rows = s.split('\n')
        body = ''.join(f'<li>{r[2:]}</li>' for r in rows if r.startswith('• '))
        body = f'<ul>{body}</ul>' if body else ''.join(f'<div>{r}</div>' for r in rows)
        return f"<div class=box><h2>{re.sub('</?b>', '', head)}</h2>{body}</div>"
    lvl = ''.join(f'<tr><td class={c}>{n}</td><td>${v:,.0f}</td></tr>' for n, v, c in
                  (('Resistance 2', a['res'][1], 'dn'), ('Resistance 1', a['res'][0], 'dn'), ('Support 1', a['sup'][0], 'up'), ('Support 2', a['sup'][1], 'up')))
    foot = '<div class=f>Rule-based read of market data, not backtested. Not financial advice. Candles: Binance spot BTC/USDT.</div>'
    main = img(tv or lv)
    return f"""<!doctype html><meta charset=utf-8><title>Bitcoin Daily {when}</title><style>{CSS}</style>
<div class=p><div class=top><div><h1><span>Bitcoin</span> Daily</h1><div class=m>{when}</div></div>
<div><div class=px>${a['price']:,.0f}</div><div class={'up' if ch >= 0 else 'dn'} style="text-align:right">{ch:+.1f}% in 24h</div></div></div>
<div class=box><div class="bias {cls}">{a['bias']} for the next 24-48 hours</div>{''.join(f'<div>{x}</div>' for x in bias[1:])}</div>
<div class=row><div class=box><h2>LEVELS</h2><table>{lvl}</table></div>{block(clean[4])}</div>
<img class=fit src="{main}">{foot}</div>
<div class=p>{''.join(block(s) for s in clean[5:-1])}{f'<img src="{img(lv)}" class=fit>' if tv else ''}{foot}</div>"""


def render(page):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(page, wait_until='load')
        over = pg.evaluate("[...document.querySelectorAll('.p')].some(p=>p.scrollHeight>p.clientHeight+1)")
        out = pg.pdf(prefer_css_page_size=True, print_background=True)
        b.close()
    if over:
        print('::warning::PDF page is overfull', flush=True)
    return out
