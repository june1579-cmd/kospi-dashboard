// 로컬 점검: 가짜 GitHub 로 시각 분기·판단을 시험
import { tick, SLOTS, kst } from "./worker.js";
const log = [];
let state = { pre: { for_date: "2026-11-27", built: "2026-11-27 06:45 KST", status: [] }, eve: { built: "2026-11-26 16:23 KST", status: [] },
  runs: [{ created_at: "2026-11-26T23:13:05Z", status: "in_progress", event: "workflow_dispatch", display_title: "intraday-flow · 정시 시계 am" }] };   // 2026-12-20 U-1219-3: 실제 실행처럼 이름·event 를 붙임(몫을 이름으로 셈)
globalThis.fetch = async (url, opt = {}) => {
  log.push((opt.method || "GET") + " " + url.replace("https://api.github.com/repos/june1579-cmd/kospi-dashboard", "") + (opt.body ? " " + opt.body : ""));
  if (url.includes("/dispatches")) return new Response(null, { status: 204 });
  if (url.includes("pre.json")) return new Response(JSON.stringify(state.pre));
  if (url.includes("eve.json")) return new Response(JSON.stringify(state.eve));
  if (url.includes("b2010.json")) return new Response(JSON.stringify(state.night || null));
  if (url.includes("/runs")) return new Response(JSON.stringify({ workflow_runs: state.runs }));
  return new Response("", { status: 404 });
};
const env = { GH_TOKEN: "x" };
const at = (s) => Date.parse(s);   // UTC
// 모든 cron 시각이 할 일과 맞는지
const mins = [2,7,13,15,20,21,30,31,35,45], hrs = [21,22,23,0,1,2,3,4,5,6,7,8,9,10,11];
const hit = new Set();
for (const h of hrs) for (const m of mins) { const k = kst(Date.UTC(2026,10,27,h,m) - (h >= 21 ? 864e5 : 0)).hm; if (SLOTS[k]) hit.add(k); }
console.log("cron 으로 깨는 할 일 시각:", [...hit].sort().join(" "), "| 빠진 것:", Object.keys(SLOTS).filter(k => !hit.has(k)));
for (const [s, note] of [["2026-11-26T21:31:00Z","금 06:31 pre"],["2026-11-26T21:45:00Z","금 06:45 pre? (있음)"],["2026-11-26T22:20:00Z","금 07:20 pre? (있음)"],["2026-11-26T23:13:00Z","금 08:13 am? (진행 중)"],
  ["2026-11-27T03:02:00Z","금 12:02 pm? (없음)"],["2026-11-27T07:21:00Z","금 16:21 eve"],["2026-11-27T07:45:00Z","금 16:45 eve? (옛것)"],["2026-11-26T23:02:00Z","금 08:02 am? (진행 중)"],["2026-11-27T07:35:00Z","금 16:35 bars"],["2026-11-27T11:07:00Z","금 20:07 night"],["2026-11-27T11:20:00Z","금 20:20 night? (없음)"],["2026-11-27T22:43:00Z","토 07:43"],["2026-11-27T05:02:00Z","금 14:02"]]) {
  log.length = 0; const out = await tick(env, at(s)); console.log("\n#", note); out.forEach(l => console.log(" ", l)); log.forEach(l => console.log("   ↳", l));
}
// 2026-12-20 업그레이드 요청 U-1219-3: 12/18 꼴 — 08:45 오전 예비 예약이 181분 늦게 11:46 에 생겨 'am' 줄에서 queued(오전 정시 시계 실행은 아직 도는 중)
{ const keep = state.runs;
  for (const [runs, s, note] of [
    [[{ created_at: "2026-12-18T02:46:12Z", status: "queued", event: "schedule", display_title: "intraday-flow" }, { created_at: "2026-12-17T23:02:14Z", status: "in_progress", event: "workflow_dispatch", display_title: "intraday-flow · 정시 시계 am" }], "2026-12-18T03:02:00Z", "목 12:02 pm? — 11:46 에 생긴 queued 예약(늦은 오전 예비) → pm 요청이 나가야 함"],
    [[{ created_at: "2026-12-18T03:02:15Z", status: "in_progress", event: "workflow_dispatch", display_title: "intraday-flow · 정시 시계 pm" }], "2026-12-18T03:15:00Z", "목 12:15 pm? — 정시 시계 pm 실행이 도는 중 → 요청 없음"],
    [[{ created_at: "2026-12-18T02:35:20Z", status: "in_progress", event: "schedule", display_title: "intraday-flow" }], "2026-12-18T03:02:00Z", "목 12:02 pm? — 11:35 오후 예약이 제때 와서 도는 중 → 요청 없음"],
    [[{ created_at: "2026-12-18T02:46:12Z", status: "queued", event: "schedule", display_title: "intraday-flow" }], "2026-12-18T03:15:00Z", "목 12:15 pm? — queued 예약만 있음 → pm 요청"],
    [[{ created_at: "2026-12-17T23:02:14Z", status: "in_progress", event: "workflow_dispatch", display_title: "intraday-flow · 정시 시계 pm" }], "2026-12-17T23:13:00Z", "목 08:13 am? — 이름이 pm 인 실행만 있음(대칭) → am 요청"]]) {
    state.runs = runs; log.length = 0; const out = await tick(env, at(s)); console.log("\n#", note); out.forEach(l => console.log(" ", l)); log.filter(l => l.startsWith("POST")).forEach(l => console.log("   ↳", l));
  }
  state.runs = keep; }
