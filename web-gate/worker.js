// kospi-web — 웹판 잠금 관문 (2026-12-16 사용자 요청: "웹판 첫 화면만 우선 잠금 … 로그인 하기 전까지는 어떤 내용도 보이지 않도록")
//
// 하는 일: docs/ 의 웹판 파일(이 Worker 의 정적 파일로 함께 올림)을 로그인한 사람에게만 내보낸다.
//   로그인 전에는 잠금 화면 하나(401)만 — 메뉴·판 이름·숫자·자료 파일 없음. 자료를 부르는 요청(fetch)은 본문 없이 401.
// 비밀번호: Cloudflare 비밀값 WEB_PASSWORD — 사용자가 Cloudflare 대시보드에 직접 넣는다(저장소·워크플로·로그에 두지 않음).
//   없으면 아무도 못 들어온다(잠긴 채로 둠 — fail closed). 앞뒤 빈칸은 무시하고 비교.
// 로그인 유지: 서명 쿠키 __Host-kw(30일, 15일 넘게 지나 다시 열면 새 30일로). HttpOnly·Secure·SameSite=Lax
//   (Lax: 카톡·다른 곳에서 누른 링크로 들어와도 로그인 유지). 서명 열쇠 = SESSION_KEY(배포 워크플로가 처음 한 번 무작위로 만듦) + 비밀번호
//   → 비밀번호를 바꾸면 모든 기기가 다시 로그인. 쿠키만으로 비밀번호를 거꾸로 알아낼 수 없다(SESSION_KEY 가 무작위 256비트).
// 틀린 시도 막기: 한 인터넷 주소는 15분 칸 두 개(지금·직전)에서 5번, 전체는 30번을 넘으면 잠시 막음(막힌 동안은 맞는 비밀번호도 받지 않음
//   — 그래야 막힌 동안 맞히기를 이어 갈 수 없다). 셈은 KV(GATE_KV, 틀릴 때만 쓰기 2번) + Worker 기기 안 기억.
//   KV 를 못 읽거나 못 쓰면(무료 쓰기 하루 1,000번 초과 등) 그 Worker 는 15분 동안 새 로그인을 받지 않는다. 이미 로그인한 기기는 그대로.
//   틀린 답은 0.8초 늦게 돌려준다.
// 무료 한도: Worker 요청은 계정 전체 하루 10만(중계소·총괄 창구·시계·깨우기와 같이 씀). 이 관문은 웹판의 모든 요청을 받는다
//   (run_worker_first — 정적 파일도 Worker 를 거쳐야 잠글 수 있다). 사용량은 web-gate 워크플로가 매번 적어 둔다.
// 경로: /kospi-dashboard/… = 옛 github.io 와 같은 경로(판 안의 상대 주소가 그대로 맞음). / 는 /kospi-dashboard/ 로.
//   /__login(POST 로그인, GET 잠금 화면) · /__logout(잠그기) · /__gate/health(준비 여부·배포한 docs 번호만, 내용 없음) · /robots.txt
// 옛 주소(github.io)는 web-gate 워크플로가 '안내 쪽'(web-gate/pages-stub)만 남겨 여기로 넘긴다 — 그때 옛 주소에 저장돼 있던 화면 설정
//   (localStorage: 관심 100칸 기기 번호·칸, 한번에 보기 배치, 검정 배경 등)을 주소 뒤 # 에 실어 보내고, 잠금 화면·webnav.js 가 받아 넣는다.
//   받는 쪽은 바로 앞 쪽(referrer)이 옛 주소일 때만 받는다(다른 곳에서 만든 링크로 설정을 밀어 넣지 못하게).

const PREFIX = '/kospi-dashboard/';
const COOKIE = '__Host-kw';
const DAY = 86400;
const SESSION_S = 30 * DAY;     // 로그인 유지
const RENEW_S = 15 * DAY;       // 남은 날이 이보다 적으면 판을 열 때 새로 30일
const WIN_S = 900;              // 틀린 시도 셈 칸(15분)
const LIM_IP = 5;               // 한 주소: 지금 칸 + 직전 칸 합
const LIM_ALL = 30;             // 전체: 지금 칸 + 직전 칸 합
const FAIL_MS = 800;            // 틀린 답 늦추기
const VERSION = '2026-12-16.1';
const OLD_ORIGIN = 'https://june1579-cmd.github.io';

