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
