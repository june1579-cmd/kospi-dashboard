// 잠금 관문 점검(node web-gate/test.mjs) — 가짜 정적 파일·가짜 KV 로 돌린다. 시험 비밀번호는 여기서 무작위로 만든다(실제 비밀번호 아님).
// 배포 워크플로가 배포 전에 돌린다. 하나라도 틀리면 배포하지 않는다.
import worker from './worker.js';

const PW = 'test-' + Math.random().toString(36).slice(2, 10);
const SK = Array.from(crypto.getRandomValues(new Uint8Array(32)), (b) => b.toString(16).padStart(2, '0')).join('');
const H = 'https://kospi-web.example.workers.dev';
const te = new TextEncoder();
let pass = 0, fail = 0;
function ok(c, msg) { if (c) pass++; else { fail++; console.log('✗', msg); } }

class KV {
  constructor() { this.m = new Map(); this.puts = 0; this.lists = 0; this.broken = false; this.noput = false; this.ttl = new Map(); }
  async get(k) { if (this.broken) throw new Error('kv down'); return this.m.has(k) ? this.m.get(k) : null; }
  async put(k, v, o) { if (this.broken || this.noput) throw new Error('kv down'); this.puts++; this.m.set(k, String(v)); this.ttl.set(k, (o && o.expirationTtl) || 0); }
  async list(o) {   // 실제 KV 처럼 이름순
    if (this.broken) throw new Error('kv down');
    this.lists++;
    const pre = (o && o.prefix) || '', lim = (o && o.limit) || 1000;
    const names = [...this.m.keys()].filter((k) => k.startsWith(pre)).sort();
    return { keys: names.slice(0, lim).map((name) => ({ name })), list_complete: names.length <= lim };
  }
}
const FILES = {
  '/kospi-dashboard/': ['<html><body>코스피 대시보드 관심 100칸</body></html>', 'text/html; charset=utf-8'],
  '/kospi-dashboard/data/a.json': ['{"a":1}', 'application/json'],
  '/kospi-dashboard/webnav.js': ['/*nav*/', 'text/javascript'],
};
const ASSETS = {
  async fetch(req) {
    const u = new URL(req.url);
    if (u.pathname === '/kospi-dashboard/watch') return new Response(null, { status: 307, headers: { Location: '/kospi-dashboard/watch/' } });
    const f = FILES[u.pathname];
    if (!f) return new Response('nf', { status: 404 });
    if (req.headers.get('If-None-Match') === '"e1"') return new Response(null, { status: 304, headers: { ETag: '"e1"' } });
    return new Response(req.method === 'HEAD' ? null : f[0], { headers: { 'Content-Type': f[1], ETag: '"e1"', 'Cache-Control': 'public, max-age=0, must-revalidate' } });
  },
};
const mkEnv = (o) => Object.assign({ ASSETS, GATE_KV: new KV(), WEB_PASSWORD: PW, SESSION_KEY: SK, DOCS_TREE: 'tree123' }, o || {});
const nav = { 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document', Accept: 'text/html' };
const xhr = { 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty', Accept: '*/*' };
const go = (env, path, init) => worker.fetch(new Request(H + path, init), env, { waitUntil() {} });
const loginReq = (pw, next, ip, extra) => ({
  method: 'POST', redirect: 'manual',
  headers: Object.assign({ 'Content-Type': 'application/x-www-form-urlencoded', Origin: H, 'CF-Connecting-IP': ip || '1.1.1.1' }, extra || {}),
  body: new URLSearchParams({ password: pw, next: next || '/kospi-dashboard/' }).toString(),
});
const cookieOf = (r) => { const c = r.headers.get('Set-Cookie') || ''; const m = /__Host-kw=([^;]*)/.exec(c); return m ? m[1] : ''; };
async function sign(env, exp) {   // worker.js 와 같은 방식으로 직접 서명(만료 쿠키 시험용)
  const raw = await crypto.subtle.digest('SHA-256', te.encode('kospi-web/session/v1\u0000' + env.SESSION_KEY + '\u0000' + env.WEB_PASSWORD.trim()));
  const key = await crypto.subtle.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const s = new Uint8Array(await crypto.subtle.sign('HMAC', key, te.encode('v1.' + exp)));
  return 'v1.' + exp + '.' + Buffer.from(s).toString('base64url');
}

// 1) 로그인 전: 잠금 화면만, 내용 없음
{
  const env = mkEnv();
  const r = await go(env, '/kospi-dashboard/', { headers: nav });
  const t = await r.text();
  ok(r.status === 401, '잠금 화면은 401');
  ok(t.includes('name="password"') && t.includes('action="/__login"'), '잠금 화면에 비밀번호 칸');
  ok(!/코스피|관심|대시보드|kospi|선물|수급/i.test(t.replace(/\/kospi-dashboard\//g, '')), '잠금 화면에 판 이름·내용 없음');
  ok(/script-src 'nonce-/.test(r.headers.get('Content-Security-Policy') || ''), '잠금 화면 CSP');
  ok(r.headers.get('Cache-Control') === 'no-store', '잠금 화면 저장 안 함');
  ok((r.headers.get('X-Robots-Tag') || '').includes('noindex'), '검색 막음');
  const r2 = await go(env, '/kospi-dashboard/data/a.json', { headers: xhr });
  ok(r2.status === 401 && (await r2.text()) === '', '자료 부르기는 빈 401');
  const r3 = await go(env, '/kospi-dashboard/webnav.js', { headers: { 'Sec-Fetch-Mode': 'no-cors', 'Sec-Fetch-Dest': 'script' } });
  ok(r3.status === 401 && (await r3.text()) === '', '스크립트도 빈 401');
  const r4 = await go(env, '/kospi-dashboard/watch/?x=1', { headers: nav });
  ok((await r4.text()).includes('value="/kospi-dashboard/watch/?x=1"'), '로그인 뒤 돌아갈 곳 = 연 주소');
  const r5 = await go(env, '/', { headers: nav, redirect: 'manual' });
  ok(r5.status === 302 && r5.headers.get('Location') === '/kospi-dashboard/', '/ → /kospi-dashboard/');
  const r6 = await go(env, '/robots.txt', {});
  ok((await r6.text()).includes('Disallow: /'), 'robots');
  const h = await (await go(env, '/__gate/health', {})).json();
  ok(h.ready === true && h.tree === 'tree123' && h.kv === true, '준비 상태');
  const r7 = await go(env, '/kospi-dashboard/', { method: 'HEAD', headers: nav });
  ok(r7.status === 401 && (await r7.text()) === '', 'HEAD 잠금');
}

// 2) 로그인: 틀림 → 다시 잠금 화면(오류), 맞음 → 쿠키, 쿠키로 열림
{
  const env = mkEnv();
  const t0 = Date.now();
  const bad = await go(env, '/__login', loginReq('nope', '/kospi-dashboard/watch/'));
  ok(bad.status === 303 && /^\/__login\?e=e&next=%2Fkospi-dashboard%2Fwatch%2F$/.test(bad.headers.get('Location')), '틀림 → 잠금 화면(e)');
  ok(Date.now() - t0 >= 700, '틀린 답은 늦게');
  ok(!bad.headers.get('Set-Cookie'), '틀리면 쿠키 없음');
  const msg = await (await go(env, bad.headers.get('Location'), { headers: nav })).text();
  ok(msg.includes('비밀번호가 맞지 않습니다'), '오류 글');
  const good = await go(env, '/__login', loginReq('  ' + PW + ' ', '/kospi-dashboard/watch/'));
  const sc = good.headers.get('Set-Cookie') || '';
  ok(good.status === 303 && good.headers.get('Location') === '/kospi-dashboard/watch/', '맞음 → 돌아갈 곳');
  ok(/__Host-kw=v1\.\d+\.[A-Za-z0-9_-]{43}; Path=\/; Max-Age=2592000; Secure; HttpOnly; SameSite=Lax/.test(sc), '쿠키 속성');
  const ck = cookieOf(good);
  const r = await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) });
  ok(r.status === 200 && (await r.text()).includes('코스피'), '쿠키로 열림');
  ok(r.headers.get('Cache-Control') === 'private, no-cache', '내용은 개인 저장만');
  ok(!r.headers.get('Set-Cookie'), '새 쿠키는 연장 때만');
  ok((r.headers.get('Content-Security-Policy') || '') === "frame-ancestors 'self'", '다른 사이트 창에 못 넣음');
  const rj = await go(env, '/kospi-dashboard/data/a.json?t=1', { headers: Object.assign({ Cookie: 'a=b; __Host-kw=' + ck + '; c=d' }, xhr) });
  ok(rj.status === 200 && (await rj.text()) === '{"a":1}' && rj.headers.get('Content-Type') === 'application/json', '자료 열림');
  const r304 = await go(env, '/kospi-dashboard/data/a.json', { headers: Object.assign({ Cookie: '__Host-kw=' + ck, 'If-None-Match': '"e1"' }, xhr) });
  ok(r304.status === 304, '304 그대로');
  const rh = await go(env, '/kospi-dashboard/', { method: 'HEAD', headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) });
  ok(rh.status === 200 && (await rh.text()) === '', 'HEAD 열림');
  const rr = await go(env, '/kospi-dashboard/watch', { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav), redirect: 'manual' });
  ok(rr.status === 307 && rr.headers.get('Location') === '/kospi-dashboard/watch/', '끝 / 붙이기');
  const nf = await go(env, '/kospi-dashboard/nothing.json', { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) });
  ok(nf.status === 404, '없는 파일 404');
  for (const p of ['/kospi-dashboard/_config.yml', '/kospi-dashboard/.git/config', '/kospi-dashboard/%2e%2e/x', '/kospi-dashboard/a%2f..%2fb', '/kospi-dashboard//x', '/other/']) {
    const x = await go(env, p, { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) });
    ok(x.status === 404, '막는 경로 ' + p);
  }
  const pst = await go(env, '/kospi-dashboard/', { method: 'POST', headers: { Cookie: '__Host-kw=' + ck } });
  ok(pst.status === 405, 'POST 막음');
  // 쿠키 위조·만료·비밀번호 바뀜
  const forged = ck.slice(0, -2) + (ck.endsWith('AA') ? 'BB' : 'AA');
  ok((await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + forged }, nav) })).status === 401, '위조 쿠키 거부');
  const longer = ck.replace(/^v1\.(\d+)/, (m, e) => 'v1.' + (+e - 1000));
  ok((await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + longer }, nav) })).status === 401, '만료를 고친 쿠키 거부(서명 불일치)');
  const old = await sign(env, Math.floor(Date.now() / 1000) - 10);
  ok((await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + old }, nav) })).status === 401, '만료 쿠키 거부');
  const soon = await sign(env, Math.floor(Date.now() / 1000) + 3 * 86400);
  const rs = await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + soon }, nav) });
  ok(rs.status === 200 && /__Host-kw=v1\./.test(rs.headers.get('Set-Cookie') || ''), '곧 끝나는 쿠키는 연장');
  const rs2 = await go(env, '/kospi-dashboard/data/a.json', { headers: Object.assign({ Cookie: '__Host-kw=' + soon }, xhr) });
  ok(rs2.status === 200 && !rs2.headers.get('Set-Cookie'), '자료 요청에서는 연장 안 함');
  const env2 = mkEnv({ WEB_PASSWORD: PW + 'x' });
  ok((await go(env2, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) })).status === 401, '비밀번호 바뀌면 다시 로그인');
  const env3 = mkEnv({ SESSION_KEY: SK.replace(/^./, (c) => (c === 'a' ? 'b' : 'a')) });
  ok((await go(env3, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + ck }, nav) })).status === 401, '세션 열쇠 바뀌면 다시 로그인');
  // 잠그기
  const lo = await go(env, '/__logout', { redirect: 'manual' });
  ok(lo.status === 303 && /__Host-kw=; Path=\/; Max-Age=0/.test(lo.headers.get('Set-Cookie') || '') && lo.headers.get('Clear-Site-Data') === '"cache"', '잠그기');
}

// 3) 돌아갈 곳·출처 검사
{
  const env = mkEnv();
  for (const n of ['https://evil.example/', '//evil.example/', '/__logout', '/kospi-dashboard/"><script>alert(1)</script>', '/kospi-dashboard/\\evil', 'javascript:alert(1)']) {
    const r = await go(env, '/__login', loginReq(PW, n, '2.2.2.' + Math.floor(Math.random() * 200)));
    ok(r.headers.get('Location') === '/kospi-dashboard/', '돌아갈 곳 막음 ' + n);
  }
  const lk = await (await go(env, '/__login?next=' + encodeURIComponent('/kospi-dashboard/"><b>x'), { headers: nav })).text();
  ok(!lk.includes('"><b>x') && lk.includes('value="/kospi-dashboard/"'), '잠금 화면 글 막기');
  const x = await go(env, '/__login', loginReq(PW, '/kospi-dashboard/', '3.3.3.3', { Origin: 'https://evil.example' }));
  ok(x.status === 403 && !x.headers.get('Set-Cookie'), '다른 사이트에서 보낸 로그인 거부');
  const hs = await go(env, '/__login', loginReq(PW, '/kospi-dashboard/fo/#s11', '3.3.3.4'));
  ok(hs.headers.get('Location') === '/kospi-dashboard/fo/#s11', '# 지킴');
}

// 4) 틀린 시도 막기: 한 주소 5번, 전체 30번, KV 고장
{
  const env = mkEnv();
  for (let i = 0; i < 5; i++) await go(env, '/__login', loginReq('bad' + i, '', '9.9.9.9'));
  const r = await go(env, '/__login', loginReq(PW, '', '9.9.9.9'));
  ok(r.headers.get('Location').startsWith('/__login?e=w') && !r.headers.get('Set-Cookie'), '한 주소 5번 틀리면 맞아도 잠시 막음');
  const other = await go(env, '/__login', loginReq(PW, '', '8.8.8.8'));
  ok(!!other.headers.get('Set-Cookie'), '다른 주소는 됨');
  ok(env.GATE_KV.puts === 10, 'KV 쓰기는 틀릴 때 2번씩(' + env.GATE_KV.puts + ')');
  const w = await (await go(env, '/__login?e=w', { headers: nav })).text();
  ok(w.includes('잠시 막혔습니다'), '막힘 글');
}
{
  const env = mkEnv();
  for (let i = 0; i < 30; i++) await go(env, '/__login', loginReq('x', '', '10.0.' + Math.floor(i / 4) + '.' + i));
  const r = await go(env, '/__login', loginReq(PW, '', '11.11.11.11'));
  ok(r.headers.get('Location').startsWith('/__login?e=w'), '전체 30번 틀리면 모두 잠시 막음');
}
{
  const env = mkEnv();
  env.GATE_KV.broken = true;
  const r = await go(env, '/__login', loginReq(PW, '', '12.12.12.12'));
  ok(r.headers.get('Location').startsWith('/__login?e=w'), 'KV 고장이면 새 로그인 막음(닫는 쪽)');
}
// 이 Worker 의 기기 안 기억은 위 시험들이 같이 쓰므로(실제와 같음) 마지막에 둔다

// 5) 준비 안 됨(비밀번호 없음) → 아무도 못 들어옴
{
  const env = mkEnv({ WEB_PASSWORD: undefined });
  const h = await (await go(env, '/__gate/health', {})).json();
  ok(h.ready === false, '비밀번호 없으면 준비 안 됨');
  const r = await go(env, '/__login', loginReq('', '', '13.13.13.13'));
  ok(!r.headers.get('Set-Cookie') && r.headers.get('Location').startsWith('/__login?e='), '비밀번호 없으면 로그인 불가');
  const s = await sign(mkEnv({ WEB_PASSWORD: '' + PW }), Math.floor(Date.now() / 1000) + 86400 * 20);
  ok((await go(env, '/kospi-dashboard/', { headers: Object.assign({ Cookie: '__Host-kw=' + s }, nav) })).status === 401, '비밀번호 없으면 쿠키도 안 받음');
  const env2 = mkEnv({ SESSION_KEY: 'short' });
  ok((await (await go(env2, '/__gate/health', {})).json()).ready === false, '세션 열쇠 짧으면 준비 안 됨');
}

// 6) 알림함(2026-12-24): 열쇠로만 넣고, 로그인한 기기(또는 열쇠)만 읽는다
{
  const IK = Array.from(crypto.getRandomValues(new Uint8Array(32)), (b) => b.toString(16).padStart(2, '0')).join('');
  const env = mkEnv({ INBOX_KEY: IK });
  const post = (body, key, e) => go(e || env, '/__gate/inbox', { method: 'POST', headers: Object.assign({ 'Content-Type': 'application/json' }, key === null ? {} : { 'X-Inbox-Key': key === undefined ? IK : key }), body: typeof body === 'string' ? body : JSON.stringify(body) });
  const item = (text, o) => Object.assign({ src: 'watchdog', sys: '감시', kind: 'watch', text, link: 'https://kospi-web.june1579.workers.dev/kospi-dashboard/ops/' }, o || {});
  const ck = { Cookie: '__Host-kw=' + await sign(env, Math.floor(Date.now() / 1000) + 86400 * 20) };   // 위 시험들이 틀린 시도 한도를 채웠으므로 로그인 대신 직접 서명

  ok((await (await go(env, '/__gate/health', {})).json()).inbox === true, '상태에 알림함 준비 표시');
  ok((await (await go(mkEnv(), '/__gate/health', {})).json()).inbox === false, '열쇠 없으면 알림함 꺼짐');
  ok((await post({ items: [item('a')] }, undefined, mkEnv())).status === 503, '열쇠가 안 들어간 관문은 받지 않음(503)');
  ok((await go(mkEnv(), '/__gate/inbox', { headers: xhr })).status === 401, '꺼진 알림함도 로그인 전에는 401');
  ok((await post({ items: [item('a')] }, null)).status === 403, '열쇠 없이 넣기 → 403');
  ok((await post({ items: [item('a')] }, 'x'.repeat(64))).status === 403, '틀린 열쇠 → 403');
  ok((await post({ items: [item('a')] }, IK.slice(0, 20))).status === 403, '짧은 열쇠 → 403');
  ok(env.GATE_KV.puts === 0, '거절한 요청은 아무것도 쓰지 않음');
  const r0 = await go(env, '/__gate/inbox', { headers: xhr });
  ok(r0.status === 401 && (await r0.text()) === '', '로그인 없이 읽기 → 빈 401');
  ok((await go(env, '/__gate/inbox', { method: 'DELETE', headers: { 'X-Inbox-Key': IK } })).status === 405, '다른 방식은 405');
  ok((await post('not json')).status === 400, '깨진 본문 → 400');
  ok((await post({ items: [] })).status === 400, '빈 묶음 → 400');
  ok((await post({ items: [{ text: '   ' }] })).status === 400, '빈 글 → 400');
  ok((await post({ items: Array.from({ length: 31 }, (_, i) => item('m' + i)) })).status === 400, '한 번에 30통 넘으면 400');

  const p1 = await post({ items: [item('[감시] 첫 글'), { text: '' }, item('[수집 멈춤] 둘째', { kind: 'halt', sub: 'stop' })] });
  const j1 = await p1.json();
  ok(p1.status === 200 && j1.ok && j1.got === 2 && j1.added === 2, '두 통 받음(빈 글 하나는 버림)');
  ok(j1.res.length === 3 && j1.res[1] === null && j1.res[0].fresh && j1.res[2].fresh && /^[0-9a-f]{16}$/.test(j1.res[0].id), '보낸 순서대로 결과');
  ok(p1.headers.get('Cache-Control') === 'private, no-store' && (p1.headers.get('X-Robots-Tag') || '').includes('noindex'), '결과는 저장 안 함');
  const g1 = await (await go(env, '/__gate/inbox', { headers: Object.assign({}, ck, xhr) })).json();
  ok(g1.ok && g1.items.length === 2 && g1.total === 2 && g1.more === false, '로그인한 기기는 읽음');
  ok(g1.items.every((x) => x.id && x.t > 0 && x.src === 'watchdog' && x.sys === '감시' && x.k === 0 && x.link.endsWith('/ops/')), '글 칸');
  ok((await (await go(env, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).json()).items.length === 2, '열쇠로도 읽음');

  // 같은 글(같은 날·같은 곳)은 한 번만
  const p2 = await (await post({ items: [item('[감시] 첫 글'), item('셋째')] })).json();
  ok(p2.res[0].fresh === false && p2.res[1].fresh === true && p2.added === 1, '같은 글은 다시 넣지 않음');
  const p2b = await (await post({ items: [item('[감시] 첫 글')] })).json();
  const putsBefore = env.GATE_KV.puts;
  ok(p2b.added === 0 && p2b.res[0].fresh === false, '모두 겹치면 넣지 않음');
  await post({ items: [item('[감시] 첫 글')] });
  ok(env.GATE_KV.puts === putsBefore, '겹치는 글만 오면 쓰지 않음');
  ok((await (await post({ items: [item('[감시] 첫 글', { src: 'paper' })] })).json()).res[0].fresh === true, '보낸 곳이 다르면 다른 글');

  // 새것이 위 · since · head · n
  const g2 = await (await go(env, '/__gate/inbox', { headers: ck })).json();
  ok(g2.items.length === 4 && g2.items.every((x, i) => i === 0 || g2.items[i - 1].t >= x.t), '새 글이 위');
  const hd = await (await go(env, '/__gate/inbox?head=1&since=0', { headers: ck })).json();
  ok(hd.n === 4 && hd.halt === 1 && hd.last === g2.items[0].t && hd.items === undefined, '머리만 읽기(수·멈춤 수·마지막 시각)');
  ok((await (await go(env, '/__gate/inbox?head=1&since=' + (Date.now() + 1000), { headers: ck })).json()).n === 0, 'since 뒤 글만 셈');
  const g3 = await (await go(env, '/__gate/inbox?n=2', { headers: ck })).json();
  ok(g3.items.length === 2 && g3.more === true && g3.total === 4, 'n 개만');

  // 고르기: 종류·주소·길이·시각
  const p3 = await (await post({ items: [item('x1', { kind: 'nope', sub: 'BAD SUB', src: 'a b', link: 'javascript:alert(1)', t: 5 }), item('긴'.repeat(3000), { link: 'http://x.test/' })] })).json();
  const g4 = (await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items;
  const x1 = g4.find((x) => x.text === 'x1'), lg = g4.find((x) => x.text.startsWith('긴긴'));
  ok(p3.added === 2 && x1.kind === 'etc' && x1.sub === '' && x1.src === 'unknown' && x1.link === '' && Math.abs(x1.t - Date.now()) < 5000, '모르는 종류·나쁜 주소·옛 시각은 고쳐 받음');
  ok(lg.text.length === 1500 && lg.text.endsWith('…') && lg.link === '', '긴 글은 자름 · http 주소는 버림');

  // 카톡 결과 적기
  const idA = g2.items.find((x) => x.text === '[수집 멈춤] 둘째').id;
  const mk = await (await post({ mark: [{ id: idA, k: 1 }, { id: 'nope', k: 1 }, { id: idA, k: 9 }] })).json();
  const g5 = (await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items;
  ok(mk.ok && mk.marked === 1 && g5.find((x) => x.id === idA).k === 1, '카톡 보냄 표시');
  ok((await (await post({ items: [item('넷째')] })).json()).kakao_today === 1, '오늘 카톡 보낸 수');
  const again = (await (await post({ items: [item('[수집 멈춤] 둘째', { kind: 'halt', sub: 'stop' }), item('넷째'), item('새 글', { k: 2 })] })).json()).res;
  ok(again[0].fresh === false && again[0].k === 1 && again[1].fresh === false && again[1].k === 0 && again[2].fresh === true && again[2].k === 2, '같은 글이면 그 글의 카톡 표시를 돌려줌(이미 보냈는지)');

  // once: 날짜가 바뀌어도 같은 글이면 한 번만(보충 발송용) — 보통 글은 날짜가 다르면 다른 글
  {
    const e5 = mkEnv({ INBOX_KEY: IK });
    const y = Date.now() - 86400e3;
    const a1 = (await (await post({ bulk: true, items: [item('[모의투자 12/23] 결과', { kind: 'paper', sub: 'daily', once: true, t: y, k: 1 }), item('보통 글', { t: y })] }, undefined, e5)).json()).res;
    const a2 = (await (await post({ items: [item('[모의투자 12/23] 결과', { kind: 'paper', sub: 'daily', once: true }), item('보통 글')] }, undefined, e5)).json()).res;
    ok(a2[0].fresh === false && a2[0].k === 1 && a2[0].id === a1[0].id && a2[1].fresh === true && a2[1].id !== a1[1].id, 'once 글은 날짜가 달라도 같은 글 · 보통 글은 다른 글');
  }
  // 시험 글은 따로(알림 창에 안 보임)
  const pt = await (await post({ test: true, items: [item('[시험] 경로 확인')] })).json();
  ok(pt.added === 1, '시험 글 받음');
  ok(!(await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items.some((x) => x.text.includes('[시험]')), '시험 글은 알림 창에 없음');
  ok((await (await go(env, '/__gate/inbox?tst=1', { headers: ck })).json()).items.every((x) => !x.text.includes('[시험]')), '로그인만으로는 시험 글을 못 봄');
  ok((await (await go(env, '/__gate/inbox?tst=1', { headers: { 'X-Inbox-Key': IK } })).json()).items.some((x) => x.text.includes('[시험]')), '열쇠로는 시험 글을 봄');
  ok([...env.GATE_KV.ttl.entries()].filter(([k]) => k.startsWith('inbox:t') ).every(([, v]) => v === 86400), '시험 글은 하루 뒤 사라짐');
  ok([...env.GATE_KV.ttl.entries()].filter(([k]) => k.startsWith('inbox:b:')).every(([, v]) => v === 90 * 86400), '받은 묶음은 90일');
  ok(env.GATE_KV.ttl.get('inbox:agg:v1') === 0, '최근 글 묶음은 기한 없음');

  // 겹쳐 쓰다 빠진 글 되살리기: 묶음은 있는데 최근 글 묶음에 없는 경우 → 다음 받기 때 들어옴
  const lost = { id: 'feedfeedfeedfeed', t: Date.now() - 1000, src: 'paper', sys: '모의투자 연구소', kind: 'paper', sub: 'daily', text: '빠졌던 글', link: '', k: 1 };
  await env.GATE_KV.put('inbox:b:' + String(9999999999999 - (Date.now() - 1000)).padStart(13, '0') + ':abcd1234', JSON.stringify({ t: Date.now() - 1000, items: [lost] }), { expirationTtl: 90 * 86400 });
  await post({ items: [item('다섯째')] });
  ok((await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items.some((x) => x.id === 'feedfeedfeedfeed'), '빠진 묶음을 되살림');
  // 최근 글 묶음이 깨져도 받은 묶음에서 다시 만든다
  await env.GATE_KV.put('inbox:agg:v1', '{broken');
  await post({ items: [item('여섯째')] });
  const g6 = (await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items;
  ok(g6.some((x) => x.text === '여섯째') && g6.some((x) => x.text === '[감시] 첫 글') && g6.some((x) => x.id === 'feedfeedfeedfeed'), '깨진 묶음 → 받은 묶음으로 다시 만듦');

  // KV 고장: 읽기 실패면 덮어쓰지 않고 503, 쓰기 실패면 507
  const before = env.GATE_KV.m.get('inbox:agg:v1');
  env.GATE_KV.broken = true;
  ok((await post({ items: [item('고장 중')] })).status === 503, 'KV 못 읽으면 503');
  ok((await go(env, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).status === 503, 'KV 못 읽으면 읽기도 503');
  env.GATE_KV.broken = false; env.GATE_KV.noput = true;
  ok((await post({ items: [item('쓰기 고장')] })).status === 507, 'KV 못 쓰면 507');
  env.GATE_KV.noput = false;
  ok(env.GATE_KV.m.get('inbox:agg:v1') === before, '고장 때 최근 글 묶음 그대로');

  // 지난 글 채우기(bulk): 옛 시각 그대로, 하루 한도에 안 셈
  const old = Date.now() - 10 * 86400e3;
  const pb = await (await post({ bulk: true, items: Array.from({ length: 120 }, (_, i) => item('지난 글 ' + i, { t: old + i * 60000, k: 1 })) })).json();
  const g7 = (await (await go(env, '/__gate/inbox?n=500', { headers: ck })).json()).items;
  ok(pb.added === 120 && g7.filter((x) => x.text.startsWith('지난 글')).every((x) => x.t >= old && x.t < old + 121 * 60000 && x.k === 1), '채우기는 옛 시각·카톡 표시 그대로');
  ok(g7[0].text === '여섯째', '채운 글은 시각 자리에(새 글이 위)');
  ok((await post({ bulk: true, items: [item('너무 옛 글', { t: Date.now() - 300 * 86400e3 })] })).status === 400, '200일 넘은 글은 받지 않음');

  // 하루 한도
  const env2 = mkEnv({ INBOX_KEY: IK });
  let last = 200;
  for (let i = 0; i < 14 && last === 200; i++) last = (await post({ items: Array.from({ length: 30 }, (_, j) => item('한도 ' + i + '-' + j)) }, undefined, env2)).status;
  const cnt = (await (await go(env2, '/__gate/inbox?head=1', { headers: { 'X-Inbox-Key': IK } })).json()).total;
  ok(last === 429 && cnt === 390, '하루 400통을 넘기는 묶음은 받지 않음(429) — 받은 ' + cnt);
  const env3 = mkEnv({ INBOX_KEY: IK });
  let st3 = 200, n3 = 0;
  for (let i = 0; i < 230 && st3 === 200; i++) { st3 = (await post({ items: [item('묶음 ' + i)] }, undefined, env3)).status; if (st3 === 200) n3++; }
  ok(st3 === 429 && n3 === 220, '하루 묶음 220개 한도 — 받은 ' + n3);
  ok(env3.GATE_KV.puts <= 440, 'KV 쓰기는 묶음마다 2번 — ' + env3.GATE_KV.puts);

  // 500통 넘으면 옛 글부터 밀려남
  const env4 = mkEnv({ INBOX_KEY: IK });
  for (let i = 0; i < 2; i++) await post({ bulk: true, items: Array.from({ length: 300 }, (_, j) => item('많이 ' + i + '-' + j, { t: Date.now() - 86400e3 * 5 + (i * 300 + j) * 1000 })) }, undefined, env4);
  const g8 = await (await go(env4, '/__gate/inbox?n=9999', { headers: { 'X-Inbox-Key': IK } })).json();
  ok(g8.total === 500 && g8.items.length === 500 && g8.items[0].text === '많이 1-299' && !g8.items.some((x) => x.text === '많이 0-0'), '최근 500통만 남김');

  // 거둠(잘못 나간 알림): mark 의 x — 글은 남되 새 글 수에서 빠지고, 묶음을 되살려도 거둔 채로 남는다
  {
    const env5 = mkEnv({ INBOX_KEY: IK });
    const p5 = await (await post({ items: [item('[멈출 위험] 잘못 나간 알림', { kind: 'halt', sub: 'risk' }), item('[수집 멈춤] 진짜 알림', { kind: 'halt', sub: 'stop' }), item('보통 글')] }, undefined, env5)).json();
    const bad = p5.res[0].id, good = p5.res[1].id;
    const h0 = await (await go(env5, '/__gate/inbox?head=1&since=0', { headers: { 'X-Inbox-Key': IK } })).json();
    ok(h0.n === 3 && h0.halt === 2, '거두기 전: 새 글 3 · 멈춤 2');
    const puts0 = env5.GATE_KV.puts;
    const m1 = await (await post({ mark: [{ id: bad, x: 1 }] }, undefined, env5)).json();
    ok(m1.ok && m1.marked === 1 && env5.GATE_KV.puts === puts0 + 2, '거둠 적기 — 최근 글 묶음 + 거둠 기록 묶음(쓰기 2번)');
    const h1 = await (await go(env5, '/__gate/inbox?head=1&since=0', { headers: { 'X-Inbox-Key': IK } })).json();
    ok(h1.n === 2 && h1.halt === 1 && h1.total === 3, '거둔 글은 새 글 수·멈춤 수에서 빠짐(글은 남음)');
    const g1 = (await (await go(env5, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).json()).items;
    ok(g1.find((x) => x.id === bad).x === 1 && g1.find((x) => x.id === good).x === undefined, '읽을 때 거둠 표시가 따라옴');
    ok((await (await post({ mark: [{ id: bad, x: 1 }] }, undefined, env5)).json()).marked === 0, '이미 거둔 글을 다시 거두면 바뀐 것 없음');
    ok((await (await post({ mark: [{ id: 'nope', x: 1 }, { id: good, x: 7 }] }, undefined, env5)).json()).marked === 0, '없는 글·모르는 값은 무시');
    // 같은 글이 같은 날 또 와도 거둔 채(다시 새 글이 되지 않음)
    const again = await (await post({ items: [item('[멈출 위험] 잘못 나간 알림', { kind: 'halt', sub: 'risk' })] }, undefined, env5)).json();
    ok(again.added === 0 && (await (await go(env5, '/__gate/inbox?head=1&since=0', { headers: { 'X-Inbox-Key': IK } })).json()).halt === 1, '거둔 글과 같은 글이 또 와도 그대로 거둔 채');
    // 최근 글 묶음이 사라져도 받은 묶음의 거둠 기록으로 되살림
    env5.GATE_KV.m.delete('inbox:agg:v1');
    await post({ items: [item('되살린 뒤 새 글')] }, undefined, env5);
    const g2 = (await (await go(env5, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).json()).items;
    ok(g2.length === 4 && g2.find((x) => x.id === bad).x === 1 && g2.find((x) => x.id === good).x === undefined, '묶음을 되살려도 거둔 글은 거둔 채');
    // 되돌리기(x: 0) — 그 뒤 다시 되살려도 되돌린 채(가장 새 기록이 이김)
    ok((await (await post({ mark: [{ id: bad, x: 0 }] }, undefined, env5)).json()).marked === 1, '거둠 되돌리기');
    ok((await (await go(env5, '/__gate/inbox?head=1&since=0', { headers: { 'X-Inbox-Key': IK } })).json()).halt === 2, '되돌리면 다시 셈');
    env5.GATE_KV.m.delete('inbox:agg:v1');
    await post({ items: [item('또 되살린 뒤')] }, undefined, env5);
    const g3 = (await (await go(env5, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).json()).items;
    ok(g3.find((x) => x.id === bad).x === undefined && g3.length === 5, '되돌린 뒤 되살려도 되돌린 채');
    // 카톡 표시와 거둠을 한 번에
    const m2 = await (await post({ mark: [{ id: good, k: 2 }, { id: good, x: 1 }] }, undefined, env5)).json();
    const g4 = (await (await go(env5, '/__gate/inbox', { headers: { 'X-Inbox-Key': IK } })).json()).items.find((x) => x.id === good);
    ok(m2.marked === 2 && g4.k === 2 && g4.x === 1, '카톡 표시와 거둠을 같이 적음');
    ok((await post({ mark: [{ id: good, x: 0 }] }, 'x'.repeat(64), env5)).status === 403, '거둠도 열쇠가 있어야 함');
  }

  // 로그인 뒤 일반 경로는 그대로(알림함 경로가 다른 길을 막지 않음)
  ok((await go(env, '/kospi-dashboard/', { headers: Object.assign({}, ck, nav) })).status === 200, '판은 그대로 열림');
  ok((await go(env, '/__gate/inboxx', { headers: Object.assign({}, ck, nav) })).status === 404, '비슷한 다른 경로는 없는 쪽');
}

// 7) 저장소 자료 읽기 예비 길(2027-01-02): 로그인 뒤에만, 열쇠가 있을 때만, 자료 파일만
{
  const TK = 'test-read-' + Math.random().toString(36).slice(2, 12);
  const env = mkEnv({ GH_READ_TOKEN: TK }), off = mkEnv();
  const c1 = { Cookie: '__Host-kw=' + await sign(env, Math.floor(Date.now() / 1000) + 86400) }, c0 = { Cookie: '__Host-kw=' + await sign(off, Math.floor(Date.now() / 1000) + 86400) };
  const real = globalThis.fetch, calls = []; let mode = 'ok';
  globalThis.fetch = async (u, o) => {
    calls.push({ u: String(u), h: (o && o.headers) || {} });
    if (mode === 'down') throw new Error('net');
    if (mode !== 'ok') return new Response('{"message":"x"}', { status: +mode });
    return new Response('{"v":1}', { status: 200, headers: { 'Content-Type': 'application/vnd.github.raw+json; charset=utf-8', 'x-ratelimit-remaining': '4990', 'x-ratelimit-reset': '1800000000', 'Set-Cookie': 'a=b' } });
  };
  const G = '/__gate/gh/';
  // 로그인 전: 자료 부르기는 빈 401, 주소창은 잠금 화면 — GitHub 에 묻지 않음
  let r = await go(env, G + 'datahub-data/status.json', { headers: xhr });
  ok(r.status === 401 && (await r.text()) === '' && calls.length === 0, '로그인 전에는 빈 401(GitHub 에 묻지 않음)');
  r = await go(env, G + 'datahub-data/status.json', { headers: nav });
  ok(r.status === 401 && calls.length === 0, '로그인 전 주소창도 잠금 화면');
  // 열쇠가 없으면(저장소가 공개인 동안) 로그인해도 404
  r = await go(off, G + 'datahub-data/status.json', { headers: Object.assign({}, c0, xhr) });
  ok(r.status === 404 && calls.length === 0, '열쇠가 없으면 404(GitHub 에 묻지 않음)');
  // 되는 것: 자료 파일
  r = await go(env, G + 'datahub-data/status.json?t=1', { headers: Object.assign({}, c1, xhr) });
  ok(r.status === 200 && (await r.text()) === '{"v":1}', '자료 파일을 읽음');
  ok(calls.length === 1 && calls[0].u === 'https://api.github.com/repos/june1579-cmd/kospi-dashboard/contents/status.json?ref=datahub-data', '가지·경로를 맞게 옮김 ' + (calls[0] || {}).u);
  ok(calls[0].h.Authorization === 'Bearer ' + TK && /raw/.test(calls[0].h.Accept), '읽기 열쇠·원문으로 물음');
  ok(/no-store/.test(r.headers.get('Cache-Control')) && /noindex/.test(r.headers.get('X-Robots-Tag')) && !r.headers.get('Set-Cookie') && r.headers.get('x-ratelimit-remaining') === '4990', '저장하지 않음·바깥 쿠키를 옮기지 않음');
  ok(![...r.headers.values()].join(' ').includes(TK), '응답에 열쇠가 없음');
  for (const [p, want] of [['main/docs/fo/data/usx.json', '/contents/docs/fo/data/usx.json?ref=main'], ['samsung-data/t/2026-12-30.json.gz', '/contents/t/2026-12-30.json.gz?ref=samsung-data'], ['stockpat-web/s/005930.json.gz', '/contents/s/005930.json.gz?ref=stockpat-web'],
    ['vp-data/daily/%EC%A2%85%EB%AA%A9.csv', '/contents/daily/%EC%A2%85%EB%AA%A9.csv?ref=vp-data']]) {
    calls.length = 0; r = await go(env, G + p, { headers: Object.assign({}, c1, xhr) });
    ok(r.status === 200 && calls.length === 1 && calls[0].u.endsWith(want), '읽음 ' + p + ' → ' + (calls[0] || {}).u);
  }
  // 실행 목록: 정한 물음만(다른 물음은 떼어 냄), 한 번에 100개까지
  calls.length = 0; r = await go(env, G + 'api/actions/runs?per_page=500&status=x', { headers: Object.assign({}, c1, xhr) });
  ok(r.status === 200 && calls[0].u === 'https://api.github.com/repos/june1579-cmd/kospi-dashboard/actions/runs?exclude_pull_requests=true&per_page=100', '실행 목록은 정한 물음만 ' + (calls[0] || {}).u);
  // 안 되는 것: 코드·문서·워크플로·토큰 보관 가지·위로 가기·다른 API·쓰기
  for (const p of ['main/paper/core.py', 'main/README.md', 'main/.github/workflows/update.yml', 'main/docs/webnav.js', 'kis-token/token.json', 'main/..%2f..%2fx.json', 'main/%2e%2e/x.json', 'main/.hidden/x.json', 'main/a%2Fb.json', 'main', 'main/', '', 'main//x.json',
    'api/actions/secrets', 'api/actions/variables', 'api/contents/x.json', 'feat%2Fx/y.json', 'main/x.json.py', 'main/%zz.json']) {
    calls.length = 0; r = await go(env, G + p, { headers: Object.assign({}, c1, xhr) });
    ok(r.status === 404 && calls.length === 0, '내보내지 않음 ' + p + ' → ' + r.status + ' ' + (calls[0] || {}).u);
  }
  calls.length = 0; r = await go(env, G + 'main/a.json', { method: 'POST', headers: Object.assign({}, c1, xhr), body: 'x' });
  ok(r.status === 405 && calls.length === 0, '쓰기는 받지 않음');
  // GitHub 이 못 줄 때: 본문 없이 상태만
  for (const [m, want] of [['404', 404], ['401', 502], ['403', 502], ['500', 502], ['down', 504]]) {
    mode = m; r = await go(env, G + 'main/a.json', { headers: Object.assign({}, c1, xhr) });
    ok(r.status === want && (await r.text()) === '', 'GitHub ' + m + ' → ' + r.status);
  }
  globalThis.fetch = real;
}

// 8) 판 쪽 예비 길(docs/ghraw.js): 공개 주소가 되면 그대로, 안 되면 관문으로
{
  const { readFileSync } = await import('node:fs');
  const src = readFileSync(new URL('../docs/ghraw.js', import.meta.url), 'utf8');
  const RAW = 'https://raw.githubusercontent.com/june1579-cmd/kospi-dashboard/', API = 'https://api.github.com/repos/june1579-cmd/kospi-dashboard/';
  const page = (host, answer) => {   // 가짜 창 — 부른 주소를 적고 answer 로 답함
    const log = [], w = { fetch: async (u) => { u = typeof u === 'string' ? u : u.url; log.push(u); const a = answer(u); if (a instanceof Error) throw a; return new Response('b', { status: a }); } };
    new Function('window', 'location', src)(w, { hostname: host });
    return { w, log };
  };
  const GH = 'kospi-web.example.workers.dev';
  let p = page(GH, () => 200), r = await p.w.fetch(RAW + 'main/a.json?v=1', { cache: 'no-store' });
  ok(r.status === 200 && p.log.length === 1 && p.log[0].startsWith(RAW), '공개 주소가 되면 한 번만, 그대로');
  p = page(GH, (u) => u.startsWith('/') ? 200 : 404);
  r = await p.w.fetch(RAW + 'samsung-data/t/x.json.gz?t=1');
  ok(r.status === 200 && p.log[1] === '/__gate/gh/samsung-data/t/x.json.gz?t=1', '404 면 관문으로 ' + p.log[1]);
  await p.w.fetch(RAW + 'main/b.json'); ok(p.log.length === 3 && p.log[2] === '/__gate/gh/main/b.json', '한 번 막힌 것을 알면 그 뒤로는 관문부터');
  r = await p.w.fetch(API + 'actions/runs?per_page=60'); ok(r.status === 200 && p.log[3] === '/__gate/gh/api/actions/runs?per_page=60', '실행 목록도 관문으로');
  p = page(GH, (u) => u.startsWith('/') ? 404 : 404); r = await p.w.fetch(RAW + 'main/none.json');
  ok(r.status === 404 && p.log.length === 2, '둘 다 없으면 처음 답 그대로');
  p = page(GH, (u) => u.startsWith('/') ? 200 : new TypeError('net')); r = await p.w.fetch(RAW + 'main/a.json'); ok(r.status === 200, '연결이 안 되면 관문으로');
  p = page(GH, (u) => u.startsWith('/') ? 404 : new TypeError('net')); let e1 = ''; try { await p.w.fetch(RAW + 'main/a.json'); } catch (e) { e1 = e.message; } ok(e1 === 'net', '둘 다 안 되면 처음 오류 그대로');
  p = page(GH, () => { const e = new Error('끊음'); e.name = 'AbortError'; return e; }); e1 = ''; try { await p.w.fetch(RAW + 'main/a.json'); } catch (e) { e1 = e.name; } ok(e1 === 'AbortError' && p.log.length === 1, '판이 스스로 끊은 것은 다시 묻지 않음');
  p = page(GH, () => 404); await p.w.fetch('data/x.json'); await p.w.fetch('https://kospi-rt-relay.june1579.workers.dev/last'); await p.w.fetch('https://raw.githubusercontent.com/someone/else/main/a.json');
  ok(p.log.length === 3, '다른 주소는 건드리지 않음');
  p = page('example.com', () => 404); await p.w.fetch(RAW + 'main/a.json'); ok(p.log.length === 1, '관문 주소가 아니면 아무것도 하지 않음');
  p = page(GH, () => 500); r = await p.w.fetch(RAW + 'main/a.json'); ok(r.status === 500 && p.log.length === 1, '잠깐 오류(5xx)는 전처럼 판이 처리');
}

console.log(`관문 점검: 통과 ${pass} · 실패 ${fail}`);
process.exit(fail ? 1 : 0);
