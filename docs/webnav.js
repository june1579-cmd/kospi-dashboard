// 2026-12-09: 두 줄로 정리(사용자 "웹판 상단 메뉴 두줄로 정리") — 1줄 '시장'(지수·수급 판), 2줄 '종목' + '연구·운영'.
//   각 줄은 넘치면 옆으로 밀어 본다(휴대폰). 줄 앞 이름은 제자리에 남고, 2줄을 '연구·운영' 칸까지 밀면 '연구'로 바뀐다.
//   넓은 화면에서는 두 줄에 다 보인다. 더 밀 수 있는 쪽 끝은 흐리게 보이고, 지금 보는 판의 칸은 그 줄에서 보이는 자리로 옮겨 둔다.
//   새 판 넣기: LINKS 에 [경로, 이름, 묶음] 한 줄 — 묶음 'm' 시장(1줄) · 's' 종목(2줄 앞) · 'r' 연구·운영(2줄 뒤). 묶음을 빼먹으면 연구·운영 끝에 붙는다.
//   목록에 없는 주소에서는 어느 칸도 '지금 보는 판'으로 칠하지 않는다(전에는 코스피 대시보드 칸이 칠해졌음).
// 2026-12-09: 총괄 웹판(ops/ — 예전 운영 점검 자리) 추가 — 맨 끝(두 줄 정리 뒤에는 연구·운영 묶음 끝).
// 2026-12-09: 관심 100칸(watch/) 추가 — 통합 결론 다음 자리.
// 2026-12-09: 매물대(vp/) 추가.
// 2026-12-09: 종목 패턴(stockpat/) 추가.
// 2026-12-08: 자료 수집 현황(datahub/) 추가.
// 2026-12-07: 태양·그림자(lead/) 추가.
// 2026-12-07: 대시보드 연구소(research/) 추가.
// 2026-12-05: 모의투자 연구소(paper/) 추가.
// 2026-12-03: 테마 강세(theme/) 추가.
// 2026-12-03: '예측 검증'(judge/) 줄 추가
// 2026-12-03: 돈의 흐름(money/) 추가.
// 2026-12-02: 통합 결론(verdict/) 추가.
// 2026-11-26: 장중 도달 확률(reach/) 추가.
// 2026-11-25 추가: 모든 웹판 최상단에 웹판 바로가기 줄(코스피·선물옵션·연구소·방어종목 명단·AI 경고판)을 붙인다.
// 각 웹판 index.html 의 <head> 에서 defer 로 읽는다. 대시보드 페이지(page.html = 아티팩트 files/index.html)에도 같은 줄(.webnav-page)이 글로 들어 있어
// 웹판에서는 이 파일이 만든 줄만 보이게 페이지 쪽 줄을 숨긴다(html.has-webnav). 다른 코드와 변수를 나누지 않는다.
// 다른 페이지가 기대는 이름: #webnav · .webnav(통합 결론 작은 꼴에서 숨김) · html.has-webnav.
(function () {
  if (document.getElementById('webnav')) return;
  var BASE = 'https://june1579-cmd.github.io/kospi-dashboard/';
  var GROUPS = [['m', '시장', 0, '시장'], ['s', '종목', 1, '종목'], ['r', '연구·운영', 1, '연구']];   // [묶음, 이름, 줄(0 위 · 1 아래), 줄 앞에 설 때 짧은 이름]
  var LINKS = [
    ['verdict/', '통합 결론', 'm'], ['watch/', '관심 100칸', 'm'], ['', '코스피 대시보드', 'm'], ['fo/', '선물옵션', 'm'],
    ['reach/', '장중 도달 확률', 'm'], ['money/', '돈의 흐름', 'm'], ['vp/', '매물대', 'm'], ['ai/', 'AI 경고판', 'm'],
    ['theme/', '테마 강세', 's'], ['lead/', '태양·그림자', 's'], ['stockpat/', '종목 패턴', 's'], ['stocks/', '방어종목 명단', 's'],
    ['lab/', '연구소', 'r'], ['judge/', '예측 검증', 'r'], ['paper/', '모의투자 연구소', 'r'], ['research/', '대시보드 연구소', 'r'], ['datahub/', '자료 수집', 'r'],
    ['ops/', '총괄', 'r']
  ];
  var FADE_R = 'linear-gradient(90deg,#000 calc(100% - 26px),transparent)';
  var FADE_L = 'linear-gradient(90deg,transparent,#000 26px)';
  var FADE_LR = 'linear-gradient(90deg,transparent,#000 26px,#000 calc(100% - 26px),transparent)';
  function mask(sel, g) { return sel + '{-webkit-mask-image:' + g + ';mask-image:' + g + '}'; }
  var css = '.webnav{display:flex;flex-direction:column;gap:6px;padding:7px 12px;margin:0;'
    + 'background:#1b1f24;font:600 13px/1.3 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;position:relative;z-index:50}'
    + '.webnav .wn-row{display:flex;align-items:center;gap:6px;min-width:0;margin:0;padding:0}'
    + '.webnav .wn-sc{display:flex;align-items:center;gap:6px;flex:1 1 auto;min-width:0;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;position:relative;margin:0;padding:0}'
    + '.webnav .wn-sc::-webkit-scrollbar{display:none}'
    + '.webnav .wn-l{color:#9aa3ad;font-weight:500;font-size:12px;flex:none;min-width:2.4em;margin:0 2px 0 0;white-space:nowrap}'
    + '.webnav .wn-l.wn-mid{min-width:0;margin-left:4px;padding-left:10px;border-left:1px solid #3a414b}'
    + '.webnav a{flex:none;color:#e6e8eb;text-decoration:none;border:1px solid #3a414b;border-radius:999px;padding:4px 11px;white-space:nowrap}'
    + '.webnav a:hover{border-color:#8a93a0}'
    + '.webnav a:not([aria-current])::after{content:"\\2197";margin-left:4px;font-size:11px;opacity:.75}'
    + '.webnav a[aria-current="page"]{background:#e6e8eb;color:#1b1f24;border-color:#e6e8eb}'
    + mask('.webnav .wn-sc.wn-fr', FADE_R) + mask('.webnav .wn-sc.wn-fl', FADE_L) + mask('.webnav .wn-sc.wn-fl.wn-fr', FADE_LR)
    + '@media (max-width:600px){.webnav{padding:6px 10px;gap:5px}.webnav a{padding:3px 10px}}'
    + 'html.has-webnav .webnav-page{display:none!important}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  // 지금 보는 판: 경로에 '/<칸 경로>' 가 들어 있으면 그 칸. 코스피 대시보드(맨 위 주소)는 주소가 저장소 맨 위일 때만.
  var path = location.pathname.replace(/index\.html$/, '');
  var root = BASE.replace(/^https?:\/\/[^\/]+/, '');
  var cur = null;
  LINKS.forEach(function (l) { if (l[0] && path.indexOf('/' + l[0]) !== -1) cur = l[0]; });
  if (cur === null && path === root) cur = '';
  var known = {}; GROUPS.forEach(function (g) { known[g[0]] = 1; });
  var nav = document.createElement('nav'); nav.id = 'webnav'; nav.className = 'webnav'; nav.setAttribute('aria-label', '웹판 바로가기');
  // 줄 하나 = [줄 앞 이름(제자리)] + [옆으로 미는 칸 묶음(.wn-sc)]. 같은 줄의 두 번째 묶음 이름(연구·운영)은 칸 묶음 안에서 같이 밀린다.
  var rows = [], scs = [], heads = [], marks = [], curA = null;
  GROUPS.forEach(function (g) {
    var items = LINKS.filter(function (l) { return (known[l[2]] ? l[2] : 'r') === g[0]; });
    if (!items.length) return;
    var i = g[2], sc = scs[i], lab = document.createElement('span');
    if (!sc) {
      var row = rows[i] = document.createElement('div'); row.className = 'wn-row';
      sc = scs[i] = document.createElement('div'); sc.className = 'wn-sc';
      lab.className = 'wn-l'; lab.textContent = g[3] || g[1]; heads[i] = { el: lab, first: lab.textContent }; marks[i] = [];
      row.appendChild(lab); row.appendChild(sc);
    } else {
      lab.className = 'wn-l wn-mid'; lab.textContent = g[1]; sc.appendChild(lab); marks[i].push({ el: lab, name: g[3] || g[1] });
    }
    items.forEach(function (l) {
      var a = document.createElement('a'); a.href = BASE + l[0]; a.textContent = l[1]; a.title = l[1] + ' 웹판 열기 — ' + BASE + l[0];
      if (l[0] === cur) { a.setAttribute('aria-current', 'page'); curA = a; }
      sc.appendChild(a);
    });
  });
  rows.forEach(function (r) { nav.appendChild(r); });
  document.documentElement.classList.add('has-webnav');
  document.body.insertBefore(nav, document.body.firstChild);
  // 넘치는 줄: 더 밀 수 있는 쪽 끝을 흐리게(wn-fl 왼쪽 · wn-fr 오른쪽), 줄 앞 이름은 지금 보이는 묶음 이름으로
  function edge(s, i) {
    var m = s.scrollWidth - s.clientWidth; s.classList.toggle('wn-fl', s.scrollLeft > 2); s.classList.toggle('wn-fr', m - s.scrollLeft > 2);
    var h = heads[i], t = h.first;
    marks[i].forEach(function (k) { if (k.el.offsetLeft <= s.scrollLeft + 8) t = k.name; });
    if (h.el.textContent !== t) h.el.textContent = t;
  }
  function edges() { scs.forEach(edge); }
  scs.forEach(function (s, i) { s.addEventListener('scroll', function () { edge(s, i); }, { passive: true }); });
  if (curA) { var cs = curA.parentNode; if (cs.scrollWidth > cs.clientWidth) cs.scrollLeft = Math.max(0, curA.offsetLeft - (cs.clientWidth - curA.offsetWidth) / 2); }
  edges();
  window.addEventListener('resize', edges);
  window.addEventListener('load', edges);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(edges);
})();
