'use strict';
const $ = s => document.querySelector(s), H = 3600000, DATA = 'https://raw.githubusercontent.com/cryptopump1988/ricochet/data/setups.json';
const API = {spot:'https://data-api.binance.vision/api/v3/', fut:'https://fapi.binance.com/fapi/v1/'};
const STABLE = new Set('USDC FDUSD TUSD USDP DAI EUR AEUR USDE USD1 XUSD BFUSD EURI RLUSD PAXG XAUT USDS U GBP AUD'.split(' '));
const SEG = {spot:[['set','Setups'],['gain','Top 15'],['early','Early'],['res','Results']], fut:[['set','Setups'],['gain','Top 15']]};
let mkt = 'spot', seg = 'set', data = null, bt = null, dataErr = '', kline = {}, top15 = {spot:[], fut:[]}, futSet = null, err = {}, cur = null, shown = '';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = x => { if (x == null || !isFinite(x)) return '–'; const a = Math.abs(x); if (a >= 1000) return x.toLocaleString('en-US', {maximumFractionDigits:1}); if (a >= 1) return x.toFixed(a >= 100 ? 2 : 3).replace(/0$/, ''); if (!a) return '0'; const d = Math.min(10, 3 - Math.floor(Math.log10(a))); return x.toFixed(d); };
const pct = x => (x >= 0 ? '+' : '') + x.toFixed(1) + '%', cls = x => x >= 0 ? 'up' : 'dn';
const tm = t => new Date(t).toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit', hour12:false}), dy = t => new Date(t).toLocaleDateString('en-IN', {weekday:'short', day:'numeric', month:'short'});
async function j(u){ const c = new AbortController(), t = setTimeout(() => c.abort(), 15000); try { const r = await fetch(u, {cache:'no-store', signal:c.signal}); if (!r.ok) throw Error(r.status); return await r.json(); } finally { clearTimeout(t); } }
const row = c => [c[0], +c[1], +c[2], +c[3], +c[4], +c[7]];
async function candles(m, b, iv = '1h', n = 500){ return (await j(`${API[m]}klines?symbol=${b}USDT&interval=${iv}&limit=${n}`)).map(row); }
const closed = k => k[k.length-1][0] + H > Date.now() ? k.slice(0, -1) : k;

/* ---------- data ---------- */
async function loadSetups(){
  try { const d = await j(DATA + '?t=' + Date.now()); const fresh = data && d.setups.find(s => !data.setups.some(o => o.id === s.id && o.stage === s.stage)); dataErr = ''; data = d; if (fresh && d.setups.indexOf(fresh) === 0) toast(`New setup: ${fresh.base}/USDT, ${name(fresh)}`); }
  catch (e){ dataErr = data ? '' : 'net'; }
  status(); render();
}
async function loadTop(m){
  try {
    const t = await j(API[m] + 'ticker/24hr' + (m === 'spot' ? '?type=MINI' : '')), now = Date.now();
    top15[m] = t.filter(x => x.symbol.endsWith('USDT') && !STABLE.has(x.symbol.slice(0, -4)) && +x.lastPrice > 0 && now - x.closeTime < 6 * H && +x.quoteVolume >= 100000)
      .map(x => ({base:x.symbol.slice(0, -4), price:+x.lastPrice, chg:x.priceChangePercent != null ? +x.priceChangePercent : (x.lastPrice / x.openPrice - 1) * 100}))
      .sort((a, b) => b.chg - a.chg).slice(0, 15);
    err[m] = '';
  } catch (e){ if (!top15[m].length) err[m] = 'net'; }
  await Promise.all(top15[m].map(async x => { const key = m + x.base, o = kline[key]; if (o && Date.now() - o.at < 120000) return; try { kline[key] = {at:Date.now(), k:await candles(m, x.base)}; } catch (e){} }));
  if (m === 'fut') futScan();
  render();
}
function futScan(){
  futSet = [];
  top15.fut.forEach((x, r) => { const o = kline['fut' + x.base]; if (!o || o.k.length < 60) return; const k = closed(o.k), ev = scan(k);
    for (const e of ev){ if (e.stage !== 'TOUCH' || k.length - 1 - e.i > 72) continue; const L = levels(k, e); if (L.risk > .2) continue;
      const s = {id:`${x.base}-F${e.kind[0]}-${k[e.i][0]/1000}`, fut:1, base:x.base, kind:e.kind, stage:'TOUCH', tier:e.tier, gain:e.gain*100, rank:r+1, touch_ts:k[e.i][0], start_ts:k[e.start][0], chg:x.chg, ...L, risk:L.risk*100, peak:e.peak, last:x.price};
      const b = ev.find(q => q.stage === 'BOUNCE' && q.touch === e.i && q.kind === e.kind); if (b) Object.assign(s, {stage:'BOUNCE', bounce_ts:k[b.i][0], bounce_price:k[b.i][4]});
      const [st, hi, cl] = outcome(k, e.i, s); Object.assign(s, {status:st, best:hi*100, closed:cl}); futSet.push(s); } });
  futSet.sort((a, b) => at(b) - at(a));
}
const dt = (t, r) => (dy(t) === dy(r) ? '' : new Date(t).toLocaleDateString('en-IN', {day:'numeric', month:'short'}) + ' ') + tm(t);
const at = s => Math.max(s.touch_ts, s.bounce_ts || 0);
const name = s => s.kind === 'RETEST' ? 'MA33 retest' : `${s.tier}%+ pump back at MA33`;

