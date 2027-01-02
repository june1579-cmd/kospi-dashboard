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
//   /__gate/inbox(알림함 — 2026-12-24 사용자 요청 "카카오톡으로 오는 모든 메세지를 웹판 오른쪽 상단에 알림 버튼 … 정리된 창"):
//     POST = 발송 코드(kakao_send.py)가 글을 넣는다(X-Inbox-Key — 카카오 REST 키에서 한 방향으로 만든 값, 배포 워크플로가 비밀값 INBOX_KEY 로 넣음).
//     GET = 로그인한 기기(쿠키)만 읽는다(webnav.js 의 '알림' 단추). 열쇠로도 읽힌다(발송 경로 시험용). 로그인 전에는 다른 자료처럼 빈 401.
//     저장: KV GATE_KV — 'inbox:agg:v1'(최근 글 묶음 하나, 읽기 1번) + 'inbox:b:…'(받은 묶음, 90일 — 겹쳐 쓰다 빠진 글을 다음 받기 때 되살림).
//     하루 한도(글 400·묶음 220)를 넘으면 받지 않는다 — KV 쓰기(무료 하루 1,000번, 로그인 틀린 시도 셈과 같이 씀)를 지키려고.
//   /__gate/gh/<가지>/<경로>(저장소 자료 읽기 예비 길 — 2027-01-02): 판이 GitHub 공개 주소로 자료를 못 읽을 때만 docs/ghraw.js 가 부른다.
//     로그인한 사람에게만, 자료 파일(.json · .csv · 그 .gz)만 내보낸다 — 코드·문서·워크플로와 kis-token 가지는 내보내지 않는다. 실행 목록은 /__gate/gh/api/actions/runs 하나뿐.
//     읽기 열쇠(Worker 비밀값 GH_READ_TOKEN)가 있어야 일한다. 저장소가 공개인 동안은 배포 워크플로가 넣지 않으므로 이 길은 늘 404 다.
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
const VERSION = '2027-01-02.1';
const REPO = 'june1579-cmd/kospi-dashboard';
const GH_PREFIX = '/__gate/gh/';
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
  if (p === '/__gate/inbox') return inbox(req, env, url);
  if (p === '/robots.txt') return plain('User-agent: *\nDisallow: /\n', 200, { 'Cache-Control': 'public, max-age=86400' });
  if (p === '/__login') return req.method === 'POST' ? login(req, env, url) : lock(req, url.searchParams.get('next'), url.searchParams.get('e'));
  if (p === '/__logout') return logout();
  if (p === '/' || p === '') return redirect(PREFIX, 302);
  if (req.method !== 'GET' && req.method !== 'HEAD') return plain('', 405, { Allow: 'GET, HEAD' });
  const s = await session(req, env);
  if (!s) return isNav(req) ? lock(req, p + url.search, '') : plain('', 401);
  if (p.startsWith(GH_PREFIX)) return ghRead(env, url);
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

// ── 알림함 ──────────────────────────────────────────────────
const IN_AGG = 'inbox:agg:v1', IN_B = 'inbox:b:';
const IN_AGG_T = 'inbox:tst:v1', IN_B_T = 'inbox:t:';   // 발송 경로 시험용(알림 창에 안 보임, 하루 뒤 사라짐)
const IN_MAX = 500;            // 알림함에 남기는 최근 글 수
const IN_TTL = 90 * DAY;       // 받은 묶음 보관
const IN_TEXT = 1500;          // 글 한 통 최대 글자
const IN_BATCH = 30;           // 한 번에 받는 글 수
const IN_BULK = 300;           // 지난 글 채우기(bulk) 한 번에
const IN_DAY_ITEMS = 400;      // 하루 받는 글 수
const IN_DAY_BATCH = 220;      // 하루 받는 묶음 수
const IN_BODY = 256 * 1024;    // 받는 본문 크기
const IN_KINDS = ['halt', 'paper', 'hit', 'watch', 'ops', 'judge', 'lab', 'board', 'etc'];

function inboxOn(env) { return typeof env.INBOX_KEY === 'string' && env.INBOX_KEY.length >= 32 && !!env.GATE_KV; }
function kstDay(ms) { return new Date(ms + 9 * 3600e3).toISOString().slice(0, 10); }
function jres(o, status) {
  const h = new Headers({ 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'private, no-store' });
  secure(h);
  return new Response(JSON.stringify(o), { status: status || 200, headers: h });
}