const te = new TextEncoder();
const MEM = { n: new Map(), kvBadUntil: 0 };   // Worker 기기 안 기억(같은 기기로 온 요청끼리만)
let KEYC = { id: '', key: null };

export default {
  async fetch(req, env, ctx) {
    try { return await handle(req, env, ctx); }
    catch (e) {
      console.log('gate error', String(e && e.stack || e).slice(0, 300));
      return plain('잠시 문제가 생겼습니다. 다시 열어 주세요.', 500);
    }
  },
};

async function handle(req, env) {
  const url = new URL(req.url);
  const p = url.pathname;
  if (p === '/__gate/health') return health(env);
  if (p === '/robots.txt') return plain('User-agent: *\nDisallow: /\n', 200, { 'Cache-Control': 'public, max-age=86400' });
  if (p === '/__login') return req.method === 'POST' ? login(req, env, url) : lock(req, url.searchParams.get('next'), url.searchParams.get('e'));
  if (p === '/__logout') return logout();
  if (p === '/' || p === '') return redirect(PREFIX, 302);
  if (req.method !== 'GET' && req.method !== 'HEAD') return plain('', 405, { Allow: 'GET, HEAD' });
  const s = await session(req, env);
  if (!s) return isNav(req) ? lock(req, p + url.search, '') : plain('', 401);
  if (p === '/kospi-dashboard') return redirect(PREFIX + url.search, 301);
  if (!p.startsWith(PREFIX) || !okPath(p)) return notFound(req);
  const r = await env.ASSETS.fetch(req);
  if (r.status === 404) return notFound(req);
  const h = new Headers(r.headers);
  secure(h);
  h.set('Cache-Control', 'private, no-cache');
  if (s.renew && isNav(req)) h.append('Set-Cookie', await cookie(env));
  return new Response(req.method === 'HEAD' || r.status === 304 ? null : r.body, { status: r.status, statusText: r.statusText, headers: h });
}

// ── 로그인·쿠키 ─────────────────────────────────────────────
function ready(env) {
  return typeof env.WEB_PASSWORD === 'string' && env.WEB_PASSWORD.trim().length > 0
    && typeof env.SESSION_KEY === 'string' && env.SESSION_KEY.length >= 32;
}

async function sessKey(env) {
  const id = env.SESSION_KEY + '\u0000' + env.WEB_PASSWORD.trim();
  if (KEYC.id === id && KEYC.key) return KEYC.key;
  const raw = await crypto.subtle.digest('SHA-256', te.encode('kospi-web/session/v1\u0000' + id));
  const key = await crypto.subtle.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
  KEYC = { id, key };
  return key;
}

async function cookie(env) {
  const exp = Math.floor(Date.now() / 1000) + SESSION_S;
  const sig = b64e(await crypto.subtle.sign('HMAC', await sessKey(env), te.encode('v1.' + exp)));
  return `${COOKIE}=v1.${exp}.${sig}; Path=/; Max-Age=${SESSION_S}; Secure; HttpOnly; SameSite=Lax`;
}

async function session(req, env) {
  if (!ready(env)) return null;
  const c = readCookie(req.headers.get('Cookie') || '', COOKIE);
  const m = c && /^v1\.(\d{9,11})\.([A-Za-z0-9_-]{43})$/.exec(c);
  if (!m) return null;
  const exp = +m[1], now = Math.floor(Date.now() / 1000);
  if (exp <= now || exp > now + SESSION_S + 300) return null;
  let sig; try { sig = b64d(m[2]); } catch (e) { return null; }
  const ok = await crypto.subtle.verify('HMAC', await sessKey(env), sig, te.encode('v1.' + exp));
  return ok ? { exp, renew: exp - now < RENEW_S } : null;
}

async function login(req, env, url) {
  const o = req.headers.get('Origin');
  if (o && o !== 'null' && o !== url.origin) return plain('', 403);
  let f = null;
  try { f = await req.formData(); } catch (e) { f = null; }
  const next = safeNext(f && f.get('next'));
  const pw = String((f && f.get('password')) || '').trim();
  const ip = req.headers.get('CF-Connecting-IP') || 'local';
  const g = await limits(env, ip);
  if (g.blocked) { await sleep(FAIL_MS); return back(next, 'w'); }
  if (ready(env) && pw && pw.length <= 256 && await same(pw, env.WEB_PASSWORD.trim())) {
    const h = new Headers({ Location: next, 'Cache-Control': 'no-store' });
    h.append('Set-Cookie', await cookie(env));
    secure(h);
    return new Response(null, { status: 303, headers: h });
  }
  await failed(env, g);
  await sleep(FAIL_MS);
  return back(next, 'e');
}