/* ---------- drawing ---------- */
function mini(cv, k, bars, s){
  const w = cv.clientWidth, h = cv.clientHeight, d = devicePixelRatio || 1; if (!w) return; cv.width = w*d; cv.height = h*d; const g = cv.getContext('2d'); g.scale(d, d);
  const c = k.map(x => x[4]), a = sma(c, 8).slice(-bars), b = sma(c, 33).slice(-bars), v = k.slice(-bars); let lo = Math.min(...v.map(x => x[3]), ...b.filter(isFinite)), hi = Math.max(...v.map(x => x[2]), ...b.filter(isFinite)); const p = (hi - lo) * .08 || 1; lo -= p; hi += p;
  const X = i => (i + .5) * w / v.length, Y = y => h - (y - lo) / (hi - lo) * h, cw = Math.max(1, w / v.length * .64);
  v.forEach((x, i) => { g.fillStyle = x[4] >= x[1] ? '#2EBD85' : '#F6465D'; g.fillRect(X(i) - .5, Y(x[2]), 1, Math.max(1, Y(x[3]) - Y(x[2]))); g.fillRect(X(i) - cw/2, Y(Math.max(x[1], x[4])), cw, Math.max(1, Math.abs(Y(x[1]) - Y(x[4])))); });
  for (const [m, col] of [[a, '#F0B90B'], [b, '#E040AA']]){ g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath(); let on = 0; m.forEach((y, i) => { if (isFinite(y)) on++ ? g.lineTo(X(i), Y(y)) : g.moveTo(X(i), Y(y)); }); g.stroke(); }
  if (s){ const i = v.findIndex(x => x[0] === s.touch_ts); if (i >= 0){ g.strokeStyle = '#5AD8E6'; g.lineWidth = 1.6; g.beginPath(); g.arc(X(i), Y(v[i][3]), 7, 0, 7); g.stroke(); } }
}
async function paint(){
  for (const cv of document.querySelectorAll('canvas[data-b]')){ const m = cv.dataset.m, key = m + cv.dataset.b; let o = kline[key];
    if (!o){ if (cv.dataset.w) continue; cv.dataset.w = 1; candles(m, cv.dataset.b).then(k => { kline[key] = {at:Date.now(), k}; if (cv.isConnected) draw(cv, k); }).catch(() => {}); continue; }
    draw(cv, o.k); }
}
function draw(cv, k){ const s = cv.dataset.id && find(cv.dataset.id); mini(cv, k, +cv.dataset.n, s); }
const all = () => [...(data ? data.setups : []), ...(data ? data.early : []), ...(futSet || [])], find = id => all().find(s => s.id === id);

