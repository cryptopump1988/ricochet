'use strict';
const $ = s => document.querySelector(s), H = 3600000, DATA = 'https://raw.githubusercontent.com/cryptopump1988/ricochet/data/setups.json';
const API = {spot:'https://data-api.binance.vision/api/v3/', fut:'https://fapi.binance.com/fapi/v1/'}, IV = {15:'15m', 60:'1h'}, TN = {15:'15 min', 60:'1 hour'};
const STABLE = new Set('USDC FDUSD TUSD USDP DAI EUR AEUR USDE USD1 XUSD BFUSD EURI RLUSD PAXG XAUT USDS U GBP AUD'.split(' '));
const NAV = [['set','Setups','M3 6l6 9 4-5 8 8M3 20h18'],['gain','Top 15','M5 20V10M12 20V4M19 20v-7'],['early','Early','M12 7v5l3.5 2M3.5 12a8.500 8.500 0 1 0 17 0 8.500 8.500 0 1 0-17 0'],['res','Results','M5 4h14v16H5zM8.500 9h7M8.500 13h7M8.500 17h4'],['al','Alerts','M6.500 10a5.500 5.500 0 0 1 11 0c0 5 2 6 2 7h-15c0-1 2-2 2-7zM10 20.500h4']];
const FL = [['all','All'],['touch','At MA33'],['bounce','Bounced'],['done','Closed']], KEEP = {15:24 * H, 60:72 * H};
const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e){ return null; } };
let mkt = 'spot', seg = 'set', tf = +store('tf') === 15 ? 15 : 60, fl = 'all', data = null, bt = null, dataErr = false, kline = {}, top15 = {spot:[], fut:[]}, live = {spot:{}, fut:{}}, futSet = {}, err = {}, cur = null, shown = '';
const app = window.RicochetApp;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = x => { if (x == null || !isFinite(x)) return '–'; const a = Math.abs(x); if (a >= 1000) return x.toLocaleString('en-US', {maximumFractionDigits:1}); if (a >= 1) return x.toFixed(a >= 100 ? 2 : 3); if (!a) return '0'; return x.toFixed(Math.min(10, 3 - Math.floor(Math.log10(a)))); };
const pct = x => Math.abs(x) < .05 ? '0.0%' : (x > 0 ? '+' : '') + x.toFixed(1) + '%', cls = x => x >= .05 ? 'up' : x <= -.05 ? 'dn' : '';
const tm = t => new Date(t).toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit', hour12:false}), dy = t => new Date(t).toLocaleDateString('en-IN', {weekday:'short', day:'numeric', month:'short'});
const dt = (t, r) => (dy(t) === dy(r) ? '' : new Date(t).toLocaleDateString('en-IN', {day:'numeric', month:'short'}) + ' ') + tm(t);
async function j(u){ const c = new AbortController(), t = setTimeout(() => c.abort(), 15000); try { const r = await fetch(u, {cache:'no-store', signal:c.signal}); if (!r.ok) throw Error(r.status); return await r.json(); } finally { clearTimeout(t); } }
async function candles(m, b, f, n = 500){ return (await j(`${API[m]}klines?symbol=${b}USDT&interval=${IV[f]}&limit=${n}`)).map(c => [c[0], +c[1], +c[2], +c[3], +c[4], +c[7]]); }
const closed = (k, f) => k[k.length-1][0] + f * 60000 > Date.now() ? k.slice(0, -1) : k, key = (m, f, b) => m + f + b;
const at = s => Math.max(s.touch_ts, s.bounce_ts || 0), name = s => s.kind === 'RETEST' ? 'MA33 retest' : `${s.tier}%+ pump at MA33`;
const all = () => [...(data ? data.setups : []), ...(data ? data.early : []), ...(futSet[15] || []), ...(futSet[60] || [])], find = id => all().find(s => s.id === id);
const spot = f => data ? data.setups.filter(s => s.tf === f) : [], recent = a => a.filter(s => Date.now() - at(s) < KEEP[s.tf]);

