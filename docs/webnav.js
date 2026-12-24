// 2026-12-14: 한번에 보기(all/) 추가 — 관심 100칸 다음 자리(사용자 "한번에 보기 대시보드 제작"). 모든 판에서 embed.js 를 읽어 메뉴 줄에 '담기' 단추가 생긴다(아래 window.WEBNAV 자리).
// 2026-12-14: 멈춘 연구소(콜 우위·Signal A, 11/24 멈춤) 칸을 '연구·운영' 첫 칸에서 2줄 끝 '보관' 묶음으로 옮김(업그레이드 U-1211-13, 사용자 승인 12/13). 지우지 않음 — 주소 lab/ 그대로.
// 2026-12-09: '검정 배경' 단추(사용자 "이 밝기 말고 검정 배경 모드, 관심 100칸에서 사용하고 있는") — 같은 날 넣은 밝기 막대(검은 막)를 빼고 바꿈.
//   1줄 오른쪽 끝(화면 위 오른쪽) 단추로 <html data-theme="dark|light"> 를 바꾼다 — 관심 100칸 '밝기' 단추와 같은 방식(지금 값이 없으면 기기 설정 기준).
//   고른 값은 localStorage 'webnav-theme' 에 두어 모든 판이 같이 쓰고 열린 다른 창에도 바로 반영. 관심 100칸 자체 값('watch:theme')도 같이 맞춰 둔다
//   (그 판은 자기 단추로 바꾸면 다시 그리기까지 하므로, 그 판에서는 이 단추가 그 판 단추(#b-theme)를 대신 누른다).
//   판이 직접 data-theme 를 바꿔도(관심 100칸 단추) 여기서 알아채 같이 저장한다. 각 판 <head> 의 한 줄 스크립트가 저장값을 그리기 전에 먼저 넣어 번쩍임을 막는다.
//   판마다 :root[data-theme="dark"] · :root:not([data-theme="light"]) 색이 있어야 바뀐다(자료 수집은 원래 검정 — 밝게용 색 추가, 총괄은 검정 그대로).
// 2026-12-09: 두 줄로 정리(사용자 "웹판 상단 메뉴 두줄로 정리") — 1줄 '시장'(지수·수급 판), 2줄 '종목' + '연구·운영'.
//   각 줄은 넘치면 옆으로 밀어 본다(휴대폰). 줄 앞 이름은 제자리에 남고, 2줄을 '연구·운영' 칸까지 밀면 '연구'로 바뀐다.
//   넓은 화면에서는 두 줄에 다 보인다. 더 밀 수 있는 쪽 끝은 흐리게 보이고, 지금 보는 판의 칸은 그 줄에서 보이는 자리로 옮겨 둔다.
//   새 판 넣기: LINKS 에 [경로, 이름, 묶음] 한 줄 — 묶음 'm' 시장(1줄) · 's' 종목(2줄 앞) · 'r' 연구·운영(2줄 뒤). 묶음을 빼먹으면 연구·운영 끝에 붙는다.
//   목록에 없는 주소에서는 어느 칸도 '지금 보는 판'으로 칠하지 않는다(전에는 코스피 대시보드 칸이 칠해졌음).
// 2026-12-09: 총괄 웹판(ops/ — 예전 운영 점검 자리) 추가 — 맨 끝(두 줄 정리 뒤에는 연구·운영 묶음 끝).
// 2026-12-09: 관심 100칸(watch/) 추가 — 통합 결론 다음 자리. 2026-12-13 사용자 "관심 100칸에서 관심 41칸으로 수정"으로 41칸으로 줄였다가 같은 날 "다시 관심 100칸으로 수정"으로 되돌림(주소 watch/ 그대로).
// 2026-12-09: 매물대(vp/) 추가.
// 2026-12-24: 삼성전자 분석창(samsung/) 추가 — 종목 패턴 다음 자리(사용자 요청 "삼성전자 분석창 제작").
// 2026-12-09: 종목 패턴(stockpat/) 추가.
// 2026-12-08: 자료 수집 현황(datahub/) 추가.
// 2026-12-07: 태양·그림자(lead/) 추가.
// 2026-12-07: 대시보드 연구소(research/) 추가.
// 2026-12-05: 모의투자 연구소(paper/) 추가.
// 2026-12-03: 테마 강세(theme/) 추가.
// 2026-12-03: '예측 검증'(judge/) 줄 추가
// 2026-12-03: 돈의 흐름(money/) 추가.
// 2026-12-16: 돈의 흐름 미국판(money-us/) 추가 — 사용자 요청 "돈의흐름 미국판을 만들어".
// 2026-12-02: 통합 결론(verdict/) 추가.
// 2026-11-26: 장중 도달 확률(reach/) 추가.
// 2026-11-25 추가: 모든 웹판 최상단에 웹판 바로가기 줄(코스피·선물옵션·연구소·방어종목 명단·AI 경고판)을 붙인다.
// 각 웹판 index.html 의 <head> 에서 defer 로 읽는다. 대시보드 페이지(page.html = 아티팩트 files/index.html)에도 같은 줄(.webnav-page)이 글로 들어 있어
// 웹판에서는 이 파일이 만든 줄만 보이게 페이지 쪽 줄을 숨긴다(html.has-webnav). 다른 코드와 변수를 나누지 않는다.
// 다른 페이지가 기대는 이름: #webnav · .webnav(통합 결론 작은 꼴에서 숨김) · html.has-webnav. 이 파일이 바꾸는 것: <html data-theme> · localStorage 'webnav-theme'·'watch:theme'.
// 이 파일이 만드는 것(2026-12-16~): #wn-top(오른쪽 아래 TOP 단추, 맨 끝 코드). 판의 옛 '↑'(.rv-top)는 웹판에서 숨김.
// 2026-12-16: 웹판 잠금(web-gate — 사용자 "웹판 첫 화면만 우선 잠금 … 로그인 하기 전까지는 어떤 내용도 보이지 않도록"). 판은 잠금 관문 주소
//   (kospi-web.june1579.workers.dev/kospi-dashboard/…)에서 열린다. 바로가기 주소는 지금 연 주소 기준(옛 github.io 에서 열려도 맞게).
//   관문 주소에서는 1줄 끝에 '잠그기' 단추(이 기기 로그인 지우기 → 잠금 화면). 옛 주소에서 넘어올 때 실어 온 화면 설정(#kwmig=…)을 받아 넣는다
//   (잠금 화면과 같은 규칙: 바로 앞 쪽이 옛 주소일 때만, 처음 한 번은 덮어쓰고 그 뒤로는 빈 값만 채움).
(function () {
  try {
    var hs0 = location.hash ? location.hash.slice(1) : '';
    if (/(^|&)kwmig=/.test(hs0)) {
      var q0 = new URLSearchParams(hs0), raw0 = q0.get('kwmig'), orig0 = q0.get('kwh') || '';
      history.replaceState(null, '', location.pathname + location.search + (orig0 ? '#' + orig0 : ''));
      if ((document.referrer || '').indexOf('https://june1579-cmd.github.io/') === 0) {
        var m0 = JSON.parse(raw0);
        if (m0 && m0.v === 1 && m0.d && typeof m0.d === 'object') {
          var first0 = !localStorage.getItem('kw:mig'), changed0 = 0;
          Object.keys(m0.d).forEach(function (k) {
            var v = m0.d[k]; if (typeof v !== 'string' || k.indexOf('kw:') === 0) return;
            if ((first0 || localStorage.getItem(k) === null) && localStorage.getItem(k) !== v) { localStorage.setItem(k, v); changed0++; }
          });
          localStorage.setItem('kw:mig', String(Date.now()));
          if (changed0 && !document.getElementById('webnav')) { location.reload(); return; }   // 판이 옛 설정 없이 이미 그렸으므로 한 번 다시 열기
        }
      }
    }
  } catch (e) { }
})();
(function () {
  if (document.getElementById('webnav')) return;
  var BASE = (function () {
    return location.pathname.indexOf('/kospi-dashboard/') === 0 && /^https?:$/.test(location.protocol) ? location.origin + '/kospi-dashboard/' : 'https://kospi-web.june1579.workers.dev/kospi-dashboard/';
  })();
  var GATED = /\.workers\.dev$/.test(location.hostname) || (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && location.port === '8787');   // 잠금 관문 주소(시험: wrangler dev 8787)
  var GROUPS = [['m', '시장', 0, '시장'], ['s', '종목', 1, '종목'], ['r', '연구·운영', 1, '연구'], ['a', '보관', 1, '보관']];   // [묶음, 이름, 줄(0 위 · 1 아래), 줄 앞에 설 때 짧은 이름] — 'a' 보관(멈춘 판, 2줄 끝)
  var LINKS = [
    ['verdict/', '통합 결론', 'm'], ['watch/', '관심 100칸', 'm'], ['all/', '한번에 보기', 'm'], ['', '코스피 대시보드', 'm'], ['fo/', '선물옵션', 'm'],
    ['reach/', '장중 도달 확률', 'm'], ['money/', '돈의 흐름', 'm'], ['money-us/', '돈의 흐름(미국)', 'm'], ['vp/', '매물대', 'm'], ['ai/', 'AI 경고판', 'm'],
    ['theme/', '테마 강세', 's'], ['lead/', '태양·그림자', 's'], ['stockpat/', '종목 패턴', 's'], ['samsung/', '삼성전자', 's'], ['stocks/', '방어종목 명단', 's'],
    ['judge/', '예측 검증', 'r'], ['paper/', '모의투자 연구소', 'r'], ['research/', '대시보드 연구소', 'r'], ['datahub/', '자료 수집', 'r'],
    ['ops/', '총괄', 'r'],
    ['lab/', '연구소(11/24 멈춤)', 'a']
  ];
  // 2026-12-14: 한번에 보기(all/) — 판 목록을 밖에서도 읽게 내놓고(window.WEBNAV), 조각 불러오기 스크립트(embed.js)를 모든 판에서 읽는다.
  //   embed.js 가 하는 일: 이 줄의 '담기' 단추(그래프·표·칸을 골라 한번에 보기에 담기) · 한번에 보기의 창 안에서는 고른 조각만 남기기. 못 읽어도 판은 그대로 돈다.
  window.WEBNAV = { BASE: BASE, LINKS: LINKS };
  try {
    var es = document.createElement('script'), cs0 = document.currentScript && document.currentScript.src;
    es.src = (cs0 ? cs0.replace(/webnav\.js.*$/, '') : BASE) + 'embed.js'; es.async = false; es.onerror = function () { es.remove(); };
    document.head.appendChild(es);
  } catch (e) { }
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
    // '검정 배경' 단추(1줄 오른쪽 끝). 페이지의 button 꾸밈이 새어 들어오지 않게 값을 다 정해 둔다.
    + '.webnav .wn-tb{flex:none;display:inline-flex;align-items:center;justify-content:center;gap:5px;box-sizing:border-box;height:auto;margin:0 0 0 2px;padding:4px 11px;'
    + 'background:transparent;color:#e6e8eb;border:1px solid #3a414b;border-radius:999px;font:inherit;line-height:1.3;cursor:pointer;box-shadow:none;'
    + 'text-transform:none;letter-spacing:normal;white-space:nowrap;-webkit-appearance:none;appearance:none}'
    + '.webnav .wn-tb:hover{border-color:#8a93a0}'
    + '.webnav .wn-tb[aria-pressed="true"]{background:#3a414b;border-color:#c9cfd6}'
    + '.webnav .wn-tb svg{width:13px;height:13px;flex:none;display:block}'
    + '.webnav a.wn-tb.wn-lk::after{content:none}'
    + '@media print{.webnav .wn-tb{display:none!important}}'
    + '@media (max-width:600px){.webnav{padding:6px 10px;gap:5px}.webnav a{padding:3px 10px}.webnav .wn-tb{padding:3px 9px}.webnav .wn-tb .wn-t2{display:none}}'
    + 'html.has-webnav .webnav-page{display:none!important}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  // 검정 배경: 저장값을 먼저 넣는다(각 판 <head> 한 줄이 이미 넣었으면 그대로). 같은 날 잠깐 있던 밝기 막대 값은 지운다.
  var TH_KEY = 'webnav-theme', TH_WATCH = 'watch:theme', html = document.documentElement;
  function thOk(t) { return t === 'dark' || t === 'light'; }
  function thRead() { try { var t = localStorage.getItem(TH_KEY); if (thOk(t)) return t; t = localStorage.getItem(TH_WATCH); return thOk(t) ? t : null; } catch (e) { return null; } }
  function thSave(t) { try { if (localStorage.getItem(TH_KEY) !== t) localStorage.setItem(TH_KEY, t); if (localStorage.getItem(TH_WATCH) !== t) localStorage.setItem(TH_WATCH, t); } catch (e) { /* 저장 못 하면 이 창에서만 */ } }
  function thCur() { var t = html.getAttribute('data-theme'); if (thOk(t)) return t; try { return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; } catch (e) { return 'light'; } }
  function thSet(t) {
    if (!thOk(t) || html.getAttribute('data-theme') === t) return;
    var own = document.getElementById('b-theme');   // 관심 100칸: 그 판 단추로 바꿔야 그래프까지 다시 그린다
    if (own && thCur() !== t) { try { own.click(); } catch (e) { } if (html.getAttribute('data-theme') === t) return; }
    html.setAttribute('data-theme', t);
  }
  // 바뀐 배경색을 휴대폰 주소창·상태줄 색(theme-color)에도
  function thColor() {
    (window.requestAnimationFrame || setTimeout)(function () {
      var bg = '', els = [document.body, html];
      for (var k = 0; k < els.length && !bg; k++) { var c = getComputedStyle(els[k]).backgroundColor; if (c && c !== 'transparent' && !/,\s*0\)$/.test(c)) bg = c; }
      if (!bg) return;
      var ms = document.querySelectorAll('meta[name="theme-color"]');
      if (!ms.length) { var m = document.createElement('meta'); m.setAttribute('name', 'theme-color'); document.head.appendChild(m); ms = [m]; }
      for (var j = 0; j < ms.length; j++) ms[j].setAttribute('content', bg);
    });
  }
  try { localStorage.removeItem('webnav-brightness'); } catch (e) { }
  var saved = thRead();
  if (saved) { thSet(saved); thSave(saved); }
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
  // '검정 배경' 단추: 1줄(없으면 첫 줄) 오른쪽 끝 = 화면 위 오른쪽. 눌린 모양(aria-pressed)이면 검정 배경.
  var MOON = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" fill="currentColor"/></svg>';
  var tb = document.createElement('button'); tb.type = 'button'; tb.className = 'wn-tb'; tb.setAttribute('aria-label', '검정 배경');
  tb.innerHTML = MOON + '<span>검정<span class="wn-t2"> 배경</span></span>';
  (rows[0] || rows.filter(Boolean)[0]).appendChild(tb);
  function thUI() { var on = thCur() === 'dark'; tb.setAttribute('aria-pressed', on ? 'true' : 'false'); tb.title = on ? '검정 배경 끄기(밝은 배경으로)' : '검정 배경 켜기'; }
  thUI();
  tb.addEventListener('click', function () { thSet(thCur() === 'dark' ? 'light' : 'dark'); });
  // 2026-12-16: '잠그기' 단추(잠금 관문 주소에서만) — 이 기기의 로그인을 지우고 잠금 화면으로. 다른 기기는 그대로.
  if (GATED && window.top === window.self) {
    var lb = document.createElement('a'); lb.className = 'wn-tb wn-lk'; lb.href = '/__logout'; lb.setAttribute('aria-label', '잠그기');
    lb.title = '잠그기 — 이 기기에서 로그아웃(다시 열 때 비밀번호)';
    lb.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><rect x="5" y="10.5" width="14" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg><span class="wn-t2">잠그기</span>';
    tb.parentNode.appendChild(lb);
  }
  // 판이 직접 바꿔도(관심 100칸 '밝기' 단추) 알아채 저장·단추 모양·주소창 색을 맞춘다
  if (window.MutationObserver) new MutationObserver(function () { var t = html.getAttribute('data-theme'); if (thOk(t)) thSave(t); thUI(); thColor(); }).observe(html, { attributes: true, attributeFilter: ['data-theme'] });
  window.addEventListener('storage', function (e) { if (e.key === TH_KEY || e.key === null) { var t = thRead(); if (t) thSet(t); } });   // 다른 창에서 바꾸면 여기도
  try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', thUI); } catch (e) { }   // 저장값이 없을 때 기기 설정이 바뀌면 단추 모양도
  if (saved) thColor();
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

  // 2026-12-16: TOP 단추(사용자 "Top 버튼 만들기, 어디서든 맨위로 갈수있는") — 화면 오른쪽 아래. 조금 내려가면 나타나고, 누르면 맨 위로.
  //   창 전체가 아니라 안쪽 상자가 길게 밀리는 판이면 그 상자도 같이 맨 위로. 판 안에 들어간 작은 창(iframe: 한번에 보기 조각 · 관심 100칸 속 통합 결론)에는 만들지 않는다.
  //   코스피 대시보드의 옛 '↑'(mobile.js .rv-top)는 웹판에서는 숨겨 이 단추 하나만 둔다(claude.ai 대시보드에서는 그대로).
  //   돈의 흐름 '화면 크기'(#zctl)처럼 오른쪽 아래에 판 단추가 있으면 그 위로 비켜 선다. 판의 떠 있는 창(z-index 30 이상)보다는 아래.
  var topWin = (function () { try { return window.top === window.self; } catch (e) { return false; } })();
  if (topWin && !document.getElementById('wn-top')) {
    var tcss = '.wn-top{position:fixed;right:calc(14px + env(safe-area-inset-right,0px));bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:25;'
      + 'width:48px;height:48px;box-sizing:border-box;margin:0;padding:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;'
      + 'background:rgba(27,31,36,.94);color:#e6e8eb;border:1px solid rgba(255,255,255,.24);border-radius:50%;box-shadow:0 4px 14px rgba(0,0,0,.35);cursor:pointer;'
      + 'font:700 10px/1 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;letter-spacing:.04em;text-transform:none;'
      + '-webkit-appearance:none;appearance:none;-webkit-tap-highlight-color:transparent;'
      + 'opacity:0;visibility:hidden;transform:translateY(8px);transition:opacity .18s,transform .18s,visibility 0s linear .18s}'
      + '.wn-top.wn-show{opacity:1;visibility:visible;transform:none;transition:opacity .18s,transform .18s,visibility 0s}'
      + '.wn-top:hover{border-color:rgba(255,255,255,.5)}'
      + '.wn-top:focus-visible{outline:2px solid #8ab4ff;outline-offset:2px}'
      + '.wn-top svg{width:18px;height:18px;display:block;flex:none}'
      + 'html.has-webnav .rv-top{display:none!important}'
      + 'html.emb .wn-top{display:none!important}'
      + '@media print{.wn-top{display:none!important}}';
    var st2 = document.createElement('style'); st2.textContent = tcss; document.head.appendChild(st2);
    var up = document.createElement('button'); up.type = 'button'; up.className = 'wn-top'; up.id = 'wn-top';
    up.setAttribute('aria-label', '맨 위로'); up.title = '맨 위로';
    up.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 14.5l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg><span>TOP</span>';
    document.body.appendChild(up);
    var inner = null;   // 창 대신 길게 밀리는 안쪽 상자(있으면)
    function scY() { var y = window.pageYOffset || html.scrollTop || document.body.scrollTop || 0; if (inner && inner.isConnected) y = Math.max(y, inner.scrollTop); return y; }
    function upShow() { up.classList.toggle('wn-show', scY() > Math.max(300, window.innerHeight * 0.6)); }
    function upPlace() {
      var b = 0, z = document.getElementById('zctl');
      if (z && z.getClientRects().length) { var r = z.getBoundingClientRect(); if (r.right > window.innerWidth - 90 && r.bottom > window.innerHeight - 160) b = Math.round(window.innerHeight - r.top) + 10; }
      up.style.bottom = b ? b + 'px' : '';
    }
    document.addEventListener('scroll', function (e) {
      var t = e.target;
      if (t && t.nodeType === 1 && t !== html && t !== document.body && !nav.contains(t) && t.clientHeight > window.innerHeight * 0.5 && t.scrollHeight > t.clientHeight + 40) inner = t;
      upShow();
    }, { capture: true, passive: true });
    up.addEventListener('click', function () {
      var sm = true; try { sm = !matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { }
      var opt = 'scrollBehavior' in html.style;
      function go(el) {
        if (el === window) { if (opt) window.scrollTo({ top: 0, behavior: sm ? 'smooth' : 'auto' }); else window.scrollTo(0, 0); return; }
        if (opt && el.scrollTo) el.scrollTo({ top: 0, behavior: sm ? 'smooth' : 'auto' }); else el.scrollTop = 0;
      }
      go(window);
      if (inner && inner.isConnected && inner.scrollTop > 0) go(inner);
    });
    window.addEventListener('resize', function () { upPlace(); upShow(); });
    window.addEventListener('load', function () { upPlace(); upShow(); setTimeout(upPlace, 1500); });
    upPlace(); upShow();
  }
})();