/* ---------- screens ---------- */
function badge(s){ if (s.status === 'STOP') return '<span class="tag s">Stop hit</span>'; if (s.status[0] === 'T') return `<span class="tag b">${s.status} reached</span>`; if (s.status === 'EXPIRED') return '<span class="tag n">No result in 3 days</span>'; return s.stage === 'BOUNCE' ? '<span class="tag b">Bounce confirmed</span>' : '<span class="tag t">Touching MA33</span>'; }
function why(s){ return s.kind === 'RETEST' ? `MA8 crossed above MA33 at ${dt(s.start_ts, s.touch_ts)}, then price came back to MA33 at ${tm(s.touch_ts)}.` : `Pumped ${Math.round(s.gain)}% and came down to MA33 at ${tm(s.touch_ts)}.`; }
function lv(s){ return `<div class="lv"><div><span>Entry</span><b>${fmt(s.entry)}</b></div><div><span>Stop</span><b class="dn">${fmt(s.stop)}</b></div><div><span>T1</span><b class="up">${fmt(s.t1)}</b></div><div><span>T2</span><b class="up">${fmt(s.t2)}</b></div><div><span>T3</span><b class="up">${fmt(s.t3)}</b></div></div>`; }
function card(s){ const bars = Math.min(160, Math.max(72, Math.ceil((Date.now() - s.start_ts) / H) + 30)); return `<button class="set" data-id="${esc(s.id)}"><div class="r"><span class="sym">${esc(s.base)}<i>/USDT${s.fut ? ' Perp' : ''}</i></span>${badge(s)}</div><div class="why"><b style="font-weight:600;color:var(--tx)">${name(s)}.</b> ${why(s)}</div><canvas data-b="${esc(s.base)}" data-m="${s.fut ? 'fut' : 'spot'}" data-n="${bars}" data-id="${esc(s.id)}"></canvas>${lv(s)}</button>`; }
function list(a, none){ if (!a.length) return `<div class="empty">${none}</div>`; let d = '', o = ''; for (const s of a){ const x = dy(at(s)); if (x !== d) o += `<div class="day">${d = x}</div>`; o += card(s); } return o; }
const NET = w => `<div class="empty">Couldn't reach ${w}. Check your connection; Ricochet keeps retrying.</div>`;
function render(){
  document.querySelectorAll('[data-m][role=tab]').forEach(b => b.setAttribute('aria-selected', b.dataset.m === mkt));
  $('#seg').innerHTML = SEG[mkt].map(([k, n]) => `<button role="tab" data-s="${k}" aria-selected="${k === seg}">${n}</button>`).join('');
  let h = '';
  if (seg === 'gain') h = !top15[mkt].length ? (err[mkt] ? NET(mkt === 'spot' ? 'Binance' : 'Binance Futures') : '<div class="empty">Loading the top 15…</div>') : `<p class="note">24h gainers on Binance ${mkt === 'spot' ? 'Spot' : 'Futures'}. The right column shows how far price is from MA33 on the 1h chart.</p>` + top15[mkt].map((x, i) => { const o = kline[mkt + x.base]; let d = null; if (o && o.k.length > 33) d = (x.price / sma(o.k.map(q => q[4]), 33).pop() - 1) * 100; const near = d != null && Math.abs(d) <= 1.5;
    return `<button class="g" data-c="${esc(x.base)}"><span class="k">${i+1}</span><span><b style="font-weight:600">${esc(x.base)}</b><small>${fmt(x.price)}</small></span><canvas data-b="${esc(x.base)}" data-m="${mkt}" data-n="60"></canvas><span class="x"><b class="${cls(x.chg)}" style="font-weight:600">${pct(x.chg)}</b><small ${near ? 'style="color:var(--cy)"' : ''}>${d == null ? '' : near ? 'At MA33' : pct(d) + ' vs MA33'}</small></span></button>`; }).join('');
  else if (mkt === 'fut') h = futSet ? `<p class="note">Setups from the last 3 days on the current top 15 futures gainers. These are checked while the app is open; alerts are sent for Spot only.</p>` + list(futSet, 'None of the top 15 futures gainers has touched MA33 in the last 3 days.') : err.fut ? NET('Binance Futures') : '<div class="empty">Checking the top 15 futures gainers…</div>';
  else if (!data) h = dataErr ? NET('the scanner') : '<div class="empty">Loading setups…</div>';
  else if (seg === 'set') h = list(data.setups.filter(s => Date.now() - at(s) < 3 * 24 * H), 'No top-15 coin has touched MA33 in the last 3 days.');
  else if (seg === 'early') h = `<p class="note">Same retest pattern on coins that are <b style="color:var(--tx);font-weight:600">not in the top 15 yet</b>, last 24 hours. DIA, PLUME and CYBER were all in this group when they touched MA33. You get one alert when each touches MA33.</p>` + list(data.early.filter(s => s.status !== 'STOP'), 'No early retests in the last 24 hours.');
  else h = results();
  const key = mkt + seg; if (h !== shown){ $('#body').innerHTML = h; shown = h; } if (render.k !== key){ render.k = key; scrollTo(0, 0); }
  paint();
}
function results(){
  const d = data.setups.filter(s => s.closed || s.status[0] === 'T'), w = d.filter(s => s.status[0] === 'T').length, l = d.filter(s => s.status === 'STOP').length, op = data.setups.filter(s => s.status === 'OPEN').length;
  let h = `<h3>Recent setups</h3><div class="st2"><div><b class="up">${w}</b><span>reached T1 or better</span></div><div><b class="dn">${l}</b><span>stopped first</span></div><div><b>${op}</b><span>still open</span></div></div><p class="note">Measured from the MA33 touch price. T1 is as far away as the stop, T2 is twice and T3 three times as far.</p>`;
  if (bt){ const r = (n, x) => `<tr><td>${n}</td><td>${x.n}</td><td>${x.t1}%</td><td class="up">+${x.up}%</td><td class="dn">${x.dn}%</td></tr>`;
    h += `<h3>200-day test</h3><table><tr><th>Setup</th><th>Count</th><th>T1 before stop</th><th>Typical high, 24h</th><th>Typical low, 24h</th></tr>${r('MA33 retest', bt.retest)}${r('50% pump', bt.p50)}${r('100% pump', bt.p100)}${r('150% pump', bt.p150)}</table><p class="note">About half reach T1 first, which after fees is slightly negative if every alert is taken. Use the alerts to find charts, then choose which ones to trade.</p>`; }
  return h + `<h3>History</h3><table><tr><th>Setup</th><th>Touch</th><th>Best move</th><th>Result</th></tr>${data.setups.slice(0, 80).map(s => `<tr data-id="${esc(s.id)}" style="cursor:pointer"><td>${esc(s.base)}<br><span style="color:var(--mut)">${name(s)}</span></td><td>${dy(s.touch_ts).slice(5)}<br>${tm(s.touch_ts)}</td><td>+${s.best.toFixed(1)}%</td><td class="${s.status === 'STOP' ? 'dn' : s.status[0] === 'T' ? 'up' : ''}">${{STOP:'Stop', OPEN:'Open', EXPIRED:'Expired'}[s.status] || s.status}</td></tr>`).join('')}</table>`;
}
function status(){ if (!data) return void ($('#stat').textContent = dataErr ? 'Scanner offline' : 'Loading…'); const old = Date.now() - data.updated > 2.2 * H; $('#stat').innerHTML = `${old ? '<span class="dn">Scanner delayed</span>' : data.coins + ' coins checked'}<br>${tm(data.updated)}, next ${tm(Math.ceil(Date.now() / H) * H)}`; }
function toast(t){ const e = $('#toast'); e.textContent = t; e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => e.hidden = true, 6000); }