/* ---------- data ---------- */
async function loadSetups(){
  try { const d = await j(DATA + '?t=' + Date.now()), n = data && d.setups.filter(s => Date.now() - at(s) < 3 * s.tf * 60000).find(s => !data.setups.some(o => o.id === s.id && o.stage === s.stage)); dataErr = false; data = d; if (n) toast(`${TN[n.tf]}: ${n.base}/USDT ${n.stage === 'BOUNCE' ? 'bounced off' : 'is at'} MA33`); }
  catch (e){ dataErr = !data; }
  status(); render(); prices();
}
async function prices(){ if (!data) return; const b = [...new Set([...recent(data.setups), ...data.early].map(s => s.base))].slice(0, 100); if (!b.length) return;
  try { for (const x of await j(`${API.spot}ticker/price?symbols=${encodeURIComponent(JSON.stringify(b.map(x => x + 'USDT')))}`)) live.spot[x.symbol.slice(0, -4)] = +x.price; render(); } catch (e){} }
async function loadTop(m){
  const f = tf;
  try {
    const t = await j(API[m] + 'ticker/24hr' + (m === 'spot' ? '?type=MINI' : '')), now = Date.now();
    top15[m] = t.filter(x => x.symbol.endsWith('USDT') && !STABLE.has(x.symbol.slice(0, -4)) && +x.lastPrice > 0 && now - x.closeTime < 6 * H && +x.quoteVolume >= 100000)
      .map(x => ({base:x.symbol.slice(0, -4), price:+x.lastPrice, chg:x.priceChangePercent != null ? +x.priceChangePercent : (x.lastPrice / x.openPrice - 1) * 100}))
      .sort((a, b) => b.chg - a.chg).slice(0, 15);
    top15[m].forEach(x => live[m][x.base] = x.price); err[m] = false;
  } catch (e){ if (!top15[m].length) err[m] = true; }
  await Promise.all(top15[m].map(async x => { const q = key(m, f, x.base), o = kline[q]; if (o && Date.now() - o.at < (f === 15 ? 60000 : 120000)) return; try { kline[q] = {at:Date.now(), k:await candles(m, x.base, f)}; } catch (e){} }));
  if (m === 'fut') futScan(f);
  render();
}
function futScan(f){
  if (!top15.fut.length) return; const out = [], R = RULES[f];
  top15.fut.forEach((x, r) => { const o = kline[key('fut', f, x.base)]; if (!o || o.k.length < 60) return; const k = closed(o.k, f), ev = scan(k, R);
    for (const e of ev){ if (e.stage !== 'TOUCH' || Date.now() - k[e.i][0] > KEEP[f]) continue; const L = levels(k, e, R); if (L.risk > .2) continue;
      const s = {id:`${x.base}-F${f}${e.kind[0]}-${k[e.i][0]/1000}`, fut:1, tf:f, base:x.base, kind:e.kind, stage:'TOUCH', tier:e.tier, gain:e.gain*100, rank:r+1, touch_ts:k[e.i][0], start_ts:k[e.start][0], ...L, risk:L.risk*100, last:x.price};
      const b = ev.find(q => q.stage === 'BOUNCE' && q.touch === e.i && q.kind === e.kind); if (b) Object.assign(s, {stage:'BOUNCE', bounce_ts:k[b.i][0], bounce_price:k[b.i][4]});
      const [st, hi, cl] = outcome(k, e.i, s); Object.assign(s, {status:st, best:hi*100, closed:cl}); out.push(s); } });
  futSet[f] = out.sort((a, b) => at(b) - at(a));
}