async function inbox(req, env, url) {
  if (!inboxOn(env)) return plain('', req.method === 'POST' ? 503 : (await session(req, env)) ? 503 : 401);
  const k = req.headers.get('X-Inbox-Key') || '';
  const keyOk = k.length >= 32 && k.length <= 128 && await same(k, env.INBOX_KEY);
  if (req.method === 'POST') return keyOk ? inboxPost(req, env) : plain('', 403);
  if (req.method !== 'GET') return plain('', 405, { Allow: 'GET, POST' });
  if (!keyOk && !(await session(req, env))) return plain('', 401);
  return inboxGet(env, url, keyOk);
}

// 묶음 하나(최근 글). 돌려주는 값: 묶음 | null(KV 를 못 읽음 — 이때는 덮어쓰지 않는다)
async function aggRead(env, key) {
  let s;
  try { s = await env.GATE_KV.get(key); } catch (e) { return null; }
  try {
    const a = s ? JSON.parse(s) : null;
    if (a && a.v === 1 && Array.isArray(a.items)) { a.bs = Array.isArray(a.bs) ? a.bs : []; return a; }
  } catch (e) { /* 깨진 값 — 새로 시작하고 받은 묶음에서 되살린다 */ }
  return { v: 1, at: 0, day: '', n: 0, nb: 0, bs: [], items: [], fresh: true };
}

function inSort(items) { items.sort((a, b) => (b.t - a.t) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)); return items; }
function inStr(v, max, re) { const s = typeof v === 'string' ? v.trim() : ''; return s && s.length <= max && (!re || re.test(s)) ? s : ''; }