function back(next, e) { return redirect('/__login?e=' + e + '&next=' + encodeURIComponent(next), 303); }

function logout() {
  const h = new Headers({ Location: PREFIX, 'Cache-Control': 'no-store', 'Clear-Site-Data': '"cache"' });
  h.append('Set-Cookie', `${COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax`);
  secure(h);
  return new Response(null, { status: 303, headers: h });
}

async function same(a, b) {
  const [x, y] = await Promise.all([crypto.subtle.digest('SHA-256', te.encode(a)), crypto.subtle.digest('SHA-256', te.encode(b))]);
  if (crypto.subtle.timingSafeEqual) return crypto.subtle.timingSafeEqual(x, y);
  const u = new Uint8Array(x), v = new Uint8Array(y);
  let d = 0; for (let i = 0; i < u.length; i++) d |= u[i] ^ v[i];
  return d === 0;
}

// ── 틀린 시도 막기 ───────────────────────────────────────────
function memGet(k, w) { const e = MEM.n.get(k); if (!e) return 0; return (e.w === w ? e.n : 0) + (e.w === w ? e.p : (e.w === w - 1 ? e.n : 0)); }
function memInc(k, w) {
  const e = MEM.n.get(k);
  if (!e || e.w < w - 1) MEM.n.set(k, { w, n: 1, p: 0 });
  else if (e.w === w - 1) MEM.n.set(k, { w, n: 1, p: e.n });
  else e.n++;
  if (MEM.n.size > 5000) MEM.n.clear();
}

async function limits(env, ip) {
  const now = Math.floor(Date.now() / 1000), w = Math.floor(now / WIN_S);
  const ipk = (await hex(await crypto.subtle.digest('SHA-256', te.encode('kw-ip\u0000' + ip)))).slice(0, 20);
  const g = { blocked: false, now, w, ipk, ki: 0, ka: 0 };
  if (MEM.kvBadUntil > now) { g.blocked = true; return g; }
  let ci = memGet('i' + ipk, w), ca = memGet('a', w);
  if (env.GATE_KV) {
    try {
      const v = await Promise.all([`i:${ipk}:${w}`, `i:${ipk}:${w - 1}`, `a:${w}`, `a:${w - 1}`].map((k) => env.GATE_KV.get(k)));
      g.ki = +v[0] || 0; g.ka = +v[2] || 0;
      ci = Math.max(ci, g.ki + (+v[1] || 0)); ca = Math.max(ca, g.ka + (+v[3] || 0));
    } catch (e) { MEM.kvBadUntil = now + WIN_S; g.blocked = true; return g; }
  }
  g.blocked = ci >= LIM_IP || ca >= LIM_ALL;
  return g;
}

async function failed(env, g) {
  memInc('i' + g.ipk, g.w); memInc('a', g.w);
  if (!env.GATE_KV) return;
  try {
    await Promise.all([
      env.GATE_KV.put(`i:${g.ipk}:${g.w}`, String(g.ki + 1), { expirationTtl: WIN_S * 3 }),
      env.GATE_KV.put(`a:${g.w}`, String(g.ka + 1), { expirationTtl: WIN_S * 3 }),
    ]);
  } catch (e) { MEM.kvBadUntil = g.now + WIN_S; }
}

// ── 화면 ────────────────────────────────────────────────────
const MSG = { e: '비밀번호가 맞지 않습니다.', w: '시도가 많아 잠시 막혔습니다. 15~30분 뒤에 다시 해 주세요.' };