/* ---------- pieces ---------- */
const hit = s => s.status === 'STOP' || s.status === 'OPEN' && price(s) <= s.stop;   // live price can pass the stop between scans
const state = s => hit(s) ? 'Stopped' : s.status[0] === 'T' ? 'Target ' + s.status[1] : s.status === 'EXPIRED' ? 'Expired' : s.stage === 'BOUNCE' ? 'Bounced' : 'At MA33';
const price = s => live[s.fut ? 'fut' : 'spot'][s.base] || s.last, move = s => hit(s) ? -s.risk : (price(s) / s.entry - 1) * 100;
/* Risk ladder: stop, entry and targets are evenly spaced (each target is one stop distance further), the marker is the live price. */
function ladder(s){
  const X = v => 2 + Math.min(1, Math.max(0, (v - s.stop) / (s.t3 - s.stop))) * 96, c = X(hit(s) ? s.stop : price(s)), e = X(s.entry), col = c < e - .3 ? '#F6465D' : '#0ECB81';
  const tk = [['stop','Stop','start','#F6465D'],['entry','Entry','middle','#EAECEF'],['t1','T1','middle','#0ECB81'],['t2','T2','middle','#0ECB81'],['t3','T3','end','#0ECB81']];
  return `<svg class="l" role="img" aria-label="Price is ${pct(move(s))} from entry"><line x1="2%" x2="98%" y1="17" y2="17" stroke="#2F353C" stroke-width="2"/><line x1="${e}%" x2="${c}%" y1="17" y2="17" stroke="${col}" stroke-width="4"/>${tk.map(([k, l, a, f]) => `<line x1="${X(s[k])}%" x2="${X(s[k])}%" y1="12" y2="22" stroke="${f}" stroke-width="1.5"/><text x="${X(s[k])}%" y="36" text-anchor="${a}" font-size="11.500" fill="#929AA5">${l}</text>`).join('')}<svg x="${c}%" y="1" overflow="visible"><path d="M-6 0h12l-6 9z" fill="#EAECEF"/></svg></svg>`;
}
const row = s => { const m = move(s), o = s.status === 'OPEN' && !hit(s); return `<button class="s" data-id="${esc(s.id)}"><div class="r"><b>${esc(s.base)}<i> /USDT${s.fut ? ' Perp' : ''}</i></b><span class="p">${fmt(price(s))}</span></div><div class="r r2"><span>${name(s)}, <em class="${s.status[0] === 'T' ? 'up' : o ? '' : 'mu'}">${state(s)}</em> ${tm(at(s))}</span><span class="${cls(m)}">${pct(m)}</span></div>${ladder(s)}</button>`; };
function list(a, none){ if (!a.length) return `<div class="e">${none}</div>`; let d = '', o = ''; for (const s of a){ const x = dy(at(s)); if (x !== d) o += `<div class="day">${d = x}</div>`; o += row(s); } return o; }
const isOpen = s => s.status === 'OPEN' && !hit(s), latest = a => { const n = new Set(); return a.filter(s => !n.has(s.base) && n.add(s.base)); };   // newest setup per coin; Results keeps them all
const pass = s => fl === 'all' || (fl === 'done' ? !isOpen(s) : isOpen(s) && s.stage === (fl === 'touch' ? 'TOUCH' : 'BOUNCE'));
const filters = () => `<div class="fl">${FL.map(([k, n]) => `<button data-f="${k}" aria-pressed="${k === fl}">${n}</button>`).join('')}</div>`;
const NET = w => `<div class="e">Couldn't reach ${w}. Check your connection; Ricochet keeps retrying.</div>`, W = {15:'last 24 hours', 60:'last 3 days'};
const tabs = (f, cnt) => [15, 60].map(x => `<button role="tab" data-t="${x}" aria-selected="${x === f}">${TN[x]}${cnt && cnt[x] ? `<small>${cnt[x]} open</small>` : ''}</button>`).join('');
function mini(cv, k){
  const n = 60, w = cv.clientWidth, h = cv.clientHeight, d = devicePixelRatio || 1; if (!w) return; cv.width = w*d; cv.height = h*d; const g = cv.getContext('2d'); g.scale(d, d);
  const c = k.map(x => x[4]), b = sma(c, 33).slice(-n), v = c.slice(-n), z = [...v, ...b.filter(isFinite)], lo = Math.min(...z), hi = Math.max(...z), Y = y => h - 2 - (y - lo) / (hi - lo || 1) * (h - 4);
  for (const [m, col] of [[b, '#E667BF'], [v, '#B7BDC6']]){ g.strokeStyle = col; g.lineWidth = 1.3; g.beginPath(); let on = 0; m.forEach((y, i) => { if (isFinite(y)) on++ ? g.lineTo(i / (n-1) * w, Y(y)) : g.moveTo(i / (n-1) * w, Y(y)); }); g.stroke(); }
}