async function inClean(o, now, bulk) {
  if (!o || typeof o !== 'object') return null;
  let text = typeof o.text === 'string' ? o.text.replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, '').trim() : '';
  if (!text) return null;
  if (text.length > IN_TEXT) text = text.slice(0, IN_TEXT - 1) + '…';
  const kind = IN_KINDS.includes(o.kind) ? o.kind : 'etc';
  let t = Number.isFinite(o.t) ? Math.round(o.t) : now;
  if (!bulk && (t > now + 300e3 || t < now - 3600e3)) t = now;            // 보통 받기: 지금 시각 근처만
  if (bulk && (t > now + 300e3 || t < now - 200 * DAY * 1000)) return null; // 채우기: 200일 안
  const src = inStr(o.src, 40, /^[A-Za-z0-9_.\-]+$/) || 'unknown';
  const it = { id: '', t, src, sys: inStr(o.sys, 30) || src, kind, sub: inStr(o.sub, 16, /^[a-z0-9_]+$/), text, link: '', k: [0, 1, 2, 3].includes(o.k) ? o.k : 0 };
  const link = inStr(o.link, 300);
  if (link && /^https:\/\/[A-Za-z0-9.\-]+(\/[A-Za-z0-9\-._~!$&'()*+,;=:@/?#%]*)?$/.test(link)) it.link = link;
  // 같은 글 = 같은 곳·같은 종류·같은 글·같은 날(한국 날짜). once 면 날짜를 빼고 본다 — 날짜가 들어 있는 글(모의투자 매일 결과 등)을 다음 날 보충 발송해도 한 번만.
  it.id = (await hex(await crypto.subtle.digest('SHA-256', te.encode([src, kind, text, o.once === true ? 'once' : kstDay(t)].join('\u0000'))))).slice(0, 16);
  return it;
}

async function inboxPost(req, env) {
  const len = +(req.headers.get('Content-Length') || 0);
  if (len > IN_BODY) return jres({ ok: false, err: 'too_big' }, 413);
  let b = null;
  try { const raw = await req.text(); if (raw.length <= IN_BODY) b = JSON.parse(raw); } catch (e) { b = null; }
  if (!b || typeof b !== 'object') return jres({ ok: false, err: 'bad_json' }, 400);
  const tst = b.test === true, bulk = b.bulk === true && !tst;
  const AK = tst ? IN_AGG_T : IN_AGG, BK = tst ? IN_B_T : IN_B;
  const now = Date.now(), day = kstDay(now);
  const agg = await aggRead(env, AK);
  if (!agg) return jres({ ok: false, err: 'kv' }, 503);
  if (agg.day !== day) { agg.day = day; agg.n = 0; agg.nb = 0; }

  // 카톡 보낸 결과 적기(받은 글의 k 만 바꿈) · 거둠(x: 1 = 잘못 나간 알림이라 거둠, 0 = 되돌림 — 2026-12-24)
  if (Array.isArray(b.mark)) {
    let ch = 0; const xs = [];
    for (const m of b.mark.slice(0, IN_BATCH)) {
      const it = m && agg.items.find((x) => x.id === m.id);
      if (!it) continue;
      if ([0, 1, 2, 3].includes(m.k) && it.k !== m.k) { it.k = m.k; ch++; }
      if (m.x === 1 && it.x !== 1) { it.x = 1; ch++; xs.push([it.id, 1]); }
      if (m.x === 0 && it.x === 1) { delete it.x; ch++; xs.push([it.id, 0]); }
    }
    if (ch) {
      if (agg.nb >= IN_DAY_BATCH + 60) return jres({ ok: false, err: 'day_limit' }, 429);
      agg.nb++; agg.at = now; delete agg.fresh;
      try {
        if (xs.length) {                           // 거둔 것은 받은 묶음에도 남긴다(묶음 하나를 되살릴 때 거둔 글이 다시 살아나지 않게)
          const xid = await hex(crypto.getRandomValues(new Uint8Array(4)).buffer);
          await env.GATE_KV.put(BK + String(9999999999999 - now).padStart(13, '0') + ':' + xid, JSON.stringify({ t: now, items: [], x: xs }), { expirationTtl: tst ? DAY : IN_TTL });
          agg.bs.push(xid); agg.bs = agg.bs.slice(-80);
        }
        await env.GATE_KV.put(AK, JSON.stringify(agg), tst ? { expirationTtl: DAY } : undefined);
      } catch (e) { return jres({ ok: false, err: 'kv' }, 507); }
    }
    return jres({ ok: true, marked: ch });
  }

  const src = Array.isArray(b.items) ? b.items : [];
  if (!src.length || src.length > (bulk ? IN_BULK : IN_BATCH)) return jres({ ok: false, err: 'bad_items' }, 400);
  const all = [];                                   // 보낸 순서 그대로(받지 못한 글은 null)
  for (const o of src) all.push(await inClean(o, now, bulk));
  const got = all.filter(Boolean);
  if (!got.length) return jres({ ok: false, err: 'empty' }, 400);
  if (!bulk && (agg.n + got.length > IN_DAY_ITEMS || agg.nb >= IN_DAY_BATCH)) return jres({ ok: false, err: 'day_limit' }, 429);

  // 겹쳐 쓰다 빠진 묶음 되살리기(가장 새 것 몇 개만 본다). 못 읽으면 그냥 넘어간다.
  const bid = (await hex(crypto.getRandomValues(new Uint8Array(4)).buffer));
  try {
    const ls = await env.GATE_KV.list({ prefix: BK, limit: agg.fresh ? 200 : 12 });
    const xmap = new Map();                         // 거둠 기록: 글 번호 → 1(거둠)·0(되돌림). 이름 순 = 새 것부터라 처음 본 것이 가장 새 기록
    for (const kk of (ls.keys || [])) {
      const id = kk.name.slice(-8);
      if (agg.bs.includes(id)) continue;
      const s = await env.GATE_KV.get(kk.name);
      const o = s ? JSON.parse(s) : null;
      for (const it of ((o && o.items) || [])) if (it && it.id && !agg.items.some((x) => x.id === it.id)) agg.items.push(it);
      for (const p of ((o && Array.isArray(o.x) && o.x) || [])) if (Array.isArray(p) && typeof p[0] === 'string' && !xmap.has(p[0])) xmap.set(p[0], p[1] === 1 ? 1 : 0);
      agg.bs.push(id);
    }
    for (const [xid, v] of xmap) { const it = agg.items.find((x) => x.id === xid); if (it) { if (v === 1) it.x = 1; else delete it.x; } }
  } catch (e) { /* 되살리기는 되는 만큼만 */ }

  const add = [], res = [];                         // res: 보낸 순서대로 {id, fresh, k} | null — fresh 가 false 면 오늘 이미 받은 같은 글(k = 그 글의 카톡 표시: 1 이면 이미 보냄)
  for (const it of all) {
    if (!it) { res.push(null); continue; }
    const was = agg.items.find((x) => x.id === it.id) || add.find((x) => x.id === it.id);
    res.push({ id: it.id, fresh: !was, k: was ? (was.k || 0) : it.k });
    if (!was) add.push(it);
  }
  const kst0 = Date.parse(day + 'T00:00:00+09:00');
  const kakaoToday = agg.items.filter((x) => x.k === 1 && x.t >= kst0).length;
  if (!add.length) return jres({ ok: true, got: got.length, added: 0, res, kakao_today: kakaoToday, total: agg.items.length });
  agg.items = inSort(agg.items.concat(add)).slice(0, IN_MAX);
  agg.bs.push(bid); agg.bs = agg.bs.slice(-80);
  if (!bulk) { agg.n += add.length; agg.nb++; }
  agg.at = now; delete agg.fresh;
  const inv = String(9999999999999 - now).padStart(13, '0');
  try {
    await env.GATE_KV.put(BK + inv + ':' + bid, JSON.stringify({ t: now, items: add }), { expirationTtl: tst ? DAY : IN_TTL });
    await env.GATE_KV.put(AK, JSON.stringify(agg), tst ? { expirationTtl: DAY } : undefined);
  } catch (e) { return jres({ ok: false, err: 'kv' }, 507); }
  return jres({ ok: true, got: got.length, added: add.length, res, kakao_today: kakaoToday, total: agg.items.length });
}

async function inboxGet(env, url, byKey) {
  const q = url.searchParams;
  const agg = await aggRead(env, byKey && q.get('tst') === '1' ? IN_AGG_T : IN_AGG);
  if (!agg) return jres({ ok: false, err: 'kv' }, 503);
  const items = agg.items;
  const since = +(q.get('since') || 0) || 0;
  if (q.get('head') === '1') {
    let n = 0, halt = 0;
    for (const it of items) { if (it.t > since && it.x !== 1) { n++; if (it.kind === 'halt') halt++; } }   // 거둔 글(x)은 세지 않는다
    return jres({ ok: true, at: agg.at, last: items.length ? items[0].t : 0, n, halt, total: items.length });
  }
  const n = Math.max(1, Math.min(IN_MAX, +(q.get('n') || 150) || 150));
  return jres({ ok: true, v: 1, at: agg.at, total: items.length, more: items.length > n, items: items.slice(0, n) });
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
  return new Response(JSON.stringify({ ok: true, ready: ready(env), kv: !!env.GATE_KV, inbox: inboxOn(env), read: !!env.GH_READ_TOKEN, tree: env.DOCS_TREE || '', v: VERSION }), {
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex', 'X-Content-Type-Options': 'nosniff' },
  });
}

// ── 저장소 자료 읽기(로그인 뒤, 공개 주소가 안 될 때만) ─────────────────
// 가지 이름에는 / 가 없다(이 저장소의 자료 가지는 모두 한 마디). 부르는 쪽: docs/ghraw.js
async function ghRead(env, url) {
  if (!env.GH_READ_TOKEN) return plain('', 404);
  const api = ghTarget(url);
  if (!api) return plain('', 404);
  const c = new AbortController(), t = setTimeout(() => c.abort(), 20000);
  let r;
  try {
    r = await fetch(api.url, { signal: c.signal, redirect: 'follow', headers: {
      Authorization: 'Bearer ' + env.GH_READ_TOKEN, Accept: api.raw ? 'application/vnd.github.raw+json' : 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'kospi-web' } });
  } catch (e) { return plain('', 504); } finally { clearTimeout(t); }
  if (!r.ok) { try { await r.body?.cancel(); } catch (e) { /* 버림 */ } return plain('', r.status === 404 ? 404 : 502); }
  const h = new Headers({ 'Cache-Control': 'no-store', 'Content-Type': api.type });
  for (const k of ['x-ratelimit-remaining', 'x-ratelimit-reset']) { const v = r.headers.get(k); if (v) h.set(k, v); }
  secure(h);
  return new Response(r.body, { status: 200, headers: h });
}

// 주소 → GitHub API 주소(내보내지 않을 것이면 null)
function ghTarget(url) {
  let s; try { s = url.pathname.slice(GH_PREFIX.length).split('/').map(decodeURIComponent); } catch (e) { return null; }
  const base = 'https://api.github.com/repos/' + REPO;
  if (s.join('/') === 'api/actions/runs') {
    const n = Math.min(100, Math.max(1, parseInt(url.searchParams.get('per_page') || '60', 10) || 60));
    return { url: base + '/actions/runs?exclude_pull_requests=true&per_page=' + n, raw: false, type: 'application/json; charset=utf-8' };
  }
  const ref = s[0], path = s.slice(1);
  if (!ref || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$/.test(ref) || ref === 'kis-token' || ref === 'api') return null;
  if (!path.length || path.some((x) => !x || x[0] === '.' || /[\\/\u0000-\u001f]/.test(x))) return null;
  const m = /\.(json|csv)(\.gz)?$/.exec(path[path.length - 1]);
  if (!m) return null;
  return {
    url: base + '/contents/' + path.map(encodeURIComponent).join('/') + '?ref=' + encodeURIComponent(ref), raw: true,
    type: m[2] ? 'application/gzip' : m[1] === 'json' ? 'application/json; charset=utf-8' : 'text/csv; charset=utf-8',
  };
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