function lock(req, nextRaw, e) {
  const next = safeNext(nextRaw);
  const msg = MSG[e] || '';
  const nonce = b64e(crypto.getRandomValues(new Uint8Array(16)));
  const html = `<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="same-origin"><meta name="color-scheme" content="light dark">
<title>잠김</title>
<style>
:root{--bg:#f4f5f7;--card:#fff;--ink:#1d2430;--mute:#5b6573;--line:#c9cfd8;--acc:#1f5fd1;--err:#b42318;color-scheme:light}
:root[data-theme="dark"]{--bg:#0f1217;--card:#181c23;--ink:#e6e9ef;--mute:#9aa3ad;--line:#3a414b;--acc:#8ab4ff;--err:#ff8a80;color-scheme:dark}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1217;--card:#181c23;--ink:#e6e9ef;--mute:#9aa3ad;--line:#3a414b;--acc:#8ab4ff;--err:#ff8a80;color-scheme:dark}}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{background:var(--bg);color:var(--ink);font:16px/1.5 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;display:flex;align-items:center;justify-content:center;padding:24px 16px}
main{width:100%;max-width:340px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:28px 22px 24px;box-shadow:0 6px 24px rgba(0,0,0,.08)}
.ic{display:block;width:34px;height:34px;margin:0 auto 10px;color:var(--mute)}
h1{font-size:20px;margin:0 0 18px;text-align:center;font-weight:700}
label{display:block;font-size:14px;color:var(--mute);margin:0 0 6px}
.row{display:flex;gap:8px}
input[type=password],input[type=text]{flex:1;min-width:0;font:inherit;font-size:18px;letter-spacing:.06em;padding:11px 12px;border:1px solid var(--line);border-radius:10px;background:transparent;color:var(--ink)}
input:focus-visible,button:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
button{font:inherit;cursor:pointer;border-radius:10px}
.sw{flex:none;padding:0 12px;border:1px solid var(--line);background:transparent;color:var(--ink);font-size:14px}
.go{display:block;width:100%;margin-top:14px;padding:12px;border:0;background:var(--acc);color:#fff;font-weight:700;font-size:16px}
:root[data-theme="dark"] .go{color:#0f1217}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .go{color:#0f1217}}
.msg{min-height:1.5em;margin:10px 0 0;font-size:14px;color:var(--err)}
.msg:empty{margin:0;min-height:0}
</style>
<script nonce="${nonce}">${LOCK_JS}</script>
</head><body>
<main>
<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><rect x="4.5" y="10.5" width="15" height="10" rx="2.2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 10.5V7.8a4 4 0 0 1 8 0v2.7" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
<h1>잠김</h1>
<form method="post" action="/__login">
<input type="hidden" name="next" id="next" value="${esc(next)}">
<input type="text" name="username" value="web" autocomplete="username" style="display:none" tabindex="-1">
<label for="pw">비밀번호</label>
<div class="row"><input id="pw" name="password" type="password" autocomplete="current-password" required autofocus maxlength="256" aria-describedby="msg"${msg ? ' aria-invalid="true"' : ''}><button type="button" class="sw" id="show" aria-controls="pw" aria-pressed="false" hidden>보기</button></div>
<p class="msg" id="msg" role="alert">${esc(msg)}</p>
<button type="submit" class="go">열기</button>
</form>
</main>
</body></html>`;
  const h = new Headers({
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store',
    'Content-Security-Policy': `default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'; form-action 'self'; frame-ancestors 'self'; base-uri 'none'`,
  });
  secure(h);
  return new Response(req.method === 'HEAD' ? null : html, { status: 401, headers: h });
}

// 잠금 화면 안 작은 스크립트: 검정 배경 저장값 · '보기' 단추 · 원래 주소의 # 지키기 · 옛 주소에서 넘어온 화면 설정 받기(webnav.js 와 같은 규칙)
const LOCK_JS = `(function(){var d=document.documentElement,hs=location.hash?location.hash.slice(1):'';
try{if(/(^|&)kwmig=/.test(hs)){var q=new URLSearchParams(hs),raw=q.get('kwmig');hs=q.get('kwh')||'';history.replaceState(null,'',location.pathname+location.search+(hs?'#'+hs:''));
if((document.referrer||'').indexOf(${JSON.stringify(OLD_ORIGIN + '/')})===0){var m=JSON.parse(raw);if(m&&m.v===1&&m.d&&typeof m.d==='object'){var first=!localStorage.getItem('kw:mig');
Object.keys(m.d).forEach(function(k){var v=m.d[k];if(typeof v!=='string'||k.indexOf('kw:')===0)return;if(first||localStorage.getItem(k)===null)localStorage.setItem(k,v)});localStorage.setItem('kw:mig',String(Date.now()))}}}}catch(e){}
try{var t=localStorage.getItem('webnav-theme');if(t==='dark'||t==='light')d.setAttribute('data-theme',t)}catch(e){}
document.addEventListener('DOMContentLoaded',function(){var n=document.getElementById('next');if(n&&hs&&n.value.indexOf('#')<0&&/^[A-Za-z0-9_.~%:=&-]{1,200}$/.test(hs))n.value+='#'+hs;
var b=document.getElementById('show'),i=document.getElementById('pw');if(!b||!i)return;b.hidden=false;
b.addEventListener('click',function(){var s=i.type==='password';i.type=s?'text':'password';b.setAttribute('aria-pressed',s?'true':'false');b.textContent=s?'숨기기':'보기';i.focus()})})})();`;

