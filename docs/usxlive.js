// 미국 낮 시세(참고) — 여러 웹판이 같이 쓰는 작은 표시기(2026-12-09, 업그레이드 요청 U-1208-7 ①②③ 사용자 승인).
// 수집기 usx/rt.py(워크플로 usx-rt, 한국 거래일 08:00~20:10)가 QQQ·SOXX·NVDA·MU 의 가장 새 1분봉을 10초마다 실시간 중계(채널 usx)에 싣고, 이 파일이 10초마다 읽어 그린다.
// 쓰는 법: <div data-usx="line" [data-syms="SOXX,NVDA,MU"] [data-label="미국 반도체(참고)"]>기본 글</div> · <div data-usx="alert"></div> 를 두고 이 파일을 부른다.
//          다른 스크립트는 window.USX.tag(이름) 으로 반도체 묶음 옆에 붙일 작은 글(자리 표시 — 이 파일이 10초마다 그 자리를 다시 채운다)을, window.USX.msg 로 마지막 글을 얻는다.
// 값은 '참고'일 뿐 확률 계산에 쓰지 않는다. 받지 못하면 기본 글을 그대로 둔다(추정으로 채우지 않음). claude.ai 판처럼 바깥 주소를 못 읽는 곳에서는 조용히 멈춘다.
(function () {
  var HOST = 'kospi-rt-relay.june1579.workers.dev', CH = 'usx', EVERY = 10000, STALE = 180;
  var UP = 'color:var(--up,#d93a40)', DN = 'color:var(--dn,#2f6fdd)', MUT = 'color:var(--mut,#6b7280)';
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var no = function (v) { return v === null || v === undefined || v === '' || (typeof v === 'number' && isNaN(v)); };
  var pct = function (v) { return no(v) ? '—' : (v > 0 ? '+' : '') + (+v).toFixed(2) + '%'; };
  var col = function (v) { return no(v) || +v === 0 ? '' : (+v > 0 ? UP : DN); };
  var kstNow = function () { return new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 19).replace('T', ' '); };       // 'YYYY-MM-DD HH:MM:SS' (한국 시각)
  var ageSec = function (ts) { if (!ts) return null; var a = Date.parse(kstNow().replace(' ', 'T') + 'Z'), b = Date.parse(String(ts).replace(' ', 'T') + 'Z'); return isNaN(a) || isNaN(b) ? null : Math.round((a - b) / 1000); };
  var md = function (d) { return no(d) ? '' : (+d.slice(5, 7)) + '/' + (+d.slice(8, 10)); };
  var S = { px: null, alert: null, ok: false, fails: 0, timer: null };

  function one(sym, v, greyAll) {
    if (!v || no(v.r)) return '<span style="' + MUT + '">' + esc(sym) + ' —</span>';
    var grey = greyAll || !v.live;
    return '<span style="white-space:nowrap"><span style="' + MUT + '">' + esc(sym) + '</span> <b style="font-variant-numeric:tabular-nums;' + (grey ? MUT : col(v.r)) + '">' + pct(v.r) + '</b>' +
      (grey && v.bar ? '<span style="' + MUT + ';font-size:.92em"> ' + esc(v.bar) + '</span>' : '') + '</span>';
  }
  function lineHtml(el) {
    var m = S.px; if (!m || !m.t) return null;
    var syms = (el.getAttribute('data-syms') || 'QQQ,NVDA,MU,SOXX').split(','), label = el.getAttribute('data-label') || '미국 낮 시세(참고)';
    var age = ageSec(m.ts), off = age === null || age > STALE, stopped = off || !m.live;
    var when = off ? '지금은 중계가 쉬는 시간 — 마지막 값 ' + esc(String(m.ts || '').slice(5, 16).replace('-', '/')) : (m.live ? esc(m.stage_ko || '') + ' ' + esc(String(m.ts || '').slice(11, 16)) : esc(m.stage_ko || '') + ' — 미국 쪽 값이 오지 않는 시간(마지막 값)');
    var bar1 = syms.some(function (s) { return m.t[s] && m.t[s].rs === '정규장 마지막 1분봉'; });   // 공식 종가가 아직이면(애프터마켓 끝 + 2시간 전) 기준이 정규장 마지막 1분봉
    var tail = ' <span style="' + MUT + '">— ' + (m.ref_date ? md(m.ref_date) + ' ' : '') + (bar1 ? '정규장 마지막 1분봉 대비' : '정규장 종가 대비') + ' · 1분 종가 · 같은 시간에 함께 움직이는지 보는 참고(예측 아님, 확률 계산에 쓰지 않음)</span>';
    if (!off && m.hold) return '<b>' + esc(label) + '</b> <span style="' + MUT + '">' + esc(m.stage_ko || '') + '이 막 열림(' + esc(m.open_at || '') + ') — 첫 몇 분은 체결이 튀어 5분 뒤부터 보입니다</span>' + tail;
    return '<b>' + esc(label) + '</b> <span style="' + MUT + '">' + when + '</span> &nbsp;' + syms.map(function (s) { return one(s, m.t[s], stopped); }).join(' &nbsp; ') + tail;
  }
  function alertHtml() {
    var a = S.alert, m = S.px, today = kstNow().slice(0, 10);
    var th = a && a.th ? a.th : 1.5, base = '<b>미국 낮 시세 급변 알림</b> <span style="' + MUT + '">(한국 장중에 QQQ 가 앞 정규장 종가 대비 ±' + th + '% 를 넘은 채 2분 넘게 이어지면 카카오톡 한 통, 방향마다 하루 한 번 — 이미 일어난 일을 확인하는 알림이고 예측이 아님)</span> ';
    if (!a || a.date !== today) return base + '<span style="' + MUT + '">오늘 알림 없음</span>';
    var parts = [];
    if (a.up) parts.push('<b style="' + UP + '">' + esc(a.up) + ' 오른 쪽 알림</b>');
    if (a.down) parts.push('<b style="' + DN + '">' + esc(a.down) + ' 내린 쪽 알림</b>');
    var q = m && m.t && m.t.QQQ;
    return base + (parts.length ? parts.join(' · ') : '<span style="' + MUT + '">오늘 알림 없음</span>') + (q && !no(q.r) && m.live ? ' <span style="' + MUT + '">· 지금 QQQ</span> <b style="' + col(q.r) + '">' + pct(q.r) + '</b>' : '');
  }
  function draw() {
    var els = document.querySelectorAll('[data-usx]');
    for (var i = 0; i < els.length; i++) {
      var el = els[i], kind = el.getAttribute('data-usx'), h = kind === 'alert' ? (S.ok ? alertHtml() : null) : kind === 'tag' ? tagInner() : lineHtml(el);
      if (h !== null && el.innerHTML !== h) { el.innerHTML = h; el.hidden = false; }
    }
  }
  // 반도체 묶음(테마·업종 이름) 옆에 붙이는 작은 글 — 테마 강세가 줄을 그릴 때 tag(이름) 을 부르면 자리 표시를 돌려주고, 그 자리는 draw() 가 10초마다 다시 채운다
  var SEMI = /반도체|HBM|CXL|코스피 전기·전자/;
  function tagInner() {
    var m = S.px; if (!m || !m.t) return '';
    var age = ageSec(m.ts), stopped = age === null || age > STALE || !m.live, SEM = ['NVDA', 'MU', 'SOXX'];
    if (m.hold || !SEM.some(function (s) { return m.t[s] && !no(m.t[s].r); })) return '';
    return '미국 반도체 함께 보기(참고) ' + SEM.map(function (s) { return one(s, m.t[s], stopped); }).join(' · ') + (stopped ? ' <span style="' + MUT + '">(멈춤)</span>' : '');
  }
  function tag(name) {
    if (!SEMI.test(String(name || ''))) return '';
    return ' <span class="ld" data-usx="tag" style="font-size:12px;' + MUT + '">' + tagInner() + '</span>';
  }
  function pull() {
    if (document.hidden) return;
    fetch('https://' + HOST + '/last?ch=' + CH, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(function (j) {
      S.ok = true; S.fails = 0; S.px = (j && j.px) || S.px; S.alert = (j && j.alert) || S.alert; api.msg = S.px; draw();
      try { document.dispatchEvent(new CustomEvent('usx', { detail: S.px })); } catch (e) {}
    }).catch(function () { S.fails++; });
  }
  // 세 번 잇달아 못 읽으면 1분에 한 번으로 늦춘다(바깥 주소를 못 읽는 곳에서 쓸데없이 두드리지 않게). 다시 읽히면 10초로 돌아온다
  function tick() { S.n = (S.n || 0) + 1; if (S.fails < 3 || S.n % 6 === 0) pull(); }
  var api = { tag: tag, msg: null, redraw: draw };
  window.USX = api;
  function start() { pull(); S.timer = setInterval(tick, EVERY); document.addEventListener('visibilitychange', function () { if (!document.hidden) pull(); }); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
