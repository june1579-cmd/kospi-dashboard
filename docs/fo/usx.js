// 12절 — 미국 23시간 거래: 한국 낮에도 움직이는 미국 시세 (2026-12-08).
// 자료: main 의 docs/fo/data/usx.json (워크플로 usx — 화~금 07:27 · 토 10:12 · 평일 15:49·18:07 KST, usx/collect.py). 세션 시간표 계산은 usx/sessions.py 와 같은 규칙.
// 이 파일은 그리기만 하고 숫자를 만들지 않는다. 받지 못했거나 아직 그 시각이 안 된 값은 '—'.
(function () {
  const RAW = 'https://raw.githubusercontent.com/june1579-cmd/kospi-dashboard/';
  const $ = id => document.getElementById(id);
  if (!$('x-meta')) return;
  const no = v => v === null || v === undefined || v === '' || (typeof v === 'number' && isNaN(v));
  const f = (v, n = 2) => no(v) ? '—' : (+v).toLocaleString('ko-KR', {minimumFractionDigits: n, maximumFractionDigits: n});
  const sg = (v, n = 2) => no(v) ? '—' : (v > 0 ? '+' : '') + f(v, n);
  const col = v => no(v) || +v === 0 ? '' : (+v > 0 ? 'color:var(--up)' : 'color:var(--dn)');
  const esc = s => String(s == null ? '' : s).replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
  const td = (h, o = {}) => `<td${o.num ? ' class="fo-num"' : ''}${o.st ? ` style="${o.st}"` : ''}>${h}</td>`;
  const pc = v => td(no(v) ? '—' : sg(v) + '%', {num: 1, st: col(v)});
  const wrap = (head, rows) => `<div class="fo-tw"><table class="fo-t"><thead>${head}</thead><tbody>${rows.join('')}</tbody></table></div>`;
  const th = (t, o = {}) => `<th${o.num ? ' class="fo-num"' : ''}${o.span ? ` colspan="${o.span}" style="text-align:center"` : ''}${o.rows ? ` rowspan="${o.rows}"` : ''}>${esc(t)}</th>`;
  const WD = ['일', '월', '화', '수', '목', '금', '토'];
  const wd = d => new Date(d + 'T12:00:00Z').getUTCDay();
  const md = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
  const day = d => no(d) ? '—' : `${md(d)}(${WD[wd(d)]})`;
  const add = (d, n) => { const t = new Date(d + 'T12:00:00Z'); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
  const parts = tz => { const o = {}; new Intl.DateTimeFormat('en-CA', {timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).formatToParts(new Date()).forEach(p => { o[p.type] = p.value; }); return o; };
  const nyDiff = d => 21 - +new Intl.DateTimeFormat('en-CA', {timeZone: 'America/New_York', hour: '2-digit', hourCycle: 'h23'}).format(new Date(d + 'T12:00:00Z'));   // 그날의 한국 − 뉴욕 시차(겨울 14, 서머타임 13)
  const NAMES = {overnight: '야간 세션', pre: '프리마켓', regular: '정규장', post: '애프터마켓', pause: '쉬는 시간', closed: '휴장'};
  let J = null;

  // 지금 미국이 어느 세션인가 — usx/sessions.py 의 stage() 와 같은 규칙(뉴욕 벽시계 기준, 20시부터는 다음 거래일)
  function cal() {
    const c = J.cal || {}, hol = new Set(c.holidays || []), early = new Set(c.early || []), start = c.start || '2026-12-07';
    const isTD = d => wd(d) >= 1 && wd(d) <= 5 && !hol.has(d);
    return {hol, early, start, isTD, nextTD: d => { do { d = add(d, 1); } while (!isTD(d)); return d; }};
  }
  function stageNow() {
    const C = cal(), n = parts('America/New_York'), k = parts('Asia/Seoul'), d = `${n.year}-${n.month}-${n.day}`, hm = +n.hour * 60 + +n.minute;
    const t = (hm >= 1200 || !C.isTD(d)) ? C.nextTD(d) : d, prev = add(t, -1), e = C.early.has(t), regEnd = e ? 780 : 960, postEnd = e ? 1020 : 1200;
    let key = 'closed';
    if (t >= C.start && ((d === prev && hm >= 1260) || (d === t && hm < 240))) key = 'overnight';
    else if (d === t && hm >= 240 && hm < 570) key = 'pre';
    else if (d === t && hm >= 570 && hm < regEnd) key = 'regular';
    else if (d === t && hm >= regEnd && hm < postEnd) key = 'post';
    else if (hm >= 1200 && hm < 1260 && C.isTD(d) && t >= C.start && prev === d) key = 'pause';
    return {key, t, kst: `${k.hour}:${k.minute}`, ny: `${n.hour}:${n.minute}`};        // t: 지금 열린(또는 다음에 열릴) 미국 거래일
  }

  function drawTimes() {
    const C = cal(), st = stageNow(), t = st.t, prev = add(t, -1), diff = nyDiff(t), e = C.early.has(t), regEnd = e ? 780 : 960, postEnd = e ? 1020 : 1200;
    const K = (d, hm) => { const x = hm + diff * 60, dd = add(d, Math.floor(x / 1440)), m = x % 1440; return {d: dd, t: String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')}; };
    const span = (d1, a, d2, b) => { const x = K(d1, a), y = K(d2, b); return `${md(x.d)} ${x.t}~${x.d === y.d ? '' : md(y.d) + ' '}${y.t}`; };
    const hm = v => String(Math.floor(v / 60)).padStart(2, '0') + ':' + String(v % 60).padStart(2, '0');
    const ovOpen = prev === add(t, -1) && (wd(prev) === 0 || C.isTD(prev));                                    // 앞 날이 일요일이거나 거래일이면 야간 세션이 열림(휴일 저녁은 확인 전)
    const nextOv = C.isTD(add(t, 1));                                                                          // 이 거래일 저녁 21시에 다음 야간 세션이 이어지는가(금요일·휴일 전날은 아님)
    const R = [
      ['overnight', '야간 세션', t < C.start ? '없음(2026-12-07 전)' : span(prev, 1260, t, 240) + (ovOpen ? '' : ' — 휴일 저녁이라 열리는지 확인 전'), '21:00~04:00',
        '2026-12-07 새로 생긴 시간. 한국 낮에 열림. 지정가 주문만 받고 거래가 적음. 21:00부터의 체결은 다음 거래일 것으로 기록됨'],
      ['pre', '프리마켓', span(t, 240, t, 570), '04:00~09:30', '정규장 전 거래(전부터 있던 시간)'],
      ['regular', '정규장', span(t, 570, t, regEnd), '09:30~' + hm(regEnd), '공식 시가·종가가 정해지는 시간. S&P500·나스닥100 지수, 옵션·VIX 는 그대로 여기 기준' + (e ? ' — 이날은 조기 마감' : '')],
      ['post', '애프터마켓', span(t, regEnd, t, postEnd), hm(regEnd) + '~' + hm(postEnd), '정규장 뒤 거래(전부터 있던 시간). 장 마감 뒤 실적 발표의 반응이 여기서 먼저 나옴. 아래 표의 값은 한국투자 분봉이 주는 뉴욕 ' + hm(regEnd + 180) + '까지'],
      ['pause', '쉬는 시간', nextOv && !e ? span(t, 1200, t, 1260) : '주말·휴장으로 이어짐', nextOv && !e ? '20:00~21:00' : '—', '거래소가 쉬는 한 시간(국내 증권사 주간거래는 대체거래소로 이어짐)'],
    ];
    $('x-times').innerHTML = wrap('<tr>' + th('세션') + th('한국 시각') + th('뉴욕 시각') + '</tr>', R.map(r => `<tr${r[0] === st.key ? ' class="fo-hl"' : ''}>` +
      td(`<b>${esc(r[1])}</b><br><span class="fo-mut">${esc(r[4])}</span>`) + td(esc(r[2]), {st: 'white-space:nowrap'}) + td(esc(r[3]), {st: 'white-space:nowrap'}) + '</tr>'));
    const nowTxt = st.key === 'closed' ? `지금 미국 주식시장은 <b>쉬는 중</b> · 다음 거래일 ${day(t)}` : `지금 미국은 <b>${NAMES[st.key]}</b> · 미국 거래일 ${day(t)}`;
    $('x-meta').innerHTML = `${nowTxt} <span class="fo-mut">(한국 ${esc(st.kst)} · 뉴욕 ${esc(st.ny)})</span> · 표 계산 시각 <b>${esc(J.built || '—')}</b>` +
      ((J.notes || []).length ? ` · <span style="color:var(--up)">${esc(J.notes.join(' / '))}</span>` : '');
    $('x-timecap').textContent = `미국 거래일 ${day(t)} 하루의 순서 — 한국 시각${diff === 13 ? '(서머타임)' : ''}` + (st.key === 'closed' ? '' : ' · 초록 줄이 지금');
  }

  function drawDay() {
    const days = J.days || [], D = days.find(x => x.date === $('x-day').value) || days[days.length - 1];
    if (!D) { $('x-now').innerHTML = '<p class="fo-msg">확인 불가 — 아직 받은 자료가 없습니다.</p>'; $('x-daycap').textContent = ''; return; }
    const head = '<tr>' + th('종목', {rows: 2}) + th('기준 종가($)', {rows: 2, num: 1}) + th('애프터마켓 끝', {rows: 2, num: 1}) + th('야간 세션 — 한국 시각', {span: 5}) + th('프리마켓', {span: 2}) + th('정규장 종가', {rows: 2, num: 1}) + th('가장 늦은 값', {rows: 2, num: 1}) + th('야간 거래량(주)', {rows: 2, num: 1}) + '</tr>' +
      '<tr>' + ['첫 값', '13:00', '14:50', '15:30', '끝', '20:00', '끝'].map(x => th(x, {num: 1})).join('') + '</tr>';
    const rows = D.rows.map(r => '<tr>' + td(`<b>${esc(r.name)}</b><br><span class="fo-mut">${esc(r.sym)}</span>`) +
      td(f(r.ref) + (r.ref_src && r.ref_src !== '공식 종가' ? ' <span class="fo-mut">(1분봉)</span>' : '') + (no(r.ref_chg) ? '' : `<br><span style="${col(r.ref_chg)}">그날 ${sg(r.ref_chg)}%</span>`), {num: 1}) +
      pc(r.r_post) + pc(r.r_open) + pc(r.r_1300) + pc(r.r_1450) + pc(r.r_1530) + pc(r.r_ov) + pc(r.r_pre2000) + pc(r.r_pre) + pc(r.r_reg) +
      (r.last ? td(`<b>${sg(r.last.r)}%</b><br><span class="fo-mut">${esc(r.last.stage)} ${esc(String(r.last.kst || '').slice(11))}</span>`, {num: 1, st: col(r.last.r)}) : td('—', {num: 1})) +
      td(no(r.ov_vol) ? '—' : f(r.ov_vol, 0), {num: 1}) + '</tr>');
    const ref = D.rows[0] ? D.rows[0].ref_date : null;
    $('x-daycap').innerHTML = `미국 거래일 <b>${day(D.date)}</b> — 기준은 <b>${day(ref)} 정규장 종가</b>(그 아래 작은 글씨는 그날 정규장 등락). 등락률은 전부 이 기준 대비(%)`;
    $('x-now').innerHTML = wrap(head, rows);
  }

  function drawHist() {
    const s = $('x-sym').value, H = (J.hist || []).slice().reverse().filter(h => h[s]);
    const head = '<tr>' + th('미국 거래일(한국 날짜)') + ['애프터마켓 끝', '야간 세션 첫 값', '한국 15:30', '야간 세션 끝', '프리마켓 끝', '정규장 종가', '대체거래소 한국 15:30'].map(x => th(x, {num: 1})).join('') + '</tr>';
    $('x-hist').innerHTML = H.length ? wrap(head, H.map(h => { const v = h[s]; return '<tr>' + td(day(h.date)) + pc(v.r_post) + pc(v.r_open) + pc(v.r_1530) + pc(v.r_ov) + pc(v.r_pre) + pc(v.r_reg) + pc(v.r_d1530) + '</tr>'; })) : '<p class="fo-msg">확인 불가 — 기록이 아직 없습니다.</p>';
  }

  function draw(j) {
    J = j;
    $('x-day').innerHTML = (J.days || []).slice().reverse().map((d, i) => `<option value="${esc(d.date)}">${day(d.date)}${i === 0 ? ' — 가장 새 날' : ''}</option>`).join('');
    drawTimes(); drawDay(); drawHist();
    $('x-day').addEventListener('change', drawDay); $('x-sym').addEventListener('change', drawHist);
    setInterval(drawTimes, 60000);
  }

  fetch(RAW + 'main/docs/fo/data/usx.json?v=' + Date.now(), {cache: 'no-store'}).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(draw)
    .catch(e => { $('x-meta').innerHTML = '<span style="color:var(--up)">확인 불가 — 미국 23시간 자료를 읽지 못했습니다(' + esc(e.message) + ').</span>'; });
})();
