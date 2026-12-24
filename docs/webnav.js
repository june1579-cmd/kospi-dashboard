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

// 2026-12-24: 알림함 — '알림' 단추 + 정리된 창(사용자 "카카오톡으로 오는 모든 메세지를 웹판 오른쪽 상단에 알림 버튼을 만들고 정리된 창이 뜨도록").
//   카카오톡으로 가던 글은 이제 모두 잠금 관문의 알림함(/__gate/inbox — web-gate/worker.js, 넣는 쪽은 kakao_send.py)에 쌓인다.
//   단추: 1줄 오른쪽(검정 배경 단추 앞). 안 읽은 수를 숫자로(멈춤·위험이 섞여 있으면 빨강). 창을 열면 읽은 것으로 친다(기기마다 따로 — localStorage 'wn:inbox:seen').
//   창: 종류 단추(전체·멈춤·위험·모의투자·목표가·감시·수리·운영·승인·검증·연구·판 소식) + 판 고르기 + '카톡으로 간 것만' + 글에서 찾기, 날짜별로 묶어 새 글이 위.
//       글마다 시각(한국 시각)·판 이름·세부 종류·카톡 표시·그 판 열기. PC 는 단추 아래 뜨는 창, 휴대폰(640px 아래)은 화면 가득.
//   읽기: 열 때 최근 150통(더 보기 500통), 닫혀 있을 때는 3분마다 새 글 수만(화면이 보일 때만 · 여러 창이 2분 안에는 한 번만 묻게 localStorage 'wn:inbox:head').
//   잠금 관문 주소에서만 만든다(로그인 쿠키로 읽음). 판 안의 작은 창(iframe)·옛 주소에서는 만들지 않는다. 판의 꾸밈이 새어 들어오지 않게 값을 다 정해 둔다. 노랑은 쓰지 않는다.
//   이 블록이 만드는 것: #wn-bell(단추) · #wn-inbox(창, body 끝). 다른 코드와 변수를 나누지 않는다.
(function () {
  var nav = document.getElementById('webnav');
  if (!nav || document.getElementById('wn-bell')) return;
  var topWin = false; try { topWin = window.top === window.self; } catch (e) { }
  var GATED = /\.workers\.dev$/.test(location.hostname) || (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && location.port === '8787');
  if (!topWin || !GATED || !window.fetch) return;
  var API = '/__gate/inbox', K_SEEN = 'wn:inbox:seen', K_HEAD = 'wn:inbox:head';
  var GATE_O = 'https://kospi-web.june1579.workers.dev', OLD_O = 'https://june1579-cmd.github.io';
  var html = document.documentElement;
  var KIND = { halt: '멈춤·위험', paper: '모의투자', hit: '목표가', watch: '감시·수리', ops: '운영·승인', judge: '예측 검증', lab: '연구소', board: '판 소식', etc: '그 밖' };
  var TABS = [['all', '전체'], ['halt', '멈춤·위험'], ['paper', '모의투자'], ['hit', '목표가'], ['watch', '감시·수리'], ['ops', '운영·승인'], ['study', '검증·연구'], ['board', '판 소식']];
  var TAB_OF = { halt: 'halt', paper: 'paper', hit: 'hit', watch: 'watch', ops: 'ops', judge: 'study', lab: 'study', board: 'board', etc: 'board' };
  var SUB = { 'halt:stop': '수집 멈춤', 'halt:stuck': '해결 못 함', 'halt:risk': '멈출 위험', 'halt:ok': '해결', 'halt:note': '알림 규칙', 'paper:pass': '통과', 'paper:daily': '매일 결과',
    'watch:watch': '감시', 'watch:ok': '감시 해결', 'watch:auto': '자동 복구', 'watch:repair': '수리', 'ops:daily': '매일 점검', 'ops:approve': '승인 필요' };
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { } }
  function seen() { var n = +lsGet(K_SEEN); return n > 0 ? n : 0; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function kd(t) { var d = new Date(t + 324e5); return { m: d.getUTCMonth() + 1, d: d.getUTCDate(), w: '일월화수목금토'.charAt(d.getUTCDay()), hm: ('0' + d.getUTCHours()).slice(-2) + ':' + ('0' + d.getUTCMinutes()).slice(-2), key: d.toISOString().slice(0, 10) }; }
  function light() { var t = html.getAttribute('data-theme'); if (t === 'light') return true; if (t === 'dark') return false; try { return !matchMedia('(prefers-color-scheme: dark)').matches; } catch (e) { return true; } }
  function linkOf(u) {
    if (typeof u !== 'string' || u.indexOf('https://') !== 0) return null;
    if (u.indexOf(OLD_O + '/kospi-dashboard/') === 0) u = GATE_O + u.slice(OLD_O.length);
    if (u.indexOf(GATE_O + '/') === 0) return { href: location.origin + u.slice(GATE_O.length), ext: false };   // 지금 연 주소 기준
    return { href: u, ext: true };
  }

  var FONT = '-apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif';
  var css = ''
    + '.webnav .wn-bell{position:relative;gap:5px}'
    + '.webnav .wn-bell .wn-bd{display:inline-block;min-width:17px;height:17px;box-sizing:border-box;padding:0 5px;border-radius:9px;background:#3d7bf0;color:#fff;font:700 11px/17px ' + FONT + ';text-align:center}'
    + '.webnav .wn-bell .wn-bd.wn-bd-h{background:#e5484d}'
    + '.webnav .wn-bell .wn-bd[hidden]{display:none}'
    + '.wn-ib{--b:#1b1f24;--b2:#252b33;--l:#3a414b;--t:#e6e8eb;--m:#9aa3ad;--a:#8ab4ff;--r:#ff8a80;--rb:rgba(229,72,77,.17);--bb:rgba(76,141,255,.17);--p:#c9b3ff;--pb:rgba(155,120,255,.17);--nb:rgba(138,180,255,.09);'
    + 'position:fixed;z-index:2147482000;right:10px;top:64px;width:470px;max-width:calc(100vw - 20px);max-height:calc(100vh - 76px);display:flex;flex-direction:column;box-sizing:border-box;margin:0;padding:0;'
    + 'background:var(--b);color:var(--t);border:1px solid var(--l);border-radius:14px;box-shadow:0 14px 44px rgba(0,0,0,.5);overflow:hidden;'
    + 'font:400 14px/1.5 ' + FONT + ';text-align:left;letter-spacing:normal;text-transform:none;-webkit-text-size-adjust:100%}'
    + '.wn-ib.wn-ib-lt{--b:#ffffff;--b2:#f1f3f6;--l:#d3d9e0;--t:#1d2430;--m:#5b6573;--a:#1f5fd1;--r:#c62828;--rb:rgba(198,40,40,.09);--bb:rgba(31,95,209,.09);--p:#5b3fc4;--pb:rgba(107,79,216,.1);--nb:rgba(31,95,209,.055);box-shadow:0 14px 44px rgba(20,30,50,.24)}'
    + '.wn-ib[hidden]{display:none}'
    + '.wn-ib *,.wn-ib *::before,.wn-ib *::after{box-sizing:border-box}'
    + '.wn-ib button{all:unset;box-sizing:border-box;cursor:pointer;font:inherit;color:inherit;-webkit-tap-highlight-color:transparent}'
    + '.wn-ib button:focus-visible,.wn-ib a:focus-visible,.wn-ib input:focus-visible,.wn-ib select:focus-visible{outline:2px solid var(--a);outline-offset:1px}'
    + '.wn-ib-h{display:flex;align-items:center;gap:8px;padding:11px 12px 9px 14px;flex:none}'
    + '.wn-ib-h b{font-size:16px;font-weight:700;color:var(--t)}'
    + '.wn-ib-h .wn-ib-c{flex:1 1 auto;min-width:0;color:var(--m);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
    + '.wn-ib .wn-ib-hb{flex:none;display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:32px;padding:0 9px;border:1px solid var(--l);border-radius:9px;color:var(--t);font-size:13px;white-space:nowrap}'
    + '.wn-ib .wn-ib-hb:hover{border-color:var(--m)}'
    + '.wn-ib .wn-ib-hb svg{width:15px;height:15px;display:block}'
    + '.wn-ib-tabs{display:flex;gap:6px;padding:0 12px 9px 14px;overflow-x:auto;flex:none;scrollbar-width:none;-webkit-overflow-scrolling:touch}'
    + '.wn-ib-tabs::-webkit-scrollbar{display:none}'
    + '.wn-ib .wn-ib-tab{flex:none;padding:4px 11px;border:1px solid var(--l);border-radius:999px;color:var(--t);font-size:13px;font-weight:600;white-space:nowrap;line-height:1.35}'
    + '.wn-ib .wn-ib-tab i{font-style:normal;font-weight:500;color:var(--m);margin-left:5px;font-size:12px}'
    + '.wn-ib .wn-ib-tab[aria-selected="true"]{background:var(--t);color:var(--b);border-color:var(--t)}'
    + '.wn-ib .wn-ib-tab[aria-selected="true"] i{color:var(--b);opacity:.7}'
    + '.wn-ib .wn-ib-tab.wn-z{opacity:.5}'
    + '.wn-ib .wn-ib-tab.wn-th:not([aria-selected="true"]){border-color:var(--r);color:var(--r)}'
    + '.wn-ib-tools{display:flex;align-items:center;gap:8px;padding:0 12px 10px 14px;flex:none;flex-wrap:wrap}'
    + '.wn-ib select,.wn-ib input[type="search"]{all:unset;box-sizing:border-box;height:32px;padding:0 10px;border:1px solid var(--l);border-radius:9px;background:var(--b2);color:var(--t);font:400 13px/30px ' + FONT + ';min-width:0}'
    + '.wn-ib select{-webkit-appearance:menulist-button;appearance:auto;display:inline-block;align-items:center;padding:0 6px;flex:0 1 150px;cursor:pointer;line-height:normal;white-space:nowrap}'
    + '.wn-ib select option{color:#1d2430;background:#fff}'
    + '.wn-ib input[type="search"]{flex:1 1 90px;cursor:text;-webkit-appearance:none;appearance:none}'
    + '.wn-ib input[type="search"]::placeholder{color:var(--m);opacity:1}'
    + '.wn-ib label.wn-ib-ck{display:inline-flex;align-items:center;gap:5px;flex:none;margin:0;padding:0;color:var(--t);font:400 13px/1.3 ' + FONT + ';cursor:pointer;white-space:nowrap}'
    + '.wn-ib label.wn-ib-ck input{all:unset;box-sizing:border-box;-webkit-appearance:checkbox;appearance:auto;width:15px;height:15px;margin:0;cursor:pointer}'
    + '.wn-ib-list{flex:1 1 auto;min-height:120px;overflow-y:auto;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;border-top:1px solid var(--l);padding:0 0 6px}'
    + '.wn-ib-day{position:sticky;top:0;z-index:1;margin:0;padding:6px 14px 5px;background:var(--b2);color:var(--m);font-size:12.5px;font-weight:600;border-bottom:1px solid var(--l)}'
    + '.wn-ib-day i{font-style:normal;font-weight:400;margin-left:6px}'
    + '.wn-ii{position:relative;margin:0;padding:9px 14px 10px 17px;border-bottom:1px solid var(--l)}'
    + '.wn-ii.wn-new{background:var(--nb)}'
    + '.wn-ii.wn-new::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--a)}'
    + '.wn-ii.wn-k-halt.wn-new::before{background:var(--r)}'
    + '.wn-im{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 4px;font-size:12.5px;color:var(--m);line-height:1.4}'
    + '.wn-im .wn-tm{font-variant-numeric:tabular-nums;color:var(--m);font-weight:600}'
    + '.wn-im .wn-sy{color:var(--t);font-weight:600}'
    + '.wn-im .wn-kd{padding:0 7px;border-radius:999px;border:1px solid var(--l);color:var(--m);font-size:12px;line-height:18px;white-space:nowrap}'
    + '.wn-k-halt .wn-im .wn-kd{border-color:transparent;background:var(--rb);color:var(--r);font-weight:600}'
    + '.wn-k-paper .wn-im .wn-kd.wn-s{border-color:transparent;background:var(--bb);color:var(--a);font-weight:600}'
    + '.wn-k-hit .wn-im .wn-kd{border-color:transparent;background:var(--pb);color:var(--p);font-weight:600}'
    + '.wn-im .wn-kk{padding:0 7px;border-radius:999px;background:var(--t);color:var(--b);font-size:11.5px;font-weight:700;line-height:18px;white-space:nowrap}'
    + '.wn-im .wn-kk.wn-kf{background:transparent;color:var(--r);border:1px solid var(--r);font-weight:600}'
    + '.wn-im .wn-nw{color:var(--a);font-size:11.5px;font-weight:700}'
    + '.wn-im .wn-xx{padding:0 7px;border-radius:999px;border:1px solid var(--m);color:var(--m);font-size:11.5px;font-weight:600;line-height:18px;white-space:nowrap}'
    + '.wn-ii.wn-x .wn-tx{opacity:.55;text-decoration:line-through}.wn-ii.wn-x .wn-kd,.wn-ii.wn-x .wn-kk{opacity:.55}'
    + '.wn-ib .wn-im a.wn-go{margin-left:auto;color:var(--a);text-decoration:none;font-size:12.5px;font-weight:600;white-space:nowrap;border:0;padding:2px 0 2px 6px;background:none}'
    + '.wn-ib .wn-im a.wn-go:hover{text-decoration:underline}'
    + '.wn-tx{margin:0;padding:0;color:var(--t);font-size:14px;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word}'
    + '.wn-tx.wn-cl{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:6;overflow:hidden}'
    + '.wn-ib .wn-mo{margin-top:3px;color:var(--a);font-size:12.5px;font-weight:600}'
    + '.wn-ib-e{padding:26px 16px;text-align:center;color:var(--m);font-size:14px}'
    + '.wn-ib-f{flex:none;display:flex;align-items:center;gap:8px;padding:8px 14px calc(9px + env(safe-area-inset-bottom,0px));border-top:1px solid var(--l);color:var(--m);font-size:12px;line-height:1.45}'
    + '.wn-ib-f span{flex:1 1 auto;min-width:0}'
    + '@media (max-width:640px){.wn-ib{left:0;right:0;top:0!important;bottom:0;width:auto;max-width:none;max-height:none!important;border:0;border-radius:0}'
    + '.wn-ib-h{padding-top:calc(11px + env(safe-area-inset-top,0px))}.wn-ib .wn-ib-hb{height:36px;min-width:38px}.wn-ib-tools{flex-wrap:nowrap;gap:7px}.wn-ib select{flex:0 1 112px;height:36px;font-size:15px}.wn-ib input[type="search"]{height:36px;font-size:16px;line-height:34px}.wn-ib .wn-ib-tab{padding:6px 12px}.wn-tx{font-size:15px}}'
    + '@media print{.wn-ib,.webnav .wn-bell{display:none!important}}'
    + 'html.emb .wn-ib{display:none!important}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  // 단추
  var first = nav.querySelector('.wn-tb');
  if (!first) return;
  var bell = document.createElement('button'); bell.type = 'button'; bell.id = 'wn-bell'; bell.className = 'wn-tb wn-bell';
  bell.setAttribute('aria-label', '알림'); bell.setAttribute('aria-haspopup', 'dialog'); bell.setAttribute('aria-expanded', 'false'); bell.title = '알림 — 카카오톡으로 가던 글이 여기 모입니다';
  bell.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 3.2a5.6 5.6 0 0 0-5.6 5.6v3.5L4.6 15.6a.9.9 0 0 0 .8 1.3h13.2a.9.9 0 0 0 .8-1.3l-1.8-3.3V8.8A5.6 5.6 0 0 0 12 3.2z" fill="currentColor"/><path d="M9.6 18.6a2.5 2.5 0 0 0 4.8 0" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>'
    + '<span class="wn-t2">알림</span><span class="wn-bd" hidden></span>';
  var bd = bell.lastChild;
  var tb0 = nav.querySelector('.wn-tb:not(#emb-pick-btn)') || first;   // '담기' 단추(embed.js)가 먼저 들어와 있어도 그 뒤, 검정 배경 단추 앞
  tb0.parentNode.insertBefore(bell, tb0);

  // 창
  var box = document.createElement('div'); box.id = 'wn-inbox'; box.className = 'wn-ib'; box.hidden = true;
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', '알림'); box.tabIndex = -1;
  document.body.appendChild(box);

  var S = { open: false, items: [], total: 0, more: false, loading: false, err: '', seen0: 0, kind: 'all', sys: '', kk: false, q: '', n: 150, ex: {} };

  function badge(n, halt) {
    n = +n || 0;
    bd.hidden = !(n > 0); bd.textContent = n > 99 ? '99+' : String(n);
    bd.className = 'wn-bd' + (halt > 0 ? ' wn-bd-h' : '');
    bell.title = n > 0 ? '알림 — 새 글 ' + n + '통' + (halt > 0 ? '(멈춤·위험 ' + halt + ')' : '') : '알림 — 카카오톡으로 가던 글이 여기 모입니다';
    bell.setAttribute('aria-label', n > 0 ? '알림, 새 글 ' + n + '통' : '알림');
  }
  function headCache() { try { var c = JSON.parse(lsGet(K_HEAD) || 'null'); return c && typeof c === 'object' ? c : null; } catch (e) { return null; } }
  function head(force) {
    if (S.open) return;
    var s = seen(), c = headCache(), now = Date.now();
    if (!force && c && c.since === s && now - c.at < 120000) { badge(c.n, c.halt); return; }
    fetch(API + '?head=1&since=' + s, { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.ok) return;
      lsSet(K_HEAD, JSON.stringify({ at: Date.now(), since: s, n: j.n, halt: j.halt, last: j.last }));
      if (!S.open) badge(j.n, j.halt);
    }).catch(function () { });
  }

  function match(it, skipKind) {
    if (!skipKind && S.kind !== 'all' && TAB_OF[it.kind] !== S.kind) return false;
    if (S.sys && it.sys !== S.sys) return false;
    if (S.kk && !(it.k === 1 || it.k === 2)) return false;
    if (S.q) { var q = S.q.toLowerCase(); if ((it.text + ' ' + it.sys).toLowerCase().indexOf(q) < 0) return false; }
    return true;
  }
  function draw() {
    var its = S.items, i, it;
    var cnt = { all: 0 }, newc = { all: 0 }, sysc = {}, sysOrder = [];
    for (i = 0; i < its.length; i++) {
      it = its[i];
      if (!sysc[it.sys]) { sysc[it.sys] = 0; sysOrder.push(it.sys); }
      sysc[it.sys]++;
      if (!match(it, true)) continue;
      var tb = TAB_OF[it.kind] || 'board';
      cnt.all++; cnt[tb] = (cnt[tb] || 0) + 1;
      if (it.t > S.seen0 && it.x !== 1) { newc.all++; newc[tb] = (newc[tb] || 0) + 1; }   // 거둔 글(잘못 나간 알림)은 새 글로 세지 않는다
    }
    sysOrder.sort(function (a, b) { return sysc[b] - sysc[a] || (a < b ? -1 : 1); });
    var h = '<div class="wn-ib-h"><b>알림</b><span class="wn-ib-c">' + (S.loading && !its.length ? '불러오는 중…' : (newc.all ? '새 글 ' + newc.all + ' · ' : '') + '모두 ' + its.length + '통' + (S.more ? '(최근 것만)' : '')) + '</span>'
      + '<button type="button" class="wn-ib-hb" data-a="reload" title="새로 고침" aria-label="새로 고침"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4h-4" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg></button>'
      + '<button type="button" class="wn-ib-hb" data-a="close" aria-label="닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"/></svg></button></div>';
    h += '<div class="wn-ib-tabs" role="tablist" aria-label="종류">';
    for (i = 0; i < TABS.length; i++) {
      var k = TABS[i][0], c = cnt[k] || 0;
      h += '<button type="button" role="tab" class="wn-ib-tab' + (c ? '' : ' wn-z') + (k === 'halt' && (newc.halt || 0) > 0 ? ' wn-th' : '') + '" data-k="' + k + '" aria-selected="' + (S.kind === k ? 'true' : 'false') + '">' + TABS[i][1] + '<i>' + c + '</i></button>';
    }
    h += '</div><div class="wn-ib-tools"><select data-f="sys" aria-label="판 고르기"><option value="">모든 판</option>';
    for (i = 0; i < sysOrder.length; i++) h += '<option value="' + esc(sysOrder[i]) + '"' + (S.sys === sysOrder[i] ? ' selected' : '') + '>' + esc(sysOrder[i]) + ' ' + sysc[sysOrder[i]] + '</option>';
    h += '</select><label class="wn-ib-ck"><input type="checkbox" data-f="kk"' + (S.kk ? ' checked' : '') + '>카톡 간 것만</label>'
      + '<input type="search" data-f="q" placeholder="글에서 찾기" aria-label="글에서 찾기" value="' + esc(S.q) + '" autocomplete="off"></div>';
    h += '<div class="wn-ib-list" tabindex="-1">';
    var shown = 0, day = '', today = kd(Date.now()).key, yest = kd(Date.now() - 864e5).key, dayCnt = {};
    for (i = 0; i < its.length; i++) if (match(its[i])) { var kk0 = kd(its[i].t).key; dayCnt[kk0] = (dayCnt[kk0] || 0) + 1; }
    for (i = 0; i < its.length; i++) {
      it = its[i]; if (!match(it)) continue;
      var d = kd(it.t);
      if (d.key !== day) {
        day = d.key;
        h += '<div class="wn-ib-day">' + (day === today ? '오늘 · ' : day === yest ? '어제 · ' : '') + d.m + '/' + d.d + '(' + d.w + ')<i>' + dayCnt[day] + '통</i></div>';
      }
      shown++;
      var gone = it.x === 1, sub = SUB[it.kind + ':' + it.sub] || '', lk = linkOf(it.link), isNew = it.t > S.seen0 && !gone;
      var long = it.text.length > 330 || it.text.split('\n').length > 6, open = !!S.ex[it.id];
      h += '<div class="wn-ii wn-k-' + esc(gone ? 'etc' : it.kind) + (isNew ? ' wn-new' : '') + (gone ? ' wn-x' : '') + '"><div class="wn-im"><span class="wn-tm">' + d.hm + '</span><span class="wn-sy">' + esc(it.sys) + '</span>'
        + '<span class="wn-kd' + (sub ? ' wn-s' : '') + '">' + esc(sub || KIND[it.kind] || '그 밖') + '</span>'
        + (it.k === 1 ? '<span class="wn-kk" title="카카오톡으로도 보냄">카톡</span>' : it.k === 2 ? '<span class="wn-kk wn-kf" title="카카오톡으로 보내려 했으나 실패">카톡 실패</span>' : it.k === 3 ? '<span class="wn-kk wn-kf" title="카카오톡 대상이지만 하루 한도로 보내지 않음">카톡 한도</span>' : '')
        + (gone ? '<span class="wn-xx" title="잘못 나간 알림이라 거두었습니다 — 따르지 않아도 됩니다">잘못 나간 알림 · 거둠</span>' : '')
        + (isNew ? '<span class="wn-nw">새 글</span>' : '')
        + (lk ? '<a class="wn-go" href="' + esc(lk.href) + '"' + (lk.ext ? ' target="_blank" rel="noopener noreferrer"' : '') + '>' + (lk.ext ? '자료 열기' : '판 열기') + '</a>' : '')
        + '</div><p class="wn-tx' + (long && !open ? ' wn-cl' : '') + '">' + esc(it.text) + '</p>'
        + (long ? '<button type="button" class="wn-mo" data-a="ex" data-id="' + esc(it.id) + '">' + (open ? '접기' : '더 보기') + '</button>' : '') + '</div>';
    }
    if (!shown) h += '<div class="wn-ib-e">' + (S.loading ? '불러오는 중…' : S.err ? esc(S.err) : its.length ? '고른 조건에 맞는 글이 없습니다.' : '아직 알림이 없습니다.') + '</div>';
    h += '</div><div class="wn-ib-f"><span>카카오톡은 모의투자 통과·매일 결과, 수집 멈춤·해결 못 함·멈출 위험, 직접 켠 목표가만 갑니다. 시각은 한국 시각.</span>'
      + (S.more ? '<button type="button" class="wn-ib-hb" data-a="more">지난 글 더</button>' : '') + '</div>';
    // 다시 그릴 때 찾기 칸의 글자 자리·목록 밀린 자리를 지킨다
    var act = document.activeElement, isQ = act && act.getAttribute && act.getAttribute('data-f') === 'q', pos = isQ ? act.selectionStart : 0;
    var lst = box.querySelector('.wn-ib-list'), sc = lst ? lst.scrollTop : 0, tabs = box.querySelector('.wn-ib-tabs'), tsc = tabs ? tabs.scrollLeft : 0;
    box.className = 'wn-ib' + (light() ? ' wn-ib-lt' : '');
    box.innerHTML = h;
    lst = box.querySelector('.wn-ib-list'); if (lst && draw.keep) lst.scrollTop = sc;
    tabs = box.querySelector('.wn-ib-tabs'); if (tabs) tabs.scrollLeft = tsc;
    if (isQ) { var qi = box.querySelector('[data-f="q"]'); if (qi) { qi.focus(); try { qi.setSelectionRange(pos, pos); } catch (e) { } } }
    draw.keep = false;
  }
  function place() {
    if (window.innerWidth <= 640) { box.style.top = ''; box.style.maxHeight = ''; return; }
    var r = nav.getBoundingClientRect(), top = Math.round(Math.max(8, Math.min(r.bottom + 6, window.innerHeight * 0.3)));
    box.style.top = top + 'px'; box.style.maxHeight = Math.max(260, window.innerHeight - top - 12) + 'px';
  }
  function load(n) {
    S.loading = true; S.err = ''; S.n = n; draw.keep = true; draw();
    fetch(API + '?n=' + n, { credentials: 'same-origin', cache: 'no-store' }).then(function (r) {
      if (r.status === 401) throw new Error('login');
      if (!r.ok) throw new Error('http ' + r.status);
      return r.json();
    }).then(function (j) {
      S.loading = false;
      if (!j || !j.ok || !Array.isArray(j.items)) { S.err = '알림함을 읽지 못했습니다. 잠시 뒤 새로 고침을 눌러 주세요.'; draw.keep = true; draw(); return; }
      S.items = j.items; S.total = j.total || j.items.length; S.more = !!j.more;
      if (j.items.length) { var lt = j.items[0].t; if (lt > seen()) lsSet(K_SEEN, String(lt)); }
      lsSet(K_HEAD, JSON.stringify({ at: Date.now(), since: seen(), n: 0, halt: 0, last: j.items.length ? j.items[0].t : 0 }));
      badge(0, 0); draw.keep = true; draw();
    }).catch(function (e) {
      S.loading = false;
      S.err = e && e.message === 'login' ? '로그인이 끝났습니다. 화면을 새로 고쳐 다시 로그인해 주세요.' : '알림함을 읽지 못했습니다. 잠시 뒤 새로 고침을 눌러 주세요.';
      draw.keep = true; draw();
    });
  }
  function openBox() {
    if (S.open) return;
    S.open = true; S.seen0 = seen(); S.ex = {};
    bell.setAttribute('aria-expanded', 'true'); bell.setAttribute('aria-pressed', 'true');
    box.hidden = false; place(); draw();
    load(150);
    try { box.focus({ preventScroll: true }); } catch (e) { }
  }
  function closeBox(back) {
    if (!S.open) return;
    S.open = false; box.hidden = true;
    bell.setAttribute('aria-expanded', 'false'); bell.removeAttribute('aria-pressed');
    if (back) { try { bell.focus({ preventScroll: true }); } catch (e) { } }
  }
  bell.addEventListener('click', function () { if (S.open) closeBox(false); else openBox(); });
  box.addEventListener('click', function (e) {
    var t = e.target, b = t && t.closest ? t.closest('[data-a],[data-k]') : null;
    if (!b || !box.contains(b)) return;
    var a = b.getAttribute('data-a');
    if (b.hasAttribute('data-k')) { S.kind = b.getAttribute('data-k'); draw(); }
    else if (a === 'close') closeBox(true);
    else if (a === 'reload') load(S.n);
    else if (a === 'more') load(500);
    else if (a === 'ex') { var id = b.getAttribute('data-id'); S.ex[id] = !S.ex[id]; draw.keep = true; draw(); }
  });
  box.addEventListener('change', function (e) {
    var t = e.target, f = t && t.getAttribute && t.getAttribute('data-f');
    if (f === 'sys') { S.sys = t.value; draw(); } else if (f === 'kk') { S.kk = !!t.checked; draw(); }
  });
  box.addEventListener('input', function (e) { var t = e.target; if (t && t.getAttribute && t.getAttribute('data-f') === 'q') { S.q = t.value; draw(); } });
  document.addEventListener('keydown', function (e) { if (S.open && (e.key === 'Escape' || e.key === 'Esc')) { e.stopPropagation(); closeBox(true); } }, true);
  document.addEventListener('pointerdown', function (e) { if (S.open && !box.contains(e.target) && !bell.contains(e.target)) closeBox(false); }, true);
  window.addEventListener('resize', function () { if (S.open) place(); });
  if (window.MutationObserver) new MutationObserver(function () { if (S.open) { draw.keep = true; draw(); } }).observe(html, { attributes: true, attributeFilter: ['data-theme'] });
  window.addEventListener('storage', function (e) { if (e.key === K_HEAD || e.key === K_SEEN) { var c = headCache(); if (c && !S.open && c.since === seen()) badge(c.n, c.halt); } });
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'visible') head(false); });
  setInterval(function () { if (document.visibilityState === 'visible') head(false); }, 180000);
  setTimeout(function () { head(false); }, 1200);
  window.__wnInbox = { open: openBox, close: closeBox, refresh: function () { head(true); } };   // 판이 부를 수 있게(총괄 웹판의 '알림 보기' 등)
})();