function notFound(req) {
  const html = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>없는 쪽</title>'
    + '<style>body{font:16px/1.6 system-ui,sans-serif;margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f4f5f7;color:#1d2430}@media(prefers-color-scheme:dark){body{background:#0f1217;color:#e6e9ef}}a{color:inherit}</style></head>'
    + '<body><p>없는 쪽입니다. <a href="' + PREFIX + '">처음으로</a></p></body></html>';
  const h = new Headers({ 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
  secure(h);
  return new Response(req.method === 'HEAD' ? null : html, { status: 404, headers: h });
}

function health(env) {
  return new Response(JSON.stringify({ ok: true, ready: ready(env), kv: !!env.GATE_KV, tree: env.DOCS_TREE || '', v: VERSION }), {
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex', 'X-Content-Type-Options': 'nosniff' },
  });
}

// ── 작은 도구 ────────────────────────────────────────────────
function secure(h) {
  h.set('X-Content-Type-Options', 'nosniff');
  h.set('Referrer-Policy', 'same-origin');
  h.set('X-Robots-Tag', 'noindex, nofollow');
  h.set('X-Frame-Options', 'SAMEORIGIN');
  h.set('Strict-Transport-Security', 'max-age=31536000');
  if (!h.has('Content-Security-Policy')) h.set('Content-Security-Policy', "frame-ancestors 'self'");
}

function plain(t, status, extra) {
  const h = new Headers(Object.assign({ 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' }, extra || {}));
  secure(h);
  return new Response(t, { status, headers: h });
}

function redirect(loc, status) {
  const h = new Headers({ Location: loc, 'Cache-Control': 'no-store' });
  secure(h);
  return new Response(null, { status, headers: h });
}

// 문서 열기(주소창·링크·판 안의 창)인지 — 아니면(자료 부르기 등) 잠금 화면 대신 빈 401
function isNav(req) {
  const m = req.headers.get('Sec-Fetch-Mode'), d = req.headers.get('Sec-Fetch-Dest');
  if (m || d) return m === 'navigate' || d === 'document' || d === 'iframe' || d === 'frame';
  return (req.headers.get('Accept') || '').includes('text/html');
}

// 경로 조각 검사: 빈 칸·점(.)·밑줄(_)로 시작하는 이름·\ 는 내보내지 않는다(GitHub Pages 가 안 내보내던 것과 같게)
function okPath(p) {
  const segs = p.slice(PREFIX.length).split('/');
  for (let i = 0; i < segs.length; i++) {
    let s; try { s = decodeURIComponent(segs[i]); } catch (e) { return false; }
    if (s === '') { if (i === segs.length - 1) continue; return false; }
    if (s[0] === '.' || s[0] === '_' || /[\\/\u0000-\u001f]/.test(s)) return false;
  }
  return true;
}

// 로그인 뒤 돌아갈 곳: 이 사이트 웹판 경로만(다른 사이트로 못 보냄)
function safeNext(n) {
  n = typeof n === 'string' ? n : '';
  if (n === '/kospi-dashboard') return PREFIX;
  if (n.length > 1024 || !n.startsWith(PREFIX) || !/^[A-Za-z0-9\-._~!$&'()*+,;=:@/?#%]*$/.test(n)) return PREFIX;
  return n;
}

function readCookie(all, name) {
  for (const part of all.split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return '';
}

function esc(s) { return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
async function hex(buf) { return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join(''); }
function b64e(buf) {
  const u = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let s = ''; for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function b64d(s) {
  const t = atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4));
  const u = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) u[i] = t.charCodeAt(i);
  return u;
}
