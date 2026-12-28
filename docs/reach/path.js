// 장중 도달 확률 — 예측 그래프(08:00~20:00) · 2026-12-13 사용자 요청
// 그리는 것: 실제 경로(굵은 선) · 첫 그림(06:50판 — 고정, 평가 기준)의 가운데 선과 10~90% 띠 · 가장 최근 판의 선과 띠 · (켜면) 중간 판 선 · 승인된 후보 선.
// 자료: data/path.json(오늘), data/path_log/날짜.json(지난 날 + 실제), data/path_eval.json(채점·후보), 실시간 실제 경로는 지금판 중계(rtmsg 이벤트).
(() => {
  const box = document.getElementById('pathbox'); if (!box) return;
  const css = document.createElement('style'); css.textContent = `
#pathbox{--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#5a3ea8;--grid:#e9ecef;--tx:#191919;--tx2:#666;--surf:#fff;border:1px solid var(--bd);border-radius:12px;padding:10px 12px;margin:10px 0 14px;background:var(--surf);color:var(--tx)}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) #pathbox{--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#cfa8ff;--grid:#2a2f36;--tx:#efefef;--tx2:#9c9c9c;--surf:#191919}}
:root[data-theme="dark"] #pathbox{--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#cfa8ff;--grid:#2a2f36;--tx:#efefef;--tx2:#9c9c9c;--surf:#191919}
#pathbox .pc{position:relative;margin-top:4px}#pathbox svg{display:block;width:100%;height:auto;touch-action:pan-y}
#pathbox .pleg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--tx2);margin:4px 0}#pathbox .pleg i{display:inline-block;width:18px;height:0;border-top:3px solid;vertical-align:middle;margin-right:5px}
#pathbox .pleg i.d{border-top-style:dashed;border-top-width:2px}#pathbox .pleg i.b{height:10px;border:0;opacity:.25}
#pathbox .ptier{display:flex;flex-wrap:wrap;gap:3px 14px;align-items:baseline;font-size:13px;margin:6px 0 4px;font-variant-numeric:tabular-nums}#pathbox .ptier>span{white-space:nowrap}#pathbox .ptier .n{color:var(--tx2);font-size:12px;white-space:normal}
#pathbox .ptier .g{display:inline-block;padding:0 7px;border-radius:999px;border:1.5px solid var(--tx);font-weight:700;font-size:12px;line-height:1.5}#pathbox .ptier .g2{background:var(--tx);color:var(--surf)}#pathbox .ptier .g0{border:1px solid var(--bd);color:var(--tx2);font-weight:600}
#p-ten{--tn-tx:var(--tx);--tn-tx2:var(--tx2);--tn-bg:var(--surf);--tn-bd:var(--bd);--tn-grid:var(--grid);--tn-m:var(--s2);--tn-g:var(--s4);--tn-ok:var(--ok);--tn-bad:var(--bad)}
#pathbox .ptip{position:absolute;pointer-events:none;background:var(--surf);border:1px solid var(--bd);border-radius:8px;padding:6px 8px;font-size:12px;line-height:1.45;box-shadow:0 2px 10px rgba(0,0,0,.15);white-space:nowrap;z-index:3}
#pathbox .ptip b{font-variant-numeric:tabular-nums}#pathbox .ptip i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px}
#pathbox .phl{display:grid;grid-template-columns:auto repeat(13,minmax(0,1fr));gap:2px;font-size:11px;align-items:center;margin-top:6px;font-variant-numeric:tabular-nums}
#pathbox .phl span{text-align:center;padding:2px 0;border-radius:3px;color:var(--tx)}#pathbox .phl .h{color:var(--tx2);text-align:left;padding-right:6px;white-space:nowrap}#pathbox .phl .t{color:var(--tx2);font-size:10px}
#pathbox h3{font-size:14px;margin:14px 0 4px}#pathbox table{border-collapse:collapse;font-size:12px;width:100%;font-variant-numeric:tabular-nums}#pathbox td,#pathbox th{padding:3px 6px;border-bottom:1px solid var(--bd);text-align:right;white-space:nowrap}
#pathbox th{color:var(--tx2);font-weight:600}#pathbox td.l,#pathbox th.l{text-align:left;white-space:normal}#pathbox .tw2{overflow:auto;max-height:260px}#pathbox .tw2 table{min-width:560px}#pathbox .tw2 td.l:first-child{white-space:nowrap}
#pathbox .pst{display:inline-block;padding:1px 8px;border-radius:999px;border:1px solid var(--bd);font-size:12px;font-weight:700}#pathbox .pst.ok{color:var(--ok);border-color:var(--ok)}#pathbox .pst.wait{color:var(--tx2)}
#pathbox select{font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--bd);border-radius:8px;background:var(--surf);color:var(--tx)}#pathbox details{margin-top:8px}#pathbox summary{cursor:pointer;font-size:13px}`;
  document.head.appendChild(css);
  box.innerHTML = `<div><b>예측 그래프 — 08:00~20:00</b> <span class="mut" id="p-sub">자료 읽는 중…</span></div>
<div class="bar" style="margin:6px 0"><div class="seg" id="p-inst"><button data-v="S" aria-pressed="true">현물</button><button data-v="F" aria-pressed="false">근월물 선물</button></div>
<select id="p-date" aria-label="날짜"></select><label class="mut" style="align-self:center"><input type="checkbox" id="p-mid" checked> 새 판 덧그림 보기</label></div>
<div class="ptier" id="p-tier"></div><div class="pleg" id="p-leg"></div><div class="pc" id="p-chart"></div><div id="p-hl"></div><p class="mut" id="p-note" style="margin:6px 0 0;font-size:12px"></p>
<div id="p-ten"></div>
<div id="p-cand"></div>
<details id="p-evd"><summary>채점·검증 — 날짜별 점수와 걷기 전진 결과</summary><div id="p-eval"></div></details>
<details><summary>표로 보기(30분 간격)</summary><div class="tw2" id="p-table"></div></details>`;
  const $ = (id) => document.getElementById(id), P = { inst: 'S', date: null, today: null, L: null, E: null, live: null, mid: true, logs: {} };
  const mins = (t) => (+t.slice(0, 2)) * 60 + (+t.slice(2, 4)), hm = (m) => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
  const sg = (v, d = 2) => (v == null || isNaN(v) ? '—' : (v > 0 ? '+' : '') + (+v).toFixed(d));
  const J = async (u) => { const r = await fetch(u + '?t=' + Math.floor(Date.now() / 60000), { cache: 'no-store' }); if (!r.ok) throw new Error(u); return r.json(); };
  const X0 = 480, X1 = 1200, SEGNAME = { pre: 'NXT 프리마켓 묶음', reg: '코스피200', eve: '저녁 묶음(20:00)', day: '선물 주간', ngt: '선물 야간' };
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function actual(L) {                                     // [{t:[분], v:[%]}]
    const c = (L.base || {})[P.inst + '_c'], out = [];
    for (const s of ((L.actual || {})[P.inst] || [])) out.push({ seg: s.seg, t: s.t.map(mins), v: s.v });
    if (P.date === P.today && P.live && P.live.d === P.today && c) {
      const t = P.inst === 'S' ? P.live.t : P.live.tF, v = P.inst === 'S' ? P.live.S : P.live.F;
      if (t && t.length) { const k = P.inst === 'S' ? 'reg' : 'day'; const i = out.findIndex((s) => s.seg === k); const s = { seg: k, t: t.map(mins), v: v.map((x) => 100 * (x / c - 1)), live: true }; if (i >= 0) out[i] = s; else out.push(s); }
    }
    return out.filter((s) => s.v.some((x) => x != null));
  }
  const at = (segs, m) => { for (const s of segs) { const i = s.tm.indexOf(m); if (i >= 0) return { q10: s.q10[i], q50: s.q50[i], q90: s.q90[i], seg: s.seg }; } return null; };
  const prep = (a) => ((a && a[P.inst]) || []).map((s) => ({ ...s, tm: s.t.map(mins) }));

  function chart(el, L, curves, title) {
    // curves: [{name, color, segs, band, w, dash}] — 첫 번째가 평가 기준
    const W = Math.max(320, Math.min(950, el.clientWidth || 900)), H = W < 520 ? 260 : 320, m = { l: 44, r: 54, t: 18, b: 24 }, act = actual(L), c = (L.base || {})[P.inst + '_c'];
    let lo = Infinity, hi = -Infinity; const see = (v) => { if (v != null && !isNaN(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } };
    const hasBand = (cv, s) => (s.band != null ? s.band : cv.band);
    curves.forEach((cv) => cv.segs.forEach((s) => { (hasBand(cv, s) ? s.q10 : s.q50).forEach(see); (hasBand(cv, s) ? s.q90 : s.q50).forEach(see); })); act.forEach((s) => s.v.forEach(see));
    const lv = P.inst === 'S' && L.levels ? L.levels : {}; if (lv.hi) see(lv.hi['0.5']); if (lv.lo) see(lv.lo['0.5']);
    if (!isFinite(lo)) { el.innerHTML = '<p class="mut">이 날은 그릴 예측이 없습니다.</p>'; return; }
    const pad = Math.max(0.3, (hi - lo) * 0.08); lo -= pad; hi += pad;
    const x = (t) => m.l + (t - X0) / (X1 - X0) * (W - m.l - m.r), y = (v) => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
    const step = [0.25, 0.5, 1, 2, 2.5, 5, 10].find((s) => (hi - lo) / s <= 7) || 10; let g = '';
    for (const [a, b, n] of (P.inst === 'S' ? [[480, 530, 'NXT 프리마켓'], [540, 930, '정규장'], [940, 1200, '시간외·NXT 저녁']] : [[525, 945, '주간'], [1080, 1200, '야간']])) {
      g += `<rect x="${x(a)}" y="${m.t}" width="${x(b) - x(a)}" height="${H - m.t - m.b}" fill="var(--grid)" opacity=".35"/><text x="${(x(a) + x(b)) / 2}" y="${m.t - 5}" text-anchor="middle" font-size="10" fill="var(--tx2)">${n}</text>`; }
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)" stroke-width="${Math.abs(v) < 1e-9 ? 1.5 : 1}"/><text x="${m.l - 5}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--tx2)">${sg(v, step < 1 ? 2 : 1)}%</text>`;
      if (c) g += `<text x="${W - m.r + 5}" y="${y(v) + 4}" font-size="11" fill="var(--tx2)">${(c * (1 + v / 100)).toFixed(1)}</text>`; }
    for (let t = 480; t <= 1200; t += (W < 520 ? 120 : 60)) g += `<text x="${x(t)}" y="${H - 7}" text-anchor="middle" font-size="11" fill="var(--tx2)">${hm(t)}</text>`;
    const path = (ts, vs) => { let d = '', pen = false; ts.forEach((t, i) => { const v = vs[i]; if (v == null || isNaN(v)) { pen = false; return; } d += (pen ? 'L' : 'M') + x(t).toFixed(1) + ' ' + y(v).toFixed(1); pen = true; }); return d; };
    let bands = '', lines = '', labels = [];
    curves.forEach((cv) => {
      let lastReg = null;
      cv.segs.forEach((s) => {
        if (s.tm.length === 1) {                                   // 20:00 끝 값만 — 세로 막대(10~90%)와 점, 앞 구간 끝에서 점선으로 잇는다
          const X = x(s.tm[0]);
          if (hasBand(cv, s)) bands += `<line x1="${X}" x2="${X}" y1="${y(s.q90[0])}" y2="${y(s.q10[0])}" stroke="${cv.color}" stroke-width="${cv.kind === 'first' ? 9 : 4}" opacity="${cv.kind === 'first' ? .22 : .55}" stroke-linecap="round"/>`;
          if (lastReg && (cv.kind !== 'over' || (cv.op || 1) === 1)) lines += `<line x1="${x(lastReg[0])}" y1="${y(lastReg[1])}" x2="${X}" y2="${y(s.q50[0])}" stroke="${cv.color}" stroke-width="${cv.w * 0.75}" stroke-dasharray="3 4" opacity="${0.8 * (cv.op || 1)}"/>`;
          lines += `<circle cx="${X}" cy="${y(s.q50[0])}" r="${cv.w >= 2 ? 4 : 3}" fill="${cv.color}" stroke="var(--surf)" stroke-width="2" opacity="${cv.op || 1}"/>`; labels.push([X, y(s.q50[0]), cv]); return; }
        if (hasBand(cv, s)) bands += `<path d="${path(s.tm, s.q90)}${path(s.tm.slice().reverse(), s.q10.slice().reverse()).replace('M', 'L')}Z" fill="${cv.color}" opacity=".16"/>`;
        lines += `<path d="${path(s.tm, s.q50)}" fill="none" stroke="${cv.color}" stroke-width="${cv.w}" stroke-linejoin="round" stroke-linecap="round"${cv.dash ? ' stroke-dasharray="6 4"' : ''} opacity="${cv.op || 1}"/>`;
        lastReg = [s.tm[s.tm.length - 1], s.q50[s.q50.length - 1]]; if (s.seg === 'reg' || s.seg === 'day') labels.push([x(lastReg[0]), y(lastReg[1]), cv]);
      });
    });
    let ref = '';
    for (const [k, nm] of [['hi', '고가 예상(중간)'], ['lo', '저가 예상(중간)']]) if (lv[k] && lv[k]['0.5'] != null) {
      const yy = y(lv[k]['0.5']); ref += `<line x1="${x(540)}" x2="${x(930)}" y1="${yy}" y2="${yy}" stroke="var(--tx2)" stroke-width="1.5" stroke-dasharray="6 4"/><text x="${x(545)}" y="${yy + (k === 'hi' ? -4 : 12)}" font-size="10.5" fill="var(--tx2)">${nm} ${sg(lv[k]['0.5'])}%</text>`; }
    let al = ''; act.forEach((s) => { al += `<path d="${path(s.t, s.v)}" fill="none" stroke="var(--tx)" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>`; });
    const la = act.length ? act[act.length - 1] : null; if (la) { let i = la.v.length - 1; while (i >= 0 && la.v[i] == null) i--; if (i >= 0) al += `<circle cx="${x(la.t[i])}" cy="${y(la.v[i])}" r="3.5" fill="var(--tx)" stroke="var(--surf)" stroke-width="2"/>`; }
    let dl = ''; const used = [];                           // 선 끝 이름표(겹치면 건너뜀 — 범례가 대신한다)
    labels.forEach(([X, Y, cv]) => { if (!cv.tag || used.some((u) => Math.abs(u[0] - X) < 60 && Math.abs(u[1] - Y) < 12)) return; used.push([X, Y]);
      const end = X > W - m.r - 70; dl += `<text x="${end ? X - 7 : X + 7}" y="${Y - 6}" text-anchor="${end ? 'end' : 'start'}" font-size="10.5" fill="var(--tx)" stroke="var(--surf)" stroke-width="3" paint-order="stroke">${esc(cv.tag)}</text>`; });
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}">${g}${bands}${ref}${lines}${al}${dl}<line id="xh" y1="${m.t}" y2="${H - m.b}" stroke="var(--tx2)" stroke-width="1" opacity="0"/><rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/></svg><div class="ptip" hidden></div>`;
    const svg = el.querySelector('svg'), tip = el.querySelector('.ptip'), xh = svg.querySelector('#xh');
    const move = (ev) => {
      const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * (W / r.width); let t = Math.round((X0 + (px - m.l) / (W - m.l - m.r) * (X1 - X0)) / 5) * 5; t = Math.max(X0, Math.min(X1, t));
      let rows = ''; let av = null; act.forEach((s) => { let best = -1, bd = 6; s.t.forEach((tt, i) => { if (s.v[i] != null && Math.abs(tt - t) < bd) { bd = Math.abs(tt - t); best = i; } }); if (best >= 0) av = s.v[best]; });
      if (av != null) rows += `<div><i style="background:var(--tx)"></i>실제 <b>${sg(av)}%</b>${c ? ' · ' + (c * (1 + av / 100)).toFixed(2) : ''}</div>`;
      const hit = curves.map((cv) => [cv, at(cv.segs, t)]).filter((x) => x[1]), lastOver = hit.filter((x) => x[0].kind === 'over').pop();
      hit.filter((x) => x[0].kind !== 'over' || x === lastOver).forEach(([cv, q]) => { rows += `<div><i style="background:${cv.color}"></i>${esc(cv.name)} <b>${sg(q.q50)}%</b> <span style="color:var(--tx2)">(${sg(q.q10)} ~ ${sg(q.q90)})${c ? ' · ' + (c * (1 + q.q50 / 100)).toFixed(1) : ''}</span></div>`; });
      if (!rows) { tip.hidden = true; xh.setAttribute('opacity', 0); return; }
      xh.setAttribute('x1', x(t)); xh.setAttribute('x2', x(t)); xh.setAttribute('opacity', .6); tip.hidden = false; tip.innerHTML = `<div style="color:var(--tx2)">${hm(t)}</div>${rows}`;
      const tx = (x(t) / W) * r.width; tip.style.left = Math.max(0, Math.min(r.width - tip.offsetWidth, tx + (tx > r.width * 0.6 ? -tip.offsetWidth - 10 : 10))) + 'px'; tip.style.top = '8px';
    };
    svg.addEventListener('pointermove', move); svg.addEventListener('pointerdown', move); svg.addEventListener('pointerleave', () => { tip.hidden = true; xh.setAttribute('opacity', 0); });
  }

  // 첫 그림 = 06:50판(있으면). 06:50판 전에는 전날 그림(16:20·20:10판) 가운데 처음 것.
  const firstIdx = (A) => { const i = A.findIndex((a) => a.key === 'pre'); return i >= 0 ? i : 0; };
  const nm0 = (a) => (a.key === 'pre' ? `첫 그림(${a.label})` : `전날 그림(${a.label})`) + (a.use === '폭만' ? ' · 폭만' : '');
  function curvesOf(L, anchors, color, nameFn, opt = {}) {
    // 첫 그림(고정) + 새 판마다 덧그림(옛 것일수록 흐리게). 띠는 첫 그림과, 구간마다 가장 최근 판에만. 첫 그림 앞의 전날 그림은 회색 점선.
    const A0 = (anchors || []).filter((a) => prep(a).length), out = []; if (!A0.length) return out;
    const f = firstIdx(A0), A = A0.slice(f);
    if (!opt.noOver) A0.slice(0, f).forEach((a, i) => out.push({ kind: 'prev', name: `전날 그림(${a.label})${a.use === '폭만' ? ' · 폭만' : ''}`, tag: i === f - 1 ? '전날' : null, color: 'var(--tx2)', segs: prep(a), band: false, w: 1.25, op: 0.75, dash: true }));
    out.push({ kind: opt.kind || 'first', name: nameFn(A[0], 'first'), tag: opt.tag ? opt.tag(A[0], 'first') : null, color, segs: prep(A[0]), band: opt.band !== false, w: 2, dash: !!opt.dash });
    // 승인된 실험 판(2026-12-28 「08:50에 한 번 더 그리기」)은 초록 선으로 따로 — 새 판이 나와도 흐려지지 않고, 띠는 그 판이 가장 최근일 때만
    const R = A.slice(1), ov = R.filter((a) => !a.exp), lastOf = {}; R.forEach((a, i) => prep(a).forEach((s) => { lastOf[s.seg] = i; }));
    R.forEach((a, i) => {
      if (a.exp ? !opt.exp : opt.noOver) return;
      const segs = prep(a).map((s) => ({ ...s, band: !opt.noOver && opt.lastBand !== false && lastOf[s.seg] === i }));
      if (a.exp) { out.push({ kind: 'exp', name: `${a.label}(승인된 선)`, tag: a.label, color: 'var(--s3)', segs, band: false, w: 2 }); return; }
      const j = ov.indexOf(a), newest = j === ov.length - 1;
      out.push({ kind: 'over', name: nameFn(a, 'last'), tag: newest && opt.tag ? opt.tag(a, 'last') : null, color: opt.lastColor || color, segs, band: false, w: segs.some((s) => s.band) ? 2 : 1.25, op: newest ? 1 : 0.3 + 0.5 * (j / Math.max(1, ov.length - 1)), dash: !!opt.dash }); });
    return out;
  }

  function draw() {
    const L = P.L, E = P.E || {}; if (!L) return;
    const A = L.anchors || [], ovs = A.slice(firstIdx(A) + 1).filter((a) => !a.exp), last = ovs[ovs.length - 1], xa = A.find((a) => a.exp), isToday = P.date === P.today;
    $('p-sub').textContent = `${L.for_date} · ${L.src === '기록' ? '그날 실제로 그린 기록' : '재계산(그날 전까지 자료로만 다시 그림)'} · 전날 종가 대비 % (오른쪽 눈금 = 지수)` + (L.built && L.src === '기록' ? ` · 처음 그린 시각 ${String(L.first_built || L.built).slice(11, 16)} · 마지막으로 그린 시각 ${String(L.built).slice(11, 16)}` : '');
    const main = curvesOf(L, A, 'var(--s1)', (a, k) => (k === 'first' ? nm0(a) : `새 판(${a.label})${a.use === '폭만' ? ' · 폭만' : ''}`), { lastColor: 'var(--s2)', noOver: !P.mid, exp: true, tag: (a, k) => (k === 'first' ? (a.key === 'pre' ? '첫 그림' : '전날 그림') : a.label) });
    (L.merged || []).forEach((mg) => curvesOf(L, mg.anchors, 'var(--s3)', (a, k) => `승인된 후보 · ${mg.label} (${a.label})`, { kind: 'extra', band: false, noOver: true, dash: true, tag: () => '후보' }).forEach((c) => main.push(c)));
    let leg = `<span><i style="border-color:var(--tx)"></i>실제${isToday && P.live && P.live.d === P.today ? '(실시간)' : ''}</span><span><i style="border-color:var(--s1)"></i>${A.length && A[firstIdx(A)].key !== 'pre' ? `전날 그림 — ${esc(A[firstIdx(A)].label)} (06:50판이 나오면 바뀜)` : '첫 그림 — 06:50판, 고정'}</span><span><i class="b" style="background:var(--s1)"></i>10~90% 범위</span>`;
    if (P.mid && firstIdx(A) > 0) leg += `<span><i class="d" style="border-color:var(--tx2)"></i>전날 그림(16:20·20:10판)</span>`;
    if (P.mid && last) leg += `<span><i style="border-color:var(--s2)"></i>새 판 덧그림 — 최근 ${esc(last.label)}${ovs.length > 1 ? ', 옛 판은 흐리게' : ''}</span>`;
    if (xa) leg += `<span><i style="border-color:var(--s3)"></i>${esc(xa.label)} — 프리마켓 08:50 값을 더해 다시 그린 선(2026-12-28 승인)</span>`; else if ((L.miss || {}).b0850) leg += `<span>08:50판 선은 이날 그리지 않음 — ${esc(L.miss.b0850)}</span>`;
    if ((L.merged || []).length) leg += `<span><i class="d" style="border-color:var(--s3)"></i>승인된 후보</span>`;
    if (P.inst === 'S' && L.levels && L.levels.hi) leg += `<span><i class="d" style="border-color:var(--tx2)"></i>고가·저가 예상(중간값)</span>`;
    $('p-leg').innerHTML = leg; tier(L, A); chart($('p-chart'), L, main, '예측 그래프');
    // 고가·저가 시간대: 장 전(첫 그림) 예상 + 실제가 나온 칸, 최근 판의 '이미 나왔을 확률'은 글로
    const B = L.buckets || (E.timing || {}).buckets, a0 = A.find((a) => a.hl && a.hl.hi), src = a0 ? a0.hl : (E.timing ? { hi: { p: E.timing.hi.map((v) => 100 * v) }, lo: { p: E.timing.lo.map((v) => 100 * v) } } : null);
    const hl = [...A].reverse().find((a) => a.hl && a.hl.hi && a.hl.hi.done != null); let hlTxt = '';
    if (P.inst === 'S' && src && B) {
      const nar = (box.clientWidth || 900) < 520;
      let h = '<div class="phl"><span class="h"></span>' + B.map((b, i) => `<span class="t">${nar && i % 2 ? '' : (+b.slice(0, 2)) + ':' + b.slice(2)}</span>`).join('');
      for (const [k, nm] of [['hi', nar ? '고가 시간대' : '고가가 나올 시간대(%)'], ['lo', nar ? '저가 시간대' : '저가가 나올 시간대(%)']]) { const o = src[k]; if (!o) continue; const mx = Math.max(...o.p, 1), real = (L.hl || {})[k];
        h += `<span class="h">${nm}</span>` + o.p.map((v, i) => `<span style="background:color-mix(in srgb,var(--s1) ${Math.round(60 * v / mx)}%,transparent)${real === i ? ';outline:2px solid var(--tx);outline-offset:-1px' : ''}" title="${hm(mins(B[i]))}~ ${v}%${real === i ? ' · 실제' : ''}">${Math.round(v)}</span>`).join(''); }
      $('p-hl').innerHTML = h + '</div>';
      if (hl) hlTxt = `${esc(hl.label)} 기준으로 오늘 고가가 이미 나왔을 확률 ${hl.hl.hi.done}%, 저가 ${hl.hl.lo.done}%. `;
    } else $('p-hl').innerHTML = '';
    $('p-note').innerHTML = `가운데 선 = 그 시각 값의 중간 예상, 띠 = 10~90% 범위(10번 중 8번 들어오도록 맞춘 폭). <b>첫 그림(06:50판)은 장 전에 그려 고정</b>하고 이것으로 채점합니다. 다음 거래일 그래프는 전날 16:20판(오늘 등락·폭)과 20:10판(야간선물 20시·저녁 묶음)으로 먼저 그리고, 06:50판이 나오면 회색 점선으로 남깁니다. '폭만' = 그 판의 방향 자료가 시험을 통과하지 못해 가운데 선을 기울이지 않고 범위만 그린 것(전날 판·09:10판 이후). 새 판(08:10·09:10·10:00·13:00·14:50·15:40)이 나오면 그 시각 뒤만 주황 선으로 덧그리고 옛 선은 흐리게 남깁니다. <b>08:50판(초록 선, 2026-12-29부터)</b>은 08:10판 자료에 프리마켓 08:50 값을 더해 개장 10분 전에 한 번 더 그린 선으로, 새 판이 나와도 흐려지지 않습니다(시험한 구간인 정규장·선물 주간만). <b>신호 세기</b>는 그 판이 말하는 종가 등락의 크기를 그 전날까지의 날들과 견줘 큰 1/3 = 강, 가운데 = 중, 작은 1/3 = 약으로 나눈 것이고, 숫자는 같은 세기였던 과거 날 가운데 종가가 전날 종가보다 위·아래인지를 맞힌 날입니다. `
      + (P.inst === 'S' ? '08:00~08:50과 20:00은 지수가 없어 NXT 대형주 30종목 묶음이며, 저녁은 20:00 끝 값만 예측합니다(세로 막대). ' : '15:45~18:00은 거래가 없어 비어 있습니다. ')
      + (P.inst === 'S' && src ? `시간대 표는 장 전 예상(30분 칸마다 %)${(L.hl || {}).hi != null ? ', 굵은 테두리 = 실제 고가·저가가 나온 칸' : ''}. ` : '') + hlTxt + `${esc(L.grade || (E.meta || {}).grade || '')} · 투자 권유 아님`;
    ten(L); cand(L, E); evalBox(E); table(L, main);
  }

  // 「10:00 이후 예측」 칸(2026-12-28 사용자 요청 — 10:00판과 선물 10:00 신호를 합치지 않고 나란히). 그리기는 ten.js, 자료는 reach/ten.py 가 만든 것. 고른 날에 아직 없으면 가장 최근 것을 보인다.
  async function ten(L) {
    const el = $('p-ten'), H = P.H, want = L.for_date, I = P.inst; if (!window.TenBox) return; let Q = L.ten ? L : P.t10 && P.t10.d === want ? { ...L, ten: P.t10 } : null;
    if (!Q) for (const d of [...new Set([(P.T || {}).prev_day, (((H || {}).rows || []).filter((r) => r.d < want).pop() || {}).d])].filter((d) => d && d < want).sort().reverse()) {
      try { const g = P.logs[d] || (P.logs[d] = await J('data/path_log/' + d + '.json')); if (g.ten) { Q = g; break; } } catch (e) { /* 기록이 없는 날 */ } }
    if (P.L !== L || P.inst !== I) return;                  // 그 사이 다른 날·대상을 골랐으면 버린다
    const T = Q && Q.ten, o = T && T[I]; let act = null;
    if (o) {
      const k = I === 'S' ? 'reg' : 'day', c = (Q.base || {})[I + '_c'], lv = P.live && P.live.d === T.d && c ? { t: I === 'S' ? P.live.t : P.live.tF, v: ((I === 'S' ? P.live.S : P.live.F) || []).map((x) => (x == null ? null : 100 * (x / c - 1))) } : null;
      const s = lv && lv.t && lv.t.length ? lv : ((Q.actual || {})[I] || []).find((x) => x.seg === k); if (s) act = { t: s.t.map(mins), v: s.v.map((v) => (v == null ? null : 100 * ((1 + v / 100) / (1 + o.a / 100) - 1))) };
    }
    window.TenBox.render(el, { T, H, inst: I, act, live: P.a10, want });
  }

  // 신호 세기 한 줄(2026-12-28 승인): 장 전 판(06:50·08:10·08:50)마다 강·중·약과 같은 세기였던 과거 날의 적중. 전날 종가 대비 종가 방향에 한정된 값.
  function tier(L, A) {
    const el = $('p-tier'), T = L.tier || {}, I = P.inst, pct = (h, n) => (n ? Math.round((100 * h) / n) + '%' : '—'), ks = A.filter((a) => (T[a.key] || {})[I]);
    if (!ks.length) {
      const pre = A.some((a) => a.key === 'pre');
      el.innerHTML = !A.length ? '' : `<span><b>신호 세기</b></span><span class="n">${pre ? '이날은 매길 수 없음(방향 자료가 통과한 장 전 판이 없음)' : '06:50판이 나오면 표시합니다(전날 저녁에 그린 판은 방향을 쓰지 않아 세기가 없음)'}</span>`; return;
    }
    const seg = I === 'S' ? 'reg' : 'day', av = (((L.actual || {})[I] || []).find((s) => s.seg === seg) || { v: [] }).v, close = av.length ? av[av.length - 1] : null;
    let h = '<span><b>신호 세기</b></span>', ao = null;
    ks.forEach((a) => { const t = T[a.key][I]; if (!ao && t.ao) ao = t.ao; const ok = close == null || !close ? null : Math.sign(close) === Math.sign(t.v);
      h += `<span title="${esc(a.label)}이 말한 종가 ${sg(t.v)}% · 모든 날 ${t.H}/${t.N}일(${pct(t.H, t.N)})">${esc(a.label)} <span class="g g${t.t}">${'약중강'[t.t]}</span> ${t.v > 0 ? '▲' : '▼'} ${t.h}/${t.n}일(${pct(t.h, t.n)})${ok == null ? '' : ok ? ' → 맞음' : ' → 틀림'}</span>`; });
    h += `<span class="n">같은 세기였던 과거 날에 종가 방향(전날 종가 대비)이 맞은 수${ao && ao[0] ? ` · 시가 뒤 방향은 ‘강’인 날에도 ${ao[1]}/${ao[0]}일(${pct(ao[1], ao[0])})` : ''}${L.tier_late ? ' · 뒤에 계산해 붙임(그날 전까지의 값만 씀)' : ''}</span>`;
    el.innerHTML = h;
  }

  function cand(L, E) {
    const el = $('p-cand'), C = (E.cands || []), cd = L.cand, top = cd ? C.find((c) => c.id === cd.id) : null; let h = '<h3>후보(도전) 모형 — 다른 대시보드 자료를 더한 그래프</h3>';
    if (cd && (cd.anchors || []).length) {
      const pass = top && /통과 —/.test(top.status), appr = top && top.approved;
      h += `<div><span class="pst ${pass || appr ? 'ok' : 'wait'}">${esc(top ? top.status : '시험 중')}</span> <b>${esc(cd.label)}</b> <span class="mut">(${esc(cd.board || (top || {}).board || '')})</span></div>`
        + `<p class="mut" style="margin:4px 0;font-size:12px">${top && top.imp != null ? `걷기 전진 ${top.n_test}일: 본 모형보다 점수 ${sg(top.imp)}% (p ${top.p}) · 최근 20일 ${sg(top.last20)}%. ` : ''}통과 기준 = 3% 이상 개선·p&lt;0.05. `
        + (appr ? '승인되어 위 본 그래프에 초록 점선으로 합쳐 그립니다.' : pass ? '<b>통과했습니다 — 승인을 기다립니다.</b> Claude 대화에 “후보 승인”이라고 말씀하시면 본 그래프에 다른 색(초록 점선)으로 합쳐 그립니다.' : '아직 통과 전이라 본 그래프에는 넣지 않고, 아래에 따로 그려 매일 나란히 채점합니다. 통과하면 승인 요청을 보냅니다.')
        + ((cd.missing || []).length ? ` · 오늘 값이 없는 자료 ${cd.missing.length}개는 평소 값으로 대신함` : '') + '</p><div class="pleg"><span><i style="border-color:var(--tx)"></i>실제</span><span><i style="border-color:var(--s3)"></i>후보 — 첫 그림</span><span><i class="b" style="background:var(--s3)"></i>후보 10~90%</span><span><i class="d" style="border-color:var(--s1)"></i>본 모형 첫 그림</span></div><div class="pc" id="p-chart2"></div>';
      el.innerHTML = h + '<div id="p-cmp"></div>';
      const cv = curvesOf(L, cd.anchors, 'var(--s3)', (a) => `후보 ${a.key === 'pre' ? '첫 그림' : '전날 그림'}(${a.label})`, { noOver: true, tag: () => '후보' });
      const base = curvesOf(L, L.anchors, 'var(--s1)', (a) => `본 모형 ${a.key === 'pre' ? '첫 그림' : '전날 그림'}(${a.label})`, { kind: 'extra', band: false, dash: true, noOver: true, tag: () => '본 모형' });
      chart($('p-chart2'), { ...L, levels: null }, cv.concat(base), '후보 모형 그래프');
      // 나란히 채점: 최근 20일 요약 + 날짜별(06:50판)
      const I = P.inst, nm = I === 'S' ? '현물' : '선물', s0 = (E.sum20 || []).filter((r) => r.inst === nm), s1 = ((E.cand_sum20 || {})[cd.id] || []).filter((r) => r.inst === nm);
      let t = `<div class="tw2"><table><thead><tr><th class="l">최근 20일 · ${nm}</th><th>본: 가운데 오차</th><th>후보</th><th>본: 범위 적중</th><th>후보</th><th>본: 점수(변동성만 대비)</th><th>후보</th></tr></thead><tbody>`;
      s0.forEach((r) => { const c = s1.find((x) => x.key === r.key) || {}; t += `<tr><td class="l">${r.board}</td><td>${r.mae}%p</td><td>${c.mae != null ? c.mae + '%p' : '—'}</td><td>${r.cover}%</td><td>${c.cover != null ? c.cover + '%' : '—'}</td><td>${sg(r.skill, 1)}%</td><td>${sg(c.skill, 1)}%</td></tr>`; });
      const d0 = (E.days || []).filter((r) => r.key === 'pre' && r[I]), d1 = (E.cand_days || []).filter((r) => r.cand === cd.id && r.key === 'pre' && r[I]);
      t += `</tbody></table></div><div class="tw2" style="max-height:180px;margin-top:6px"><table><thead><tr><th class="l">날짜 · 06:50판 첫 그림</th><th>본: 오차</th><th>후보</th><th>본: 범위 적중</th><th>후보</th><th>더 나은 쪽</th><th class="l">구분</th></tr></thead><tbody>`;
      d0.slice(-15).reverse().forEach((r) => { const c = d1.find((x) => x.date === r.date); const a = r[I], b = c ? c[I] : null; t += `<tr><td class="l">${r.date.slice(5)}</td><td>${a.mae}%p</td><td>${b ? b.mae + '%p' : '—'}</td><td>${a.cover}%</td><td>${b ? b.cover + '%' : '—'}</td><td>${b ? (b.pin < a.pin ? '후보' : b.pin > a.pin ? '본 모형' : '같음') : '—'}</td><td class="l">${r.src}</td></tr>`; });
      $('p-cmp').innerHTML = t + '</tbody></table></div>';
    } else el.innerHTML = h + '<p class="mut">그릴 후보가 아직 없습니다.</p>';
    if (C.length) {
      let t = '<details style="margin-top:6px"><summary>시험한 후보 자료 · 확률을 높이는 실험 전부</summary><div class="tw2"><table><thead><tr><th class="l">자료</th><th class="l">대시보드</th><th>값 있는 날</th><th>시험(일)</th><th>개선</th><th>p</th><th>최근 20일</th><th class="l">상태</th></tr></thead><tbody>';
      C.slice().sort((a, b) => (b.imp == null ? -99 : b.imp) - (a.imp == null ? -99 : a.imp)).forEach((c) => { t += `<tr><td class="l">${esc(c.label)}</td><td class="l">${esc(c.board)}</td><td>${c.days}</td><td>${c.n_test == null ? '—' : c.n_test}</td><td>${c.imp == null ? '—' : sg(c.imp) + '%'}</td><td>${c.p == null ? '—' : c.p}</td><td>${c.last20 == null ? '—' : sg(c.last20) + '%'}</td><td class="l">${esc(c.status)}${c.note ? ' · ' + esc(c.note) : ''}</td></tr>`; });
      (E.nohist || []).forEach((n) => { t += `<tr><td class="l">—</td><td class="l">${esc(n.board)}</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td class="l">아직 시험 못 함 · ${esc(n.note)}</td></tr>`; });
      el.insertAdjacentHTML('beforeend', t + '</tbody></table></div><p class="mut" style="font-size:12px;margin:4px 0 0">개선 = 06:50판 첫 그림(현물 정규장·선물 주간)의 점수를 본 모형보다 몇 % 낮췄는지. 「장중 판」이라고 적힌 줄은 10:00·13:00·14:50판에 그 시각까지의 값(하루 폭·실현 변동·옵션·선물 괴리·달력)을 더해 지금 그리는 그림과 견준 것(세 판 평균). 후보를 여러 개 시험하므로 하나쯤은 우연히 좋아 보일 수 있습니다 — 그래서 통과해도 자동으로 넣지 않고 승인을 받습니다. 대시보드 칸이 「실험 · …」인 줄은 2026-12-26에 미리 적어 둔 ‘확률을 높이는 실험’(띠 폭 · 장 전 그림 · 개장 뒤 방향 · 고가 저가 시간대 · 신뢰도)을 그 줄에 적힌 판의 지금 그림과 견준 것으로, 통과 기준은 같습니다(3% 이상·p&lt;0.05). 「쌓는 중」은 값이 있는 날이 70일이 되면 자동으로 정식 시험하고, 「관찰」은 적중률만 적는 줄이라 통과 판정이 없습니다. 방향을 맞히는 신호는 네 번에 세 번쯤 맞아야 3%를 넘습니다(적중률 65% ≈ 개선 1%, 75% ≈ 4%).</p></details>');
    }
  }

  function evalBox(E) {
    const el = $('p-eval'); if (!E.results) { el.innerHTML = '<p class="mut">채점 결과가 아직 없습니다.</p>'; return; }
    const nm = P.inst === 'S' ? '현물' : '선물'; let t = `<p class="mut" style="font-size:12px">${esc((E.meta || {}).rule || '')} 자료 ${((E.meta || {}).data || []).join(' ~ ')} (${(E.meta || {}).n}일), 계산 ${esc((E.meta || {}).built || '')}.</p>`;
    t += `<div class="tw2"><table><thead><tr><th class="l">최근 20일 · ${nm}</th><th>날 수</th><th>가운데 오차</th><th>범위 적중(목표 80%)</th><th>점수(변동성만 대비)</th></tr></thead><tbody>` + (E.sum20 || []).filter((r) => r.inst === nm).map((r) => `<tr><td class="l">${r.board}</td><td>${r.n}</td><td>${r.mae}%p</td><td>${r.cover}%</td><td>${sg(r.skill, 1)}%</td></tr>`).join('') + '</tbody></table></div>';
    const days = [...new Set((E.days || []).map((r) => r.date))].slice(-12).reverse(), keys = [...new Set((E.days || []).map((r) => r.key))], lab = {}; (E.days || []).forEach((r) => { lab[r.key] = r.board; });
    t += `<div class="tw2" style="margin-top:6px"><table><thead><tr><th class="l">날짜 · ${nm} (가운데 오차 %p / 범위 적중 %)</th>${keys.map((k) => `<th>${lab[k]}</th>`).join('')}<th class="l">구분</th></tr></thead><tbody>`;
    days.forEach((d) => { const rs = (E.days || []).filter((r) => r.date === d); t += `<tr><td class="l">${d.slice(5)}</td>` + keys.map((k) => { const r = rs.find((x) => x.key === k), v = r && r[P.inst]; return `<td>${v ? v.mae + ' / ' + v.cover + (r.src !== (rs[0] || {}).src ? '*' : '') : '—'}</td>`; }).join('') + `<td class="l">${(rs[0] || {}).src || ''}</td></tr>`; });
    t += `</tbody></table></div>${(E.days || []).some((r) => r.key === 'b0850') ? '<p class="mut" style="font-size:12px;margin:3px 0 0">* 08:50판은 2026-12-29부터 실제로 그립니다 — 그 전 날의 값은 그날 전까지의 자료로 다시 계산한 것입니다.</p>' : ''}<div class="tw2" style="margin-top:6px"><table><thead><tr><th class="l">걷기 전진 전체 · ${nm}</th><th class="l">구간</th><th>시험(일)</th><th>개선</th><th>p</th><th>범위 적중</th><th>가운데 오차</th><th>변동성만</th><th>방향 적중</th></tr></thead><tbody>`
      + E.results.filter((r) => r.inst === nm).map((r) => `<tr><td class="l">${r.board}</td><td class="l">${esc(r.seg_name)}</td><td>${r.n_test}</td><td>${r.imp == null ? '—' : sg(r.imp) + '%'}</td><td>${r.p == null ? '—' : r.p}</td><td>${r.cover}%</td><td>${r.mae}%p</td><td>${r.mae_base}%p</td><td>${r.dir == null ? '—' : r.dir + '% (' + r.dir_n + '일)'}</td></tr>`).join('') + '</tbody></table></div>';
    if (E.timing) t += `<p class="mut" style="font-size:12px">고가·저가 시간대: 과거 ${E.timing.n}일 가운데 가장 흔한 두 칸(장 초반·마감 무렵)에 실제 고가가 나온 날 ${E.timing.top2_hi}%, 저가 ${E.timing.top2_lo}%.</p>`;
    el.innerHTML = t;
  }

  function table(L, curves) {
    const act = actual(L), ts = []; for (let t = 480; t <= 1200; t += 30) ts.push(t); const first = curves.find((c) => c.kind === 'first'), over = curves.filter((c) => c.kind === 'over' || c.kind === 'exp');
    let h = '<table><thead><tr><th class="l">시각</th><th>실제</th><th>첫 그림 10%</th><th>중간</th><th>90%</th><th class="l">그 시각의 최근 판</th><th>10%</th><th>중간</th><th>90%</th></tr></thead><tbody>';
    const f3 = (q) => (q ? `<td>${sg(q.q10)}</td><td>${sg(q.q50)}</td><td>${sg(q.q90)}</td>` : '<td>—</td><td>—</td><td>—</td>');
    ts.forEach((t) => { let av = null; act.forEach((s) => { const i = s.t.indexOf(t); if (i >= 0 && s.v[i] != null) av = s.v[i]; }); const q0 = first ? at(first.segs, t) : null; let q1 = null, n1 = '';
      over.forEach((c) => { const q = at(c.segs, t); if (q) { q1 = q; n1 = c.name; } }); if (av == null && !q0 && !q1) return;
      h += `<tr><td class="l">${hm(t)}</td><td>${sg(av)}</td>${f3(q0)}<td class="l">${q1 ? esc(n1) : '—'}</td>${f3(q1)}</tr>`; });
    $('p-table').innerHTML = h + '</tbody></table>';
  }

  async function pick(d) {
    P.date = d;
    try { P.L = d === P.today && P.T ? P.T : (P.logs[d] || (P.logs[d] = await J('data/path_log/' + d + '.json'))); } catch (e) { P.L = null; $('p-chart').innerHTML = '<p class="mut">이 날의 그래프 기록이 없습니다.</p>'; $('p-sub').textContent = d; return; }
    if (d === P.today && P.T && !P.T.actual) { try { const lg = P.logs[d] || (P.logs[d] = await J('data/path_log/' + d + '.json')); if (lg.actual) P.L = { ...P.T, actual: lg.actual, hl: lg.hl }; } catch (e) { /* 오늘 실제는 장 마감 뒤에 붙는다 */ } }
    draw();
  }
  async function load(first) {
    try { P.T = await J('data/path.json'); P.today = P.T.for_date; } catch (e) { P.T = null; }
    try { P.E = await J('data/path_eval.json'); } catch (e) { P.E = P.E || {}; }
    try { P.H = await J('data/ten.json'); } catch (e) { P.H = P.H || null; }
    const ds = [...new Set([...(P.E.days || []).map((r) => r.date), ...(P.today ? [P.today] : []), ...(P.T && P.T.prev_day ? [P.T.prev_day] : [])])].sort().reverse(), sel = $('p-date');
    if (!ds.length) { $('p-sub').textContent = '예측 그래프 자료가 아직 없습니다(평일 16:35 학습 뒤 생깁니다).'; return; }
    const cur = first ? ds[0] : (P.date || ds[0]); sel.innerHTML = ds.map((d) => `<option value="${d}"${d === cur ? ' selected' : ''}>${d}${d === P.today ? ' (최근)' : ''}</option>`).join('');
    if (first || cur === P.today) await pick(cur);
  }
  $('p-inst').querySelectorAll('button').forEach((b) => b.addEventListener('click', () => { P.inst = b.dataset.v; $('p-inst').querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b ? 'true' : 'false')); draw(); }));
  $('p-date').addEventListener('change', (e) => pick(e.target.value)); $('p-mid').addEventListener('change', (e) => { P.mid = e.target.checked; draw(); });
  let lt = 0; window.addEventListener('rtmsg', (e) => { const m = e.detail; if (!m || !m.path) return; P.live = m.path; if (P.date === P.today && Date.now() - lt > 5000 && !box.querySelector('.ptip:not([hidden]),.tn-q:not([hidden])')) { lt = Date.now(); draw(); } });
  // 신호를 거두는 조건의 진행: 모의투자 연구소가 이미 내보내는 실시간 채널(paper)을 듣기만 한다 — 거래일 09:58~15:50, 화면이 보일 때만. 그 밖의 시각에는 처음 한 번 마지막 글을 읽는다(새 수집·조회 없음)
  const RLY = 'kospi-rt-relay.june1579.workers.dev'; let pw = null, tl = 0;
  const got = (m) => { if (!m || m.type !== 'a10' || (P.a10 && m.ts <= P.a10.ts)) return; P.a10 = m; if (P.L && Date.now() - tl > 4000 && !box.querySelector('.tn-q:not([hidden])')) { tl = Date.now(); ten(P.L); } };
  const tenOn = () => { const k = new Date(Date.now() + 324e5), m = k.getUTCHours() * 60 + k.getUTCMinutes(), w = k.getUTCDay(); return !document.hidden && w > 0 && w < 6 && m >= 598 && m < 950; };
  function listen() {
    if (!tenOn()) { if (pw) { try { pw.close(); } catch (e) { /* 이미 닫힘 */ } } return; } if (pw) return;
    let w; try { w = new WebSocket('wss://' + RLY + '/sub?ch=paper'); } catch (e) { return; } pw = w;
    w.onmessage = (e) => { if (e.data === 'pong') return; try { got(JSON.parse(e.data)); } catch (x) { /* 다른 글 */ } }; w.onclose = () => { if (pw === w) pw = null; }; w.onerror = () => { try { w.close(); } catch (e) { /* 이미 닫힘 */ } };
  }
  // 10:00 에 막 만든 예측은 웹판 배포(10분쯤)보다 먼저 중계소의 따로 둔 채널(reach10)에 온다 — 오늘 것이 화면에 아직 없을 때만 읽어 본다(처음 3분은 5초, 10:40 까지 30초, 그 뒤 2분마다)
  let te = 0; const early = async () => {
    const L = P.L, k = new Date(Date.now() + 324e5), d = k.toISOString().slice(0, 10), m = k.getUTCHours() * 60 + k.getUTCMinutes(), w = k.getUTCDay();
    if (document.hidden || !L || L.ten || L.for_date !== d || w === 0 || w === 6 || m < 600 || m >= 945 || (P.t10 && P.t10.d === d) || Date.now() - te < (m < 603 ? 4500 : m < 640 ? 29000 : 119000)) return;
    te = Date.now(); try { const j = await (await fetch('https://' + RLY + '/last?ch=reach10', { cache: 'no-store' })).json(), q = j && j.ten; if (q && q.d === d && q.T) { P.t10 = q.T; if (P.L === L) ten(L); } } catch (e) { /* 배포되면 보임 */ }
  };
  setInterval(early, 5000); setTimeout(early, 1500);
  fetch('https://' + RLY + '/last?ch=paper', { cache: 'no-store' }).then((r) => r.json()).then((j) => got(j && j.a10)).catch(() => {}); listen(); setInterval(listen, 15000); document.addEventListener('visibilitychange', listen);
  let rz; window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(draw, 200); });
  load(true); setInterval(() => { if (!document.hidden) load(false); }, 120000);
})();
