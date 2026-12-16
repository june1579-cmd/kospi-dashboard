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
  constructor() { this.m = new Map(); this.puts = 0; this.broken = false; }
  async get(k) { if (this.broken) throw new Error('kv down'); return this.m.has(k) ? this.m.get(k) : null; }
  async put(k, v) { if (this.broken) throw new Error('kv down'); this.puts++; this.m.set(k, String(v)); }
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

console.log(`관문 점검: 통과 ${pass} · 실패 ${fail}`);
process.exit(fail ? 1 : 0);
