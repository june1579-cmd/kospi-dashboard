// 총괄 실시간 창구 로컬 점검 — 가짜 GitHub·가짜 중계로 /hub·/runs·/dh 를 불러 본다(배포 전, ops-hub-deploy 가 돌림).
import w from './worker.js';
const runsFix = {workflow_runs:[{id:1,path:'.github/workflows/watchdog.yml',name:'watchdog · 깨우기',status:'completed',conclusion:'success',event:'workflow_dispatch',run_started_at:'2026-12-09T05:37:10Z',updated_at:'2026-12-09T05:38:40Z',run_attempt:1},{id:2,path:'.github/workflows/money-rt.yml',name:'money-rt',status:'in_progress',conclusion:null,event:'schedule',run_started_at:'2026-12-09T02:58:00Z',updated_at:'2026-12-09T05:00:00Z'}]};
const live = JSON.stringify({v:1,gen:'2026-12-09 15:30',gen_ts:1796797800000,agents:{}});
let calls=0;
globalThis.fetch = async (u, o) => { calls++; u=String(u);
  if (u.includes('/actions/runs')) return new Response(JSON.stringify(runsFix),{headers:{'x-ratelimit-remaining':'4990'}});
  if (u.includes('/commits')) return new Response(JSON.stringify([{sha:'abcdef123',commit:{committer:{date:'2026-12-09T06:11:00Z'},message:'테스트 커밋\n본문',author:{name:'dashboard-bot'}}}]));
  if (u.includes('/contents/live.json')) return new Response(live);
  if (u.includes('/contents/status.json')) return new Response('{"v":2,"gen":"x"}');
  return new Response('nope',{status:404}); };
const RT = { fetch: async (u) => { u=String(u); if (!u.includes('ch=')) return new Response('{"ts":1796797790000,"x":1}'); if (u.includes('ch=money')) return new Response('{"tick":{"ts":1796797795000,"a":1},"other":{}}'); return new Response('{}'); } };
const env = { GH_TOKEN: 't', RT };
for (const path of ['/hub', '/hub?lv=1796797800000', '/runs', '/dh', '/', '/nope']) {
  const r = await w.fetch(new Request('https://x' + path), env);
  const t = await r.text();
  console.log(path, r.status, r.headers.get('access-control-allow-origin'), t.slice(0, 330));
}


// 점검: /hub 는 실행·커밋·맥박·요약을 주고, 같은 요약(lv)이면 live 를 비운다. 실패 주소는 502.
const a = await (await w.fetch(new Request('https://x/hub'), env)).json();
const b = await (await w.fetch(new Request('https://x/hub?lv=1796797800000'), env)).json();
if (!Array.isArray(a.runs) || a.runs.length !== 2 || !a.live || b.live !== null || !a.hb[':now'] || !a.hb['money:tick']) { console.error('점검 실패', JSON.stringify(a).slice(0, 300)); process.exit(1); }
console.log('점검 통과 — GitHub 요청', calls, '번(묶음 확인)');
