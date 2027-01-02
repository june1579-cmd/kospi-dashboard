// docs/ghraw.js — 판이 GitHub 공개 주소에서 자료를 못 읽을 때의 예비 길(2027-01-02).
//   판들은 몇몇 자료를 raw.githubusercontent.com(다른 가지의 파일)과 api.github.com(실행 목록)에서 바로 읽는다. 그 주소가 답을 안 주면
//   같은 파일을 잠금 관문의 /__gate/gh/… 에서 다시 읽는다(web-gate/worker.js — 로그인한 사람만, 자료 파일만).
//   공개 주소가 되는 동안은 아무것도 달라지지 않는다 — 처음 요청이 성공하면 그 응답을 그대로 돌려준다.
//   관문 주소(kospi-web.…workers.dev)에서 열었을 때만 일한다. 판의 다른 요청은 건드리지 않는다.
//   쓰는 법: 판의 첫 스크립트로 <script src="../ghraw.js"></script> — 자료를 부르는 스크립트보다 앞(defer 없이).
(function () {
  if (window.__ghraw || typeof window.fetch !== 'function' || !/^kospi-web\./.test(location.hostname)) return;
  window.__ghraw = 1;
  var R = 'june1579-cmd/kospi-dashboard', RAW = 'https://raw.githubusercontent.com/' + R + '/', API = 'https://api.github.com/repos/' + R + '/';
  var real = window.fetch, first = false;      // first: 공개 주소가 막힌 것을 한 번 확인하면 그 뒤로는 관문부터
  function alt(u) {
    if (u.indexOf(RAW) === 0) return '/__gate/gh/' + u.slice(RAW.length);
    if (u.indexOf(API + 'actions/runs') === 0) return '/__gate/gh/api/' + u.slice(API.length);
    return '';
  }
  window.fetch = function (input, init) {
    var u = typeof input === 'string' ? input : (input && input.url) || String(input), a = alt(u), sig = init && init.signal;
    if (!a) return real.apply(window, arguments);
    var gate = function () { return real.call(window, a, { cache: 'no-store', credentials: 'same-origin', signal: sig || undefined }); };
    var open = function () { return real.call(window, input, init); };
    if (first) return gate().then(function (r) { return r.ok ? r : open(); }, open);
    return open().then(function (r) {
      if (r.ok || (r.status !== 404 && r.status !== 403 && r.status !== 401)) return r;
      return gate().then(function (g) { if (!g.ok) return r; first = r.status === 404; return g; }, function () { return r; });
    }, function (e) {
      if (e && e.name === 'AbortError') throw e;
      return gate().then(function (g) { if (!g.ok) throw e; return g; }, function () { throw e; });
    });
  };
})();
