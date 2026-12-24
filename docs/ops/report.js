// 총괄 웹판의 '점검 보고' 칸 — 예전 운영 점검 웹판(2026-11-26, 업그레이드 에이전트)의 그리기 코드를 그대로 옮김(2026-12-09).
// data/ 의 latest.json·history.json·queue.json·audit_7d.json·claude_tasks.json·weekly.json 을 읽기만 한다. 칸을 처음 열 때 hub.js 가 부른다. 노랑 신호 없음.
window.OPSREPORT = function () {
  'use strict';
  var D = 'data/';
  function get(f) { return fetch(D + f + '?t=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
  function $(id) { return document.getElementById('r-' + id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n(v, suf) { return v == null || v === '' ? '—' : v + (suf || ''); }
  var ST = {'정상': ['정상', '●'], '문제': ['문제', '▲'], '개선 여지': ['개선', '◆'], '확인 불가': ['확인', '?']};
  function badge(s) { var m = ST[s] || ['확인', '?']; return '<span class="badge st-' + m[0] + '"><i>' + m[1] + '</i>' + esc(s || '확인 불가') + '</span>'; }
  var QS = {open: '자동 진행 대기', needs_approval: '승인 필요', approved: '승인됨 · 진행 대기', in_progress: '진행 중', done: '완료', failed: '실패', rejected: '거절됨', withdrawn: '거둠', on_hold: '보류'};
  function chips(el, list, cur, on) {
    el.innerHTML = list.map(function (x) { return '<button class="chip" aria-pressed="' + (x[0] === cur) + '" data-k="' + esc(x[0]) + '">' + esc(x[1]) + '</button>'; }).join('');
    el.onclick = function (e) { var b = e.target.closest('.chip'); if (!b) return; on(b.getAttribute('data-k')); };
  }
  function sortable(tbl, rows, cols, render) {
    var key = null, dir = 1;
    function draw() {
      var rs = rows.slice();
      if (key != null) rs.sort(function (a, b) { var x = cols[key].v(a), y = cols[key].v(b); if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
      tbl.innerHTML = '<thead><tr>' + cols.map(function (c, i) { return '<th class="' + (c.num ? 'num' : '') + '" data-i="' + i + '">' + esc(c.h) + (key === i ? (dir > 0 ? ' ↑' : ' ↓') : '') + '</th>'; }).join('') + '</tr></thead><tbody>' + rs.map(render).join('') + '</tbody>';
    }
    tbl.onclick = function (e) { var th = e.target.closest('th'); if (!th) return; var i = +th.getAttribute('data-i'); if (key === i) dir = -dir; else { key = i; dir = cols[i].num ? -1 : 1; } draw(); };
    draw();
  }

  Promise.all(['latest.json', 'history.json', 'queue.json', 'audit_7d.json', 'claude_tasks.json', 'weekly.json'].map(get)).then(function (r) {
    var L = r[0], H = r[1] || [], Q = (r[2] && r[2].items) || [], A = r[3], C = r[4], W = r[5];
    // 머리
    var m = [];
    if (L) m.push('마지막 평가 ' + esc(L.at) + ' · ' + (L.mode === 'weekly' ? '주간 정밀 점검' : '매일 점검') + (L.model ? ' · ' + esc(L.model) : ''));
    else m.push('아직 업그레이드 에이전트 평가가 없습니다(숫자 자료만 표시)');
    if (A) m.push('숫자 자료 ' + esc(A.generated_at) + ' (' + A.days + '일)');
    if (L && L.next) m.push('다음 점검 ' + esc(L.next));
    $('meta').innerHTML = m.join(' · ');
    if (L && L.headline) { $('headline').hidden = false; $('headline').textContent = L.headline; }
    // 타일
    var t = [], c = (L && L.counts) || {};
    ['정상', '개선 여지', '문제', '확인 불가'].forEach(function (k) { if (L) t.push([n(c[k] || 0), badge(k)]); });
    if (A) {
      var sc = A.workflows.filter(function (w) { return w.schedule && w.schedule.expected; });
      var ex = sc.reduce(function (s, w) { return s + w.schedule.expected; }, 0), ac = sc.reduce(function (s, w) { return s + Math.min(w.schedule.actual, w.schedule.expected); }, 0);
      t.push([n(A.summary.success_rate, '%'), '7일 실행 성공률']);
      t.push([ex ? Math.round(1000 * ac / ex) / 10 + '%' : '—', '예약 지킴률']);
      t.push([n(A.summary.failures), '7일 실패 실행']);
    }
    var open = Q.filter(function (q) { return q.status === 'open' || q.status === 'approved' || q.status === 'in_progress'; }).length;
    var appr = Q.filter(function (q) { return q.status === 'needs_approval'; }).length;
    t.push([open, '수리 대기 요청']); t.push([appr, '승인 필요']);
    $('tiles').innerHTML = t.map(function (x) { return '<div class="tile"><div class="v">' + x[0] + '</div><div class="l">' + x[1] + '</div></div>'; }).join('');
    // 시스템
    var sys = (L && L.systems) || [];
    if (!sys.length && A) sys = A.systems.map(function (s) {
      var st = s.failures ? '문제' : (s.flagged.length || s.stale.length ? '개선 여지' : '정상');
      return {label: s.label, status: st, summary: '자동 숫자 요약(평가 전)', metrics: [['7일 성공률', n(s.success_rate, '%')], ['실행', s.runs], ['실패', s.failures], ['표시된 워크플로', s.flagged.length]]};
    });
    $('sysnote').textContent = L ? '' : '평가 전 — 숫자만으로 임시 표시';
    $('systems').innerHTML = sys.length ? sys.map(function (s) {
      return '<div class="sys"><div class="top"><span class="name">' + esc(s.label) + '</span>' + badge(s.status) + '</div>' +
        (s.summary ? '<div class="sum">' + esc(s.summary) + '</div>' : '') +
        '<div class="kv">' + (s.metrics || []).map(function (kv) { return '<span>' + esc(kv[0]) + '</span><b>' + esc(kv[1]) + '</b>'; }).join('') + '</div>' +
        ((s.items || []).length ? '<div class="note">요청 ' + s.items.map(function (i) { return '<span class="qid">' + esc(i) + '</span>'; }).join(', ') + '</div>' : '') + '</div>';
    }).join('') : '<div class="empty">자료가 없습니다.</div>';
    // 발견
    var F = (L && L.findings) || [], fk = '전체';
    function drawF() {
      var xs = F.filter(function (f) { return fk === '전체' || f.kind === fk; });
      $('findings').innerHTML = xs.length ? xs.map(function (f) {
        return '<div class="f"><div class="h"><span class="tag">' + esc(f.kind) + '</span><span class="ttl">' + esc(f.title) + '</span>' + (f.queue_id ? '<span class="qid">' + esc(f.queue_id) + '</span>' : '') + (f.risk ? '<span class="tag">위험 ' + esc(f.risk) + '</span>' : '') + '</div>' +
          '<div class="d">' + (f.evidence ? '<b>근거</b> ' + esc(f.evidence) + '<br>' : '') + (f.proposal ? '<b>제안</b> ' + esc(f.proposal) : '') + '</div></div>';
      }).join('') : '<div class="empty">' + (L ? '해당하는 발견이 없습니다.' : '첫 평가 뒤에 표시됩니다.') + '</div>';
      chips($('fchips'), [['전체', '전체 ' + F.length]].concat(['고장', '개선', '불필요', '추가'].map(function (k) { return [k, k + ' ' + F.filter(function (f) { return f.kind === k; }).length]; })), fk, function (k) { fk = k; drawF(); });
    }
    drawF();
    // 대기열
    var qk = 'live';
    var QG = {live: function (q) { return ['open', 'approved', 'in_progress', 'needs_approval'].indexOf(q.status) >= 0; }, appr: function (q) { return q.status === 'needs_approval'; }, hold: function (q) { return q.status === 'on_hold'; }, end: function (q) { return ['done', 'failed', 'rejected', 'withdrawn'].indexOf(q.status) >= 0; }, all: function () { return true; }};
    function drawQ() {
      var xs = Q.filter(QG[qk]).slice().reverse();
      chips($('qchips'), [['live', '진행 중 ' + Q.filter(QG.live).length], ['appr', '승인 필요 ' + Q.filter(QG.appr).length], ['hold', '보류 ' + Q.filter(QG.hold).length], ['end', '끝남 ' + Q.filter(QG.end).length], ['all', '전체 ' + Q.length]], qk, function (k) { qk = k; drawQ(); });
      if (!xs.length) { $('queue').innerHTML = '<tbody><tr><td class="note">해당하는 요청이 없습니다.</td></tr></tbody>'; return; }
      sortable($('queue'), xs, [
        {h: '번호', v: function (q) { return q.id; }}, {h: '시스템', v: function (q) { return q.system; }}, {h: '종류', v: function (q) { return q.kind; }},
        {h: '제목', v: function (q) { return q.title; }}, {h: '위험', v: function (q) { return q.risk; }}, {h: '상태', v: function (q) { return q.status; }},
        {h: '결과', v: function (q) { return q.result; }}, {h: '갱신', v: function (q) { return q.updated || q.created; }}
      ], function (q) {
        return '<tr><td class="qid">' + esc(q.id) + '</td><td>' + esc(q.system) + '</td><td>' + esc(q.kind) + '</td><td><b>' + esc(q.title) + '</b>' +
          (q.do ? '<div class="note">할 일: ' + esc(q.do) + '</div>' : '') + (q.effect ? '<div class="note">기대 효과: ' + esc(q.effect) + '</div>' : '') + '</td><td>' + esc(q.risk) + '</td><td>' + esc(QS[q.status] || q.status) + '</td><td class="flags">' + esc(q.result) + '</td><td>' + esc(q.updated || q.created) + '</td></tr>';
      });
    }
    drawQ();
    // 추이
    trend(H);
    // 워크플로
    if (A) {
      $('wfnote').textContent = A.since + ' ~ ' + A.generated_at + ' · 실행 ' + A.summary.runs + '번 · 워크플로 ' + A.summary.workflows + '개';
      var sysName = {}; A.systems.forEach(function (s) { sysName[s.id] = s.label; });
      var wk = 'flag';
      var WG = {flag: function (w) { return w.flags.length; }, sched: function (w) { return w.crons && w.crons.length; }, all: function () { return true; }};
      var drawW = function () {
        chips($('wchips'), [['flag', '표시된 것 ' + A.workflows.filter(WG.flag).length], ['sched', '예약 있는 것 ' + A.workflows.filter(WG.sched).length], ['all', '전체 ' + A.workflows.length]], wk, function (k) { wk = k; drawW(); });
        sortable($('wf'), A.workflows.filter(WG[wk]), [
          {h: '워크플로', v: function (w) { return w.name; }}, {h: '시스템', v: function (w) { return sysName[w.system] || '분류 안 됨'; }},
          {h: '실행', num: 1, v: function (w) { return w.runs; }}, {h: '성공률', num: 1, v: function (w) { return w.success_rate; }},
          {h: '예약 지킴', num: 1, v: function (w) { return w.schedule ? w.schedule.coverage : null; }}, {h: '지연 중앙값(분)', num: 1, v: function (w) { return w.schedule ? w.schedule.delay_median : null; }},
          {h: '걸린 시간(분)', num: 1, v: function (w) { return w.dur_median; }}, {h: '표시', v: function (w) { return w.flags.length; }}
        ], function (w) {
          var cov = w.schedule ? w.schedule.coverage : null;
          return '<tr><td><b>' + esc(w.name) + '</b>' + (w.last ? '<div class="note">마지막 ' + esc(w.last.at) + ' · ' + esc(w.last.result) + '</div>' : '') + '</td><td>' + esc(sysName[w.system] || '분류 안 됨') + '</td><td class="num">' + w.runs + '</td>' +
            '<td class="num">' + n(w.success_rate, '%') + '</td><td class="num">' + (cov == null ? '—' : cov + '%<div class="bar"><span style="width:' + Math.min(100, cov) + '%"></span></div>') + '</td>' +
            '<td class="num">' + n(w.schedule ? w.schedule.delay_median : null) + '</td><td class="num">' + n(w.dur_median) + '</td><td class="flags">' + esc(w.flags.join(' · ')) + '</td></tr>';
        });
      };
      drawW();
      sortable($('fresh'), A.freshness, [
        {h: '시스템', v: function (f) { return sysName[f.system] || f.system; }}, {h: '자료', v: function (f) { return f.label; }}, {h: '위치', v: function (f) { return f.br + ':' + f.path; }},
        {h: '마지막 갱신', v: function (f) { return f.last; }}, {h: '지난 시간', num: 1, v: function (f) { return f.age_h; }}, {h: '상태', v: function (f) { return f.stale ? 1 : 0; }}
      ], function (f) {
        return '<tr><td>' + esc(sysName[f.system] || f.system) + '</td><td>' + esc(f.label) + '</td><td class="note">' + esc(f.br + ' · ' + f.path) + '</td><td>' + esc(f.last || '확인 불가') + '</td><td class="num">' + n(f.age_h, '시간') + '</td><td>' + (f.stale == null ? badge('확인 불가') : f.stale ? badge('문제') : badge('정상')) + '</td></tr>';
      });
    } else { $('wf').innerHTML = '<tbody><tr><td class="note">숫자 자료(audit_7d.json)가 아직 없습니다.</td></tr></tbody>'; }
    // Claude 예약 작업
    var T = (C && C.tasks) || [];
    $('ctnote').textContent = C ? '확인 ' + C.at + ' · 켜짐 ' + T.filter(function (x) { return x.enabled; }).length + '개' : '';
    if (T.length) sortable($('claude'), T, [
      {h: '이름', v: function (x) { return x.name; }}, {h: '켜짐', v: function (x) { return x.enabled ? 1 : 0; }}, {h: '모델', v: function (x) { return x.model; }},
      {h: '일정', v: function (x) { return x.cron; }}, {h: '최근 결과', v: function (x) { return x.last_status; }}, {h: '걸린 시간(분)', num: 1, v: function (x) { return x.minutes; }}, {h: '다음 실행', v: function (x) { return x.next_run_kst; }}
    ], function (x) {
      var s = String(x.last_status || ''); var st = /FAIL/.test(s) ? '문제' : /SUCC/.test(s) ? '정상' : '확인 불가';
      return '<tr><td><b>' + esc(x.name) + '</b></td><td>' + (x.enabled ? '켜짐' : '꺼짐') + '</td><td>' + esc(x.model) + '</td><td class="note">' + esc(x.cron) + '</td><td>' + badge(st) + (x.failure_reason && /FAIL/.test(s) ? '<div class="note">' + esc(x.failure_reason) + '</div>' : '') + (x.fired_kst ? '<div class="note">' + esc(x.fired_kst) + '</div>' : '') + '</td><td class="num">' + n(x.minutes) + '</td><td>' + esc(x.next_run_kst || '—') + '</td></tr>';
    });
    else $('claude').innerHTML = '<tbody><tr><td class="note">첫 평가 뒤에 표시됩니다.</td></tr></tbody>';
    // 주간
    if (W && W.sections) {
      $('wknote').textContent = W.at + (W.model ? ' · ' + W.model : '');
      $('weekly').innerHTML = (W.summary ? '<div class="headline">' + esc(W.summary) + '</div>' : '') + W.sections.map(function (s, i) {
        return '<details' + (i < 2 ? ' open' : '') + '><summary>' + esc(s.title) + '</summary><ul class="wk">' + (s.items || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul></details>';
      }).join('');
    } else $('weekly').innerHTML = '<div class="empty">첫 주간 정밀 점검(일요일 12:10) 뒤에 표시됩니다.</div>';
    $('foot').innerHTML = '점검 보고(업그레이드 에이전트) · 자료: latest.json ' + esc(L ? L.at : '없음') + ' · audit_7d.json ' + esc(A ? A.generated_at : '없음') + ' · queue.json ' + Q.length + '건';
  });

  function trend(H) {
    var box = $('trend');
    var pts = H.filter(function (h) { return h.date; }).slice(-60);
    if (pts.length < 2) { box.innerHTML = '<div class="empty">매일 점검 기록이 이틀 이상 쌓이면 그래프가 나옵니다.</div>'; return; }
    var S = [{k: 'success_rate', name: '실행 성공률', c: 'var(--s1)'}, {k: 'schedule_coverage', name: '예약 지킴률', c: 'var(--s2)'}];
    var W0 = Math.max(320, Math.min(1040, (box.clientWidth || 680) - 18)), H0 = 220, P = {l: 36, r: 112, t: 12, b: 26};   // 화면 폭에 맞춰 글자 크기가 커지지 않게
    var iw = W0 - P.l - P.r, ih = H0 - P.t - P.b;
    var x = function (i) { return P.l + (pts.length === 1 ? iw / 2 : i * iw / (pts.length - 1)); };
    var y = function (v) { return P.t + ih - (v / 100) * ih; };
    var g = '';
    [0, 25, 50, 75, 100].forEach(function (v) { g += '<line x1="' + P.l + '" x2="' + (P.l + iw) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="var(--grid)" stroke-width="1"/><text x="' + (P.l - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end" font-size="11" fill="var(--t3)">' + v + '</text>'; });
    var step = Math.max(1, Math.ceil(pts.length / 6));
    pts.forEach(function (p, i) { if (i % step === 0 || i === pts.length - 1) g += '<text x="' + x(i) + '" y="' + (H0 - 6) + '" text-anchor="middle" font-size="11" fill="var(--t3)">' + esc(p.date.slice(5).replace('-', '/')) + '</text>'; });
    S.forEach(function (s) {
      var d = '', last = null;
      pts.forEach(function (p, i) { var v = p[s.k]; if (v == null) return; d += (d ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1); last = [i, v]; });
      if (!d) return;
      g += '<path d="' + d + '" fill="none" stroke="' + s.c + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>';
      g += '<circle cx="' + x(last[0]) + '" cy="' + y(last[1]) + '" r="4" fill="' + s.c + '" stroke="var(--card)" stroke-width="2"/>';
      g += '<text x="' + (x(last[0]) + 8) + '" y="' + (y(last[1]) + 4) + '" font-size="11.5" fill="var(--t1)">' + esc(s.name) + ' ' + last[1] + '%</text>';
    });
    g += '<line id="tx" y1="' + P.t + '" y2="' + (P.t + ih) + '" stroke="var(--t3)" stroke-width="1" visibility="hidden"/><rect id="hit" x="' + P.l + '" y="' + P.t + '" width="' + iw + '" height="' + ih + '" fill="transparent"/>';
    box.innerHTML = '<div class="chart"><div class="legend">' + S.map(function (s) { return '<span style="--c:' + s.c + '">' + s.name + '</span>'; }).join('') + '</div><svg viewBox="0 0 ' + W0 + ' ' + H0 + '" width="100%" role="img" aria-label="실행 성공률과 예약 지킴률 추이">' + g + '</svg></div>' +
      '<details><summary>표로 보기</summary><table><thead><tr><th>날짜</th><th class="num">성공률</th><th class="num">예약 지킴률</th><th class="num">문제</th><th class="num">개선 여지</th><th class="num">새 요청</th></tr></thead><tbody>' +
      pts.slice().reverse().map(function (p) { return '<tr><td>' + esc(p.date) + '</td><td class="num">' + n(p.success_rate, '%') + '</td><td class="num">' + n(p.schedule_coverage, '%') + '</td><td class="num">' + n(p['문제']) + '</td><td class="num">' + n(p['개선 여지']) + '</td><td class="num">' + n(p.new_items) + '</td></tr>'; }).join('') + '</tbody></table></details>';
    var svg = box.querySelector('svg'), tip = $('tip'), tx = svg.querySelector('#tx');
    function move(ev) {
      var r = svg.getBoundingClientRect(), cx = ((ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left) * W0 / r.width;
      var i = Math.max(0, Math.min(pts.length - 1, Math.round((cx - P.l) / (iw / (pts.length - 1)))));
      tx.setAttribute('x1', x(i)); tx.setAttribute('x2', x(i)); tx.setAttribute('visibility', 'visible');
      var p = pts[i];
      tip.innerHTML = '<b>' + esc(p.date) + '</b><br>' + S.map(function (s) { return s.name + ' ' + n(p[s.k], '%'); }).join('<br>') + '<br>문제 ' + n(p['문제']) + ' · 개선 여지 ' + n(p['개선 여지']);
      tip.style.display = 'block';
      var px = r.left + window.scrollX + x(i) * r.width / W0, py = r.top + window.scrollY + 8;
      tip.style.left = Math.min(px + 12, window.scrollX + document.documentElement.clientWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = py + 'px';
    }
    function out() { tip.style.display = 'none'; tx.setAttribute('visibility', 'hidden'); }
    var hit = svg.querySelector('#hit');
    hit.addEventListener('mousemove', move); hit.addEventListener('touchstart', move, {passive: true}); hit.addEventListener('touchmove', move, {passive: true});
    hit.addEventListener('mouseleave', out); hit.addEventListener('touchend', out);
  }
};
