/* 선물옵션 웹판 — 코스피200 옵션 행사가별 '장중 실시간(임시)'(2026-12-07 사용자 결정 "옵션 행사가별 바로 보기 · 장중 가능한 자주").
   GitHub Actions opt-live(fo/opt_live.py)가 한국투자 조회로 받은 값을 실시간 중계(채널 opt)로 보내면 바로 다시 그린다.
   열 때는 중계가 기억한 마지막 값(장 마감 뒤에는 16:20 값)을 먼저 그린다. 숫자를 만들지 않고 받은 값을 그리기만 한다.
   미결제는 KRX 와 같은 값, 거래량은 협의대량이 빠져 KRX 보다 적을 수 있는 임시값. 상승 = 빨강, 하락 = 파랑(콜 = 빨강, 풋 = 파랑). */
(() => {
  const HOST = 'kospi-rt-relay.june1579.workers.dev';
  let last = null; let ws = null; let retry = 2000; let timer = null;
  const $ = (id) => document.getElementById(id);
  const kstDay = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  const th = (n, d) => (Number.isFinite(n) ? n.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—');
  const sn = (n) => (Number.isFinite(n) ? (n > 0 ? '+' : '') + th(n, 0) : '—');
  const status = (t, cls) => { const e = $('kr-live-st'); if (e) { e.textContent = t; e.className = cls || 'fo-mut'; } };
  function fillSel() {
    const s = $('s-exp-live'); if (!s || !last) return; const cur = s.value;
    s.replaceChildren(...last.series.map((x) => new Option(`${x.name}${x.expiry ? ` (만기 ${x.expiry})` : ''}`, x.id)));
    if (last.series.some((x) => x.id === cur)) s.value = cur;
  }
  function draw() {
    const box = $('c-kr-live'); if (!box) return;
    const F = window.foDash;
    if (!last || !last.series || !last.series.length) { box.replaceChildren(Object.assign(document.createElement('p'), { className: 'fo-msg', textContent: '아직 받은 장중 값이 없습니다(평일 09:00~15:45 · 16:20 장 마감 뒤 값).' })); return; }
    const today = last.date === kstDay();
    status(`${last.date} ${last.t} 기준(${last.tag}) · 코스피200 ${th(last.spot, 2)} · ${last.n}/${last.of}종목${today ? '' : ' · 오늘 값이 아님'}`, today ? 'fo-okc' : 'fo-up');
    const id = ($('s-exp-live') || {}).value || last.series[0].id; const sr = last.series.find((x) => x.id === id) || last.series[0];
    const idx = sr.K.map((k, i) => i).filter((i) => !Number.isFinite(last.spot) || (sr.K[i] >= last.spot * 0.85 && sr.K[i] <= last.spot * 1.2));
    if (!idx.length || !F || !F.chart) { box.textContent = '—'; return; }
    const ks = idx.map((i) => sr.K[i]); const near = ks.reduce((a, b) => (Math.abs(b - last.spot) < Math.abs(a - last.spot) ? b : a), ks[0]);
    const v = (arr) => idx.map((i) => (arr[i] === null || arr[i] === undefined ? NaN : +arr[i]));
    F.chart(box, { xType: 'band', x: ks, height: 250, label: `${sr.name} 행사가별 미결제약정(장중 실시간, 임시)`, yFmt: (y) => d3.format('~s')(y), xFmt: (k) => th(k, 0),
      vlines: [near], vlineLabel: `코스피200 ${th(last.spot, 2)}(가장 가까운 행사가)`, tipX: (k) => `행사가 ${th(k, 1)}`,
      tipExtra: (j) => { const i = idx[j]; return `전일 대비 미결제 콜 ${sn(+sr.dC[i])} · 풋 ${sn(+sr.dP[i])} · 거래량(임시) 콜 ${th(+sr.vC[i], 0)} · 풋 ${th(+sr.vP[i], 0)} · 받은 시각 ${sr.tC[i] || '—'}`; },
      series: [{ name: '콜 미결제', color: '#e5484d', type: 'bar', y: v(sr.oiC), fmt: (y) => th(y, 0) }, { name: '풋 미결제', color: '#3b82f6', type: 'bar', y: v(sr.oiP), fmt: (y) => th(y, 0) }] });
  }
  function onMsg(j) { if (!j || j.type !== 'chain') return; last = j; fillSel(); draw(); }
  function open() {
    if (ws && ws.readyState < 2) return;
    try { ws = new WebSocket(`wss://${HOST}/sub?ch=opt`); } catch (e) { return; }
    ws.onmessage = (ev) => { try { onMsg(JSON.parse(ev.data)); retry = 2000; } catch (e) { /* 다른 종류 글 */ } };
    ws.onclose = () => { clearTimeout(timer); timer = setTimeout(open, retry); retry = Math.min(retry * 2, 60000); };
    ws.onerror = () => { try { ws.close(); } catch (e) { /* 이미 닫힘 */ } };
  }
  function start() {
    const s = $('s-exp-live'); if (!s) return;
    s.addEventListener('change', draw);
    status('불러오는 중…');
    fetch(`https://${HOST}/last?ch=opt`, { cache: 'no-store' }).then((r) => r.json()).then((o) => { if (o && o.chain) onMsg(o.chain); else { status('아직 받은 장중 값이 없음'); draw(); } })
      .catch(() => status('실시간 중계에 연결하지 못함 — 위 표(계산 때 값)를 보십시오', 'fo-up')).finally(open);
    let lw = window.innerWidth; window.addEventListener('resize', () => { if (window.innerWidth !== lw) { lw = window.innerWidth; draw(); } });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