state.pre.status = ["야간선물 없음"]; log.length = 0;
console.log("\n# 07:20 pre? (빠진 값 있음)"); (await tick(env, at("2026-11-26T22:20:00Z"))).forEach(l => console.log(" ", l));

// 지금판 감시
import { rtCheck } from "./worker.js";
const mk = (ageSec, ms) => ({ GH_TOKEN: "x", RT: { fetch: async () => new Response(JSON.stringify(ageSec === null ? null : { ts: ms - ageSec * 1000 })) } });
for (const [s, age, runs, note] of [["2026-12-02T01:00:00Z", 5, [], "10:00 정상"], ["2026-12-02T01:00:00Z", 400, [], "10:00 멈춤 → 복구 1"],
  ["2026-12-02T04:00:00Z", 400, [{ created_at: "2026-12-02T01:00:10Z", status: "completed", display_title: "rt-test relay" }], "13:00 멈춤 → 복구 2 + 감시"],
  ["2026-12-02T04:00:00Z", 400, [{ created_at: "2026-12-02T03:58:10Z", status: "in_progress", display_title: "rt-test relay" }], "13:00 막 출발함"],
  ["2026-12-02T04:00:00Z", null, [1, 2, 3].map(() => ({ created_at: "2026-12-02T01:00:10Z", status: "completed", display_title: "rt-test relay" })), "3번 다 씀"], ["2026-12-02T07:00:00Z", 400, [], "16:00 장중 아님"],
  // 2026-12-20 업그레이드 요청 U-1220-3: 휴장일·늦은 개장일(pkg/holidays_kr.json)
  ["2026-12-25T01:00:00Z", 400, [], "12/25(금) 10:00 휴장 — 복구 안 함"], ["2027-01-04T00:20:00Z", 400, [], "1/4(월) 09:20 늦은 개장일 아직 장 전 — 복구 안 함"],
  ["2027-01-04T01:05:00Z", 400, [], "1/4(월) 10:05 감시 시작 → 복구 1"], ["2026-12-21T00:09:00Z", 400, [], "12/21(월) 09:09 평소 거래일 — 그대로 감시 → 복구 1"]]) {
  state.runs = runs; log.length = 0; const ms = at(s); const out = await rtCheck(mk(age, ms), ms); console.log("\n#", note); out.forEach(l => console.log(" ", l)); log.filter(l => l.startsWith("POST")).forEach(l => console.log("   ↳", l));
}

// 야간선물 감시(2026-12-02)
import { nightCheck } from "./worker.js";
const R = (min, status, event, title) => ({ created_at: new Date(Date.parse("2026-12-02T13:00:00Z") - min * 60e3).toISOString(), status, event, display_title: title || "night-rt" });
for (const [s, age, runs, note] of [["2026-12-02T13:00:00Z", 8, [R(240, "in_progress", "schedule")], "수 22:00 정상"], ["2026-12-02T13:00:00Z", 900, [R(240, "completed", "schedule")], "22:00 멈춤·실행 없음 → 복구 1"],
  ["2026-12-02T13:00:00Z", 900, [R(3, "queued", "workflow_dispatch")], "22:00 막 출발함"], ["2026-12-02T13:00:00Z", 900, [R(240, "in_progress", "workflow_dispatch", "night-rt · 깨우기")], "22:00 도는데 값 없음"],
  ["2026-12-02T13:00:00Z", 900, [R(100, "completed", "workflow_dispatch")], "22:00 복구 2 + 감시"], ["2026-12-02T13:00:00Z", null, [1, 2, 3].map((i) => R(60 * i, "completed", "workflow_dispatch")), "3번 다 씀"],
  ["2026-12-02T08:00:00Z", 900, [], "수 17:00 야간장 아님"], ["2026-12-05T13:00:00Z", 900, [], "토 22:00 야간장 아님"], ["2026-12-04T20:30:00Z", 900, [], "토 05:30 → 복구(금요일 밤 야간장)"], ["2026-12-06T20:30:00Z", 900, [], "월 05:30 야간장 아님"]]) {
  state.runs = runs.map((x) => ({ ...x, created_at: new Date(Date.parse(x.created_at) + at(s) - at("2026-12-02T13:00:00Z")).toISOString() })); log.length = 0; const ms = at(s); const out = await nightCheck(mk(age, ms), ms); console.log("\n#", note); out.forEach(l => console.log(" ", l)); log.filter(l => l.startsWith("POST")).forEach(l => console.log("   ↳", l));
}

