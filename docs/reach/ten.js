// 장중 도달 확률 — 「10:00 이후 예측」 칸 · 2026-12-28 사용자 요청("선물 10:00 기법을 추가로 이용한 10:00 이후 예측 칸 추가" · 합치지 않고 나란히 · 예측 고정, 진행만 실시간 · 예측 그래프 바로 아래)
// 그리는 일만 한다: TenBox.render(칸, 자료). 웹판(path.js)과 claude.ai 판이 같은 코드를 쓴다 — 자료는 reach/ten.py 가 만든 것(path.json·path_log 의 ten, ten.json).
// claude.ai 판에는 이 파일을 files/ten.js 로, 위 CSS 글을 페이지의 <style> 에 똑같이 넣는다 — 여기를 고치면 두 곳을 같이 고친다.
// 2027-01-02 U-1230-2: T.hold = [정규장 개장, 파생 개장] 이면 개장이 늦은 날 — 안내 한 줄, 맞음·틀림 대신 '보류', 성적 셈은 reach/ten.py 가 이미 뺌(rows 의 hold).
// 자료 꼴: T = 하루치(ten) · H = 날짜별 기록(ten.json) · inst = S·F · act = {t:[분], v:[10:00 값 대비 %]} · live = 연구소 실시간 글(a10) · want = 고른 날 · noLive = 실시간을 못 받는 화면
window.TenBox = (() => {
  const CSS = `
.tn{border-top:1px solid var(--tn-bd);margin-top:14px;padding-top:12px;color:var(--tn-tx);font-variant-numeric:tabular-nums}
.tn-h{display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline}.tn-h b{font-size:15px}.tn-s{color:var(--tn-tx2);font-size:12px}.tn-w{font-size:13px;margin:6px 0 0}
.tn-g{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:8px}@media(max-width:719px){.tn-g{grid-template-columns:minmax(0,1fr)}}
.tn-c{border:1px solid var(--tn-bd);border-radius:10px;padding:10px 12px;min-width:0}.tn-t{display:flex;align-items:center;gap:7px;font-weight:700;font-size:14px}.tn-t i{width:12px;height:12px;border-radius:3px;flex:none}
.tn-p{display:flex;justify-content:space-between;gap:10px;margin-top:8px;font-size:13px}.tn-p b{font-size:20px;font-weight:700;margin-left:4px}.tn-b{display:flex;gap:2px;height:8px;margin:4px 0 0}.tn-b span{border-radius:4px;min-width:2px}
.tn-l{display:grid;grid-template-columns:auto minmax(0,1fr);gap:2px 10px;font-size:13px;margin:8px 0 0}.tn-l dt{color:var(--tn-tx2)}.tn-l dd{margin:0}.tn-m{color:var(--tn-tx2);font-size:12px;line-height:1.5;margin:8px 0 0}
.tn-k{position:relative;margin-top:6px}.tn-k svg{display:block;width:100%;height:auto;touch-action:pan-y}.tn-k text{font-size:11px;fill:var(--tn-tx2)}.tn-k text.v{fill:var(--tn-tx);stroke:var(--tn-bg);stroke-width:3px;paint-order:stroke}
.tn-q{position:absolute;top:4px;pointer-events:none;background:var(--tn-bg);border:1px solid var(--tn-bd);border-radius:8px;padding:5px 8px;font-size:12px;line-height:1.45;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,.15);z-index:3}
.tn-x{border:1px solid var(--tn-bd);border-radius:10px;padding:10px 12px;margin-top:12px;font-size:13px}.tn-x>div{display:grid;grid-template-columns:minmax(120px,auto) minmax(0,1fr);gap:2px 12px;margin-top:6px}.tn-x>div>b{font-weight:600}
.tn-e{height:5px;border-radius:3px;background:var(--tn-grid);grid-column:2;max-width:320px;overflow:hidden}.tn-e span{display:block;height:100%;background:var(--tn-g);border-radius:3px}
.tn-r{overflow:auto;max-height:262px;margin-top:6px}.tn-r table{border-collapse:collapse;width:100%;font-size:12px;min-width:720px}.tn-r th,.tn-r td{padding:4px 7px;border-bottom:1px solid var(--tn-bd);text-align:right;white-space:nowrap}
.tn-r th{color:var(--tn-tx2);font-weight:600;position:sticky;top:0;background:var(--tn-bg)}.tn-r .tn-lt{text-align:left}.tn-ok{color:var(--tn-ok);font-weight:700}.tn-no{color:var(--tn-bad);font-weight:700}`;
  const NS = 'http://www.w3.org/2000/svg', put = (e, a, kids) => { Object.keys(a || {}).forEach((k) => { if (a[k] === null || a[k] === undefined) return; if (k === 'style') e.style.cssText = a[k]; else e.setAttribute(k, a[k]); }); (kids || []).forEach((x) => { if (x !== null && x !== undefined && x !== '') e.append(x); }); return e; };
  const h = (t, a, ...k) => put(document.createElement(t), a, k), s = (t, a, ...k) => put(document.createElementNS(NS, t), a, k);
  const sg = (v, d = 2) => (v === null || v === undefined || isNaN(v) ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(+v).toFixed(d)), pc = (v) => (v === null || v === undefined ? '—' : (+v).toFixed(1) + '%');
  const hm = (m) => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'), md = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`, ct = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(Math.round(v)).toLocaleString('ko-KR');
  const mins = (t) => +t.slice(0, 2) * 60 + +t.slice(-2), END = { S: 930, F: 945 }, NM = { S: '현물', F: '선물' }, last = (a) => (a && a.length ? a[a.length - 1] : null);
  const kst = () => { const k = new Date(Date.now() + 324e5); return { d: k.toISOString().slice(0, 10), m: k.getUTCHours() * 60 + k.getUTCMinutes() }; };

  // 10:00 → 종가 그래프 하나: 예상 선과 10~90% 띠, 실제 선, (신호 쪽만) 거둔 때
  function chart(box, o, q, act, rng, col, marks, label) {
    const W = Math.max(280, Math.min(620, box.clientWidth || 460)), H = 190, m = { l: 46, r: 52, t: 12, b: 22 }, T0 = 600, T1 = END[o.inst], x = (t) => m.l + (t - T0) / (T1 - T0) * (W - m.l - m.r), y = (v) => m.t + (rng[1] - v) / (rng[1] - rng[0]) * (H - m.t - m.b);
    const g = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': label }), sp = rng[1] - rng[0], st = [0.5, 1, 2, 2.5, 5, 10].find((k) => sp / k <= 6) || 10, f1 = (v) => (Number.isInteger(st) ? sg(v, 0) : sg(v, 1)) + '%';
    for (let v = Math.ceil(rng[0] / st) * st; v <= rng[1] + 1e-9; v += st) { const z = Math.abs(v) < 1e-9; g.append(s('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: z ? 'var(--tn-tx2)' : 'var(--tn-grid)', 'stroke-width': 1, opacity: z ? 0.7 : 1 }), s('text', { x: m.l - 5, y: y(v) + 4, 'text-anchor': 'end' }, z ? '10:00' : f1(v))); if (o.p0) g.append(s('text', { x: W - m.r + 5, y: y(v) + 4 }, (o.p0 * (1 + v / 100)).toFixed(1))); }
    for (let t = 600; t <= 900; t += x(660) - x(600) < 46 ? 120 : 60) g.append(s('text', { x: x(t), y: H - 6, 'text-anchor': t === 600 ? 'start' : 'middle' }, hm(t)));
    const path = (P) => { let d = '', on = false; P.forEach(([t, v]) => { if (v === null || v === undefined || isNaN(v)) { on = false; return; } d += (on ? 'L' : 'M') + x(t).toFixed(1) + ' ' + y(v).toFixed(1); on = true; }); return d; };
    const ts = q ? q.q50.map((_, i) => o.t0 + 5 * i) : [], ln = (a) => [[600, 0]].concat(ts.map((t, i) => [t, a[i]]));
    if (q) g.append(s('path', { d: path(ln(q.q90)) + path(ln(q.q10).reverse()).replace('M', 'L') + 'Z', fill: col, opacity: 0.16 }), s('path', { d: path(ln(q.q50)), fill: 'none', stroke: col, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    (marks || []).forEach((k, i) => { const X = x(mins(k[0])), r = X > W - m.r - 80; g.append(s('line', { x1: X, x2: X, y1: m.t, y2: H - m.b, stroke: 'var(--tn-tx2)', 'stroke-width': 1, 'stroke-dasharray': '3 3' }), s('text', { class: 'v', x: X + (r ? -4 : 4), y: m.t + 9 + 13 * i, 'text-anchor': r ? 'end' : 'start' }, `${k[1]} ${k[0]}`)); });
    const A = act ? act.t.map((t, i) => [t, act.v[i]]).filter((p) => p[0] >= 600 && p[0] <= T1 && p[1] !== null && p[1] !== undefined && !isNaN(p[1])) : [], e = last(A);
    if (A.length) g.append(s('path', { d: path((A[0][0] > 600 ? [[600, 0]] : []).concat(A)), fill: 'none', stroke: 'var(--tn-tx)', 'stroke-width': 2.4, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }), s('circle', { cx: x(e[0]), cy: y(e[1]), r: 3.5, fill: 'var(--tn-tx)', stroke: 'var(--tn-bg)', 'stroke-width': 2 }));
    const tg = []; if (q) tg.push([x(last(ts)) - 6, y(last(q.q50)), `예상 ${sg(last(q.q50))}%`]); if (e) tg.push([Math.max(m.l + 78, x(e[0]) - 6), y(e[1]), `실제 ${sg(e[1])}%`]);
    if (tg.length === 2 && Math.abs(tg[0][0] - tg[1][0]) < 84 && Math.abs(tg[0][1] - tg[1][1]) < 15) { const up = tg[0][1] <= tg[1][1] ? 0 : 1; tg[up][1] -= 4; tg[1 - up][1] += 21; }
    tg.forEach((k) => g.append(s('text', { class: 'v', x: k[0], y: Math.max(m.t + 9, Math.min(H - m.b - 4, k[1] - 6)), 'text-anchor': 'end' }, k[2])));
    const xh = s('line', { y1: m.t, y2: H - m.b, stroke: 'var(--tn-tx2)', 'stroke-width': 1, opacity: 0 }), hit = s('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' }), tip = h('div', { class: 'tn-q' }); tip.hidden = true; g.append(xh, hit); box.replaceChildren(g, tip);
    const mv = (ev) => { const r = g.getBoundingClientRect(), t = Math.max(600, Math.min(T1, Math.round((T0 + ((ev.clientX - r.left) * (W / r.width) - m.l) / (W - m.l - m.r) * (T1 - T0)) / 5) * 5)), i = ts.indexOf(t), L = [hm(t)]; let b = null;
      A.forEach((p) => { if (Math.abs(p[0] - t) <= 3 && (!b || Math.abs(p[0] - t) < Math.abs(b[0] - t))) b = p; }); if (b) L.push(`실제 ${sg(b[1])}%${o.p0 ? ' · ' + (o.p0 * (1 + b[1] / 100)).toFixed(2) : ''}`); if (i >= 0) L.push(`예상 ${sg(q.q50[i])}% (${sg(q.q10[i])} ~ ${sg(q.q90[i])})`);
      if (L.length < 2) { tip.hidden = true; xh.setAttribute('opacity', 0); return; } xh.setAttribute('x1', x(t)); xh.setAttribute('x2', x(t)); xh.setAttribute('opacity', 0.6); tip.hidden = false; tip.replaceChildren(...L.map((z) => h('div', null, z)));
      const X = x(t) / W * r.width; tip.style.left = Math.max(0, Math.min(r.width - tip.offsetWidth, X + (X > r.width * 0.55 ? -tip.offsetWidth - 10 : 10))) + 'px'; };
    hit.addEventListener('pointermove', mv); hit.addEventListener('pointerdown', mv); hit.addEventListener('pointerleave', () => { tip.hidden = true; xh.setAttribute('opacity', 0); });
  }

  function prob(up, col) {                                 // 오름·내림 확률 막대
    const a = +up, b = 100 - a; return [h('div', { class: 'tn-p' }, h('span', null, '오름', h('b', null, pc(a))), h('span', null, '내림', h('b', null, pc(b)))), h('div', { class: 'tn-b', role: 'img', 'aria-label': `오름 ${pc(a)}, 내림 ${pc(b)}` }, h('span', { style: `width:${a}%;background:${col}` }), h('span', { style: `width:${b}%;background:var(--tn-grid)` }))];
  }

  // 신호를 거두는 조건 한 줄: 연구소 실시간 글(그날)이나 정식 기록(지난 날)만 옮겨 적는다
  function outs(o) {
    const { T, live, row, size } = o, L = live && live.date === T.d && live.side ? live : null, up = T.sig.side > 0, R = [], w = up ? '고점' : '저점', far = up ? '내려온' : '올라온', fx = (v) => (+v).toFixed(2);
    const E = L && L.sel && L.sel.t && L.sel.t.fut && L.sel.t.fut[0], near = (L && L.near) || {}, X = (k, z) => { const q = E && E.x && E.x[k + z]; return q ? { at: E.e[q[0]][0], rt: q[1], rv: q[2] } : null; }, done = L && L.ph === 'end';
    const pu = X('p', size.pull), ba = X('b', size.back), ex = !L && row && row.ex;
    if (L || ex) {
      const a = L ? pu : ex.pull && { at: ex.pull[0], rv: ex.pull[2], rt: ex.pull[1] }, b = L ? ba : ex.back && { at: ex.back[0], rv: ex.back[2], rt: ex.back[1] }, t2 = (t) => (typeof t === 'number' ? hm(Math.floor(t / 60)) : t || '');
      const np = near.pull, nb = near.back, lim = (r) => r * (1 - (up ? 1 : -1) * size.pull / 100), lb = (r) => r - (up ? 1 : -1) * size.back;
      R.push([`${size.pull}% 꺾임`, a ? `${a.at}에 거둠 — ${w} ${fx(a.rv)}에서 ${size.pull}% ${far} 것을 확인` : L && np && !done ? `아직 — ${np[2] > 0 ? `${w} ${fx(np[1])}(${np[0]})에서 ${fx(np[2])}% ${far} 상태` : `지금이 ${w}(${fx(np[1])})`}, ${fx(lim(np[1]))} ${up ? '아래로 내려가면' : '위로 올라가면'} 거둠` : '종가까지 걸리지 않음', a ? 1 : L && np && !done ? Math.max(0, Math.min(1, np[2] / size.pull)) : null, a && a.at, '꺾임']);
      R.push([`외국인 ${size.back}계약 반대`, b ? `${b.at}에 거둠 — ${up ? '가장 많이 샀을' : '가장 많이 팔았을'} 때 ${ct(b.rv)}계약에서 ${size.back}계약 넘게 ${up ? '줄어듦' : '되삼'}` : L && nb && !done ? `아직 — ${nb[2] > 0 ? `${up ? '가장 많이 샀을' : '가장 많이 팔았을'} 때 ${ct(nb[1])}계약(${nb[0]})에서 ${Math.round(nb[2]).toLocaleString('ko-KR')}계약 ${up ? '줄어든' : '되산'} 상태` : `지금이 가장 많이 ${up ? '산' : '판'} 때(${ct(nb[1])}계약)`}, ${ct(lb(nb[1]))}계약이 되면 거둠` : '종가까지 걸리지 않음', b ? 1 : L && nb && !done ? Math.max(0, Math.min(1, nb[2] / size.back)) : null, b && b.at, '외국인 반대']);
    }
    return R;
  }

  function render(el, D) {
    if (!D.noCss && !document.getElementById('tn-css')) document.head.append(h('style', { id: 'tn-css' }, CSS));      // claude.ai 판은 칸 밖에 쓰지 않는 규칙이라 같은 글을 페이지에 넣어 둔다(noCss)
    const { T, H, inst, act, live, want } = D, I = inst, root = h('div', { class: 'tn' }), head = h('div', { class: 'tn-h' }, h('b', null, '10:00 이후 예측')); root.append(head);
    const rows = (H && H.rows) || [], size = (H && H.size) || { pull: 1.5, back: 700 };
    if (!T) { head.append(h('span', { class: 'tn-s' }, want && want < kst().d ? `${md(want)}은 신호 자료가 없던 때라 만들지 않았습니다(외국인 선물의 10:00 기록은 ${rows.length ? md(rows[0].d) : '11/27'}부터 있습니다).` : `${want ? md(want) + ' ' : '거래일 '}10:00에 나옵니다.`)); el.replaceChildren(root); return; }
    const O = T[I], row = rows.find((r) => r.d === T.d), sig = T.sig || {}, S = sig.side || 0, end = I === 'S' ? '15:30' : '15:45', now = kst(), late = want === now.d && now.m >= 600, y = row && row[I] ? row[I].y : null;
    let A = act && act.t.length ? act : null; if (A && y !== null) { const i = A.t.lastIndexOf(END[I]); if (i >= 0) { A = { t: A.t, v: A.v.slice() }; A.v[i] = y; } }      // 끝점은 공식 종가(선물은 15:45 동시호가 값)
    head.append(h('span', { class: 'tn-s' }, `${md(T.d)} · ${NM[I]} · 10:00 값${O && O.p0 ? ' ' + O.p0.toFixed(2) : ''}에서 종가(${end})까지 · 서로 섞지 않은 두 예측 · ${T.src === '기록' ? '10:00에 내고 고정' : '뒤에 계산해 붙임(그날 전까지의 값만 씀)'}`));
    if (want && want !== T.d) root.append(h('p', { class: 'tn-w' }, `${late ? (D.noLive && now.m < 612 ? `${md(want)} 예측은 이 화면을 다음에 갱신할 때(10:03쯤) 들어옵니다.` : now.m < 605 ? `${md(want)} 예측을 계산하고 있습니다(보통 1분 안).` : `${md(want)} 예측이 아직 들어오지 않았습니다.`) : `${md(want)} 예측은 그날 10:00에 나옵니다.`} 아래는 지난 거래일(${md(T.d)})입니다.`));
    if (T.hold) root.append(h('p', { class: 'tn-w' }, `⚠ ${T.d === now.d ? '오늘' : '이날'} 개장 ${T.hold[0]} — 신호는 ${T.hold[1]}~10:00 ${600 - mins(T.hold[1])}분치(평소 75분)라 뜻이 다릅니다. 보류로 적고 성적에 넣지 않습니다.`));
    if (!O) { root.append(h('p', { class: 'tn-m' }, `이날 ${NM[I]}은(는) 10:00 값이 없어 그리지 못했습니다.`)); el.replaceChildren(root); return; }
    const o = { inst: I, p0: O.p0, t0: mins(O.t0 || '1005') }, M = O.m, G = O.g, gq = G && G.q50 ? G : null, X = outs({ T, live, row, size }), marks = X.filter((k) => k[3]).map((k) => [k[3], k[4]]).sort((a, b) => (a[0] < b[0] ? -1 : 1));
    let lo = 0, hi = 0; const see = (v) => { if (v !== null && v !== undefined && !isNaN(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }; [M, gq].forEach((q) => { if (q) { q.q10.forEach(see); q.q90.forEach(see); } }); if (A) A.v.forEach((v, i) => { if (A.t[i] >= 600) see(v); }); const pad = Math.max(0.25, (hi - lo) * 0.07), rng = [lo - pad, hi + pad];
    const px = (v) => (O.p0 ? (O.p0 * (1 + v / 100)).toFixed(1) + ' ' : ''), dl = (...k) => h('dl', { class: 'tn-l' }, ...k.flatMap(([a, b]) => [h('dt', null, a), h('dd', null, ...(Array.isArray(b) ? b : [b]))])), mk = (ok, hd) => (hd ? h('span', { class: 'tn-s' }, '보류') : h('span', { class: ok ? 'tn-ok' : 'tn-no' }, ok ? '맞음' : '틀림'));
    const lines = (q) => [['예상 종가', `${px(last(q.q50))}(${sg(last(q.q50))}%)`], ['80% 범위', `${px(last(q.q10))}~ ${px(last(q.q90))}(${sg(last(q.q10))} ~ ${sg(last(q.q90))}%)`]], kL = h('div', { class: 'tn-k' }), kR = h('div', { class: 'tn-k' });
    const res = (q, extra) => (y === null ? [] : [['실제 종가', [`${px(y)}(${sg(y)}%)`, ...(q ? [` · 예상과 ${sg(y - last(q.q50))}%p`] : []), ...(extra || [])]]]);
    const left = h('section', { class: 'tn-c' }, h('div', { class: 'tn-t' }, h('i', { style: 'background:var(--tn-m)' }), '10:00판 예측'));
    if (M) left.append(...prob(M.up, 'var(--tn-m)'), kL, dl(...lines(M), ...res(M, [last(M.q10) <= y && y <= last(M.q90) ? ' · 범위 안' : ' · 범위 밖'])), h('p', { class: 'tn-m' }, M.use === '방향+폭' || !M.use ? '그 시각까지의 값으로 다시 계산한 예측입니다.' : '방향 자료가 시험을 통과하지 못한 판이라 가운데 선이 거의 평평합니다. 방향보다 범위를 보시면 됩니다.'));
    else left.append(h('p', { class: 'tn-m' }, '이날은 10:00판이 없습니다(시세를 받지 못한 날).'));
    const right = h('section', { class: 'tn-c' }, h('div', { class: 'tn-t' }, h('i', { style: 'background:var(--tn-g)' }), '선물 10:00 신호', S ? h('span', { class: 'tn-s' }, `${S > 0 ? '▲ 오름' : '▼ 내림'} 쪽 · 외국인 선물 ${ct(sig.v0)}계약`) : ''));
    if (S && G) {
      right.append(...(G.up !== undefined ? prob(G.up, 'var(--tn-g)') : []), ...(gq ? [kR, dl(...lines(gq), ...res(gq, [' · ', mk(y * S > 0, T.hold)]))] : [dl(...res(null, [' · ', mk(y * S > 0, T.hold)]))]),
        h('p', { class: 'tn-m' }, `10시까지 외국인이 코스피200 선물을 ${S > 0 ? '순매수' : '순매도'}했습니다${sig.bq ? `(매수 ${sig.bq.toLocaleString('ko-KR')} · 매도 ${sig.sq.toLocaleString('ko-KR')})` : ''}${sig.sub ? ' — 5초 기록이 끊겨 1분 기록으로 대신' : ''}. ${G.up === undefined ? `같은 신호는 그 전 ${G.n}일 중 ${G.h}일 맞았습니다. 지난 신호가 10일이 안 되어 확률은 적지 않습니다.` : `같은 신호는 그 전 ${G.n}일 중 ${G.h}일, 최근 ${G.r[1]}일 중 ${G.r[0]}일 맞았습니다. 날이 적어 실제 실력은 ${G.ci[0]}~${G.ci[1]}% 사이 어디쯤이라고만 말할 수 있습니다.`}`));
    } else right.append(h('p', { class: 'tn-m' }, S ? '이날보다 앞선 신호 날이 없어 비율과 경로가 없습니다.' : `이날은 신호가 없습니다 — ${sig.why || '외국인 선물 누적이 0'}.`));
    root.append(h('div', { class: 'tn-g' }, left, right));
    const xb = h('div', { class: 'tn-x' }, h('b', null, '신호를 거두는 조건'), h('span', { class: 'tn-s' }, ' 코스피200 선물 기준 · 모의투자 연구소가 따로따로 기록하는 두 방법입니다'));
    if (S) { if (X.length) X.forEach((k) => xb.append(h('div', null, h('b', null, k[0]), h('span', null, k[1]), k[2] !== null ? h('div', { class: 'tn-e' }, h('span', { style: `width:${Math.round(100 * k[2])}%` })) : ''))); else xb.append(h('p', { class: 'tn-m' }, D.noLive ? '장중 진행은 웹판에서 실시간으로 보입니다. 이 화면에는 저녁 갱신 때 결과가 적힙니다.' : T.d === now.d && now.m < 603 ? '10:01부터 여기에 실시간으로 보입니다.' : '연구소의 실시간 값을 받지 못했습니다. 저녁에 정식 기록으로 채워집니다.')); root.append(xb); }
    const Z = H && H.sum && H.sum[I];
    if (Z) {
      const f = (a) => `${a[1]}일 중 ${a[0]}일`; root.append(h('div', { style: 'margin-top:12px;font-size:13px' }, h('b', null, '날짜별 맞음·틀림 '), h('span', { class: 'tn-s' }, `${NM[I]} 10:00 → 종가`)),
        h('p', { class: 'tn-m', style: 'margin:4px 0 0' }, `신호가 맞은 날: 전체 ${f(Z.all)}(${Math.round(100 * Z.all[0] / Z.all[1])}%) · 최근 ${f(Z.last)} · 규칙을 정한 뒤 새 날(${md(H.fwd)}부터) ${f(Z.fwd)}.${Z.both ? ` 예상 종가와 실제의 평균 차이(같은 ${Z.both}일): 10:00판 ${Z.mm}%p, 신호 ${Z.gm}%p. 80% 범위에 들어온 날: 10:00판 ${Z.mi}일, 신호 ${Z.gi}일.` : ''}${rows.some((r) => r.hold) ? ` 늦게 연 날 ${rows.filter((r) => r.hold).length}일은 보류로 두고 셈에서 뺐습니다.` : ''}`));
      const th = ['날짜', '외국인 선물', '신호', '실제', '결과', '신호 예상(차이)', '10:00판 예상(차이)', '10:00판 범위', '신호 거둔 때', '구분'], tb = h('tbody', null, ...rows.filter((r) => r[I]).slice().reverse().map((r) => { const c = r[I], e = r.ex, dif = (v) => (v === undefined ? '—' : `${sg(v)}% (${sg(c.y - v)}%p)`);
        return h('tr', null, h('td', { class: 'tn-lt' }, md(r.d)), h('td', null, r.side ? ct(r.v0) : '—'), h('td', null, r.side ? (r.side > 0 ? '▲ 오름' : '▼ 내림') : '없음'), h('td', null, sg(c.y) + '%'), h('td', null, c.ok === undefined ? '—' : mk(c.ok, r.hold)), h('td', null, dif(c.ge)), h('td', null, dif(c.me)), h('td', null, c.mi === undefined ? '—' : c.mi ? '안' : '밖'),
          h('td', null, !r.side ? '—' : !e ? '저녁에 적힘' : [e.pull && `꺾임 ${e.pull[0]}`, e.back && `외국인 ${e.back[0]}`].filter(Boolean).join(' · ') || '종가까지'), h('td', { class: 'tn-lt' }, (r.src === '기록' ? '기록' : r.d >= H.fwd ? '새 날(재계산)' : '이미 본 날') + (r.hold ? ' · 늦은 개장' : ''))); }));
      root.append(h('div', { class: 'tn-r' }, h('table', null, h('thead', null, h('tr', null, ...th.map((t, i) => h('th', i === 0 || i === 9 ? { class: 'tn-lt' } : null, t)))), tb)));
    }
    const od = el.querySelector('.tn-r'), pos = od ? [od.scrollTop, od.scrollLeft] : null;
    root.append(h('p', { class: 'tn-m' }, `신호 = 모의투자 연구소 「10시 이후 선물」의 규칙(10:00 직전 외국인의 코스피200 선물 누적이 순매수면 오름, 순매도면 내림). 신호 쪽 확률은 그 전날까지 맞은 비율 그대로이고, 경로와 범위는 지난 신호 날들이 실제로 움직인 모양입니다. ${H ? md(H.fwd) : '12/28'} 앞의 날들은 이 규칙을 찾을 때 이미 본 날이라 성적이 좋게 나옵니다. 두 예측은 10:00에 한 번 내고 바꾸지 않으며, 위 본 그래프에는 넣지 않습니다. 투자 권유 아님.`));
    el.replaceChildren(root); const nw = pos && el.querySelector('.tn-r'); if (nw) { nw.scrollTop = pos[0]; nw.scrollLeft = pos[1]; }      // 실시간으로 다시 그려도 표를 보던 자리는 그대로
    if (M) chart(kL, o, M, A, rng, 'var(--tn-m)', null, `10:00판 예측과 실제(${NM[I]})`); if (gq) chart(kR, o, gq, A, rng, 'var(--tn-g)', marks, `선물 10:00 신호의 예측과 실제(${NM[I]})`);
  }
  return { render };
})();
