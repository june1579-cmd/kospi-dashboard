// 총괄 웹판(docs/ops/) — 자료 받기와 그리기 (2026-12-09 사용자 요청 "워크플로·에이전트·도구 각각 하는 일과 예약 시간, 실시간 업무 상황")
// 자료 길(빠른 순): ① 총괄 실시간 창구(Cloudflare Worker kospi-ops-hub, 15초) ② GitHub 직접(조회 한도에 맞춰 간격 자동 조절) ③ 함께 올린 저장값(data/*.json).
// 목록은 data/hub.json(ops-hub 가 만듦), 자료 상태 판정은 ../datahub/judge.js(자료 수집 현황판과 같은 기준). 읽기만 한다 — 승인·실행은 채팅에서. 노랑 신호 없음.
(function () {
  'use strict';
  var REPO = 'june1579-cmd/kospi-dashboard', GH = 'https://github.com/' + REPO, API = 'https://api.github.com/repos/' + REPO, RAW = 'https://raw.githubusercontent.com/' + REPO;
  var WORKER = 'https://kospi-ops-hub.june1579.workers.dev', PAGES = location.pathname.indexOf('/kospi-dashboard/') === 0 ? location.origin + '/kospi-dashboard/' : 'https://kospi-web.june1579.workers.dev/kospi-dashboard/';   // 2026-12-16 웹판 잠금: 판 주소는 지금 연 주소 기준
  var KST = 9 * 36e5, MIN = 6e4, HOUR = 36e5, DAY = 864e5;
  var S = { cat: null, I: null, live: null, runs: {}, byFile: {}, cover: null, r26: null, dh: null, hb: {}, hbAt: 0, commits: null, mode: 'init', okAt: 0, rl: null, rlReset: 0,
    workerDown: false, workerRetry: 0, apiAt: 0, apiGap: 60000, rawAt: 0, hbDirectAt: 0, judged: null, saved: false };
  var UI = { tab: 'wf', wfF: 'all', wfSys: '', wfQ: '', qF: '', ctF: 'on', reportDone: false, boardsDone: false, grpOpen: {} };
  function NARROW() { return (window.innerWidth || 1000) <= 560; }
  var ST = { ok: '정상', live: '도는 중', stop: '문제', late: '늦음', na: '확인 불가', idle: '쉼·필요할 때', wait: '예정', due: '시작 대기', est: '도는 중(추정)', cancel: '겹침 취소', miss: '기록 못 찾음', rest: '쉼', fill: '채우는 중' };
  var RANK = { stop: 5, late: 4, live: 3, ok: 2, fill: 2, idle: 1, rest: 1, na: 0 };
  var KIND_LANE = { rt: 'rt', collect: 'collect', calc: 'calc', research: 'calc', ops: 'ops', notify: 'ops', deploy: 'ops', test: 'ops' };
  var LANES = [['rt', '실시간 수집'], ['collect', '수집'], ['calc', '계산·분석·연구'], ['ops', '감시·운영·알림'], ['cag', 'Claude 에이전트'], ['cpub', 'Claude 게시'], ['evt', '그때그때(앞 작업 뒤·push)']];
  var TOOLB = { krx: ['krx', 'KRX 로그인'], krxapi: ['', 'KRX API'], kis: ['kis', '한국투자'], kakao: ['kakao', '알림'], cloudflare: ['', 'Cloudflare'], open: ['', '공개 API'] };
  var ACT = { repair: /^(업그레이드 U-\d|수리 보고|수리 |진행 표시: 수리)/, upgrade: /^(업그레이드 에이전트|진행 표시: 업그레이드)/, watchdog: /^감시 /, lab: /^(대시보드 연구소|연구소|진행 표시: 연구소)/,
    judge: /^(예측 검증|진행 표시: 예측 검증)/, paper: /^(모의투자|진행 표시: 모의투자)/, datahub: /^자료 수집 현황/, hub: /^총괄/ };

  // ───── 작은 도구
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function p2(n) { return (n < 10 ? '0' : '') + n; }
  function kd(ms) { var d = new Date(ms + KST); return { y: d.getUTCFullYear(), mo: d.getUTCMonth() + 1, d: d.getUTCDate(), h: d.getUTCHours(), mi: d.getUTCMinutes(), s: d.getUTCSeconds(), dow: d.getUTCDay() }; }
  function hhmm(ms) { if (ms == null) return '–'; var k = kd(ms); return p2(k.h) + ':' + p2(k.mi); }
  function mdhm(ms) { if (ms == null) return '–'; var k = kd(ms), t = kd(Date.now()); return (k.y === t.y && k.mo === t.mo && k.d === t.d ? '' : k.mo + '/' + k.d + ' ') + p2(k.h) + ':' + p2(k.mi); }
  function ymdhm(ms) { var k = kd(ms); return k.y + '-' + p2(k.mo) + '-' + p2(k.d) + ' ' + p2(k.h) + ':' + p2(k.mi); }
  function dayStart(ms) { var d = new Date(ms + KST); return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - KST; }
  function parseKst(s) { if (!s) return null; var m = /^(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d):(\d\d))?/.exec(s); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0)) - KST : null; }
  function ago(ms) { if (ms == null) return '–'; var d = Math.max(0, Date.now() - ms), m = Math.floor(d / MIN); if (d < 45e3) return '방금'; if (m < 60) return m + '분 전'; var h = Math.floor(m / 60); if (h < 24) return h + '시간' + (m % 60 ? ' ' + (m % 60) + '분' : '') + ' 전'; return Math.floor(h / 24) + '일 전'; }
  function until(ms) { var m = Math.round((ms - Date.now()) / MIN); if (m <= 0) return '지금'; if (m < 60) return m + '분 뒤'; var h = Math.floor(m / 60); return h + '시간' + (m % 60 ? ' ' + (m % 60) + '분' : '') + ' 뒤'; }
  function dur(sec) { if (sec == null) return ''; if (sec < 60) return Math.max(1, Math.round(sec)) + '초'; var m = Math.round(sec / 60); if (m < 60) return m + '분'; return Math.floor(m / 60) + '시간' + (m % 60 ? ' ' + (m % 60) + '분' : ''); }
  function agoEl(ms) { return ms == null ? '<span class="muted">–</span>' : '<span data-ago="' + ms + '">' + ago(ms) + '</span>'; }
  function dot(st) { return '<span class="dot ' + esc(st) + '" aria-hidden="true"></span>'; }
  function stTxt(st) { return ST[st] || st || ''; }
  function worst(a, b) { return (RANK[a] || 0) >= (RANK[b] || 0) ? a : b; }
  function runUrl(id) { return GH + '/actions/runs/' + id; }
  function wfUrl(file) { return file === 'pages-build-deployment' ? GH + '/deployments' : GH + '/actions/workflows/' + file; }
  function blob(p) { return GH + '/blob/main/' + p; }

  // ───── cron(5칸) → 한국 날짜 하나의 실행 시각들
  function cf(spec, lo, hi) {
    var out = {};
    spec.split(',').forEach(function (part) {
      var step = 1, a, b;
      if (part.indexOf('/') >= 0) { var q = part.split('/'); part = q[0]; step = +q[1]; }
      if (part === '*') { a = lo; b = hi; } else if (part.indexOf('-') >= 0) { var r = part.split('-'); a = +r[0]; b = +r[1]; } else { a = b = +part; }
      if (hi === 6 && b === 7) { out[0] = 1; b = 6; }
      for (var v = a; v <= b; v++) if ((v - a) % step === 0) out[v] = 1;
    });
    return out;
  }
  var CRON_CACHE = {};
  function cronSlots(expr, tz, ds) {
    var key = expr + '|' + tz + '|' + ds;
    if (CRON_CACHE[key]) return CRON_CACHE[key];
    var f = String(expr || '').trim().split(/\s+/), out = [];
    if (f.length === 5) {
      var M = cf(f[0], 0, 59), H = cf(f[1], 0, 23), DM = cf(f[2], 1, 31), MO = cf(f[3], 1, 12), DW = cf(f[4], 0, 6), any = f[2] === '*' || f[4] === '*';
      var mins = Object.keys(M).map(Number);
      for (var h = 0; h < 24; h++) for (var i = 0; i < mins.length; i++) {
        var t = ds + (h * 60 + mins[i]) * MIN, d = new Date(t + tz * MIN);
        if (!H[d.getUTCHours()] || !MO[d.getUTCMonth() + 1]) continue;
        var dOk = !!DM[d.getUTCDate()], wOk = !!DW[d.getUTCDay()];
        if (any ? (dOk && wOk) : (dOk || wOk)) out.push(t);
      }
    }
    out.sort(function (a, b) { return a - b; });
    CRON_CACHE[key] = out;
    return out;
  }
  function slotsOn(crons, tz, ds) { var out = []; (crons || []).forEach(function (c) { out = out.concat(cronSlots(c, tz, ds)); }); return out.sort(function (a, b) { return a - b; }); }
  function nextSlot(crons, tz, from) {
    if (!crons || !crons.length) return null;
    var ds = dayStart(from);
    for (var i = 0; i < 8; i++) { var sl = slotsOn(crons, tz, ds + i * DAY); for (var j = 0; j < sl.length; j++) if (sl[j] > from) return sl[j]; }
    return null;
  }

  // ───── 받기
  function getJSON(url, ms, rate) {
    return new Promise(function (res, rej) {
      var c = typeof AbortController !== 'undefined' ? new AbortController() : null, t = setTimeout(function () { if (c) c.abort(); rej(new Error('시간 초과')); }, ms || 12000);
      fetch(url, { cache: 'no-store', signal: c ? c.signal : undefined }).then(function (r) {
        if (rate) { var rem = r.headers.get('x-ratelimit-remaining'), rs = r.headers.get('x-ratelimit-reset'); if (rem != null) { S.rl = +rem; S.rlReset = (+rs) * 1000; } }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (j) { clearTimeout(t); res(j); }, function (e) { clearTimeout(t); rej(e); });
    });
  }
  function fetchHead(u, max) {
    return new Promise(function (res, rej) {
      var c = new AbortController(), t = setTimeout(function () { c.abort(); }, 10000);
      fetch(u, { cache: 'no-store', signal: c.signal }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        if (!r.body || !r.body.getReader) return r.text().then(function (x) { clearTimeout(t); res(x.slice(0, max)); });
        var rd = r.body.getReader(), dec = new TextDecoder(), buf = '';
        (function pump() { rd.read().then(function (o) { if (o.value) buf += dec.decode(o.value, { stream: true }); if (o.done || buf.length >= max) { clearTimeout(t); try { rd.cancel(); } catch (e) { } try { c.abort(); } catch (e) { } res(buf.slice(0, max)); } else pump(); }, function (e) { clearTimeout(t); buf ? res(buf) : rej(e); }); })();
      }).catch(function (e) { clearTimeout(t); rej(e); });
    });
  }
  function hbTime(txt, type) { var i = txt.indexOf('"' + type + '":{'); if (i < 0) return null; var s = txt.substr(i, 420), m = /"ts":(\d{13})/.exec(s); if (m) return +m[1]; var d = /"date":"(\d{4}-\d{2}-\d{2})"/.exec(s), t = /"(?:at|asof|t)":"(\d{2}):(\d{2}):(\d{2})"/.exec(s); return d && t ? Date.parse(d[1] + 'T' + t[1] + ':' + t[2] + ':' + t[3] + '+09:00') : null; }

  // ───── 실행 기록 모으기 {id, f(파일), c(q·r·s·f·x·k·t·n·a·u), ev(S·D·P·R·Y), st(시작 ms), sec, wk(깨우기), at(시도)}
  var CC = { success: 's', failure: 'f', cancelled: 'x', skipped: 'k', timed_out: 't', neutral: 'n', action_required: 'a', startup_failure: 'u', stale: 'x' };
  var EVC = { schedule: 'S', workflow_dispatch: 'D', push: 'P', workflow_run: 'R', dynamic: 'Y' };
  function codeRank(c) { return c === 'q' ? 0 : c === 'r' ? 1 : 2; }
  function addRun(id, f, c, ev, st, sec, wk, at) {
    if (!id || !f) return;
    var o = S.runs[id];
    if (o && codeRank(o.c) > codeRank(c)) return;
    if (o && codeRank(o.c) === 2 && codeRank(c) === 2 && o.sec != null && sec == null) return;
    S.runs[id] = { id: id, f: f, c: c, ev: ev, st: st, sec: sec, wk: wk, at: at || 1 };
  }
  function addRows(rows) { (rows || []).forEach(function (r) { addRun(r[0], r[1], r[2], r[3], (r[4] || 0) * 1000, r[5], r[6], r[7]); }); }
  function addApi(list) {
    (list || []).forEach(function (r) {
      var a = Date.parse(r.run_started_at || r.created_at), b = Date.parse(r.updated_at), done = r.status === 'completed';
      addRun(r.id, ((r.path || '').split('/').pop() || '').split('@')[0] || r.name, done ? (CC[r.conclusion] || 'n') : (r.status === 'in_progress' ? 'r' : 'q'),
        EVC[r.event] || 'Y', a, done && a && b ? Math.round((b - a) / 1000) : null, /깨우기/.test(r.name || '') ? 1 : 0, r.run_attempt);
    });
  }
  function addDh(dh) {
    if (!dh) return;
    (dh.runs || []).forEach(function (r) { var st = parseKst(r.at), en = parseKst(r.end); addRun(r.id, r.wf, r.st === 'completed' ? (CC[r.cc] || 'n') : (r.st === 'in_progress' ? 'r' : 'q'), EVC[r.ev] || 'Y', st, en && st ? Math.round((en - st) / 1000) : null, /깨우기/.test(r.name || '') ? 1 : 0, 1); });
    (dh.wf || []).forEach(function (w) { var r = w.last; if (!r || !r.id) return; var st = parseKst(r.at), en = parseKst(r.end); addRun(r.id, w.file, r.st === 'completed' ? (CC[r.cc] || 'n') : (r.st === 'in_progress' ? 'r' : 'q'), EVC[r.ev] || 'Y', st, en && st ? Math.round((en - st) / 1000) : null, /깨우기/.test(r.name || '') ? 1 : 0, 1); });
  }
  function reindex() {
    var by = {}, min = null;
    Object.keys(S.runs).forEach(function (k) { var r = S.runs[k]; (by[r.f] = by[r.f] || []).push(r); });
    Object.keys(by).forEach(function (f) { by[f].sort(function (a, b) { return b.st - a.st; }); });
    S.byFile = by;
    if (S.r26 && S.r26.gen_ts) min = S.r26.gen_ts - (S.r26.hours || 26) * HOUR;
    else Object.keys(S.runs).forEach(function (k) { var t = S.runs[k].st; if (t && (min == null || t < min)) min = t; });
    S.cover = min;
  }

  // ───── 상태 계산
  function isDeploy(f) { return f === 'pages-build-deployment' || f === 'pages.yml'; }   // 웹판 배포(옛 빌드·2026-12-09부터 pages.yml) — 지금 도는 일·일정표·최근 기록에서 뺌
  function fileOf(name) { var w = S.I && S.I.wfn[name]; return w ? w.file : (name === 'pages-build-deployment' ? 'pages-build-deployment' : name + '.yml'); }
  function isFail(c) { return c === 'f' || c === 't' || c === 'u'; }
  function wfState(file) {
    var rs = S.byFile[file] || [], run = null, last = null, real = null, okAt = null, d1 = { ok: 0, fail: 0, cx: 0, n: 0 }, since = Date.now() - DAY;
    rs.forEach(function (r) {
      if ((r.c === 'r' || r.c === 'q')) { if (!run || r.st > run.st) run = r; }
      else {
        if (!last) last = r;
        if (!real && r.c !== 'x' && r.c !== 'k') real = r;
        if (okAt == null && r.c === 's') okAt = r.st + (r.sec || 0) * 1000;
      }
      if (r.st >= since) { d1.n++; if (r.c === 's') d1.ok++; else if (isFail(r.c)) d1.fail++; else if (r.c === 'x') d1.cx++; }
    });
    if (run && Date.now() - run.st > 7 * HOUR) run = null;          // 오래된 '도는 중'(기록 늦음)은 믿지 않음
    var w = S.I && S.I.wf[file], st = 'na';
    if (w && w.state && w.state !== 'active' && !run) return { st: 'idle', off: true, run: null, last: last, real: real, okAt: okAt, d1: d1 };
    if (run) st = 'live';
    else if (real) st = real.c === 's' || real.c === 'n' ? 'ok' : isFail(real.c) ? 'stop' : 'na';
    if (st === 'stop' && w && (w.kind === 'test') && real.st < Date.now() - 26 * HOUR) st = 'idle';
    if (st === 'na' && w && !w.crons.length) st = 'idle';
    return { st: st, run: run, last: last, real: real, okAt: okAt, d1: d1 };
  }
  function liveOf(id) { return S.live && S.live.agents ? S.live.agents[id] : null; }
  function tasksOf(id) { return S.cat ? S.cat.claude.tasks.filter(function (t) { return t.agent === id; }) : []; }
  function taskNext(t) { if (!t.on) return null; if (t.cron) return nextSlot([t.cron], t.tz, Date.now()); var n = parseKst(t.next); return n && n > Date.now() ? n : null; }
  function taskEst(t) {          // 지금 돌고 있을 수 있나(예약 시각 + 평소 걸린 시간)
    if (!t.on || !t.cron) return null;
    var now = Date.now(), m = Math.max(4, (t.min || 3) * 1.6), sl = slotsOn([t.cron], t.tz, dayStart(now)).concat(slotsOn([t.cron], t.tz, dayStart(now) - DAY));
    for (var i = 0; i < sl.length; i++) if (sl[i] <= now && now < sl[i] + m * MIN) return sl[i];
    return null;
  }
  function agentState(id) {
    var a = S.I.ag[id] || {}, mk = liveOf(id), tasks = tasksOf(id).filter(function (t) { return t.on && !t.once; }), now = Date.now();
    var o = { st: 'na', txt: '', note: '', next: null, last: null, est: null, run: null, model: a.model || '' };
    tasks.forEach(function (t) { var n = taskNext(t); if (n && (!o.next || n < o.next)) o.next = n; var e = taskEst(t); if (e && !o.est) o.est = { at: e, t: t };
      var f = parseKst(t.fired); if (f && (!o.last || f > o.last.at)) o.last = { at: f, st: t.st, t: t }; });
    (a.wf || []).forEach(function (n) { var w = S.I.wfn[n]; if (!w) return; var ws = wfState(w.file); if (ws.run && !o.run) o.run = ws.run;
      if (a.by === 'GitHub') { var nx = nextSlot(w.crons, 0, now); if (nx && (!o.next || nx < o.next)) o.next = nx; if (ws.real && (!o.last || ws.real.st > o.last.at)) o.last = { at: ws.real.st, st: ws.real.c === 's' ? 'ok' : isFail(ws.real.c) ? 'fail' : 'none', run: ws.real }; } });
    var mst = mk ? parseKst(mk.started) : null, men = mk ? parseKst(mk.ended) : null;
    if (mk && mk.state === 'running' && mst && now - mst < 8 * HOUR) { o.st = 'live'; o.txt = hhmm(mst) + '부터 진행 중(' + Math.max(0, Math.round((now - mst) / MIN)) + '분째)'; o.note = mk.note || ''; o.mk = mk; return o; }
    if (a.by === 'GitHub' && o.run) { o.st = 'live'; o.txt = hhmm(o.run.st) + '부터 도는 중'; return o; }
    if (mk && (mk.state === 'done' || mk.state === 'failed' || mk.state === 'stopped') && men && now - men < 30 * HOUR) {
      o.st = mk.state === 'done' ? 'ok' : 'stop'; o.txt = (mk.state === 'done' ? '끝남 ' : mk.state === 'failed' ? '실패 ' : '멈춤 ') + mdhm(men) + (mst ? ' (' + Math.max(1, Math.round((men - mst) / MIN)) + '분)' : ''); o.note = mk.note || ''; o.mk = mk;
    } else if (o.est) { o.st = 'live'; o.estOnly = true; o.txt = hhmm(o.est.at) + ' 예약 — 도는 중일 수 있음(추정)'; }
    else if (o.last) { o.st = o.last.st === 'ok' ? 'ok' : o.last.st === 'fail' ? 'stop' : 'na'; o.txt = '마지막 ' + mdhm(o.last.at) + ' · ' + (o.last.st === 'ok' ? '정상' : o.last.st === 'fail' ? '실패' : '결과 확인 불가'); }
    if (id === 'upgrade' && S.live && S.live.upgrade && S.live.upgrade.at && o.st !== 'live') { var ua = parseKst(S.live.upgrade.at); if (ua && (!o.last || ua >= o.last.at - 40 * MIN)) { o.st = 'ok'; o.txt = '마지막 ' + (S.live.upgrade.mode === 'weekly' ? '주간 정밀 점검 ' : '매일 점검 ') + mdhm(ua) + ' 끝남'; } }
    if (o.st !== 'live' || o.estOnly) { var ac = actOf(id)[0], act = ac ? (typeof ac[1] === 'number' ? ac[1] : parseKst(ac[1])) : null;
      if (act && now - act < 25 * MIN && (id === 'repair' || id === 'upgrade')) { o.st = 'live'; o.estOnly = true; o.txt = '최근 커밋 ' + ago(act) + ' — 일하는 중으로 보임'; o.note = ac[2]; } }
    if (id === 'lab' && mk && mk.done && !o.mk) { var dt0 = parseKst(String(mk.done.at || '').replace(' KST', '')); if (dt0) { o.st = o.st === 'na' ? 'ok' : o.st; o.txt = o.txt || ('마지막 완료 ' + mdhm(dt0)); o.note = (mk.done.by || ''); } }
    return o;
  }
  function claudeFails() {
    var T0 = S.cat ? S.cat.claude.tasks : [], now = Date.now();
    return T0.filter(function (t) { var base = t.name.split('(')[0].trim(), saved = T0.some(function (f) { return f.fb && f !== t && f.name.indexOf(base) === 0 && f.st === 'ok' && parseKst(f.fired) > parseKst(t.fired); });
      return t.on && t.st === 'fail' && !saved && parseKst(t.fired) > now - 26 * HOUR; });
  }
  function relayAge(k) { var t = S.hb[k]; return t ? Date.now() - t : null; }
  function inHours(spec) { if (!spec) return false; var m = /^(\d\d):(\d\d)-(\d\d):(\d\d)$/.exec(spec); if (!m) return false; var k = kd(Date.now()), now = k.h * 60 + k.mi, a = +m[1] * 60 + +m[2], b = +m[3] * 60 + +m[4];
    var trade = S.judgeCal ? S.judgeCal.trade(k.y + '-' + p2(k.mo) + '-' + p2(k.d)) : (k.dow > 0 && k.dow < 6);
    if (a <= b) return trade && now >= a && now <= b; return now >= a || now <= b; }
  function toolState(id) {
    var o = { st: 'na', lines: [] }, now = Date.now();
    if (id === 'gha') { var run = 0, fail = 0; Object.keys(S.byFile).forEach(function (f) { var ws = wfState(f); if (ws.run) run++; if (ws.st === 'stop') fail++; }); o.st = fail ? 'stop' : run ? 'live' : 'ok'; o.lines.push(['지금 도는 워크플로', run + '개'], ['마지막 실행이 실패인 것', fail + '개']);
      if (S.cat && S.cat.audit && S.cat.audit.summary) o.lines.push(['7일 성공률', S.cat.audit.summary.success_rate + '% (' + S.cat.audit.summary.runs + '번)']); }
    else if (id === 'pages') { var wg = wfState('web-gate.yml'); o.st = wg.st; o.lines.push(['마지막 올림', wg.real ? mdhm(wg.real.st) + ' · ' + (wg.real.c === 's' ? '정상' : isFail(wg.real.c) ? '실패' : '취소') : '확인 불가'], ['24시간 올림', wg.d1.ok + '번'], ['옛 주소(GitHub Pages)', '새 주소로 넘기는 쪽만 — 2026-12-27 부터 커밋마다 다시 만들지 않음']); }
    else if (id === 'claude') { var T = S.cat ? S.cat.claude.tasks : [], on = T.filter(function (t) { return t.on; }), bad = claudeFails(); o.st = bad.length ? 'stop' : 'ok';
      o.lines.push(['켜진 예약', on.length + '개 (반복 ' + on.filter(function (t) { return !t.once; }).length + ')'], ['최근 실패', bad.length ? bad.map(function (t) { return t.name; }).join(', ') : '없음'], ['결과 확인 시각', S.cat ? (S.cat.claude.at || '확인 불가') : '–']); }
    else if (id === 'pc') { var pc = S.dh && S.dh.pc, t = pc ? parseKst(pc.last_at) : null; var fin = pc && pc.last_kind === 'done'; o.st = t == null ? 'na' : fin ? 'idle' : now - t > 26 * HOUR ? 'stop' : 'ok';      // 2026-12-27: '수집 완료'로 끝난 수집기를 문제로 세지 않음(12/11 13:20 과거 분봉 받기 끝)
      o.lines.push(['마지막 알림', t ? mdhm(t) + ' (' + ago(t) + ')' + (fin ? ' · 다 받아 끝남' : '') : '확인 불가']); if (pc && pc.msgs && pc.msgs[0]) o.lines.push(['내용', String(pc.msgs[0].text || '').split('\n').slice(0, 3).join(' · ')]); if (pc && pc.kofia_at) o.lines.push(['금투협 사본', pc.kofia_at]); }
    else if (id === 'kis') { var tk = wfState('kis-token.yml'), br = S.dh && (S.dh.br || []).filter(function (b) { return b.name === 'kis-token'; })[0], bt = br ? parseKst(br.when) : null;
      o.st = bt && now - bt < 30 * HOUR ? (tk.st === 'stop' ? 'stop' : 'ok') : tk.st; o.lines.push(['토큰 보관함 갱신', bt ? mdhm(bt) + ' (' + ago(bt) + ')' : '확인 불가'], ['다음 갱신', (function () { var w = S.I.wf['kis-token.yml']; var n = w ? nextSlot(w.crons, 0, now) : null; return n ? mdhm(n) : '–'; })()]); }
    else if (id === 'krx') { var names = ['dashboard-update', 'money', 'fo-dashboard', 'short-backfill'], s = 'na'; names.forEach(function (n) { var ws = wfState(fileOf(n)); s = worst(s, ws.st === 'idle' ? 'na' : ws.st); o.lines.push([n, stTxt(ws.st) + (ws.real ? ' · ' + mdhm(ws.real.st) : '')]); }); o.st = s; }
    else if (id === 'relay') { var chs = (S.cat && S.cat.relay) || [], fresh = 0, exp = 0, s2 = 'ok', any = Object.keys(S.hb).length;
      // 2026-12-09: 자료 수집 현황(datahub judge.js)과 같은 기준 — 채널마다 등록부 hbmax(없으면 3분)로 '받는 중'을 세고,
      // 판정이 있으면 그 채널을 읽는 자료의 판정을 따른다(받는 워크플로가 실행 사이라 조용한 것은 고장이 아님). 판정이 없을 때만 5분(또는 hbmax) 넘음으로 본다.
      chs.forEach(function (c) { var a = relayAge(c.k), on = inHours(c.hours), hm = 0, js = null;
        ((S.dh && S.dh.ds) || []).forEach(function (d) { if (d.hb !== c.k) return; if (d.hbmax) hm = Math.max(hm, d.hbmax * 1000); var x = S.judged && S.judged[d.id]; if (x) { var m = x.j.s === 'late' || x.j.s === 'stop' ? 'late' : x.j.s === 'rest' ? 'rest' : 'ok'; js = js ? worst(js, m) : m; } });
        var bad = on && (js ? js === 'late' : (a == null || a > Math.max(5 * MIN, hm)));
        if (on) exp++; if (a != null && a < (hm || 3 * MIN)) fresh++; if (bad) { s2 = worst(s2, 'late'); o.bad = (o.bad || 0) + 1; }
        o.lines.push([c.t, a == null ? (on ? (js === 'rest' ? '맥박 없음 · 실행 사이' : '맥박 없음') : '쉬는 시간') : (a < 90e3 ? '방금' : ago(S.hb[c.k])) + (on ? (bad ? ' · 늦음' : js === 'rest' && a >= (hm || 3 * MIN) ? ' · 실행 사이' : '') : ' · 쉬는 시간')]); });
      o.judged = !!S.judged; o.st = !S.hbAt ? 'na' : (exp && !any ? 'stop' : exp ? s2 : 'ok'); o.sum = '지금 받는 채널 ' + fresh + '개' + (exp ? ' / 시간대 안 ' + exp + '개' : '') + (o.bad ? ' · 늦은 채널 ' + o.bad + '개' : ''); }
    else if (id === 'wake') { var wk = (S.live && S.live.wake) || {}, info = (S.I.tool.wake || {}).info || {}; o.st = wk.active || info.active ? 'ok' : 'stop'; o.lines.push(['켜짐', (wk.active || info.active) ? '켜짐(' + (wk.since || info.since || '') + '부터)' : '꺼짐'], ['깨우는 칸', (wk.entries || info.entries || '–') + '칸 · 워크플로 ' + (info.n || '–') + '개']); }
    else if (id === 'hubw') { o.st = S.mode === 'worker' ? 'ok' : S.mode === 'direct' ? 'late' : 'na'; o.lines.push(['지금 쓰는 길', S.mode === 'worker' ? '창구(15초)' : S.mode === 'direct' ? 'GitHub 직접(창구 안 됨)' : S.mode === 'saved' ? '저장된 값' : '확인 중'], ['토큰 남은 조회', S.rlW != null ? S.rlW + '번/시간' : '–']); }
    else if (id === 'kakao') { var kl = S.live && S.live.kakao && S.live.kakao.last; o.st = 'ok'; o.lines.push(['대시보드 알림 마지막', kl || '확인 불가']); ['ops-notify.yml', 'ai-board-alert.yml', 'pc-notify.yml', 'usx-alert.yml', 'inbox-tool.yml'].forEach(function (f) { var ws = wfState(f); if (ws.real) o.lines.push([f === 'inbox-tool.yml' ? '알림 경로 점검' : f.replace('.yml', ''), mdhm(ws.real.st) + ' · ' + (ws.real.c === 's' ? (f === 'inbox-tool.yml' ? '정상' : '보냄') : isFail(ws.real.c) ? '실패' : '취소')]); if (ws.st === 'stop') o.st = 'stop'; }); }
    else if (id === 'cfclock') { var r1 = wfState('intraday-flow.yml'), r2 = wfState('reach.yml'); o.st = worst(r1.st === 'idle' ? 'na' : r1.st, r2.st === 'idle' ? 'na' : r2.st); o.lines.push(['장중 수급(부르는 대상)', stTxt(r1.st) + (r1.real ? ' · ' + mdhm(r1.real.st) : '')], ['장중 도달 확률', stTxt(r2.st) + (r2.real ? ' · ' + mdhm(r2.real.st) : '')]); }
    return o;
  }
  function judgeAll() {
    if (!S.dh || !window.DH || !S.dh.ds) return null;
    var wf = {}, running = {};
    (S.dh.wf || []).forEach(function (w) { var o = {}; for (var k in w) o[k] = w[k]; var ws = wfState(w.file);
      if (ws.real) o.last = { st: 'completed', cc: { s: 'success', f: 'failure', t: 'timed_out', u: 'startup_failure', n: 'neutral' }[ws.real.c] || 'success' };
      if (ws.run && w.file !== 'datahub.yml') running[w.name] = true; if (ws.okAt) o.ok_at = ymdhm(ws.okAt); wf[w.name] = o; });
    var brWhen = {}; (S.dh.br || []).forEach(function (b) { brWhen[b.name] = window.DH.parseKst(b.when); });
    var cal = new window.DH.Cal(S.dh.holidays); S.judgeCal = cal;
    var ctx = { now: S.mode === 'saved' && S.dh.gen_ts ? S.dh.gen_ts : Date.now(), cal: cal, wf: wf, hb: S.hb, hbOk: Object.keys(S.hb).length > 0, running: running, brWhen: brWhen }, out = {};
    S.dh.ds.forEach(function (d) { try { out[d.id] = { d: d, j: window.DH.judge(d, ctx) }; } catch (e) { } });
    return out;
  }
  function groupState(g) {
    var o = { st: 'na', stop: 0, late: 0, live: 0, ok: 0, n: 0, items: [] };
    if (!S.judged) return o;
    Object.keys(S.judged).forEach(function (k) { var x = S.judged[k]; if (x.d.g !== g) return; var s = x.j.s; o.n++; o.items.push(x);
      if (s === 'stop') o.stop++; else if (s === 'late') o.late++; else if (s === 'live') o.live++; else if (s === 'ok' || s === 'fill') o.ok++; });
    o.st = o.stop ? 'stop' : o.late ? 'late' : o.live ? 'live' : o.ok ? 'ok' : 'na';
    return o;
  }
  function howState(hows) {
    var o = { st: 'na', stop: 0, late: 0, live: 0, ok: 0, n: 0, items: [] };
    Object.keys(S.judged || {}).forEach(function (k) { var x = S.judged[k]; if (hows.indexOf(x.d.how) < 0) return; var s2 = x.j.s; if (s2 === 'idle') return; o.n++; o.items.push(x);
      if (s2 === 'stop') o.stop++; else if (s2 === 'late') o.late++; else if (s2 === 'live') o.live++; else if (s2 === 'ok' || s2 === 'fill') o.ok++; });
    o.st = o.stop ? 'stop' : o.late ? 'late' : o.live ? 'live' : o.ok ? 'ok' : 'na';
    return o;
  }
  function nodeState(n) {
    var st = 'na', cnt = { live: 0, stop: 0, late: 0 }, parts = [];
    (n.wf || []).forEach(function (name) { var f = fileOf(name), ws = wfState(f); parts.push({ k: 'wf', name: name, f: f, ws: ws }); var s = ws.st === 'idle' ? 'na' : ws.st; st = worst(st, s); if (s === 'live') cnt.live++; if (s === 'stop') cnt.stop++; });
    (n.g || []).forEach(function (g) { var gs = groupState(g); parts.push({ k: 'g', g: g, gs: gs }); st = worst(st, gs.st); cnt.stop += gs.stop; cnt.late += gs.late; });
    if (n.tool) { var ts = toolState(n.tool); parts.push({ k: 'tool', id: n.tool, ts: ts }); st = worst(st, ts.st); }
    if (n.agent) { var as = agentState(n.agent); parts.push({ k: 'agent', id: n.agent, as: as }); st = worst(st, as.estOnly ? 'na' : as.st); if (as.st === 'live' && !as.estOnly) cnt.live++; }
    if (n.h && S.judged) { var hs = howState(n.h); parts.push({ k: 'h', h: n.h, gs: hs }); st = worst(st, hs.st); cnt.stop += hs.stop; cnt.late += hs.late; }
    if (n.special === 'main') { var c0 = (S.commits || [])[0], ct = c0 ? (typeof c0[1] === 'number' ? c0[1] : parseKst(c0[1])) : null; if (ct) { var s1 = Date.now() - ct < 6 * HOUR ? 'ok' : 'na'; st = worst(st, s1); parts.push({ k: 'info', t: '마지막 커밋 ' + mdhm(ct) + ' — ' + (c0[2] || '') }); } }
    if (n.special === 'br' && S.dh && S.dh.br) { var bl = S.dh.br.map(function (b) { return parseKst(b.when); }).filter(Boolean).sort(function (a, b) { return b - a; }); if (bl.length) { st = worst(st, Date.now() - bl[0] < 6 * HOUR ? 'ok' : 'na'); parts.push({ k: 'info', t: '가지 ' + S.dh.br.length + '개 · 마지막 갱신 ' + mdhm(bl[0]) }); } }
    if (n.queue) { var q = qCounts(); st = worst(st, q.appr ? 'late' : 'ok'); }
    return { st: st, cnt: cnt, parts: parts };
  }
  function qCounts() {
    var c = (S.live && S.live.queue && S.live.queue.counts) || {};
    return { appr: c.needs_approval || 0, todo: (c.open || 0) + (c.approved || 0), prog: c.in_progress || 0, open: (S.live && S.live.repair && S.live.repair.open.length) || 0 };
  }

  // ───── 오늘 일정(예약 + 실제 실행 맞추기)
  function buildEvents() {
    var now = Date.now(), ds = dayStart(now), ev = [], used = {};
    if (!S.cat) return ev;
    S.cat.wf.forEach(function (w) {
      var lane = KIND_LANE[w.kind] || 'calc', d = w.st7 && w.st7.dur ? w.st7.dur : 1, rs = (S.byFile[w.file] || []).slice().reverse();
      if (w.state && w.state !== 'active') return;              // GitHub 화면에서 끈 워크플로는 예약이 돌지 않음
      if (w.crons.length) {
        var sls = slotsOn(w.crons, 0, ds), alt = w.after.length > 0 || w.push || w.clock;
        sls.forEach(function (t, si) {
          var win = Math.min(150, si + 1 < sls.length ? (sls[si + 1] - t) / MIN - 1 : 150), best = null, cx = null, other = null;
          for (var i = 0; i < rs.length; i++) { var r = rs[i]; if (used[r.id] || r.st < t - 3 * MIN || r.st > t + win * MIN) continue;
            if (!(r.ev === 'S' || r.ev === 'D')) { if (!other && r.c !== 'x' && r.c !== 'k') other = r; continue; }
            if (r.c === 'x' || r.c === 'k') { if (!cx) cx = r; continue; } best = r; break; }
          if (!best && !cx && other && alt) best = other;
          var r0 = best || cx, st;
          if (r0) { used[r0.id] = 1; if (best) rs.forEach(function (r) { if ((r.c === 'x' || r.c === 'k') && Math.abs(r.st - best.st) < 25 * MIN) used[r.id] = 1; });
            st = r0.c === 'r' || r0.c === 'q' ? 'live' : r0.c === 's' || r0.c === 'n' ? 'ok' : isFail(r0.c) ? 'stop' : 'cancel'; }
          else st = t > now ? 'wait' : now - t < 20 * MIN ? 'due' : (S.cover && t >= S.cover && !alt ? 'miss' : 'na');
          ev.push({ lane: lane, t: r0 && r0.st > t - 3 * MIN ? Math.min(r0.st, t + 150 * MIN) : t, plan: t, d: r0 && r0.sec ? r0.sec / 60 : r0 && (r0.c === 'r' || r0.c === 'q') ? Math.max(1, (now - r0.st) / MIN) : d, st: st, w: w, run: r0, k: 'wf' });
        });
      } else if (!isDeploy(w.file)) {
        rs.forEach(function (r) { if (r.st < ds || r.st > ds + DAY) return; ev.push({ lane: 'evt', t: r.st, plan: null, d: r.sec ? r.sec / 60 : (r.c === 'r' || r.c === 'q') ? Math.max(1, (now - r.st) / MIN) : d, st: r.c === 'r' || r.c === 'q' ? 'live' : r.c === 's' || r.c === 'n' ? 'ok' : isFail(r.c) ? 'stop' : 'cancel', w: w, run: r, k: 'wf' }); });
      }
    });
    S.cat.claude.tasks.forEach(function (t) {
      if (!t.on || !t.cron) return;
      var lane = t.agent && t.agent !== 'publish' ? 'cag' : 'cpub', mk = t.agent ? liveOf(t.agent) : null;
      slotsOn([t.cron], t.tz, ds).forEach(function (s) {
        var st, f = parseKst(t.fired), d = t.min || 2, mst = mk ? parseKst(mk.started) : null, men = mk ? parseKst(mk.ended) : null;
        if (mst && Math.abs(mst - s) < 40 * MIN) { st = mk.state === 'running' ? 'live' : mk.state === 'done' ? 'ok' : 'stop'; d = men ? (men - mst) / MIN : Math.max(1, (now - mst) / MIN); }
        else if (f && Math.abs(f - s) < 6 * MIN) st = t.st === 'ok' ? 'ok' : t.st === 'fail' ? 'stop' : 'na';
        else if (s > now) st = 'wait';
        else if (now < s + Math.max(4, d * 1.6) * MIN) st = 'est';
        else st = 'na';
        ev.push({ lane: lane, t: s, plan: s, d: d, st: st, task: t, k: 'ct' });
      });
    });
    return ev;
  }

  // ───── 문제 찾기
  function findProblems() {
    var P = [], now = Date.now();
    if (!S.cat) return P;
    S.cat.wf.forEach(function (w) { var ws = wfState(w.file); if (w.kind !== 'test' && ws.st === 'stop' && ws.real && ws.real.st > now - 26 * HOUR) P.push({ sev: 'stop', k: 'wf', f: w.file, t: w.name + ' — 마지막 실행 실패', at: ws.real.st }); });
    if (S.judged) Object.keys(S.judged).forEach(function (k) { var x = S.judged[k]; if (x.j.s === 'stop' || x.j.s === 'late') P.push({ sev: x.j.s, k: 'ds', id: k, t: x.d.n + ' — ' + x.j.t, why: x.j.why, g: x.d.g }); });
    claudeFails().forEach(function (t) { P.push({ sev: 'stop', k: 'ct', t: t.name + ' — 실패', why: t.why || t.stT, at: parseKst(t.fired) }); });
    ['repair', 'upgrade', 'judge', 'paper', 'lab'].forEach(function (id) { var mk = liveOf(id); if (mk && (mk.state === 'failed' || mk.state === 'stopped') && now - (parseKst(mk.ended) || 0) < 26 * HOUR) P.push({ sev: 'stop', k: 'ag', id: id, t: (S.I.ag[id] || {}).t + ' — ' + (mk.state === 'failed' ? '실패' : '멈춤'), why: mk.note }); });
    var rt = toolState('relay');   // 판정이 있으면 늦은 채널은 위의 자료 줄로 이미 나옴 — 중계 전체가 조용할 때(또는 판정이 없을 때)만 따로 올림
    if (rt.st === 'stop' || (rt.st === 'late' && !rt.judged)) P.push({ sev: rt.st, k: 'tool', id: 'relay', t: rt.st === 'stop' ? '실시간 중계 — 모든 채널 맥박 없음' : '실시간 중계 — 맥박이 끊긴 채널', why: rt.sum });
    var pc = toolState('pc'); if (pc.st === 'stop') P.push({ sev: 'stop', k: 'tool', id: 'pc', t: 'PC 분봉 수집기 — 26시간 넘게 알림 없음' });
    P.sort(function (a, b) { return (RANK[b.sev] - RANK[a.sev]) || ((b.at || 0) - (a.at || 0)); });
    return P;
  }

  // ───── 그리기: 머리·지금 띠
  function paintConn() {
    var el = $('conn'), t;
    if (S.mode === 'worker') t = dot('live') + '실시간 · 창구 15초 · <span data-ago="' + S.okAt + '">' + ago(S.okAt) + '</span>';
    else if (S.mode === 'direct') t = dot('late') + '실시간 · GitHub 직접' + (S.rl != null ? ' · 남은 조회 ' + S.rl : '') + ' · <span data-ago="' + S.okAt + '">' + ago(S.okAt) + '</span>';
    else if (S.mode === 'saved') t = dot('na') + '저장된 값 · ' + esc((S.live && S.live.gen) || (S.cat && S.cat.gen) || '') + ' 기준';
    else if (S.mode === 'err') t = dot('stop') + '실시간 자료를 받지 못함 — 다시 시도 중';
    else t = dot('na') + '불러오는 중…';
    el.innerHTML = t;
  }
  function paintNow(events, P) {
    var now = Date.now(), run = [];
    Object.keys(S.byFile).forEach(function (f) { if (isDeploy(f)) return; var ws = wfState(f); if (ws.run) run.push({ name: (S.I.wf[f] || {}).name || f.replace('.yml', ''), f: f, at: ws.run.st }); });
    run.sort(function (a, b) { return a.at - b.at; });
    var ags = [], est = [];
    S.cat.agents.forEach(function (a) { if (a.by !== 'Claude') return; var s = agentState(a.id); if (s.st === 'live' && !s.estOnly) ags.push(a.t); else if (s.estOnly) est.push(a.t); });
    $('n-run').textContent = run.length + ags.length;
    $('n-run-src').textContent = est.length ? '추정 ' + est.length : '';
    $('n-run-l').innerHTML = (ags.length ? '<div class="chipl">' + ags.map(function (n) { return '<span class="mini live">' + esc(n) + '</span>'; }).join('') + '</div>' : '') +
      '<div class="chipl">' + run.slice(0, 7).map(function (r) { return '<span class="mini live" title="' + esc(hhmm(r.at)) + '부터">' + esc(r.name) + '</span>'; }).join('') + (run.length > 7 ? '<span class="mini">외 ' + (run.length - 7) + '</span>' : '') +
      (est.length ? est.map(function (n) { return '<span class="mini">' + esc(n) + '(추정)</span>'; }).join('') : '') + '</div>' + (!run.length && !ags.length && !est.length ? '<span class="muted">도는 일 없음</span>' : '');
    var up = events.filter(function (e) { return e.st === 'wait' && e.t > now && !(e.w && isNoisy(e.w)); }).sort(function (a, b) { return a.t - b.t; });
    $('n-next-n').textContent = up.length ? '오늘 남은 ' + up.length : '';
    $('n-next').innerHTML = up.slice(0, 4).map(function (e) { return '<div class="nl"><span class="tm">' + hhmm(e.t) + '</span><span class="nm">' + esc(evName(e)) + '</span><span class="ag">' + until(e.t) + '</span></div>'; }).join('') || '<span class="muted">오늘 남은 예약 없음</span>';
    var stop = P.filter(function (p) { return p.sev === 'stop'; }), late = P.filter(function (p) { return p.sev === 'late'; });
    $('n-prob').textContent = stop.length; $('n-prob').className = 'v ' + (stop.length ? 'c-stop' : 'c-ok');
    $('n-prob-late').textContent = late.length ? '늦음 ' + late.length : '';
    $('n-prob-l').innerHTML = (stop.concat(late)).slice(0, 3).map(function (p) { return '<div class="nl"><span class="dot ' + p.sev + '"></span><span class="nm">' + esc(p.t) + '</span></div>'; }).join('') || '<span class="muted">지금 보이는 문제 없음</span>';
    var q = qCounts();
    $('n-q').textContent = q.appr; $('n-q').className = 'v ' + (q.appr ? 'c-late' : '');
    $('n-q-l').innerHTML = '승인 대기 <b>' + q.appr + '</b> · 처리 대기 <b>' + q.todo + '</b>' + (q.prog ? ' · 진행 중 <b>' + q.prog + '</b>' : '') + '<br>수리 요청 열림 <b>' + q.open + '</b>' + (S.live && S.live.evolve ? ' · 조용한 고장 <b>' + evNew().length + '</b>' : '');
  }
  function isNoisy(w) { return w.crons.some(function (c) { var f = c.split(/\s+/); return f[1] === '*'; }); }
  function evName(e) { return e.k === 'ct' ? e.task.name.replace(/\(Fable 사용량 한도 시 Opus 5\.5\)/, '') + ' (Claude)' : (e.w.do ? e.w.name + ' — ' + e.w.do : e.w.name); }

  // ───── 흐름도
  // 2026-12-16 사용자 요청 "층별 흐름도를 이용해서 총괄창 상단 자료흐름도를 개선해":
  //   · 층 번호 · 판마다 작은 칸(목록의 c:1) · 칸을 누르면 고름 — 이어진 칸만 남기고(나머지 흐리게) 받아 오는 길은 파랑, 넘겨 주는 길은 주황.
  //   · 고른 칸은 아래 막대에 받는 곳·주는 곳과 '자세히'·'판 열기'. 같은 칸을 한 번 더 누르면 자세히(전에는 한 번에 자세히).
  //   · 좁은 화면(전에는 선 없음): 고른 칸의 길만 위아래로 그린다. 목록 edges 의 셋째 값 1 = 조용한 길(고르거나 올렸을 때만).
  var edgeHL = null, flowSel = null;
  var F_IN = '#338ced', F_OUT = '#e76624';
  function flowNode(id) { var F = S.cat.flow; return F.nodes.filter(function (x) { return x.id === id; })[0]; }
  function flowNb(id) { var m = {}; (S.cat.flow.edges || []).forEach(function (e) { if (e[0] === id) m[e[1]] = 'out'; else if (e[1] === id) m[e[0]] = 'in'; }); return m; }
  function paintFlow() {
    var F = S.cat.flow, lanes = F.lanes || [], html = '';
    if (flowSel && !flowNode(flowSel)) flowSel = null;
    var nb = flowSel ? flowNb(flowSel) : null;
    lanes.forEach(function (ln, li) {
      var nodes = F.nodes.filter(function (n) { return n.lane === ln.id; });
      html += (li ? '<div class="lane-arrow" aria-hidden="true">↓</div>' : '') + '<div class="lane" data-lane="' + ln.id + '"><div class="lt"><span><b class="lno">' + (li + 1) + '</b>' + esc(ln.t) + '</span></div><div class="lnodes">';
      nodes.forEach(function (n) {
        var ns = nodeState(n), m = [], c = !!n.c;
        if (ns.cnt.live) m.push('<span class="mini live">' + (c ? '도는 ' : '도는 중 ') + ns.cnt.live + '</span>');
        if (ns.cnt.stop) m.push('<span class="mini stop">문제 ' + ns.cnt.stop + '</span>');
        if (ns.cnt.late) m.push('<span class="mini late">늦음 ' + ns.cnt.late + '</span>');
        if (n.tool === 'relay') { var rs = toolState('relay'); if (rs.sum) m.push('<span class="mini">' + esc(rs.sum.replace('지금 받는 채널 ', '채널 ')) + '</span>'); }
        var est2 = n.agent && ns.st === 'na' && agentState(n.agent).estOnly;
        var cls = 'node s-' + ns.st + (c ? ' nc' : '') + (n.id === flowSel ? ' sel' : nb && nb[n.id] ? ' nb nb-' + nb[n.id] : '');
        html += '<button class="' + cls + '" data-node="' + n.id + '" id="nd-' + n.id + '"' + (c && n.sub ? ' title="' + esc(n.sub) + '"' : '') + (n.id === flowSel ? ' aria-pressed="true"' : '') + '><div class="nh">' + dot(est2 ? 'est' : ns.st) + '<span class="nt2">' + esc(n.t) + '</span>' + (c && m.length ? '<span class="nx">' + m.join('') + '</span>' : '') + '</div>' +
          (c ? '' : '<div class="ns">' + esc(n.sub || '') + '</div>' + (m.length ? '<div class="nm2">' + m.join('') + '</div>' : '')) + '</button>';
      });
      html += '</div></div>';
    });
    var box = $('lanes'); box.innerHTML = html; box.style.setProperty('--ln', lanes.length || 5); box.classList.toggle('has-sel', !!flowSel);
    var L = F.loop || [];
    $('loop').innerHTML = '<span class="lt">운영 고리</span>' + L.map(function (n, i) {
      var ns = nodeState(n), extra = n.queue ? (function () { var q = qCounts(); return ' · 승인 ' + q.appr + ' · 처리 ' + q.todo; })() : '', est = n.agent && agentState(n.agent).estOnly;
      return (i ? '<span class="ar" aria-hidden="true">' + (i === 1 ? '→' : '←') + '</span>' : '') + '<button class="lp" data-node="' + n.id + '">' + dot(est && ns.st === 'na' ? 'est' : ns.st) + esc(n.t) + '<small>' + esc((n.sub || '') + extra) + '</small></button>';
    }).join('');
    paintFlowSel(); drawEdges();
  }
  // 고른 칸 막대(화면 아래): 받는 곳 · 주는 곳 · 자세히 · 판 열기
  function paintFlowSel() {
    var el = $('fsel'); if (!el) return;
    var n = flowSel && flowNode(flowSel); if (!n) { el.hidden = true; el.innerHTML = ''; return; }
    var ns = nodeState(n), nb = flowNb(n.id), ins = [], outs = [], nm = function (id) { var o = flowNode(id); return o ? o.t : id; };
    (S.cat.flow.nodes || []).forEach(function (x) { if (nb[x.id] === 'in') ins.push(x.id); else if (nb[x.id] === 'out') outs.push(x.id); });
    var est = n.agent && ns.st === 'na' && agentState(n.agent).estOnly;
    el.innerHTML = '<div class="fi"><div class="fn">' + dot(est ? 'est' : ns.st) + esc(n.t) + '<small>' + esc(stTxt(ns.st)) + '</small></div>' +
      '<div class="fd">' + (n.sub ? esc(n.sub) : '') + (ins.length ? (n.sub ? ' ｜ ' : '') + '<b class="i">받는 곳</b> ' + ins.map(nm).map(esc).join(' · ') : '') + (outs.length ? ' ｜ <b class="o">주는 곳</b> ' + outs.map(nm).map(esc).join(' · ') : '') + '</div>' +
      '<div class="fb"><button type="button" data-fs="more">자세히</button>' + (n.link ? '<a href="' + PAGES + n.link + '" target="_blank" rel="noopener">판 열기 ↗</a>' : '') + '<button type="button" data-fs="x" aria-label="고른 칸 풀기">✕</button></div></div>';
    el.hidden = false;
  }
  function flowPick(id) {
    if (id && id === flowSel) return drNode(id);   // 고른 칸을 한 번 더 → 자세히
    flowSel = id || null; edgeHL = null; paintFlow();
  }
  function drawEdges() {
    var svg = $('flow-svg'), box = $('flow');
    if (!svg || !S.cat || getComputedStyle(svg).display === 'none') return;
    var R = box.getBoundingClientRect(), E = S.cat.flow.edges || [], back = '', front = '';
    var act = flowSel || edgeHL, wide = !window.matchMedia || window.matchMedia('(min-width:1001px)').matches, f1 = function (v) { return v.toFixed(1); };
    svg.setAttribute('viewBox', '0 0 ' + R.width + ' ' + R.height);
    E.forEach(function (e) {
      var on = act && (e[0] === act || e[1] === act);
      if (!on && (e[2] || !wide || flowSel)) return;   // 조용한 길 · 좁은 화면 · 고른 칸이 있을 때: 이어진 길만
      var a = $('nd-' + e[0]), b = $('nd-' + e[1]); if (!a || !b) return;
      var ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect(), d;
      var ax = ra.left + ra.width / 2 - R.left, ay = ra.top + ra.height / 2 - R.top, bx = rb.left + rb.width / 2 - R.left, by = rb.top + rb.height / 2 - R.top;
      var aL = ra.left - R.left, aR = ra.right - R.left, aT = ra.top - R.top, aB = ra.bottom - R.top, bL = rb.left - R.left, bR = rb.right - R.left, bT = rb.top - R.top, bB = rb.bottom - R.top;
      if (wide && bL - aR > 6) { var dx = Math.max(16, (bL - aR) / 2); d = 'M' + f1(aR) + ' ' + f1(ay) + ' C' + f1(aR + dx) + ' ' + f1(ay) + ' ' + f1(bL - dx) + ' ' + f1(by) + ' ' + f1(bL) + ' ' + f1(by); }
      else if (wide) { var sx = Math.max(aR, bR) + 15; d = 'M' + f1(aR) + ' ' + f1(ay) + ' C' + f1(sx) + ' ' + f1(ay) + ' ' + f1(sx) + ' ' + f1(by) + ' ' + f1(bR) + ' ' + f1(by); }   // 같은 층 안: 오른쪽으로 돌아서
      else if (Math.abs(by - ay) < 12) { var ty = Math.min(aT, bT) - 14; d = 'M' + f1(ax) + ' ' + f1(aT) + ' C' + f1(ax) + ' ' + f1(ty) + ' ' + f1(bx) + ' ' + f1(ty) + ' ' + f1(bx) + ' ' + f1(bT); }
      else if (by > ay) { var my = (aB + bT) / 2; d = 'M' + f1(ax) + ' ' + f1(aB) + ' C' + f1(ax) + ' ' + f1(my) + ' ' + f1(bx) + ' ' + f1(my) + ' ' + f1(bx) + ' ' + f1(bT); }
      else { var my2 = (aT + bB) / 2; d = 'M' + f1(ax) + ' ' + f1(aT) + ' C' + f1(ax) + ' ' + f1(my2) + ' ' + f1(bx) + ' ' + f1(my2) + ' ' + f1(bx) + ' ' + f1(bB); }
      var p = '<path d="' + d + '" fill="none" stroke="' + (on ? (e[1] === act ? F_IN : F_OUT) : '#4a525c') + '" stroke-width="' + (on ? 2.2 : 1.1) + '" stroke-opacity="' + (on ? 1 : .5) + '"/>';
      if (on) front += p; else back += p;
    });
    svg.innerHTML = back + front;
  }

  // ───── 에이전트 지금 · 대기열
  var AG_ORDER = ['repair', 'upgrade', 'lab', 'judge', 'paper', 'aiboard', 'publish', 'watchdog', 'datahub', 'hub'];
  function paintAgentsNow() {
    $('agents-now').innerHTML = AG_ORDER.map(function (id) {
      var a = S.I.ag[id]; if (!a) return '';
      var s = agentState(id), dotSt = s.estOnly ? 'est' : s.st, mk = liveOf(id);
      var sf = (id === 'lab' && mk && mk.self && (mk.self.short || mk.self.line)) ? '<div class="as">자기 성적 — ' + esc(mk.self.short || mk.self.line) + '</div>' : '';   // 연구소 자기 성적표(2026-12-10)
      return '<div class="arow" data-ag="' + id + '" role="button" tabindex="0">' + dot(dotSt) + '<div style="min-width:0"><div class="an">' + esc(a.t) + ' <span class="muted" style="font-weight:500;font-size:12px">' + esc(a.by) + '</span></div><div class="as">' +
        esc(s.txt || '아직 실행 기록 없음') + (s.note ? ' — ' + esc(s.note) : '') + '</div>' + sf + '</div><div class="ar2">' + (s.next ? '다음 ' + mdhm(s.next) + '<br>' + until(s.next) : esc(a.sched || '')) + '</div></div>';
    }).join('');
  }
  // 2026-12-26 사용자 승인 U-1224-27: 조용한 고장(실행은 성공인데 값이 틀린 것 — 진화 장치 ops/evolve 가 한 시간마다 찾음)과 찾는·고치는 시간. 읽기만 한다.
  function evNew() { var E = S.live && S.live.evolve; return E ? (E.items || []).filter(function (x) { return !x.known; }) : []; }
  function evolveBox() {
    var E = S.live && S.live.evolve; if (!E) return '';
    var it = E.items || [], nw = evNew(), m = E.m, sc = E.score, pl = E.plant, pc = function (a, n) { return n ? Math.round(100 * a / n) + '%' : '확인 불가'; }, fr = function (a) { return a ? a[0] + '/' + a[1] : '확인 불가'; };
    var rows = it.map(function (x) {
      return '<span class="tm">' + esc(mdhm(parseKst(x.since))) + '부터</span><span>' + esc(x.say) + (x.reopen ? ' <b>— ' + esc(x.reopen) + '</b>' : '') + '</span><span class="muted">' + (x.known ? esc(x.known) + (x.wait ? ' · ' + esc(x.wait) : '') : '확인 전') + '</span>';
    }).join('');
    return '<h3 style="margin-top:12px">조용한 고장 <small>실행은 성공인데 값이 틀린 것 · 규칙 ' + esc(E.rules == null ? '–' : E.rules) + '개가 한 시간마다 봄 · ' + esc(E.at || '') + ' 기준</small></h3>' +
      (it.length ? '<div class="rl">' + rows + '</div>' : '<div class="muted" style="font-size:12.5px">걸린 것 없음</div>') +
      (nw.length ? '<div class="hint">확인 전 ' + nw.length + '건은 수리 에이전트가 맞는지 보고 고치거나 대기열에 올립니다.</div>' : '') +
      (m ? '<div class="muted" style="font-size:12.5px;margin-top:6px">고장을 찾는 시간 가운데 값 <b>' + esc(m.med == null ? '확인 불가' : m.med + '시간') + '</b> · 하루를 넘긴 것 ' + esc(m.over) + '/' + esc(m.cnt) + '건 · 고치는 시간 위험 낮음 ' + esc(m.lo == null ? '확인 불가' : m.lo + '시간') + ' · 높음 ' + esc(m.hi == null ? '확인 불가' : m.hi + '시간') + '(승인 기다림 포함) · 같은 까닭 되풀이 ' + esc(m.again) + '건' +
        (sc ? '<br>규칙 시험(지난 사건 다시 풀기 ' + esc(sc.at || '') + '): 사건 ' + fr(sc.inc) + ' · 일부러 망가뜨린 판 ' + fr(sc.brk) + ' · 정상 판 헛걸림 ' + fr(sc.fal) : '') +
        (pl ? '<br>매주 고장 심기(' + esc(pl.at || '') + '): 자료 ' + esc(pl.files) + '가지에 심은 고장 ' + esc(pl.n) + '개 가운데 <b>' + pc(pl.caught, pl.n) + '</b>를 찾음 · 손으로 만든 규칙만으로는 ' + pc(pl.by_rules, pl.n) + (pl.prev ? ' · 지난번 ' + pc(pl.prev.caught, pl.prev.n) : '') + (pl.moved && pl.moved.length ? ' · 이번에 맞춘 기준 ' + esc(pl.moved.join(', ')) : '') : '') +
        (E.fire && E.fire.length ? '<br>수리 에이전트를 바로 깨운 최근 시각: ' + E.fire.map(esc).join(' · ') : '') + '</div>' : '');
  }
  function orderOf(it) { var m = /처리 순서 (\d+)/.exec(it.do || ''); return m ? +m[1] : 999; }
  function paintQueue() {
    var Q = (S.live && S.live.queue && S.live.queue.items) || [], groups = {
      appr: Q.filter(function (q) { return q.st === 'needs_approval'; }),
      hold: Q.filter(function (q) { return q.st === 'on_hold'; }),   // 사용자가 멈춰 둔 것(2026-12-24 U-1224-10) — 승인 대기로 세지 않고 여기 계속 보임
      todo: Q.filter(function (q) { return q.st === 'approved' || q.st === 'open'; }).sort(function (a, b) { return orderOf(a) - orderOf(b) || String(a.id).localeCompare(String(b.id)); }),
      prog: Q.filter(function (q) { return q.st === 'in_progress'; }),
      end: Q.filter(function (q) { return ['done', 'failed', 'rejected', 'withdrawn'].indexOf(q.st) >= 0; }).sort(function (a, b) { return String(b.upd).localeCompare(String(a.upd)); })
    };
    if (!UI.qF && S.live) UI.qF = groups.appr.length ? 'appr' : groups.todo.length ? 'todo' : 'end';
    var cur = UI.qF || 'appr';
    var names = { appr: '승인 대기', hold: '보류', todo: '처리 대기', prog: '진행 중', end: '최근 끝남(3일)' };
    $('q-chips').innerHTML = ['appr', 'hold', 'todo', 'prog', 'end'].map(function (k) { return '<button class="chip" data-qf="' + k + '" aria-pressed="' + (cur === k) + '">' + names[k] + ' ' + groups[k].length + '</button>'; }).join('');
    var c = (S.live && S.live.queue && S.live.queue.counts) || {};
    $('q-sub').textContent = '전체 ' + Object.keys(c).reduce(function (s, k) { return s + c[k]; }, 0) + '건 · 끝남 ' + (c.done || 0);
    var xs = groups[cur] || [], lim = UI.qAll ? 60 : 6, QS = QST;
    $('q-list').innerHTML = !S.live ? '<div class="muted" style="font-size:13px">대기열을 받는 중…</div>' : (cur === 'appr' && xs.length ? '<div class="hint">승인·거절은 Claude 채팅에서 <b>“' + esc(xs[0].id) + ' 승인”</b>처럼 말씀하시면 됩니다. 이 웹판은 보기 전용입니다.</div>' : '') +
      (cur === 'hold' && xs.length ? '<div class="hint">사용자가 멈춰 둔 요청입니다. 다시 말씀하실 때까지 묻지 않고, 평가에서 밀린 일로 세지 않습니다. 다시 하려면 Claude 채팅에서 <b>“' + esc(xs[0].id) + ' 승인”</b>처럼 말씀하세요.</div>' : '') +
      (cur === 'todo' && xs.length ? '<div class="hint">수리 에이전트(09:47·20:47)가 순서대로 처리합니다. 끝나면 ‘최근 끝남’으로 옮겨집니다.</div>' : '') +
      (xs.length ? xs.slice(0, lim).map(function (q) {
        var o = orderOf(q), st = q.st === 'done' ? 'ok' : q.st === 'failed' ? 'stop' : q.st === 'in_progress' ? 'live' : q.st === 'needs_approval' ? 'late' : 'na';
        return '<div class="qi" data-q="' + esc(q.id) + '" role="button" tabindex="0"><div class="qh">' + (o < 999 && cur === 'todo' ? '<span class="ord">' + o + '</span>' : '') + dot(st) + '<span class="qid">' + esc(q.id) + '</span>' +
          '<span class="tag ' + (q.risk === '높음' ? 'hi' : q.risk === '낮음' ? 'lo' : '') + '">위험 ' + esc(q.risk || '?') + '</span><span class="tag">' + esc(q.sys || '') + '</span><span class="muted">' + esc(QS[q.st] || q.st) + ' · ' + esc((q.upd || '').slice(5)) + '</span></div>' +
          '<div class="qt">' + esc(q.t) + '</div>' + (q.res && cur === 'end' ? '<div class="qr">결과: ' + esc(q.res) + '</div>' : '') + '</div>';
      }).join('') + (xs.length > lim ? '<button class="chip" data-qmore="1" style="margin-top:2px">' + (xs.length - lim) + '건 더 보기</button>' : (UI.qAll && xs.length > 6 ? '<button class="chip" data-qmore="0" style="margin-top:2px">줄이기</button>' : '')) : '<div class="empty">해당하는 요청이 없습니다.</div>');
    var R = (S.live && S.live.repair) || { open: [], log: [] };
    $('repair-box').innerHTML = '<h3 style="margin-top:12px">수리 요청 <small>감시·대기열이 연 것 ' + R.open.length + '건 · 최근 수리 기록</small></h3>' +
      (R.open.length ? '<div class="chipl" style="margin-bottom:6px">' + R.open.slice(0, 14).map(function (o) { return '<span class="mini" title="' + esc(o.t) + '">' + esc(String(o.key).replace('upgrade:', '').replace(/^evolve:[^|]*\|.*\/([^\/]+)$/, '조용한 고장 $1').replace(/^evolve:code$/, '코드 검사')) + '</span>'; }).join('') + (R.open.length > 14 ? '<span class="mini">외 ' + (R.open.length - 14) + '</span>' : '') + '</div>' : '<div class="muted" style="font-size:12.5px">열린 수리 요청 없음</div>') +
      (R.log || []).slice(0, 3).map(function (l) { return '<div class="rlog"><b>' + esc(l.at.slice(5)) + '</b> ' + esc(l.t) + (l.line ? '<br>' + esc(l.line) : '') + '</div>'; }).join('') + evolveBox();
  }

  // ───── 일정표
  function paintTimeline(events) {
    var now = Date.now(), ds = dayStart(now), sc = $('tl-sc'), W = sc.clientWidth || 900, narrow = W < 700;
    var ppm = narrow ? 1.05 : Math.max(0.62, (W - 6) / 1440), totalW = Math.round(1440 * ppm);
    var rows = [], lab = '<div class="hd">한국 시각</div>', inner = '<div class="tl-hd">';
    for (var h = 0; h <= 24; h += (narrow ? 1 : 2)) inner += '<span style="left:' + (h * 60 * ppm) + 'px' + (h === 0 ? ';transform:none' : h === 24 ? ';transform:translateX(-100%)' : '') + '">' + p2(h % 24) + (narrow ? '' : ':00') + '</span>';
    inner += '</div>';
    var y0 = 26, body = '';
    LANES.forEach(function (ln) {
      var es = events.filter(function (e) { return e.lane === ln[0]; }).sort(function (a, b) { return a.t - b.t; }), sub = [];
      es.forEach(function (e) { var x = (e.t - ds) / MIN * ppm, w = Math.max(5, (e.d || 1) * ppm); e.x = x; e.wd = Math.min(w, totalW - x);
        var r = 0; while (sub[r] != null && sub[r] > x - 1) r++; sub[r] = x + e.wd + 2; e.row = r; });
      var nrow = Math.max(1, Math.min(6, sub.length)), hh = 8 + nrow * 16;
      lab += '<div style="height:' + hh + 'px">' + esc(ln[1]) + '</div>';
      body += '<div class="tl-row" style="height:' + hh + 'px">';
      es.forEach(function (e, i) { if (e.row >= 6) e.row = 5; body += '<div class="ev ' + e.st + '" data-ev="' + ln[0] + ':' + i + '" style="left:' + e.x.toFixed(1) + 'px;top:' + (4 + e.row * 16) + 'px;width:' + e.wd.toFixed(1) + 'px" aria-label="' + esc(evName(e) + ' ' + hhmm(e.plan || e.t) + ' ' + stTxt(e.st)) + '"></div>'; });
      body += '</div>';
      rows.push([ln[0], es]);
    });
    var grid = '';
    for (var h2 = 0; h2 <= 24; h2++) grid += '<div class="tl-g' + (h2 % 6 === 0 ? ' mk' : '') + '" style="left:' + (h2 * 60 * ppm) + 'px;top:26px"></div>';
    var mk = '<div class="tl-mkt" style="left:' + (9 * 60 * ppm) + 'px;width:' + (390 * ppm) + 'px" title="정규장 09:00~15:30"></div>';
    var nx = (now - ds) / MIN * ppm;
    $('tl-lab').innerHTML = lab;
    $('tl-in').style.width = totalW + 'px';
    $('tl-in').innerHTML = inner + '<div style="position:relative">' + grid.replace(/top:26px/g, 'top:0') + mk + body + '</div><div class="tl-now" style="left:' + nx.toFixed(1) + 'px"><b>' + hhmm(now) + '</b></div>';
    S.tlRows = rows;
    if (!S.tlScrolled && narrow) { sc.scrollLeft = Math.max(0, nx - W * 0.35); S.tlScrolled = true; }
    var d = events.filter(function (e) { return e.k === 'wf'; }), ok = d.filter(function (e) { return e.st === 'ok'; }).length, bad = d.filter(function (e) { return e.st === 'stop'; }).length, miss = d.filter(function (e) { return e.st === 'miss'; }).length;
    $('tl-note').textContent = '예약 ' + events.filter(function (e) { return e.plan; }).length + '칸 · 끝남 ' + ok + ' · 실패 ' + bad + (miss ? ' · 기록 못 찾음 ' + miss : '') + ' · 실행 기록 ' + (S.cover ? mdhm(S.cover) + '부터' : '확인 중');
    // 곧 · 방금
    var up = events.filter(function (e) { return (e.st === 'wait' || e.st === 'due') && e.t > now - 20 * MIN && e.t < now + 2 * HOUR && !(e.w && isNoisy(e.w)); }).sort(function (a, b) { return a.t - b.t; });
    $('soon').innerHTML = up.slice(0, 12).map(function (e) { var r = rows.filter(function (x) { return x[0] === e.lane; })[0]; return '<div class="nl" data-ev="' + e.lane + ':' + r[1].indexOf(e) + '"><span class="tm">' + hhmm(e.t) + '</span><span class="nm">' + esc(evName(e)) + '</span><span class="ag">' + (e.st === 'due' ? '시작 대기' : until(e.t)) + '</span></div>'; }).join('') ||
      '<div class="muted" style="font-size:13px">2시간 안 예약 없음</div>';
    $('soon').insertAdjacentHTML('beforeend', '<div class="note">매시 도는 것(감시 37분 · 자료 수집 현황 7·37분 · 총괄 요약)은 목록에서 뺐습니다.</div>');
    var rec = Object.keys(S.runs).map(function (k) { return S.runs[k]; }).filter(function (r) { return r.c !== 'r' && r.c !== 'q' && r.c !== 'x' && r.c !== 'k' && !isDeploy(r.f) && r.st > now - 12 * HOUR; })
      .sort(function (a, b) { return (b.st + (b.sec || 0) * 1000) - (a.st + (a.sec || 0) * 1000); }).slice(0, 12);
    $('recent').innerHTML = rec.map(function (r) { var w = S.I.wf[r.f] || { name: r.f }; var st = r.c === 's' || r.c === 'n' ? 'ok' : 'stop'; var end = r.st + (r.sec || 0) * 1000;
      return '<div class="nl" data-wf="' + esc(r.f) + '"><span class="tm">' + hhmm(end) + '</span>' + dot(st) + '<span class="nm">' + esc(w.name) + (w.do ? ' — ' + esc(w.do) : '') + '</span><span class="ag">' + dur(r.sec) + '</span></div>'; }).join('') || '<div class="muted" style="font-size:13px">최근 실행 기록을 받는 중</div>';
  }

  // ───── 칸: 워크플로
  function wfRowState(w) { var ws = wfState(w.file); return { ws: ws, st: ws.st }; }
  function paintWf() {
    if (!S.cat) return;
    var q = UI.wfQ.trim().toLowerCase(), list = S.cat.wf.map(function (w) { return { w: w, r: wfRowState(w) }; });
    var F = {
      all: function () { return true; }, live: function (x) { return x.r.st === 'live'; }, stop: function (x) { return x.r.st === 'stop'; },
      cron: function (x) { return x.w.crons.length > 0; }, evt: function (x) { return !x.w.crons.length && (x.w.push || x.w.after.length); },
      man: function (x) { return !x.w.crons.length && !x.w.after.length && x.w.kind === 'test'; }
    };
    var names = { all: '전체', live: '도는 중', stop: '문제', cron: '예약 있음', evt: '앞 작업 뒤·push', man: '손으로·시험' };
    $('wf-chips').innerHTML = Object.keys(F).map(function (k) { return '<button class="chip" data-wff="' + k + '" aria-pressed="' + (UI.wfF === k) + '">' + names[k] + ' ' + list.filter(F[k]).length + '</button>'; }).join('');
    $('tc-wf').textContent = ' ' + S.cat.wf.length;
    var xs = list.filter(F[UI.wfF]).filter(function (x) { return (!UI.wfSys || x.w.sys === UI.wfSys) && (!q || (x.w.name + ' ' + x.w.file + ' ' + x.w.do + ' ' + x.w.sysT + ' ' + (S.cat.kinds[x.w.kind] || '')).toLowerCase().indexOf(q) >= 0); });
    var groups = {}, order = [];
    S.cat.systems.forEach(function (s) { order.push(s.id); }); order.push('');
    xs.forEach(function (x) { (groups[x.w.sys] = groups[x.w.sys] || []).push(x); });
    var now = Date.now(), html = '';
    order.forEach(function (sid) {
      var g = groups[sid]; if (!g || !g.length) return;
      var label = sid ? (S.cat.systems.filter(function (s) { return s.id === sid; })[0] || {}).t : '분류 안 됨';
      g.sort(function (a, b) { return (RANK[b.r.st] - RANK[a.r.st]) || a.w.name.localeCompare(b.w.name); });
      var hot = g.some(function (x) { return x.r.st === 'live' || x.r.st === 'stop'; }), key = sid || '_', open = UI.grpOpen[key] != null ? UI.grpOpen[key] : (!NARROW() || hot || !!q || UI.wfF !== 'all' || !!UI.wfSys);
      var cl = g.filter(function (x) { return x.r.st === 'live'; }).length, cs = g.filter(function (x) { return x.r.st === 'stop'; }).length;
      html += '<details class="grp" data-grp="' + esc(key) + '"' + (open ? ' open' : '') + '><summary class="gh">' + esc(label) + '<small>' + g.length + '개' + (cl ? ' · 도는 중 ' + cl : '') + (cs ? ' · 문제 ' + cs : '') + '</small></summary>';
      g.forEach(function (x) {
        var w = x.w, ws = x.r.ws, nx = nextSlot(w.crons, 0, now), st7 = w.st7 || {};
        var trig = w.crons.length ? '' : w.after.length ? '앞 작업 뒤: ' + w.after.slice(0, 3).join(', ') + (w.after.length > 3 ? ' 외' : '') : w.push ? 'push 때' + (w.paths.length ? '(' + w.paths.slice(0, 2).join(', ') + ')' : '') : '손으로만';
        var badges = w.tools.map(function (t) { var b = TOOLB[t]; return b ? '<span class="bd ' + b[0] + '">' + b[1] + '</span>' : ''; }).join('') + (w.wake ? '<span class="bd wake">깨우기 대상</span>' : '') + (w.clock ? '<span class="bd wake">정시 시계</span>' : '') + (w.state && w.state !== 'active' ? '<span class="bd">꺼짐(GitHub)</span>' : '') + (w.nowatch ? '<span class="bd" title="' + esc(w.nowatch) + '">감시 안 함</span>' : '') + (!w.described ? '<span class="bd">설명 없음(머리글)</span>' : '');
        var lastT = ws.run ? '<b class="c-live">도는 중</b> · ' + hhmm(ws.run.st) + '부터' + (ws.run.at > 1 ? ' · ' + ws.run.at + '번째 시도' : '') : ws.real ? '<b class="c-' + (ws.st === 'stop' ? 'stop' : 'ok') + '">' + (ws.real.c === 's' || ws.real.c === 'n' ? '정상' : '실패') + '</b> · ' + agoEl(ws.real.st + (ws.real.sec || 0) * 1000) + (ws.real.sec != null ? ' · ' + dur(ws.real.sec) : '') : '<span class="muted">' + (st7.last ? '마지막 ' + esc(st7.last) : '최근 실행 없음') + '</span>';
        html += '<div class="wfr s-' + x.r.st + '" data-wf="' + esc(w.file) + '" role="button" tabindex="0">' + dot(x.r.st) +
          '<div class="w1"><b>' + esc(w.name) + '</b><span class="fn">' + esc(w.file) + '</span><div class="d">' + esc(w.do) + '</div><div class="badges"><span class="bd">' + esc(S.cat.kinds[w.kind] || w.kind) + '</span>' + badges + '</div></div>' +
          '<div class="w2"><div class="lb">예약(한국 시각)</div>' + (w.sched.length ? w.sched.map(esc).join('<br>') : esc(trig)) + (nx ? '<div class="muted">다음 ' + mdhm(nx) + ' · ' + until(nx) + '</div>' : '') + '</div>' +
          '<div class="w3"><div class="lb">지금 · 마지막 실행</div>' + lastT + (ws.d1.n ? '<div class="muted">24시간 ' + ws.d1.ok + ' 정상' + (ws.d1.fail ? ' · ' + ws.d1.fail + ' 실패' : '') + (ws.d1.cx ? ' · ' + ws.d1.cx + ' 취소' : '') + '</div>' : '') + '</div>' +
          '<div class="w4"><div class="lb">7일</div>' + (st7.rate != null ? st7.rate + '%' : '–') + '<br>' + (st7.dur != null ? '보통 ' + dur(st7.dur * 60) : '') + '</div></div>';
      });
      html += '</details>';
    });
    $('wf-list').innerHTML = html || '<div class="empty">조건에 맞는 워크플로가 없습니다.</div>';
  }

  // ───── 칸: 에이전트
  function actOf(id) { var re = ACT[id]; if (!re) return []; return (S.commits || []).filter(function (c) { return re.test(c[2] || ''); }).slice(0, 4); }
  function paintAgents() {
    $('tc-ag').textContent = ' ' + S.cat.agents.length;
    $('ag-list').innerHTML = S.cat.agents.map(function (a) {
      var s = agentState(a.id), tasks = tasksOf(a.id).filter(function (t) { return t.on; });
      var acts = actOf(a.id);
      return '<div class="card ac" data-ag="' + a.id + '" role="button" tabindex="0" style="cursor:pointer"><div class="ah"><b>' + dot(s.estOnly ? 'na' : s.st) + ' ' + esc(a.t) + '</b><span class="by">' + esc(a.by) + (a.model ? ' · ' + esc(a.model) : '') + '</span></div>' +
        '<div class="do">' + esc(a.do) + '</div><div class="kv"><span>일정</span><b>' + esc(a.sched || '–') + '</b><span>지금</span><b>' + esc(s.txt || '실행 기록 없음') + '</b>' + (s.note ? '<span>메모</span><b>' + esc(s.note) + '</b>' : '') +
        '<span>다음</span><b>' + (s.next ? mdhm(s.next) + ' (' + until(s.next) + ')' : '–') + '</b>' + (tasks.length ? '<span>예약 작업</span><b>' + tasks.length + '개</b>' : '') + (a.doc ? '<span>지시 문서</span><b><a href="' + blob(a.doc) + '" target="_blank" rel="noopener">' + esc(a.doc) + '</a></b>' : '') + '</div>' +
        (acts.length ? '<div class="act">' + acts.map(function (c) { return '<div><span class="tm">' + mdhm(typeof c[1] === 'number' ? c[1] : parseKst(c[1])) + '</span><span>' + esc(c[2]) + '</span></div>'; }).join('') + '</div>' : '') + '</div>';
    }).join('');
  }

  // ───── 칸: Claude 예약 작업
  function paintClaude() {
    var T = S.cat.claude.tasks, F = { on: function (t) { return t.on && !t.once; }, once: function (t) { return t.on && t.once; }, off: function (t) { return !t.on; }, all: function () { return true; } };
    var names = { on: '켜진 반복', once: '한 번짜리 대기', off: '꺼짐·끝남', all: '전체' };
    $('tc-ct').textContent = ' ' + T.filter(F.on).length;
    $('ct-chips').innerHTML = Object.keys(F).map(function (k) { return '<button class="chip" data-ctf="' + k + '" aria-pressed="' + (UI.ctF === k) + '">' + names[k] + ' ' + T.filter(F[k]).length + '</button>'; }).join('');
    var xs = T.filter(F[UI.ctF]).map(function (t) { return { t: t, n: taskNext(t) }; }).sort(function (a, b) { return (a.n || 9e15) - (b.n || 9e15); });
    var agT = function (id) { return id && S.I.ag[id] ? S.I.ag[id].t : '단독 확인'; };
    $('ct-list').innerHTML = xs.length ? '<div class="tw"><table><thead><tr><th>이름</th><th>시각(한국)</th><th>다음</th><th>마지막 결과</th><th class="num">걸린 시간</th><th>맡은 쪽</th></tr></thead><tbody>' + xs.map(function (x) {
      var t = x.t, est = taskEst(t), st = est ? 'live' : t.st === 'ok' ? 'ok' : t.st === 'fail' ? 'stop' : 'na';
      return '<tr><td>' + dot(est ? 'live' : st) + ' <b>' + esc(t.name) + '</b><div class="note">' + esc(t.model) + (t.fb ? ' · Fable 한도 때 대신 도는 것' : '') + '</div></td><td>' + (t.sched.length ? t.sched.map(esc).join('<br>') : '<span class="muted">' + esc(t.next || '한 번') + '</span>') + '</td>' +
        '<td>' + (x.n ? mdhm(x.n) + '<div class="note">' + until(x.n) + '</div>' : '–') + '</td><td>' + (est ? '<span class="c-live">' + hhmm(est) + ' 예약 — 도는 중일 수 있음</span><br>' : '') + esc(t.stT || '–') + (t.fired ? '<div class="note">' + esc(t.fired.slice(5)) + (t.fin ? ' → ' + esc(t.fin.slice(11)) : '') + '</div>' : '') + (t.why ? '<div class="note c-stop">' + esc(t.why) + '</div>' : '') + '</td>' +
        '<td class="num">' + (t.min != null ? dur(t.min * 60) : '–') + '</td><td>' + esc(agT(t.agent)) + '</td></tr>';
    }).join('') + '</tbody></table></div>' : '<div class="empty">해당하는 예약 작업이 없습니다.</div>';
    $('ct-note').innerHTML = '마지막 결과는 업그레이드 에이전트가 매일 08:30 점검 때 확인한 값입니다(확인 ' + esc(S.cat.claude.at || '확인 불가') + '). 그 뒤 실행은 다음 점검에 반영되고, 수리·업그레이드·연구소·예측 검증단·모의투자는 진행 표시로 바로 보입니다. 예약 작업 본문은 공개 웹판에 싣지 않습니다.';
  }

  // ───── 칸: 도구
  function paintTools() {
    $('tc-to').textContent = ' ' + S.cat.tools.length;
    $('to-list').innerHTML = S.cat.tools.map(function (t) {
      var s = toolState(t.id), info = !t.st && !(t.wf || []).length && s.st === 'na';
      return '<div class="card ac" data-tool="' + t.id + '" role="button" tabindex="0" style="cursor:pointer"><div class="ah"><b>' + dot(info ? 'na' : s.st) + ' ' + esc(t.t) + '</b><span class="by">' + esc(info ? '정보만' : stTxt(s.st)) + '</span></div><div class="note" style="margin-top:2px">' + esc(t.where || '') + '</div>' +
        '<div class="do">' + esc(t.do) + '</div><div class="kv">' + (t.sched ? '<span>일정</span><b>' + esc(t.sched) + '</b>' : '') + s.lines.slice(0, 7).map(function (l) { return '<span>' + esc(l[0]) + '</span><b>' + esc(l[1]) + '</b>'; }).join('') + (s.sum ? '<span>요약</span><b>' + esc(s.sum) + '</b>' : '') + '</div>' +
        ((t.wf || []).length ? '<div class="chipl" style="margin-top:6px">' + t.wf.map(function (n) { var f = fileOf(n), ws = wfState(f); return '<span class="mini ' + (ws.st === 'live' ? 'live' : ws.st === 'stop' ? 'stop' : '') + '" data-wf="' + esc(f) + '">' + esc(n) + '</span>'; }).join('') + '</div>' : '') + '</div>';
    }).join('');
    var C = S.commits || (S.live && S.live.commits) || [];
    $('commits').innerHTML = C.length ? C.slice(0, 30).map(function (c) { var t = typeof c[1] === 'number' ? c[1] : parseKst(c[1]), who = Object.keys(ACT).filter(function (k) { return ACT[k].test(c[2] || ''); })[0];
      return '<div class="nl" style="padding:3px 0;border-bottom:1px solid var(--grid)"><span class="tm">' + mdhm(t) + '</span><span class="nm" style="white-space:normal">' + esc(c[2]) + '</span><span class="ag">' + esc(who ? (S.I.ag[who] || {}).t || who : (c[3] || '')) + '</span></div>'; }).join('') : '<div class="muted">커밋 기록을 받는 중</div>';
  }

  // ───── 자세히(오른쪽 판)
  function openDr(html) { $('dr-body').innerHTML = html; $('dr').hidden = false; document.body.style.overflow = 'hidden'; var x = document.querySelector('.dr-x'); if (x) x.focus(); }
  function closeDr() { $('dr').hidden = true; document.body.style.overflow = ''; }
  function runsTable(file, n) {
    var rs = (S.byFile[file] || []).slice(0, n || 12);
    if (!rs.length) return '<div class="muted" style="font-size:13px">최근 26시간 안 실행 기록 없음</div>';
    var EVT = { S: 'GitHub 예약', D: '손·깨우기', P: 'push', R: '앞 작업 뒤', Y: '자동' };
    return '<div class="rl">' + rs.map(function (r) { var st = r.c === 'r' || r.c === 'q' ? 'live' : r.c === 's' || r.c === 'n' ? 'ok' : isFail(r.c) ? 'stop' : 'na';
      return '<span class="tm">' + mdhm(r.st) + '</span><span>' + dot(st) + ' ' + ({ r: '도는 중', q: '대기', s: '정상', n: '정상', f: '실패', t: '시간 초과', u: '시작 실패', x: '취소', k: '건너뜀', a: '확인 필요' }[r.c] || r.c) + ' · ' + (r.wk ? '깨우기' : EVT[r.ev] || '') + (r.at > 1 ? ' · ' + r.at + '번째' : '') + (r.sec != null ? ' · ' + dur(r.sec) : '') + '</span><a href="' + runUrl(r.id) + '" target="_blank" rel="noopener">기록</a>'; }).join('') + '</div>';
  }
  function drWf(file) {
    var w = S.I.wf[file]; if (!w) return;
    var ws = wfState(file), now = Date.now(), ds = dayStart(now), sl = slotsOn(w.crons, 0, ds).filter(function (t) { return t > now; }), st7 = w.st7 || {};
    openDr('<h3>' + dot(ws.st) + ' ' + esc(w.name) + '</h3><div class="muted" style="font-size:13px">' + esc(w.sysT) + ' · ' + esc(S.cat.kinds[w.kind] || w.kind) + ' · ' + esc(w.file) + '</div>' +
      '<div class="sec2"><b>하는 일</b><div class="txt">' + esc(w.do) + '</div></div>' +
      '<div class="sec2"><b>예약(한국 시각)</b><div class="txt">' + (w.sched.length ? w.sched.map(esc).join('<br>') : '예약 없음') + '</div>' + (sl.length ? '<div class="note">오늘 남은 시각: ' + sl.slice(0, 16).map(hhmm).join(' · ') + (sl.length > 16 ? ' 외' : '') + '</div>' : '') +
      (w.crons.length ? '<div class="note">GitHub 예약 식(UTC): ' + w.crons.map(esc).join(' · ') + '</div>' : '') + (w.wake ? '<div class="note">깨우기 장치가 같은 시각에 직접 부릅니다(GitHub 예약은 예비).</div>' : '') + (w.clock ? '<div class="note">정시 시계(Cloudflare)가 정해진 분에 부르고 결과를 확인합니다.</div>' : '') + '</div>' +
      '<div class="sec2"><b>실행 계기</b><div class="txt">' + [w.push ? 'push' + (w.paths.length ? ' — ' + w.paths.map(esc).join(', ') : '') : '', w.after.length ? '앞 작업 끝난 뒤 — ' + w.after.map(esc).join(', ') : '', w.dispatch ? '손으로·깨우기(workflow_dispatch)' : ''].filter(Boolean).join('<br>') + (w.conc ? '<div class="note">같은 줄(겹치지 않게): ' + esc(w.conc) + '</div>' : '') + '</div></div>' +
      '<div class="sec2"><b>지금 · 최근 실행</b>' + runsTable(file, 14) + '</div>' +
      '<div class="sec2"><b>7일 성적</b><div class="kv"><span>실행</span><b>' + (st7.runs != null ? st7.runs + '번 · 성공률 ' + (st7.rate != null ? st7.rate + '%' : '–') : '–') + '</b><span>걸린 시간</span><b>' + (st7.dur != null ? '보통 ' + dur(st7.dur * 60) + (st7.p90 != null ? ' · 길 때 ' + dur(st7.p90 * 60) : '') : '–') + '</b>' +
      (st7.cov != null ? '<span>예약 지킴</span><b>' + st7.cov + '%' + (st7.delay != null ? ' · 지연 중앙값 ' + st7.delay + '분' : '') + '</b>' : '') + (st7.flags && st7.flags.length ? '<span>표시</span><b>' + st7.flags.map(esc).join(' · ') + '</b>' : '') + '</div><div class="note">운영 점검 숫자 ' + esc((S.cat.audit || {}).at || '') + ' 기준</div></div>' +
      '<div class="sec2"><b>쓰는 도구</b><div class="txt">' + (w.tools.length ? w.tools.map(function (t) { return (TOOLB[t] || ['', t])[1]; }).join(' · ') : '저장소 자료만') + (w.nowatch ? '<div class="note">감시 안 함: ' + esc(w.nowatch) + '</div>' : '') + '</div></div>' +
      '<div class="sec2"><b>파일 머리글</b><div class="txt" style="color:var(--t2);font-size:12.5px">' + esc(w.header || '없음') + '</div></div>' +
      '<div class="sec2 links"><a href="' + wfUrl(file) + '" target="_blank" rel="noopener">GitHub 실행 목록</a>' + (file !== 'pages-build-deployment' ? '<a href="' + blob('.github/workflows/' + file) + '" target="_blank" rel="noopener">워크플로 파일</a>' : '') + '</div>');
  }
  function drAgent(id) {
    var a = S.I.ag[id]; if (!a) return;
    var s = agentState(id), tasks = tasksOf(id), mk = liveOf(id), acts = actOf(id);
    openDr('<h3>' + dot(s.estOnly ? 'est' : s.st) + ' ' + esc(a.t) + '</h3><div class="muted" style="font-size:13px">' + esc(a.by) + (a.model ? ' · ' + esc(a.model) : '') + '</div>' +
      '<div class="sec2"><b>하는 일</b><div class="txt">' + esc(a.do) + '</div></div>' +
      '<div class="sec2"><b>지금</b><div class="txt">' + esc(s.txt || '실행 기록 없음') + (s.note ? '<br><span class="muted">' + esc(s.note) + '</span>' : '') + '</div>' +
      (mk ? '<div class="note">진행 표시(' + esc(a.live || '') + '): ' + esc([mk.state, mk.started, mk.ended].filter(Boolean).join(' · ')) + '</div>' : (a.live ? '<div class="note">진행 표시 파일(' + esc(a.live) + ')이 아직 없습니다 — 다음 실행부터 시작·끝을 남깁니다.</div>' : '')) + '</div>' +
      '<div class="sec2"><b>일정</b><div class="txt">' + esc(a.sched || '–') + (s.next ? '<br>다음 ' + mdhm(s.next) + ' (' + until(s.next) + ')' : '') + '</div></div>' +
      (tasks.length ? '<div class="sec2"><b>Claude 예약 작업</b><div class="rl">' + tasks.map(function (t) { var n = taskNext(t); return '<span class="tm">' + (t.sched.join(' / ') || '한 번') + '</span><span>' + dot(t.on ? (t.st === 'fail' ? 'stop' : t.st === 'ok' ? 'ok' : 'na') : 'na') + ' ' + esc(t.name) + (t.on ? '' : ' (꺼짐)') + '</span><span class="tm">' + (n ? mdhm(n) : '') + '</span>'; }).join('') + '</div></div>' : '') +
      ((a.wf || []).length ? '<div class="sec2"><b>GitHub 쪽</b><div class="chipl">' + a.wf.map(function (n) { var f = fileOf(n), ws = wfState(f); return '<span class="mini ' + (ws.st === 'live' ? 'live' : ws.st === 'stop' ? 'stop' : '') + '" data-wf="' + esc(f) + '">' + esc(n) + ' · ' + stTxt(ws.st) + '</span>'; }).join('') + '</div></div>' : '') +
      (acts.length ? '<div class="sec2"><b>최근 활동(커밋)</b><div class="act">' + acts.map(function (c) { return '<div><span class="tm">' + mdhm(typeof c[1] === 'number' ? c[1] : parseKst(c[1])) + '</span><span>' + esc(c[2]) + '</span></div>'; }).join('') + '</div></div>' : '') +
      '<div class="sec2 links">' + (a.doc ? '<a href="' + blob(a.doc) + '" target="_blank" rel="noopener">지시 문서</a>' : '') + (a.out || []).filter(function (p) { return p.indexOf('/') > 0; }).map(function (p) { return '<a href="' + blob(p) + '" target="_blank" rel="noopener">' + esc(p.split('/').pop()) + '</a>'; }).join('') + (a.link ? '<a href="' + PAGES + a.link + '" target="_blank" rel="noopener">웹판</a>' : '') + '</div>');
  }
  function drTool(id) {
    var t = S.I.tool[id]; if (!t) return;
    var s = toolState(id);
    openDr('<h3>' + dot(s.st) + ' ' + esc(t.t) + '</h3><div class="muted" style="font-size:13px">' + esc(t.where || '') + '</div><div class="sec2"><b>하는 일</b><div class="txt">' + esc(t.do) + '</div></div>' +
      (t.sched ? '<div class="sec2"><b>일정</b><div class="txt">' + esc(t.sched) + '</div></div>' : '') +
      '<div class="sec2"><b>지금</b><div class="kv">' + s.lines.map(function (l) { return '<span>' + esc(l[0]) + '</span><b>' + esc(l[1]) + '</b>'; }).join('') + (s.sum ? '<span>요약</span><b>' + esc(s.sum) + '</b>' : '') + '</div></div>' +
      (t.info && t.info.crons ? '<div class="sec2"><b>깨우는 시각(UTC 식)</b><div class="note">' + t.info.crons.map(esc).join('<br>') + '</div></div>' : '') +
      ((t.wf || []).length ? '<div class="sec2"><b>관련 워크플로</b><div class="chipl">' + t.wf.map(function (n) { var f = fileOf(n), ws = wfState(f); return '<span class="mini ' + (ws.st === 'live' ? 'live' : ws.st === 'stop' ? 'stop' : '') + '" data-wf="' + esc(f) + '">' + esc(n) + ' · ' + stTxt(ws.st) + '</span>'; }).join('') + '</div></div>' : ''));
  }
  function drNode(id) {
    var F = S.cat.flow, n = F.nodes.concat(F.loop || []).filter(function (x) { return x.id === id; })[0]; if (!n) return;
    var ns = nodeState(n), into = (F.edges || []).filter(function (e) { return e[1] === id; }).map(function (e) { return e[0]; }), outs = (F.edges || []).filter(function (e) { return e[0] === id; }).map(function (e) { return e[1]; });
    var nm = function (x) { var o = F.nodes.filter(function (y) { return y.id === x; })[0]; return o ? o.t : x; };
    var html = '<h3>' + dot(ns.st) + ' ' + esc(n.t) + '</h3><div class="muted" style="font-size:13px">' + esc(n.sub || '') + '</div>';
    if (into.length || outs.length) html += '<div class="sec2"><b>흐름</b><div class="txt">' + (into.length ? '받는 곳: ' + into.map(nm).map(esc).join(', ') + '<br>' : '') + (outs.length ? '보내는 곳: ' + outs.map(nm).map(esc).join(', ') : '') + '</div></div>';
    ns.parts.forEach(function (p) {
      if (p.k === 'wf') { var w = S.I.wfn[p.name]; html += '<div class="sec2"><b>워크플로 ' + esc(p.name) + '</b><div class="txt" style="font-size:13px">' + dot(p.ws.st) + ' ' + stTxt(p.ws.st) + (p.ws.real ? ' · 마지막 ' + mdhm(p.ws.real.st) : '') + (w ? ' — ' + esc(w.do) : '') + ' <a href="#" data-wf="' + esc(p.f) + '">자세히</a></div></div>'; }
      if (p.k === 'g') { html += '<div class="sec2"><b>자료 ' + esc(p.g) + ' — ' + p.gs.n + '개</b>' + (p.gs.items.length ? '<div class="rl">' + p.gs.items.sort(function (a, b) { return (RANK[b.j.s] || 0) - (RANK[a.j.s] || 0); }).slice(0, 14).map(function (x) { return '<span>' + dot(x.j.s) + '</span><span>' + esc(x.d.n) + '</span><span class="tm">' + esc(x.j.t || '') + '</span>'; }).join('') + '</div>' : '<div class="muted" style="font-size:13px">자료 수집 현황을 받는 중</div>') + '<div class="note"><a href="' + PAGES + 'datahub/" target="_blank" rel="noopener">자료 수집 현황판에서 보기</a></div></div>'; }
      if (p.k === 'h') { html += '<div class="sec2"><b>이 길로 받는 자료 — ' + p.gs.n + '개</b><div class="rl">' + p.gs.items.sort(function (a, b) { return (RANK[b.j.s] || 0) - (RANK[a.j.s] || 0); }).slice(0, 12).map(function (x) { return '<span>' + dot(x.j.s) + '</span><span>' + esc(x.d.n) + '</span><span class="tm">' + esc(x.j.t || '') + '</span>'; }).join('') + '</div></div>'; }
      if (p.k === 'info') { html += '<div class="sec2"><div class="txt" style="font-size:13px">' + esc(p.t) + '</div></div>'; }
      if (p.k === 'tool') { var t = S.I.tool[p.id] || {}; html += '<div class="sec2"><b>도구 ' + esc(t.t || p.id) + '</b><div class="kv">' + p.ts.lines.slice(0, 6).map(function (l) { return '<span>' + esc(l[0]) + '</span><b>' + esc(l[1]) + '</b>'; }).join('') + '</div><div class="note"><a href="#" data-tool="' + p.id + '">자세히</a></div></div>'; }
      if (p.k === 'agent') { var a = S.I.ag[p.id] || {}; html += '<div class="sec2"><b>에이전트 ' + esc(a.t || p.id) + '</b><div class="txt" style="font-size:13px">' + dot(p.as.estOnly ? 'est' : p.as.st) + ' ' + esc(p.as.txt || '실행 기록 없음') + ' <a href="#" data-ag="' + p.id + '">자세히</a></div></div>'; }
    });
    if (n.queue) { var q = qCounts(); html += '<div class="sec2"><b>대기열</b><div class="txt">승인 대기 ' + q.appr + ' · 처리 대기 ' + q.todo + ' · 진행 중 ' + q.prog + ' · 수리 요청 ' + q.open + '<br><span class="muted">승인은 채팅에서 “U-… 승인”이라고 말씀하시면 됩니다.</span></div></div>'; }
    if (n.link) html += '<div class="sec2 links"><a href="' + PAGES + n.link + '" target="_blank" rel="noopener">웹판 열기</a></div>';
    openDr(html);
  }
  // 대기열 상태를 우리말로 — 목록과 서랍이 같이 씀
  var QST = { open: '자동 진행 대기', needs_approval: '승인 필요', approved: '승인됨 · 처리 대기', in_progress: '진행 중', done: '완료', failed: '실패', rejected: '거절됨', withdrawn: '거둠', on_hold: '보류' };
  function drQueue(qid) {
    var q = ((S.live && S.live.queue && S.live.queue.items) || []).filter(function (x) { return x.id === qid; })[0]; if (!q) return;
    openDr('<h3><span class="qid" style="font-size:16px">' + esc(q.id) + '</span></h3><div class="muted" style="font-size:13px">' + esc(q.sys || '') + ' · ' + esc(q.kind || '') + ' · 위험 ' + esc(q.risk || '') + ' · ' + esc(QST[q.st] || q.st) + '</div>' +
      '<div class="sec2"><b>제목</b><div class="txt">' + esc(q.t) + '</div></div>' + (q.do ? '<div class="sec2"><b>할 일(앞부분)</b><div class="txt" style="font-size:13px">' + esc(q.do) + '</div></div>' : '') + (q.res ? '<div class="sec2"><b>결과</b><div class="txt" style="font-size:13px">' + esc(q.res) + '</div></div>' : '') +
      '<div class="sec2"><b>기록</b><div class="kv"><span>올린 때</span><b>' + esc(q.created || '') + '</b><span>갱신</span><b>' + esc(q.upd || '') + '</b><span>올린 곳</span><b>' + esc(q.by || '') + '</b>' + (q.dby ? '<span>끝낸 곳</span><b>' + esc(q.dby) + '</b>' : '') + '</div></div>' +
      (q.st === 'needs_approval' ? '<div class="hint">승인하려면 Claude 채팅에서 <b>“' + esc(q.id) + ' 승인”</b>, 거절은 <b>“' + esc(q.id) + ' 거절”</b>이라고 말씀하세요.</div>' : q.st === 'on_hold' ? '<div class="hint">사용자가 멈춰 둔 요청(보류)입니다. 다시 하려면 Claude 채팅에서 <b>“' + esc(q.id) + ' 승인”</b>이라고 말씀하세요.</div>' : '') +
      '<div class="sec2 links"><a href="' + blob('ops/upgrade_queue.json') + '" target="_blank" rel="noopener">대기열 파일</a><a href="#" data-tab-go="rp">점검 보고의 전체 대기열</a></div>');
  }
  function drEvent(key) {
    var p = key.split(':'), row = (S.tlRows || []).filter(function (r) { return r[0] === p[0]; })[0], e = row && row[1][+p[1]]; if (!e) return;
    if (e.k === 'wf') return drWf(e.w.file);
    var t = e.task, a = t.agent ? S.I.ag[t.agent] : null;
    openDr('<h3>' + dot(e.st) + ' ' + esc(t.name) + '</h3><div class="muted" style="font-size:13px">Claude 예약 작업 · ' + esc(t.model) + '</div><div class="sec2"><b>이 칸</b><div class="txt">예약 ' + hhmm(e.plan) + ' · ' + stTxt(e.st) + (e.st === 'na' ? ' — 결과는 업그레이드 에이전트의 다음 점검(매일 08:30)에 확인됩니다' : '') + '</div></div>' +
      '<div class="sec2"><b>일정</b><div class="txt">' + (t.sched.join('<br>') || '한 번') + '</div></div><div class="sec2"><b>마지막 확인된 결과</b><div class="txt">' + esc(t.stT || '–') + (t.fired ? ' · ' + esc(t.fired) + (t.fin ? ' → ' + esc(t.fin.slice(11)) : '') : '') + (t.min != null ? ' · ' + dur(t.min * 60) : '') + '</div></div>' +
      (a ? '<div class="sec2 links"><a href="#" data-ag="' + a.id + '">' + esc(a.t) + ' 자세히</a></div>' : ''));
  }
  function drList(kind) {
    var now = Date.now();
    if (kind === 'problems') { var P = findProblems(); openDr('<h3>문제 ' + P.filter(function (p) { return p.sev === 'stop'; }).length + ' · 늦음 ' + P.filter(function (p) { return p.sev === 'late'; }).length + '</h3>' + (P.length ? '<div class="rl">' + P.map(function (p) {
      return '<span>' + dot(p.sev) + '</span><span>' + esc(p.t) + (p.why ? '<br><span class="muted">' + esc(p.why) + '</span>' : '') + '</span><span class="tm">' + (p.k === 'wf' ? '<a href="#" data-wf="' + esc(p.f) + '">자세히</a>' : p.k === 'tool' ? '<a href="#" data-tool="' + p.id + '">자세히</a>' : p.k === 'ag' ? '<a href="#" data-ag="' + p.id + '">자세히</a>' : p.at ? mdhm(p.at) : '') + '</span>'; }).join('') + '</div>' : '<div class="empty">지금 보이는 문제가 없습니다.</div>') + '<div class="note">문제 = 마지막 실행 실패(26시간 안)·자료 멈춤·Claude 예약 실패·에이전트 실패·중계 끊김. 늦음 = 자료가 기한보다 늦음. 고칠 일은 감시·업그레이드 에이전트가 대기열로 넘깁니다.</div>'); }
    if (kind === 'running') { var rs = []; Object.keys(S.byFile).forEach(function (f) { var ws = wfState(f); if (ws.run) rs.push([f, ws.run]); }); rs.sort(function (a, b) { return a[1].st - b[1].st; });
      var ag = S.cat.agents.filter(function (a) { var s = agentState(a.id); return s.st === 'live'; });
      openDr('<h3>지금 도는 일</h3>' + (ag.length ? '<div class="sec2"><b>에이전트</b><div class="rl">' + ag.map(function (a) { var s = agentState(a.id); return '<span>' + dot(s.estOnly ? 'est' : 'live') + '</span><span>' + esc(a.t) + '<br><span class="muted">' + esc(s.txt) + '</span></span><span class="tm"><a href="#" data-ag="' + a.id + '">자세히</a></span>'; }).join('') + '</div></div>' : '') +
        '<div class="sec2"><b>워크플로 ' + rs.length + '개</b>' + (rs.length ? '<div class="rl">' + rs.map(function (x) { var w = S.I.wf[x[0]] || { name: x[0] }; return '<span class="tm">' + hhmm(x[1].st) + '</span><span>' + esc(w.name) + (w.do ? '<br><span class="muted">' + esc(w.do) + '</span>' : '') + '</span><span class="tm"><a href="' + runUrl(x[1].id) + '" target="_blank" rel="noopener">기록</a></span>'; }).join('') + '</div>' : '<div class="muted">없음</div>') + '</div>'); }
    if (kind === 'soon') { var ev = buildEvents().filter(function (e) { return e.st === 'wait' && e.t > now; }).sort(function (a, b) { return a.t - b.t; });
      openDr('<h3>오늘 남은 예약 ' + ev.length + '칸</h3><div class="rl">' + ev.slice(0, 80).map(function (e) { return '<span class="tm">' + hhmm(e.t) + '</span><span>' + esc(evName(e)) + '</span><span class="tm">' + until(e.t) + '</span>'; }).join('') + '</div>'); }
    if (kind === 'queue') { var el = $('h-q'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  }

  // ───── 전체 그리기
  var lastPaint = 0;
  function paint() {
    if (!S.cat) return;
    reindex();
    S.judged = judgeAll();
    var ev = buildEvents(), P = findProblems();
    paintConn(); paintNow(ev, P); paintFlow(); paintAgentsNow(); paintQueue(); paintTimeline(ev);
    if (UI.tab === 'wf') paintWf(); if (UI.tab === 'ag') paintAgents(); if (UI.tab === 'ct') paintClaude(); if (UI.tab === 'to') paintTools();
    $('tc-ag').textContent = ' ' + S.cat.agents.length; $('tc-ct').textContent = ' ' + S.cat.claude.tasks.filter(function (t) { return t.on && !t.once; }).length; $('tc-to').textContent = ' ' + S.cat.tools.length; $('tc-wf').textContent = ' ' + S.cat.wf.length;
    paintFoot();
    lastPaint = Date.now();
  }
  function paintFoot() {
    var L = S.live || {}, D = S.dh || {};
    $('foot').innerHTML = '총괄 웹판 · 목록 ' + esc(S.cat.gen) + ' · 실시간 요약 ' + esc(L.gen || '확인 중') + ' · 실행 기록 ' + (S.r26 ? esc(S.r26.gen) + ' (26시간) + 창구' : '창구만') + ' · 자료 수집 현황 ' + esc(D.gen || '확인 중') + ' · 업그레이드 점검 ' + esc((L.upgrade && L.upgrade.at) || '–') +
      '<br>자료 길: ' + (S.mode === 'worker' ? '총괄 실시간 창구(Cloudflare, 15초)' : S.mode === 'direct' ? 'GitHub 직접(창구가 안 될 때 — 조회 한도에 맞춰 간격 조절)' : S.mode === 'saved' ? '저장된 값' : '확인 중') +
      ' · <a href="' + GH + '/tree/main/ops/hub" target="_blank" rel="noopener">어떻게 도는가(ops/hub)</a> · 투자 권유 아님';
  }

  // ───── 받기 순서
  function setLive(j) { if (!j || !j.gen_ts) return; if (S.live && S.live.gen_ts > j.gen_ts) return; S.live = j; if (j.commits && !S.commits) S.commits = j.commits; if (S.cat && j.cv && j.cv !== S.cat.cv && !S.catReload && S.cvTried !== j.cv) { S.catReload = true; S.cvTried = j.cv; loadCat().then(function () { S.catReload = false; paint(); }, function () { S.catReload = false; }); } }
  function loadCat() { return getJSON('data/hub.json?t=' + Date.now(), 20000).then(function (j) { S.cat = j; var I = { wf: {}, wfn: {}, ag: {}, tool: {} }; j.wf.forEach(function (w) { I.wf[w.file] = w; I.wfn[w.name] = w; }); j.agents.forEach(function (a) { I.ag[a.id] = a; }); j.tools.forEach(function (t) { I.tool[t.id] = t; }); S.I = I; CRON_CACHE = {};
    var sel = $('wf-sys'); if (sel && sel.options.length <= 1) j.systems.forEach(function (s) { var o = document.createElement('option'); o.value = s.id; o.textContent = s.t; sel.appendChild(o); }); }); }
  function pollWorker() {
    return getJSON(WORKER + '/hub?lv=' + ((S.live && S.live.gen_ts) || 0), 9000).then(function (j) {
      if (j.runs) addRows(j.runs); if (j.live) setLive(j.live); if (j.commits) S.commits = j.commits; if (j.hb) { for (var k in j.hb) S.hb[k] = j.hb[k]; S.hbAt = Date.now(); } S.rlW = j.rl;
      S.mode = 'worker'; S.okAt = Date.now(); S.workerDown = false; return true;
    });
  }
  function pollDirect() {
    var now = Date.now(), jobs = [];
    var canApi = S.rl == null || S.rl > 6 || now > S.rlReset;
    if (canApi && now - S.apiAt >= S.apiGap) { S.apiAt = now; jobs.push(getJSON(API + '/actions/runs?per_page=60&exclude_pull_requests=true', 12000, true).then(function (j) { addApi(j.workflow_runs); S.okAt = Date.now(); })); }
    if (now - S.rawAt >= 120000) { S.rawAt = now; jobs.push(getJSON(RAW + '/hub-data/live.json?t=' + now, 12000).then(setLive)); }
    if (S.dh && S.dh.relay && now - S.hbDirectAt >= 30000) { S.hbDirectAt = now; var base = S.dh.relay + '/last';
      jobs.push(getJSON(base + '?t=' + now, 9000).then(function (j) { if (j && j.ts) S.hb[j.night ? ':night' : ':now'] = +j.ts; S.hbAt = Date.now(); }).catch(function () { }));
      (S.cat ? S.cat.relay : []).forEach(function (c) { if (!c.ch) return; jobs.push(fetchHead(base + '?ch=' + c.ch + '&t=' + now, 3000).then(function (x) { var t = hbTime(x, c.type); if (t) S.hb[c.k] = t; S.hbAt = Date.now(); }).catch(function () { })); }); }
    return Promise.all(jobs.map(function (p) { return p.catch(function () { return null; }); })).then(function () {
      if (S.rl != null) { var left = Math.max(1, S.rl - 6), span = Math.max(1000, S.rlReset - Date.now()); S.apiGap = Math.max(60000, span / left); }
      if (S.okAt && Date.now() - S.okAt < 10 * MIN) S.mode = 'direct'; else if (S.mode !== 'saved') S.mode = S.live ? 'direct' : 'err';
    });
  }
  var T = {};
  function liveLoop() {
    clearTimeout(T.live);
    if (document.hidden) { T.live = setTimeout(liveLoop, 30000); return; }
    var useWorker = !S.workerDown || Date.now() > S.workerRetry;
    (useWorker ? pollWorker().catch(function () { S.workerDown = true; S.workerRetry = Date.now() + 120000; return pollDirect(); }) : pollDirect()).then(function () { paint(); }, function () { paint(); })
      .then(function () { T.live = setTimeout(liveLoop, S.mode === 'worker' ? 15000 : 20000); });
  }
  function loadR26() {
    var p = (!S.workerDown ? getJSON(WORKER + '/runs', 15000) : Promise.reject()).catch(function () { return getJSON(RAW + '/hub-data/runs.json?t=' + Date.now(), 15000); });
    return p.then(function (j) { if (j && j.rows) { S.r26 = j; addRows(j.rows); } });
  }
  function loadDh() {
    var p = (!S.workerDown ? getJSON(WORKER + '/dh', 15000) : Promise.reject()).catch(function () { return getJSON(RAW + '/datahub-data/status.json?t=' + Date.now(), 15000); })
      .catch(function () { return getJSON('../datahub/data/status.json?t=' + Date.now(), 15000); });
    return p.then(function (j) { if (j && j.v) { S.dh = j; addDh(j); } });
  }
  function loadSaved() {        // claude.ai 판(바깥 서버에 못 붙음) — 함께 올린 저장값
    return Promise.all(['data/live.json', 'data/runs.json', 'data/dh.json'].map(function (f) { return getJSON(f + '?t=' + Date.now(), 15000).catch(function () { return null; }); })).then(function (r) {
      if (!r[0] && !r[1] && !r[2]) return false;
      if (r[0]) { S.live = r[0]; S.commits = r[0].commits || null; } if (r[1]) { S.r26 = r[1]; addRows(r[1].rows); } if (r[2]) { S.dh = r[2]; addDh(r[2]); }
      S.mode = 'saved'; S.saved = true;
      var base = (S.live && S.live.gen_ts) || (S.r26 && S.r26.gen_ts) || Date.now(), p0 = performance.now();   // 저장 시각에 시계를 맞춤(지난 날 저장값을 오늘 일정에 겹치지 않게)
      Date.now = function () { return base + (performance.now() - p0); }; CRON_CACHE = {};
      return true;
    });
  }

  // ───── 사용자 동작
  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-close],[data-open],[data-wf],[data-ag],[data-tool],[data-node],[data-fs],[data-q],[data-ev],[data-qf],[data-qmore],[data-wff],[data-ctf],[data-tab],[data-tab-go]');
    if (!t) return;
    if (t.tagName === 'A' && !t.hasAttribute('data-wf') && !t.hasAttribute('data-ag') && !t.hasAttribute('data-tool') && !t.hasAttribute('data-tab-go')) return;
    if (t.tagName === 'A') e.preventDefault();
    if (t.hasAttribute('data-close')) return closeDr();
    if (t.hasAttribute('data-open')) return drList(t.getAttribute('data-open'));
    if (t.hasAttribute('data-wf')) return drWf(t.getAttribute('data-wf'));
    if (t.hasAttribute('data-ag')) return drAgent(t.getAttribute('data-ag'));
    if (t.hasAttribute('data-tool')) return drTool(t.getAttribute('data-tool'));
    if (t.hasAttribute('data-node')) return t.classList.contains('node') ? flowPick(t.getAttribute('data-node')) : drNode(t.getAttribute('data-node'));   // 흐름도 칸: 고르기(한 번 더 누르면 자세히) · 운영 고리: 바로 자세히
    if (t.hasAttribute('data-fs')) return t.getAttribute('data-fs') === 'more' ? (flowSel && drNode(flowSel)) : flowPick(null);
    if (t.hasAttribute('data-q')) return drQueue(t.getAttribute('data-q'));
    if (t.hasAttribute('data-ev')) return drEvent(t.getAttribute('data-ev'));
    if (t.hasAttribute('data-qf')) { UI.qF = t.getAttribute('data-qf'); UI.qAll = false; return paintQueue(); }
    if (t.hasAttribute('data-qmore')) { UI.qAll = t.getAttribute('data-qmore') === '1'; return paintQueue(); }
    if (t.hasAttribute('data-wff')) { UI.wfF = t.getAttribute('data-wff'); return paintWf(); }
    if (t.hasAttribute('data-ctf')) { UI.ctF = t.getAttribute('data-ctf'); return paintClaude(); }
    if (t.hasAttribute('data-tab') || t.hasAttribute('data-tab-go')) { closeDr(); return setTab(t.getAttribute('data-tab') || t.getAttribute('data-tab-go'), t.hasAttribute('data-tab-go')); }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !$('dr').hidden) closeDr();
    else if ((e.key === 'Escape' || e.key === 'Esc') && flowSel) flowPick(null);   // 자세히 창이 닫혀 있을 때: 흐름도에서 고른 칸 풀기
    if ((e.key === 'Enter' || e.key === ' ') && e.target && e.target.getAttribute && e.target.getAttribute('role') === 'button') { e.preventDefault(); e.target.click(); }
  });
  function setTab(k, scroll) {
    UI.tab = k;
    Array.prototype.forEach.call(document.querySelectorAll('#tabs [data-tab]'), function (b) { b.setAttribute('aria-selected', String(b.getAttribute('data-tab') === k)); });
    ['wf', 'ag', 'ct', 'to', 'rp', 'bd'].forEach(function (x) { $('tab-' + x).hidden = x !== k; });
    if (k === 'rp' && !UI.reportDone && window.OPSREPORT) { UI.reportDone = true; try { window.OPSREPORT(); } catch (err) { $('r-meta').textContent = '점검 보고를 그리지 못했습니다: ' + err.message; } }
    if (k === 'bd' && !UI.boardsDone && window.OPSBOARDS) { UI.boardsDone = true; try { window.OPSBOARDS(); } catch (err) { $('b-meta').textContent = '판별 용도·성적을 그리지 못했습니다: ' + err.message; } }   // 2026-12-11 판별 용도·성적 칸
    if (S.cat) { if (k === 'wf') paintWf(); if (k === 'ag') paintAgents(); if (k === 'ct') paintClaude(); if (k === 'to') paintTools(); }
    if (scroll) $('tabs').scrollIntoView({ behavior: 'smooth', block: 'start' });
    try { history.replaceState(null, '', '#' + k); } catch (e2) { }
  }
  document.addEventListener('toggle', function (e) { var d = e.target; if (d && d.getAttribute && d.getAttribute('data-grp')) UI.grpOpen[d.getAttribute('data-grp')] = d.open; }, true);
  $('wf-q').addEventListener('input', function () { UI.wfQ = this.value; paintWf(); });
  $('wf-sys').addEventListener('change', function () { UI.wfSys = this.value; paintWf(); });
  var tip = $('tip');
  document.addEventListener('mouseover', function (e) {
    var t = e.target.closest('.ev'); if (!t || !S.tlRows) { tip.style.display = 'none'; return; }
    var p = t.getAttribute('data-ev').split(':'), row = S.tlRows.filter(function (r) { return r[0] === p[0]; })[0], ev = row && row[1][+p[1]]; if (!ev) return;
    tip.innerHTML = '<b>' + esc(ev.k === 'ct' ? ev.task.name : ev.w.name) + '</b><br>' + (ev.plan ? '예약 ' + hhmm(ev.plan) + ' · ' : '') + stTxt(ev.st) + (ev.run ? '<br>실행 ' + hhmm(ev.run.st) + (ev.run.sec != null ? ' · ' + dur(ev.run.sec) : '') : '') + (ev.k === 'wf' && ev.w.do ? '<br><span style="color:var(--t2)">' + esc(ev.w.do) + '</span>' : '');
    tip.style.display = 'block'; var r = t.getBoundingClientRect(); tip.style.left = Math.min(r.left, window.innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = (r.bottom + 6) + 'px';
  });
  document.addEventListener('mouseover', function (e) { if (flowSel) return; var n = e.target.closest('.node'); var id = n ? n.getAttribute('data-node') : null; if (id !== edgeHL) { edgeHL = id; drawEdges(); } });
  document.addEventListener('click', function (e) { if (flowSel && e.target.closest('#flow') && !e.target.closest('.node')) flowPick(null); });   // 흐름도 빈 곳을 누르면 고른 칸 풀기
  var rz; window.addEventListener('resize', function () { clearTimeout(rz); rz = setTimeout(function () { S.tlScrolled = false; if (S.cat) { drawEdges(); paintTimeline(buildEvents()); } }, 200); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden && S.cat) { liveLoop(); if (Date.now() - (S.dhAt || 0) > 60000) { S.dhAt = Date.now(); loadDh().then(paint, function () { }); } } });
  setInterval(function () {
    var k = kd(Date.now()); $('clock').textContent = (S.saved ? '저장 시각 ' : '') + k.mo + '/' + k.d + ' ' + p2(k.h) + ':' + p2(k.mi) + ':' + p2(k.s);
    Array.prototype.forEach.call(document.querySelectorAll('[data-ago]'), function (el) { el.textContent = ago(+el.getAttribute('data-ago')); });
    if (S.cat && Date.now() - lastPaint > 30000 && !document.hidden) paint();
  }, 1000);

  // ───── 시작
  if (!window.DH) { var js = document.createElement('script'); js.src = 'judge.js'; js.onload = function () { if (S.cat) paint(); }; document.head.appendChild(js); }   // claude.ai 판: 같은 폴더의 사본
  window.addEventListener('load', function () { if (S.cat) drawEdges(); });
  var h0 = (location.hash || '').replace('#', ''); if (['wf', 'ag', 'ct', 'to', 'rp', 'bd'].indexOf(h0) >= 0) setTab(h0);
  loadCat().then(function () {
    paint();
    return pollWorker().catch(function () { S.workerDown = true; S.workerRetry = Date.now() + 120000; return pollDirect(); });
  }).then(function () {
    return Promise.all([loadR26().catch(function () { }), loadDh().catch(function () { })]);
  }).then(function () {
    if (!S.live && !Object.keys(S.runs).length) return loadSaved();
    return true;
  }).then(function () {
    paint();
    if (S.mode !== 'saved') {
      T.live = setTimeout(liveLoop, S.mode === 'worker' ? 15000 : 20000);
      setInterval(function () { if (!document.hidden) loadR26().then(paint, function () { }); }, 5 * MIN);
      setInterval(function () { if (!document.hidden) { S.dhAt = Date.now(); loadDh().then(paint, function () { }); } }, 2 * MIN);
    } else { $('banner').hidden = false; $('banner').textContent = 'claude.ai 판은 바깥 서버에 붙지 못해 실시간이 아닌 저장된 값(' + ((S.live && S.live.gen) || S.cat.gen) + ' 기준)을 보여 줍니다. 실시간은 웹판(GitHub Pages)에서 보세요.'; }
  }).catch(function (e) {
    $('banner').hidden = false; $('banner').textContent = '목록(data/hub.json)을 읽지 못했습니다 — ' + (e && e.message || e) + '. 잠시 뒤 다시 열어 주세요.';
    S.mode = 'err'; paintConn();
  });
})();