// 2026-12-24 U-1223-1·U-1224-6: 20:45 그날 옵션·야간 1분봉 더 받기 · 야간선물 복구 셈에서 넘겨받은 실행 빼기 — 어긋나면 던져서 배포를 막는다
{ const must = (name, ok, got) => { if (!ok) throw new Error(`시험 실패 — ${name}: ${JSON.stringify(got)}`); console.log("  ✓", name); };
  console.log("\n# 20:45 bars2 · 야간 복구 셈");
  state.runs = []; log.length = 0; let out = await tick(env, at("2026-12-28T11:45:00Z")); let posts = log.filter((l) => l.startsWith("POST"));
  must("월 20:45 → reach-bars 를 옵션·야간 종류만으로 한 번", posts.length === 1 && posts[0].includes('/actions/workflows/reach-bars.yml/dispatches {"ref":"main","inputs":{"limit":"0","fit":"yes","kinds":"n20,owt,owm,om,owtx,owmx,omx"}}'), posts);
  log.length = 0; out = await tick(env, at("2026-12-28T07:35:00Z")); posts = log.filter((l) => l.startsWith("POST"));
  must("월 16:35 은 전과 같음(kinds 없음)", posts.length === 1 && posts[0].endsWith('{"ref":"main","inputs":{"limit":"0","fit":"yes"}}'), posts);
  log.length = 0; out = await tick(env, at("2026-12-26T11:45:00Z")); must("토 20:45 은 쉼", log.length === 0, out);
  const ms = at("2026-12-02T13:00:00Z"), D = (min, title) => ({ created_at: new Date(ms - min * 60e3).toISOString(), status: "completed", event: "workflow_dispatch", display_title: title });
  state.runs = [D(60, "night-rt · 넘겨받음 1"), D(61, "night-rt"), D(120, "night-rt · 넘겨받음 1"), D(121, "night-rt")]; log.length = 0;
  out = await nightCheck(mk(900, ms), ms); must("야간 복구 2번 + 넘겨받음 2번 → 세 번째 복구를 한다(네 번으로 세지 않음)", /복구 3번째/.test(out[0]) && log.some((l) => l.startsWith("POST") && l.includes("night-rt.yml")), out); }

// 2026-12-25 U-1224-15: 장중 수급·야간선물 — 러너 자리를 못 얻거나 시작하자마자 죽은 실행은 다른 종류의 러너로
{ const must = (name, got, want) => { const a = JSON.stringify(got), b = JSON.stringify(want); if (a !== b) throw new Error(`시험 실패 — ${name}\n  나옴: ${a}\n  기대: ${b}`); console.log("  ✓", name); };
  console.log("\n# 러너 종류 바꿔 출발(장중 수급 · 야간선물)");
  const F = (iso, status, id, title = "intraday-flow · 정시 시계 am", event = "workflow_dispatch") => ({ id, created_at: iso, status, event, display_title: title });
  const go = async (runs, iso) => { state.runs = runs; log.length = 0; await tick(env, at(iso)); return log.filter((l) => l.startsWith("POST")).map((l) => l.slice(5).replace("/actions/workflows/", "").replace("/dispatches", "")); };
  must("월 08:02 아무 실행도 없음 → 기본 러너로", await go([], "2026-12-27T23:02:00Z"), ['intraday-flow.yml {"ref":"main","inputs":{"part":"am"}}']);
  must("월 08:13 — 08:02 실행이 도는 중 → 요청 없음", await go([F("2026-12-27T23:02:05Z", "in_progress", 1)], "2026-12-27T23:13:00Z"), []);
  must("월 08:13 — 08:02 실행이 11분째 자리를 못 얻음 → 취소하고 다른 종류로", await go([F("2026-12-27T23:02:05Z", "queued", 1)], "2026-12-27T23:13:00Z"), ["/actions/runs/1/cancel", 'intraday-flow.yml {"ref":"main","inputs":{"part":"am","runner":"ubuntu-24.04"}}']);
  must("월 08:13 — 08:02 실행이 벌써 끝남(시작하자마자 죽음) → 다른 종류로", await go([F("2026-12-27T23:02:05Z", "completed", 1)], "2026-12-27T23:13:00Z"), ['intraday-flow.yml {"ref":"main","inputs":{"part":"am","runner":"ubuntu-24.04"}}']);
  must("월 08:13 — 못 붙어 넘긴 실행(이름 가운데 '넘겨받음 1')이 도는 중 → 요청 없음", await go([F("2026-12-27T23:03:05Z", "in_progress", 2, "intraday-flow · 넘겨받음 1 · 정시 시계 am"), F("2026-12-27T23:02:05Z", "completed", 1)], "2026-12-27T23:13:00Z"), []);
  must("월 12:02 — 오전 실행이 끝난 뒤의 오후 첫 출발은 기본 러너", await go([F("2026-12-27T23:02:05Z", "completed", 1)], "2026-12-28T03:02:00Z"), ['intraday-flow.yml {"ref":"main","inputs":{"part":"pm"}}']);
  const ms = at("2026-12-02T13:00:00Z"), N = (min, status, id) => ({ id, created_at: new Date(ms - min * 60e3).toISOString(), status, event: "workflow_dispatch", display_title: "night-rt · 깨우기" });
  const ng = async (runs, age = 900) => { state.runs = runs; log.length = 0; const out = await nightCheck(mk(age, ms), ms); return [log.filter((l) => l.startsWith("POST")).map((l) => l.slice(5).replace("/actions/workflows/", "").replace("/dispatches", "")), out[0]]; };
  let q = await ng([N(20, "queued", 9)]); must("야간: 20분째 자리를 못 얻음 → 취소하고 다른 종류로 복구", q[0], ["/actions/runs/9/cancel", 'night-rt.yml {"ref":"main","inputs":{"runner":"ubuntu-24.04"}}']);
  q = await ng([N(20, "in_progress", 9), N(15, "queued", 10)]); must("야간: 도는 실행이 있으면 기다리는 실행이 있어도 그대로 둠", [q[0], /다시 출발시키지 않음/.test(q[1])], [[], true]);
  // 2026-12-29 U-1227-6: 실행은 도는데 값만 멈춤 → 15분 넘으면 감시를 부름(45분 뒤로는 매시 감시가 봄) · 다시 출발은 시키지 않음
  const WD = 'watchdog.yml {"ref":"main","inputs":{}}';
  q = await ng([N(200, "in_progress", 9)], 960); must("야간: 도는데 값이 16분째 없음 → 감시만 부름", [q[0], /다시 출발시키지 않음/.test(q[1])], [[WD], true]);
  q = await ng([N(200, "in_progress", 9)], 3000); must("야간: 50분째면 매시 감시에 맡김(더 부르지 않음)", q[0], []);
  q = await ng([N(200, "in_progress", 9)], 20); must("야간: 20초 전 글이면 정상", [q[0], /정상/.test(q[1])], [[], true]);
  q = await ng([1, 2, 3].map((i) => ({ ...N(60 * i, "completed", 20 + i), display_title: "night-rt" })), 1000); must("야간: 복구 세 번을 다 썼는데 값이 없음 → 감시를 부름", [q[0], /더 하지 않음/.test(q[1])], [[WD], true]); }

