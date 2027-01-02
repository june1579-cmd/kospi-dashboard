// 2026-11-26 (U-1126-4): 대시보드 본체 코드 — 전에는 files/index.html 안의 인라인 스크립트였음.
// 페이지 문서 크기 한도(256KB) 때문에 따로 둠. 고칠 때는 아티팩트 files/dash.js 와 웹판 docs/dash.js 를 같은 내용으로 고친다.

(function(){
  const KF_ = d3.utcFormat('%Y-%m-%d'), KFM = new WeakMap(), KEYF = d => { let k = KFM.get(d); if (k === undefined) { k = KF_(d); KFM.set(d, k); } return k; };   // 날짜 → 글자도 한 번만(11/16)
  const P_ = d3.utcParse('%Y-%m-%d'), PMEMO = new Map(), P = v => { let d = PMEMO.get(v); if (d === undefined) { d = P_(v); PMEMO.set(v, d); } return d; };   // 같은 날짜 글자를 매번 다시 읽지 않는다(그래프 다시 그리기 빠르게, 11/16)
  const md = s => { const d = P(s); return d ? (d.getUTCMonth()+1) + '/' + d.getUTCDate() : s; };
  const ymd = s => String(s).slice(0, 4) + '-' + md(s);                                   // 툴팁 날짜(연도 포함)
  const yd = s => String(s).slice(2, 4) + '.' + (+String(s).slice(5, 7)) + '.' + (+String(s).slice(8, 10));   // 두 해에 걸친 x축 날짜
  const mlab = d => (d.getUTCMonth() === 0 ? (d.getUTCFullYear() % 100) + '년 ' : '') + (d.getUTCMonth() + 1) + '월';
  const num = v => (v === '' || v == null || isNaN(+v)) ? null : +v;
  const f0 = d3.format(',.0f'), f1 = d3.format(',.1f'), f2 = d3.format(',.2f');
  const FMT = {'0': f0, '1': f1, '2': f2};
  const BAD = ['error','connect','declined','missing'];
  const C = () => dash.colors;
  const CRIT = 'var(--cds-chart-status-critical)', MUTED = 'var(--cds-chart-muted)';
  const REB = '#0ea5c6', RES = '#c026d3';   // 재진입 조합: 재매수(청록)·반등 실패 매도(자주)
  const B3C = ['#eab308', '#b39ddb', '#78350f'];   // 2015~2024 최적화 매수 1·2·3위(금·연한 보라·갈색)
  // KOSPI closes taken from news (not yet replaced by the KRX file)
  const repDates = () => { const d = dash.data('market'); return new Set(d.status === 'ok' ? d.data.filter(r => /보도치/.test(r.basis || '')).map(r => r.date) : []); };
  const REP_TXT = '코스피 종가 보도치(KRX 파일 받으면 교체 예정)';

  dash.calc('credit_ratio', {
    inputs: ['credit'],
    title: '신용/예탁금 비율',
    description: '같은 날 신용융자 잔고와 투자자예탁금이 모두 있는 날의 신용÷예탁금(%).',
    fn: (credit) => credit
      .filter(r => r.credit_jo !== '' && r.deposit_jo !== '' && r.credit_jo != null && r.deposit_jo != null)
      .map(r => ({date: r.date, ratio: Math.round(Number(r.credit_jo) / Number(r.deposit_jo) * 1000) / 10, credit_jo: Number(r.credit_jo), deposit_jo: Number(r.deposit_jo)}))
  });
  dash.calc('lev_share', {
    inputs: ['leverage'],
    title: '레버리지 ETF/본주 비율',
    description: '6/16~7/16 개인의 레버리지 ETF 4종 순매수 ÷ 삼성전자·SK하이닉스 본주 순매수(%).',
    fn: (leverage) => {
      const etf = leverage.find(r => r.item === '대표 레버리지 ETF 4종 개인 순매수');
      const stk = leverage.find(r => r.item === '삼성전자·SK하이닉스 본주 개인 순매수');
      return [{share_pct: Math.round(Number(etf.value_eok) / Number(stk.value_eok) * 1000) / 10}];
    }
  });

  // x scale over trading days only: weekends and holidays take no space
  function tradeX(days, range){
    const ds = Array.from(new Set(days)).filter(Boolean).sort(); const n = ds.length;
    const lin = d3.scaleLinear([0, Math.max(1, n - 1)], range);
    const key = d => typeof d === 'string' ? d.slice(0, 10) : KEYF(d);
    const pos = d => { const s = key(d); const i = d3.bisectLeft(ds, s); return (i < n && ds[i] === s) ? i : Math.max(-0.5, Math.min(n - 0.5, i - 0.5)); };
    const x = d => lin(pos(d));
    x.invert = px => P(ds[Math.max(0, Math.min(n - 1, Math.round(lin.invert(px))))]);
    x.step = () => Math.abs(lin(1) - lin(0));
    x.monthTicks = every => { const out = []; let last = null, k = 0; ds.forEach(s => { const m = s.slice(0, 7); if (m !== last) { if (k % every === 0) out.push(P(s)); k++; last = m; } }); return out; };
    x.dayTicks = every => ds.filter((s, i) => i % every === 0).map(P);
    x.monthSpan = m => { const ii = ds.map((s, i) => s.startsWith(m) ? i : -1).filter(i => i >= 0); return ii.length ? [lin(ii[0] - 0.5), lin(ii[ii.length - 1] + 0.5)] : null; };
    return x;
  }

  function fitTicks(svg, ticks, xf, labf, left, yr){   // 눈금 글자가 겹치지 않게 앞에서부터 남김. yr: 남긴 첫 눈금과 해가 바뀐 첫 눈금에 연도
    const out = []; let lastR = -Infinity;
    ticks.forEach((d, i) => {
      let lab = labf(d, i);
      if (yr && !/년/.test(lab) && (!out.length || out[out.length - 1].d.getUTCFullYear() !== d.getUTCFullYear())) lab = (d.getUTCFullYear() % 100) + '년 ' + lab;
      const w = tw(svg, lab), px = xf(d), st = !out.length && px - left < w / 2, L = st ? px : px - w / 2;
      if (L > lastR + 6) { out.push({d, lab, px, st}); lastR = L + w; }
    });
    return out;
  }

  function gate(box, ids){
    const st = ids.map(id => dash.data(id).status);
    box.querySelectorAll('svg,.rv-tip,.rv-fail').forEach(n => n.remove());
    if (st.every(s => s === 'ok')) { box.classList.remove('dash-skeleton'); return true; }
    if (st.some(s => BAD.includes(s))) {
      box.classList.remove('dash-skeleton');
      const f = document.createElement('div'); f.className = 'rv-fail';
      const d = document.createElement('span'); d.className = 'rv-dot';
      const t = document.createElement('span'); t.textContent = 'Failed to load';
      f.append(d, t); box.appendChild(f);
    } else box.classList.add('dash-skeleton');
    return false;
  }
  // 눈금 글자 폭(11/16): 처음 한 번만 실제 SVG 글자로 재서 글꼴·보정값을 잡고, 그다음은 캔버스로 잰다(SVG로 잴 때마다 화면 전체 배치를 다시 계산해서 느렸다)
  const TWM = new Map(), TWC = document.createElement('canvas').getContext('2d'); let TWF = null; const twReset = () => { TWM.clear(); TWF = null; };
  window.addEventListener('resize', twReset); if (document.fonts) document.fonts.addEventListener('loadingdone', twReset);
  function tw(svg, s){
    if (TWM.has(s)) return TWM.get(s);
    if (!TWF || !TWC) { const t = svg.append('text').attr('class','rv-tick').text(s), nd = t.node(), w0 = nd.getComputedTextLength(), cs = getComputedStyle(nd); t.remove(); if (!(w0 > 0) || !TWC) return w0;
      TWC.font = [cs.fontStyle, cs.fontWeight, cs.fontSize, cs.fontFamily].join(' '); const m = TWC.measureText(s).width; TWF = {r: m > 0 ? w0 / m : 1}; TWM.set(s, w0); return w0; }
    const w = TWC.measureText(s).width * TWF.r; TWM.set(s, w); return w;
  }
  function tw0(svg, s){ const t = svg.append('text').attr('class','rv-tick').text(s); const w = t.node().getComputedTextLength(); t.remove(); return w; }
  function newSvg(box, W, H){ return d3.select(box).append('svg').attr('width','100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H); }
  function tipBox(box){ const t = document.createElement('div'); t.className = 'rv-tip'; t.hidden = true; box.appendChild(t); return t; }
  function showTip(tip, box, x, y, title, lines){
    tip.replaceChildren();
    const h = document.createElement('div'); h.className = 'rv-tip-h'; h.textContent = title; tip.appendChild(h);
    lines.forEach(([c, name, val]) => {
      const r = document.createElement('div'); r.className = 'rv-tip-r';
      if (c) { const s = document.createElement('span'); s.className = 'rv-sw'; s.style.background = c; r.appendChild(s); }
      const n = document.createElement('span'); n.textContent = name;
      const v = document.createElement('b'); v.textContent = val;
      r.append(n, v); tip.appendChild(r);
    });
    tip.hidden = false;
    const bw = box.clientWidth, w = tip.offsetWidth;
    let left = x + 14; if (left + w > bw) left = Math.max(0, x - 14 - w);
    tip.style.left = left + 'px'; tip.style.top = Math.max(0, y - 12) + 'px';
  }
  function grid(svg, y, ticks, x1, x2){
    svg.append('g').selectAll('line').data(ticks).join('line')
      .attr('x1', x1).attr('x2', x2).attr('y1', d => y(d)).attr('y2', d => y(d))
      .style('stroke', 'var(--cds-chart-grid)');
  }

  // bars by category with optional line on a second axis
  function combo(box, o){
    const W = Math.max(280, box.clientWidth), H = o.height || 260;
    const svg = newSvg(box, W, H);
    const ds = o.dates;
    const bv = ds.map(o.bar.get).filter(v => v != null);
    const yb = d3.scaleLinear([Math.min(0, d3.min(bv) ?? 0), Math.max(0, d3.max(bv) ?? 1)], [H - 28, 22]).nice();
    const bT = yb.ticks(4);
    let yl = null, lT = [];
    if (o.line) {
      const lv = ds.map(o.line.get).filter(v => v != null);
      const [a, b] = d3.extent(lv); const pad = (b - a) * 0.15 || 1;
      yl = d3.scaleLinear([a - pad, b + pad], [H - 28, 22]).nice(); lT = yl.ticks(4);
    }
    const ml = (d3.max(bT, t => tw(svg, o.bar.tick(t))) || 0) + 10;
    const mr = o.line ? (d3.max(lT, t => tw(svg, o.line.tick(t))) || 0) + 10 : 8;
    const m = {t: 22, r: mr, b: 28, l: ml};
    const x = d3.scaleBand(ds, [m.l, W - m.r]).padding(0.28);
    grid(svg, yb, bT, m.l, W - m.r);
    svg.append('g').selectAll('text').data(bT).join('text').attr('class','rv-tick')
      .attr('x', m.l - 6).attr('y', d => yb(d)).attr('dy','0.32em').attr('text-anchor','end').text(o.bar.tick);
    if (o.line) svg.append('g').selectAll('text').data(lT).join('text').attr('class','rv-tick')
      .attr('x', W - m.r + 6).attr('y', d => yl(d)).attr('dy','0.32em').text(o.line.tick);
    svg.append('text').attr('class','rv-tick').attr('x', 0).attr('y', 10).text(o.bar.unit);
    if (o.line) svg.append('text').attr('class','rv-tick').attr('x', W).attr('y', 10).attr('text-anchor','end').text(o.line.unit);
    svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', yb(0)).attr('y2', yb(0)).style('stroke','var(--cds-chart-axis)');
    const bw = Math.min(32, x.bandwidth());
    const hatch = o.bar.hatch || (() => false), patId = 'hatch-' + box.id;
    if (o.bar.hatch) {
      const pt = svg.append('defs').append('pattern').attr('id', patId).attr('patternUnits', 'userSpaceOnUse').attr('width', 6).attr('height', 6).attr('patternTransform', 'rotate(45)');
      pt.append('line').attr('x1', 0).attr('y1', 0).attr('x2', 0).attr('y2', 6).style('stroke', o.bar.hatchColor).attr('stroke-width', 2.2);
    }
    svg.append('g').selectAll('rect').data(ds.filter(d => o.bar.get(d) != null)).join('rect')
      .attr('x', d => x(d) + (x.bandwidth() - bw) / 2).attr('width', bw)
      .attr('y', d => Math.min(yb(o.bar.get(d)), yb(0)))
      .attr('height', d => Math.max(1, Math.abs(yb(o.bar.get(d)) - yb(0)))).attr('rx', 3)
      .style('fill', d => hatch(d) ? `url(#${patId})` : o.bar.color(d))
      .style('stroke', d => hatch(d) ? o.bar.hatchColor : null).attr('stroke-width', d => hatch(d) ? 1.2 : null);
    if (o.bar.label) svg.append('g').selectAll('text').data(ds.filter(d => o.bar.get(d) != null && o.bar.label(d))).join('text').attr('class', 'rv-tick')
      .attr('x', d => x(d) + (x.bandwidth() + bw) / 2).attr('y', d => yb(o.bar.get(d)) - 6).attr('text-anchor', 'end').text(o.bar.label);
    if (o.line) {
      const pts = ds.filter(d => o.line.get(d) != null);
      svg.append('path').datum(pts).attr('fill','none').style('stroke', o.line.color).attr('stroke-width', 2)
        .attr('stroke-linecap','round').attr('stroke-linejoin','round')
        .attr('d', d3.line(d => x(d) + x.bandwidth() / 2, d => yl(o.line.get(d))));
      svg.append('g').selectAll('circle').data(pts).join('circle')
        .attr('cx', d => x(d) + x.bandwidth() / 2).attr('cy', d => yl(o.line.get(d))).attr('r', 3).style('fill', o.line.color);
    }
    const maxN = Math.max(2, Math.floor((W - m.l - m.r) / Math.max(46, (ds.length ? tw(svg, o.xfmt(ds[ds.length - 1])) : 0) + 14)));
    const step = Math.ceil(ds.length / maxN);
    svg.append('g').selectAll('text').data(ds.filter((d, i) => i % step === 0)).join('text').attr('class','rv-tick')
      .attr('x', d => x(d) + x.bandwidth() / 2).attr('y', H - 8).attr('text-anchor','middle').text(o.xfmt);
    const tip = tipBox(box);
    svg.append('g').selectAll('rect').data(ds).join('rect')
      .attr('x', d => x(d) - x.step() * x.paddingInner() / 2).attr('width', x.step())
      .attr('y', m.t).attr('height', H - m.t - m.b).attr('fill','transparent')
      .on('mousemove', (e, d) => {
        const [px, py] = d3.pointer(e, box);
        const v = o.bar.get(d);
        const lines = [[o.bar.swatch ? o.bar.swatch(d) : null, o.bar.name + ' ', v == null ? '—' : o.bar.fmt(v)]];
        if (o.line) { const lv = o.line.get(d); lines.push([o.line.color, o.line.name + ' ', lv == null ? '—' : o.line.fmt(lv)]); }
        (o.extra || []).forEach(f => { const r = f(d); if (r) lines.push(r); });
        showTip(tip, box, px, py, o.xfull(d), lines);
      })
      .on('mouseleave', () => { tip.hidden = true; });
  }

  const liqRows = () => dash.data('liq').data;
  const mkRows = () => dash.data('market').data;
  const byDate = (rows, k) => { const m = new Map(rows.map(r => [r.date, num(r[k])])); return d => m.has(d) ? m.get(d) : null; };

  function drawOct(){
    const box = document.getElementById('oct-chart'); if (!gate(box, ['liq','market'])) return;
    const liq = liqRows().filter(r => r.date >= '2026-10-01' && num(r.liq_eok) != null);
    const mk = mkRows().filter(r => r.date >= '2026-10-01' && num(r.kospi) != null);
    const dates = Array.from(new Set([...liq.map(r => r.date), ...mk.map(r => r.date)])).sort();
    const gl = byDate(liq, 'liq_eok'), gr = byDate(liq, 'ratio_pct'), gk = byDate(mk, 'kospi'), gc = byDate(mk, 'kospi_chg_pct'), rep = repDates();
    combo(box, {dates, height: 260, xfmt: md, xfull: d => '2026-' + md(d),
      bar: {get: gl, name: '미수 반대매매', unit: '억원', tick: f0, fmt: v => f1(v) + '억원', color: () => C()[0], swatch: () => C()[0]},
      line: {get: gk, name: '코스피', unit: '코스피', tick: f0, fmt: f2, color: C()[1]},
      extra: [d => gr(d) == null ? null : [null, '비중(당일 미수 반대매매 ÷ 전일 미수금) ', f1(gr(d)) + '%'], d => gc(d) == null ? null : [null, '코스피 등락 ', d3.format('+.2f')(gc(d)) + '%'], d => rep.has(d) ? [null, '', REP_TXT] : null]});
    document.getElementById('lg-oct-b').style.background = C()[0];
    document.getElementById('lg-oct-l').style.background = C()[1];
  }
  function drawFor(){
    const box = document.getElementById('for-chart'); if (!gate(box, ['flows_daily','market'])) return;
    const fl = dash.data('flows_daily').data.filter(r => r.date >= '2026-10-01');
    const mk = mkRows().filter(r => r.date >= '2026-10-01');
    const dates = fl.map(r => r.date).sort();
    const fm = new Map(fl.map(r => [r.date, num(r.foreign_jo) * 10000])); const gf = d => fm.has(d) ? fm.get(d) : null;
    const gv = byDate(mk, 'vkospi');
    const col = d => (gf(d) ?? 0) < 0 ? CRIT : C()[0];
    combo(box, {dates, height: 260, xfmt: md, xfull: d => '2026-' + md(d),
      bar: {get: gf, name: '외국인', unit: '억원', tick: f0, fmt: v => d3.format('+,.0f')(v) + '억원', color: col, swatch: col},
      line: {get: gv, name: 'VKOSPI', unit: 'VKOSPI', tick: f0, fmt: f2, color: C()[2]}});
    document.getElementById('lg-for-n').style.background = CRIT;
    document.getElementById('lg-for-p').style.background = C()[0];
    document.getElementById('lg-for-l').style.background = C()[2];
  }
  function drawYear(){
    const box = document.getElementById('year-chart'); if (!gate(box, ['liq'])) return;
    document.getElementById('year-title').textContent = '확인된 일별 미수 반대매매 (' + perLab(per) + ')';
    const rows = liqRows().filter(r => num(r.liq_eok) != null && inPer(r.date));
    const dates = rows.map(r => r.date).sort();
    const gl = byDate(rows, 'liq_eok'), gr = byDate(rows, 'ratio_pct');
    const basis = new Map(rows.map(r => [r.date, r.basis]));
    const col = d => (gr(d) ?? 0) >= 5 ? CRIT : C()[0];
    combo(box, {dates, height: 260, xfmt: yd, xfull: ymd,
      bar: {get: gl, name: '미수 반대매매', unit: '억원', tick: f0, fmt: v => f1(v) + '억원', color: col, swatch: col},
      extra: [d => gr(d) == null ? null : [null, '비중(당일 미수 반대매매 ÷ 전일 미수금) ', f1(gr(d)) + '%'], d => basis.get(d) && !['보도','금투협 원자료'].includes(basis.get(d)) ? [null, '', basis.get(d)] : null]});
    document.getElementById('lg-yr-c').style.background = CRIT;
    document.getElementById('lg-yr-n').style.background = C()[0];
  }
  function drawMonthly(){
    const box = document.getElementById('monthly-chart'); if (!gate(box, ['monthly'])) return;
    document.getElementById('monthly-title').textContent = '월별 미수 반대매매 일평균 (' + perLab(per) + ')';
    const rows = dash.data('monthly').data.filter(r => inPer(r.month + '-01'));
    const dates = rows.map(r => r.month);
    const m = new Map(rows.map(r => [r.month, r]));
    combo(box, {dates, height: 240, xfmt: s => (s.slice(5) === '01' ? s.slice(2, 4) + '년 ' : '') + (+s.slice(5)) + '월', xfull: s => s.slice(0,4) + '년 ' + (+s.slice(5)) + '월',
      bar: {get: d => num(m.get(d).avg_eok), name: '미수 반대매매 일평균', unit: '억원', tick: f0, fmt: v => f0(v) + '억원',
        color: d => d === '2026-10' ? C()[0] : MUTED,
        hatch: d => !!m.get(d).partial, hatchColor: C()[0], label: d => m.get(d).partial || null},
      extra: [d => m.get(d).partial ? [null, '부분월 ', m.get(d).partial] : null, d => [null, '', m.get(d).basis]]});
  }
  function drawRatio(){
    const box = document.getElementById('ratio-chart'); if (!gate(box, ['credit_ratio'])) return;
    document.getElementById('ratio-title').textContent = '예탁금 대비 신용 비율 (' + perLab(per) + ')';
    const rows = dash.data('credit_ratio').data.filter(r => inPer(r.date));
    const dates = rows.map(r => r.date);
    const m = new Map(rows.map(r => [r.date, r]));
    combo(box, {dates, height: 240, xfmt: yd, xfull: ymd,
      bar: {get: d => m.get(d).ratio, name: '신용/예탁금', unit: '%', tick: f0, fmt: v => f1(v) + '%',
        color: d => d >= '2026-10-01' ? C()[0] : MUTED},
      extra: [d => [null, '신용 ', f2(m.get(d).credit_jo) + '조원'], d => [null, '예탁금 ', f2(m.get(d).deposit_jo) + '조원']]});
  }

  function drawLag(){
    const box = document.getElementById('lag-chart'); if (!gate(box, ['lag'])) return;
    const rows = dash.data('lag').data.slice().sort((a, b) => a.date < b.date ? -1 : 1);
    const keys = ['t0','t1','t2','t3'], names = ['T0(급락일)','T+1','T+2','T+3'];
    const SGC = C()[0], OVC = C()[2], col = r => r.overlap ? OVC : SGC;
    const pend = (r, k) => (r.pending || '').split(' ').includes(k);
    const pkI = r => r.peak === 'T0' ? 0 : Number(String(r.peak).slice(2));
    const lg = document.getElementById('lag-legend'); lg.replaceChildren();
    [[SGC, '단독 급락일'], [OVC, '겹침: 앞뒤 급락일과 T0~T+3 구간이 겹침'], [null, '미공시: 아직 공시 전 · 굵은 숫자 = 그 급락일의 정점']].forEach(([c, n]) => { const sp = document.createElement('span'); if (c) { const sw = document.createElement('i'); sw.className = 'rv-sw'; sw.style.background = c; sp.appendChild(sw); } sp.appendChild(document.createTextNode(n)); lg.appendChild(sp); });
    const sum = document.getElementById('lag-sum');
    if (sum) {
      const single = rows.filter(r => !r.overlap), late = rows.filter(r => r.peak !== 'T0').length, sLate = single.filter(r => r.peak !== 'T0').length;
      const pp = rows.filter(r => r.pending).map(r => r.crash + '의 ' + r.pending.split(' ').map(k => (k === 't0' ? 'T0' : 'T+' + k[1]) + (r['d' + k[1]] ? '(' + md(r['d' + k[1]]) + ')' : '')).join('·'));
      sum.textContent = `${rows.length}일 중 정점이 T+1~T+3에 온 날은 ${late}일, 겹침 없는 ${single.length}일만 보면 ${sLate}일이다.` + (pp.length ? ` 미공시: ${pp.join(', ')}.` : '');
    }
    const W = Math.max(300, box.clientWidth), rowH = 22, top = 30, H = top + rows.length * rowH + 6;
    const svg = newSvg(box, W, H);
    const pct = r => d3.format('+.2f')(num(r.crash_pct)) + '%';
    const lab = r => r.crash + '  ' + pct(r);
    const tagW = tw(svg, '겹침') + 8;
    const ml = d3.max(rows, r => tw(svg, lab(r))) + tagW + 14;
    const cw = (W - ml) / 4, valW = tw(svg, '1,698') + 10;
    const vmax = d3.max(rows.flatMap(r => keys.map(k => num(r[k]))).filter(v => v != null)) || 1;
    const bx = d3.scaleLinear([0, vmax], [0, Math.max(8, cw - valW - 8)]);
    svg.append('text').attr('class', 'rv-tick').attr('x', 0).attr('y', 14).text('급락일 · 코스피');
    const hd = cw < tw(svg, names[0]) + 14 ? ['T0', 'T+1', 'T+2', 'T+3'] : names;
    svg.append('g').selectAll('text').data(hd).join('text').attr('class', 'rv-tick').attr('x', (d, i) => ml + i * cw + 4).attr('y', 14).text(d => d);
    svg.append('line').attr('x1', 0).attr('x2', W).attr('y1', top - 6).attr('y2', top - 6).style('stroke', 'var(--cds-chart-axis)');
    svg.append('g').selectAll('line').data([0, 1, 2, 3]).join('line').attr('x1', i => ml + i * cw).attr('x2', i => ml + i * cw).attr('y1', top - 6).attr('y2', H - 2).style('stroke', 'var(--cds-chart-grid)');
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r, i) => `translate(0,${top + i * rowH})`);
    g.append('text').attr('class', 'rv-tick').attr('x', 0).attr('y', rowH / 2).attr('dy', '0.32em').style('fill', 'var(--color-fg)').text(lab);
    g.filter(r => r.overlap).append('text').attr('class', 'rv-tick').attr('x', ml - 8).attr('y', rowH / 2).attr('dy', '0.32em').attr('text-anchor', 'end').style('fill', OVC).text('겹침');
    keys.forEach((k, i) => {
      const x0 = ml + i * cw + 4;
      const has = g.filter(r => num(r[k]) != null);
      has.append('rect').attr('x', x0).attr('y', 5).attr('height', rowH - 10).attr('width', r => Math.max(1, bx(num(r[k])))).attr('rx', 2).style('fill', col);
      has.append('text').attr('class', 'rv-tick').attr('x', r => x0 + Math.max(1, bx(num(r[k]))) + 4).attr('y', rowH / 2).attr('dy', '0.32em')
        .style('fill', r => pkI(r) === i ? 'var(--color-fg)' : null).style('font-weight', r => pkI(r) === i ? 600 : null).text(r => f0(num(r[k])));
      g.filter(r => num(r[k]) == null).append('text').attr('class', 'rv-tick').attr('x', x0).attr('y', rowH / 2).attr('dy', '0.32em').style('font-style', 'italic').text(r => pend(r, k) ? '미공시' : '—');
    });
    const tip = tipBox(box);
    g.append('rect').attr('x', 0).attr('width', W).attr('y', 0).attr('height', rowH).attr('fill', 'transparent')
      .on('mousemove', (e, r) => { const [px, py] = d3.pointer(e, box);
        showTip(tip, box, px, py, `${r.crash} 급락 · 코스피 ${pct(r)}` + (r.overlap ? ` · 겹침(${r.overlap_with})` : ''),
          keys.map((k, i) => [num(r[k]) == null ? null : col(r), `${names[i]} ${r['d' + i] ? md(r['d' + i]) : ''} `, num(r[k]) == null ? (pend(r, k) ? '미공시' : '—') : f1(num(r[k])) + '억원']).concat([[null, '', r.note]])); })
      .on('mouseleave', () => { tip.hidden = true; });
    box.style.minHeight = H + 'px';
  }

  function drawCredit(){
    const box = document.getElementById('credit-chart'); if (!gate(box, ['credit'])) return;
    document.getElementById('credit-title').textContent = '신용융자 잔고 (시장별 · ' + perLab(per) + ')';
    const rows = dash.data('credit').data.filter(r => inPer(r.date)).sort((a, b) => a.date < b.date ? -1 : 1);
    const series = [{k: 'credit_jo', n: '전체', c: C()[0]}, {k: 'kospi_jo', n: '코스피', c: C()[1]}, {k: 'kosdaq_jo', n: '코스닥', c: C()[2]}];
    const lg = document.getElementById('credit-legend'); lg.replaceChildren();
    series.forEach(s => { const sp = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'rv-sw'; sw.style.background = s.c; sp.append(sw, document.createTextNode(s.n)); lg.appendChild(sp); });
    const W = Math.max(280, box.clientWidth), H = 280;
    const svg = newSvg(box, W, H);
    const all = rows.flatMap(r => series.map(s => num(r[s.k]))).filter(v => v != null);
    const y = d3.scaleLinear([0, d3.max(all)], [H - 28, 22]).nice(); const yT = y.ticks(5);
    const ml = d3.max(yT, t => tw(svg, f0(t))) + 10;
    const x = tradeX(rows.map(r => r.date), [ml, W - 12]);
    grid(svg, y, yT, ml, W - 12);
    svg.append('g').selectAll('text').data(yT).join('text').attr('class','rv-tick').attr('x', ml - 6).attr('y', d => y(d)).attr('dy','0.32em').attr('text-anchor','end').text(f0);
    svg.append('text').attr('class','rv-tick').attr('x', 0).attr('y', 10).text('조원');
    const mT = fitTicks(svg, x.monthTicks(W < 520 ? 6 : W < 900 ? 2 : 1), d => x(d), mlab, ml, true);
    svg.append('g').selectAll('text').data(mT).join('text').attr('class','rv-tick').attr('x', o => o.px).attr('y', H - 8).attr('text-anchor', o => o.st ? 'start' : 'middle').text(o => o.lab);
    series.forEach(s => {
      const pts = rows.filter(r => num(r[s.k]) != null);
      svg.append('path').datum(pts).attr('fill','none').style('stroke', s.c).attr('stroke-width', 2).attr('stroke-linecap','round').attr('stroke-linejoin','round')
        .attr('d', d3.line(r => x(P(r.date)), r => y(num(r[s.k]))));
      if (pts.length < 60) svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', r => x(P(r.date))).attr('cy', r => y(num(r[s.k]))).attr('r', 2.5).style('fill', s.c);
    });
    const tip = tipBox(box);
    const rule = svg.append('line').attr('y1', 22).attr('y2', H - 28).style('stroke','var(--cds-chart-reference)').attr('opacity', 0);
    const bis = d3.bisector(r => P(r.date)).center;
    svg.append('rect').attr('x', ml).attr('width', W - 12 - ml).attr('y', 22).attr('height', H - 50).attr('fill','transparent')
      .on('mousemove', (e) => { const [px, py] = d3.pointer(e, box); const r = rows[bis(rows, x.invert(px))];
        rule.attr('x1', x(P(r.date))).attr('x2', x(P(r.date))).attr('opacity', 1);
        const lines = series.map(s => [s.c, s.n + ' ', num(r[s.k]) == null ? '—' : f2(num(r[s.k])) + '조원']);
        if (num(r.deposit_jo) != null) lines.push([null, '예탁금 ', f2(num(r.deposit_jo)) + '조원']);
        lines.push([null, '', r.basis]);
        showTip(tip, box, px, py, ymd(r.date), lines); })
      .on('mouseleave', () => { tip.hidden = true; rule.attr('opacity', 0); });
  }

  function drawChg(){
    const box = document.getElementById('chg-chart'); if (!gate(box, ['credit_change'])) return;
    const rows = dash.data('credit_change').data;
    const W = Math.max(280, box.clientWidth), rowH = 28, H = rows.length * rowH + 40;
    const svg = newSvg(box, W, H);
    const lab = r => r.basis_label ? r.event + ' · ' + r.basis_label : r.event;
    const ml = d3.max(rows, r => tw(svg, lab(r))) + 12;
    const vmin = d3.min(rows, r => num(r.chg_pct));
    const vlw = tw(svg, f1(vmin)) + 8;
    const x = d3.scaleLinear([vmin * 1.05, 0], [ml + vlw, W - 10]);
    const y = d3.scaleBand(rows.map(r => r.event), [16, H - 24]).padding(0.3);
    const xT = x.ticks(4);
    svg.append('g').selectAll('line').data(xT).join('line').attr('x1', d => x(d)).attr('x2', d => x(d)).attr('y1', 16).attr('y2', H - 24).style('stroke','var(--cds-chart-grid)');
    svg.append('g').selectAll('text').data(xT).join('text').attr('class','rv-tick').attr('x', d => x(d)).attr('y', H - 8).attr('text-anchor','middle').text(d => f0(d) + '%');
    const refs = rows.filter(r => r.event === '2020년 3월' || r.event === '2008년 9월');
    svg.append('g').selectAll('line').data(refs).join('line').attr('x1', r => x(num(r.chg_pct))).attr('x2', r => x(num(r.chg_pct))).attr('y1', 10).attr('y2', H - 24)
      .style('stroke','var(--cds-chart-reference)').attr('stroke-dasharray','4 3');
    const bh = Math.min(18, y.bandwidth());
    svg.append('g').selectAll('rect').data(rows).join('rect')
      .attr('x', r => x(num(r.chg_pct))).attr('width', r => x(0) - x(num(r.chg_pct)))
      .attr('y', r => y(r.event) + (y.bandwidth() - bh) / 2).attr('height', bh).attr('rx', 3)
      .style('fill', r => r.event.startsWith('2026년 10월') ? C()[0] : (r.event.startsWith('2026') ? C()[1] : MUTED));
    svg.append('g').selectAll('text').data(rows).join('text').attr('class','rv-tick').attr('x', ml - 6).attr('y', r => y(r.event) + y.bandwidth() / 2).attr('dy','0.32em').attr('text-anchor','end').text(lab);
    svg.append('g').selectAll('text').data(rows).join('text').attr('class','rv-tick').attr('x', r => x(num(r.chg_pct)) - 4).attr('y', r => y(r.event) + y.bandwidth() / 2).attr('dy','0.32em').attr('text-anchor','end').text(r => f1(num(r.chg_pct)));
    const tip = tipBox(box);
    svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', ml).attr('width', W - ml).attr('y', r => y(r.event)).attr('height', y.bandwidth()).attr('fill','transparent')
      .on('mousemove', (e, r) => { const [px, py] = d3.pointer(e, box); showTip(tip, box, px, py, r.event, [[null, '일일 변화율 ', f1(num(r.chg_pct)) + '%']].concat(r.basis_label ? [[null, '기준 ', r.basis_label]] : [], [[null, '', r.basis]])); })
      .on('mouseleave', () => { tip.hidden = true; });
    box.style.minHeight = H + 'px';
  }

  // one chart: overlaid lines (peak = 100) on top, bar panels below, shared time axis
  let range = 'm3';   // 처음 화면 = 최근 3개월
  const RANGES = {m1: ['2026-10-11', '2026-11-11'], m3: ['2026-08-11', '2026-11-11'], m6: ['2026-05-11', '2026-11-11'], all: ['2025-01-01', '2026-10-26'], y26: ['2026-01-01', '2026-10-26'], h2: ['2026-05-25', '2026-10-26'], oct: ['2026-09-25', '2026-10-26'],
    p15: ['2015-01-01', '2016-12-31'], p17: ['2017-01-01', '2018-12-31'], p19: ['2019-01-01', '2020-12-31'], p21: ['2021-01-01', '2022-12-31'], p23: ['2023-01-01', '2024-12-31']};
  const PERIODS = [['p15', 2015], ['p17', 2017], ['p19', 2019], ['p21', 2021], ['p23', 2023], ['all', 2025]];   // 2년 단위 기간(all = 2025~2026, 처음 화면)
  let qper = 'all';
  let tSort = 'now', tChamp = true;   // 큰 흐름 비교 줄 정렬(기본·현재 적합순·올해·전체)과 그해 1위 12줄 보이기
  try { const v = localStorage.getItem('rv_tsort'); if (['base', 'now', 'year', 'all'].includes(v)) tSort = v; const w = localStorage.getItem('rv_tchamp'); if (w) tChamp = w === '1'; } catch (e) {}    // 맨 위 정밀 검증 그래프의 2년 기간
  let per = 'all';     // 아래 세부 날짜 그래프(일별 미수 반대매매·신용 잔고·신용/예탁금·월별)의 2년 기간
  const perLab = k => { const p = PERIODS.find(q => q[0] === k) || PERIODS[PERIODS.length - 1]; return p[1] + '~' + (p[1] + 1); };
  const inPer = d => { const [s, e] = RANGES[per]; d = String(d); return d >= s && d <= e; };
  const blockOf = cur => (PERIODS.find(([k]) => cur[0] >= RANGES[k][0] && cur[1] <= RANGES[k][1]) || [null])[0];   // 보이는 기간이 통째로 들어가는 2년(없으면 null)
  const hidden = new Set(['kosdaq', 'cr_kospi', 'cr_kosdaq']);
  let view = null;     // + − 확대·축소, ◀ ▶ 이동으로 정한 기간 [시작, 끝] (없으면 기간 단추대로)
  function syncCtl(){
    const bk = blockOf(view || RANGES[range]);
    document.querySelectorAll('#all-per button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.r === bk)));
    document.querySelectorAll('#all-range button').forEach(x => x.setAttribute('aria-pressed', String(!view && x.dataset.r === range)));
    document.querySelectorAll('.rv-per-d button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.r === per)));
  }
  function setPer(k){ if (!k || k === per) return; per = k; if (document.getElementById('more').open) { drawYear(); drawCredit(); drawRatio(); drawMonthly(); } }   // 세부 그래프도 같은 2년으로
  function pickRange(r){ range = r; view = null; setPer(blockOf(RANGES[r])); syncCtl(); drawAll(); }
  document.querySelectorAll('#all-per button, #all-range button').forEach(b => b.addEventListener('click', () => pickRange(b.dataset.r)));
  document.querySelectorAll('.rv-per-d').forEach(el => PERIODS.forEach(([k, y]) => {
    const b = document.createElement('button'); b.type = 'button'; b.dataset.r = k; b.setAttribute('aria-label', y + '~' + (y + 1)); b.setAttribute('aria-pressed', String(k === per));
    const yy = document.createElement('span'); yy.className = 'rv-yy'; yy.textContent = '20';
    b.append(yy, document.createTextNode(String(y).slice(2) + '~' + String(y + 1).slice(2)));
    b.addEventListener('click', () => pickRange(k)); el.appendChild(b);
  }));
  let ZDK = null, ZDV = null; const zoomDays = () => { const k = mkRows(), e = RANGES.all[1]; if (ZDK !== k || ZDV.e !== e) { ZDK = k; ZDV = Array.from(new Set(k.map(r => String(r.date)).filter(d => d <= e))).sort(); ZDV.e = e; } return ZDV; };   // 2015-01-02부터 전 기간
  function zoomIdx(days){                       // 지금 보이는 기간의 처음·끝 거래일 위치
    const cur = view || RANGES[range]; let i0 = days.findIndex(d => d >= cur[0]); if (i0 < 0) i0 = 0;
    let i1 = days.length - 1; while (i1 > 0 && days[i1] > cur[1]) i1--;
    return [i0, Math.max(i0, i1)];
  }
  function zoomTo(kind){
    const days = zoomDays(); if (!days.length) return;
    const [i0, i1] = zoomIdx(days), n = i1 - i0 + 1, last = days.length - 1;
    let len = n, s;
    if (kind === 'in') len = Math.max(10, Math.round(n / 1.6));
    if (kind === 'out') len = Math.min(days.length, Math.round(n * 1.6));
    if (kind === 'left' || kind === 'right') { const sh = Math.max(1, Math.round(n / 3)); s = i0 + (kind === 'left' ? -sh : sh); }
    else s = i1 >= last ? last - len + 1 : Math.round((i0 + i1) / 2 - (len - 1) / 2);   // 맨 끝을 보고 있으면 끝을 붙잡고, 아니면 가운데를 중심으로
    s = Math.max(0, Math.min(last - len + 1, s));
    view = [days[s], days[s + len - 1]];
    setPer(blockOf(view)); syncCtl(); drawAll();
  }
  document.querySelectorAll('#all-zoom button').forEach(b => b.addEventListener('click', () => zoomTo(b.dataset.z)));
  // 한눈에 보기 터치(2026-11-16 추가): 두 손가락 벌리기 = 기간 좁게(확대), 오므리기 = 넓게(축소) · 한 손가락 가로 밀기 = 기간 앞뒤로 이동 · 한 번 터치 = 그날 상세 · 누르고 좌우로 = 상세 날짜 앞뒤로 · 화면 아무 데나 다시 터치 = 닫기
  // 터치 동작(두 손가락 확대·축소, 밀기, 관성, 누르고 좌우)은 gesture.js 에 있다(2026-11-16 분리). 여기서는 보이는 기간을 읽고 정하는 길만 연다. live = 손가락이 움직이는 중(세부 그래프는 손을 뗀 뒤에)
  { const box = document.getElementById('all-chart'); if (box) box._rvApi = {days: zoomDays, idx: zoomIdx, draw: () => drawAll(), set(s, len, live){
    const days = zoomDays(), last = days.length - 1; if (last < 0) return false; len = Math.max(10, Math.min(days.length, Math.round(len))); s = Math.max(0, Math.min(last - len + 1, Math.round(s)));
    const nv = [days[s], days[s + len - 1]], cur = view || RANGES[range], same = nv[0] === cur[0] && nv[1] === cur[1];
    if (!live) setPer(blockOf(nv)); if (same) return false; view = nv; syncCtl(); drawAll(); return true; }}; }
  const EVC = c => c === '신용 한도' ? C()[3] : c === '외부 변수' ? C()[4] : c === '시장' ? CRIT : c === '레버리지' ? C()[5] : MUTED;

  function legendItem(parent, color, label, opts){
    const el = document.createElement(opts && opts.toggle ? 'button' : 'span');
    if (opts && opts.toggle) { el.type = 'button'; el.className = 'rv-lgbtn'; el.setAttribute('aria-pressed', String(!opts.off)); el.addEventListener('click', opts.toggle); }
    const sw = document.createElement('i'); sw.className = 'rv-sw'; sw.style.background = color;
    if (opts && opts.shape === 'dot') sw.style.borderRadius = '50%';
    if (opts && opts.shape === 'line') { sw.style.height = '3px'; sw.style.width = '.9rem'; }
    if (opts && opts.shape === 'thick') { sw.style.height = '5px'; sw.style.width = '.9rem'; }
    if (opts && opts.shape === 'dash') { sw.style.height = '3px'; sw.style.width = '.9rem'; sw.style.borderRadius = '0'; sw.style.background = `repeating-linear-gradient(90deg, ${color} 0 4px, transparent 4px 6px)`; }
    if (opts && opts.shape === 'triup') { sw.style.width = '.75rem'; sw.style.height = '.65rem'; sw.style.borderRadius = '0'; sw.style.clipPath = 'polygon(50% 0, 100% 100%, 0 100%)'; }
    if (opts && opts.shape === 'tri') { sw.style.width = '.75rem'; sw.style.height = '.65rem'; sw.style.borderRadius = '0'; sw.style.clipPath = 'polygon(0 0, 100% 0, 50% 100%)'; }
    el.append(sw, document.createTextNode(label)); parent.appendChild(el);
  }

  // ---- 큰 흐름 비교: 그해 1위 줄(trend_champ — 2026년까지 12줄)과 정렬
  const BASE_STRIPS = [['fast', '빠른 전환'], ['combo', '조합'], ['ema67', '67일선'], ['vote3', '3개 다수결'], ['top26', '2026 1위']];
  const isChamp = k => /^y\d{4}$/.test(k);
  function champRules(){ const d = dash.data('trend_champ_rules'); return d.status === 'ok' ? d.data.filter(r => /^\d{4}$/.test(String(r.year))) : []; }
  // 2027-01-02 U-0101-2(사용자 승인): 새해 줄은 거래일 60일이 찬 뒤에 생기므로(pkg/champ.py) 줄 수와 마지막 줄의 해를 자료에서 센다. '다음 해' 성적은 끝난 해만 — 진행 중인 해는 날 수만 적고 평균에서 뺀다(하루치가 100%로 평균을 올리지 않게)
  const champN = () => champRules().length, champY = () => d3.max(champRules(), r => +r.year), kYear = () => new Date(Date.now() + 324e5).getUTCFullYear();
  const hasNext = r => r.acc_next !== '' && r.acc_next != null && !isNaN(+r.acc_next), nextDone = r => hasNext(r) && +r.year + 1 < kYear();
  function nextCell(r, cm){ if (nextDone(r)) return f1(+r.acc_next); if (!hasNext(r) || !cm) return '—'; const y = String(+r.year + 1); let n = 0; cm.forEach((_, d) => { if (d.startsWith(y)) n++; }); return n ? `진행 중 ${n}일` : '—'; }
  // N개 해 합의: 그해 1위 줄들이 그날 상승·하락 중 어느 쪽인지 센 비율. p1 = 전 거래일, p5 = 5거래일 전. ue·de = 자기 해 줄을 뺀 나머지(확인용)
  function consRows(){
    const d = dash.data('trend_champ'); if (d.status !== 'ok') return null;
    const ks = champRules().map(r => 'y' + r.year); if (!ks.length) return null;
    const rows = d.data.filter(r => r.date).slice().sort((u, v) => String(u.date) < String(v.date) ? -1 : 1).map(r => {
      const own = 'y' + String(r.date).slice(0, 4); let up = 0, dn = 0, ue = 0, de = 0;
      ks.forEach(k => { const v = num(r[k]); if (v === 1) { up++; if (k !== own) ue++; } else if (v === -1) { dn++; if (k !== own) de++; } });
      return {date: String(r.date), up, dn, n: up + dn, pct: up + dn ? up / (up + dn) * 100 : null, ue, de};
    });
    rows.forEach((r, i) => { r.p1 = i >= 1 ? rows[i - 1] : null; r.p5 = i >= 5 ? rows[i - 5] : null; });
    const m = new Map(rows.map(r => [r.date, r])); m.rows = rows; return m;
  }
  const consPm = v => (v > 0 ? '+' : v < 0 ? '−' : '±') + f0(Math.abs(v));
  const consTxt = c => `상승 ${c.up} · 하락 ${c.dn}(상승 ${f0(c.pct)}%)`;
  const consChg = (c, p) => (!c || !p || c.pct == null || p.pct == null) ? '—' : `${md(p.date)} ${f0(p.pct)}%에서 ${consPm(c.pct - p.pct)}%p(상승 줄 ${consPm(c.up - p.up)})`;
  function consLine(ups, dns){
    const cs = consRows(), cl = cs && cs.rows.length ? cs.rows[cs.rows.length - 1] : null;
    return cl && cl.n ? `${champN()}개 해 합의 ${consTxt(cl)}` + (cl.p1 ? ` — 전 거래일 ${consChg(cl, cl.p1)}` : '') + (cl.p5 ? `, 5거래일 전 ${consChg(cl, cl.p5)}` : '') : `${champN()}줄 중 상승 ${ups} · 하락 ${dns}`;
  }
  function champMap(){ const d = dash.data('trend_champ'); if (d.status !== 'ok') return null; const m = new Map(); d.data.forEach(r => m.set(String(r.date), r)); return m; }
  function stripVal(r, k, cm){ return isChamp(k) ? (cm && cm.get(String(r.date)) ? num(cm.get(String(r.date))[k]) : null) : num(r[k]); }
  function stripFits(cm){
    const cd = dash.data('combo'); if (cd.status !== 'ok') return {};
    const rows = cd.data.filter(r => num(r.leg) != null).sort((u, v) => u.date < v.date ? -1 : 1);
    const lastY = String(champY() || (rows.length ? String(rows[rows.length - 1].date).slice(0, 4) : ''));      // 한 해 적합률을 재는 해 = 마지막 줄의 해(새해 줄이 생기기 전에는 지난해)
    const keys = BASE_STRIPS.map(s => s[0]).concat(champRules().map(r => 'y' + r.year));
    const fit = (rr, k) => { let n = 0, h = 0; rr.forEach(r => { const v = stripVal(r, k, cm), l = num(r.leg); if (v != null) { n++; if (v === l) h++; } }); return n ? h / n * 100 : null; };
    const r60 = rows.slice(-60), r20 = rows.slice(-20), ry = rows.filter(r => String(r.date).startsWith(lastY));
    const out = {}; keys.forEach(k => { const lr = rows.length ? stripVal(rows[rows.length - 1], k, cm) : null; out[k] = {r60: fit(r60, k), r20: fit(r20, k), year: fit(ry, k), all: fit(rows, k), now: lr}; });
    out._last = rows.length ? rows[rows.length - 1].date : ''; out._lastY = lastY;
    return out;
  }
  const SORTKEY = {now: 'r60', year: 'year', all: 'all'};
  function sortStrips(list, fits){
    if (tSort === 'base') return list.slice().sort((a, b) => a.ord - b.ord);
    const k = SORTKEY[tSort], g = (s, kk) => (fits[s.k] && fits[s.k][kk] != null) ? fits[s.k][kk] : -1;
    return list.slice().sort((a, b) => g(b, k) - g(a, k) || g(b, 'r20') - g(a, 'r20') || g(b, 'year') - g(a, 'year') || a.ord - b.ord);
  }
  function setTSort(v){ tSort = v; try { localStorage.setItem('rv_tsort', v); } catch (e) {} syncTSort(); drawAll(); fillChamp(); }
  function syncTSort(){ document.querySelectorAll('.rv-tsort button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.s === tSort)));
    const cb = document.querySelector('#strip-champ button'); if (cb) cb.setAttribute('aria-pressed', String(tChamp)); }
  document.querySelectorAll('.rv-tsort button').forEach(b => b.addEventListener('click', () => setTSort(b.dataset.s)));
  { const cbn = document.querySelector('#strip-champ button'); if (cbn) cbn.addEventListener('click', () => { tChamp = !tChamp; try { localStorage.setItem('rv_tchamp', tChamp ? '1' : '0'); } catch (e) {} syncTSort(); drawAll(); }); }
  syncTSort();
  // 줄 수·해를 적은 글(표 머리 '올해' 칸 · 정렬 단추 · 제목 · 줄 단추)을 자료에 맞춘다 — 페이지에 적힌 글은 자료가 오기 전의 첫 모습
  function champLabels(Y){
    const q = s => document.querySelector(s), n = champN(), y0 = d3.min(champRules(), r => +r.year), y1 = champY(); if (!n) return;
    const th = q('#champ-tbl thead th:nth-child(7)'), t = q('#champ-title'), cb = q('#strip-champ button'), cg = q('#strip-champ'); if (th) th.textContent = Y + '년'; if (t) t.textContent = `해마다 그해 가장 잘 맞은 1위 조합 (${y0}~${y1})`;
    document.querySelectorAll('.rv-tsort button[data-s="year"]').forEach(b => { b.textContent = Y + (b.closest('#champ-card') ? '년 적합순' : '년순'); if (b.title) b.title = `${Y}년 1월부터 실제 큰 흐름과 같았던 날 비율이 높은 순`; });
    if (cb) { cb.textContent = `그해 1위 ${n}줄`; cb.title = `해마다 그해 실제 큰 흐름과 가장 잘 맞은 1위 조합 ${n}줄을 큰 흐름 비교 칸에 넣거나 뺀다`; } if (cg) cg.setAttribute('aria-label', `그해 1위 ${n}줄 보이기`);
  }
  function fillChamp(){
    const tbl = document.getElementById('champ-tbl'); if (!tbl) return; const tb = tbl.tBodies[0]; tb.replaceChildren();
    const st = ['trend_champ_rules', 'trend_champ', 'combo'].map(id => dash.data(id).status);
    if (!st.every(x => x === 'ok')) { tbl.classList.toggle('dash-skeleton', !st.some(x => BAD.includes(x))); return; }
    tbl.classList.remove('dash-skeleton');
    const cm = champMap(), fits = stripFits(cm), crs = champRules();
    const list = crs.map((r, i) => ({k: 'y' + r.year, lab: r.year + '년 일치 1위', ord: i, r})).concat(BASE_STRIPS.map(([k, lab], i) => ({k, lab: lab + ' (기존 줄)', ord: 100 + i, ref: true})));
    const sorted = sortStrips(list, fits);
    const pc = v => (v == null || v === '' || isNaN(+v)) ? '—' : f1(+v);
    const dir = v => v === 1 ? '상승' : (v === -1 ? '하락' : '—');
    champLabels(fits._lastY);
    sorted.forEach((s, i) => {
      const tr = document.createElement('tr'); if (s.ref) tr.className = 'rv-ref'; tr.dataset.key = s.k;
      const f = fits[s.k] || {}, r = s.r || {};
      const cells = [[String(i + 1), 1], [s.lab, 0, 'rv-nw'], [s.ref ? '위 그래프·아래 전환 시점 표 참고' : r.rule, 0, 'rv-rule'], [s.ref ? '' : pc(r.acc_year), 1], [s.ref ? '' : nextCell(r, cm), 1], [pc(f.all), 1], [pc(f.year), 1], [pc(f.r60), 1], [pc(f.r20), 1], [dir(f.now), 0, 'rv-nw'],
                     [s.ref ? '' : (r.flips_year ?? ''), 1], [s.ref ? '' : ((r.ties !== '' && r.ties != null ? '동점 ' + r.ties : '') + (r.tested ? ' · 시험 ' + d3.format(',')(+r.tested) : '')), 0]];
      cells.forEach(([t, n, cls]) => { const td = document.createElement('td'); td.textContent = (t === '' || t == null) ? '—' : t; if (n) td.className = 'rv-num'; if (cls) td.classList.add(cls); tr.appendChild(td); });
      tb.appendChild(tr);
    });
    const sum = document.getElementById('champ-sum');
    if (sum) {
      const champs = sortStrips(crs.map((r, i) => ({k: 'y' + r.year, ord: i, r})), fits);
      const top = champs[0], ups = crs.filter(r => (fits['y' + r.year] || {}).now === 1).length, dns = crs.filter(r => (fits['y' + r.year] || {}).now === -1).length;
      const nx = crs.filter(nextDone).map(r => +r.acc_next), mean = nx.length ? d3.mean(nx) : null;
      const lab = {now: '최근 60거래일', year: fits._lastY + '년', all: '2015년부터 전체 기간', base: '최근 60거래일'}[tSort];
      const tk = tSort === 'base' ? 'r60' : SORTKEY[tSort];
      const tops = sortStrips(crs.map((r, i) => ({k: 'y' + r.year, ord: i, r})), fits).slice(0, 3);
      sum.textContent = (top ? `${lab} 기준으로 가장 잘 맞는 그해 1위: ${tops.map(t => t.r.year + '년(' + pc((fits[t.k] || {})[tk]) + '%, 지금 ' + dir((fits[t.k] || {}).now) + ')').join(' · ')}. ` : '') +
        `${crs.length}줄의 지금 판단: 상승 ${ups} · 하락 ${dns}${(() => { const cs = consRows(), cl = cs && cs.rows.length ? cs.rows[cs.rows.length - 1] : null; return cl && cl.p1 ? `(상승 ${f0(cl.pct)}%, 전 거래일 ${consChg(cl, cl.p1)} — 위 그래프 큰 흐름 비교 맨 아래 「${crs.length}개 해 합의」 줄)` : ''; })()}. 그해 1위를 다음 해에 그대로 쓰면 평균 ${mean == null ? '—' : f1(mean)}%만 맞았다(그해 평균 ${f1(d3.mean(crs, r => +r.acc_year))}%) — 해마다 맞는 조합이 바뀐다는 뜻이다. 기준일 ${fits._last ? md(fits._last) : '—'}.`;
    }
  }

  function drawAll(){
    const box = document.getElementById('all-chart');
    if (!gate(box, ['market','credit','liq','events','monthly','flows_daily','combo','alarms','fx_daily','fut_daily','etf_lev','reentry','buy3','sell3'])) return;
    const [a, b] = (view || RANGES[range]).map(P);
    const [sa, sb] = view || RANGES[range], inR = r => { const v = r.date; if (typeof v === 'string' && v.length === 10) return v >= sa && v <= sb; const d = P(v); return d && d >= a && d <= b; };   // 날짜 글자끼리 바로 비교(11/16)
    const allMk = mkRows(), allCr = dash.data('credit').data;
    const mk = allMk.filter(inR), cr = allCr.filter(inR), lq = liqRows().filter(inR), ev = dash.data('events').data.filter(inR);
    { const ds = Array.from(new Set(mk.map(r => String(r.date)))).sort(), wl = document.getElementById('all-win');
      if (wl) wl.textContent = ds.length ? ds[0] + ' ~ ' + ds[ds.length - 1] + ' · ' + ds.length + '거래일' : '';
      const days = zoomDays(), [i0, i1] = zoomIdx(days), zb = k => document.querySelector('#all-zoom button[data-z="' + k + '"]');
      if (zb('in')) { zb('in').disabled = i1 - i0 + 1 <= 10; zb('out').disabled = i0 === 0 && i1 === days.length - 1; zb('left').disabled = i0 === 0; zb('right').disabled = i1 >= days.length - 1; } }
    const mStart = r => P(r.month + '-01'), mEnd = r => d3.utcMonth.offset(mStart(r), 1);
    const mon = dash.data('monthly').data.filter(r => mStart(r) <= b && mEnd(r) > a);
    const jo = v => f2(v) + '조원';
    const LINES = [
      {id: 'kospi', n: '코스피', c: C()[1], rows: allMk, k: 'kospi', fmt: v => f2(v) + 'pt'},
      {id: 'kosdaq', n: '코스닥', c: C()[7], rows: allMk, k: 'kosdaq', fmt: v => f2(v) + 'pt'},
      {id: 'credit', n: '신용융자 전체', c: C()[0], rows: allCr, k: 'credit_jo', fmt: jo},
      {id: 'cr_kospi', n: '신용 코스피', c: C()[2], rows: allCr, k: 'kospi_jo', fmt: jo},
      {id: 'cr_kosdaq', n: '신용 코스닥', c: C()[6], rows: allCr, k: 'kosdaq_jo', fmt: jo},
      {id: 'deposit', n: '투자자예탁금', c: C()[5], rows: allCr, k: 'deposit_jo', fmt: jo},
      {id: 'vkospi', n: 'VKOSPI', c: C()[3], rows: allMk, k: 'vkospi', fmt: f2},
      {id: 'fx', n: '원/달러 환율', c: MUTED, rows: dash.data('fx_daily').data, k: 'usdkrw', fmt: v => f1(v) + '원', dash: '5 3'}
    ];
    // KOSPI is the axis; every other line is mapped so its low–high inside the shown 2-year block(s) spans KOSPI's low–high there (기본 2025~2026)
    const curV = view || RANGES[range], blk = s => 2015 + 2 * Math.floor((+String(s).slice(0, 4) - 2015) / 2);
    const nY0 = blk(curV[0]), nY1 = blk(curV[1]) + 1, nS = nY0 + '-01-01', nE = nY1 + '-12-31';
    const inN = r => { const s = String(r.date); return s >= nS && s <= nE; };
    const kAll = allMk.filter(r => inN(r) && inR(r)).map(r => num(r.kospi)).filter(v => v != null);   // 2026-11-14: 화면에 보이는 기간의 코스피 범위(기간을 옮기면 축과 다른 선의 겹침 범위가 따라 움직인다)
    const kMin = d3.min(kAll), kMax = d3.max(kAll);
    const kFirst = allMk.filter(inN).map(r => String(r.date)).sort()[0] || nS;
    LINES.forEach(s => {
      const all = s.rows.filter(r => num(r[s.k]) != null && inN(r));
      const vis = all.filter(inR), mm = vis.length ? vis : all;   // 다른 선도 화면에 보이는 기간 안의 최저~최고를 코스피의 보이는 최저~최고에 맞춘다
      s.min = d3.min(mm, r => num(r[s.k])); s.max = d3.max(mm, r => num(r[s.k]));
      const map = s.id === 'kospi' ? (v => v) : (v => kMin + (v - s.min) / ((s.max - s.min) || 1) * (kMax - kMin));
      s.map = map; s.count = all.length; s.first = all.length ? all.map(r => String(r.date)).sort()[0] : null;
      s.pts = all.filter(inR).sort((u, v) => u.date < v.date ? -1 : 1).map(r => ({date: r.date, raw: num(r[s.k]), v: map(num(r[s.k]))}));
      s.on = s.id === 'kospi' || !hidden.has(s.id);
    });

    // sell / buy signals before big turns (sensitive · middle · strict), each in its own colour
    const SIGS = [
      {key: 's1', side: '매도', type: '민감형', c: C()[2], rule: '20일 신고가 + VKOSPI 3일 +5% 이상(지수도 상승) + 신용/예탁금 비율 10일 +0.5%p 이상', hit: '6번 중 5번', fls: '21번'},
      {key: 's3', side: '매도', type: '중간형', c: C()[4], rule: '20일 신고가 + VKOSPI 3일 +5% 이상(지수도 상승) + 예탁금 10일 -3% 이하', hit: '6번 중 2번', fls: '4번'},
      {key: 's2', side: '매도', type: '엄격형', c: CRIT, rule: 'VKOSPI 10일 +10% 이상(지수도 상승) + 신용 3일 +1% 이상 + 신용/예탁금 비율 20일 +0.5%p 이상', hit: '6번 중 2번', fls: '6번'},
      {key: 'b1', side: '매수', type: '민감형', c: C()[0], rule: '60일선보다 3% 이상 아래 + 개인 5일 순매수 상위 20% + 신용 5일 -1% 이하', hit: '7번 중 5번', fls: '11번'},
      {key: 'b3', side: '매수', type: '중간형', c: C()[5], rule: '15일 -7% 이상 하락 + 개인 5일 순매수 상위 20% + 신용 5일 -1% 이하', hit: '7번 중 3번', fls: '3번'},
      {key: 'b2', side: '매수', type: '엄격형', c: 'var(--color-ok)', rule: '3일 -7% 이상 급락 + 20일 저점 1% 이내 + 신용 5일 -1% 이하', hit: '7번 중 2번', fls: '1번'},
      {key: 'b4', side: '매수', type: '4일선 이격', c: '#f57c00', o: 2.5, rule: '저점 구간 표시(11/15 추가): 종가가 4일 평균보다 크게 아래 — 4일선 이격이 최근 3년 하위 5% 이내. 2008~2026 켜진 날의 48%가 3거래일 안에 실제 단기 저점(아무 날 8%), 5일 뒤 상승 64%(아무 날 54%). 켜진 날의 절반은 저점이 아니므로 매수 신호가 아니라 구간 표시', hit: '11번 중 11번', fls: '45번'}];
    const sigOf = r => SIGS.find(z => z.side === r.side && z.type === r.type);
    const alAll = dash.data('alarms').data.filter(inR).filter(r => num(r.kospi) != null && sigOf(r));
    const tb = document.querySelector('#sig-tbl tbody'); tb.replaceChildren();
    SIGS.forEach(a => {
      const tr = document.createElement('tr');
      const d26 = dash.data('alarms').data.filter(r => r.side === a.side && r.type === a.type && r.start === '시작' && String(r.date) >= '2026').map(r => md(r.date));
      [[a.side + ' ' + a.type, a.c], [a.rule], [d26.join(', ') || '—'], [a.hit, null, 1], [a.fls, null, 1]].forEach(([t, col, n]) => {
        const td = document.createElement('td'); if (n) td.className = 'rv-num';
        if (col) { const sw = document.createElement('i'); sw.className = 'rv-sigsw'; sw.style.background = col; sw.style.clipPath = a.side === '매도' ? 'polygon(0 0, 100% 0, 50% 100%)' : 'polygon(50% 0, 100% 100%, 0 100%)'; td.appendChild(sw); }
        td.appendChild(document.createTextNode(t)); tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    // 재진입 조합(헛신호 때 다시 사고팔기): 신호 표 2줄 + 지금 판단
    const reData = dash.data('reentry').data;
    const RE = [
      {key: 're_b', act: '재매수', side: '매수', c: REB, rule: '판 뒤(엄격형 매도·반등 실패 매도) RSI14 > 60이면 다시 산다', good: r => /^(상승 구간 중|20일 안 10%|큰 상승 직전)/.test(r.result), bad: r => /^헛신호/.test(r.result)},
      {key: 're_s', act: '반등 실패 매도', side: '매도', c: RES, rule: '산 뒤(엄격형 매수·재매수) 20거래일이 지나도 10일선 < 104일선이면 판다', good: r => /^(하락 구간 중|10% 이상 하락 앞|큰 하락 직전)/.test(r.result), bad: r => /^헛경보/.test(r.result)}];
    const reOf = r => RE.find(z => z.act === r.action);
    RE.forEach(a => {
      const evs = reData.filter(r => r.action === a.act), old = evs.filter(r => String(r.date) < '2026');
      const d26 = evs.filter(r => String(r.date) >= '2026').map(r => md(r.date));
      const tr = document.createElement('tr');
      [[a.act + '(재진입 조합)', a.c], [a.rule], [d26.join(', ') || '—'], ['맞은 방향 ' + old.filter(a.good).length + '/' + old.length + '번', null, 1], [old.filter(a.bad).length + '번', null, 1]].forEach(([t, col, n]) => {
        const td = document.createElement('td'); if (n) td.className = 'rv-num';
        if (col) { const sw = document.createElement('i'); sw.className = 'rv-sigsw'; sw.style.background = col; sw.style.clipPath = a.side === '매도' ? 'polygon(0 0, 100% 0, 50% 100%)' : 'polygon(50% 0, 100% 100%, 0 100%)'; td.appendChild(sw); }
        td.appendChild(document.createTextNode(t)); tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    // 2015~2024 최적화 매수 신호 1·2·3위(2026-10-26 탐색): 표 3줄
    const b3Data = dash.data('buy3').data.filter(r => num(r.kospi) != null);
    const BT = [1, 2, 3].map(k => { const r0 = b3Data.find(r => +r.rank === k) || {}; return {key: 'b3_' + k, rank: k, type: '최적화 ' + k + '위', c: B3C[k - 1], rule: r0.rule || '', note: r0.note || ''}; });
    const b3Of = r => BT[+r.rank - 1];
    BT.forEach(a => {
      const evs = b3Data.filter(r => +r.rank === a.rank && r.start === '시작'), old = evs.filter(r => String(r.date) < '2026');
      const big = new Set(old.map(r => (String(r.result).match(/큰 상승 직전\(([^→]+)→/) || [])[1]).filter(Boolean)).size;
      const good = old.filter(r => /^(큰 상승 직전|20일 안 10%|상승 구간 중)/.test(r.result)).length, bad = old.filter(r => /^헛신호/.test(r.result)).length;
      const d26 = evs.filter(r => String(r.date) >= '2026').map(r => md(r.date));
      const tr = document.createElement('tr');
      [['매수 ' + a.type + '(2015~24 최적화)', a.c], [a.rule + ' — ' + a.note], [d26.join(', ') || '—'], ['7번 중 ' + big + '번 · 맞은 방향 ' + good + '/' + old.length, null, 1], [bad + '번', null, 1]].forEach(([t, col, n]) => {
        const td = document.createElement('td'); if (n) td.className = 'rv-num';
        if (col) { const sw = document.createElement('i'); sw.className = 'rv-sigsw'; sw.style.background = col; sw.style.clipPath = 'polygon(50% 0, 100% 100%, 0 100%)'; td.appendChild(sw); }
        td.appendChild(document.createTextNode(t)); tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    // 2015~2024 최적화 매도 신호 1·2·3위: 표 3줄(보유 + 신호 뒤 현금 20일 기준으로 고른 것)
    const s3Data = dash.data('sell3').data.filter(r => num(r.kospi) != null);
    const ST3 = [1, 2, 3].map(k => { const r0 = s3Data.find(r => +r.rank === k) || {}; return {key: 's3_' + k, rank: k, type: '최적화 ' + k + '위', c: B3C[k - 1], rule: r0.rule || '', note: r0.note || ''}; });
    const s3Of = r => ST3[+r.rank - 1];
    ST3.forEach(a => {
      const evs = s3Data.filter(r => +r.rank === a.rank && r.start === '시작'), old = evs.filter(r => String(r.date) < '2026');
      const big = new Set(old.map(r => (String(r.result).match(/큰 하락 직전\(([^→]+)→/) || [])[1]).filter(Boolean)).size;
      const good = old.filter(r => /^(큰 하락 직전|10% 이상 하락 앞|하락 구간 중)/.test(r.result)).length, bad = old.filter(r => /^헛경보/.test(r.result)).length;
      const d26 = evs.filter(r => String(r.date) >= '2026').map(r => md(r.date));
      const tr = document.createElement('tr');
      [['매도 ' + a.type + '(2015~24 최적화)', a.c], [a.rule + ' — ' + a.note], [d26.join(', ') || '—'], ['6번 중 ' + big + '번 · 맞은 방향 ' + good + '/' + old.length, null, 1], [bad + '번', null, 1]].forEach(([t, col, n]) => {
        const td = document.createElement('td'); if (n) td.className = 'rv-num';
        if (col) { const sw = document.createElement('i'); sw.className = 'rv-sigsw'; sw.style.background = col; sw.style.clipPath = 'polygon(0 0, 100% 0, 50% 100%)'; td.appendChild(sw); }
        td.appendChild(document.createTextNode(t)); tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    const reNow = document.getElementById('re-now'), reLast = reData[reData.length - 1];
    if (reNow && reLast) reNow.textContent = '재진입 조합 지금 판단: ' + reLast.state + ' — ' + reLast.date + ' ' + reLast.action + '(' + reLast.reason + ') 뒤 ' + reLast.held_days + '거래일, 그동안 코스피 ' + d3.format('+.1f')(num(reLast.held_chg_pct)) + '%. 재매수·재매도는 전환을 확인한 뒤 따라가는 신호라 표의 큰 전환 직전 칸에는 대신 그 뒤 실제 흐름과 맞은 횟수(상승·하락 구간 중이거나 20일 안 10% 움직임, 2015~2025)를 적었다.';
    // legend: line toggles, then bars and events
    const lg = document.getElementById('all-legend'); lg.replaceChildren();
    const since = s => !s.count ? ' · 이 기간 자료 없음' : (P(s.first) - P(kFirst) > 20 * 864e5 ? ' · ' + yd(s.first) + '부터' : '');   // 첫날이 3주 넘게 늦게 시작하는 선만(미국 휴일 하루 차이는 표시 안 함)
    LINES.forEach(s => s.id === 'kospi' ? legendItem(lg, s.c, '코스피(기준축, 굵은 선)', {shape: 'thick'}) : legendItem(lg, s.c, (s.gaps ? `${s.n}(보도된 날만, ${s.count}일)` : (s.dash ? s.n + '(점선)' : s.n)) + since(s), {shape: s.gaps ? 'dot' : (s.dash ? 'dash' : 'line'), off: !s.on, toggle: () => { hidden.has(s.id) ? hidden.delete(s.id) : hidden.add(s.id); drawAll(); }}));
    SIGS.forEach(a => legendItem(lg, a.c, a.side + ' ' + a.type, {shape: a.side === '매도' ? 'tri' : 'triup', off: hidden.has(a.key), toggle: () => { hidden.has(a.key) ? hidden.delete(a.key) : hidden.add(a.key); drawAll(); }}));
    RE.forEach(a => legendItem(lg, a.c, a.act + '(재진입 조합)', {shape: a.side === '매도' ? 'tri' : 'triup', off: hidden.has(a.key), toggle: () => { hidden.has(a.key) ? hidden.delete(a.key) : hidden.add(a.key); drawAll(); }}));
    BT.filter(a => a.rank <= 2).forEach(a => legendItem(lg, a.c, '매수 ' + a.type + '(2015~24 최적화, 시작일만)', {shape: 'triup', off: hidden.has(a.key), toggle: () => { hidden.has(a.key) ? hidden.delete(a.key) : hidden.add(a.key); drawAll(); }}));
    ST3.filter(a => a.rank <= 2).forEach(a => legendItem(lg, a.c, '매도 ' + a.type + '(2015~24 최적화, 시작일만)', {shape: 'tri', off: hidden.has(a.key), toggle: () => { hidden.has(a.key) ? hidden.delete(a.key) : hidden.add(a.key); drawAll(); }}));
    legendItem(lg, C()[0], '미수 반대매매(막대)');
    legendItem(lg, 'var(--color-ok)', '큰 흐름 상승');
    legendItem(lg, CRIT, '큰 흐름 하락 · 비중 5%↑ · 신용 -2.5%↓');
    [['외국인', C()[0]], ['기관', C()[6]], ['개인', C()[7]]].forEach(([n, c]) => legendItem(lg, c, n + ' 순매수', {shape: 'line'}));
    legendItem(lg, '#e6b800', '외국인 선물 순매수(노란 점선, 조원 환산, 2024-10-02부터)', {shape: 'dash'});
    legendItem(lg, C()[4], '미수금 대비 %(짧은 선)', {shape: 'line'});
    legendItem(lg, C()[4], '담보비율 유지의무 면제 기간(코스피 칸 음영 · 반대매매 완화 조치)');
    legendItem(lg, C()[4], '반대매매 기준선(코스피 칸 · 직전 60거래일 최저 종가: 1선 +1% 점선 · 2선 실선 · 3선 −2% 촘촘한 점선)', {shape: 'dash'});
    legendItem(lg, C()[0], '해소 반영 평균(코스피 칸 파란 점선 · 추정) · 신용 평균은 오른쪽 글자만', {shape: 'dash'});
    legendItem(lg, C()[6], '월 미수 반대매매 일평균(점선 = 부분월)', {shape: 'line'});
    ['신용 한도','외부 변수','시장','레버리지'].forEach(c => legendItem(lg, EVC(c), '이벤트: ' + c, {shape: 'dot'}));

    const W = Math.max(300, box.clientWidth);
    const TOP = 24, PT = 16, GAP = 12, BOT = 22;
    const DK = ['combo', 'trend_champ', 'trend_champ_rules'].map(k => dash.data(k)); if (!drawAll.m || drawAll.m.k.some((o, i) => o !== DK[i])) drawAll.m = {k: DK, cm: champMap()};
    const CMAP = drawAll.m.cm, FITS = drawAll.m.f || (drawAll.m.f = stripFits(CMAP)), CONS = drawAll.m.c || (drawAll.m.c = consRows());
    let SL = BASE_STRIPS.map(([k, lab], i) => ({k, lab, ord: i}));
    if (tChamp && CMAP) SL = SL.concat(champRules().map((r, i) => ({k: 'y' + r.year, lab: String(r.year).slice(2) + '년 일치1위', ord: 10 + i})));
    SL = sortStrips(SL, FITS);
    const nStrip = SL.length + 1;
    const total = Math.min(1040, Math.max(820, Math.round((window.innerHeight || 800) * 1.1))) + Math.max(0, nStrip - 6) * 9;   // 2026-11-11: 코스피 칸을 넓히려고 전체 높이를 키움
    const panels = [
      {kind: 'over', title: '코스피 기준(가로선 1,000 단위) · 다른 선은 ' + nY0 + '~' + nY1 + '년 최저~최고를 코스피 최저~최고에 맞춤', w: 4.2},
      {kind: 'combo', title: '큰 흐름 비교 · 초록 = 상승(보유), 빨강 = 하락(현금) · ' + (tSort === 'base' ? '기본 순서' : {now: '현재 적합순(최근 60거래일)', year: '올해 적합순', all: '전체 기간순'}[tSort] + ' · 오른쪽 % = 그 기간 일치율') + ' · 각 줄 설명은 아래 표', w: 1.1 * nStrip / 6},
      {kind: 'liq', title: '미수 반대매매 억원(좌) · 미수금 대비 비중 %(우)', w: 1},
      {kind: 'chg', title: '신용융자 일간 증감률 % (금투협 원자료, 붉은 막대 = -2.5% 이하, 점선 = 과거 항복선 -9%)', w: 0.9},
      {kind: 'for', title: '투자자별 순매수 조원(KRX) · 노란 점선 = 외국인 선물(환산)', w: 1}
    ];
    const avail = total - TOP - BOT - panels.length * PT - (panels.length - 1) * GAP;
    const sw = d3.sum(panels, p => p.w);
    let yy = TOP;
    const KH = CONS ? Math.round(Math.max(24, Math.min(36, avail * panels[1].w / sw / nStrip * 2.6))) : 0;   // 맨 아래 12개 해 합의 줄 높이
    panels.forEach(p => { p.h = Math.round(avail * p.w / sw) + (p.kind === 'combo' && KH ? KH + 6 : 0); p.top = yy + PT; p.bot = p.top + p.h; yy = p.bot + GAP + (p.kind === 'over' ? 14 : 0); });   // 코스피 칸 아래 날짜 줄 자리 14px(11/24)
    const H = panels[panels.length - 1].bot + BOT;
    const svg = newSvg(box, W, H);

    // scales
    const P0 = panels[0], PC = panels[1], P1 = panels[2], P3 = panels[3], P2 = panels[4];
    PC.yL = d3.scaleLinear([0, 1], [PC.bot, PC.top]); PC.tL = []; PC.fL = f0;
    const ov = LINES.filter(s => s.on).flatMap(s => s.pts.map(p => p.v));
    // 매매 신호 표시 목록: 같은 날 같은 쪽(매도 ▼ 선 위 / 매수 ▲ 선 아래) 신호는 색(종류)별로 층층이 — 선에 가까운 쪽부터 민감 → 중간 → 엄격 → 재진입
    const alOn = alAll.filter(r => !hidden.has(sigOf(r).key));
    const reOn = reData.filter(inR).filter(r => reOf(r) && num(r.kospi) != null && !hidden.has(reOf(r).key));
    const b3On = b3Data.filter(inR).filter(r => b3Of(r) && !hidden.has(b3Of(r).key));
    const s3On = s3Data.filter(inR).filter(r => s3Of(r) && !hidden.has(s3Of(r).key));
    const MK = alOn.map(r => ({date: r.date, sell: r.side === '매도', c: sigOf(r).c, o: sigOf(r).o != null ? sigOf(r).o : SIGS.indexOf(sigOf(r)) % 3, kospi: num(r.kospi)}))
      .concat(reOn.map(r => ({date: r.date, sell: r.action === '반등 실패 매도' || r.action === '재매도', c: reOf(r).c, o: 3, kospi: num(r.kospi)})))
      .concat(b3On.filter(r => +r.rank <= 2 && r.start === '시작').map(r => ({date: r.date, sell: false, c: b3Of(r).c, o: 3 + +r.rank, kospi: num(r.kospi)})))   // 최적화 매수 1위(시작일만): 재진입 다음 층. 2·3위는 아래 표에만
      .concat(s3On.filter(r => +r.rank <= 2 && r.start === '시작').map(r => ({date: r.date, sell: true, c: s3Of(r).c, o: 3 + +r.rank, kospi: num(r.kospi)})));   // 최적화 매도 1위(시작일만). 2·3위는 아래 표에만
    let dS = 0, dB = 0;
    d3.group(MK, m => m.date + (m.sell ? 's' : 'b')).forEach(g => { g.sort((u, v) => u.o - v.o).forEach((m, k) => { m.k = k; }); if (g[0].sell) dS = Math.max(dS, g.length); else dB = Math.max(dB, g.length); });
    const LAYER = 11, MK0 = 11;                  // 선에서 첫 층까지, 층 사이 간격(px)
    const ovE = ov.length ? d3.extent(ov) : [kMin, kMax], ovR = (ovE[1] - ovE[0]) || 100, h0 = P0.bot - P0.top;
    const fT = Math.min(0.35, (dS ? MK0 + (dS - 1) * LAYER + 8 : 0) / h0), fB = Math.min(0.35, (dB ? MK0 + (dB - 1) * LAYER + 8 : 0) / h0), Sx = ovR / (1 - fT - fB);
    const padT = Math.max(ovR * 0.1, fT * Sx), padB = Math.max(ovR * 0.1, fB * Sx);   // 쌓인 신호가 칸 밖으로 나가지 않을 만큼 위아래 여유
    { const lo = ovE[0] - padB, hi = ovE[1] + padT, K = hi - lo >= 2000 ? 1000 : hi - lo >= 1000 ? 500 : 0;   // 2026-11-11: 코스피 축 눈금을 1,000 단위로(범위가 2,000 미만인 옛 기간은 500, 더 좁으면 자동)
      // 2026-11-14: 코스피 축은 보이는 기간의 코스피 최저~최고를 1,000 단위로 감싸고 위아래 1,000씩 여유(예: 4,000~5,000 안에서 움직이면 3,000~6,000, 1,000~2,000이면 1,000~3,000 — 아래는 1,000 밑으로 내리지 않음). 쌓인 신호 표시가 넘치면 그만큼 더 넓힌다
      const kLo = kAll.length ? d3.min(kAll) : lo, kHi = kAll.length ? d3.max(kAll) : hi;
      const d0 = Math.min(Math.max(1000, Math.floor(kLo / 1000) * 1000 - 1000), Math.max(0, Math.floor(lo / 1000) * 1000)), d1 = Math.max(Math.ceil(kHi / 1000) * 1000 + 1000, Math.ceil(hi / 1000) * 1000);
      P0.yL = d3.scaleLinear([d0, d1], [P0.bot, P0.top]); P0.tL = d3.range(d0, d1 + 500, 1000);
      P0.fL = f0; }
    const liqV = lq.map(r => num(r.liq_eok)).concat(mon.map(r => num(r.avg_eok))).filter(v => v != null);
    P1.yL = d3.scaleLinear([0, (d3.max(liqV) || 1) * 1.08], [P1.bot, P1.top]).nice(); P1.tL = P1.yL.ticks(3); P1.fL = f0;
    const ratV = lq.map(r => num(r.ratio_pct)).filter(v => v != null);
    P1.yR = d3.scaleLinear([0, (d3.max(ratV) || 1) * 1.1], [P1.bot, P1.top]).nice(); P1.tR = P1.yR.ticks(3); P1.fR = v => f0(v) + '%';
    // daily investor flows (KRX)
    const FL = [{k: 'foreign_jo', n: '외국인', c: C()[0], w: 2}, {k: 'inst_jo', n: '기관', c: C()[6], w: 1.3}, {k: 'indiv_jo', n: '개인', c: C()[7], w: 1.3}];
    const flAll = dash.data('flows_daily').data.filter(inR).sort((u, v) => u.date < v.date ? -1 : 1);
    const forRows = flAll;
    const fuAll = dash.data('fut_daily').data.filter(inR).filter(r => num(r.foreign_jo) != null).sort((u, v) => u.date < v.date ? -1 : 1);   // KOSPI200 futures, foreign, 조원 환산
    const fv = flAll.flatMap(r => FL.map(s => num(r[s.k]))).concat(fuAll.map(r => num(r.foreign_jo))).filter(v => v != null);
    P2.yL = d3.scaleLinear([Math.min(0, d3.min(fv) ?? 0) * 1.08, Math.max(0, d3.max(fv) ?? 1) * 1.08 || 1], [P2.bot, P2.top]).nice(); P2.tL = P2.yL.ticks(3); P2.fL = v => d3.format(',.1f')(v) + '조';

    const chgRows = cr.filter(r => num(r.chg_pct) != null);
    const cv = chgRows.map(r => num(r.chg_pct));
    P3.yL = d3.scaleLinear([Math.min(-10.5, d3.min(cv) ?? -1), Math.max(1, d3.max(cv) ?? 1)], [P3.bot, P3.top]).nice(); P3.tL = P3.yL.ticks(3); P3.fL = v => f0(v) + '%';
    const STRIPS = [['leg', '실제']].concat(SL.map(s => [s.k, s.lab]));
    const twFs = (s0, fs) => { const t = svg.append('text').attr('class', 'rv-tick').style('font-size', fs + 'px').text(s0); const w = t.node().getComputedTextLength(); t.remove(); return w; };
    const ml = Math.max(d3.max(panels, p => d3.max(p.tL, t => tw(svg, p.fL(t)))) + 10, d3.max(STRIPS, s => tw(svg, s[1])) + 12, KH ? Math.max(twFs(champN() + '개 해 합의', 11), twFs('초록 = 상승 비율', 9)) + 12 : 0);
    const LL_LAB = {'1선': '1선 주의', '2선': '2선 새 저점', '3선': '3선 대량 청산'};   // 반대매매 기준선 라벨(그래프 오른쪽 바깥, 11/20)
    const ceLabW = (() => { try { const c = dash.data('liq_lines'); if (c.status === 'ok' && c.data.length) return d3.max(c.data, r => twFs(LL_LAB[r.tier] + ' ' + f0(num(r.line)), 9)) + 12; } catch (e) {} return 0; })();
    const mr = Math.max(28, d3.max(P1.tR, t => tw(svg, P1.fR(t))) + 10, KH ? Math.max(twFs('100%', 10), twFs('−25%p', 9)) + 8 : 0, ceLabW);
    const x = tradeX(allMk.filter(inR).filter(r => num(r.kospi) != null).map(r => r.date).concat(cr.map(r => r.date), lq.map(r => r.date), flAll.map(r => r.date)), [ml, W - mr]);
    const dayW = x.step();
    const bw = Math.max(2, Math.min(14, dayW * 0.8));
    const lastBot = panels[panels.length - 1].bot;

    // events
    svg.append('g').selectAll('line').data(ev).join('line')
      .attr('x1', r => x(P(r.date))).attr('x2', r => x(P(r.date))).attr('y1', 18).attr('y2', lastBot)
      .style('stroke', r => EVC(r.category)).attr('stroke-dasharray', '2 4').attr('opacity', 0.5);
    svg.append('g').selectAll('circle').data(ev).join('circle')
      .attr('cx', r => x(P(r.date))).attr('cy', 12).attr('r', 4.5).style('fill', r => EVC(r.category));

    panels.forEach(p => {
      svg.append('text').attr('class', 'rv-ptitle').attr('x', ml).attr('y', p.top - 5).text(p.title);
      grid(svg, p.yL, p.tL, ml, W - mr);
      svg.append('g').selectAll('text').data(p.tL).join('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', d => p.yL(d)).attr('dy', '0.32em').attr('text-anchor', 'end').text(p.fL);
    });
    svg.append('g').selectAll('text').data(P1.tR).join('text').attr('class', 'rv-tick').attr('x', W - mr + 6).attr('y', d => P1.yR(d)).attr('dy', '0.32em').text(P1.fR);
    [P1, P3, P2].forEach(p => svg.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', p.yL(0)).attr('y2', p.yL(0)).style('stroke', 'var(--cds-chart-axis)'));

    // 담보비율 유지의무 면제(반대매매 완화) 기간 음영(11/8) + 반대매매 기준선(11/20 검증): 코스피 칸에만
    try {
      const rlD = dash.data('relief'), llD = dash.data('liq_lines'), lhD = dash.data('liq_hist');
      if (rlD.status === 'ok') rlD.data.forEach(r => { const s = P(String(r.start)), e = P(String(r.end)); if (!s || !e || e < a || s > b) return;
        const x0 = x(s < a ? a : s), x1 = x(e > b ? b : e);
        svg.append('rect').attr('x', x0).attr('width', Math.max(1, x1 - x0)).attr('y', P0.top).attr('height', P0.bot - P0.top).style('fill', C()[4]).attr('opacity', 0.12);
        svg.append('text').attr('class', 'rv-tick').attr('x', x0 + 3).attr('y', P0.top + 10).style('font-size', '9px').text('담보비율 면제 ' + String(r.start).slice(5) + '~'); });
      const dom = P0.yL.domain(), chD = dash.data('credit_hist'), okD = d => d.status === 'ok' && d.data.length;
      const stepL = (rows, k, da, op, sw, col) => svg.append('path').datum(rows.filter(inR)).attr('fill', 'none').style('stroke', col).style('stroke-width', sw + 'px').attr('stroke-dasharray', da).attr('opacity', op)
        .attr('d', d3.line().defined(p => p[k] >= dom[0] && p[k] <= dom[1]).curve(d3.curveStepAfter).x(p => x(P(p.date))).y(p => P0.yL(p[k])));
      if (okD(lhD)) [['l1', '5 3', 0.8, 1.2], ['l2', null, 0.9, 1.4], ['l3', '1.5 3', 0.95, 1.8]].forEach(a => stepL(lhD.data, ...a, C()[4]));   // 기준선 = 그 전 60거래일 최저 종가 × 1.01·1·0.98
      if (okD(chD)) [['cc', '9 3 2 3', 0.85, 1.5]].forEach(a => stepL(chD.data, ...a, C()[0]));   // 신용 평균·해소 반영 평균(11/20)
      const cl = okD(chD) ? chD.data[chD.data.length - 1] : {};
      const ceRows = (okD(llD) ? llD.data.map(r => [LL_LAB[r.tier], r.line, C()[4]]) : []).concat([['신용 평균', cl.ca, C()[0]], ['해소 반영', cl.cc, C()[0]]]).map(([l, v, c]) => ({lab: l + ' ' + f0(num(v)), v: num(v), c})).filter(r => r.v != null && r.v >= dom[0] && r.v <= dom[1]).map(r => ({...r, y: P0.yL(r.v), ty: P0.yL(r.v)}));
      ceRows.sort((p, q) => p.y - q.y); for (let i = 1; i < ceRows.length; i++) if (ceRows[i].ty - ceRows[i - 1].ty < 11) ceRows[i].ty = ceRows[i - 1].ty + 11;   // 라벨 겹침 방지
      ceRows.forEach(r => svg.append('text').attr('class', 'rv-tick').attr('x', W - mr + 4).attr('y', r.ty).attr('dy', '0.32em').attr('text-anchor', 'start').style('font-size', '9px').style('fill', r.c).text(r.lab));   // 오른쪽 바깥 글자
    } catch (e) {}
    // big-trend strips: actual zigzag leg vs combo state
    const cb = dash.data('combo').data.filter(inR);
    const sClip = 'rvsc' + Math.random().toString(36).slice(2, 8);   // 비교 줄·합의 줄 자르는 틀(확대했을 때 양끝 칸이 이름·% 글자를 덮지 않게)
    svg.append('defs').append('clipPath').attr('id', sClip).append('rect').attr('x', ml).attr('y', PC.top - 2).attr('width', Math.max(0, W - mr - ml)).attr('height', PC.bot - PC.top + 4);
    const SC = v => num(v) === 1 ? 'var(--color-ok)' : (num(v) === -1 ? CRIT : 'transparent');
    const SB = PC.bot - (KH ? KH + 6 : 0), hC = (SB - PC.top) / STRIPS.length;   // SB = 비교 줄 아래 끝(그 아래 12개 해 합의 줄)
    STRIPS.map(([k, lab], i) => [k, PC.top + i * hC + (i ? 1 : 0), PC.top + (i + 1) * hC - (i < STRIPS.length - 1 ? 1 : 0), lab]).forEach(([k, y0, y1, lab]) => {
      const runs = []; cb.forEach((r, i) => { const f = SC(k === 'leg' ? r[k] : stripVal(r, k, CMAP)), u = runs[runs.length - 1]; if (u && u.f === f) u.j = i; else runs.push({f, i, j: i}); });   // 같은 색이 이어지는 날은 한 칸으로 묶는다(11/16, 다시 그리기 빠르게)
      const xd = i => x(P(cb[i].date));
      svg.append('g').attr('clip-path', 'url(#' + sClip + ')').selectAll('rect').data(runs.filter(u => u.f !== 'transparent')).join('rect')   // 다음 거래일까지 채움(금투협만 있는 휴장일 칸에 틈이 생기지 않게)
        .attr('x', u => xd(u.i) - dayW / 2).attr('width', u => (u.j + 1 < cb.length ? xd(u.j + 1) : xd(u.j) + dayW) - xd(u.i) + 0.5).attr('y', y0).attr('height', Math.max(1, y1 - y0))
        .style('fill', u => u.f).attr('opacity', 0.75);
      if (k !== 'leg' && tSort !== 'base' && FITS[k] && FITS[k][SORTKEY[tSort]] != null)
        svg.append('text').attr('class', 'rv-tick').attr('x', W - mr + 4).attr('y', (y0 + y1) / 2).attr('dy', '0.32em').style('font-size', Math.max(8, Math.min(10, hC - 2)) + 'px').text(f0(FITS[k][SORTKEY[tSort]]) + '%');
      svg.append('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', (y0 + y1) / 2).attr('dy', '0.32em').attr('text-anchor', 'end').style('font-size', Math.max(8, Math.min(11, hC - 2)) + 'px').text(lab);
    });
    // N개 해 합의 줄: 그날 그해 1위 줄들 중 상승 줄 비율(초록, 아래부터)·하락 줄 비율(빨강, 위부터). 점선 = 절반. 오른쪽 = 보이는 기간 마지막 날 상승 비율과 전 거래일 대비 변화
    if (KH) {
      const ky0 = SB + 6, ky1 = PC.bot, kh = ky1 - ky0, kM = (ky0 + ky1) / 2;
      const kr = cb.map((r, i) => ({r, i, c: CONS.get(String(r.date))})).filter(o => o.c && o.c.n);
      const kx = o => x(P(o.r.date)) - dayW / 2, kw = o => (o.i + 1 < cb.length ? x(P(cb[o.i + 1].date)) - x(P(o.r.date)) : dayW) + 0.5;
      const kp = kr.map(o => ({x0: kx(o), x1: kx(o) + kw(o) - 0.5, u: kh * o.c.up / o.c.n, d: kh * o.c.dn / o.c.n}));
      if (kp.length) {   // 계단 면 두 장(이음매 없이): 초록 = 아래에서 상승 비율만큼, 빨강 = 위에서 하락 비율만큼
        const r1 = v => Math.round(v * 10) / 10;
        const area = (base, sg, key) => 'M' + r1(kp[0].x0) + ',' + r1(base) + kp.map(p => 'L' + r1(p.x0) + ',' + r1(base + sg * p[key]) + 'L' + r1(p.x1) + ',' + r1(base + sg * p[key])).join('') + 'L' + r1(kp[kp.length - 1].x1) + ',' + r1(base) + 'Z';
        svg.append('path').attr('clip-path', 'url(#' + sClip + ')').attr('d', area(ky1, -1, 'u')).style('fill', 'var(--color-ok)').attr('opacity', 0.75);
        svg.append('path').attr('clip-path', 'url(#' + sClip + ')').attr('d', area(ky0, 1, 'd')).style('fill', CRIT).attr('opacity', 0.75);
      }
      svg.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', kM).attr('y2', kM).style('stroke', 'var(--color-panel)').attr('stroke-width', 1).attr('stroke-dasharray', '3 3');
      svg.append('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', kM - 6).attr('dy', '0.32em').attr('text-anchor', 'end').style('font-size', '11px').style('fill', 'var(--color-fg)').text(champN() + '개 해 합의');
      svg.append('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', kM + 7).attr('dy', '0.32em').attr('text-anchor', 'end').style('font-size', '9px').text('초록 = 상승 비율');
      const kl = kr.length ? kr[kr.length - 1].c : null;
      if (kl) {
        svg.append('text').attr('class', 'rv-tick').attr('x', W - mr + 4).attr('y', kM - 6).attr('dy', '0.32em').style('font-size', '10px').style('fill', 'var(--color-fg)').text(f0(kl.pct) + '%');
        if (kl.p1 && kl.p1.pct != null) { const dp = kl.pct - kl.p1.pct;
          svg.append('text').attr('class', 'rv-tick').attr('x', W - mr + 4).attr('y', kM + 7).attr('dy', '0.32em').style('font-size', '9px').style('fill', dp > 0 ? 'var(--color-ok)' : (dp < 0 ? CRIT : 'var(--color-fg-muted)')).text(consPm(dp) + '%p'); }
      }
    }

    // overlay lines
    LINES.filter(s => s.on).sort((u, v) => (v.id === 'kospi') - (u.id === 'kospi')).forEach(s => {
      if (s.gaps) {
        // every trading day in range; days without a value break the line
        const full = allMk.filter(inR).filter(r => num(r.kospi) != null || num(r[s.k]) != null).sort((u, v) => u.date < v.date ? -1 : 1)
          .map(r => ({date: r.date, v: num(r[s.k]) == null ? null : s.map(num(r[s.k]))}));
        svg.append('path').datum(full).attr('fill', 'none').style('stroke', s.c).style('stroke-width', (/^(credit|cr_|deposit)/.test(s.id) ? 0.75 : 1.5) + 'px').attr('stroke-linecap', 'round').attr('stroke-linejoin', 'round')
          .attr('d', d3.line().defined(p => p.v != null).x(p => x(P(p.date))).y(p => P0.yL(p.v)));
        svg.append('g').selectAll('circle').data(s.pts).join('circle').attr('cx', p => x(P(p.date))).attr('cy', p => P0.yL(p.v)).attr('r', 3).style('fill', s.c);
        return;
      }
      svg.append('path').datum(s.pts).attr('fill', 'none').style('stroke', s.c).style('stroke-width', (s.id === 'kospi' ? 4 : /^(credit|cr_|deposit)/.test(s.id) ? 0.75 : 1.5) + 'px')   // 신용·예탁금 선은 절반 굵기(11/20) — 굵기는 style 로 지정(대시보드 기본 선 굵기에 덮이지 않게)
        .attr('stroke-dasharray', s.dash || null).attr('stroke-linecap', s.dash ? 'butt' : 'round').attr('stroke-linejoin', 'round')
        .attr('d', d3.line(p => x(P(p.date)), p => P0.yL(p.v)));
      if (s.pts.length < 60) svg.append('g').selectAll('circle').data(s.pts).join('circle').attr('cx', p => x(P(p.date))).attr('cy', p => P0.yL(p.v)).attr('r', 2.2).style('fill', s.c);
    });

    // signal markers: 같은 날 같은 쪽 신호는 색별로 층층이(위 MK 목록)
    svg.append('g').selectAll('path').data(MK).join('path')
      .attr('d', d3.symbol(d3.symbolTriangle, 64))
      .attr('transform', m => `translate(${x(P(m.date))},${P0.yL(m.kospi) + (m.sell ? -1 : 1) * (MK0 + m.k * LAYER)})` + (m.sell ? ' rotate(180)' : ''))
      .style('fill', m => m.c).style('stroke', 'var(--color-panel)').attr('stroke-width', 1);

    if (window.rvLabSig) window.rvLabSig(svg, d => x(P(d)), P0, mk);   // 연구소 통과 신호: 원 = 조건일, 아래 반원 = 매수일, 위 반원 = 매도일(files/relief.js)

    // reverse-trading bars, monthly step, ratio dots
    const lqDays = liqRows().filter(r => num(r.liq_eok) != null).map(r => r.date);
    const mx = r => { const dd = lqDays.filter(d => d.startsWith(r.month)); if (!dd.length) return x.monthSpan(r.month) || [0, 0]; return [x(P(dd[0])) - dayW / 2, x(P(dd[dd.length - 1])) + dayW / 2]; };
    const monV = mon.filter(r => num(r.avg_eok) != null);
    svg.append('g').selectAll('path').data(monV).join('path').attr('fill', 'none')
      .style('stroke', C()[6]).attr('stroke-width', 2.5).attr('stroke-linecap', r => r.partial ? 'butt' : 'round')
      .attr('stroke-dasharray', r => r.partial ? '5 3' : null).attr('opacity', r => r.partial ? 0.75 : 1)
      .attr('d', r => { const [s, e] = mx(r); return `M${s + 1},${P1.yL(num(r.avg_eok))}H${e - 1}`; });
    monV.filter(r => r.partial).forEach(r => { const t = (+r.month.slice(5)) + '월 일평균(점선): ' + r.partial; if (tw(svg, P1.title) + tw(svg, t) + 24 <= W - ml - mr) svg.append('text').attr('class', 'rv-tick').attr('x', W - mr).attr('y', P1.top - 5).attr('text-anchor', 'end').text(t); });
    const lqb = lq.filter(r => num(r.liq_eok) != null);
    svg.append('g').selectAll('rect').data(lqb).join('rect')
      .attr('x', r => x(P(r.date)) - bw / 2).attr('width', bw).attr('y', r => P1.yL(num(r.liq_eok))).attr('height', r => Math.max(1, P1.yL(0) - P1.yL(num(r.liq_eok))))
      .attr('rx', Math.min(3, bw / 2)).style('fill', r => (num(r.ratio_pct) ?? 0) >= 5 ? CRIT : C()[0]);
    if (window.rvLiqNow) window.rvLiqNow(svg, d => x(P(d)), P1, bw);   // 반대매매 예정치(확정치 나오기 전 날만, files/liqnow.js)
    const tickW = Math.max(6, Math.min(16, bw + 4));
    svg.append('g').selectAll('line').data(lq.filter(r => num(r.ratio_pct) != null)).join('line')
      .attr('x1', r => x(P(r.date)) - tickW / 2).attr('x2', r => x(P(r.date)) + tickW / 2)
      .attr('y1', r => P1.yR(num(r.ratio_pct))).attr('y2', r => P1.yR(num(r.ratio_pct)))
      .style('stroke', C()[4]).attr('stroke-width', 2).attr('stroke-linecap', 'round');

    // credit daily change
    svg.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', P3.yL(-9)).attr('y2', P3.yL(-9)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
    svg.append('g').selectAll('rect').data(chgRows).join('rect')
      .attr('x', r => x(P(r.date)) - bw / 2).attr('width', bw)
      .attr('y', r => Math.min(P3.yL(num(r.chg_pct)), P3.yL(0))).attr('height', r => Math.max(1, Math.abs(P3.yL(num(r.chg_pct)) - P3.yL(0))))
      .attr('rx', Math.min(2, bw / 2)).style('fill', r => num(r.chg_pct) <= -2.5 ? CRIT : (num(r.chg_pct) < 0 ? C()[0] : MUTED));
    // foreign flows
    FL.slice().reverse().forEach(s => svg.append('path').datum(flAll.filter(r => num(r[s.k]) != null)).attr('fill', 'none').style('stroke', s.c).attr('stroke-width', s.w)
      .attr('stroke-linecap', 'round').attr('stroke-linejoin', 'round').attr('opacity', s.k === 'foreign_jo' ? 1 : 0.8)
      .attr('d', d3.line(r => x(P(r.date)), r => P2.yL(num(r[s.k])))));
    svg.append('path').datum(fuAll).attr('fill', 'none').style('stroke', '#e6b800').attr('stroke-width', 1.5).attr('stroke-dasharray', '4 3')
      .attr('d', d3.line(r => x(P(r.date)), r => P2.yL(num(r.foreign_jo))));

    // x axis
    const nDays = new Set(allMk.filter(inR).map(r => r.date)).size, mSpan = nDays / 21, dayAx = nDays <= 45;
    const xT = fitTicks(svg, dayAx ? x.dayTicks(W < 520 ? 5 : 2) : x.monthTicks(W < 520 ? (mSpan > 14 ? 6 : mSpan > 7 ? 2 : 1) : W < 900 ? (mSpan > 14 ? 2 : 1) : 1), d => x(d),
      d => dayAx ? (d.getUTCMonth() + 1) + '/' + d.getUTCDate() : mlab(d), ml, true);
    svg.append('g').selectAll('text').data(xT).join('text').attr('class', 'rv-tick').attr('x', o => o.px).attr('y', H - 6).attr('text-anchor', o => o.st ? 'start' : 'middle').text(o => o.lab);
    svg.append('g').selectAll('text').data(xT).join('text').attr('class', 'rv-tick').attr('x', o => o.px).attr('y', P0.bot + 13).attr('text-anchor', o => o.st ? 'start' : 'middle').text(o => o.lab);   // 코스피 칸 바로 밑 날짜(11/24 사용자 요청 — 아래 날짜는 화면 밖이라)

    // hover
    const dates = Array.from(new Set([...mk, ...cr, ...lq, ...ev, ...flAll].map(r => r.date))).sort();
    const byD = rows => { const m = new Map(rows.map(r => [r.date, r])); return d => m.get(d); };
    const gq = byD(lq), gm = byD(mk), repSet = repDates();
    const tip = tipBox(box);
    const rule = svg.append('line').attr('y1', 18).attr('y2', lastBot).style('stroke', 'var(--cds-chart-reference)').attr('opacity', 0);
    const focus = svg.append('g');
    const showAt = (px, py) => {                 // 마우스는 움직일 때, 터치는 한 번 터치할 때(2026-11-16)
        if (!dates.length) return false;
        const t = x.invert(px);
        const d = dates.reduce((best, s) => Math.abs(P(s) - t) < Math.abs(P(best) - t) ? s : best, dates[0]);
        rule.attr('x1', x(P(d))).attr('x2', x(P(d))).attr('opacity', 1);
        const lines = [], dots = [];
        const rp = repSet.has(d) ? ' (보도치)' : '';
        LINES.filter(s => s.on).forEach(s => { const p = s.pts.find(q => q.date === d); if (p) { lines.push([s.c, s.n + ' ', s.fmt(p.raw) + (s.id === 'kospi' ? rp : '')]); dots.push({c: s.c, y: P0.yL(p.v)}); } });
        ['매도', '매수'].forEach(side => {
          const g = alOn.filter(r => r.date === d && r.side === side).sort((u, v) => SIGS.indexOf(sigOf(u)) - SIGS.indexOf(sigOf(v)));
          if (!g.length) return;
          lines.push([sigOf(g[0]).c, side + ' 신호 ', g.map(r => r.type).join('·') + (g.some(r => r.start === '시작') ? ' 켜짐(시작)' : ' 켜짐')]);
          g.forEach(r => lines.push([sigOf(r).c, '', r.rule]));
          const r0 = g[0];
          if (side === '매도' && num(r0.dn20) != null) lines.push([null, '이후 20거래일 최저 ', d3.format('+.1f')(num(r0.dn20)) + '%']);
          if (side === '매수' && num(r0.up20) != null) lines.push([null, '이후 20거래일 최고 ', d3.format('+.1f')(num(r0.up20)) + '% (최저 ' + d3.format('+.1f')(num(r0.dn20)) + '%)']);
          lines.push([null, '', r0.result]);
        });
        reOn.filter(r => r.date === d).forEach(r => { const a = reOf(r);
          lines.push([a.c, a.act + '(재진입 조합) ', r.reason]); lines.push([a.c, '', a.rule]);
          if (num(r.up20) != null) lines.push([null, '이후 20거래일 ', '최고 ' + d3.format('+.1f')(num(r.up20)) + '% · 최저 ' + d3.format('+.1f')(num(r.dn20)) + '%']);
          lines.push([null, '', r.result]); });
        b3On.filter(r => r.date === d && +r.rank <= 2).forEach(r => { const a = b3Of(r);
          lines.push([a.c, '매수 ' + a.type + '(2015~24 최적화) ', (r.start === '시작' ? '켜짐(시작)' : '켜짐')]); lines.push([a.c, '', a.rule]);
          if (num(r.up20) != null) lines.push([null, '이후 20거래일 ', '최고 ' + d3.format('+.1f')(num(r.up20)) + '% · 최저 ' + d3.format('+.1f')(num(r.dn20)) + '%']);
          lines.push([null, '', r.result]); });
        s3On.filter(r => r.date === d && +r.rank <= 2).forEach(r => { const a = s3Of(r);
          lines.push([a.c, '매도 ' + a.type + '(2015~24 최적화) ', (r.start === '시작' ? '켜짐(시작)' : '켜짐')]); lines.push([a.c, '', a.rule]);
          if (num(r.dn20) != null) lines.push([null, '이후 20거래일 ', '최저 ' + d3.format('+.1f')(num(r.dn20)) + '% · 최고 ' + d3.format('+.1f')(num(r.up20)) + '%']);
          lines.push([null, '', r.result]); });
        const reS = reData.filter(r => String(r.date) <= d).pop();
        lines.push([reS && reS.state === '현금' ? RES : REB, '재진입 조합 판단 ', reS ? reS.state : '보유']);
        const m = gm(d), q = gq(d);
        if (m && num(m.kospi_chg_pct) != null) lines.push([null, '코스피 등락 ', d3.format('+.2f')(num(m.kospi_chg_pct)) + '%' + rp]);
        if (rp) lines.push([null, '', REP_TXT]);
        const cq = cr.find(r => r.date === d);
        if (cq && num(cq.chg_pct) != null) lines.push([null, '신용 일간 증감 ', d3.format('+.2f')(num(cq.chg_pct)) + '%']);
        if (q && num(q.liq_eok) != null) lines.push([C()[0], '미수 반대매매 ', f1(num(q.liq_eok)) + '억원']);
        if (q && num(q.ratio_pct) != null) lines.push([C()[4], '비중(당일 미수 반대매매 ÷ 전일 미수금) ', f1(num(q.ratio_pct)) + '%']);
        if (q && num(q.misu_eok) != null) lines.push([null, '미수금 ', f0(num(q.misu_eok)) + '억원']);
        if (!q || num(q.liq_eok) == null) { const e = window.rvLiqNowRows ? window.rvLiqNowRows().find(r => r.d === d) : null;   // 반대매매 예정치(확정치가 아직 없는 날만, files/liqnow.js)
          if (e) lines.push([C()[0], '미수 반대매매 예정치(추정) ', f0(e.p) + '억원' + (e.lo != null ? ' · 80% 범위 ' + f0(e.lo) + '~' + f0(e.hi) + '억' : '') + ' — 확정치는 다음 거래일 15시쯤']); }
        // 큰 흐름 비교(실제 큰 흐름·조합·12개 해 합의·정렬 1위 줄)는 상세 상자에 넣지 않는다(11/24 사용자 요청: 정보가 너무 많음 — 그래프 줄로만 본다)
        const fq = flAll.find(r => r.date === d);
        if (fq) FL.forEach(s => lines.push([s.c, s.n + ' 순매수 ', d3.format('+,.2f')(num(fq[s.k])) + '조원']));
        const uq = fuAll.find(r => r.date === d);
        const lq2 = dash.data('etf_lev').data.find(r => r.date === d);
        if (lq2 && num(lq2.flow_eok) != null) lines.push([null, '레버리지 ETF 자금 유출입(설정·환매) ', d3.format('+,.0f')(num(lq2.flow_eok)) + '억원']);
        if (lq2 && num(lq2.indiv_eok) != null) lines.push([null, '레버리지 ETF 순매수 ', ['개인', 'indiv_eok', '외국인', 'foreign_eok', '기관', 'inst_eok'].reduce((a, v, i, arr) => i % 2 ? a : a.concat(v + ' ' + d3.format('+,.1f')(num(lq2[arr[i + 1]])) + '억'), []).join(' · ')]);
        if (uq) lines.push(['#e6b800', '외국인 선물 순매수 ', d3.format('+,')(num(uq.foreign_ct)) + '계약 (≈' + d3.format('+,.2f')(num(uq.foreign_jo)) + '조원)']);
        const mr2 = mon.find(r => d.startsWith(r.month));
        if (mr2) {
          if (num(mr2.avg_eok) != null) lines.push([C()[6], (+mr2.month.slice(5)) + '월' + (mr2.partial ? '(' + mr2.partial + ')' : '') + ' 미수 반대매매 일평균 ', f0(num(mr2.avg_eok)) + '억원']);
          if (num(mr2.foreign_jo) != null) lines.push([null, (+mr2.month.slice(5)) + '월 외국인 ', d3.format('+,.2f')(num(mr2.foreign_jo)) + '조원']);

        }
        ev.filter(r => r.date === d).forEach(r => { lines.push([EVC(r.category), r.category + ': ', r.event.length > 34 ? r.event.slice(0, 34) + '…' : r.event]); if (r.us_date) lines.push([null, '', '미국 현지 ' + md(r.us_date) + ' → 한국 반영 ' + md(r.date)]); });
        focus.selectAll('circle').data(dots).join('circle').attr('cx', x(P(d))).attr('cy', o => o.y).attr('r', 4.5).style('fill', o => o.c).style('stroke', 'var(--color-panel)').attr('stroke-width', 1.5);
        showTip(tip, box, px, py, ymd(d), lines); return true;
      };
    const hideAt = () => { tip.hidden = true; rule.attr('opacity', 0); focus.selectAll('circle').remove(); };
    box._rvShow = showAt; box._rvHide = hideAt; box._rvPlot = [ml, W - mr];
    svg.append('rect').attr('x', ml).attr('width', W - mr - ml + Math.min(8, mr)).attr('y', 0).attr('height', lastBot).attr('fill', 'transparent')   // a few px past the last day so it can be hovered
      .on('pointermove', e => { if (e.pointerType === 'touch') return; const [px, py] = d3.pointer(e, box); showAt(px, py); })
      .on('pointerleave', e => { if (e.pointerType !== 'touch') hideAt(); });
    box.style.minHeight = H + 'px';
  }

  function drawScores(){
    const box = document.getElementById('score-chart'); if (!gate(box, ['ind_scores'])) return;
    const rows = dash.data('ind_scores').data.filter(r => r.date).sort((a, b) => a.date < b.date ? -1 : 1);
    const lg = document.getElementById('score-legend'); lg.replaceChildren();
    [['코스피', C()[1]], ['매매 점수', C()[0]], ['위험 점수', CRIT]].forEach(([n, c]) => { const s = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'rv-sw'; sw.style.background = c; sw.style.height = '3px'; s.append(sw, document.createTextNode(n)); lg.appendChild(s); });
    const W = Math.max(300, box.clientWidth), H = 380, T = 18, G = 14, B = 22;
    const svg = newSvg(box, W, H);
    const ph = [(H - T - B - 2 * G - 3 * 14) * 0.4, (H - T - B - 2 * G - 3 * 14) * 0.3, (H - T - B - 2 * G - 3 * 14) * 0.3];
    let y0 = T; const pans = ph.map(hh => { const p = {top: y0 + 14, bot: y0 + 14 + hh}; y0 = p.bot + G; return p; });
    const kv = rows.map(r => num(r.kospi)).filter(v => v != null);
    const yK = d3.scaleLinear(d3.extent(kv), [pans[0].bot, pans[0].top]).nice();
    const yT = d3.scaleLinear([-100, 100], [pans[1].bot, pans[1].top]);
    const yR = d3.scaleLinear([0, 100], [pans[2].bot, pans[2].top]);
    const ys = [[yK, yK.ticks(3), f0, '코스피'], [yT, [-100, -30, 0, 30, 100], f0, '매매 점수'], [yR, [0, 70, 100], f0, '위험 점수']];
    const ml = d3.max(ys, ([s, t, f]) => d3.max(t, v => tw(svg, f(v)))) + 10;
    const x = tradeX(rows.map(r => r.date), [ml, W - 10]);
    ys.forEach(([s, t, f, title], i) => {
      grid(svg, s, t, ml, W - 10);
      svg.append('g').selectAll('text').data(t).join('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', d => s(d)).attr('dy', '0.32em').attr('text-anchor', 'end').text(f);
      svg.append('text').attr('class', 'rv-ptitle').attr('x', ml).attr('y', pans[i].top - 4).text(title);
    });
    [[yT, 30], [yT, -30], [yR, 70]].forEach(([s, v]) => svg.append('line').attr('x1', ml).attr('x2', W - 10).attr('y1', s(v)).attr('y2', s(v)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3'));
    const line = (k, s, c, w) => svg.append('path').datum(rows.filter(r => num(r[k]) != null)).attr('fill', 'none').style('stroke', c).attr('stroke-width', w).attr('stroke-linejoin', 'round').attr('d', d3.line(r => x(P(r.date)), r => s(num(r[k]))));
    line('kospi', yK, C()[1], 2); line('trade_score', yT, C()[0], 1.6); line('risk_score', yR, CRIT, 1.6);
    svg.append('g').selectAll('text').data(x.monthTicks(W < 520 ? 2 : 1)).join('text').attr('class', 'rv-tick').attr('x', d => x(d)).attr('y', H - 6).attr('text-anchor', 'middle').text(d => (d.getUTCMonth() + 1) + '월');
    const tip = tipBox(box); const rule = svg.append('line').attr('y1', pans[0].top).attr('y2', pans[2].bot).style('stroke', 'var(--cds-chart-reference)').attr('opacity', 0);
    const bis = d3.bisector(r => P(r.date)).center;
    svg.append('rect').attr('x', ml).attr('width', W - 10 - ml).attr('y', 0).attr('height', H - B).attr('fill', 'transparent')
      .on('mousemove', e => { const [px, py] = d3.pointer(e, box); const r = rows[bis(rows, x.invert(px))]; rule.attr('x1', x(P(r.date))).attr('x2', x(P(r.date))).attr('opacity', 1);
        showTip(tip, box, px, py, String(r.date), [[C()[1], '코스피 ', num(r.kospi) == null ? '—' : f2(num(r.kospi)) + (/보도치/.test(r.kospi_basis || '') ? ' (보도치)' : '')], [C()[0], '매매 점수 ', num(r.trade_score) == null ? '—' : d3.format('+.1f')(num(r.trade_score))], [CRIT, '위험 점수 ', num(r.risk_score) == null ? '—' : f1(num(r.risk_score))]]); })
      .on('mouseleave', () => { tip.hidden = true; rule.attr('opacity', 0); });
  }

  function drawQuant(){
    const box = document.getElementById('q-chart'); if (!gate(box, ['q_daily'])) return;
    const [qa, qb] = RANGES[qper];
    const rows = dash.data('q_daily').data.filter(r => r.date && String(r.date) >= qa && String(r.date) <= qb).sort((a, b) => a.date < b.date ? -1 : 1);
    const RC = {'상승 추세': 'var(--color-ok)', '하락 추세': CRIT, '고변동 청산': C()[4], '횡보': MUTED};
    { const el = document.getElementById('q-per'); if (el && !el.children.length) PERIODS.forEach(([k, y]) => {
        const b = document.createElement('button'); b.type = 'button'; b.dataset.r = k; b.setAttribute('aria-label', y + '~' + (y + 1));
        const yy = document.createElement('span'); yy.className = 'rv-yy'; yy.textContent = '20';
        b.append(yy, document.createTextNode(String(y).slice(2) + '~' + String(y + 1).slice(2)));
        b.addEventListener('click', () => { if (qper !== k) { qper = k; drawQuant(); } }); el.appendChild(b); });
      document.querySelectorAll('#q-per button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.r === qper))); }
    if (!rows.length) return;
    const lg = document.getElementById('q-legend'); lg.replaceChildren();
    const li = (c, n, round) => { const s = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'rv-sw'; sw.style.background = c; if (round) sw.style.borderRadius = '50%'; s.append(sw, document.createTextNode(n)); lg.appendChild(s); };
    Object.entries(RC).forEach(([n, c]) => li(c, '국면: ' + n)); li(C()[1], '코스피'); li(C()[0], '10일 상승 확률(부스팅, 처음 보는 해 예측)'); li(C()[3], '5일 내 급락·청산 확률(부스팅)');
    const W = Math.max(300, box.clientWidth), H = 360, B = 22;
    const svg = newSvg(box, W, H);
    const p1 = {top: 30, bot: 210}, p2 = {top: 248, bot: H - B - 8};
    const kv = rows.map(r => num(r.kospi)).filter(v => v != null);
    const yK = d3.scaleLinear(d3.extent(kv), [p1.bot, p1.top]).nice(); const yP = d3.scaleLinear([0, 1], [p2.bot, p2.top]);
    const tK = yK.ticks(4), tP = [0, 0.5, 1];
    const ml = Math.max(d3.max(tK, v => tw(svg, f0(v))), d3.max(tP, v => tw(svg, d3.format('.0%')(v)))) + 10;
    const x = tradeX(rows.map(r => r.date), [ml, W - 10]);
    const dW = x.step();
    // regime bands
    svg.append('g').selectAll('rect').data(rows.filter(r => RC[r.regime])).join('rect')
      .attr('x', r => x(P(r.date)) - dW / 2).attr('width', dW + 0.5).attr('y', p1.top).attr('height', p1.bot - p1.top)
      .style('fill', r => RC[r.regime]).attr('opacity', 0.12);
    [[yK, tK, f0, p1, '코스피 · 국면'], [yP, tP, d3.format('.0%'), p2, '검증 확률(앞 12년으로 학습, 그 해는 처음 보는 자료 · 2018년부터)']].forEach(([s, t, f, p, title]) => {
      grid(svg, s, t, ml, W - 10);
      svg.append('g').selectAll('text').data(t).join('text').attr('class', 'rv-tick').attr('x', ml - 6).attr('y', d => s(d)).attr('dy', '0.32em').attr('text-anchor', 'end').text(f);
      svg.append('text').attr('class', 'rv-ptitle').attr('x', ml).attr('y', p.top - 6).text(title);
    });
    svg.append('line').attr('x1', ml).attr('x2', W - 10).attr('y1', yP(0.5)).attr('y2', yP(0.5)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
    const ln = (k, s, c, w) => svg.append('path').datum(rows.filter(r => num(r[k]) != null)).attr('fill', 'none').style('stroke', c).attr('stroke-width', w).attr('stroke-linejoin', 'round').attr('d', d3.line(r => x(P(r.date)), r => s(num(r[k]))));
    ln('kospi', yK, C()[1], 2); ln('p_up', yP, C()[0], 1.6); ln('p_risk', yP, C()[3], 1.6);
    const qT = fitTicks(svg, x.monthTicks(W < 600 ? 2 : 1), d => x(d), d => mlab(d), ml, true);
    svg.append('g').selectAll('text').data(qT).join('text').attr('class', 'rv-tick').attr('x', o => o.px).attr('y', H - 6).attr('text-anchor', o => o.st ? 'start' : 'middle').text(o => o.lab);
    const tip = tipBox(box); const rule = svg.append('line').attr('y1', p1.top).attr('y2', p2.bot).style('stroke', 'var(--cds-chart-reference)').attr('opacity', 0);
    const bis = d3.bisector(r => P(r.date)).center;
    svg.append('rect').attr('x', ml).attr('width', W - 10 - ml).attr('y', 0).attr('height', H - B).attr('fill', 'transparent')
      .on('mousemove', e => { const [px, py] = d3.pointer(e, box); const r = rows[bis(rows, x.invert(px))]; rule.attr('x1', x(P(r.date))).attr('x2', x(P(r.date))).attr('opacity', 1);
        const L = [[RC[r.regime] || null, '국면 ', r.regime || '—'], [C()[1], '코스피 ', num(r.kospi) == null ? '—' : f2(num(r.kospi)) + (/보도치/.test(r.kospi_basis || '') ? ' (보도치)' : '')]];
        if (num(r.p_up) != null) L.push([C()[0], '10일 상승 확률 ', d3.format('.0%')(num(r.p_up))]);
        if (num(r.p_risk) != null) L.push([C()[3], '5일 내 급락 확률 ', d3.format('.0%')(num(r.p_risk))]);
        if (r.trade === 'exit' && num(r.trade_ret) != null) L.push([null, '부스팅 전략 청산 ', d3.format('+.2f')(num(r.trade_ret)) + '%']); else if (r.trade === 'enter') L.push([null, '', '부스팅 전략 진입(다음 날 종가)']);
        showTip(tip, box, px, py, ymd(r.date), L); })
      .on('mouseleave', () => { tip.hidden = true; rule.attr('opacity', 0); });
  }

  // next-day opening gap from the KOSPI200 night futures close (bucket table of past outcomes)
  function drawGap(){
    const kp = document.getElementById('gap-kpis'), basis = document.getElementById('gap-basis'), read = document.getElementById('gap-read');
    const nfD = dash.data('night_fut'), gtD = dash.data('gap_table');
    if (nfD.status !== 'ok' || gtD.status !== 'ok') { if ([nfD.status, gtD.status].some(s => BAD.includes(s))) { kp.classList.remove('dash-skeleton'); basis.textContent = '야간선물 자료를 불러오지 못했습니다.'; } return; }
    kp.classList.remove('dash-skeleton'); kp.replaceChildren();
    const rows = nfD.data, tab = gtD.data.filter(r => r.bucket !== '전체'), all = gtD.data.find(r => r.bucket === '전체');
    const last = rows[rows.length - 1];
    const pct = v => (v > 0 ? '+' : v < 0 ? '−' : '') + f2(Math.abs(v)) + '%';
    const inB = (r, x) => (r.lo === '' || x > +r.lo) && (r.hi === '' || x <= +r.hi);
    const fresh = last && (last.gap_next === '' || last.gap_next == null);
    const x = last ? num(last.night_pct) : null, b = x == null ? null : tab.find(r => inB(r, x));
    const wd = s => ['일','월','화','수','목','금','토'][P(s).getUTCDay()];
    if (!last) { basis.textContent = '야간선물 자료가 없습니다.'; return; }
    basis.textContent = (fresh ? '' : '최신 야간장 자료가 아직 없어 마지막 자료를 보여 줍니다. ') +
      `${md(last.date)}(${wd(last.date)}) 저녁 야간장 종가 ${f2(+last.night_close)} — 주간장 종가 ${f2(+last.day_close)} 대비 ${pct(x)}${last.night_high_pct !== '' && last.night_high_pct != null && last.night_low_pct !== '' && last.night_low_pct != null ? ` (고가 ${pct(+last.night_high_pct)}, 저가 ${pct(+last.night_low_pct)})` : ''} → ${md(last.night_date)}(${wd(last.night_date)}) 시초가` + (fresh ? '' : ` (실제 ${pct(+last.gap_next)})`);
    const kpi = (l, v, u, n) => { const d = document.createElement('div'); d.className = 'rv-kpi';
      const a = document.createElement('div'); a.className = 'rv-kpi-l'; a.textContent = l;
      const w = document.createElement('div'); const s = document.createElement('span'); s.className = 'rv-kpi-v'; s.textContent = v; w.appendChild(s);
      if (u) { const uu = document.createElement('span'); uu.className = 'rv-kpi-u'; uu.textContent = u; w.appendChild(uu); }
      const c = document.createElement('div'); c.className = 'rv-kpi-n'; c.textContent = n; d.append(a, w, c); kp.appendChild(d); };
    if (b) {
      const p = +b.p_up;
      kpi('시초가 상승 확률', d3.format('.0%')(p), '', `같은 구간(${b.bucket}) 과거 ${b.n}일 중`);
      kpi('예상 갭(중앙값)', pct(+b.med_gap), '', `오르면 ${b.med_up === '' ? '—' : pct(+b.med_up)} · 내리면 ${b.med_dn === '' ? '—' : pct(+b.med_dn)}`);
      kpi('10~90% 범위', `${pct(+b.q10)} ~ ${pct(+b.q90)}`, '', '과거 같은 구간 실제 시초가');
      kpi('이 방법의 방향 적중', d3.format('.0%')(+all.hit), '', `${all.period}, ${all.n}일 (야간 부호 = 시초가 부호)`);
      read.textContent = Math.abs(x) < 0.25 ? '판단 보류 — 야간장이 거의 움직이지 않아 방향이 반반에 가깝습니다.'
        : p >= 0.8 ? '상승 쪽이 강합니다.' : p <= 0.2 ? '하락 쪽이 강합니다.' : p >= 0.6 ? '상승 쪽이 우세합니다.' : p <= 0.4 ? '하락 쪽이 우세합니다.' : '방향이 엇갈립니다.';
    }
    // bucket table (current bucket in bold)
    const tbl = document.getElementById('gap-tbl'), tb = tbl.tBodies[0]; tbl.classList.remove('dash-skeleton'); tb.replaceChildren();
    gtD.data.forEach(r => {
      const tr = document.createElement('tr'); if (b && r.bucket === b.bucket) tr.style.fontWeight = '600';
      const cells = [r.bucket + (b && r.bucket === b.bucket ? ' ◀ 지금' : ''), r.n, r.p_up === '' ? '—' : d3.format('.0%')(+r.p_up), r.hit === '' ? '—' : d3.format('.0%')(+r.hit),
        r.med_up === '' ? '—' : pct(+r.med_up), r.med_dn === '' ? '—' : pct(+r.med_dn), r.med_gap === '' ? '—' : pct(+r.med_gap), r.q10 === '' ? '—' : `${pct(+r.q10)} ~ ${pct(+r.q90)}`];
      cells.forEach((v, i) => { const td = document.createElement('td'); td.textContent = v; if (i) td.className = 'rv-num'; tr.appendChild(td); });
      tb.appendChild(tr);
    });
    // recent nights
    const rt = document.getElementById('gap-recent').tBodies[0]; rt.replaceChildren();
    rows.slice(-15).reverse().forEach(r => {
      const tr = document.createElement('tr'); const g = r.gap_next === '' ? null : +r.gap_next, n = +r.night_pct;
      const ok = g == null ? '예상' : (Math.abs(n) < 0.25 ? '보류' : (Math.sign(n) === Math.sign(g) ? '맞음' : '틀림'));
      [md(r.date), md(r.night_date), f2(+r.night_close), pct(n), g == null ? '—' : pct(g), ok].forEach((v, i) => { const td = document.createElement('td'); td.textContent = v; if (i >= 2 && i <= 4) td.className = 'rv-num'; tr.appendChild(td); });
      rt.appendChild(tr);
    });
  }

  // 애프터마켓(저녁) → 다음 날: NXT 20:05 스냅샷 가격(=KRX 애프터마켓 종가) ÷ KRX 정규장 종가, 대형50 시총가중
  function drawAM(){
    const kp = document.getElementById('am-kpis'), basis = document.getElementById('am-basis'), read = document.getElementById('am-read'), meth = document.getElementById('am-method');
    if (!kp) return;
    const nowD = dash.data('am_now'), bkD = dash.data('am_bucket'), stD = dash.data('am_stats'), dyD = dash.data('am_daily'), skD = dash.data('am_stocks');
    const sts = [nowD.status, bkD.status, stD.status];
    if (!sts.every(s => s === 'ok')) { if (sts.some(s => BAD.includes(s))) { kp.classList.remove('dash-skeleton'); basis.textContent = '애프터마켓 자료가 아직 없습니다(저장소에 am_*.csv 가 올라오면 표시).'; } return; }
    kp.classList.remove('dash-skeleton'); kp.replaceChildren();
    const r = nowD.data[0] || {}; const st = {}; stD.data.forEach(x => { st[x.item] = x; });
    const sv = (k, f) => (st[k] && st[k].value !== '' && st[k].value != null) ? (f || (v => v))(+st[k].value) : '—';
    const sn = k => st[k] ? String(st[k].text) : '';
    const pct = v => (v == null || v === '' || isNaN(+v)) ? '—' : ((+v > 0 ? '+' : +v < 0 ? '−' : '') + f2(Math.abs(+v)) + '%');
    const eok = v => (v == null || v === '' || isNaN(+v)) ? '—' : ((+v > 0 ? '+' : +v < 0 ? '−' : '') + f0(Math.abs(+v)) + '억');
    const wd = s => ['일','월','화','수','목','금','토'][P(s).getUTCDay()];
    if (!r.date) { basis.textContent = '애프터마켓 자료가 없습니다.'; return; }
    basis.textContent = `${md(r.date)}(${wd(r.date)}) 저녁 — 대형50 시총가중 저녁 등락 ${pct(r.am_cw_top50_pct)}(삼성전자 ${pct(r.am_samsung_pct)}, 코스피 종목 중 오른 종목 ${r.am_up_share_pct === '' ? '—' : f0(+r.am_up_share_pct) + '%'})` + (r.next_open_gap_pct !== '' && r.next_open_gap_pct != null ? ` → 실제 다음 날 시가 ${pct(r.next_open_gap_pct)}, 종가 ${pct(r.next_close_ret_pct)}` : ' → 다음 날 시가는 장이 열리면') + `. 구간 ${r.era || ''}.`;
    const kpi = (l, v, u, n) => { const d = document.createElement('div'); d.className = 'rv-kpi';
      const a = document.createElement('div'); a.className = 'rv-kpi-l'; a.textContent = l;
      const w = document.createElement('div'); const s = document.createElement('span'); s.className = 'rv-kpi-v'; s.textContent = v; w.appendChild(s);
      if (u) { const uu = document.createElement('span'); uu.className = 'rv-kpi-u'; uu.textContent = u; w.appendChild(uu); }
      const c = document.createElement('div'); c.className = 'rv-kpi-n'; c.textContent = n; d.append(a, w, c); kp.appendChild(d); };
    kpi('저녁 등락(대형50)', pct(r.am_cw_top50_pct), '', `구간 ${r.bucket || '—'} · 과거 ${r.bucket_n || 0}일`);
    kpi('같은 구간 과거 시가 상승 비율', r.bucket_p_up_open === '' || r.bucket_p_up_open == null ? '—' : d3.format('.0%')(+r.bucket_p_up_open), '', `시가 갭 중앙값 ${pct(r.bucket_med_gap)} · 종가 상승 ${r.bucket_p_up_close === '' || r.bucket_p_up_close == null ? '—' : d3.format('.0%')(+r.bucket_p_up_close)}`);
    kpi('야간선물과 방향', r.night_agree || '야간선물 없음', '', r.night_pct === '' || r.night_pct == null ? '야간선물 자료 없음(위 카드 참고)' : `야간선물 ${pct(r.night_pct)} — 엇갈리면 야간선물 쪽 ${sv('엇갈릴 때 야간선물이 맞은 비율', f0)}%`);
    kpi('NXT 애프터마켓 거래대금', r.nxt_aft_trval_eok === '' || r.nxt_aft_trval_eok == null ? '—' : f0(+r.nxt_aft_trval_eok), '억', `20일 평균의 ${r.nxt_aft_rel20 === '' || r.nxt_aft_rel20 == null ? '—' : f2(+r.nxt_aft_rel20) + '배'}` + (r.range_hint_med !== '' && r.range_hint_med != null ? ` → 비슷한 날 ${r.range_hint_n}일의 다음 날 고저폭은 20일 평균의 ${f2(+r.range_hint_med)}배` : ''));
    kpi('통합 외국인(KRX+NXT)', eok(r.total_foreign_eok), '', `KRX ${eok(r.krx_foreign_jo === '' || r.krx_foreign_jo == null ? null : +r.krx_foreign_jo * 10000)} · NXT ${eok(r.nxt_frgn_net_eok)}`);
    kpi('통합 개인 · 기관', `${eok(r.total_indiv_eok)} · ${eok(r.total_inst_eok)}`, '', `NXT 개인 ${eok(r.nxt_ind_net_eok)} · NXT 기관 ${eok(r.nxt_inst_net_eok)}` + (r.krx_basis ? ` · KRX ${/잠정/.test(r.krx_basis) ? '잠정(정규장만)' : '확정'}` : ''));
    const amv = +r.am_cw_top50_pct;
    let t = '';
    if (isNaN(amv)) t = '저녁 등락을 계산하지 못했습니다(정규장 종가 미수집).';
    else if (Math.abs(amv) >= 1.5) t = `저녁에 ${amv > 0 ? '크게 올랐다' : '크게 내렸다'}(±1.5% 밖). 과거 이런 날 ${sv('저녁 ±1.5% 밖 날의 시가 같은 방향', f0)}%가 같은 방향으로 출발했지만 대부분 야간선물도 같은 방향이던 날이다 — 방향 판단은 위 야간선물 카드를 먼저 본다.`;
    else if (Math.abs(amv) < 0.25) t = '저녁 움직임이 작아(±0.25% 안) 방향 정보가 거의 없다. 다음 날 시가는 야간선물 카드로.';
    else t = `저녁 ${amv > 0 ? '상승' : '하락'}이지만 이 구간은 과거 시가 방향이 반반에 가깝다(위 표). 다음 날 시가는 야간선물 카드가 우선이고, 저녁 등락은 다음 날 종가·장중 쪽에 작은 추가 정보(검증 수치 표).`;
    if (r.night_agree === '엇갈림') t += ` 오늘은 야간선물과 엇갈림 — 과거 엇갈린 날은 야간선물 쪽이 ${sv('엇갈릴 때 야간선물이 맞은 비율', f0)}% 맞았다.`;
    if (r.nxt_aft_rel20 !== '' && r.nxt_aft_rel20 != null && +r.nxt_aft_rel20 >= 1.3) t += ` 애프터마켓 거래대금이 20일 평균의 ${f2(+r.nxt_aft_rel20)}배 — 다음 날 변동폭이 커지는 쪽.`;
    read.textContent = t;
    meth.textContent = `저녁 등락 = 넥스트레이드 20:05 스냅샷의 종목별 마지막 체결가(KRX 애프터마켓 종가와 일치 확인) ÷ KRX 정규장 종가 − 1, 코스피 시총 상위 50종목 시총가중. 2025-03-04부터(2026-09-11까지는 NXT 애프터마켓+KRX 시간외단일가, 9/14부터 KRX 애프터마켓+NXT). 같은 날 비교(${sn('야간선물→다음날 시가 부호 적중(같은 날)') || '—'}): 다음 날 시가 방향 적중 야간선물 ${sv('야간선물→다음날 시가 부호 적중(같은 날)', f1)}% vs 애프터마켓 ${sv('애프터마켓→다음날 시가 부호 적중(같은 날)', f1)}%, 둘이 같은 방향이면 ${sv('같은 방향일 때 시가 적중', f1)}%. 종목 수준(대형50): 저녁 ±1% 이상 → 그 종목 시가 같은 방향 ${sv('종목 저녁 ±1% 이상 → 시가 같은 방향', f1)}%(${sn('종목 저녁 ±1% 이상 → 시가 같은 방향')}). 투자 권유가 아니다.`;
    // 그래프: 최근 120거래일 저녁 등락(막대) + 다음 날 시가 갭(선)
    const box = document.getElementById('am-chart');
    if (dyD.status === 'ok') {
      const rows = dyD.data.filter(x => x.date && num(x.am_cw_top50) != null).slice(-120);
      const dates = rows.map(x => String(x.date)); const m = new Map(rows.map(x => [String(x.date), x]));
      const lg = document.getElementById('am-legend'); lg.replaceChildren();
      legendItem(lg, C()[0], '저녁 등락(대형50, 막대)'); legendItem(lg, C()[1], '다음 날 코스피 시가 갭(선)', {shape: 'line'});
      box.classList.remove('dash-skeleton'); box.querySelectorAll('svg,.rv-tip,.rv-fail').forEach(n => n.remove());
      if (dates.length) combo(box, {dates, height: 240, xfmt: yd, xfull: ymd,
        bar: {get: d => num(m.get(d).am_cw_top50) == null ? null : num(m.get(d).am_cw_top50) * 100, name: '저녁 등락', unit: '%', tick: v => f1(v) + '%', fmt: v => pct(v), color: d => (num(m.get(d).am_cw_top50) || 0) < 0 ? CRIT : C()[0], swatch: d => (num(m.get(d).am_cw_top50) || 0) < 0 ? CRIT : C()[0]},
        line: {get: d => num(m.get(d).next_open_gap) == null ? null : num(m.get(d).next_open_gap) * 100, name: '다음 날 시가 갭', unit: '%', tick: v => f1(v) + '%', fmt: v => pct(v), color: C()[1]},
        extra: [d => num(m.get(d).night_pct) == null ? null : [null, '야간선물 ', pct(num(m.get(d).night_pct))], d => num(m.get(d).next_close_ret) == null ? null : [null, '다음 날 종가 ', pct(num(m.get(d).next_close_ret) * 100)], d => num(m.get(d).nxt_aft_trval_eok) == null ? null : [null, 'NXT 애프터마켓 거래대금 ', f0(num(m.get(d).nxt_aft_trval_eok)) + '억']]});
    }
    // 구간표
    const tbl = document.getElementById('am-bucket-tbl'); tbl.classList.remove('dash-skeleton'); const tb = tbl.tBodies[0]; tb.replaceChildren();
    bkD.data.forEach(x => {
      const tr = document.createElement('tr'); if (x.bucket === r.bucket) tr.style.fontWeight = '600'; if (x.bucket === '전체') tr.className = 'rv-ref';
      const pc = v => (v == null || v === '' || isNaN(+v)) ? '—' : d3.format('.0%')(+v);
      [x.bucket + (x.bucket === r.bucket ? ' ◀ 지금' : ''), x.n, pc(x.p_up_open), pct(x.med_gap), (x.q10 == null || x.q10 === '') ? '—' : `${pct(x.q10)} ~ ${pct(x.q90)}`, pc(x.p_up_close), pct(x.med_close), pc(x.hit_open)]
        .forEach((v, i) => { const td = document.createElement('td'); td.textContent = v; if (i) td.className = 'rv-num'; tr.appendChild(td); });
      tb.appendChild(tr);
    });
    // 종목
    const stb = document.getElementById('am-stocks-tbl').tBodies[0]; stb.replaceChildren();
    if (skD.status === 'ok') {
      const sn2 = document.getElementById('am-stocks-note'); if (sn2) sn2.textContent = skD.data.length ? `${md(String(skD.data[0].date))} 저녁, ${r.n_movers || skD.data.length}종목 중 상위 ${Math.min(40, skD.data.length)}개(NXT 거래대금 1억 이상). 고유 등락 = 종목 저녁 등락 − 대형50 저녁 등락. 과거 고유 ±1% 이상은 다음 날 시가에서 같은 방향 ${sv('종목 고유 저녁 등락 ±1% 이상 → 고유 시가 갭 같은 방향', f1)}%(${sn('종목 고유 저녁 등락 ±1% 이상 → 고유 시가 갭 같은 방향')}).` : '±1% 이상 움직인 종목 없음.';
      skD.data.forEach(x => { const tr = document.createElement('tr');
        [x.name + ' (' + x.code + ')', x.market, f0(+x.krx_close), f0(+x.last_prc), pct(x.am_ret_pct), pct(x.idio_pct), f1(+x.value_eok)].forEach((v, i) => { const td = document.createElement('td'); td.textContent = v; if (i >= 2) td.className = 'rv-num'; tr.appendChild(td); });
        stb.appendChild(tr); });
    }
    // 투자자별 10일
    const ftb = document.getElementById('am-flows-tbl').tBodies[0]; ftb.replaceChildren();
    if (dyD.status === 'ok') dyD.data.filter(x => num(x.nxt_frgn_net_eok) != null).slice(-10).reverse().forEach(x => { const tr = document.createElement('tr');
      const kj = k => num(x[k]) == null ? null : num(x[k]) * 10000;
      [md(String(x.date)), eok(kj('krx_foreign_jo')), eok(num(x.nxt_frgn_net_eok)), eok(num(x.total_foreign_eok)), eok(kj('krx_indiv_jo')), eok(num(x.nxt_ind_net_eok)), eok(num(x.total_indiv_eok)), eok(kj('krx_inst_jo')), eok(num(x.nxt_inst_net_eok)), eok(num(x.total_inst_eok)), x.krx_basis ? (/잠정/.test(String(x.krx_basis)) ? '잠정' : '확정') : '—']
        .forEach((v, i) => { const td = document.createElement('td'); td.textContent = v; if (i >= 1 && i <= 9) td.className = 'rv-num'; tr.appendChild(td); });
      ftb.appendChild(tr); });
    // 검증 수치
    const ttb = document.getElementById('am-stats-tbl').tBodies[0]; ttb.replaceChildren();
    stD.data.forEach(x => { const tr = document.createElement('tr'); [x.item, x.value, x.text].forEach((v, i) => { const td = document.createElement('td'); td.textContent = (v === '' || v == null) ? '—' : v; if (i === 1) td.className = 'rv-num'; tr.appendChild(td); }); ttb.appendChild(tr); });
  }

  function fillTable(id, tblId, cols, keyFn){
    const tbl = document.getElementById(tblId), tb = tbl.tBodies[0];
    tb.replaceChildren();
    const d = dash.data(id);
    if (d.status !== 'ok') { tbl.classList.toggle('dash-skeleton', !BAD.includes(d.status)); return; }
    tbl.classList.remove('dash-skeleton');
    d.data.forEach(r => {
      const tr = document.createElement('tr');
      if (keyFn) tr.dataset.key = keyFn(r);
      cols.forEach(c => {
        const td = document.createElement('td');
        const v = r[c.k];
        td.textContent = c.fr ? c.fr(r) : ((v === '' || v == null) ? '—' : (c.f ? c.f(v) : v));
        if (c.n) td.className = 'rv-num';
        tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  const nf = fmt => v => fmt(Number(v));

  function fillMarks(){
    document.querySelectorAll('#dash-root .rv-v').forEach(el => {
      const d = dash.data(el.dataset.source);
      if (d.status !== 'ok') { el.textContent = '—'; if (BAD.includes(d.status)) el.classList.remove('dash-skeleton'); return; }
      const rows = Array.isArray(d.data) ? d.data : [];
      let row; const wh = el.dataset.where || '';
      if (wh === 'last') row = rows.length ? rows[rows.length - 1] : null;                 // 마지막 줄(최신 날짜)
      else { const w = Array.from(new URLSearchParams(wh)); row = rows.find(r => w.every(([k, v]) => String(r[k]) === v)); }
      const raw = row ? row[el.dataset.field] : null, v = num(raw);
      if (el.dataset.fmt === 'md' || el.dataset.fmt === 'ymd') { el.textContent = raw ? (el.dataset.fmt === 'md' ? md(String(raw)) : String(raw)) : '—'; el.classList.remove('dash-skeleton'); return; }
      el.textContent = v == null ? ((raw == null || raw === '') ? '—' : String(raw)) : FMT[el.dataset.fmt || '1'](v);   // 숫자가 아닌 값(예: '11/12')은 글자 그대로
      el.classList.remove('dash-skeleton');
    });
  }

  { const sf = document.getElementById('ind-stalefold'); if (sf) sf.addEventListener('toggle', e => { if (e.target.open) { try { drawScores(); } catch (err) { console.error(err); } } }); }   // 2026-12-11 U-1211-8: 멈춘 선행 지표 칸을 펼치면 그래프를 칸 폭에 맞춰 다시 그림
  document.getElementById('more').addEventListener('toggle', e => { if (e.target.open) { drawQuant(); drawScores(); drawOct(); drawFor(); drawLag(); drawYear(); drawCredit(); drawRatio(); drawChg(); drawMonthly(); } });
  const lastRow = (name, pred) => { const d = dash.data(name); if (d.status !== 'ok' || !Array.isArray(d.data)) return null; const rows = pred ? d.data.filter(pred) : d.data; return rows.length ? rows[rows.length - 1] : null; };
  const sgn = x => (x > 0 ? '+' : x < 0 ? '−' : '') + f2(Math.abs(x));
  function asofText(){
    const m = lastRow('market'), v = lastRow('market', r => num(r.vkospi) != null), l = lastRow('liq'), f = lastRow('flows_daily'), fx = lastRow('fx_daily'), e = lastRow('etf_lev'), eu = lastRow('etf_lev', r => num(r.units) != null), nf = lastRow('night_fut');
    const wd = s => ['일','월','화','수','목','금','토'][P(s).getUTCDay()];
    const parts = [];
    if (m) parts.push(`기준: ${md(m.date)}(${wd(m.date)}) 장 마감. 코스피·코스닥·매도/매수 신호는 ${md(m.date)}까지`);
    if (f) parts.push(`투자자별 순매수는 ${md(f.date)}까지` + (/잠정/.test(f.basis || '') ? '(정규장 집계 잠정치 — 20시 뒤 애프터마켓 포함 확정치로 교체)' : '(KRX 하루 전체, NXT 제외)'));
    if (v) parts.push(`VKOSPI ${md(v.date)}까지` + (m && v.date !== m.date ? '(당일분은 다음 영업일 수집)' : ''));
    if (l) parts.push(`미수 반대매매·미수금·예탁금·신용융자는 금투협 ${md(l.date)}분까지(기준일 다음 영업일 아침 공시)`);
    if (fx) parts.push(`원/달러 ${md(fx.date)}까지`);
    if (e) parts.push(`레버리지 ETF 시세 ${md(e.date)}까지` + (eu ? `(설정·환매는 상장좌수가 있는 ${md(eu.date)}까지)` : ''));
    if (nf) parts.push(`야간선물 ${md(nf.date)} 저녁장(${md(nf.night_date)} 표기분)까지`);
    return parts.join(', ') + '.';
  }
  // 2026-12-11 (U-1211-7): 이 판의 주 용도 = 빚 투자 하락·청산 위험. 머리말 아래 줄(#risk-lede)과 9. 결론 첫 줄에 같은 글을 쓴다.
  //   5일 내 급락·청산 확률(q_daily) · 미수 반대매매 예정치(liq_now, 확정치가 아직 없는 날 — 추정) · 금투협 확정치(liq). 방향(10일 상승·신호)은 넣지 않는다.
  function riskLine(){
    const q = lastRow('q_daily', r => num(r.p_risk) != null), l = lastRow('liq', r => num(r.liq_eok) != null), parts = [];
    if (q) parts.push(`5일 내 급락·청산 확률 ${f0(+q.p_risk * 100)}%(${md(q.date)} · 신호 기준 27% ${+q.p_risk * 100 >= 27 ? '넘음' : '아래'} · 걷기 검증 AUC 0.72)`);
    const ld = dash.data('liq'), ln = dash.data('liq_now');
    const have = new Set(ld.status === 'ok' ? ld.data.filter(r => num(r.liq_eok) != null).map(r => String(r.date).slice(0, 10)) : []);
    const pend = ln.status === 'ok' ? ln.data.filter(r => num(r.liq_eok) == null && num(r.pred_eok) != null && !have.has(String(r.date).slice(0, 10))) : [];
    if (pend.length) { const r = pend[pend.length - 1]; parts.push(`미수 반대매매 예정치 ${md(String(r.date).slice(0, 10))}분 약 ${f0(+r.pred_eok)}억원(80% 범위 ${f0(+r.lo80)}~${f0(+r.hi80)}억, 추정 — 확정치 나오면 바뀜)`); }
    if (l) parts.push(`금투협 확정치 ${md(l.date)}분 미수 반대매매 ${f1(+l.liq_eok)}억원(미수금 대비 ${f1(+l.ratio_pct)}% · 5% 넘으면 패닉 구간)`);
    return parts.join(' · ');
  }
  function fillRiskLede(){
    const el = document.getElementById('risk-lede'); if (!el) return;
    const t = riskLine(), b = document.createElement('b'); b.textContent = '하락·청산 위험';
    if (t) { el.replaceChildren(b, document.createTextNode(' — ' + t + '.')); return; }
    if (['q_daily', 'liq'].every(k => BAD.includes(dash.data(k).status))) el.replaceChildren(b, document.createTextNode(' — 자료를 읽지 못했다.'));
  }
  function buildAutoConcl(){
    const ul = document.getElementById('concl-auto-list'); if (!ul) return;
    const m = lastRow('market'), v = lastRow('market', r => num(r.vkospi) != null), q = lastRow('q_daily'), l = lastRow('liq'), c = lastRow('credit'), cr = lastRow('credit_ratio'), f = lastRow('flows_daily'), nf = lastRow('night_fut');
    const items = [];
    { const rl = riskLine(); if (rl) items.push('하락·청산 위험(이 판의 주 용도): ' + rl); }   // 2026-12-11 U-1211-7: 첫 줄은 위험
    if (m) items.push(`코스피 ${md(m.date)} ${f2(+m.kospi)}(${sgn(+m.kospi_chg_pct)}%)` + (num(m.kosdaq) != null ? `, 코스닥 ${f2(+m.kosdaq)}` : '') + (v ? `, VKOSPI ${f2(+v.vkospi)}` + (v.date !== m.date ? `(${md(v.date)})` : '') : ''));
    if (q) items.push(`정밀 검증(맨 위 그래프) ${md(q.date)}: 국면 ${q.regime}, 5일 내 급락·청산 확률 ${f0(+q.p_risk * 100)}%(검증 AUC 0.72, 신호 기준 27%), 10일 상승 확률 ${f0(+q.p_up * 100)}%(방향 실력 미확인 — 검증 AUC 0.52·통합 결론 무게 0, 참고만)` + (q.trade ? `, 전략 ${q.trade === 'enter' ? '진입' : '청산'}(방향 — 참고)` : ''));
    { const qa = dash.data('q_attr'); if (qa.status === 'ok') { const sgp = v => (v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v)); const ss = qa.data.filter(r => r.kind === 'sum');
      if (ss.length) items.push('확률이 바뀐 이유(맨 위 그래프 아래 표): ' + ss.map(s0 => { const tf = qa.data.filter(r => r.kind === 'feat' && r.target === s0.target && +r.missing !== 1).sort((a, b) => Math.abs(+b.contrib_pp) - Math.abs(+a.contrib_pp)).slice(0, 2);
        return `${s0.target} ${f1(+s0.p_prev)}% → ${f1(+s0.p_now)}%(` + tf.map(r => r.name + ' ' + sgp(+r.contrib_pp) + '%p').join(' · ') + (Math.abs(+s0.missing_pp) >= 0.05 ? ' · 그날 자료 빈칸 ' + sgp(+s0.missing_pp) + '%p' : '') + ')'; }).join(', ')); } }
    if (l) items.push(`금투협 ${md(l.date)}: 미수 반대매매 ${f1(+l.liq_eok)}억원(미수금 대비 ${f1(+l.ratio_pct)}%)` + (c ? `, 신용융자 ${f2(+c.credit_jo)}조원(전일 대비 ${sgn(+c.chg_pct)}%), 예탁금 ${f1(+c.deposit_jo)}조원` : '') + (cr ? `, 신용/예탁금 ${f1(+cr.ratio)}%` : ''));
    if (f) items.push(`투자자별 ${md(f.date)}: 외국인 ${sgn(+f.foreign_jo)}조, 기관 ${sgn(+f.inst_jo)}조, 개인 ${sgn(+f.indiv_jo)}조원` + (/잠정/.test(f.basis || '') ? ' (정규장 집계 잠정치 — 20시 뒤 확정)' : ' (KRX 애프터마켓 포함, NXT 제외)'));
    const sigs = [];
    const al = dash.data('alarms'); if (al.status === 'ok' && m) al.data.filter(r => r.date === m.date).forEach(r => sigs.push(`${r.side} ${r.type} 신호 시작`));
    const top = (name, lab) => { const d = dash.data(name); if (d.status !== 'ok' || !m) return; const rows = d.data.filter(r => String(r.rank) === '1'); const t = rows.filter(r => r.date === m.date); if (!t.length) return; const st = rows.filter(r => r.start === '시작' && r.date <= m.date); sigs.push(`${lab} 최적화 1위 ${t[0].start === '시작' ? '시작' : '지속(' + md(st[st.length - 1].date) + '~)'}`); };
    top('buy3', '매수'); top('sell3', '매도');
    const re = lastRow('reentry'); if (re) sigs.push(`재진입 조합 ${re.state}(${md(re.date)} ${re.action} 뒤)`);
    items.push('신호(방향 실력 미확인 — 참고): ' + (sigs.length ? sigs.join(' · ') : '새로 켜진 것 없음'));
    { const cm = champMap(), crs = champRules(); if (cm && crs.length) { const fits = stripFits(cm); const tops = crs.map((r, i) => ({k: 'y' + r.year, ord: i, r})).sort((a, b) => ((fits[b.k] || {}).r60 ?? -1) - ((fits[a.k] || {}).r60 ?? -1) || ((fits[b.k] || {}).r20 ?? -1) - ((fits[a.k] || {}).r20 ?? -1));
      const ups = crs.filter(r => (fits['y' + r.year] || {}).now === 1).length, dir = v => v === 1 ? '상승' : (v === -1 ? '하락' : '—');
      items.push(`큰 흐름: 최근 60거래일에 가장 잘 맞는 그해 1위 = ${tops.slice(0, 2).map(t => t.r.year + '년(' + f0((fits[t.k] || {}).r60) + '%, 지금 ' + dir((fits[t.k] || {}).now) + ')').join(' · ')}, ` + consLine(ups, crs.length - ups) + '(큰 흐름 비교 맨 아래 줄)'); } }
    if (nf) items.push(`야간선물 ${md(nf.date)} 저녁장 ${f2(+nf.night_close)}(${sgn(+nf.night_pct)}%)` + (num(nf.gap_next) != null ? `, 다음 날 시초가 갭 ${sgn(+nf.gap_next)}%` : (m && String(m.date) >= String(nf.night_date || '9') ? ', 다음 날 시초가 갭 확인 불가(그날 시가 자료 없음)' : ' → 다음 날 시초가 갭은 장이 열리면')));
    ul.replaceChildren(...items.map(t => { const li = document.createElement('li'); li.textContent = t; return li; }));
    fillRiskLede();
    const h = document.getElementById('concl-asof'); if (h && m) h.textContent = md(m.date);
    const a = document.getElementById('asof-auto'); if (a) a.textContent = asofText();
  }
  function fillCons(){
    const el = document.getElementById('cons-note'); if (!el) return;
    const cs = consRows(), cd = dash.data('combo'); if (!cs || cd.status !== 'ok' || !cs.rows.length) return;
    const cl = cs.rows[cs.rows.length - 1], yrs = d3.extent(champRules(), r => +r.year);
    let n = 0, h = 0, nl = 0, up = 0, d0 = '', d1 = '';
    cd.data.forEach(r => { const l = num(r.leg); if (l == null) return; nl++; if (l === 1) up++; const c = cs.get(String(r.date)); if (!c) return;
      const mj = c.ue > c.de ? 1 : (c.de > c.ue ? -1 : 0); if (!mj) return; n++; if (mj === l) h++; if (!d0 || r.date < d0) d0 = r.date; if (!d1 || r.date > d1) d1 = r.date; });
    const nx = champRules().filter(nextDone).map(r => +r.acc_next), N = champN();
    el.textContent = `큰 흐름 비교 맨 아래 「${N}개 해 합의」 줄 = 그해 1위 ${N}줄(${yrs[0]}~${yrs[1]}년) 가운데 그날 상승·하락 판단 비율. 초록 높이 = 상승 비율, 빨강 = 하락 비율, 가운데 점선 = 절반, 오른쪽 숫자 = 보이는 기간 마지막 날의 상승 비율과 전 거래일 대비 변화(%p). `
      + `지금(${md(cl.date)}) ${consTxt(cl)}` + (cl.p1 ? ` — 전 거래일 ${consChg(cl, cl.p1)}` : '') + (cl.p5 ? `, 5거래일 전 ${consChg(cl, cl.p5)}` : '') + '. '
      + (n ? `확인: 자기 해 줄을 뺀 나머지의 과반으로 보면 ${String(d0).slice(0, 4)}~${String(d1).slice(0, 4)}년 ${d3.format(',')(n)}거래일 중 실제 큰 흐름과 같았던 날 ${f1(h / n * 100)}%(그해 1위 한 줄을 다음 해에 그대로 쓴 평균 ${nx.length ? f1(d3.mean(nx)) : '—'}%, 항상 상승 ${f1(up / nl * 100)}%). 실제 큰 흐름은 10% 전환 기준 사후 판정이라, 이후 수익률을 맞힌다는 뜻은 아니다.` : '');
  }
  function fillAttr(){
    const ul = document.getElementById('qa-sum'); if (!ul) return;
    const d = dash.data('q_attr');
    if (d.status !== 'ok') { if (BAD.includes(d.status)) { const li = document.createElement('li'); li.textContent = '자료 없음'; ul.replaceChildren(li); } return; }
    const sgp = v => (v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v));
    const fmtV = (v, u) => (v === '' || v == null || isNaN(+v)) ? '빈칸(자료 없음)' : (u === '조원' ? f2(+v) + '조' : u === '억원' ? f0(+v) + '억' : u === '%' ? f2(+v) + '%' : u === '배' ? f2(+v) + '배' : f2(+v));
    const sums = d.data.filter(r => r.kind === 'sum'), feats = d.data.filter(r => r.kind === 'feat');
    const qn = dash.data('q_now'), qi = k => (qn.status === 'ok' ? qn.data.find(r => r.item === k) : null);
    const items = sums.map(s0 => { const tf = feats.filter(r => r.target === s0.target && +r.missing !== 1).sort((a, b) => Math.abs(+b.contrib_pp) - Math.abs(+a.contrib_pp)).slice(0, 3);
      return `${s0.target} ${f1(+s0.p_prev)}% → ${f1(+s0.p_now)}%(${sgp(+s0.delta_pp)}%p): ` + tf.map(r => r.name + ' ' + sgp(+r.contrib_pp) + '%p').join(' · ')
        + (Math.abs(+s0.missing_pp) >= 0.05 ? ` · 그날 자료 빈칸 ${sgp(+s0.missing_pp)}%p` : '') + (s0.note ? ' · ' + s0.note : ''); });
    const r1 = qi('국면 판정 이유'), r2 = qi('다음 거래일 국면 기준선');
    if (r1) items.push('국면 ' + r1.text); if (r2) items.push(r2.text);
    ul.replaceChildren(...items.map(t => { const li = document.createElement('li'); li.textContent = t; return li; }));
    const dl = document.getElementById('qa-dates'); if (dl && sums[0]) dl.textContent = `(${md(sums[0].prev_date)} → ${md(sums[0].date)} · 자동)`;
    [['10일 상승', 'qa-up-tbl'], ['5일 내 급락·청산', 'qa-risk-tbl']].forEach(([tn, id]) => {
      const tbl = document.getElementById(id); if (!tbl) return; const tb = tbl.tBodies[0]; tb.replaceChildren();
      const fr = feats.filter(r => r.target === tn).sort((a, b) => Math.abs(+b.contrib_pp) - Math.abs(+a.contrib_pp));
      const top = fr.slice(0, 6); fr.filter(r => +r.missing === 1 && !top.includes(r)).forEach(r => top.push(r));
      top.forEach(r => { const tr = document.createElement('tr');
        [[r.name + (+r.missing === 1 ? ' (그날 빈칸)' : ''), ''], [fmtV(r.prev_value, r.unit), 'rv-num'], [fmtV(r.value, r.unit), 'rv-num' + (+r.missing === 1 ? ' rv-miss' : '')], [sgp(+r.contrib_pp), 'rv-num']].forEach(([t, cls]) => {
          const td = document.createElement('td'); td.textContent = t; if (cls) td.className = cls; tr.appendChild(td); });
        tb.appendChild(tr); });
    });
  }
  // 화면 폭이 바뀌면(휴대폰 가로보기 등) 그래프를 새 폭에 맞춰 다시 그린다
  { let rzW = window.innerWidth, rzT = null;
    const rz = () => { clearTimeout(rzT); rzT = setTimeout(() => { if (window.innerWidth === rzW) return; rzW = window.innerWidth;
      [drawGap, drawAM, drawAll, drawOct, drawFor, drawLag, drawYear, drawCredit, drawRatio, drawChg, drawMonthly].forEach(f => { try { f(); } catch (e) { console.error(e); } }); }, 200); };
    window.addEventListener('resize', rz); window.addEventListener('orientationchange', rz); }
  dash.onData(() => {
    const mEnd = lastRow('market'); if (mEnd && mEnd.date) { ['all', 'y26', 'h2', 'oct', 'm1', 'm3', 'm6'].forEach(k => { RANGES[k][1] = mEnd.date; }); [['m1', 1], ['m3', 3], ['m6', 6]].forEach(([k, n]) => { const d = new Date(mEnd.date + 'T00:00:00Z'); d.setUTCMonth(d.getUTCMonth() - n); RANGES[k][0] = d.toISOString().slice(0, 10); }); }   // 기간 끝 = 자료의 마지막 날짜
    fillMarks(); buildAutoConcl(); fillAttr(); fillCons(); if (window.fillRelief) { try { window.fillRelief(); } catch (e) { console.error(e); } }   // relief.js(반대매매 완화 조치 카드)
    drawGap(); drawAM();
    drawAll(); drawOct(); drawFor(); drawLag(); drawYear(); drawCredit(); drawRatio(); drawChg(); drawMonthly();
    fillTable('concentration', 'conc-tbl', [{k:'item'}, {k:'value', n:1, f: nf(f1)}, {k:'unit'}, {k:'period'}, {k:'note', fr: r => r.note || ''}]);
    fillTable('leverage', 'lev-tbl', [{k:'item'}, {k:'value_eok', n:1, f: nf(f0)}, {k:'period'}]);
    fillTable('episodes', 'ep-tbl', [{k:'episode'}, {k:'peak_liq_eok', n:1, f: nf(f1)}, {k:'peak_ratio_pct', n:1, f: nf(f1)}, {k:'ratio_basis'}, {k:'credit_drop_pct', n:1, f: nf(f1)}, {k:'credit_deposit_pct', n:1, f: nf(f1)}, {k:'note'}]);
    drawScores();
    const s3 = v => d3.format('+.2f')(Number(v)), p1 = v => d3.format('+.1f')(Number(v));
    drawQuant();
    const t2 = v => d3.format('+.2f')(Number(v));
    fillTable('q_models', 'qm-tbl', [{k:'target'}, {k:'model'}, {k:'auc', n:1, f: nf(f2)}, {k:'precision', n:1, f: nf(f0)}, {k:'recall', n:1, f: nf(f0)}, {k:'base', n:1, f: nf(f0)}, {k:'signals', n:1}], r => encodeURIComponent(r.target) + ',' + encodeURIComponent(r.model));
    fillTable('q_strat', 'qs-tbl', [{k:'strategy'}, {k:'total', n:1, f: t2}, {k:'mdd', n:1, f: t2}, {k:'sharpe', n:1, f: t2}, {k:'trades', n:1}, {k:'win', n:1, f: nf(f0)}, {k:'exposure', n:1, f: nf(f0)}, {k:'rand_pct', n:1, f: nf(f0)}]);
    fillTable('q_sens', 'qsen-tbl', [{k:'shift'}, {k:'total', n:1, f: t2}, {k:'mdd', n:1, f: t2}, {k:'sharpe', n:1, f: t2}, {k:'trades', n:1}, {k:'win', n:1, f: nf(f0)}]);
    fillTable('q_ic', 'qic-tbl', [{k:'name'}, {k:'ic10', n:1, f: t2}, {k:'ic20', n:1, f: t2}, {k:'q10', n:1, f: nf(d3.format('.3f'))}, {k:'stability'}, {k:'ic_up', n:1, f: t2}, {k:'ic_down', n:1, f: t2}, {k:'ic_hv', n:1, f: t2}, {k:'ic_side', n:1, f: t2}, {k:'rep'}]);
    fillTable('q_now', 'qnow-tbl', [{k:'item'}, {k:'value', n:1, f: nf(f1)}, {k:'text'}]);
    fillTable('q_years', 'qy-tbl', [{k:'year'}, {k:'train'}, {k:'base_up', n:1, f: nf(f0)}, {k:'auc_up_rule', n:1, f: nf(f2)}, {k:'auc_up_log', n:1, f: nf(f2)}, {k:'auc_up_bst', n:1, f: nf(f2)}, {k:'base_risk', n:1, f: nf(f0)}, {k:'auc_risk_rule', n:1, f: nf(f2)}, {k:'auc_risk_log', n:1, f: nf(f2)}, {k:'auc_risk_bst', n:1, f: nf(f2)}]);
    { const qd = dash.data('q_daily'); const el = document.getElementById('qnow-title'); if (el && qd.status === 'ok' && qd.data.length) el.textContent = '현재 (' + md(qd.data[qd.data.length - 1].date) + ' · 앞 12년으로 학습한 모형)'; }
    const sg = v => d3.format('+,')(Number(v));
    fillTable('ret26', 'r26-tbl', [{k:'rank'}, {k:'signal'}, {k:'ret26', n:1, f: sg}, {k:'ret26_next', n:1, f: sg}, {k:'mdd26', n:1, f: sg}, {k:'trades26', n:1}, {k:'hold26', n:1}, {k:'prev', n:1, f: sg}, {k:'now'}], r => encodeURIComponent(r.rank));
    { const cn = dash.data('combo_now'); const el = document.getElementById('cmb-now');
      if (el && cn.status === 'ok' && cn.data.length) { const r = cn.data[0];
        const esc = s => String(s == null ? '' : s).replace(/[&<>]/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[ch]));
        let ens = '';   // 2026-11-15: 묶음 규칙(750일 상위 5개)이 기준. 자료에 묶음 칸이 없으면(옛 자료) 기존 줄만 보인다
        if (r.ens_members) { const ms = String(r.ens_members).split(' | '), ss = String(r.ens_states || '').split(' | '), wr = String(r.ens_win_ret || '').split(' | ');
          ens = `<b>지금 묶음: ${r.ens_n}개 중 ${r.ens_hold_n}개 보유 = 보유 비중 ${r.ens_hold_pct}%</b> (${md(r.ens_selected)} 선정` + (r.ens_since && r.ens_since !== r.ens_selected ? ` · 같은 구성 ${md(r.ens_since)}부터` : '') + '). 구성: '
            + ms.map((m, i) => `${i + 1}) ${esc(m)} <b>${esc(ss[i] || '')}</b>` + (wr[i] ? `(선정 때 ${r.ens_win}일 ${esc(wr[i])})` : '')).join(' · ') + '.'
            + ((r.ens_in || r.ens_out) ? ` 이번 선정에서 들어옴: ${esc(r.ens_in || '없음')} / 빠짐: ${esc(r.ens_out || '없음')}.` : '')
            + ` 이 구성 뒤 묶음 ${sg(r.ens_since_ret)}%(같은 기간 코스피 ${sg(r.ens_since_kospi)}%).<br>2016년부터 누적: 묶음 ${sg(r.ens_total)}%(최대 낙폭 ${sg(r.ens_mdd)}%, 코스피를 이긴 해 ${r.ens_beat}/${r.ens_years}) · 250일 1위 ${sg(r.old_total)}%(낙폭 ${sg(r.old_mdd)}%, ${r.old_beat}/${r.ens_years}) · 코스피 보유 ${sg(r.kospi_total)}%.<br>창·묶음 크기별(누적 · 최대 낙폭 · 코스피를 이긴 해 수): ${esc(r.ens_grid)}.<br>`; }
        el.innerHTML = ens + `<b>${ens ? '비교용 250일 1위' : '지금 1위'}: ${r.top_combo}</b> (${md(r.chosen_since)} 선정 · 지난 250거래일 ${sg(r.win_ret_250)}%, 거래 ${r.win_trades}건 적중 ${r.win_hit}%) · 지금 <b>${r.state}</b>. 선정 뒤 ${sg(r.since_ret)}%(같은 기간 코스피 ${sg(r.since_kospi)}%), 닫힌 거래 ${r.since_trades}건 중 ${r.since_wins}건 적중(2015~25 적중률 ${r.hit_2015_25}%). 경고: ${r.warn || '없음'}. 다음 재선정 ${r.next_select}. 기준일 ${md(r.date)}.`; } }
    fillTable('combo_wf', 'cmb-wf-tbl', [{k:'year'}, {k:'ens_ret', n:1, f: sg}, {k:'ens_hold_avg', n:1}, {k:'walkforward_ret', n:1, f: sg}, {k:'kospi_ret', n:1, f: sg}, {k:'fixed_ret', n:1, f: sg}, {k:'ens_changes', n:1}, {k:'changes', n:1}, {k:'top_combo'}], r => encodeURIComponent(r.year));
    fillTable('combo_table', 'cmb-tbl', [{k:'in_ens', fr: r => +r.in_ens === 1 ? '★ ' + f0(+r.ens_rank) : ''}, {k:'rank_long', n:1, f: v => (v === '' || v == null || isNaN(+v)) ? '—' : f0(+v)}, {k:'combo'}, {k:'ret_long', n:1, f: sg}, {k:'trades_long', fr: r => (r.trades_long === '' || r.trades_long == null) ? '—' : r.trades_long + '건 · ' + ((r.hit_long === '' || r.hit_long == null) ? '—' : f0(+r.hit_long) + '%')}, {k:'rank_250', n:1, f: v => (v === '' || v == null || isNaN(+v)) ? '—' : f0(+v)}, {k:'ret_250', n:1, f: sg}, {k:'trades_250', fr: r => r.trades_250 + '건 · ' + ((r.hit_250 === '' || r.hit_250 == null) ? '—' : f0(+r.hit_250) + '%')}, {k:'mdd_250', n:1, f: sg}, {k:'ret_60', n:1, f: sg}, {k:'ret_2026', n:1, f: sg}, {k:'ret_2025', n:1, f: sg}, {k:'ret_2015_25', n:1, f: sg}, {k:'hit_2015_25', n:1, f: nf(f0)}, {k:'state', fr: r => r.state + (r.open_since ? ' (' + md(r.open_since) + '~ ' + sg(r.open_ret) + '%)' : '')}], r => encodeURIComponent(r.combo));
    const lg_ = v => v === '' || v == null ? '—' : (+v > 0 ? '+' : (+v < 0 ? '−' : '')) + Math.abs(+v) + '일';
    const cell = (p) => r => lg_(r[p + '_lag']) + ' · ' + r[p + '_acc'] + '% · ' + r[p + '_flips'] + '회' + (+r[p + '_miss'] ? ' · 놓침 ' + r[p + '_miss'] + '번' : '');
    fillTable('lead_cmp', 'lead-tbl', [{k:'strip'}, {k:'rule'}, {k:'tr', fr: cell('tr')}, {k:'te', fr: cell('te')}, {k:'y26', fr: cell('y26')}, {k:'turns26', fr: r => r.turns26.replace(/-(\d)/g, '−$1')}, {k:'note'}], r => encodeURIComponent(r.strip));
    fillTable('trend_years', 't11-tbl', [{k:'year'}, {k:'pivots', n:1}, {k:'always_up', n:1}, {k:'fast', n:1}, {k:'ema67', n:1}, {k:'vote3', n:1}, {k:'combo', n:1}, {k:'wf3', n:1}, {k:'wf', n:1}, {k:'wf_pick'}, {k:'champ', n:1, f: nf(f1)}]);
    fillChamp();
    fillTable('ind_now', 'now-tbl', [{k:'name'}, {k:'value', n:1, f: nf(f2)}, {k:'unit'}, {k:'pct', n:1, f: nf(f0)}, {k:'threshold', n:1, f: nf(f2)}, {k:'status'}]);
    fillTable('ind_trade', 'trade-tbl', [{k:'rank', n:1}, {k:'name'}, {k:'ic5', n:1, f: s3}, {k:'ic10', n:1, f: s3}, {k:'ic20', n:1, f: s3}, {k:'ic10_train', n:1, f: s3}, {k:'ic10_test', n:1, f: s3}, {k:'top20_r10', n:1, f: p1}, {k:'bot20_r10', n:1, f: p1}, {k:'consistent'}]);
    fillTable('ind_risk', 'risk-tbl', [{k:'rank', n:1}, {k:'name'}, {k:'direction'}, {k:'auc5', n:1, f: nf(f2)}, {k:'auc5_test', n:1, f: nf(f2)}, {k:'auc_dd', n:1, f: nf(f2)}, {k:'threshold', n:1, f: nf(f2)}, {k:'recall_test', n:1, f: nf(f0)}, {k:'precision_test', n:1, f: nf(f0)}, {k:'false_test', n:1, f: nf(f0)}]);
    fillTable('ind_warn', 'warn-tbl', [{k:'date'}, {k:'kospi_chg', n:1, f: nf(d3.format('+.2f'))}, {k:'w_foreign20', n:1, f: nf(f0)}, {k:'w_vk', n:1, f: nf(f0)}, {k:'w_liq5', n:1, f: nf(f0)}, {k:'w_turn', n:1, f: nf(f0)}, {k:'w_score', n:1, f: nf(f0)}]);
    fillTable('events', 'ev-tbl', [{k:'date', fr: r => r.us_date ? `${r.date} (미국 현지 ${md(r.us_date)} → 한국 반영 ${md(r.date)})` : r.date}, {k:'category'}, {k:'event'}], r => encodeURIComponent(r.date) + ',' + encodeURIComponent(r.event));
  });
})();
