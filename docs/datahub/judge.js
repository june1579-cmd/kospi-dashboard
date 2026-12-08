// 자료 수집 현황 — 상태 판정(2026-12-08). 웹판(index.html)과 점검용 node 스크립트가 같이 쓴다.
// 스냅샷(status.json)의 '사실'(마지막 날짜·시각)과 자료마다 정해 둔 기준(f)을 지금 시각에 대어 정상·늦음·멈춤을 가른다. 노랑 신호 없음.
// 기준 f:  d<n>@HH:MM  거래일 HH:MM 까지 n거래일 전 자료가 와 있어야 함(d0 = 그날 치)
//          u1@HH:MM    미국 장 자료 — 다음 날 한국 시각 HH:MM 까지
//          rt:HH:MM-HH:MM/N  실시간 — 그 시간대에 돌아야 함. 맥박(hb)이 있으면 3분 안, 없으면 받는 워크플로가 도는지와 저장된 기록(N분)으로 봄.
//                            워크플로가 정상으로 끝나고 다음 실행을 기다리는 사이는 '실행 사이'(문제 아님), 실패로 끝났으면 '끊김'
//          a:N / a:Nt  마지막 갱신이 N시간 안(t = 거래일 시간만 셈) · w:N  N일 안
//          done 끝남 · paused 멈춰 둠 · manual 필요할 때만 · bf 과거 채우는 중
(function (root) {
  var DAY = 864e5, KST = 9 * 36e5;
  var USH = { '2026-01-01': 1, '2026-01-19': 1, '2026-02-16': 1, '2026-04-03': 1, '2026-05-25': 1, '2026-06-19': 1, '2026-07-03': 1, '2026-09-07': 1, '2026-11-26': 1, '2026-12-25': 1,
    '2027-01-01': 1, '2027-01-18': 1, '2027-02-15': 1, '2027-03-26': 1, '2027-05-31': 1, '2027-06-18': 1, '2027-07-05': 1, '2027-09-06': 1, '2027-11-25': 1, '2027-12-24': 1 };
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function k(ms) { var d = new Date(ms + KST); return { ymd: d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()), hm: d.getUTCHours() * 60 + d.getUTCMinutes(), dow: d.getUTCDay() }; }
  function ymdMs(ymd) { return Date.UTC(+ymd.slice(0, 4), +ymd.slice(5, 7) - 1, +ymd.slice(8, 10)) - KST; }       // 그 날 00:00 KST
  function addDays(ymd, n) { return k(ymdMs(ymd) + n * DAY + 6e4).ymd; }
  function dowOf(ymd) { return new Date(Date.UTC(+ymd.slice(0, 4), +ymd.slice(5, 7) - 1, +ymd.slice(8, 10))).getUTCDay(); }
  function hm(s) { var p = s.split(':'); return +p[0] * 60 + +p[1]; }
  function fmtHm(m) { return pad(Math.floor(m / 60) % 24) + ':' + pad(m % 60); }
  function tsOf(ymd, hhmm) { return ymdMs(ymd) + (hhmm ? hm(hhmm) : 0) * 6e4; }
  function parseKst(s) { if (!s) return null; var m = /^(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?/.exec(s); return m ? tsOf(m[1], m[2]) : null; }

  function Cal(holidays) { this.h = {}; (holidays || []).forEach(function (d) { this.h[d] = 1; }, this); }
  Cal.prototype.trade = function (ymd) { var w = dowOf(ymd); return w > 0 && w < 6 && !this.h[ymd]; };
  Cal.prototype.prev = function (ymd, n) { var d = ymd; n = n == null ? 1 : n; while (n > 0) { d = addDays(d, -1); if (this.trade(d)) n--; } return d; };
  Cal.prototype.next = function (ymd) { var d = ymd; do { d = addDays(d, 1); } while (!this.trade(d)); return d; };
  Cal.prototype.onOrBefore = function (ymd) { var d = ymd; while (!this.trade(d)) d = addDays(d, -1); return d; };
  Cal.prototype.between = function (a, b) { var n = 0, d = a; while (d < b && n < 400) { d = addDays(d, 1); if (this.trade(d)) n++; } return n; };   // a 뒤 ~ b 까지 거래일 수
  Cal.prototype.tradeHours = function (a, b) {   // a~b 가운데 거래일(00~24시 KST)에 든 시간
    var sec = 0, d = k(a).ymd, end = k(b).ymd, g = 0;
    while (d <= end && g++ < 400) { if (this.trade(d)) { var s = ymdMs(d), e = s + DAY; sec += Math.max(0, Math.min(b, e) - Math.max(a, s)); } d = addDays(d, 1); }
    return sec / 36e5;
  };
  function usTrade(ymd) { var w = dowOf(ymd); return w > 0 && w < 6 && !USH[ymd]; }
  function usPrev(ymd) { var d = ymd; do { d = addDays(d, -1); } while (!usTrade(d)); return d; }

  function ago(ms) {
    if (ms == null) return '';
    var s = Math.max(0, Math.round(ms / 1000));
    if (s < 90) return s + '초 전'; var m = Math.round(s / 60); if (m < 90) return m + '분 전';
    var h = Math.round(m / 60); if (h < 48) return h + '시간 전'; return Math.round(h / 24) + '일 전';
  }

  // ctx: { now, cal, wf:{name:워크플로}, hb:{키:ms}, hbOk:맥박을 읽을 수 있는가, running:{워크플로 name:true} }
  function judge(ds, ctx) {
    var now = ctx.now, cal = ctx.cal, t = k(now), f = ds.f || 'manual', m;
    var wfs = (ds.wf || []).map(function (n) { return ctx.wf[n]; }).filter(Boolean);
    var running = (ds.wf || []).some(function (n) { return ctx.running && ctx.running[n]; });
    var okAt = null; wfs.forEach(function (w) { var x = parseKst(w.ok_at); if (x && (okAt == null || x > okAt)) okAt = x; });
    var lastTs = ds.last ? tsOf(ds.last, ds.lt) : null;
    var out = { s: 'idle', t: '', why: '', okAt: okAt, running: running, flags: [], lastTs: lastTs };
    if (ds.miss_n && f !== 'bf') out.flags.push('빠진 날 ' + ds.miss_n);
    if (ds.dup) out.flags.push('같은 날짜 ' + ds.dup + '줄 더');
    wfs.forEach(function (w) { if (w.last && w.last.st === 'completed' && (w.last.cc === 'failure' || w.last.cc === 'timed_out' || w.last.cc === 'startup_failure')) out.flags.push(w.name + ' 마지막 실행 실패'); });
    function set(s, txt, why) { out.s = s; out.t = txt; out.why = why || ''; return out; }

    if (f === 'done') return set('idle', '끝남', '과거 자료 — 더 받지 않음');
    if (f === 'paused') return set('idle', '멈춰 둠', '일부러 멈춘 것');
    if (f === 'manual') return set('idle', '필요할 때', '정해진 주기 없음');
    if (ds.err === '파일 없음' || (!ds.files && ds.files != null)) {
      if (/^rt:/.test(f) && running) return set('live', '수집 중', '받는 워크플로가 돌고 있음 — 첫 파일이 올라오기 전(가지에는 30분쯤마다 올라옴)');
      if (ds.new && t.ymd <= ds.new && !(t.ymd === ds.new && t.hm > 10 * 60 + 30)) return set('idle', '첫 기록 전', ds.new.slice(5).replace('-', '/') + ' 부터 쌓임');
      if ((m = /^rt:/.exec(f)) && ds.new) return set(running ? 'live' : 'late', running ? '수집 중' : '아직 없음', '가지에는 30분마다 올라옴');
      return set('stop', '파일 없음', '있어야 할 파일이 없음');
    }
    if (ds.err && !ds.last && ds.p !== 'none') return set('na', '확인 불가', ds.err);
    if (f === 'bf') return set('fill', '채우는 중', '과거 자료를 오래된 날부터 받는 중');

    if ((m = /^d(\d)@(\d{2}:\d{2})$/.exec(f))) {
      var lag = +m[1], due = hm(m[2]);
      var T = cal.trade(t.ymd) && t.hm >= due ? t.ymd : cal.prev(t.ymd);        // 기한이 지난 가장 최근 거래일
      var E = lag ? cal.prev(T, lag) : T;
      out.expect = E;
      if (!ds.last) return set('na', '확인 불가', '날짜를 읽지 못함');
      if (ds.last >= E) {
        var soon = cal.trade(t.ymd) && t.hm < due ? ' · 오늘 치는 ' + m[2] + ' 무렵' : '';
        return set('ok', '정상', '기준일 ' + E.slice(5).replace('-', '/') + ' 까지 옴' + soon);
      }
      var behind = cal.between(ds.last, E);
      if (running) return set('live', '수집 중', '받는 중 — ' + E.slice(5).replace('-', '/') + ' 치가 아직 없음');
      return set(behind >= 2 ? 'stop' : 'late', behind >= 2 ? '멈춤' : '늦음', E.slice(5).replace('-', '/') + ' 치가 와 있어야 하는데 ' + ds.last.slice(5).replace('-', '/') + ' 까지(' + behind + '거래일 뒤짐)');
    }
    if ((m = /^u(\d)@(\d{2}:\d{2})$/.exec(f))) {
      var due2 = hm(m[2]);
      var D = addDays(t.ymd, t.hm >= due2 ? -1 : -2); while (!usTrade(D)) D = addDays(D, -1);
      out.expect = D;
      if (!ds.last) return set('na', '확인 불가', '날짜를 읽지 못함');
      if (ds.last >= D) return set('ok', '정상', '미국 ' + D.slice(5).replace('-', '/') + ' 장까지 옴');
      var b2 = 0, d2 = D; while (d2 > ds.last && b2 < 30) { d2 = usPrev(d2); b2++; }
      if (running) return set('live', '수집 중', '받는 중');
      return set(b2 >= 3 ? 'stop' : 'late', b2 >= 3 ? '멈춤' : '늦음', '미국 ' + D.slice(5).replace('-', '/') + ' 장 자료가 와 있어야 하는데 ' + ds.last.slice(5).replace('-', '/') + ' 까지');
    }
    if ((m = /^rt:(\d{2}:\d{2})-(\d{2}:\d{2})\/(\d+)$/.exec(f))) {
      var a = hm(m[1]), b = hm(m[2]), maxMin = +m[3];
      if (b > 1440 && lastTs != null && ds.lt && hm(ds.lt) < a) { lastTs += DAY; out.lastTs = lastTs; }   // 자정을 넘는 시간대: 파일 날짜는 시작한 날, 새벽 시각은 다음 날
      // 지금 속한 시간대: 오늘 시작분 또는(자정을 넘는 시간대면) 어제 시작분
      var sessDay = null;
      if (cal.trade(t.ymd) && t.hm >= a && t.hm <= b) sessDay = t.ymd;
      else if (b > 1440) { var y = addDays(t.ymd, -1); if (cal.trade(y) && t.hm + 1440 <= b) sessDay = y; }
      var lastSess = cal.trade(t.ymd) && t.hm >= a ? t.ymd : cal.prev(t.ymd);   // 이미 시작한 가장 최근 시간대의 날
      var hb = ds.hb && ctx.hb ? ctx.hb[ds.hb] : null;
      out.hb = hb; out.win = m[1] + '~' + fmtHm(b);
      if (sessDay) {
        var startMs = tsOf(sessDay, m[1]), sinceStart = (now - startMs) / 6e4;
        var hbFresh = ds.hb && ctx.hbOk && hb != null && hb >= startMs - 6e5;       // 이번 시간대에 들어온 실시간 값
        var hasRec = lastTs != null && ds.last >= sessDay;
        var w0 = wfs[0], lr = w0 && w0.last ? w0.last : null;
        var lrBad = lr && lr.st === 'completed' && (lr.cc === 'failure' || lr.cc === 'timed_out' || lr.cc === 'startup_failure');
        if (!hbFresh && !hasRec && !running) {                                        // 오늘 시간대가 시작됐다는 흔적이 없음
          if (sinceStart <= 12) return set('live', '시작 중', '시간대가 막 열림');
          return set(sinceStart > 35 ? 'stop' : 'late', sinceStart > 35 ? '시작 안 함' : '늦음', '시간대가 ' + Math.round(sinceStart) + '분 전에 열렸는데 받는 워크플로가 돌지 않음');
        }
        if (hbFresh) {
          var age = (now - hb) / 1000, hbMax = ds.hbmax || 180;                    // 글이 오는 간격이 긴 채널(옵션 임시값 5분)은 hbmax 로 넓힘
          if (age <= hbMax) return set('live', '수집 중', '실시간 값 ' + ago(now - hb));
          if (running) return set(age > hbMax * 5 ? 'stop' : 'late', age > hbMax * 5 ? '끊김' : '늦음', '워크플로는 도는데 실시간 값이 ' + ago(now - hb) + '에 멈춤');
          if (lrBad) return set('stop', '끊김', '받는 워크플로가 실패로 끝남 — 마지막 값 ' + ago(now - hb));
          return set('rest', '실행 사이', '다음 실행을 기다림 — 마지막 값 ' + ago(now - hb));
        }
        if (running) {
          if (ds.hb && ctx.hbOk && sinceStart > 12) return set('late', '늦음', '워크플로는 도는데 실시간 값이 아직 없음');
          return set('live', '수집 중', hasRec ? '저장된 기록 ' + ago(now - lastTs) : '워크플로가 돌고 있음 — 첫 저장 전');
        }
        if (lrBad) return set('stop', '끊김', '받는 워크플로가 실패로 끝남' + (hasRec ? ' — 저장된 기록 ' + ago(now - lastTs) : ''));
        var recAge = (now - lastTs) / 6e4;
        if (recAge <= maxMin) return set('live', '수집 중', '저장된 기록 ' + ago(now - lastTs));
        return set('rest', '실행 사이', '다음 실행을 기다림 — 저장된 기록 ' + ago(now - lastTs));
      }
      if (!ds.last) return set('na', '확인 불가', '날짜를 읽지 못함');
      if (ds.last >= lastSess) { var lk = ds.lt && lastTs != null ? k(lastTs) : null; return set('rest', '쉼', '다음 시간대 ' + m[1] + ' · 지난 기록 ' + (lk ? lk.ymd.slice(5).replace('-', '/') + ' ' + fmtHm(lk.hm) : ds.last.slice(5).replace('-', '/')) + ' 까지'); }
      var b3 = cal.between(ds.last, lastSess);
      return set(b3 >= 2 ? 'stop' : 'late', '빠짐', lastSess.slice(5).replace('-', '/') + ' 기록이 없음(마지막 ' + ds.last.slice(5).replace('-', '/') + ')');
    }
    if ((m = /^a:(\d+)(t?)$/.exec(f))) {
      var maxH = +m[1], ref = (lastTs != null && ds.lt) ? lastTs : (okAt != null ? okAt : (ctx.brWhen && ctx.brWhen[ds.br] != null && ds.br !== 'main' ? ctx.brWhen[ds.br] : lastTs));
      if (ref == null) return set('na', '확인 불가', '갱신 시각을 알 수 없음');
      var h = m[2] ? cal.tradeHours(ref, now) : (now - ref) / 36e5;
      out.ref = ref;
      if (h <= maxH) return set('ok', '정상', '마지막 갱신 ' + ago(now - ref));
      if (running) return set('live', '수집 중', '받는 중');
      return set(h > maxH * 1.5 ? 'stop' : 'late', h > maxH * 1.5 ? '멈춤' : '늦음', '마지막 갱신 ' + ago(now - ref) + ' — ' + maxH + '시간 안쪽이어야 함' + (m[2] ? '(거래일 기준)' : ''));
    }
    if ((m = /^w:(\d+)$/.exec(f))) {
      var maxD = +m[1], ref2 = lastTs != null ? lastTs : okAt;
      if (ref2 == null) return set('na', '확인 불가', '갱신 시각을 알 수 없음');
      var dd = (now - ref2) / DAY;
      if (dd <= maxD) return set('ok', '정상', '마지막 자료 ' + (ds.last ? ds.last.slice(5).replace('-', '/') : ago(now - ref2)));
      return set(dd > maxD * 2 ? 'stop' : 'late', dd > maxD * 2 ? '멈춤' : '늦음', '마지막 자료가 ' + Math.round(dd) + '일 전 — ' + maxD + '일 안쪽이어야 함');
    }
    return set('na', '확인 불가', '기준을 읽지 못함: ' + f);
  }

  // 예약 식(cron, UTC) → 지금부터 hours 시간 안의 다음 실행 시각(ms)
  function cronNext(expr, from, hours) {
    var p = expr.trim().split(/\s+/); if (p.length < 5) return null;
    function set(f, lo, hi) {
      var o = {}; f.split(',').forEach(function (part) {
        var st = 1, m = /^(.*)\/(\d+)$/.exec(part); if (m) { part = m[1]; st = +m[2]; }
        var a = lo, b = hi; if (part !== '*') { var r = part.split('-'); a = +r[0]; b = r.length > 1 ? +r[1] : (m ? hi : a); }
        for (var i = a; i <= b; i += st) o[i] = 1;
      }); return o;
    }
    var M = set(p[0], 0, 59), H = set(p[1], 0, 23), D = set(p[2], 1, 31), Mo = set(p[3], 1, 12), W = set(p[4].replace(/7/g, '0'), 0, 6);
    var tms = Math.ceil(from / 6e4) * 6e4, end = from + (hours || 24) * 36e5;
    for (; tms <= end; tms += 6e4) { var d = new Date(tms); if (M[d.getUTCMinutes()] && H[d.getUTCHours()] && Mo[d.getUTCMonth() + 1] && D[d.getUTCDate()] && W[d.getUTCDay()]) return tms; }
    return null;
  }

  var api = { judge: judge, Cal: Cal, k: k, parseKst: parseKst, ago: ago, cronNext: cronNext, tsOf: tsOf, fmtHm: fmtHm };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.DH = api;
})(typeof window !== 'undefined' ? window : this);
