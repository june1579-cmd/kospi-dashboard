// 장중 도달 확률 정시 시계 (Cloudflare Worker, 2026-11-27 사용자 지시: "08:30·09:10 전에 결과가 나와야 한다").
// GitHub 예약(schedule)은 몇 시간씩 늦거나 빠지므로, 정확한 Cloudflare 예약이 정해진 시각에 GitHub 작업 실행을 요청한다.
// 계산은 GitHub Actions 가 한다. 이 코드는 시각 확인 → 결과·실행 상태 확인 → 필요하면 실행 요청만 한다.
// 비밀값: GH_TOKEN(이 저장소 Actions 쓰기·Contents 읽기만 되는 토큰)은 Worker 비밀로만 둔다.
// 2026-12-20 업그레이드 요청 U-1220-3: 휴장일·늦은 개장일 표(pkg/holidays_kr.json)를 배포 때 함께 묶어 넣는다(3분마다 GitHub 에서 읽지 않음).
// 표가 바뀌면 cfclock-deploy 가 다시 배포한다(그 워크플로의 paths 에 pkg/holidays_kr.json).
import CAL from "../pkg/holidays_kr.json" with { type: "json" };
const HOLIDAYS = new Set(CAL.holidays || []);
const SHORT = Object.fromEntries((CAL.short_sessions || []).map((s) => [s.date, s]));
const REPO = "june1579-cmd/kospi-dashboard";
const API = "https://api.github.com/repos/" + REPO;

// 한국 시각(평일) → 할 일
export const SLOTS = {
  "06:31": ["pre"],            // 06:50판(옛 08:30판) 계산 — 입력이 모두 확정되는 06:30 바로 뒤(2026-12-01 사용자 승인)
  "06:45": ["pre?"],           // 06:50판 확인, 없거나 빠진 값이 있으면 다시(06:50 전에 나오게)
  "07:20": ["pre?"],
  "08:02": ["am?"],            // 오전 수급 수집 출발 — 08:10판을 이 작업이 08:10:00 에 계산(2026-12-01), 08:40부터 수집, 08:50판·09:10판·10:00판도 여기서
  "08:13": ["am?"],            // 확인(없으면 다시)
  "08:20": ["pre?"],
  "08:30": ["am?"],
  "12:02": ["pm?"],            // 오후 수급 수집 출발(13:00판·14:50판·15:40판도 이 작업이 계산)
  "12:15": ["pm?"],
  "16:21": ["eve"],            // 16:20판 계산
  "16:35": ["bars"],           // 새 판용 1분봉 더하기 + 모형 다시 학습(reach-bars)
  "16:45": ["eve?"],
  "20:07": ["night"],          // 20:10판 계산(NXT 애프터마켓 20:00 마감 뒤)
  "20:20": ["night?"],
};

export function kst(ms) {
  const d = new Date(ms + 9 * 3600e3);
  const p = (n) => String(n).padStart(2, "0");
  return { date: `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}`,
           hm: `${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`, dow: d.getUTCDay() };
}

