// 예측 검증 — 다른 웹판(장중 도달 확률·통합 결론)에 붙는 띠(2026-12-03 사용자 요청: 확정 예측과 실시간 추정을 화면에서 나눠 보이기).
// 그 웹판의 계산·표·변수는 건드리지 않는다(이 파일만의 이름을 쓴다). 자료를 못 읽으면 아무것도 그리지 않는다.
//   확정 예측 = 판이 정해진 시각에 한 번 낸 값(기록 파일). 이것만 채점한다.   실시간 추정 = 지금판·프리마켓 지금판(계속 바뀜, 채점하지 않음).
//   완충 값 = 앞 판 + 맞는 몫 × (뒤 판 − 앞 판): 검증 기간이 짧은 판이 앞 판 값을 크게 바꿀 때, 지금까지 맞은 몫만큼만 움직인 값. 계수는 예측 검증(judge)이 매일 다시 정한다.
(function () {
  'use strict';
  var ORDER = ['eve', 'b2010', 'pre', 'b0810', 'b0850', 'post', 'b1000', 'b1300', 'b1450'];
  var NAME = {eve: '16:20판', b2010: '20:10판', pre: '06:50판', b0810: '08:10판', b0850: '08:50판', post: '09:10판', b1000: '10:00판', b1300: '13:00판', b1450: '14:50판'};
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function pc(v) { return (v == null || isNaN(v)) ? '–' : Number(v).toFixed(1) + '%'; }
  function sg(v) { return (v == null || isNaN(v)) ? '–' : (v > 0 ? '+' : '') + Number(v).toFixed(2); }
  function rep(L, key) {                                   // 기록 한 건 → ±1·2·3% 칸과 10·50·90% 값
    var x = ((L || {}).ladders || {})[key]; if (!x) return null;
    var p = (x.p && x.p.length >= 30) ? [x.p[9], x.p[19], x.p[29]] : (x.p_rep ? [x.p_rep['1.0'], x.p_rep['2.0'], x.p_rep['3.0']] : null); if (!p) return null;
    var q = x.q || {}; return {p: p, q: [q['0.1'], q['0.5'], q['0.9']]};
  }
  function mix(a, b, lam) { return a.map(function (u, i) { return (u == null || b[i] == null) ? null : u + lam * (b[i] - u); }); }
  function trust(b, o) {                                    // 그 판을 얼마나 믿을 만한가(과거 재채점 요약)
    if (!o) return '';
    var ok = 'color:var(--ok,#15803d)', bad = 'color:var(--bad,#c62828)', t = [];
    if (o.dir_acc != null) t.push(o.dir_ok ? '<span style="' + ok + '">방향 적중 ' + pc(o.dir_acc) + '</span>' : '<span style="' + bad + '">방향 실력 없음</span> — 폭만 참고');
    var u = o.vs_prev_up, d = o.vs_prev_dn;
    if (u && d && o.prev) { var clear = u.imp >= 3 && u.p < 0.05 && d.imp >= 3 && d.p < 0.05; t.push(clear ? '<span style="' + ok + '">' + esc(o.prev) + '보다 뚜렷이 나음</span>' : esc(o.prev) + '보다 나은지 뚜렷하지 않음'); }
    if (o.lam != null && o.lam < 0.999) { var lh = (o.lam_hat || []).map(function (v) { return Math.round(100 * v); }).sort(function (x, y) { return x - y; }); t.push((lh.length ? '고친 폭 가운데 맞은 몫 ' + lh[0] + (lh.length > 1 && lh[lh.length - 1] !== lh[0] ? '~' + lh[lh.length - 1] : '') + '%' : '고친 폭이 지나침')); }
    return t.join(' · ');
  }
  function build(day, logs, brief, where) {
    var B = (brief || {}).boards || {}, rows = '', seen = {}, n = 0, th = 'padding:4px 6px;border-bottom:1px solid var(--bd,#e3e6ea);font-size:12px;font-weight:600;color:var(--mut,#5f6b76);text-align:right;white-space:nowrap', td = 'padding:4px 6px;border-bottom:1px solid var(--bd,#e3e6ea);font-size:13px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums';
    ORDER.forEach(function (b) {
      var L = logs[b]; if (!L) return; var u = rep(L, 'S_c_up'), d = rep(L, 'S_c_dn'); if (!u || !d) return; seen[b] = {u: u, d: d}; n++;
      var o = B[b] || {}, pv = o.prev_key && seen[o.prev_key], damp = pv && o.lam != null && o.lam < 0.999, on = damp && o.status === 'on';
      var su = damp ? mix(pv.u.p, u.p, o.lam) : null, sd = damp ? mix(pv.d.p, d.p, o.lam) : null;
      var mu = on ? su : u.p, md = on ? sd : d.p;
      var am = ((brief || {}).aci || {})[b === 'b0850' ? 'fo' : b], aon = (brief || {}).aci_status === 'on' && am && am.up && u.q[0] != null && u.q[1] != null && u.q[2] != null;
      var rq = aon ? [u.q[1] - am.up.k_lo * (u.q[1] - u.q[0]), u.q[1], u.q[1] + am.up.k_hi * (u.q[2] - u.q[1])] : u.q;
      rows += '<tr><td style="' + td + ';text-align:left;font-weight:600">' + esc(NAME[b]) + (on ? ' <span style="font-weight:400;color:var(--mut,#5f6b76)">완충 반영</span>' : '') + '</td><td style="' + td + ';color:var(--mut,#5f6b76)">' + esc(String(L.built || '').slice(5, 16)) + '</td>'
        + '<td style="' + td + '">' + pc(mu[0]) + '</td><td style="' + td + '">' + pc(mu[1]) + '</td><td style="' + td + ';font-weight:700">' + pc(mu[2]) + '</td><td style="' + td + '">' + pc(md[0]) + '</td><td style="' + td + '">' + pc(md[1]) + '</td><td style="' + td + ';font-weight:700">' + pc(md[2]) + '</td>'
        + '<td style="' + td + '">' + sg(rq[0]) + ' ~ ' + sg(rq[2]) + (aon ? ' <span style="color:var(--mut,#5f6b76);font-size:11px">보정</span>' : '') + '</td><td style="' + td + ';text-align:left;white-space:normal;min-width:180px;font-size:12px">' + trust(b, o) + '</td></tr>';
      if (damp) rows += '<tr><td style="' + td + ';text-align:left;color:var(--mut,#5f6b76)" colspan="2">└ ' + (on ? '그대로(완충 전)' : '완충 값(그림자 시험)') + '</td>'
        + (on ? u.p : su).map(function (v, i) { return '<td style="' + td + ';color:var(--mut,#5f6b76)' + (i === 2 ? ';font-weight:700' : '') + '">' + pc(v) + '</td>'; }).join('')
        + (on ? d.p : sd).map(function (v, i) { return '<td style="' + td + ';color:var(--mut,#5f6b76)' + (i === 2 ? ';font-weight:700' : '') + '">' + pc(v) + '</td>'; }).join('')
        + '<td style="' + td + '"></td><td style="' + td + ';text-align:left;font-size:12px;color:var(--mut,#5f6b76)">' + esc(o.prev || '') + ' 값에서 고친 폭의 ' + Math.round(100 * o.lam) + '%만 움직인 값</td></tr>';
    });
    if (!n) return '';
    var link = '<a href="../judge/" style="color:inherit">채점·흔들림 진단 보기 ↗</a>';
    var h = '<div style="display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline"><b>확정 예측 — ' + esc(day) + ' 장</b><span style="color:var(--mut,#5f6b76);font-size:12px">정해진 시각에 한 번 낸 값 · 이것만 채점합니다 · ' + link + '</span></div>';
    if (where === 'verdict') {
      var e = B.eve || {}, p = B.pre || {};
      return h + '<div style="font-size:13px;margin-top:4px">' + (e.dir_acc != null ? '전날 저녁 값의 방향 적중은 ' + pc(e.dir_acc) + ' (그냥 찍기 ' + pc(e.dir_base) + ') — ' + (e.dir_ok ? '실력 있음' : '<span style="color:var(--bad,#c62828)">방향 실력 없음</span>, 폭만 참고') + '. ' : '')
        + (p.dir_acc != null ? '방향은 아침 06:50판부터 맞기 시작합니다(적중 ' + pc(p.dir_acc) + ').' : '') + ' 실시간으로 바뀌는 값은 추정이며 채점하지 않습니다.</div>';
    }
    h += '<div style="overflow-x:auto;margin-top:6px"><table style="border-collapse:collapse;width:100%"><thead><tr><th style="' + th + ';text-align:left">판</th><th style="' + th + '">계산</th><th style="' + th + '">고가 +1%</th><th style="' + th + '">+2%</th><th style="' + th + '">+3%</th><th style="' + th + '">저가 −1%</th><th style="' + th + '">−2%</th><th style="' + th + '">−3%</th><th style="' + th + '">고가 80% 범위</th><th style="' + th + ';text-align:left">믿을 만한 정도(과거 재채점)</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
    h += '<div style="color:var(--mut,#5f6b76);font-size:12px;margin-top:4px">아래의 「지금판」·「프리마켓 지금판」은 실시간 추정입니다(계속 바뀌며 채점하지 않음). 판이 다시 계산되면 이 표의 값도 바뀔 수 있으나, 채점은 처음 낸 값으로 합니다.</div>';
    return h;
  }
  if (typeof module !== 'undefined') { module.exports = {build: build}; }
  if (typeof document === 'undefined' || !document.getElementById || typeof location === 'undefined') return;
  if (window.__judgeStrip) return; window.__judgeStrip = 1;
  var where = /\/reach\//.test(location.pathname) ? 'reach' : /\/verdict\//.test(location.pathname) ? 'verdict' : null; if (!where) return;
  var R = where === 'reach' ? 'data/' : '../reach/data/', J = '../judge/data/';
  function get(u) { return fetch(u + '?v=' + Date.now(), {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
  function draw() {
    Promise.all([get(R + 'eve.json'), get(R + 'pre.json'), get(J + 'brief.json')]).then(function (r) {
      var now = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10), cand = [r[0] && r[0].for_date, r[1] && r[1].for_date].filter(Boolean).sort();
      var day = cand.indexOf(now) >= 0 && !(r[0] && r[0].for_date > now) ? now : (cand.length ? cand[cand.length - 1] : null); if (!day) return;
      return Promise.all(ORDER.map(function (b) { return get(R + 'log/' + day + '_' + b + '.json'); })).then(function (ls) {
        var logs = {}; ORDER.forEach(function (b, i) { if (ls[i] && ls[i].for_date === day) logs[b] = ls[i]; });
        var html = build(day, logs, r[2], where); if (!html) return;
        var box = document.getElementById('judge-strip');
        if (!box) { box = document.createElement('div'); box.id = 'judge-strip'; box.style.cssText = 'border:1px solid var(--bd,#e3e6ea);border-radius:10px;padding:8px 10px;margin:8px 0';
          var sub = document.getElementById('sub'), h1 = document.querySelector('h1');
          if (where === 'reach' && sub && sub.parentNode) sub.parentNode.insertBefore(box, sub);
          else if (sub && sub.parentNode) sub.parentNode.insertBefore(box, sub.nextSibling);
          else if (h1 && h1.parentNode) h1.parentNode.insertBefore(box, h1.nextSibling); else return; }
        box.innerHTML = html;
      });
    }).catch(function () {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', draw); else draw();
  setInterval(draw, 5 * 60 * 1000);
})();