/* ---------- screens ---------- */
function render(){
  document.querySelectorAll('[data-m]').forEach(b => b.setAttribute('aria-selected', b.dataset.m === mkt));
  const open = f => latest(recent(mkt === 'spot' ? spot(f) : futSet[f] || [])).filter(isOpen).length;
  $('#tfs').hidden = seg === 'al'; $('#tfs').innerHTML = tabs(tf, seg === 'set' ? {15:open(15), 60:open(60)} : null);
  $('#nav').innerHTML = NAV.map(([k, n, p]) => `<button role="tab" data-s="${k}" aria-selected="${k === seg}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${p}"/></svg>${n}</button>`).join('');
  let h = ''; const fu = mkt === 'fut';
  if (seg === 'al') h = alerts();
  else if (seg === 'gain') h = !top15[mkt].length ? (err[mkt] ? NET(fu ? 'Binance Futures' : 'Binance') : '<div class="e">Loading the top 15</div>') : `<p class="note">24h gainers on Binance ${fu ? 'Futures' : 'Spot'}. Right column: distance from MA33 on the ${TN[tf]} chart.</p>` + top15[mkt].map((x, i) => { const o = kline[key(mkt, tf, x.base)]; let d = null; if (o && o.k.length > 33) d = (x.price / sma(o.k.map(q => q[4]), 33).pop() - 1) * 100; const near = d != null && Math.abs(d) <= (tf === 15 ? .8 : 1.5);
    return `<button class="g" data-c="${esc(x.base)}"><span class="mu">${i+1}</span><span><b>${esc(x.base)}</b><small>${fmt(x.price)}</small></span><canvas data-b="${esc(x.base)}"></canvas><span class="x"><b class="${cls(x.chg)}">${pct(x.chg)}</b><small ${near ? 'style="color:var(--y)"' : ''}>${d == null ? '' : near ? 'At MA33' : pct(d) + ' vs MA33'}</small></span></button>`; }).join('');
  else if (fu && seg === 'set') h = futSet[tf] ? filters() + list(latest(futSet[tf]).filter(pass), fl === 'all' ? `None of the top 15 futures gainers has touched MA33 in the ${W[tf]}.` : 'Nothing here right now.') + '<p class="note">Futures setups are checked while the app is open. Alerts are sent for Spot.</p>' : err.fut ? NET('Binance Futures') : '<div class="e">Checking the top 15 futures gainers</div>';
  else if (fu) h = `<div class="e">${seg === 'early' ? 'Early coins are' : 'Results are'} tracked for Spot only.</div>`;
  else if (!data) h = dataErr ? NET('the scanner') : '<div class="e">Loading setups</div>';
  else if (seg === 'set') h = filters() + list(latest(recent(spot(tf))).filter(pass), fl === 'all' ? `No top 15 coin has touched MA33 in the ${W[tf]}.` : 'Nothing here right now.');
  else if (seg === 'early') h = `<p class="note">The same retest on coins that are not in the top 15 yet. ${tf === 60 ? 'You get one alert when each touches MA33.' : 'No alerts on 15 min, because there are too many.'}</p>` + list(data.early.filter(s => s.tf === tf && !hit(s)), 'No early retests in the last 24 hours.');
  else h = results();
  const k = mkt + seg + tf; if (h !== shown){ $('#body').innerHTML = h; shown = h; } if (render.k !== k){ render.k = k; scrollTo(0, 0); }
  document.querySelectorAll('canvas[data-b]').forEach(cv => { const o = kline[key(mkt, tf, cv.dataset.b)]; if (o) mini(cv, o.k); });
}
function results(){
  const a = spot(tf), w = a.filter(s => s.status[0] === 'T').length, l = a.filter(s => s.status === 'STOP').length, op = a.filter(s => s.status === 'OPEN').length, b = bt && bt[tf];
  let h = `<h2>Recent ${TN[tf]} setups</h2><div class="k3"><div><b class="up">${w}</b><span>Reached T1 or better</span></div><div><b class="dn">${l}</b><span>Stopped first</span></div><div><b>${op}</b><span>Open</span></div></div>`;
  if (b){ const r = (n, x) => `<tr><td>${n}</td><td>${x.n}</td><td>${x.t1}%</td><td class="up">+${x.up.toFixed(1)}%</td><td class="dn">${x.dn.toFixed(1)}%</td></tr>`;
    h += `<h2>Test on the past ${b.days} days</h2><table><tr><th>Setup</th><th>Count</th><th>T1 before stop</th><th>24h high</th><th>24h low</th></tr>${r('Retest', b.retest)}${r('50% pump', b.p50)}${r('100% pump', b.p100)}${r('150% pump', b.p150)}</table><p class="note">24h high and low are the typical moves after the touch. Taking every alert loses a little after fees${tf === 15 ? ', and more on 15 min than on 1 hour' : ''}. Choose which charts to trade.</p>`; }
  return h + `<h2>History</h2><table><tr><th>Setup</th><th>Touch</th><th>Best move</th><th>Result</th></tr>${a.slice(0, 80).map(s => `<tr data-id="${esc(s.id)}" style="cursor:pointer"><td>${esc(s.base)}<br><span class="mu">${name(s)}</span></td><td>${dy(s.touch_ts).slice(5)}<br>${tm(s.touch_ts)}</td><td>${pct(s.best)}</td><td class="${s.status === 'STOP' ? 'dn' : s.status[0] === 'T' ? 'up' : ''}">${{STOP:'Stop', OPEN:'Open', EXPIRED:'Expired'}[s.status] || s.status}</td></tr>`).join('')}</table>`;
}
function alerts(){
  if (!app) return '<h2>Alerts</h2><p class="note">Phone alerts come from the Ricochet Android app. This page shows the same setups and charts.</p>';
  const p = JSON.parse(app.prefs()), o = (k, t, d) => k in p ? `<label class="o"><span>${t}<small>${d}</small></span><input type="checkbox" data-k="${k}" ${p[k] ? 'checked' : ''}></label>` : '';
  if (!('t15' in p)) return '<h2>Alerts</h2><p class="note">Install Ricochet 2.0 to get separate 15 min and 1 hour alerts, each with its own tone.</p>';
  return `<h2>1 hour alerts</h2>${o('t60', 'Touching MA33', 'The earliest alert')}${o('b60', 'Bounce confirmed', 'Candle closes green, back above MA33')}${o('early', 'Early coins', 'Not in the top 15 yet, about 50 a day')}<h2>15 minute alerts</h2>${o('t15', 'Touching MA33', 'About 50 a day')}${o('b15', 'Bounce confirmed', 'Off at first, to keep the number of alerts down')}<h2>Tones</h2><div class="b2"><button id="p15">Test 15 min</button><button id="p60">Test 1 hour</button></div><p class="note">15 min plays two quick high notes. 1 hour plays three slow rising notes.</p><h2>Alerts arriving late?</h2><div class="b2" style="grid-template-columns:1fr"><button id="bat">Open battery settings</button></div><p class="note">Set battery use to Unrestricted so your phone doesn't delay alerts.</p>`;
}
function status(){ if (!data) return void ($('#stat').textContent = dataErr ? 'Scanner offline' : 'Loading'); const q = 15 * 60000; $('#stat').innerHTML = `${Date.now() - data.updated > 50 * 60000 ? '<span class="dn">Scanner delayed</span>' : 'Scanned'} ${tm(data.updated)}<br>Next ${tm(Math.ceil(Date.now() / q) * q)}`; }
function toast(t){ const e = $('#toast'); e.textContent = t; e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => e.hidden = true, 6000); }

