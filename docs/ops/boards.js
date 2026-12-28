// 총괄 웹판의 '판별 용도·성적' 칸(2026-12-11 사용자 요청 — 대시보드 각각의 의미·용도와 검증 상태, 에이전트 처리·효과를 한곳에서).
// data/boards.json(ops/boards.py 가 매일 ops-audit 07:17 에 판별 자료 파일에서 다시 읽어 만듦)을 읽기만 한다. 칸을 처음 열 때 hub.js 가 부른다. 노랑 신호 없음.
window.OPSBOARDS = function () {
  'use strict';
  if (window.OPSBOARDS_DONE) return; window.OPSBOARDS_DONE = true;   // 한 번만 그림(주소 #bd 로 바로 열면 hub.js 보다 이 파일이 늦게 읽혀 아래에서 스스로 부름)
  function $(id) { return document.getElementById('b-' + id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  var GR = {'통과': ['pass', '●'], '일부 통과': ['part', '◑'], '관찰': ['watch', '◆'], '미달': ['fail', '▲'], '채점 없음': ['none', '○'], '해당 없음': ['na', '–'], '멈춤': ['stop', '■'], '확인 불가': ['na', '?']};
  function gbadge(g) { var m = GR[g] || ['na', '?']; return '<span class="gb g-' + m[0] + '"><i>' + m[1] + '</i>' + esc(g || '확인 불가') + '</span>'; }
  var AP = {'좋음': ['pass', '●'], '보통': ['watch', '◆'], '미흡': ['fail', '▲'], '확인됨': ['pass', '●'], '반영됨': ['pass', '●'], '운영 확인': ['pass', '●'], '재는 중': ['watch', '◆'], '아직 없음': ['none', '○'], '해당 없음': ['na', '–'], '확인 불가': ['na', '?']};
  function abadge(k, v) { var m = AP[v] || ['na', '?']; return '<span class="gb g-' + m[0] + '"><i>' + m[1] + '</i>' + esc(k) + ' ' + esc(v) + '</span>'; }
  var QS = {open: '자동 진행 대기', needs_approval: '승인 필요', approved: '승인됨 · 진행 대기', in_progress: '진행 중', done: '완료', failed: '실패', rejected: '거절됨', withdrawn: '거둠', on_hold: '보류',
            waiting: '시험 대기', needs_data: '자료 기다림', shadow: '그림자 시험', tested_fail: '시험 탈락', on: '반영'};
  var UI = {g: '', gr: ''};
  var BF = null;   // 2026-12-13 사용자 요청 '판마다 예측이 가장 잘 맞는 부분' — data/bestfit.json(ops/bestfit.py, bestfit 워크플로 매주 토)
  var HZ = ['실시간', '분', '시', '일', '월', '년'];
  function srcShort(s) { s = String(s || ''); return s.indexOf('실전') === 0 ? '실전' : (s.indexOf('재현') >= 0 ? '재현' : (s.indexOf('과거') === 0 ? '과거 검증' : '정직한 시험')); }
  function bfLine(p) {
    var tag = p.ok70 ? '<span class="bt ok">70% 인정</span>' : (!p.skill ? '<span class="bt nx">기준선과 차이 불확실</span>' : '');
    var cond = p.cond && ['전체', '실전 전체', '기본 설정'].indexOf(p.cond) < 0 ? ' — ' + esc(p.cond) : '';
    return '<li title="' + esc((p.src || '') + (p.note ? ' · ' + p.note : '') + (p.why ? ' · ' + p.why : '')) + '"><b class="r">' + esc(p.rate) + '%</b><span class="p">' + esc(p.part) + cond + '</span>' +
      '<em>기준선 ' + (p.base == null ? '없음' : esc(p.base) + '%') + ' · ' + esc(p.n) + esc(p.unit || '일') + (p.h1 != null ? ' · 앞·뒤 ' + esc(p.h1) + '/' + esc(p.h2) + '%' : '') + ' · ' + srcShort(p.src) + '</em>' + tag + '</li>';
  }
  function bfBlock(id) {
    if (!BF) return '';
    var b = (BF.boards || []).filter(function (x) { return x.id === id; })[0];
    if (!b) return '';
    var top = b.top3 || [], rp = !top.length && (b.replay3 || []).length;
    var L = (b.live3 || []).length ? b.live3 : (b.live_small || []);
    return '<div class="bf"><div class="bf-h">가장 잘 맞는 부분 <small>적중률 · 기준선 · 표본 · 근거</small></div>' +
      (top.length ? '<ol>' + top.map(bfLine).join('') + '</ol>' :
        rp ? '<div class="bf-n">정직한 시험으로 표본이 되는 칸이 없어 재현값(참고)만:</div><ol>' + b.replay3.map(bfLine).join('') + '</ol>' : '<div class="bf-n">표본이 되는 칸 없음</div>') +
      (L.length ? '<div class="bf-l"><span>실전</span>' + L.slice(0, 2).map(function (p) { return esc(p.part) + ' ' + esc(p.rate) + '%(' + esc(p.n) + esc(p.unit || '일') + (p.n < 20 ? ' · 표본 작음' : '') + ')'; }).join(' · ') + '</div>' : '') +
      '</div>';
  }
  function drawBest() {
    if (!BF) { $('best').innerHTML = '<div class="note">가장 잘 맞는 부분 자료(data/bestfit.json)가 아직 없습니다 — bestfit 워크플로가 만들면 보입니다.</div>'; return; }
    var nm = {}; (BF.boards || []).forEach(function (b) { nm[b.id] = b.name; });
    var R = BF.rule || {};
    $('best').innerHTML = '<div class="meta">기준 <b>' + esc(BF.built) + '</b> · 칸 ' + esc(BF.n_parts) + '개를 실제 값과 맞대 봄 · 70% 인정 ' + esc(BF.n_ok70) + '칸 · 투자 권유 아님</div>' +
      '<div class="tw"><table class="hz"><thead><tr><th>단위</th><th>70% 넘게 맞히는 부분(앞·뒤 절반 모두 70% 이상, 기준선보다 나음)</th></tr></thead><tbody>' + HZ.map(function (h) {
        var xs = (BF.horizons || {})[h] || [];
        return '<tr><td class="u">' + esc(h) + '</td><td>' + (xs.length ? '<ol>' + xs.slice(0, 6).map(function (p) { return '<li><b>' + esc(nm[p.board] || p.board) + '</b> ' + bfLine(p).replace(/^<li[^>]*>|<\/li>$/g, '') + '</li>'; }).join('') + '</ol>' + (xs.length > 6 ? '<div class="bf-n">그 밖 ' + (xs.length - 6) + '칸</div>' : '') : '<span class="bf-n">없음</span>') + '</td></tr>';
      }).join('') + '</tbody></table></div>' +
      '<details class="lg"><summary>고르는 기준</summary>' + ['hit', 'base', 'ok70', 'cond', 'note'].map(function (k) { return R[k] ? '<div>' + esc(R[k]) + '</div>' : ''; }).join('') +
      '<div>뺀 판: ' + Object.keys(BF.excluded || {}).map(function (k) { return esc(BF.excluded[k]); }).join(' · ') + '</div></details>';
  }
  // 개선 성적표: 끝난 개선마다 결론 하나(맞음·일부·빗나감·기다림·기록 없음)와 묶음별 빗나간 비율. 자료 data/effects.json(ops/effects.py 가 매일 07:17 에 만듦)
  function drawEff(E) {
    if (!E || !E.sum) { $('eff').innerHTML = '<div class="note">개선 성적표 자료(data/effects.json)가 아직 없습니다 — 내일 07:17 점검 때 만들어집니다.</div>'; return; }
    var s = E.sum, L = s.ledger || {}, G = {}; (E.groups || []).forEach(function (g) { G[g.dim] = g.rows || []; });
    function tbl(dim, lim) {
      return '<div class="tw"><table><thead><tr><th>' + esc(dim) + '</th><th class="num">끝남</th><th class="num">맞음</th><th class="num">빗나감</th><th class="num">빗나간 비율</th></tr></thead><tbody>' + (G[dim] || []).slice(0, lim || 12).map(function (r) {
        return '<tr><td>' + esc(r.key) + (r.often ? ' <span class="tag hi">자주 빗나감</span>' : '') + '</td><td class="num">' + esc(r.done) + '</td><td class="num">' + esc(r.ok) + (r.part ? '+일부 ' + esc(r.part) : '') + '</td><td class="num">' + esc(r.miss) + '</td><td class="num">' + esc(r.rate) + '%</td></tr>';
      }).join('') + '</tbody></table></div>';
    }
    function one(id, tag, title, kv) {      // 항목 한 장 — 휴대전화에서도 읽히게 표 대신 카드로
      return '<div><div class="h"><b class="qid">' + esc(id) + '</b>' + (tag ? ' <span class="tag">' + esc(tag) + '</span>' : '') + '</div>' + (title ? '<div class="t">' + esc(title) + '</div>' : '') +
        kv.map(function (k) { return '<div class="k"><span>' + esc(k[0]) + '</span>' + esc(k[1]) + '</div>'; }).join('') + '</div>';
    }
    $('eff').innerHTML = '<div class="meta">기준 <b>' + esc(E.built) + '</b> · 끝난 개선 <b>' + esc(s.done) + '건</b> · 맞음 ' + esc(s.ok) + ' · 일부 ' + esc(s.part) + ' · <b>빗나감 ' + esc(s.miss) + '(' + esc(s.rate) + '%)</b> · 확인할 날이 남음 ' + esc(s.wait) + ' · 확인 기록 없음 ' + esc(s.none) + '</div>' +
      '<div class="note" style="margin:0 0 8px">확인 장부에 적힌 ‘미달’은 ' + esc(L['미달'] || 0) + '건입니다. 같은 까닭으로 다시 난 고장까지 세면 ' + esc(s.miss) + '건이 빗나갔고, 그 가운데 ' + esc(s.said_ok) + '건은 장부에 ‘맞음’으로 적혀 있었습니다.</div>' +
      tbl('무엇을 고쳤나') +
      ((E.often || []).length ? '<div class="note">‘자주 빗나감’이 붙은 묶음은 새 제안을 하루 한 건까지만 올리고, 숫자로 잴 방법을 함께 적게 합니다.</div>' : '') +
      '<h3 style="margin-top:14px">빗나간 것 <small>' + (E.miss || []).length + '건 · 새것부터</small></h3>' +
      ((E.miss || []).length ? '<div class="ms">' + E.miss.slice(0, 20).map(function (x) {
        return one(x.id, x.led ? '장부에는 맞음' : '', x.title, [['예상한 효과', x.expect || '적지 않음'], ['실제', x.why]]);
      }).join('') + '</div>' : '<div class="note">빗나간 것이 없습니다.</div>') +
      ((E.auto || []).length ? '<h3 style="margin-top:14px">숫자로 자동 확인한 것 <small>정한 날 다음 아침에 GitHub 가 값을 직접 읽음</small></h3><div class="ms">' + E.auto.slice(0, 20).map(function (x) {
        return one(x.id, x.verdict, x.what, [['기대', x.expect], ['잰 값', x.actual + ' (기준 ' + x.want + ')'], ['확인한 날', String(x.at || '').slice(5).replace('-', '/')]]);
      }).join('') + '</div>' : '') +
      '<details class="lg"><summary>올린 곳별 · 종류별로 보기</summary>' + tbl('올린 곳') + '<div style="height:8px"></div>' + tbl('종류 · 위험') + '<div>' + esc(E.note || '') + '</div></details>';
  }
  fetch('data/boards.json?t=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(function (D) {
    if (!D) { $('meta').textContent = '판별 용도·성적 자료(data/boards.json)를 불러오지 못했습니다 — 내일 07:17 점검 때 다시 만들어집니다.'; return; }
    $('meta').innerHTML = '기준 <b>' + esc(D.built) + '</b> · 판별 자료 파일에서 매일 다시 읽음 · 용도 글은 ops/hub/boards_meta.json · 투자 권유 아님';
    // 한눈에
    var order = ['통과', '일부 통과', '관찰', '미달', '채점 없음', '해당 없음', '멈춤'];
    $('tiles').innerHTML = order.filter(function (k) { return (D.summary || {})[k]; }).map(function (k) {
      return '<button class="tile" data-gr="' + esc(k) + '"><div class="v">' + D.summary[k] + '</div><div class="l">' + gbadge(k) + '</div></button>';
    }).join('');
    $('legend').innerHTML = order.filter(function (k) { return (D.grades || {})[k]; }).map(function (k) { return gbadge(k) + ' ' + esc(D.grades[k]); }).join('<br>');
    function draw() {
      var xs = (D.boards || []).filter(function (b) { return (!UI.g || b.g === UI.g) && (!UI.gr || b.grade === UI.gr); });
      var gname = {}; (D.groups || []).forEach(function (g) { gname[g[0]] = g[1]; });
      $('boards').innerHTML = xs.length ? xs.map(function (b) {
        var t = b.trade;
        return '<div class="pcard">' +
          '<div class="top"><span class="name"><a href="' + esc(b.link) + '" target="_blank" rel="noopener">' + esc(b.name) + '</a><small>' + esc(gname[b.g] || '') + '</small></span>' + gbadge(b.grade) + '</div>' +
          '<div class="what">' + esc(b.what) + '</div>' +
          '<div class="kv"><span>쓰는 때</span><b>' + esc(b.when) + '</b><span>용도</span><b>' + esc(b.use) + '</b></div>' +
          ((b.facts || []).length ? '<div class="facts">' + b.facts.map(function (f) { return '<div><span>' + esc(f[0]) + '</span><b>' + esc(f[1]) + '</b></div>'; }).join('') + '</div>' : '') +
          ((b.flags || []).length ? '<div class="flags">' + b.flags.map(function (f) { return '<div>▲ ' + esc(f) + '</div>'; }).join('') + '</div>' : '') +
          bfBlock(b.id) +
          (t ? '<details class="tr"><summary>실제 매매로 옮기면(모의투자) — ' + esc(t.line) + '</summary>' + (t.notes || []).map(function (n) { return '<div>' + esc(n) + '</div>'; }).join('') + '</details>' : '') +
          '<div class="foot"><span>고치는 곳: ' + esc(b.owner) + '</span><span>' + (b.fresh ? '자료 ' + esc(b.fresh) : '') + '</span></div></div>';
      }).join('') : '<div class="note">고른 조건에 맞는 판이 없습니다.</div>';
      var gl = [['', '전체 ' + (D.boards || []).length]].concat((D.groups || []).map(function (g) { return [g[0], g[1] + ' ' + (D.boards || []).filter(function (b) { return b.g === g[0]; }).length]; }));
      $('chips').innerHTML = gl.map(function (x) { return '<button class="chip" aria-pressed="' + (x[0] === UI.g) + '" data-g="' + esc(x[0]) + '">' + esc(x[1]) + '</button>'; }).join('') +
        (UI.gr ? '<button class="chip" aria-pressed="true" data-gr="">' + esc(UI.gr) + ' ✕</button>' : '');
    }
    document.getElementById('tab-bd').addEventListener('click', function (e) {
      var c = e.target.closest('[data-g],[data-gr]'); if (!c) return;
      if (c.hasAttribute('data-g')) UI.g = c.getAttribute('data-g');
      if (c.hasAttribute('data-gr')) UI.gr = UI.gr === c.getAttribute('data-gr') ? '' : c.getAttribute('data-gr');
      draw();
    });
    draw();
    fetch('data/bestfit.json?t=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(function (B) { BF = B; drawBest(); if (B) draw(); });
    // 에이전트 처리·효과
    $('agents').innerHTML = (D.agents || []).map(function (a) {
      return '<div class="pcard"><div class="top"><span class="name">' + esc(a.name) + '</span><span class="badges">' + abadge('처리', a.proc) + abadge('효과', a.effect) + '</span></div>' +
        '<div class="what">' + esc(a.scope) + '</div>' +
        '<div class="facts">' + (a.handled || []).concat(a.eff || []).map(function (f) { return '<div><span>' + esc(f[0]) + '</span><b>' + esc(f[1]) + '</b></div>'; }).join('') + '</div></div>';
    }).join('');
    // 개선 성적표(2026-12-28 U-1228-6) — 예상한 효과와 실제
    fetch('data/effects.json?t=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(drawEff);
    // 정리안
    var P = D.proposals || [];
    $('props').innerHTML = P.length ? '<div class="tw"><table><thead><tr><th>번호</th><th>판</th><th>내용</th><th>상태</th></tr></thead><tbody>' + P.map(function (p) {
      return '<tr><td class="qid">' + esc(p.id) + '</td><td>' + esc(p.system || '') + '</td><td>' + esc(p.title) + '</td><td>' + esc(QS[p.status] || p.status) + '</td></tr>';
    }).join('') + '</tbody></table></div>' : '<div class="note">올라온 정리안이 없습니다.</div>';
    $('foot').textContent = D.note || '';
  });
};
(function () { var t = document.getElementById('tab-bd'); if (t && !t.hidden) window.OPSBOARDS(); })();