// ---- 실시간 토막 지킴이(2026-12-22) — 어긋나면 던져서 배포를 막는다
import { segGuard, segStart, SEGS } from "./worker.js";
import worker from "./worker.js";
{ const keepFetch = globalThis.fetch; let S, posts;
  globalThis.fetch = async (url, opt = {}) => {
    const u = url.replace("https://api.github.com/repos/june1579-cmd/kospi-dashboard", "");
    if (opt.method === "POST") { posts.push(u.replace("/actions/workflows/", "").replace("/dispatches", "") + " " + opt.body); return new Response(null, { status: 204 }); }
    if (S.fail) return new Response("x", { status: 500 });
    if (u.startsWith("/actions/runs?status=in_progress")) return new Response(JSON.stringify({ workflow_runs: S.live }));
    if (u.startsWith("/actions/runs?status=queued")) return new Response(JSON.stringify({ workflow_runs: S.queued || [] }));
    const m = u.match(/^\/actions\/workflows\/([a-z-]+\.yml)\/runs/);
    if (m) return new Response(JSON.stringify({ workflow_runs: (S.hist || {})[m[1]] || [] }));
    return new Response("", { status: 404 });
  };
  const P = (wf) => ({ path: ".github/workflows/" + wf, status: "in_progress", created_at: "2026-12-21T23:00:00Z" });
  const DAY = ["money-rt.yml", "theme-rt.yml", "stockpat-rt.yml", "usx-rt.yml", "lead-rt.yml", "opt-live.yml", "watch-rt.yml"];
  const H = (iso, title, event = "workflow_dispatch", status = "completed") => ({ created_at: iso, display_title: title, event, status });
  const eq = (name, got, want) => { const a = JSON.stringify(got), b = JSON.stringify(want); if (a !== b) throw new Error(`토막 지킴이 시험 실패 — ${name}\n  나옴: ${a}\n  기대: ${b}`); console.log("  ✓", name); };
  const run = async (iso, st) => { S = st; posts = []; const out = await segGuard({ GH_TOKEN: "x" }, at(iso)); return { out, posts }; };
  console.log("\n# 실시간 토막 지킴이");
  let r = await run("2026-12-22T01:00:00Z", { live: DAY.map(P) });                                    // 화 10:00 모두 도는 중
  eq("화 10:00 모두 도는 중 → 요청 없음", [r.posts, /정상\(7개/.test(r.out[0])], [[], true]);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-21T22:54:10Z", "theme-rt · 깨우기", "workflow_dispatch", "completed")] } });
  eq("화 10:00 theme-rt 실행이 사라짐(09:41 꼴) → 같은 토막 다시 출발", r.posts, ['theme-rt.yml {"ref":"main","inputs":{"until":"11:58","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-22T00:57:30Z", "theme-rt · 깨우기")] } });
  eq("6분 안에 만들어진 실행 있음(넘기는 중) → 기다림", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-22T00:45:00Z", "theme-rt"), H("2026-12-22T00:20:00Z", "theme-rt · 깨우기"), H("2026-12-21T22:54:10Z", "theme-rt · 깨우기")] } });
  eq("이 토막에서 한 번 다시 출발시켰는데 또 없음 → 두 번째 + 감시 부름(넘겨받은 '깨우기' 실행은 세지 않음)", r.posts, ['theme-rt.yml {"ref":"main","inputs":{"until":"11:58"}}', 'watchdog.yml {"ref":"main","inputs":{}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-22T00:45:00Z", "theme-rt"), H("2026-12-22T00:10:00Z", "theme-rt")] } });
  eq("이 토막에서 두 번 다시 출발시킴 → 더 하지 않음", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-21T05:00:00Z", "theme-rt"), H("2026-12-21T04:00:00Z", "theme-rt")] } });
  eq("어제 토막의 다시 출발은 세지 않음 → 다시 출발", r.posts.length, 1);
  // 2026-12-24 U-1224-6: 지킴이가 다시 출발시킨 실행(slot 없음)이 못 붙는 러너에 걸려 새 러너로 넘기면 그 실행 이름은 '… · 넘겨받음 1' — 다시 출발로 세지 않는다
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-22T00:12:00Z", "theme-rt · 넘겨받음 1"), H("2026-12-22T00:10:00Z", "theme-rt")] } });
  eq("한 번 다시 출발 + 그 실행이 새 러너로 넘김 → '두 번 다시 출발'로 세지 않고 한 번 더 출발(+ 감시)", r.posts, ['theme-rt.yml {"ref":"main","inputs":{"until":"11:58"}}', 'watchdog.yml {"ref":"main","inputs":{}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-22T00:47:00Z", "theme-rt · 넘겨받음 2"), H("2026-12-22T00:45:00Z", "theme-rt"), H("2026-12-22T00:12:00Z", "theme-rt · 넘겨받음 1"), H("2026-12-22T00:10:00Z", "theme-rt")] } });
  eq("두 번 다시 출발(각각 넘김) → 더 하지 않음", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-21T22:56:00Z", "theme-rt · 깨우기 · 넘겨받음 1"), H("2026-12-21T22:54:10Z", "theme-rt · 깨우기")] } });
  eq("깨운 실행이 넘긴 것('깨우기 · 넘겨받음 1')도 세지 않음 → 첫 번째 다시 출발", r.posts, ['theme-rt.yml {"ref":"main","inputs":{"until":"11:58","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: { "theme-rt.yml": [H("2026-12-21T22:54:10Z", "theme-rt · 깨우기", "workflow_dispatch", "in_progress")] } });
  eq("전체 목록에는 없는데 그 워크플로 목록에는 도는 실행이 있음(목록 어긋남) → 건드리지 않음", r.posts, []);
  r = await run("2026-12-22T03:10:00Z", { live: DAY.filter((w) => w !== "opt-live.yml").map(P), hist: {} });
  eq("화 12:10 opt-live 없음 → 장중 1부(12:25 까지)로 다시 출발", r.posts, ['opt-live.yml {"ref":"main","inputs":{"mode":"live","until":"12:25","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T04:00:00Z", { live: DAY.filter((w) => w !== "lead-rt.yml" && w !== "money-rt.yml").map(P), hist: {} });
  eq("화 13:00 lead-rt·money-rt 없음 → 둘 다 오후 토막으로", r.posts, ['money-rt.yml {"ref":"main","inputs":{"until":"16:00","runner":"ubuntu-24.04"}}', 'lead-rt.yml {"ref":"main","inputs":{"until":"15:40","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "usx-rt.yml").map(P), queued: [{ path: ".github/workflows/usx-rt.yml", created_at: "2026-12-22T00:57:00Z" }] });
  eq("막 만들어져 기다리는(queued 3분) 실행은 도는 것으로 침", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "usx-rt.yml").map(P), queued: [{ path: ".github/workflows/usx-rt.yml", created_at: "2026-12-22T00:30:00Z" }], hist: {} });
  eq("30분째 기다리기만 하는 실행은 치지 않음 → 다시 출발", r.posts, ['usx-rt.yml {"ref":"main","inputs":{"until":"11:58","runner":"ubuntu-24.04"}}']);
  // 2026-12-25 U-1224-15: 러너 자리를 못 얻은 실행 — 취소하고 다른 종류의 러너로
  const Q = (iso, title, id, status = "queued") => ({ id, created_at: iso, display_title: title, event: "workflow_dispatch", status });
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "money-rt.yml").map(P), queued: [{ path: ".github/workflows/money-rt.yml", created_at: "2026-12-22T00:52:30Z" }], hist: { "money-rt.yml": [Q("2026-12-22T00:52:30Z", "money-rt · 깨우기", 71)] } });
  eq("7분 반째 러너 자리를 못 얻음 → 그 실행을 취소하고 다른 종류의 러너로", r.posts, ["/actions/runs/71/cancel undefined", 'money-rt.yml {"ref":"main","inputs":{"until":"12:00","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "usx-rt.yml").map(P), queued: [{ path: ".github/workflows/usx-rt.yml", created_at: "2026-12-22T00:40:00Z" }], hist: { "usx-rt.yml": [{ ...Q("2026-12-22T00:45:00Z", "usx-rt", 82, "pending"), event: "schedule" }, Q("2026-12-22T00:40:00Z", "usx-rt · 깨우기", 81)] } });
  eq("기다리는 실행 뒤에 같은 줄을 기다리는 예약 실행까지 있음 → 둘 다 취소하고 출발(둘 도는 일 막음)", r.posts, ["/actions/runs/82/cancel undefined", "/actions/runs/81/cancel undefined", 'usx-rt.yml {"ref":"main","inputs":{"until":"11:58","runner":"ubuntu-24.04"}}']);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "money-rt.yml").map(P), queued: [], hist: { "money-rt.yml": [Q("2026-12-22T00:55:30Z", "money-rt · 깨우기", 72)] } });
  eq("4분 반째 기다림 → 아직 건드리지 않음", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "money-rt.yml").map(P), queued: [], hist: { "money-rt.yml": [Q("2026-12-22T00:50:00Z", "money-rt", 74), H("2026-12-22T00:30:00Z", "money-rt"), H("2026-12-22T00:10:00Z", "money-rt")] } });
  eq("이미 두 번 다시 출발시킨 토막이면 기다리는 실행도 취소하지 않고 둠", r.posts, []);
  r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "watch-rt.yml").map(P), queued: [], hist: { "watch-rt.yml": [Q("2026-12-22T00:40:00Z", "watch-rt", 75), H("2026-12-21T22:56:10Z", "watch-rt · 깨우기")] } });
  eq("다시 출발시킨 실행이 자리를 못 얻음 → 취소하고 두 번째도 다른 종류의 러너로 + 감시", r.posts, ["/actions/runs/75/cancel undefined", 'watch-rt.yml {"ref":"main","inputs":{"until":"12:00","runner":"ubuntu-24.04"}}', 'watchdog.yml {"ref":"main","inputs":{}}']);
  { const f0 = globalThis.fetch; let k = 0; globalThis.fetch = async (u, o = {}) => { if (o.method === "POST" && String(u).includes("dispatches") && ++k === 1) { posts.push("422 " + o.body); return new Response("Unexpected inputs", { status: 422 }); } return f0(u, o); };
    r = await run("2026-12-22T01:00:00Z", { live: DAY.filter((w) => w !== "theme-rt.yml").map(P), hist: {} }); globalThis.fetch = f0;
    eq("워크플로에 runner 입력이 없으면(되돌린 때) 기본 러너로 한 번 더 부름", r.posts, ['422 {"ref":"main","inputs":{"until":"11:58","runner":"ubuntu-24.04"}}', 'theme-rt.yml {"ref":"main","inputs":{"until":"11:58"}}']); }
  r = await run("2026-12-22T01:00:00Z", { live: [], fail: true });
  eq("GitHub 목록을 못 받음 → 아무것도 하지 않음", r.posts, []);
  for (const [iso, note] of [["2026-12-21T23:00:00Z", "화 08:00 — 토막 시작 뒤 8분은 기다림"], ["2026-12-25T01:00:00Z", "12/25(금) 10:00 휴장일"], ["2026-12-26T01:00:00Z", "토 10:00"], ["2026-12-22T08:30:00Z", "화 17:30(저녁 토막 — 3분 예약 시간, 모두 없음이면 요청이 나와야 함)"]]) {
    r = await run(iso, { live: [], hist: {} });
    if (note.startsWith("화 17:30")) eq(note, r.posts.map((p) => p.split(" ")[0]), ["money-rt.yml", "theme-rt.yml", "stockpat-rt.yml", "usx-rt.yml", "watch-rt.yml"]);
    else eq(note + " → 요청 없음", r.posts, []);
  }
  // 토막 구간(시작+8분 ~ 끝-6분)·밤 토막의 세션 날짜
  const due = (iso, wf) => { const ms = at(iso), t = kst(ms); const g = SEGS[wf].segs.find((x) => segStart(x, t, ms) !== null); return g ? g.s + "~" + g.e : null; };
  eq("money-rt 11:54 는 오전 토막, 11:55~12:05 는 쉬고(교대), 12:06 부터 오후 토막", [due("2026-12-22T02:54:00Z", "money-rt.yml"), due("2026-12-22T02:57:00Z", "money-rt.yml"), due("2026-12-22T03:05:00Z", "money-rt.yml"), due("2026-12-22T03:06:00Z", "money-rt.yml")], ["07:57~12:00", null, null, "11:58~16:00"]);
  eq("저녁 토막은 19:54 까지(수집기가 20:00 에 스스로 끝남)", [due("2026-12-22T10:54:00Z", "money-rt.yml"), due("2026-12-22T10:55:00Z", "money-rt.yml"), due("2026-12-22T10:55:00Z", "theme-rt.yml")], ["15:58~20:00", null, null]);
  eq("관심 100칸 밤 토막: 화 22:00 · 수 00:30 · 수 03:00 · 수 06:54 는 지킴, 수 06:55·07:40 은 아님", ["2026-12-22T13:00:00Z", "2026-12-22T15:30:00Z", "2026-12-22T18:00:00Z", "2026-12-22T21:54:00Z", "2026-12-22T21:55:00Z", "2026-12-22T22:40:00Z"].map((x) => due(x, "watch-rt.yml")), ["20:08~01:45", "20:08~01:45", "01:43~07:00", "01:43~07:00", null, null]);
  eq("밤 토막의 세션 날짜: 토 03:00(금 밤) 지킴 · 월 03:00(일 밤) 아님 · 12/25(금·휴장) 22:00 아님 · 12/26(토) 03:00(12/25 밤) 아님", [due("2026-12-18T18:00:00Z", "watch-rt.yml"), due("2026-12-20T18:00:00Z", "watch-rt.yml"), due("2026-12-25T13:00:00Z", "watch-rt.yml"), due("2026-12-25T18:00:00Z", "watch-rt.yml")], ["01:43~07:00", null, null, null]);
  r = await run("2026-12-22T13:00:00Z", { live: [], hist: {} });
  eq("화 22:00 관심 100칸 밤 토막에 실행 없음 → 다시 출발(끝 01:45)", r.posts, ['watch-rt.yml {"ref":"main","inputs":{"until":"01:45","runner":"ubuntu-24.04"}}']);
  // 예약 → 할 일 나누기: */3 은 지금판 감시 + 지킴이, */5 는 지킴이(+15분마다 야간선물 감시), 지킴이가 던져도 앞 감시 결과는 남음
  const logs = []; const keepLog = console.log; console.log = (l) => logs.push(String(l));
  S = { live: DAY.map(P) }; posts = [];
  await worker.scheduled({ cron: "*/3 22-23,0-8 * * *", scheduledTime: at("2026-12-22T01:00:00Z") }, { GH_TOKEN: "x", RT: { fetch: async () => new Response(JSON.stringify({ ts: at("2026-12-22T01:00:00Z") - 5000 })) } });
  await worker.scheduled({ cron: "*/5 9-21 * * *", scheduledTime: at("2026-12-22T13:05:00Z") }, { GH_TOKEN: "x", RT: { fetch: async () => new Response("null") } });
  await worker.scheduled({ cron: "*/5 9-21 * * *", scheduledTime: at("2026-12-22T13:15:00Z") }, { GH_TOKEN: "x", RT: { fetch: async () => new Response(JSON.stringify({ ts: at("2026-12-22T13:15:00Z") - 5000 })) } });
  console.log = keepLog;
  eq("예약 나누기(3분: 지금판 감시+지킴이(+15분 칸이면 채널 감시) · 5분: 지킴이만 · 15분 칸: 야간선물 감시+지킴이)", logs.map((l) => (l.match(/(지금판 감시|야간선물 감시|토막 지킴이|채널 감시)/) || ["?"])[0]), ["지금판 감시", "토막 지킴이", "채널 감시", "토막 지킴이", "야간선물 감시", "토막 지킴이"]);
  // 값이 멈춘 채널 찾기(15분마다) — 중계 가짜: 채널별 마지막 글
  { const { chanCheck, chanAge } = await import("./worker.js");
    const T = (iso) => at(iso), RTF = (m) => ({ fetch: async (u) => { const ch = String(u).split("ch=")[1]; if (m[ch] === "down") return new Response("x", { status: 500 }); return new Response(JSON.stringify(m[ch] || {})); } });
    const fresh = (ms) => ({ money: { tick: { ts: ms - 40e3 } }, theme: { tick: { at: kstHms(ms - 50e3) } }, spat: { tick: { ts: (ms - 30e3) / 1000 } }, watch: { q: { ts: ms - 5e3 }, cfg: { at: "2026-12-21T08:58:46.700Z" } }, lead: { tick: { ts: ms - 60e3, at: "x" } }, opt: { chain: { t: kstHms(ms - 90e3) } } });
    function kstHms(ms) { return new Date(ms + 9 * 3600e3).toISOString().slice(11, 19); }
    const cc = async (iso, m, env = {}) => { posts = []; const out = await chanCheck({ GH_TOKEN: "x", RT: RTF(m), ...env }, T(iso)); return { out, posts: posts.map((p) => p.split(" ")[0]) }; };
    let ms = T("2026-12-22T01:00:00Z"), q = await cc("2026-12-22T01:00:00Z", fresh(ms));
    eq("화 10:00 여섯 채널 모두 새 값 → 감시 안 부름", [q.posts, /정상\(6개\)/.test(q.out[0])], [[], true]);
    q = await cc("2026-12-22T01:00:00Z", { ...fresh(ms), money: { tick: { ts: ms - 40 * 60e3 } } });
    eq("돈의 흐름 40분째 멈춤(12/22 아침 꼴) → 감시 부름", [q.posts, /money 40분 전/.test(q.out[0])], [["watchdog.yml"], true]);
    q = await cc("2026-12-22T01:00:00Z", { ...fresh(ms), theme: { tick: { at: "09:41:10" } }, opt: { chain: { t: "16:29:16" } } });
    eq("시각만 있는 글: 테마 09:41 에서 멈춤 · 옵션은 어제 16:29 글 그대로 → 둘 다 멈춤", [q.posts, /theme 19분 전/.test(q.out[0]) && /opt 1051분 전/.test(q.out[0])], [["watchdog.yml"], true]);
    q = await cc("2026-12-22T01:00:00Z", { ...fresh(ms), money: { tick: { ts: ms - 14 * 60e3 } } });
    eq("14분은 아직 멈춤 아님(넘기기·교대에 걸리는 시간)", q.posts, []);
    q = await cc("2026-12-22T01:00:00Z", { ...fresh(ms), spat: {} });
    eq("채널에 글이 아예 없음 → 멈춤으로 봄", [q.posts, /spat 값 없음/.test(q.out[0])], [["watchdog.yml"], true]);
    q = await cc("2026-12-22T01:00:00Z", { ...fresh(ms), money: "down", theme: "down", spat: "down", watch: "down", lead: "down", opt: "down" });
    eq("중계를 못 읽음 → 판단하지 않음", [q.posts, /읽지 못함/.test(q.out[0])], [[], true]);
    q = await cc("2026-12-22T01:03:00Z", { money: { tick: { ts: 1 } } });
    eq("15분 칸이 아닌 때(10:03)는 보지 않음", [q.out, q.posts], [[], []]);
    ms = T("2026-12-22T08:30:00Z"); const ev = fresh(ms); ev.lead = { tick: { ts: T("2026-12-22T06:40:00Z") } }; ev.opt = { chain: { t: "16:29:16" } };
    q = await cc("2026-12-22T08:30:00Z", ev);
    eq("화 17:30 저녁: 낮에 끝난 lead·opt 는 보지 않고 네 채널만", [q.posts, /정상\(4개\)/.test(q.out[0])], [[], true]);
    q = await cc("2026-12-22T08:30:00Z", { ...ev, watch: { q: { ts: ms - 20 * 60e3 } } });
    eq("화 17:30 관심 100칸 20분째 멈춤 → 감시 부름", [q.posts, /watch 20분 전/.test(q.out[0])], [["watchdog.yml"], true]);
    const stale = { money: { tick: { ts: 1 } }, theme: {}, spat: {}, watch: {}, lead: {}, opt: {} };
    const quiet = [];
    for (const iso of ["2026-12-22T00:15:00Z", "2026-12-22T06:30:00Z", "2026-12-22T07:15:00Z", "2026-12-22T11:00:00Z", "2026-12-22T15:00:00Z", "2026-12-25T01:00:00Z", "2026-12-26T01:00:00Z", "2027-01-04T00:45:00Z"]) { q = await cc(iso, stale); quiet.push(q.out.length + q.posts.length); }
    eq("보지 않는 때: 09:15 · 15:30 · 16:15 · 20:00 · 자정 · 12/25 휴장 · 토요일 · 1/4 09:45(늦은 개장) → 아무것도 안 함", quiet, [0, 0, 0, 0, 0, 0, 0, 0]);
    q = await cc("2027-01-04T01:15:00Z", stale);
    eq("1/4(늦은 개장일) 10:15 부터는 봄", q.posts, ["watchdog.yml"]);
    eq("시각 읽기: ms · 초 · 날짜 글 · 시각 글 · 모르는 꼴", [chanAge({ ts: ms - 5000 }, ms), chanAge({ ts: (ms - 5000) / 1000 }, ms), chanAge({ ts: "2026-12-22 17:29:00" }, ms), chanAge({ at: "17:29:30" }, ms), chanAge({ t: { a: 1 } }, ms), chanAge({ at: "17:34:00" }, ms), chanAge({ at: "23:50:00" }, ms)], [5, 5, 60, 30, null, -240, 63600]);
  }
  globalThis.fetch = keepFetch; }
