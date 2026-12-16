// 2026-12-14: '한번에 보기'(all/) 용 조각 불러오기 — 사용자 "어떤 대시보드 판이든 그래프던 표 무엇이든 기능 그대로 옮겨 정렬해서 한번에 볼수 있는 대시보드".
//   사용자 선택: 가져오기 = '원본 그대로 불러오기'(원본 판을 창으로 불러 그 조각만 보임 — 기능·실시간이 원본과 같고 원본을 고치면 자동 반영),
//   고르기 = '둘 다'(한번에 보기의 '조각 넣기' + 각 판 메뉴 줄의 '담기' 단추), 배치 저장 = 기기마다 따로(localStorage), 전체 판 대상.
//   이 파일은 webnav.js 가 모든 판에서 읽어 들인다(판 index.html 은 고치지 않는다). 판의 계산·변수는 건드리지 않고 이 파일만의 이름(emb-·data-emb-·__emb)을 쓴다.
//   세 가지 일:
//     ① 보이기(show)  — 한번에 보기의 창(iframe, window.name = 'emb:<조각 id>') 안에서 열리면 그 조각만 남기고 나머지를 숨긴다. 판의 코드는 그대로 돈다(실시간 포함).
//     ② 고르기(pick)  — '담기' 단추를 누르거나 한번에 보기의 '조각 넣기' 창(window.name = 'embpick')에서 열리면, 화면에서 조각을 눌러 고른다.
//     ③ '담기' 단추   — 보통으로 열린 판의 메뉴 줄(검정 배경 단추 옆)에 단추를 붙인다.
//     ①-2 함께 쓰기(stage, 2026-12-16) — 같은 판의 조각이 2개 이상이면 한번에 보기가 그 판을 한 번만 불러(window.name = 'embs:<판>') 조각들을 각자 자리에 놓는다.
//                 조각 수만큼 판을 겹쳐 부르던 것이 느린 원인이었다(아래 stage() 머리말). 원본과 달라질 조각은 ①(따로 창)로 돌려보낸다.
//   조각 주소(locator): 가까운 id 에서 시작해 '태그.첫 클래스:몇 번째' 로 내려간다. data-key(관심 100칸 종목 코드) 같은 값이 있으면 그것으로 찾고,
//   제목 글이 같은 것을 먼저 찾는다(순서가 바뀌어도 같은 조각). 제목(h1~h5)을 고르면 '그 제목부터 다음 같은 급 제목 전까지'가 한 조각.
//   저장: localStorage 'all:layout:v1' = {v:1, items:[{id, p:판 경로, locs:[조각 주소…], title, x, y, w, h, z}]} — 기기마다 따로. 한번에 보기(all/index.html)와 같이 쓴다.
(function () {
  'use strict';
  if (window.__emb) return;
  var LKEY = 'all:layout:v1';
  var W = window.WEBNAV || {};
  var SITE = (function () { var s = document.currentScript && document.currentScript.src; return s ? s.replace(/embed\.js.*$/, '') : (W.BASE || ''); })();
  var PANEL = (function () {
    var u = location.href.split(/[?#]/)[0].replace(/index\.html$/, '');
    if (SITE && u.indexOf(SITE) === 0) return u.slice(SITE.length);
    var m = /\/([a-z0-9_-]+)\/$/i.exec(location.pathname.replace(/index\.html$/, '')); return m ? m[1] + '/' : '';
  })();
  var PNAME = (function () { var n = ''; (W.LINKS || []).forEach(function (l) { if (l[0] === PANEL) n = l[1]; }); return n || document.title || PANEL; })();
  var framed = false; try { framed = window.top !== window.self; } catch (e) { framed = true; }
  var wname = ''; try { wname = String(window.name || ''); } catch (e) { }
  var MODE = framed && wname.indexOf('emb:') === 0 ? 'show' : (framed && wname.indexOf('embs:') === 0 ? 'stage' : (framed && wname === 'embpick' ? 'pick' : 'page'));
  var MUTE = MODE === 'show' && /:m$/.test(wname);                  // 같은 판이 다른 창에서도 돌 때 소리·시스템 알림은 한 창만(한번에 보기가 이름 끝에 ':m' 을 붙여 알려 줌)
  var WID = MODE === 'show' ? wname.slice(4).replace(/:m$/, '') : null;
  var HSEL = 'h1,h2,h3,h4,h5';
  var ATTRS = ['data-key', 'data-code', 'data-id', 'data-k', 'data-sym', 'data-name', 'data-draw', 'data-tab', 'data-sec', 'aria-labelledby', 'data-i'];
  var doc = document, html = doc.documentElement;

  // ───────── 공통: 글·제목·조각 주소 ─────────
  function clip(s, n) { s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n) : s; }
  function ownText(el) { var s = ''; for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 3) s += n.nodeValue; return clip(s, 60); }
  function headText(h) { var s = ownText(h); if (s.length < 2) s = h.textContent; return clip(s, 40); }   // 제목 안의 바뀌는 글(<span>)은 빼고 제자리 글만
  function titleOf(el) {
    if (!el || el.nodeType !== 1) return '';
    if (el.matches(HSEL + ',summary,caption,legend')) return headText(el);
    var al = el.getAttribute('aria-label'); if (al) return clip(al, 40);
    var lb = el.getAttribute('aria-labelledby'), le = lb && doc.getElementById(lb); if (le) return headText(le);
    var h = el.querySelector(HSEL + ',summary,caption,legend'); if (h) return headText(h);
    var p = el.previousElementSibling; if (p && p.matches(HSEL)) return headText(p);
    var tw = doc.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), n, s = '';
    while ((n = tw.nextNode())) { var pe = n.parentElement; if (pe && /^(SCRIPT|STYLE|TITLE|DESC)$/i.test(pe.tagName)) continue; s = clip(n.nodeValue, 30); if (s.length > 1) break; }
    return s;
  }
  function nearHead(el) {
    for (var a = el, d = 0; a && a !== doc.body && d < 4; a = a.parentElement, d++)
      for (var p = a.previousElementSibling; p; p = p.previousElementSibling) if (p.matches('h2,h3,h4,h5')) { var t = headText(p); if (t && t !== PNAME) return t; }
    return '';
  }
  function showTitle(el) {                                          // 창 제목 줄에 쓸 이름
    if (!el || el.nodeType !== 1) return '';
    if (el.matches(HSEL + ',summary,caption,legend')) return headText(el);
    var al = el.getAttribute('aria-label'); if (al) return clip(al, 40);
    var lb = el.getAttribute('aria-labelledby'), le = lb && doc.getElementById(lb); if (le) return headText(le);
    var h = el.querySelector(HSEL + ',summary,caption,legend'); if (h) return headText(h);
    var own = titleOf(el), nh = nearHead(el), lab = own.length >= 2 && own.length <= 24 && (own.match(/[A-Za-z가-힣]/g) || []).length >= 2;
    if (nh && lab && own !== nh) return clip(nh, 28) + ' — ' + own;
    return nh || own;
  }
  function firstClass(el) { var c = el.classList && el.classList.length ? el.classList[0] : ''; return c && /^[A-Za-z_][\w-]*$/.test(c) ? c : ''; }
  function goodId(el) { var id = el.id; if (!id || /^emb-/.test(id)) return false; try { return doc.querySelectorAll('#' + CSS.escape(id)).length === 1; } catch (e) { return false; } }
  function stepOf(el) {
    var p = el.parentElement, cls = firstClass(el), st = { g: el.tagName.toLowerCase() }, same = [], tags = [];
    for (var i = 0; i < p.children.length; i++) { var c = p.children[i]; if (c.tagName !== el.tagName) continue; tags.push(c); if (!cls || c.classList.contains(cls)) same.push(c); }
    if (cls) st.c = cls;
    st.n = same.indexOf(el); st.m = tags.indexOf(el);
    for (var k = 0; k < ATTRS.length; k++) { var v = el.getAttribute(ATTRS[k]); if (v) { st.a = [ATTRS[k], v]; break; } }
    if (same.length > 1 && !(st.a && st.a[0] !== 'data-i')) { var t = titleOf(el); if (t) st.x = t; }
    return st;
  }
  function locate(el, kind) {
    var steps = [], a = el;
    while (a && a !== doc.body && a !== html && !goodId(a)) { steps.unshift(stepOf(a)); a = a.parentElement; }
    var L = { k: kind === 'h' ? 'h' : 'e', s: steps, t: showTitle(el) };
    if (a && a !== doc.body && a !== html) L.i = a.id;
    return L;
  }
  function resolveEl(L) {
    var cur = L.i ? doc.getElementById(L.i) : doc.body; if (!cur) return null;
    for (var j = 0; j < (L.s || []).length; j++) {
      var st = L.s[j], same = [], tags = [], hit = null, i;
      for (i = 0; i < cur.children.length; i++) { var c = cur.children[i]; if (c.tagName.toLowerCase() !== st.g) continue; tags.push(c); if (!st.c || c.classList.contains(st.c)) same.push(c); }
      if (st.a) {
        for (i = 0; i < tags.length && !hit; i++) if (tags[i].getAttribute(st.a[0]) === st.a[1]) hit = tags[i];
        if (!hit && st.a[0] !== 'data-i') return null;          // 이름표(종목 코드 등)로 고른 조각은 자리로 대신 찾지 않는다 — 다른 종목이 보이면 안 되므로
      }
      if (!hit && st.x) { var m = same.filter(function (c2) { return titleOf(c2) === st.x; }); if (m.length === 1) hit = m[0]; }
      if (!hit) hit = same.length ? same[st.n] : tags[st.m];
      if (!hit) return null;
      cur = hit;
    }
    return cur;
  }
  function headLevel(el) { var m = /^H([1-5])$/.exec(el.tagName); return m ? +m[1] : 0; }
  function rangeOf(h) {                      // 제목 조각 = 제목 + 다음 같은(또는 더 큰) 급 제목 전까지의 형제
    var out = [h], lv = headLevel(h);
    for (var s = h.nextElementSibling; s; s = s.nextElementSibling) { var l2 = headLevel(s); if (l2 && l2 <= lv) break; out.push(s); }
    return out;
  }
  function resolve(L) { var el = resolveEl(L); if (!el) return []; return L.k === 'h' && headLevel(el) ? rangeOf(el) : [el]; }
  function readLayout() { try { var o = JSON.parse(localStorage.getItem(LKEY) || 'null'); if (o && Array.isArray(o.items)) return o; } catch (e) { } return { v: 1, items: [] }; }
  function newId() { return 'w' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function post(msg) { try { window.parent.postMessage(msg, location.origin); } catch (e) { } }
  function addStyle(css) { var st = doc.createElement('style'); st.setAttribute('data-emb', '1'); st.textContent = css; doc.head.appendChild(st); return st; }

  window.__emb = { mode: MODE, panel: PANEL, locate: locate, resolve: resolve, titleOf: titleOf, LKEY: LKEY, blockFrom: function (t) { return blockFrom(t); } };

  // ───────── ① 보이기: 조각만 남기기 ─────────
  function show() {
    var locs = null, state = 'wait', t0 = Date.now(), hidden = [], prev = [], origDisp = new WeakMap(), applying = false, queued = false, lastSig = '', lastH = -1, lastState = '';
    var NOTH = ':not([hidden]):not([style*="display: none"]):not([style*="display:none"])';   // 판이 스스로 숨긴 상자는 억지로 보이게 하지 않는다
    html.classList.add('emb');
    addStyle('html.emb,html.emb body{overflow:auto!important;min-height:0!important;height:auto!important;max-width:none!important}'
      + 'html.emb body{margin:0!important;padding:4px!important;box-sizing:border-box}'
      + 'html.emb #webnav,html.emb .webnav-page,html.emb #zctl,html.emb .rv-top,html.emb #wn-top,[data-emb-x]{display:none!important}'   // 메뉴 줄·판의 떠 있는 단추(돈의 흐름 화면 크기·맨 위로)는 조각 창에서 뺀다
      + '[data-emb-a]{width:auto!important;max-width:none!important;margin:0!important;padding:0!important;min-height:0!important;float:none!important}'   // 길 위의 상자: 폭 제한·여백 풀기
      + '[data-emb-s]' + NOTH + '{display:block!important}'                                                                                        // 조각 하나로 내려가는 상자: 칸 나눔(grid·flex) 풀기
      + '[data-emb-m]' + NOTH + '{display:flex!important}'
      + '[data-emb-m]{flex-wrap:wrap!important;gap:6px!important}'                                                                                 // 조각 여러 개가 든 칸 나눔 상자: 빈칸 없이 이어 놓기
      + '[data-emb-f]{margin-top:0!important}'
      + '[data-emb-m]>[data-emb-i]{flex:1 1 220px!important;min-width:0!important;width:auto!important;max-width:none!important;margin:0!important;grid-area:auto!important}'
      + '[data-emb-t]{width:auto!important;max-width:none!important;margin:0!important;float:none!important;grid-area:auto!important;box-sizing:border-box!important}'
      + 'html.emb-wait body{visibility:hidden!important}'
      + '#emb-note{visibility:visible!important;position:fixed;left:0;right:0;top:0;z-index:2147483000;padding:14px 12px;text-align:center;'
      + 'font:500 13px/1.5 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;color:#8a93a0;background:transparent}');
    function note(txt) {
      var n = doc.getElementById('emb-note');
      if (!txt) { if (n) n.remove(); return; }
      if (!n) { n = doc.createElement('div'); n.id = 'emb-note'; (doc.body || html).appendChild(n); }
      if (n.textContent !== txt) n.textContent = txt;
    }
    var exC = new WeakMap();
    function exempt(c, top) { var v = exC.get(c); if (v === undefined) { v = exempt0(c, top); exC.set(c, v); } return v; }   // 2026-12-16: 판이 바뀔 때마다 형제 전부의 스타일을 다시 묻지 않게 기억
    function exempt0(c, top) {
      var tg = c.tagName;
      if (tg === 'SCRIPT' || tg === 'STYLE' || tg === 'LINK' || tg === 'TEMPLATE' || tg === 'DIALOG' || tg === 'NOSCRIPT' || c.id === 'emb-note') return true;
      var pos = getComputedStyle(c).position;
      if (pos !== 'fixed' && pos !== 'absolute') return false;
      return top || /tip|toast|popover|tooltip/i.test((c.id || '') + ' ' + (typeof c.className === 'string' ? c.className : ''));   // 말풍선·알림은 그대로
    }
    var revealed = false;
    function reveal(t) {                                            // 다른 탭 안에 있어 숨겨진 조각: 그 탭을 여는 단추를 찾아 한 번 누른다(총괄 판의 탭 등)
      for (var a = t; a && a !== doc.body; a = a.parentElement) {
        if (!a.id || !(a.hidden || getComputedStyle(a).display === 'none')) continue;
        var id = a.id, short = id.replace(/^(tab|pane|panel|view|sec)[-_]?/i, ''), sels = ['[aria-controls="' + id + '"]', '[data-tab="' + id + '"]', '[data-tab="' + short + '"]', 'a[href="#' + id + '"]'];
        for (var i = 0; i < sels.length; i++) { var b = null; try { b = doc.querySelector(sels[i]); } catch (e) { } if (b && !a.contains(b)) { try { b.click(); } catch (e2) { } setTimeout(schedule, 60); return; } }
      }
    }
    function commit(want) {                                         // want = [[상자, 표시 이름]…] — 지난번과 견줘 달라진 것만 고친다
      var map = new Map();
      want.forEach(function (w) { if (!map.has(w[0])) map.set(w[0], {}); map.get(w[0])[w[1]] = 1; });
      prev.forEach(function (w) { var s = map.get(w[0]); if (!s || !s[w[1]]) w[0].removeAttribute(w[1]); });
      want.forEach(function (w) { if (!w[0].hasAttribute(w[1])) w[0].setAttribute(w[1], ''); });
      prev = want;
    }
    function apply() {
      queued = false; if (!locs || !doc.body) return;
      applying = true;
      try {
        var targets = [], firsts = [];
        locs.forEach(function (L) { var r = resolve(L); if (r.length) firsts.push(r[0]); r.forEach(function (t) { if (targets.indexOf(t) < 0) targets.push(t); }); });
        if (!targets.length) {
          hidden.forEach(function (e) { e.removeAttribute('data-emb-x'); }); hidden = []; commit([]);
          var late = Date.now() - t0 > 12000;
          state = late ? 'miss' : 'wait'; html.classList.add('emb-wait');
          note(late ? (PANEL === 'watch/' ? '이 칸을 찾지 못했습니다 — 이 기기의 관심 100칸에 이 종목이 들어 있어야 보입니다(관심 100칸에서 칸에 넣어 주세요).' : '이 조각을 찾지 못했습니다 — 원본 판에서 지금 보이지 않거나 판이 바뀌었습니다. 빼고 다시 담아 주세요.') : '조각을 불러오는 중…');
          watch([doc.body]); setTimeout(schedule, late ? 5000 : 700);
          report(); return;
        }
        var keep = new Set(targets), anc = new Set();
        targets.forEach(function (t) { for (var a = t.parentElement; a && a !== doc.body && a !== html; a = a.parentElement) anc.add(a); });
        anc.forEach(function (a) { if (!origDisp.has(a) && !a.hasAttribute('data-emb-s') && !a.hasAttribute('data-emb-m')) origDisp.set(a, getComputedStyle(a).display); });
        // 숨길 것: 조각으로 내려가는 길의 다른 형제들
        var nh = [], parents = [doc.body]; anc.forEach(function (a) { if (!keep.has(a)) parents.push(a); });
        parents.forEach(function (p) {
          for (var i = 0; i < p.children.length; i++) { var c = p.children[i]; if (keep.has(c) || anc.has(c)) continue; if (exempt(c, p === doc.body)) continue; nh.push(c); }
        });
        watch(parents);
        var nhs = new Set(nh);
        hidden.forEach(function (e) { if (!nhs.has(e)) e.removeAttribute('data-emb-x'); });
        nh.forEach(function (e) { if (!e.hasAttribute('data-emb-x')) e.setAttribute('data-emb-x', ''); });
        hidden = nh;
        // 꽉 채우기: 길 위의 상자는 폭 제한·여백을 없애고, 조각은 창 폭에 맞춘다
        var want = [];
        anc.forEach(function (a) {
          if (keep.has(a)) return;                                   // 조각 자신(그 안쪽에 또 다른 조각이 있어도)은 건드리지 않는다
          var kids = []; for (var i = 0; i < a.children.length; i++) { var c = a.children[i]; if (keep.has(c) || anc.has(c)) kids.push(c); }
          want.push([a, 'data-emb-a']);
          if (a.tagName === 'DETAILS' && !a.open) a.open = true;        // 접힌 곳 안의 조각이면 펼친다
          if (kids.length <= 1) { want.push([a, 'data-emb-s']); if (kids.length && keep.has(kids[0])) want.push([kids[0], 'data-emb-t']); return; }
          if (/grid|flex/.test(origDisp.get(a) || '')) { want.push([a, 'data-emb-m']); kids.forEach(function (k) { if (keep.has(k)) want.push([k, 'data-emb-i']); }); }
        });
        firsts.forEach(function (t) { want.push([t, 'data-emb-f']); });
        if (targets.length === 1 && targets[0].parentElement === doc.body) want.push([targets[0], 'data-emb-t']);
        commit(want);
        var allHidden = targets.every(function (t) { return t.getClientRects().length === 0; });
        if (allHidden && !revealed) { revealed = true; reveal(targets[0]); }
        html.classList.remove('emb-wait');
        state = allHidden ? 'hidden' : 'ok';
        note(allHidden ? '원본 판에서 지금은 이 조각이 숨겨져 있습니다(시간대·자료에 따라 다시 보입니다).' : '');
        var sig = targets.length + '|' + nh.length + '|' + want.length;
        if (sig !== lastSig) { lastSig = sig; setTimeout(function () { try { window.dispatchEvent(new Event('resize')); } catch (e) { } }, 30); }   // 폭이 바뀌었으니 판이 그래프를 다시 그리게
        report();
      } finally { applying = false; }
    }
    function schedule() { if (queued) return; queued = true; Promise.resolve().then(apply); }
    // 2026-12-16: 문서 전체가 아니라 '조각으로 내려가는 길'의 자식 바뀜만 지켜본다 — 전에는 판이 실시간으로 무엇을 고치든(조각 안쪽·숨긴 곳 포함) 매번 다시 계산했다
    var mo = null;
    function watch(list) { if (mo) mo.disconnect(); else mo = new MutationObserver(function () { if (!applying) schedule(); }); list.forEach(function (w) { mo.observe(w, { childList: true }); }); }
    function report() {
      var h = Math.ceil(doc.body ? doc.body.scrollHeight : 0);
      if (state === lastState && Math.abs(h - lastH) < 3) return;
      lastState = state; lastH = h;
      post({ type: 'emb-st', id: WID, st: state, h: h });
    }
    function start(item) {
      if (locs || !item || !item.locs) return;
      locs = item.locs;
      schedule();
      if (window.ResizeObserver && doc.body) new ResizeObserver(function () { report(); }).observe(doc.body);
      setInterval(schedule, 3000);                                   // 숨김·다시 보임 같은 느린 변화 확인
    }
    // 조각 안의 보통 링크는 새 창으로(창 안에서 다른 판으로 넘어가 버리지 않게)
    doc.addEventListener('click', function (e) {
      var a = e.target && e.target.closest ? e.target.closest('a[href]') : null; if (!a) return;
      var hf = a.getAttribute('href') || ''; if (!hf || hf.charAt(0) === '#' || /^javascript:/i.test(hf)) return;
      if (!a.target || a.target === '_self') { a.target = '_blank'; a.rel = 'noopener'; }
    }, true);
    window.addEventListener('message', function (e) {
      if (e.origin !== location.origin || !e.data) return;
      if (e.data.type === 'emb-cfg' && e.data.id === WID) start(e.data.item);
    });
    var it = null; readLayout().items.forEach(function (x) { if (x.id === WID) it = x; });
    // 같은 판의 조각이 여러 개면 소리·시스템 알림(관심 100칸 목표가 음성 등)은 첫 조각 창만 낸다 — 창마다 같은 알림이 겹쳐 울리지 않게. 화면 표시는 그대로.
    if (MUTE) {
      try { if (window.speechSynthesis) window.speechSynthesis.speak = function () { }; } catch (e) { }
      try { var NN = function () { }; NN.permission = 'denied'; NN.requestPermission = function () { return Promise.resolve('denied'); }; window.Notification = NN; } catch (e) { }
    }
    if (it) start(it); else { html.classList.add('emb-wait'); post({ type: 'emb-need', id: WID }); }
  }

  // ───────── ①-2 함께 쓰기(stage): 한 판을 한 번만 불러 그 판의 조각 여러 개를 각자 자리에 놓기 ─────────
  // 2026-12-16 사용자 "한번에 보기 느림, 조각담기시 더 느려짐 원인분석 후 수정". 원인(잰 값): 조각 하나마다 원본 판을 통째로 한 번씩 불러, 조각 수만큼 판이 겹쳐 돌았다
  //   (조각 20개 = 문서 30개 · DOM 노드 20만 개 · 실시간 연결 32개, 전부 한 줄기에서 돌아 불러올 때 화면이 멈춤). 조각 수가 아니라 '판 수'만큼만 돌게 바꾼다.
  //   방식: 한번에 보기가 판마다 화면 크기의 투명한 창 하나(window.name = 'embs:<판>')를 격자 아래에 깔고, 이 함수가 그 판 안에서 조각들을
  //   제자리(DOM)는 그대로 둔 채 position:fixed 로 떼어 각 조각 상자의 자리·크기에 놓는다. 나머지는 visibility:hidden(판의 코드는 그대로 돈다 — 실시간 포함).
  //   자리는 한번에 보기가 window.__emb.stage.set([{id, loc, x, y, w, h}])·origin(x, y) 로 직접 알려 준다(같은 출처라 바로 부름 — 끌 때도 따라옴).
  //   원본과 달라질 수 있는 조각은 '따로 창'(예전 방식)으로 돌려보낸다(상태 'solo'): 표·그래프 그림처럼 상자가 될 수 없는 것, 다른 조각 안에 든 것,
  //   고정 위치가 어긋나는 것, 그리고 좁은 화면용 규칙(@media)이 그 폭에서 조각에 걸리는 것(좁은 창에서는 판이 좁은 화면 모양으로 바뀌는데 함께 쓰는 창은 넓으므로).
  function stage() {
    var P = {}, sheet = null, queued = false, applying = false, obs = null, mq = null, mT = 0, modal = false, natW = new WeakMap(), neuN = new WeakMap();
    var TR = /rgba\(.*,\s*0\)|transparent/;
    function readBg() {                                                             // 판 바탕색 — 투명하게 만들기 전 값으로 읽는다(검정 배경을 바꾸면 다시 읽음)
      var had = html.classList.contains('embs'); if (had) html.classList.remove('embs');
      var b = getComputedStyle(doc.body).backgroundColor; if (TR.test(b)) b = getComputedStyle(html).backgroundColor;
      if (had) html.classList.add('embs');
      if (!TR.test(b)) html.style.setProperty('--emb-bg', b);
    }
    readBg();
    html.classList.add('embs');
    new MutationObserver(function () { setTimeout(readBg, 0); }).observe(html, { attributes: true, attributeFilter: ['data-theme'] });
    try { window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { setTimeout(readBg, 0); }); } catch (e) { }
    var stEl = addStyle('html.embs,html.embs body{overflow:hidden!important;background:transparent!important;background-image:none!important}'
      + 'html.embs body{visibility:hidden!important}'
      + '[data-emb-b]{visibility:visible!important;position:fixed!important;margin:0!important;max-width:none!important;max-height:none!important;min-width:0!important;min-height:0!important;'
      + 'overflow:auto!important;box-sizing:border-box!important;z-index:1!important;float:none!important}'
      + '[data-emb-b][data-emb-q]{height:auto!important}'                                           // 내용 높이 잴 때만
      + '[data-emb-g]{background-color:var(--emb-bg,Canvas)!important}'                             // 바탕이 비치는 조각은 판 바탕색으로
      + '[data-emb-n]{transform:none!important;filter:none!important;perspective:none!important;contain:none!important;container-type:normal!important;will-change:auto!important;'
      + 'content-visibility:visible!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}'   // 고정 위치를 가두는 조상 풀기
      + '[data-emb-v],html.embs dialog{visibility:visible!important}'                               // 말풍선·알림·판의 창은 그대로 보이게
      + 'html.embs body *{animation-play-state:paused!important}'                                   // 안 보이는 곳의 깜박임·움직임은 멈춘다(보이지 않아도 화면마다 계산돼 CPU 를 씀)
      + 'html.embs [data-emb-b],html.embs [data-emb-b] *,html.embs [data-emb-v],html.embs [data-emb-v] *,html.embs dialog,html.embs dialog *{animation-play-state:running!important}');
    sheet = stEl.sheet;
    function cssq(id) { return '[data-emb-b="' + id + '"]'; }
    function setRule(p) {
      var s = p.rule.style;
      s.setProperty('left', 'calc(' + p.x + 'px + var(--emb-ox,0px))', 'important'); s.setProperty('top', 'calc(' + p.y + 'px + var(--emb-oy,0px))', 'important');
      s.setProperty('width', p.w + 'px', 'important'); s.setProperty('height', p.h + 'px', 'important');
    }
    function unmark(p) {
      if (p.el) { p.el.removeAttribute('data-emb-b'); p.el.removeAttribute('data-emb-g'); p.el.removeAttribute('data-emb-q'); }
      (p.neu || []).forEach(function (a) { var n = (neuN.get(a) || 1) - 1; neuN.set(a, n); if (n <= 0) a.removeAttribute('data-emb-n'); }); p.neu = null; p.el = null; p.ready = false;   // 같은 조상을 여러 조각이 같이 풀어 쓰므로 세어서 지운다
    }
    function say(p, st, why) {
      if (p.st === st) return;
      p.st = st; post({ type: 'emb-st', id: p.id, st: st, h: 0, why: why || '' });
    }
    // 상자가 될 수 있는 조각인가(자기 안에서 스크롤되는 덩어리)
    function boxable(el) {
      if (/^(TABLE|THEAD|TBODY|TFOOT|TR|TD|TH|SVG|CANVAS|IMG|VIDEO|IFRAME|SELECT|INPUT|BUTTON|A|SPAN|LABEL)$/i.test(el.tagName)) return false;
      var d = getComputedStyle(el).display; return d === 'none' || /^(block|flex|grid|flow-root|list-item|inline-block|inline-flex|inline-grid)$/.test(d);
    }
    // 폭에 따라 바뀌는 규칙 모으기: @media (min/max-width) 와 @container (min/max-width)
    var INH = /^(font|font-size|font-weight|font-family|line-height|letter-spacing|color|text-align|white-space|word-break|font-variant-numeric)$/, cq0 = new WeakMap();
    function conds(t) {
      var c = [], m, re = /(min|max)-(?:width|inline-size)\s*:\s*([\d.]+)(px|em|rem)/g, re2 = /(?:width|inline-size)\s*(<=|>=|<|>)\s*([\d.]+)(px|em|rem)/g;
      while ((m = re.exec(t))) c.push([m[1], parseFloat(m[2]) * (m[3] === 'px' ? 1 : 16)]);
      while ((m = re2.exec(t))) c.push([m[1].charAt(0) === '<' ? 'max' : 'min', parseFloat(m[2]) * (m[3] === 'px' ? 1 : 16)]);
      return c;
    }
    function mqList() {
      if (mq) return mq; mq = [];
      function walk(rules, mc, cq) {
        for (var i = 0; i < rules.length; i++) {
          var r = rules[i];
          if (window.CSSContainerRule && r instanceof CSSContainerRule) walk(r.cssRules, mc, { name: r.containerName || '', c: conds(r.containerQuery || r.conditionText || '') });
          else if (r.type === 4 && r.cssRules) walk(r.cssRules, mc.concat(conds(r.conditionText || (r.media && r.media.mediaText) || '')), cq);   // @media
          else if (r.cssRules && r.type !== 1) walk(r.cssRules, mc, cq);                                                                          // @supports·@layer 등 안쪽
          else if (r.type === 1 && r.selectorText && (mc.length || (cq && cq.c.length))) mq.push({ c: mc, cq: cq && cq.c.length ? cq : null, sel: r.selectorText, inh: [].some.call(r.style, function (n) { return INH.test(n); }) });
        }
      }
      for (var k = 0; k < doc.styleSheets.length; k++) { var sh = doc.styleSheets[k]; if (sh.ownerNode && sh.ownerNode.getAttribute && sh.ownerNode.getAttribute('data-emb')) continue; try { walk(sh.cssRules, [], null); } catch (e) { } }
      return mq;
    }
    function holds(c, x) { for (var i = 0; i < c.length; i++) if (c[i][0] === 'max' ? !(x <= c[i][1]) : !(x >= c[i][1])) return false; return true; }
    function containerOf(t, name) {                                                 // 그 요소가 기준으로 삼는 상자(@container)와 그 원래 폭 — 내가 풀어 둔 상자는 풀기 전 값으로
      for (var a = t.parentElement; a && a !== html; a = a.parentElement) {
        var info = cq0.get(a);
        if (!info) { var cs = getComputedStyle(a); if (cs.containerType && cs.containerType !== 'normal') info = { name: cs.containerName || '', w: a.getBoundingClientRect().width }; }
        if (info && (!name || (' ' + info.name + ' ').indexOf(' ' + name + ' ') >= 0)) return { el: a, w: info.w };
      }
      return null;
    }
    // 이 조각을 함께 쓰는 창에 놓으면 폭별 규칙 때문에 원본과 달라지는가. 'cq' = 지금 이 기기에서 걸려 있는 규칙이 빠짐 · 'mq' = 눌린 조각인데 좁은 화면 모양이 안 됨 · '' = 같음
    function respHit(el, w, squeezed) {
      var vw = window.innerWidth, L = mqList();
      for (var i = 0; i < L.length; i++) {
        var r = L[i];
        try {
          if (r.cq) {
            var t = el.matches(r.sel) ? el : el.querySelector(r.sel); if (!t) continue;
            var c = containerOf(t, r.cq.name); if (!c || c.el === el || el.contains(c.el)) continue;      // 조각 자신·안쪽 상자가 기준이면 어디서나 같다
            if (r.c.length && !holds(r.c, vw)) continue;
            if (holds(r.cq.c, c.w)) return 'cq';                                                          // 조각 바깥 기준 상자는 떼어 놓을 때 풀어야 해서, 지금 걸린 규칙이 빠진다
            if (squeezed && holds(r.cq.c, w)) return 'mq';
          } else if (squeezed && holds(r.c, w) !== holds(r.c, vw)) {
            if (el.matches(r.sel) || el.querySelector(r.sel) || (r.inh && el.parentElement && el.parentElement.closest(r.sel))) return 'mq';
          }
        } catch (e) { }
      }
      return '';
    }
    function fixedTrap(a) {                                                         // 이 조상이 고정 위치를 가두는가
      var cs = getComputedStyle(a);
      return cs.transform !== 'none' || cs.filter !== 'none' || cs.perspective !== 'none' || (cs.contain && cs.contain !== 'none') || (cs.containerType && cs.containerType !== 'normal')
        || /transform|filter|perspective/.test(cs.willChange || '') || (cs.contentVisibility && cs.contentVisibility !== 'visible') || ((cs.backdropFilter || cs.webkitBackdropFilter || 'none') !== 'none');
    }
    // 판 안에서의 원래 폭(떼어 놓기 전, 이 화면 폭 기준). 조각 상자가 이보다 많이 좁으면 '눌린' 것 — 그때만 좁은 화면용 규칙이 필요한지 본다.
    //   (예: 관심 100칸 칸은 원래 폭이 250px 안팎이라 260px 상자에 놓아도 이 기기의 원본과 같은 모양. 총괄의 큰 구역을 300px 상자에 넣으면 눌림 → 좁은 화면 모양이 맞음)
    function natural(el) {
      var v = natW.get(el); if (v !== undefined || !el.getClientRects().length) return v;
      var id = el.getAttribute('data-emb-b'); if (id !== null) el.removeAttribute('data-emb-b');           // 이미 떼어 놓은 조각이면 잠깐 제자리로 돌려 잰다
      v = el.getClientRects().length ? el.getBoundingClientRect().width : undefined;
      if (id !== null) el.setAttribute('data-emb-b', id);
      if (v !== undefined) natW.set(el, v);
      return v;
    }
    function why(loc, w, el) {                                                      // 함께 쓰기를 못 하는 까닭('' = 됨). 한번에 보기도 미리 물어본다(stage.can)
      el = el || resolveEl(loc); if (!el) return '';
      if (!boxable(el)) return 'box';
      var nw = natural(el);
      return respHit(el, w, !!(nw && w < nw * 0.72));
    }
    function floaters() {
      var c = doc.querySelectorAll('[class*="tip"],[id*="tip"],[class*="toast"],[class*="pop"],[class*="menu"],[class*="modal"],[class*="drawer"],.dr,.al-log');
      for (var i = 0; i < c.length; i++) {
        var e = c[i]; if (e.hasAttribute('data-emb-v') || e.closest('[data-emb-b]')) continue;
        var cs = getComputedStyle(e); if (cs.position !== 'fixed' && cs.position !== 'absolute') continue;
        if (cs.position === 'fixed' || cs.display === 'none' || cs.opacity === '0' || !e.firstChild) e.setAttribute('data-emb-v', '');   // 지금 숨어 있다가 뜨는 것·화면에 고정된 것만
      }
      for (var k = doc.body.firstElementChild; k; k = k.nextElementSibling) {       // 이름으로 못 잡은 것: 문서 맨 바깥에 숨어 있다가 뜨는 창(고르기 상자 등)
        if (k.hasAttribute('data-emb-v') || k.hasAttribute('data-emb-b') || /^(SCRIPT|STYLE|LINK|DIALOG|TEMPLATE)$/.test(k.tagName) || /^(webnav|zctl|wn-top)$/.test(k.id) || /^emb-/.test(k.id)) continue;
        var ks = getComputedStyle(k); if ((ks.position === 'fixed' || ks.position === 'absolute') && ks.display === 'none') k.setAttribute('data-emb-v', '');
      }
    }
    function checkModal() {                                                         // 판이 창(dialog)·서랍을 띄웠으면 한번에 보기에 알려 잘라 낸 틀을 푼다
      var on = !!doc.querySelector('dialog[open]');
      if (!on) { var v = doc.querySelectorAll('[data-emb-v]'); for (var i = 0; i < v.length && !on; i++) { var cs = getComputedStyle(v[i]); if (cs.position !== 'fixed' || cs.display === 'none') continue; var r = v[i].getBoundingClientRect(); if (r.width >= 240 && r.height >= 160) on = true; } }
      if (on !== modal) { modal = on; post({ type: 'emb-modal', p: PANEL, on: on }); }
    }
    function apply() {
      queued = false; if (!doc.body) return;
      applying = true;
      try {
        var ids = Object.keys(P), watch = [doc.body], ox = parseFloat(html.style.getPropertyValue('--emb-ox')) || 0, oy = parseFloat(html.style.getPropertyValue('--emb-oy')) || 0, anyWait = false;
        ids.forEach(function (id) {
          var p = P[id], el = resolveEl(p.loc);
          if (el !== p.el) { unmark(p); p.el = el; p.solo = false; }
          if (!el) { var late = Date.now() - p.t0 > 12000; anyWait = true; say(p, late ? 'miss' : 'wait'); return; }
        });
        ids.forEach(function (id) {
          var p = P[id], el = p.el; if (!el) return;
          for (var a = el.parentElement; a && a !== doc.body && a !== html; a = a.parentElement) { if (watch.indexOf(a) < 0) watch.push(a); if (a.tagName === 'DETAILS' && !a.open) a.open = true; }
          if (p.ready || p.solo) return;
          var bad = '';
          ids.forEach(function (o) { var q = P[o]; if (q === p || !q.el) return; if (q.el === el ? o < id : q.el.contains(el)) bad = 'nest'; });   // 다른 조각 안에 든 조각 · 같은 조각 두 번
          bad = bad || why(p.loc, p.w, el);
          if (!bad) {
            p.neu = []; for (var b = el.parentElement; b && b !== html; b = b.parentElement) if (b.hasAttribute('data-emb-n') || fixedTrap(b)) { if (!cq0.has(b) && !b.hasAttribute('data-emb-n')) { var cb = getComputedStyle(b); if (cb.containerType && cb.containerType !== 'normal') cq0.set(b, { name: cb.containerName || '', w: b.getBoundingClientRect().width }); } b.setAttribute('data-emb-n', ''); neuN.set(b, (neuN.get(b) || 0) + 1); p.neu.push(b); }
            var bgc = getComputedStyle(el); if (TR.test(bgc.backgroundColor) && bgc.backgroundImage === 'none') el.setAttribute('data-emb-g', '');
            el.setAttribute('data-emb-b', id);
            if (el.getClientRects().length) { var r = el.getBoundingClientRect(); if (Math.abs(r.left - (p.x + ox)) > 2 || Math.abs(r.top - (p.y + oy)) > 2 || Math.abs(r.width - p.w) > 2 || Math.abs(r.height - p.h) > 2) bad = 'pos'; }
          }
          if (bad) { unmark(p); p.el = el; p.solo = true; say(p, 'solo', bad); return; }
          p.ready = true; setTimeout(function () { p.retried = false; }, 5000);
        });
        ids.forEach(function (id) {
          var p = P[id]; if (!p.ready || !p.el) return;
          if (!p.el.hasAttribute('data-emb-b')) p.el.setAttribute('data-emb-b', id);
          var hid = p.el.getClientRects().length === 0;
          if (hid && !p.rev) { p.rev = true; reveal(p.el); }
          if (!hid && !natW.has(p.el)) { var y = why(p.loc, p.w, p.el); if (y) { var e0 = p.el; unmark(p); p.el = e0; p.solo = true; say(p, 'solo', y); return; } }   // 처음엔 숨겨져 있어 못 잰 조각: 보이게 된 뒤 다시 판정
          if (!hid && !p.retried) {                                                 // 자리가 어긋났으면(판이 나중에 조상에 변형을 건 경우 등) 한 번 다시 맞춰 보고, 안 되면 따로 창으로
            var rr = p.el.getBoundingClientRect(); if (Math.abs(rr.left - (p.x + ox)) > 2 || Math.abs(rr.top - (p.y + oy)) > 2) { p.retried = true; var e1 = p.el; unmark(p); p.el = e1; setTimeout(schedule, 0); return; }
          }
          say(p, hid ? 'hidden' : 'ok');
        });
        floaters();
        if (obs) obs.disconnect(); else obs = new MutationObserver(function () { if (!applying) schedule(); });
        watch.forEach(function (w) { obs.observe(w, { childList: true }); });          // 조각으로 내려가는 길만 지켜본다(판이 그 길을 다시 그리면 다시 표시)
        if (anyWait) { clearTimeout(apply.t); apply.t = setTimeout(schedule, 800); }
      } finally { applying = false; }
    }
    function reveal(t) {
      for (var a = t; a && a !== doc.body; a = a.parentElement) {
        if (!a.id || !(a.hidden || getComputedStyle(a).display === 'none')) continue;
        var id = a.id, short = id.replace(/^(tab|pane|panel|view|sec)[-_]?/i, ''), sels = ['[aria-controls="' + id + '"]', '[data-tab="' + id + '"]', '[data-tab="' + short + '"]', 'a[href="#' + id + '"]'];
        for (var i = 0; i < sels.length; i++) { var b = null; try { b = doc.querySelector(sels[i]); } catch (e) { } if (b && !a.contains(b)) { try { b.click(); } catch (e2) { } setTimeout(schedule, 60); return; } }
      }
    }
    function schedule() { if (queued) return; queued = true; Promise.resolve().then(apply); }
    function widthChanged() {                                                       // 폭이 바뀌면: 좁은 화면용 규칙 다시 확인 · 판이 그래프를 다시 그리게
      clearTimeout(mT); mT = setTimeout(function () {
        Object.keys(P).forEach(function (id) { var p = P[id]; if (!p.ready || !p.el) return; var y = why(p.loc, p.w, p.el); if (y) { var el = p.el; unmark(p); p.el = el; p.solo = true; say(p, 'solo', y); } });
        schedule(); try { window.dispatchEvent(new Event('resize')); } catch (e) { }
      }, 220);
    }
    window.__emb.stage = {
      set: function (list) {
        var seen = {}, ch = false, wch = false;
        (list || []).forEach(function (o) {
          seen[o.id] = 1; var p = P[o.id];
          if (!p) { p = P[o.id] = { id: o.id, loc: o.loc, el: null, st: '', x: 0, y: 0, w: -1, h: -1, nat: 0, t0: Date.now(), ready: false }; p.rule = sheet.cssRules[sheet.insertRule(cssq(o.id) + '{}', sheet.cssRules.length)]; ch = true; }
          if (p.x !== o.x || p.y !== o.y || p.w !== o.w || p.h !== o.h) { if (p.w !== o.w && p.w !== -1) wch = true; p.x = o.x; p.y = o.y; p.w = o.w; p.h = o.h; setRule(p); }
        });
        Object.keys(P).forEach(function (id) { if (seen[id]) return; var p = P[id]; unmark(p); for (var i = 0; i < sheet.cssRules.length; i++) if (sheet.cssRules[i] === p.rule) { sheet.deleteRule(i); break; } delete P[id]; ch = true; });
        if (ch) schedule(); if (wch) widthChanged();
      },
      origin: function (x, y) { html.style.setProperty('--emb-ox', x + 'px'); html.style.setProperty('--emb-oy', y + 'px'); },
      can: function (loc, w) { try { return why(loc, w); } catch (e) { return ''; } },
      nat: function (id) {                                                            // 지금 폭에서의 내용 높이(높이 맞춤용) — 물어볼 때만 잰다
        var p = P[id]; if (!p || !p.ready || !p.el || !p.el.getClientRects().length) return 0;
        p.el.setAttribute('data-emb-q', ''); var h = Math.ceil(p.el.offsetHeight); p.el.removeAttribute('data-emb-q'); return h;
      },
      ids: function () { return Object.keys(P); },
      dbg: function () { return Object.keys(P).map(function (id) { var p = P[id]; return id + ':' + p.st + (p.ready ? ':r' : '') + (p.solo ? ':s' : '') + (p.el ? (p.el.isConnected ? (p.el.hasAttribute('data-emb-b') ? ':m' : ':unmarked') : ':gone') : ':noel') + ':' + p.w + 'x' + p.h; }); }
    };
    window.addEventListener('scroll', function () { if (window.scrollX || window.scrollY) window.scrollTo(0, 0); }, true);   // 판 자체는 굴리지 않는다(조각은 각자 안에서 굴림)
    doc.addEventListener('click', function (e) {
      var a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (a) { var hf = a.getAttribute('href') || ''; if (hf && hf.charAt(0) !== '#' && !/^javascript:/i.test(hf) && (!a.target || a.target === '_self')) { a.target = '_blank'; a.rel = 'noopener'; } }
      setTimeout(function () { floaters(); checkModal(); }, 150);
    }, true);
    doc.addEventListener('keyup', function () { setTimeout(checkModal, 150); }, true);
    new MutationObserver(function () { setTimeout(checkModal, 30); }).observe(html, { attributes: true, attributeFilter: ['open'], subtree: true });
    setInterval(function () { schedule(); if (modal) checkModal(); }, 3000);                                                // 숨김·다시 보임 같은 느린 변화 확인
    post({ type: 'emb-stage-ready', p: PANEL });
  }

  // ───────── ② 고르기 ─────────
  var picking = false, pickUI = null;
  function isBlock(e, fine) {                // 고를 만한 덩어리인가 — 처음 누를 때는 한 줄짜리 글은 건너뛰고(칸·카드가 잡히게), '좁게'에서는 한 줄도 허용
    if (/^(TD|TH|TR|TBODY|THEAD|TFOOT|SPAN|A|B|I|EM|STRONG|SMALL|LABEL|OPTION|BR|CODE|TSPAN|PATH|G)$/i.test(e.tagName)) return false;
    var cs = getComputedStyle(e), d = cs.display; if (d === 'inline' || d === 'contents' || d === 'none') return false;
    var r = e.getBoundingClientRect(); if (fine) return r.width >= 40 && r.height >= 14;
    // 2026-12-16 사용자 "핸드폰 에서 추가시 항목 표기 문제": 휴대폰에서는 관심 100칸 칸이 70px 안팎이라 '80px 이상' 기준에 걸려 칸 대신 칸 전체 묶음이 골라졌다.
    //   폭 기준을 화면 폭에 맞추고(390px 화면이면 58px), 이름표(data-key 등)가 붙은 칸은 작아도 한 덩어리로 본다.
    var named = false; for (var i = 0; i < 9 && !named; i++) if (e.getAttribute(ATTRS[i])) named = true;
    return named ? (r.width >= 36 && r.height >= 28) : (r.width >= Math.min(80, window.innerWidth * 0.15) && r.height >= 34);
  }
  function blockFrom(t) {
    var e = t && t.nodeType === 1 ? t : (t ? t.parentElement : null); if (!e || e === html) return null;
    var hd = e.closest(HSEL); if (hd && doc.body.contains(hd)) return { el: hd, kind: 'h' };
    var g = e.closest('svg,canvas'); if (g) e = g.parentElement && g.parentElement !== doc.body ? g.parentElement : g;
    else { var tb = e.closest('table'); if (tb) e = tb; }
    while (e && e !== doc.body && !isBlock(e)) e = e.parentElement;
    return e && e !== doc.body ? { el: e, kind: 'e' } : null;
  }
  function unionRect(els) {
    var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, any = false;
    els.forEach(function (el) { var r = el.getBoundingClientRect(); if (!r.width && !r.height) return; any = true; x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); });
    return any ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : null;
  }
  function toast(msg, link) {
    var t = doc.getElementById('emb-toast'); if (t) t.remove();
    t = doc.createElement('div'); t.id = 'emb-toast';
    t.style.cssText = 'position:fixed;left:50%;bottom:74px;transform:translateX(-50%);z-index:2147483600;background:#1b1f24;color:#e6e8eb;border:1px solid #3a414b;border-radius:10px;padding:9px 14px;'
      + 'font:500 13px/1.4 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.35);max-width:92vw';
    t.textContent = msg + ' ';
    if (link) { var a = doc.createElement('a'); a.href = link; a.textContent = '한번에 보기 열기'; a.style.cssText = 'color:#8ab4ff;margin-left:6px'; t.appendChild(a); }
    doc.body.appendChild(t); setTimeout(function () { if (t.parentNode) t.remove(); }, 6000);
  }
  function pickStart() {
    if (picking) return; picking = true;
    var sel = [], hov = null, raf = 0, using = false;
    var css = addStyle('.emb-hl{position:fixed;z-index:2147483500;pointer-events:none;box-sizing:border-box;border:2px solid #2f81f7;background:rgba(47,129,247,.13);border-radius:4px;display:none}'
      + '.emb-hl.emb-sel{border-color:#f0883e;background:rgba(240,136,62,.16)}'
      + '.emb-hl>b{position:absolute;left:-2px;top:-20px;background:#f0883e;color:#111;font:700 11px/18px system-ui,sans-serif;padding:0 6px;border-radius:4px 4px 0 0;white-space:nowrap}'
      + '#emb-bar{position:fixed;left:0;right:0;bottom:0;z-index:2147483550;background:#1b1f24;color:#e6e8eb;border-top:1px solid #3a414b;padding:8px 10px calc(8px + env(safe-area-inset-bottom,0px));'
      + 'display:flex;flex-wrap:wrap;gap:6px;align-items:center;font:500 13px/1.3 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif}'
      + '#emb-bar .emb-msg{flex:1 1 220px;min-width:0;color:#c9cfd6}'
      + '#emb-bar button{all:unset;box-sizing:border-box;cursor:pointer;border:1px solid #3a414b;border-radius:999px;padding:5px 12px;color:#e6e8eb;font:600 13px/1.3 inherit;font-family:inherit;white-space:nowrap}'
      + '#emb-bar button:hover{border-color:#8a93a0}#emb-bar button[disabled]{opacity:.4;cursor:default}'
      + '#emb-bar button.emb-go{background:#2f81f7;border-color:#2f81f7;color:#fff}#emb-bar button[aria-pressed="true"]{background:#e6e8eb;color:#1b1f24;border-color:#e6e8eb}'
      + 'html.emb-picking,html.emb-picking *{cursor:crosshair!important}html.emb-picking #emb-bar,html.emb-picking #emb-bar *{cursor:pointer!important}');
    html.classList.add('emb-picking');
    var hl = doc.createElement('div'); hl.className = 'emb-hl'; doc.body.appendChild(hl);
    var bar = doc.createElement('div'); bar.id = 'emb-bar';
    bar.innerHTML = '<span class="emb-msg"></span><button type="button" data-a="use" aria-pressed="false" title="켜면 판을 그대로 누를 수 있습니다 — 탭을 바꾸거나 접힌 곳을 펼친 뒤, 다시 꺼서 고르세요">화면 조작</button><button type="button" data-a="up" title="한 단계 넓게 고르기">넓게</button><button type="button" data-a="down" title="한 단계 좁게 고르기">좁게</button>'
      + '<button type="button" data-a="clear">고른 것 지우기</button><button type="button" data-a="each" class="emb-go">따로 담기</button><button type="button" data-a="one" class="emb-go">담기</button><button type="button" data-a="quit">끝내기</button>';
    doc.body.appendChild(bar);
    var msg = bar.querySelector('.emb-msg'), B = {}; [].forEach.call(bar.querySelectorAll('button'), function (b) { B[b.dataset.a] = b; });
    function elsOf(s) { return resolve(s.L); }
    function ui() {
      need = true;
      var n = sel.length;
      msg.textContent = using ? '화면 조작 중 — 탭을 바꾸거나 접힌 곳을 펼친 뒤 \'화면 조작\'을 다시 눌러 끄고 고르세요' : n ? n + '개 고름 — 더 누르면 추가, 고른 것을 다시 누르면 빠집니다' : '한번에 보기에 담을 그래프·표·칸을 누르세요. 제목을 누르면 그 제목 아래 전체가 한 조각입니다.';
      B.up.disabled = B.down.disabled = B.clear.disabled = B.one.disabled = !n;
      B.each.style.display = n > 1 ? '' : 'none';
      B.one.textContent = n > 1 ? '묶어서 담기(창 하나)' : '담기';
    }
    var need = true, lastT = 0;
    function draw() {
      raf = requestAnimationFrame(draw);
      var now = performance.now(); if (!need && now - lastT < 300) return; need = false; lastT = now;      // 2026-12-16: 움직였을 때·0.3초마다만 다시 잰다(전에는 화면마다)
      var r = hov ? unionRect(hov.kind === 'h' ? rangeOf(hov.el) : [hov.el]) : null;
      if (r && doc.body.contains(hov.el)) { hl.style.display = 'block'; hl.style.left = r.x + 'px'; hl.style.top = r.y + 'px'; hl.style.width = r.w + 'px'; hl.style.height = r.h + 'px'; } else hl.style.display = 'none';
      sel.forEach(function (s, i) {
        var q = unionRect(elsOf(s));
        if (!s.box) { s.box = doc.createElement('div'); s.box.className = 'emb-hl emb-sel'; s.box.innerHTML = '<b></b>'; doc.body.appendChild(s.box); }
        if (!q) { s.box.style.display = 'none'; return; }
        s.box.style.display = 'block'; s.box.style.left = q.x + 'px'; s.box.style.top = q.y + 'px'; s.box.style.width = q.w + 'px'; s.box.style.height = q.h + 'px';
        var lab = (i + 1) + ' · ' + (s.L.t || '조각'); if (s.box.firstChild.textContent !== lab) s.box.firstChild.textContent = lab;
        s.box.firstChild.style.top = q.y < 22 ? '0' : '-20px';
      });
    }
    function inUI(t) { return t && t.closest && (t.closest('#emb-bar') || t.closest('#emb-toast') || t.closest('#webnav')); }
    function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
    function onMove(e) { need = true; if (using || inUI(e.target)) { hov = null; return; } hov = blockFrom(e.target); }
    function onClick(e) {
      if (using || inUI(e.target)) return;
      e.preventDefault(); e.stopPropagation(); if (e.stopImmediatePropagation) e.stopImmediatePropagation();
      var b = blockFrom(e.target); if (!b) return;
      var L = locate(b.el, b.kind), at = -1;
      sel.forEach(function (s, i) { if (same(s.L, L)) at = i; });
      if (at >= 0) { if (sel[at].box) sel[at].box.remove(); sel.splice(at, 1); }
      else sel.push({ L: L, L0: locate(e.target.nodeType === 1 ? e.target : b.el, 'e'), box: null });
      ui();
    }
    function swallow(e) { if (using || inUI(e.target)) return; e.stopPropagation(); if (e.stopImmediatePropagation) e.stopImmediatePropagation(); }
    function onKey(e) { if (e.key === 'Escape') stop(); }
    function step(dir) {
      var s = sel[sel.length - 1]; if (!s) return;
      var el = resolveEl(s.L); if (!el) return;
      if (dir > 0) {
        var r0 = el.getBoundingClientRect(), p = el.parentElement;
        while (p && p !== doc.body) { var r = p.getBoundingClientRect(); if (Math.abs(r.width - r0.width) > 2 || Math.abs(r.height - r0.height) > 2 || s.L.k === 'h') break; p = p.parentElement; }
        if (!p || p === doc.body) { toast('더 넓힐 수 없습니다 — 판 전체가 됩니다'); return; }
        s.L = locate(p, 'e');
      } else {
        var o = resolveEl(s.L0); if (!o || !el.contains(o) || o === el) { toast('더 좁힐 수 없습니다'); return; }
        var c = o; while (c.parentElement !== el) c = c.parentElement;
        while (c !== o && !isBlock(c, true)) { var nx = o; while (nx.parentElement !== c) nx = nx.parentElement; c = nx; }
        if (!isBlock(c, true)) { toast('더 좁힐 수 없습니다'); return; }
        s.L = locate(c, 'e');
      }
      ui();
    }
    function mkItem(Ls) {
      var names = Ls.map(function (L) { return L.t; }).filter(Boolean), ph = 0;
      Ls.forEach(function (L) { var q = unionRect(resolve(L)); if (q) ph += q.h; });
      return { id: newId(), p: PANEL, locs: Ls, title: PNAME + (names.length ? ' · ' + clip(names.slice(0, 3).join(' · '), 60) : ''), ph: Math.round(ph) };
    }
    function give(each) {
      if (!sel.length) return;
      var Ls = sel.map(function (s) { return s.L; }), items = each ? Ls.map(function (L) { return mkItem([L]); }) : [mkItem(Ls)];
      if (MODE === 'pick') post({ type: 'emb-add', items: items });
      else {
        try { var lay = readLayout(); items.forEach(function (it) { lay.items.push(it); }); localStorage.setItem(LKEY, JSON.stringify(lay)); toast('한번에 보기에 ' + items.length + '개 담았습니다.', SITE + 'all/'); }
        catch (e) { toast('담지 못했습니다 — 이 브라우저에서 저장이 막혀 있습니다'); }
      }
      sel.forEach(function (s) { if (s.box) s.box.remove(); }); sel = []; ui();
    }
    function stop() {
      if (!picking) return; picking = false; cancelAnimationFrame(raf);
      doc.removeEventListener('mousemove', onMove, true); doc.removeEventListener('click', onClick, true); doc.removeEventListener('keydown', onKey, true); window.removeEventListener('scroll', onScroll, true); window.removeEventListener('resize', onScroll, true);
      ['pointerdown', 'mousedown', 'mouseup', 'pointerup', 'dblclick', 'contextmenu'].forEach(function (n) { doc.removeEventListener(n, swallow, true); });
      sel.forEach(function (s) { if (s.box) s.box.remove(); }); hl.remove(); bar.remove(); css.remove(); html.classList.remove('emb-picking');
      if (pickUI) pickUI.setAttribute('aria-pressed', 'false');
      if (MODE === 'pick') post({ type: 'emb-pick-close' });
    }
    bar.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b || b.disabled) return;
      var a = b.dataset.a;
      if (a === 'use') { using = !using; b.setAttribute('aria-pressed', using ? 'true' : 'false'); html.classList.toggle('emb-picking', !using); ui(); }
      else if (a === 'up') step(1); else if (a === 'down') step(-1); else if (a === 'clear') { sel.forEach(function (s) { if (s.box) s.box.remove(); }); sel = []; ui(); }
      else if (a === 'one') give(false); else if (a === 'each') give(true); else if (a === 'quit') stop();
    });
    function onScroll() { need = true; }
    doc.addEventListener('mousemove', onMove, true); doc.addEventListener('click', onClick, true); doc.addEventListener('keydown', onKey, true); window.addEventListener('scroll', onScroll, true); window.addEventListener('resize', onScroll, true);
    ['pointerdown', 'mousedown', 'mouseup', 'pointerup', 'dblclick', 'contextmenu'].forEach(function (n) { doc.addEventListener(n, swallow, true); });
    if (pickUI) pickUI.setAttribute('aria-pressed', 'true');
    pickStart.stop = stop;
    ui(); draw();
  }

  // ───────── ③ 메뉴 줄 '담기' 단추 ─────────
  function button() {
    var nav = doc.getElementById('webnav'); if (!nav || doc.getElementById('emb-pick-btn')) return;
    var tb = nav.querySelector('.wn-tb'); if (!tb) return;
    var b = doc.createElement('button'); b.type = 'button'; b.id = 'emb-pick-btn'; b.className = 'wn-tb'; b.setAttribute('aria-pressed', 'false');
    b.title = '이 판의 그래프·표·칸을 골라 한번에 보기에 담기'; b.textContent = '담기';
    tb.parentNode.insertBefore(b, tb);
    b.addEventListener('click', function () { if (picking) pickStart.stop(); else pickStart(); });
    pickUI = b;
  }

  function boot() {
    if (MODE === 'show') show();
    else if (MODE === 'stage') stage();
    else if (MODE === 'pick') { addStyle('#webnav,.webnav-page{display:none!important}'); pickStart(); }
    else if (PANEL !== 'all/') button();
  }
  if (doc.body) boot(); else doc.addEventListener('DOMContentLoaded', boot);
})();