/* ---------- full chart ---------- */
let chart, cd, s8, s33, vol, lines = [], tmr, tf = '1h', kk = [], req = 0;
const OFF = -new Date().getTimezoneOffset() * 60, IV = {'15m':900, '1h':3600, '4h':14400, '1d':86400};
function make(){
  chart = LightweightCharts.createChart($('#cv'), {autoSize:true, layout:{background:{color:'#181A20'}, textColor:'#929AA5', fontFamily:'Plex, sans-serif', fontSize:11}, grid:{vertLines:{color:'#22272F'}, horzLines:{color:'#22272F'}}, rightPriceScale:{borderColor:'#2B3139', scaleMargins:{top:.08, bottom:.22}}, timeScale:{borderColor:'#2B3139', timeVisible:true, rightOffset:5}, crosshair:{mode:0}});
  cd = chart.addCandlestickSeries({upColor:'#2EBD85', downColor:'#F6465D', wickUpColor:'#2EBD85', wickDownColor:'#F6465D', borderVisible:false});
  vol = chart.addHistogramSeries({priceScaleId:'v', priceFormat:{type:'volume'}, lastValueVisible:false, priceLineVisible:false}); chart.priceScale('v').applyOptions({scaleMargins:{top:.84, bottom:0}});
  const ln = c => chart.addLineSeries({color:c, lineWidth:2, lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false}); s8 = ln('#F0B90B'); s33 = ln('#E040AA');
  chart.subscribeCrosshairMove(p => { const a = p.seriesData.get(s8), b = p.seriesData.get(s33); a && b ? leg(a.value, b.value) : legLast(); });
}
const leg = (a, b) => { $('#l8').textContent = 'MA(8): ' + fmt(a); $('#l33').textContent = 'MA(33): ' + fmt(b); };
function legLast(){ if (!kk.length) return; const c = kk.map(x => x[4]); leg(sma(c, 8).pop(), sma(c, 33).pop()); }
async function loadChart(first){
  const id = ++req, c = cur; let k; try { k = await candles(c.m, c.base, tf, 500); } catch (e){ if (first && id === req) $('#info').innerHTML = NET('Binance'); return; }
  if (id !== req || cur !== c || !k.length) return; kk = k; const T = x => x[0] / 1000 + OFF, cl = k.map(x => x[4]);
  if (first){ const p = cl[cl.length-1], prec = p >= 1000 ? 1 : p >= 1 ? 3 : Math.min(10, 3 - Math.floor(Math.log10(p))); cd.applyOptions({priceFormat:{type:'price', precision:prec, minMove:+(10 ** -prec).toFixed(prec)}}); }
  cd.setData(k.map(x => ({time:T(x), open:x[1], high:x[2], low:x[3], close:x[4]}))); vol.setData(k.map(x => ({time:T(x), value:x[5], color:x[4] >= x[1] ? '#2EBD8566' : '#F6465D66'})));
  const L = n => sma(cl, n).map((v, i) => ({time:T(k[i]), value:v})).filter(x => isFinite(x.value)); s8.setData(L(8)); s33.setData(L(33)); legLast();
  const s = c.s;
  if (first){
    lines.forEach(l => cd.removePriceLine(l)); lines = [];
    if (s){ const at0 = k[0][0], bar = t => Math.floor(t / 1000 / IV[tf]) * IV[tf] + OFF, mk = [[s.start_ts, s.kind === 'RETEST' ? 'MA cross' : 'Pump high', 'aboveBar', 'arrowDown', '#B7BDC6'], [s.touch_ts, 'Touch', 'belowBar', 'arrowUp', '#5AD8E6'], [s.bounce_ts, 'Bounce', 'aboveBar', 'circle', '#2EBD85']];
      cd.setMarkers(mk.filter(x => x[0] && x[0] >= at0).map(x => ({time:bar(x[0]), text:x[1], position:x[2], shape:x[3], color:x[4]})).sort((a, b) => a.time - b.time));
      for (const [p, t, col] of [[s.entry, 'Entry', '#929AA5'], [s.stop, 'Stop', '#F6465D'], [s.t1, 'T1', '#2EBD85'], [s.t2, 'T2', '#2EBD85'], [s.t3, 'T3', '#2EBD85']]) lines.push(cd.createPriceLine({price:p, title:t, color:col, lineWidth:1, lineStyle:2, axisLabelVisible:true}));
    } else cd.setMarkers([]);
    const back = s && tf === '1h' ? Math.max(90, (Date.now() - s.start_ts) / H + 40) : 90; chart.timeScale().setVisibleLogicalRange({from:k.length - Math.min(back, k.length), to:k.length + 5});
  }
  const p = cl[cl.length-1]; $('#cp').textContent = fmt(p); const n = Math.round(86400 / IV[tf]); if (k.length > n){ const g = (p / cl[cl.length-1-n] - 1) * 100; $('#cc').textContent = pct(g); $('#cc').className = cls(g); }
}
function open_(o){
  cur = o; $('#sh').hidden = true; $('#ch').hidden = false; document.body.style.overflow = 'hidden'; if (!chart) make(); tf = '1h'; tfs();
  $('#cs').innerHTML = `${esc(o.base)}<i>/USDT</i>`; $('#cm').textContent = o.m === 'fut' ? 'Binance Futures' : 'Binance Spot'; $('#cp').textContent = $('#cc').textContent = $('#l8').textContent = $('#l33').textContent = ''; kk = []; [cd, s8, s33, vol].forEach(x => x.setData([]));
  $('#info').innerHTML = o.s ? `<div class="r"><b style="font-weight:600">${name(o.s)}</b>${badge(o.s)}</div><div class="why">${why(o.s)}</div>${lv(o.s)}` : ''; $('#info').hidden = !o.s;
  $('#bb').href = o.m === 'fut' ? `https://www.binance.com/en/futures/${o.base}USDT` : `https://www.binance.com/en/trade/${o.base}_USDT?type=spot`; $('#tv').href = `https://www.tradingview.com/chart/?symbol=BINANCE:${o.base}USDT${o.m === 'fut' ? '.P' : ''}&interval=60`;
  loadChart(true); clearInterval(tmr); tmr = setInterval(() => { if (!document.hidden) loadChart(false); }, 5000);
}
function shut(){ cur = null; req++; clearInterval(tmr); $('#ch').hidden = true; document.body.style.overflow = ''; }
function tfs(){ $('#tf').innerHTML = Object.keys(IV).map(x => `<button data-t="${x}" aria-selected="${x === tf}">${x === '1d' ? '1D' : x}</button>`).join(''); }
async function route(){
  const h = location.hash; if (h.startsWith('#s=')){ const id = decodeURIComponent(h.slice(3)); if (!data && !/-F[RP]-/.test(id)) return; const s = find(id); if (s) return open_({m:s.fut ? 'fut' : 'spot', base:s.base, s}); return open_({m:/-F[RP]-/.test(id) ? 'fut' : 'spot', base:id.split('-')[0]}); }
  const c = h.match(/^#c=(spot|fut)\.([A-Za-z0-9]+)$/); if (c) return open_({m:c[1], base:c[2]}); shut();
}

/* ---------- alert settings ---------- */
const app = window.RicochetApp;
function settings(){
  const p = app ? JSON.parse(app.prefs()) : null, o = (k, t, d) => `<label class="op"><span>${t}<small>${d}</small></span><input type="checkbox" data-k="${k}" ${p[k] ? 'checked' : ''}></label>`;
  $('#sh').innerHTML = `<div role="dialog" aria-label="Alert settings"><h2>Alerts</h2>` + (p ? o('retest', 'MA33 retest', 'MA8 crosses MA33, price comes back to it') + o('pullback', 'Big pump back at MA33', 'After a 50%, 100% or 150% pump') + o('touch', 'When price touches MA33', 'The earliest alert') + o('bounce', 'When the bounce is confirmed', 'Hourly candle closes green above MA33') + ('early' in p ? o('early', 'Early coins', 'MA33 retest before the coin is in the top 15, about 50 a day') : '') + `<div class="btns" style="padding:16px 0 0"><button class="pri" id="test">Send test alert</button><button class="pri" id="bat">Allow in background</button></div><p class="note" style="padding:10px 0 0">If alerts arrive late, tap “Allow in background” and set battery use to Unrestricted.</p>` : '<p class="note" style="padding:0">Phone notifications come from the Ricochet Android app. This web page shows the same setups and charts.</p>') + '</div>';
  $('#sh').hidden = false;
}
$('#sh').onclick = e => { if (e.target.id === 'sh') $('#sh').hidden = true; if (e.target.id === 'test') app.test(); if (e.target.id === 'bat') app.battery(); };
$('#sh').onchange = e => { if (e.target.dataset.k) app.setPref(e.target.dataset.k, e.target.checked); };
$('#bell').onclick = settings;
document.addEventListener('click', e => { const q = s => e.target.closest(s); let x;
  if ((x = q('[role=tab][data-m]'))){ mkt = x.dataset.m; if (!SEG[mkt].some(s => s[0] === seg)) seg = 'set'; render(); loadTop(mkt); }
  else if ((x = q('[data-s]'))){ seg = x.dataset.s; render(); }
  else if ((x = q('[data-t]'))){ tf = x.dataset.t; tfs(); loadChart(true); }
  else if ((x = q('button[data-id],tr[data-id]'))) location.hash = 's=' + encodeURIComponent(x.dataset.id);
  else if ((x = q('[data-c]'))) location.hash = `c=${mkt}.${x.dataset.c}`; });
let depth = 0; addEventListener('hashchange', () => { if (location.hash) depth++; route(); });
$('#back').onclick = () => { if (depth > 0){ depth--; history.back(); } else { history.replaceState(null, '', location.pathname); shut(); } };
document.addEventListener('keydown', e => { if (e.key === 'Escape'){ if (!$('#sh').hidden) $('#sh').hidden = true; else if (!$('#ch').hidden) $('#back').click(); } });
j('backtest.json').then(b => { bt = b; render(); }).catch(() => {});
render(); loadSetups().then(route); loadTop('spot'); if (/^#c=/.test(location.hash)) route();
setInterval(() => { if (!document.hidden) loadTop(mkt); }, 20000); setInterval(() => { if (!document.hidden) loadSetups(); }, 60000);
document.addEventListener('visibilitychange', () => { if (!document.hidden){ loadSetups(); loadTop(mkt); } });
addEventListener('resize', paint);
