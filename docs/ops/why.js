/* 총괄 웹판 — '수익이 나지 않는 이유 · 나아지려면' 칸 (2026-12-13 사용자 요청 "오늘 나눈 대화에서 수익이 나아지지않는 이유를 찾고 나아지기위해 필요한 것을 찾아").
   자료: data/why.json (ops/why_build.py 가 why-test 워크플로 결과에서 줄여 만든 것 — 한 번 시험한 결과라 자동으로 바뀌지 않는다).
   웹판(docs/ops)과 claude.ai 총괄 웹판이 같은 파일을 쓴다: 자리(<div id="why-box">)만 있으면 스스로 그리고, 꾸밈도 여기서 넣는다. 읽기만 한다. 노랑 신호 없음. */
(function () {
  'use strict';
  var box = document.getElementById('why-box'); if (!box) return;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function pct(v) { return v == null ? '<span class="why-na">확인 불가</span>' : (v > 0 ? '+' : (v < 0 ? '−' : '')) + Math.abs(v).toFixed(2) + '%'; }
  function num(n) { return n == null ? '' : String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  var css = '#why-box{font-size:13.5px;line-height:1.6}#why-box .why-meta{color:var(--t3);font-size:12.5px;margin-bottom:8px}' +
    '#why-box .why-head{background:var(--card2,#262b31);border:1px solid var(--line);border-left:4px solid #338ced;border-radius:10px;padding:10px 12px;font-size:15px;font-weight:650;color:var(--t1);margin-bottom:10px}' +
    '#why-box h3{font-size:14.5px;margin:16px 0 6px;color:var(--t1)}#why-box h3 small{color:var(--t3);font-weight:400;margin-left:6px;font-size:12px}' +
    '#why-box ol{margin:4px 0 0;padding-left:20px}#why-box ol li{margin:7px 0}#why-box ol li b{color:var(--t1)}#why-box ol li span{display:block;color:var(--t2)}' +
    '#why-box .why-tw{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:10px;margin:6px 0}' +
    '#why-box table{border-collapse:collapse;width:100%;min-width:520px;font-size:12.5px}#why-box th,#why-box td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}' +
    '#why-box th{color:var(--t3);font-weight:500;background:var(--card,#1f2328)}#why-box td:first-child,#why-box th:first-child{text-align:left;white-space:normal;min-width:190px;color:var(--t1)}' +
    '#why-box tr:last-child td{border-bottom:0}#why-box td{font-variant-numeric:tabular-nums;color:var(--t2)}#why-box td.why-m{color:var(--t1);font-weight:650}' +
    '#why-box .why-b{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11.5px;border:1px solid var(--line);color:var(--t3)}#why-box .why-b.ok{color:#0aac23;border-color:#0aac23}#why-box .why-b.as{color:#7fb6f5;border-color:#338ced}' +
    '#why-box .why-v{color:var(--t2);margin:2px 0 4px}#why-box .why-na{color:var(--t3)}#why-box .why-dir{border-top:1px solid var(--line);margin-top:12px;padding-top:2px}' +
    '#why-box .why-ch{border:1px solid var(--line);border-radius:10px;padding:8px 8px 4px;margin:6px 0;background:var(--card,#1f2328)}#why-box .why-ch svg{width:100%;height:auto;display:block}' +
    '#why-box .why-lg{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--t2);padding:2px 4px 6px}#why-box .why-lg i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:5px;vertical-align:middle}' +
    '#why-box details{margin-top:10px;color:var(--t3);font-size:12.5px}#why-box details div{margin:3px 0}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  function chart(P) {
    var W = Math.max(300, Math.min(900, (box.clientWidth || 640) - 18)), H = W < 500 ? 210 : 240, L = 40, R = 10, T = 12, B = 28, xs = P.min, narrow = W < 500, S = [['대장주', P.lead, '#e76624'], ['테마 평균', P.theme, '#338ced'], ['5종목 평균', P.all, '#8b939c']];
    var lo = 0, hi = 0; S.forEach(function (s) { s[1].forEach(function (v) { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }); });
    lo = Math.floor(lo * 2) / 2; hi = Math.max(0.5, Math.ceil(hi * 2) / 2);
    var x = function (m) { return L + (m - xs[0]) / (xs[xs.length - 1] - xs[0]) * (W - L - R); }, y = function (v) { return T + (hi - v) / (hi - lo) * (H - T - B); };
    var g = '';
    for (var v = lo; v <= hi + 1e-9; v += 0.5) g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="' + (Math.abs(v) < 1e-9 ? '#7d8691' : '#2c3238') + '" stroke-width="1"/>' +
      '<text x="' + (L - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end" font-size="11" fill="#7d8691">' + (v > 0 ? '+' : '') + v.toFixed(1) + '</text>';
    (narrow ? [-60, 0, 60, 120] : [-60, -30, 0, 30, 60, 90, 120]).forEach(function (m) {
      g += '<text x="' + x(m) + '" y="' + (H - 9) + '" text-anchor="' + (m === -60 ? 'start' : (m === 120 ? 'end' : 'middle')) + '" font-size="11" fill="#7d8691">' + (m === 0 ? '판정' : (m > 0 ? '+' : '−') + Math.abs(m) + '분') + '</text>';
    });
    g += '<line x1="' + x(0) + '" x2="' + x(0) + '" y1="' + T + '" y2="' + (H - B) + '" stroke="#a3abb5" stroke-width="1" stroke-dasharray="4 3"/>';
    S.forEach(function (s) {
      var d = ''; s[1].forEach(function (v, i) { if (v != null) d += (d ? 'L' : 'M') + x(xs[i]).toFixed(1) + ' ' + y(v).toFixed(1); });
      g += '<path d="' + d + '" fill="none" stroke="' + s[2] + '" stroke-width="2.2" stroke-linejoin="round"/>';
    });
    return '<div class="why-ch"><svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="강세 판정 앞뒤 값 흐름">' + g + '</svg>' +
      '<div class="why-lg">' + S.map(function (s) { return '<span><i style="background:' + s[2] + '"></i>' + s[0] + '</span>'; }).join('') + '<span>판정 때 값 = 0 · 비용 전 · 사건 ' + num(P.n) + '건 평균(%)</span></div></div>';
  }
  function rows(xs, wide) {
    return '<div class="why-tw"><table><thead><tr><th>꼴</th><th>거래</th><th>평균(비용 뺀 뒤)</th><th>앞 절반</th><th>뒤 절반</th><th>앞·뒤 모두 수익</th></tr></thead><tbody>' + xs.map(function (r) {
      var b = r.ok ? '<span class="why-b ok">예</span>' : '<span class="why-b">아니오</span>';
      if (r.note) b += ' <span class="why-b as">' + esc(r.note) + '</span>';
      var fn = r.fn != null ? ' <small>(' + r.fn + ')</small>' : '', bn = r.bn != null ? ' <small>(' + r.bn + ')</small>' : '';
      return '<tr><td>' + esc(r.label) + '</td><td>' + num(r.n) + '</td><td class="why-m">' + pct(r.mean) + '</td><td>' + pct(r.front) + fn + '</td><td>' + pct(r.back) + bn + '</td><td>' + b + '</td></tr>';
    }).join('') + '</tbody></table></div>';
  }
  function draw(D) {
    var c = D.counts || {};
    box.innerHTML = '<div class="why-meta">시험 <b>' + esc(D.built) + '</b> · ' + esc(D.scope) + ' · 한 번 시험한 결과(자동으로 바뀌지 않음) · 투자 권유 아님</div>' +
      '<div class="why-head">' + esc(D.head) + '</div>' +
      '<h3>수익이 나지 않는 이유 <small>큰 것부터</small></h3><ol>' + (D.reasons || []).map(function (r) { return '<li><b>' + esc(r.t) + '</b><span>' + esc(r.b) + '</span></li>'; }).join('') + '</ol>' +
      '<h3>강세 판정 앞뒤 값 흐름 <small>판정 전 60분 ~ 판정 뒤 120분</small></h3>' + chart(D.path) +
      '<h3>들어가는 시각을 옮기면 <small>강세로 올라선 순간 · 식으면 매도 · 거래당 평균</small></h3>' +
      '<div class="why-tw"><table><thead><tr><th>들어가는 시각</th><th>대장주(비용 뺀 뒤)</th><th>5종목 평균(비용 뺀 뒤)</th><th>대장주 비용 전</th><th>실제로 가능</th></tr></thead><tbody>' + (D.entry || []).map(function (e) {
        return '<tr><td>' + esc(e.when) + '</td><td class="why-m">' + pct(e.lead) + '</td><td>' + pct(e.all) + '</td><td>' + pct(e.g_lead) + '</td><td>' + (e.real ? '<span class="why-b ok">예</span>' : '<span class="why-b as">미리 알아야 함</span>') + '</td></tr>';
      }).join('') + '</tbody></table></div>' +
      '<h3>나아지는 길 네 방향 <small>기준 = 앞·뒤 절반 모두 수익 · 테마 쪽 실제로 할 수 있는 ' + num(c.theme_can) + '꼴 가운데 ' + num(c.theme_can_ok) + '꼴(모두 선물 매도 묶음), 지수 쪽 ' + num(c.index_all) + '꼴 가운데 ' + num(c.index_ok) + '꼴</small></h3>' +
      (D.dirs || []).map(function (d) { return '<div class="why-dir"><h3>' + esc(d.d) + '</h3><div class="why-v">' + esc(d.v) + '</div>' + rows(d.rows || []) + '</div>'; }).join('') +
      ((D.watch || []).length ? '<div class="why-dir"><h3>지켜볼 후보 <small>아직 증명되지 않음 — 앞 절반 표본이 15건 미만 · 괄호는 거래 수</small></h3>' + rows(D.watch) + '</div>' : '') +
      '<h3>나아지려면 필요한 것</h3><ol>' + (D.needs || []).map(function (r) { return '<li><b>' + esc(r.t) + '</b><span>' + esc(r.b) + '</span></li>'; }).join('') + '</ol>' +
      '<details><summary>읽을 때 주의할 점</summary>' + (D.notes || []).map(function (n) { return '<div>' + esc(n) + '</div>'; }).join('') + '</details>';
  }
  fetch('data/why.json?t=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(function (D) {
    if (!D) { box.innerHTML = '<div class="why-meta">수익이 나지 않는 이유 자료(data/why.json)를 불러오지 못했습니다.</div>'; return; }
    var lastW = -1;
    function paint() { lastW = box.clientWidth; try { draw(D); } catch (e) { box.innerHTML = '<div class="why-meta">그리는 중 오류: ' + esc(e && e.message) + '</div>'; } }
    paint();
    if (window.ResizeObserver) new ResizeObserver(function () {      // 탭이 가려져 있다가 열리거나 화면 폭이 바뀌면 그래프를 그 폭에 맞춰 다시 그린다
      var w = box.clientWidth; if (w && Math.abs(w - lastW) > 40) paint();
    }).observe(box);
  });
})();
