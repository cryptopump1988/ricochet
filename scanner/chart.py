"""Draws the 15m or 1h chart sent to Telegram: candles, MA8 (yellow), MA33 (pink), touch and level lines."""
import io
import time
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PolyCollection
import numpy as np
from rules import sma

BG, UP, DN, TX, GR = '#000000', '#0ECB81', '#F6465D', '#EAECEF', '#1B1F24'


def fmt(x):
    if x >= 1000: return f'{x:,.1f}'
    if x >= 1: return f'{x:.3f}'.rstrip('0').rstrip('.')
    return f'{x:.4g}' if x >= 0.0001 else f'{x:.8f}'.rstrip('0')


def draw(k, s, bars=110):
    m8, m33 = sma(k[:, 4], 8)[-bars:], sma(k[:, 4], 33)[-bars:]
    v = k[-bars:]
    n = len(v)
    x = np.arange(n)
    o, h, l, c = v[:, 1], v[:, 2], v[:, 3], v[:, 4]
    col = np.where(c >= o, UP, DN)
    plt.rcParams['font.family'] = 'DejaVu Sans'
    fig, (ax, av) = plt.subplots(2, 1, figsize=(9, 9), dpi=110, height_ratios=[5, 1], sharex=True, facecolor=BG)
    fig.subplots_adjust(left=.03, right=.87, top=.88, bottom=.05, hspace=.03)
    ax.add_collection(LineCollection([[(i, l[i]), (i, h[i])] for i in x], colors=col, linewidths=1.1))
    hgt = np.maximum(np.abs(c - o), (h.max() - l.min()) * .0012)
    b = np.minimum(o, c)
    ax.add_collection(PolyCollection([[(i - .36, b[i]), (i + .36, b[i]), (i + .36, b[i] + hgt[i]), (i - .36, b[i] + hgt[i])] for i in x], facecolors=col))
    ax.plot(x, m8, color='#F0B90B', lw=1.8)
    ax.plot(x, m33, color='#E040AA', lw=2)
    lo, hi = l.min(), h.max()
    pad = (hi - lo) * .08
    lo, hi = min(lo, s['stop']) - pad, hi + pad
    ax.set_ylim(lo, hi)
    ax.set_xlim(-1, n + 5)
    for key, lab, cc in (('stop', 'Stop', DN), ('entry', 'Entry', '#B7BDC6'), ('t1', 'T1', UP), ('t2', 'T2', UP), ('t3', 'T3', UP)):
        if s.get(key) and lo < s[key] < hi:
            ax.axhline(s[key], color=cc, lw=.9, ls=(0, (4, 3)), alpha=.75)
            ax.text(1, s[key], lab, color=cc, fontsize=8, va='bottom')
    t = np.where(v[:, 0] == s['touch_ts'])[0]
    if len(t):
        i = t[0]
        ax.annotate('MA33 touch', (i, l[i]), (i, l[i] - (hi - lo) * .10), color='#5AD8E6', fontsize=10, ha='center',
                    arrowprops=dict(arrowstyle='->', color='#5AD8E6', lw=1.6))
    ax.text(n + 5.5, c[-1], fmt(c[-1]), color=BG, fontsize=9, va='center', weight='bold',
            bbox=dict(fc=col[-1], ec='none', boxstyle='round,pad=.3'))
    av.bar(x, v[:, 5], color=col, width=.72)
    for a in (ax, av):
        a.set_facecolor(BG)
        a.yaxis.tick_right()
        a.tick_params(colors='#848E9C', labelsize=9, length=0)
        a.grid(color=GR, lw=.7)
        [sp.set_visible(False) for sp in a.spines.values()]
    ax.yaxis.set_major_formatter(lambda y, _: fmt(y) if y > 0 else '')
    av.set_yticks([])
    tk = np.arange(n % 24, n, 24)
    av.set_xticks(tk, [time.strftime('%d %b %H:%M', time.gmtime(v[i, 0] / 1000 + 19800)) for i in tk])
    fig.text(.03, .955, f"{s['base']}/USDT", color=TX, fontsize=19, weight='bold', va='center')
    fig.text(.87, .955, f"Binance Spot · {'15m' if s['tf'] == 15 else '1h'} · IST", color='#848E9C', fontsize=10, ha='right', va='center')
    fig.text(.03, .905, f'MA(8): {fmt(m8[-1])}', color='#F0B90B', fontsize=11, va='center')
    fig.text(.25, .905, f'MA(33): {fmt(m33[-1])}', color='#E040AA', fontsize=11, va='center')
    buf = io.BytesIO()
    fig.savefig(buf, facecolor=BG)
    plt.close(fig)
    return buf.getvalue()
