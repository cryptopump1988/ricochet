/* Same rules as scanner/rules.py, for the Futures tab and the MA33 distance shown on each gainer.
   k: [[openTime, open, high, low, close, quoteVolume], ...] closed 15m or 1h candles. Keep both files in step. */
const P = {fast:8, slow:33, tolMin:.010, tolAtr:.35, tolMax:.03, below:14, run:.02, life:72, pumpWin:72, pumpLife:168, confirm:8, fail:.03};
const P15 = {...P, tolMin:.005, tolMax:.02, run:.012, pumpWin:192, pumpLife:288, fail:.02}, RULES = {60:P, 15:P15};
function sma(x, n){ const o = new Array(x.length).fill(NaN); let s = 0; for (let i = 0; i < x.length; i++){ s += x[i]; if (i >= n) s -= x[i-n]; if (i >= n-1) o[i] = s/n; } return o; }
function atrPct(k, n = 14){ const tr = k.map((c, i) => { const pc = i ? k[i-1][4] : c[4]; return Math.max(c[2], pc) - Math.min(c[3], pc); }); return sma(tr, n).map((a, i) => a / k[i][4]); }
function indicators(k, P){ const c = k.map(x => x[4]), atr = atrPct(k); return {m8: sma(c, P.fast), m33: sma(c, P.slow), atr, tol: atr.map(a => Math.min(P.tolMax, Math.max(P.tolMin, (a || 0) * P.tolAtr)))}; }
const tier = g => g >= 1.5 ? 150 : g >= 1 ? 100 : 50;
function scan(k, P){
  const n = k.length, ev = []; if (n < P.slow + 4) return ev;
  const {m8, m33, tol} = indicators(k, P); let A = null, B = null, wait = [];
  for (let i = P.slow; i < n; i++){
    const [, o, h, l, c] = k[i], up = m8[i] > m33[i], near = l <= m33[i] * (1 + tol[i]), slope = i >= P.slow + 2 ? m33[i] / m33[i-3] - 1 : 0;
    const keep = [];
    for (const w of wait){
      w.low = Math.min(w.low, l);
      if (c < m33[i] * (1 - P.fail) || i - w.i > P.confirm) continue;
      if (c > m33[i] && c > o && c > w.close){ ev.push({i, kind:w.kind, stage:'BOUNCE', gain:w.gain, tier:w.tier, low:w.low, peak:w.peak, start:w.start, touch:w.i}); continue; }
      keep.push(w);
    }
    wait = keep;
    const touch = (kind, gain, t, peak, start) => { ev.push({i, kind, stage:'TOUCH', gain, tier:t, low:l, peak, start, touch:i}); wait.push({i, kind, gain, tier:t, low:l, peak, start, close:c}); };
    let lo = Infinity; for (let j = Math.max(0, i - P.pumpWin); j <= i; j++) lo = Math.min(lo, k[j][3]);
    const g = h / lo - 1; if (g >= .5 && (!B || h > B.peak)) B = {peak:h, gain:g, i};
    let hitB = false;
    if (B){
      if (i - B.i > P.pumpLife) B = null;
      else if (i > B.i && near){ if (c >= m33[i] * (1 - P.fail)){ touch('PULLBACK', B.gain, tier(B.gain), B.peak, B.i); hitB = true; } B = null; }
    }
    if (up && !(m8[i-1] > m33[i-1])){
      const j = Math.max(P.slow - 1, i - 24); let below = 0; for (let q = j; q < i; q++) if (m8[q] <= m33[q]) below++;
      if (below >= Math.min(P.below, i - j)) A = {x:i, peak:h, left:false};
    } else if (!up) A = null;
    if (A){
      A.peak = Math.max(A.peak, h);
      if (i - A.x > P.life) A = null;
      else if (A.left && near){ if (slope >= -.0015 && c >= m33[i] * (1 - P.fail) && !hitB) touch('RETEST', A.peak / m33[A.x] - 1, 0, A.peak, A.x); A.left = false; }
      else if (h >= m33[i] * (1 + Math.max(P.run, 1.5 * tol[i])) && !near) A.left = true;
    }
  }
  return ev;
}
function levels(k, e, P){ const kk = k.slice(0, e.i + 1), d = indicators(kk, P), c = k[e.i][4], a = d.atr[e.i] * c, stop = Math.min(e.low, d.m33[e.i]) - .5 * a, r = c - stop; return {entry:c, stop, t1:c+r, t2:c+2*r, t3:c+3*r, risk:r/c}; }
function outcome(k, i, s){
  let best = 0, hi = 0; const lab = () => 'T' + best;
  for (let j = i + 1; j < k.length; j++){
    if (k[j][3] <= s.stop) return [best ? lab() : 'STOP', hi, true];
    hi = Math.max(hi, k[j][2] / s.entry - 1);
    while (best < 3 && k[j][2] >= s['t' + (best + 1)]) best++;
    if (best === 3 || j - i >= 72) return [best ? lab() : 'EXPIRED', hi, true];
  }
  return [best ? lab() : 'OPEN', hi, false];
}
if (typeof module !== 'undefined') module.exports = {scan, levels, outcome, sma, indicators, RULES};