/* ---------- chart ---------- */
let chart, cd, s8, s33, vol, lines = [], tmr, ct = 60, kk = [], req = 0;
const OFF = -new Date().getTimezoneOffset() * 60;
function make(){
  chart = LightweightCharts.createChart($('#cv'), {autoSize:true, layout:{background:{color:'#000000'}, textColor:'#929AA5', fontFamily:'Plex, sans-serif', fontSize:11}, grid:{vertLines:{color:'#14171A'}, horzLines:{color:'#14171A'}}, rightPriceScale:{borderColor:'#1B1E22', scaleMargins:{top:.08, bottom:.2}}, timeScale:{borderColor:'#1B1E22', timeVisible:true, rightOffset:6}, crosshair:{mode:0}});
  cd = chart.addCandlestickSeries({upColor:'#0ECB81', downColor:'#F6465D', wickUpColor:'#0ECB81', wickDownColor:'#F6465D', borderVisible:false});
  vol = chart.addHistogramSeries({priceScaleId:'v', priceFormat:{type:'volume'}, lastValueVisible:false, priceLineVisible:false}); chart.priceScale('v').applyOptions({scaleMargins:{top:.86, bottom:0}});
  const ln = c => chart.addLineSeries({color:c, lineWidth:2, lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false}); s8 = ln('#F0B90B'); s33 = ln('#E040AA');
  chart.subscribeCrosshairMove(p => { const a = p.seriesData.get(s8), b = p.seriesData.get(s33); a && b ? leg(a.value, b.value) : legLast(); });
}
const leg = (a, b) => { $('#l8').textContent = 'MA(8) ' + fmt(a); $('#l33').textContent = 'MA(33) ' + fmt(b); };
function legLast(){ if (!kk.length) return; const c = kk.map(x => x[4]); leg(sma(c, 8).pop(), sma(c, 33).pop()); }
function info(){ const s = cur && cur.s; $('#info').hidden = !s; if (s) $('#info').innerHTML = `<div class="r" style="margin-bottom:6px"><span><b style="font-size:14px">${name(s)}</b> <span class="mu">${TN[s.tf]}, ${dt(s.touch_ts, Date.now())}</span></span><span class="${s.status[0] === 'T' ? 'up' : hit(s) ? 'dn' : ''}">${state(s)}</span></div>${ladder(s)}<div class="lv">${[['Entry', s.entry, ''], ['Stop', s.stop, 'dn'], ['Target 1', s.t1, 'up'], ['Target 2', s.t2, 'up'], ['Target 3', s.t3, 'up']].map(([l, v, c]) => `<div><span>${l}</span><b class="${c}">${fmt(v)}</b></div>`).join('')}</div>`; }
async function loadChart(first){
  const id = ++req, c = cur, f = ct; let k; try { k = await candles(c.m, c.base, f); } catch (e){ if (first && id === req){ $('#info').hidden = false; $('#info').innerHTML = NET('Binance'); } return; }
  if (id !== req || cur !== c || !k.length) return; kk = k; const T = x => x[0] / 1000 + OFF, cl = k.map(x => x[4]), p = cl[cl.length-1];
  if (first){ const d = p >= 1000 ? 1 : p >= 1 ? 3 : Math.min(10, 3 - Math.floor(Math.log10(p))); cd.applyOptions({priceFormat:{type:'price', precision:d, minMove:+(10 ** -d).toFixed(d)}}); }
  cd.setData(k.map(x => ({time:T(x), open:x[1], high:x[2], low:x[3], close:x[4]}))); vol.setData(k.map(x => ({time:T(x), value:x[5], color:x[4] >= x[1] ? '#0ECB8155' : '#F6465D55'})));
  const L = n => sma(cl, n).map((v, i) => ({time:T(k[i]), value:v})).filter(x => isFinite(x.value)); s8.setData(L(8)); s33.setData(L(33)); legLast();
  const s = c.s; live[c.m][c.base] = p;
  if (first){
    lines.forEach(l => cd.removePriceLine(l)); lines = [];
    const sec = f * 60;
    if (s){ const bar = t => Math.floor(t / 1000 / sec) * sec + OFF, mk = [[s.start_ts, s.kind === 'RETEST' ? 'MA cross' : 'Pump high', 'aboveBar', 'arrowDown', '#B7BDC6'], [s.touch_ts, 'Touch', 'belowBar', 'arrowUp', '#EAECEF'], [s.bounce_ts, 'Bounce', 'aboveBar', 'circle', '#0ECB81']];
      cd.setMarkers(mk.filter(x => x[0] && x[0] >= k[0][0]).map(x => ({time:bar(x[0]), text:x[1], position:x[2], shape:x[3], color:x[4]})).sort((a, b) => a.time - b.time));
      for (const [v, t, col] of [[s.entry, 'Entry', '#929AA5'], [s.stop, 'Stop', '#F6465D'], [s.t1, 'T1', '#0A9A62'], [s.t2, 'T2', '#0A9A62'], [s.t3, 'T3', '#0A9A62']]) lines.push(cd.createPriceLine({price:v, title:t, color:col, lineWidth:1, lineStyle:2, axisLabelVisible:true}));
    } else cd.setMarkers([]);
    const back = s ? Math.min(220, Math.max(80, (Date.now() - s.start_ts) / 1000 / sec + 30)) : 90; chart.timeScale().setVisibleLogicalRange({from:k.length - Math.min(back, k.length), to:k.length + 6});
  }
  $('#cp').textContent = fmt(p); const n = 1440 / f; if (k.length > n){ const g = (p / cl[cl.length-1-n] - 1) * 100; $('#cc').textContent = pct(g) + ' 24h'; $('#cc').className = cls(g); } if (s) info();
}
function open_(o){
  cur = o; $('#ch').hidden = false; document.body.style.overflow = 'hidden'; if (!chart) make(); ct = o.s ? o.s.tf : o.tf || tf; $('#ctf').innerHTML = tabs(ct);
  $('#cs').textContent = o.base + '/USDT'; $('#cm').textContent = o.m === 'fut' ? 'Binance Futures' : 'Binance Spot'; $('#cp').textContent = $('#cc').textContent = $('#l8').textContent = $('#l33').textContent = ''; kk = []; [cd, s8, s33, vol].forEach(x => x.setData([])); info(); links();
  loadChart(true); clearInterval(tmr); tmr = setInterval(() => { if (!document.hidden) loadChart(false); }, 5000);
}
function links(){ const f = cur.m === 'fut'; $('#bb').href = f ? `https://www.binance.com/en/futures/${cur.base}USDT` : `https://www.binance.com/en/trade/${cur.base}_USDT?type=spot`; $('#tv').href = `https://www.tradingview.com/chart/?symbol=BINANCE:${cur.base}USDT${f ? '.P' : ''}&interval=${ct}`; }
function shut(){ cur = null; req++; clearInterval(tmr); $('#ch').hidden = true; document.body.style.overflow = ''; }
async function route(){
  const h = location.hash; if (h.startsWith('#s=')){ const id = decodeURIComponent(h.slice(3)), fu = /-F\d+[RP]-/.test(id); if (!data && !fu) return; const s = find(id), t = id.match(/-F?(15|60)[RP]-/); return open_({m:fu ? 'fut' : 'spot', base:id.split('-')[0], s, tf:t ? +t[1] : 60}); }
  const c = h.match(/^#c=(spot|fut)\.([^.]+)$/); if (c) return open_({m:c[1], base:decodeURIComponent(c[2])}); shut();
}

/* ---------- input ---------- */
document.addEventListener('change', e => { if (e.target.dataset.k){ app.setPref(e.target.dataset.k, e.target.checked); shown = ''; } });
document.addEventListener('click', e => { const q = s => e.target.closest(s); let x;
  if ((x = q('[data-m]'))){ mkt = x.dataset.m; if (seg === 'al') seg = 'set'; render(); loadTop(mkt); }
  else if ((x = q('#ctf [data-t]'))){ ct = +x.dataset.t; $('#ctf').innerHTML = tabs(ct); links(); loadChart(true); }
  else if ((x = q('[data-t]'))){ tf = +x.dataset.t; store('tf', tf); render(); loadTop(mkt); }
  else if ((x = q('[data-f]'))){ fl = x.dataset.f; render(); }
  else if ((x = q('[data-s]'))){ seg = x.dataset.s; render(); }
  else if (q('#p15')) app.testTone(15); else if (q('#p60')) app.testTone(60); else if (q('#bat')) app.battery();
  else if ((x = q('[data-id]'))) location.hash = 's=' + encodeURIComponent(x.dataset.id);
  else if ((x = q('[data-c]'))) location.hash = `c=${mkt}.${encodeURIComponent(x.dataset.c)}`; });
let depth = 0; addEventListener('hashchange', () => { if (location.hash) depth++; route(); });
$('#back').onclick = () => { if (depth > 0){ depth--; history.back(); } else { history.replaceState(null, '', location.pathname); shut(); } };
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#ch').hidden) $('#back').click(); });
j('backtest.json').then(b => { bt = b; render(); }).catch(() => {});
render(); loadSetups().then(route); loadTop('spot'); if (/^#c=/.test(location.hash)) route();
setInterval(() => { if (!document.hidden) loadTop(mkt); }, 20000); setInterval(() => { if (!document.hidden) prices(); }, 10000); setInterval(() => { if (!document.hidden) loadSetups(); }, 45000);
document.addEventListener('visibilitychange', () => { if (!document.hidden){ loadSetups(); loadTop(mkt); } });