async function gh(env, path, opt = {}) {
  const r = await fetch(API + path, { ...opt, headers: {
    "Authorization": "Bearer " + env.GH_TOKEN, "Accept": opt.accept || "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "kospi-reach-clock", ...(opt.body ? { "Content-Type": "application/json" } : {}) } });
  return r;
}

async function dispatch(env, wf, inputs) {
  const r = await gh(env, `/actions/workflows/${wf}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main", inputs }) });
  return `${wf} ${JSON.stringify(inputs)} → ${r.status}${r.status === 204 ? " 실행 요청됨" : " 실패: " + (await r.text()).slice(0, 200)}`;
}

async function readJson(env, path) {
  const r = await gh(env, `/contents/${path}?ref=main`, { accept: "application/vnd.github.raw+json" });
  if (!r.ok) return null;
  try { return JSON.parse(await r.text()); } catch { return null; }
}

// 오늘(한국) 만들어진 intraday-flow 실행 중 [fromHm, toHm) 사이에 생긴 것이 진행 중·대기 중인지
// 2026-12-20 업그레이드 요청 U-1219-3: 12/18 08:45 오전 예비 예약(50211966292)이 181분 늦게 11:46 에 생겨 'am' 줄에서 queued 로 기다렸는데,
// 12:02 'pm?' 확인이 생긴 시각만 보고 이것을 오후 작업으로 세어 오후 수집이 12:15 에야 출발했다(교대 빈틈 682초).
// 이제 그 몫(part)의 실행만 센다: (1) 이름이 'intraday-flow · 정시 시계 <part>' 인 실행, 또는 (2) 예약(schedule) 실행 중 이미 도는(in_progress) 것.
// queued 인 예약 실행은 다른 줄을 기다리는 늦은 예비일 수 있어 세지 않는다(같은 줄의 늦은 예비는 guard.py 가 정시 시계 실행을 보고 스스로 멈춤).
async function flowRunning(env, today, fromHm, toHm, part) {
  const r = await gh(env, `/actions/workflows/intraday-flow.yml/runs?per_page=20`);
  if (!r.ok) return null;
  const runs = (await r.json()).workflow_runs || [];
  return runs.some((x) => {
    const k = kst(Date.parse(x.created_at));
    if (!(k.date === today && k.hm >= fromHm && k.hm < toHm && (x.status === "in_progress" || x.status === "queued" || x.status === "waiting" || x.status === "pending"))) return false;
    if (String(x.display_title || "").endsWith("정시 시계 " + part)) return true;
    return x.event === "schedule" && x.status === "in_progress";
  });
}

export async function act(env, task, t) {
  if (task === "pre") return dispatch(env, "reach.yml", { what: "pre" });
  if (task === "eve") return dispatch(env, "reach.yml", { what: "eve" });
  if (task === "pre?") {
    const d = await readJson(env, "docs/reach/data/pre.json");
    if (d && d.for_date === t.date && !(d.status || []).length) return `06:50판 있음(${d.built})`;
    return "06:50판 없음·빠진 값 → " + await dispatch(env, "reach.yml", { what: "pre" });
  }
  if (task === "bars") return dispatch(env, "reach-bars.yml", { limit: "0", fit: "yes" });
  if (task === "night") return dispatch(env, "reach-night.yml", { what: "b2010" });
  if (task === "night?") {
    const d = await readJson(env, "docs/reach/data/b2010.json");
    if (d && d.base_date === t.date && !(d.status || []).length) return `20:10판 있음(${d.built})`;
    return "20:10판 없음·빠진 값 → " + await dispatch(env, "reach-night.yml", { what: "b2010" });
  }
  if (task === "eve?") {
    const d = await readJson(env, "docs/reach/data/eve.json");
    if (d && String(d.built || "").slice(0, 10) === t.date && !(d.status || []).length) return `16:20판 있음(${d.built})`;
    return "16:20판 없음·빠진 값 → " + await dispatch(env, "reach.yml", { what: "eve" });
  }
  if (task === "am?" || task === "pm?") {
    const [a, b] = task === "am?" ? ["06:00", "11:30"] : ["11:30", "15:50"];
    const run = await flowRunning(env, t.date, a, b, task.slice(0, 2));
    if (run) return `${task.slice(0, 2)} 수급 수집 이미 진행 중`;
    return `${task.slice(0, 2)} 수급 수집 없음 → ` + await dispatch(env, "intraday-flow.yml", { part: task.slice(0, 2) });
  }
  return "모르는 할 일 " + task;
}

// ---- 지금판(실시간) 감시·자동 복구 (2026-12-02 사용자 요청 "오류 감시")
// 장중(평일 09:09~15:27) 3분마다 중계의 마지막 값 시각을 본다. 150초 넘게 멈춰 있으면 중계만 따로 돌리는 실행(rt-test relay)을 출발시킨다(하루 3번까지 — 휴장일에 헛돌지 않게).
// 두 번째 복구부터는 감시(watchdog)도 바로 불러 카카오톡 알림이 나가게 한다.
// 2026-12-20 업그레이드 요청 U-1220-3: 늦은 개장일(short_sessions)은 감시 시작을 (deriv_open·open 가운데 이른 시각 + 10분)으로 미룸 — 감시(watchdog.py rt_start)와 같은 식. 표에 없는 날은 09:09 그대로.
export function rtStart(date) {
  const s = SHORT[date];
  const hms = s ? [s.deriv_open, s.open].filter(Boolean).sort() : [];
  if (!hms.length) return "09:09";
  const [h, m] = hms[0].split(":").map(Number), v = h * 60 + m + 10;
  return `${String(Math.floor(v / 60)).padStart(2, "0")}:${String(v % 60).padStart(2, "0")}`;
}

export async function rtCheck(env, ms) {
  const t = kst(ms);
  if (t.dow === 0 || t.dow === 6 || HOLIDAYS.has(t.date) || t.hm < rtStart(t.date) || t.hm > "15:27") return [`${t.date} ${t.hm} 지금판 감시: 장중 아님${HOLIDAYS.has(t.date) ? "(휴장일)" : t.hm < rtStart(t.date) && t.hm >= "09:09" ? "(늦은 개장일 — " + rtStart(t.date) + "부터)" : ""}`];   // 2026-12-20 U-1220-3
  if (!env.RT) return [`${t.date} ${t.hm} 지금판 감시: 중계 연결(RT) 없음`];
  let age = null, why = "";
  try { const r = await env.RT.fetch("https://rt/last"); const j = await r.json(); age = j && j.ts ? (ms - j.ts) / 1000 : null; if (age === null) why = "값 없음"; }
  catch (e) { why = "중계 응답 없음 " + e; }
  if (age !== null && age < 150) return [`${t.date} ${t.hm} 지금판 감시: 정상(${age.toFixed(0)}초 전)`];
  if (!env.GH_TOKEN) return [`${t.date} ${t.hm} 지금판 멈춤 — GH_TOKEN 없어 복구 못 함`];
  const r = await gh(env, `/actions/workflows/rt-test.yml/runs?per_page=30`);
  const runs = r.ok ? ((await r.json()).workflow_runs || []).filter((x) => kst(Date.parse(x.created_at)).date === t.date && /relay/.test(x.display_title || "")) : [];
  const head = `${t.date} ${t.hm} 지금판 멈춤(${age === null ? why : age.toFixed(0) + "초째"})`;
  if (runs.some((x) => x.status !== "completed" && ms - Date.parse(x.created_at) < 6 * 60e3)) return [head + " — 복구 실행이 막 출발함, 기다림"];
  if (runs.length >= 3) return [head + " — 오늘 복구 3번 시도함, 더 하지 않음(휴장일이거나 한국투자 실시간 문제)"];
  const out = [head + " → 복구 " + (runs.length + 1) + "번째: " + await dispatch(env, "rt-test.yml", { mode: "relay", until: t.hm < "12:00" ? "12:01" : "15:46" })];
  if (runs.length >= 1) out.push("감시 부름: " + await dispatch(env, "watchdog.yml", {}));
  return out;
}

// ---- 야간선물 실시간 감시·자동 복구 (2026-12-02 사용자 지시 "쓸 수 있는 에이전트를 전부 연동")
// 야간장(평일 18:05 ~ 다음 날 05:55) 15분마다 중계의 마지막 값 시각을 본다. 6분 넘게 멈춰 있고 night-rt 실행이 없으면 한 번 출발시킨다(12시간 안에 3번까지 — 휴장일 밤에 헛돌지 않게).
// 실행은 도는데 값이 없으면(한국투자 조회 문제) 다시 출발시키지 않고 감시(watchdog)만 부른다.
export async function nightCheck(env, ms) {
  const t = kst(ms);
  const eve = t.dow >= 1 && t.dow <= 5 && t.hm >= "18:05", dawn = t.dow >= 2 && t.dow <= 6 && t.hm <= "05:55";
  if (!eve && !dawn) return [`${t.date} ${t.hm} 야간선물 감시: 야간장 아님`];
  if (!env.RT) return [`${t.date} ${t.hm} 야간선물 감시: 중계 연결(RT) 없음`];
  let age = null, why = "";
  try { const r = await env.RT.fetch("https://rt/last"); const j = await r.json(); age = j && j.ts ? (ms - j.ts) / 1000 : null; if (age === null) why = "값 없음"; }
  catch (e) { why = "중계 응답 없음 " + e; }
  if (age !== null && age < 360) return [`${t.date} ${t.hm} 야간선물 감시: 정상(${age.toFixed(0)}초 전)`];
  if (!env.GH_TOKEN) return [`${t.date} ${t.hm} 야간선물 멈춤 — GH_TOKEN 없어 복구 못 함`];
  const r = await gh(env, `/actions/workflows/night-rt.yml/runs?per_page=30`);
  const runs = r.ok ? ((await r.json()).workflow_runs || []).filter((x) => ms - Date.parse(x.created_at) < 12 * 3600e3) : [];
  const head = `${t.date} ${t.hm} 야간선물 멈춤(${age === null ? why : (age / 60).toFixed(0) + "분째"})`;
  const live = runs.filter((x) => x.status !== "completed");
  if (live.some((x) => ms - Date.parse(x.created_at) < 10 * 60e3)) return [head + " — 실행이 막 출발함, 기다림"];
  if (live.length) return [head + " — 실행은 도는데 값이 없음(한국투자 조회 문제일 수 있음), 다시 출발시키지 않음"];
  const fix = runs.filter((x) => x.event === "workflow_dispatch" && !/깨우기/.test(x.display_title || ""));
  if (fix.length >= 3) return [head + " — 복구 3번 시도함, 더 하지 않음(휴장일 밤이거나 한국투자 조회 문제)"];
  const out = [head + " → 복구 " + (fix.length + 1) + "번째: " + await dispatch(env, "night-rt.yml", {})];
  if (fix.length >= 1) out.push("감시 부름: " + await dispatch(env, "watchdog.yml", {}));
  return out;
}

export async function tick(env, ms) {
  const t = kst(ms);
  if (t.dow === 0 || t.dow === 6) return [`${t.date} ${t.hm} 주말 — 건너뜀`];
  const tasks = SLOTS[t.hm];
  if (!tasks) return [`${t.date} ${t.hm} 할 일 없음`];
  if (!env.GH_TOKEN) return [`${t.date} ${t.hm} GH_TOKEN 없음 — 실행 못 함`];
  const out = [];
  for (const k of tasks) {
    try { out.push(`${t.date} ${t.hm} ${k}: ` + await act(env, k, t)); }
    catch (e) { out.push(`${t.date} ${t.hm} ${k}: 오류 ${e}`); }
  }
  return out;
}

export default {
  async scheduled(event, env, ctx) {
    const c = String(event.cron || "");
    const out = c.startsWith("*/3") ? await rtCheck(env, event.scheduledTime) : c.startsWith("*/15") ? await nightCheck(env, event.scheduledTime) : await tick(env, event.scheduledTime);
    for (const l of out) console.log(l);
  },
  async fetch(req, env) {
    const t = kst(Date.now());
    const body = { now_kst: `${t.date} ${t.hm}`, token: env.GH_TOKEN ? "있음" : "없음",
      slots_kst_weekdays: SLOTS };
    return new Response(JSON.stringify(body, null, 1), { headers: { "content-type": "application/json; charset=utf-8" } });
  },
};
