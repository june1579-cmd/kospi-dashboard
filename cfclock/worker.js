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
  "20:45": ["bars2"],          // 2026-12-24 U-1223-1(사용자 승인): 그날 옵션·야간선물 20시 1분봉을 더 받고 새 판 모형을 다시 학습(16:35 에는 아직 없는 것 — 전에는 GitHub 예비 예약이 자정 뒤에 올 때만 들어감)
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

// 2026-12-25 U-1224-15(사용자 승인): 실시간 수집은 한국투자가 받지 않는 AWS 가 섞이지 않는 러너(ubuntu-24.04-arm — 워크플로 runs-on 의 기본값)에서 돈다. 한 종류에 몰리므로, 그 종류의 자리가 안 나거나
// (6분 넘게 기다리기만 함) 그 러너에서 돌던 실행이 사라지면 다른 종류(X64)로 다시 출발시킨다 — 워크플로 입력 runner. 기다리기만 하던 실행은 먼저 취소한다(나중에 깨어나 같은 수집기가 둘 도는 일을 막음).
const X64 = "ubuntu-24.04", STUCK = 6 * 60e3;
const waiting = (runs, ms) => runs.filter((x) => x.status !== "completed" && x.status !== "in_progress" && ms - Date.parse(x.created_at) > STUCK);
async function cancelRuns(env, runs) {
  let n = 0;
  for (const x of runs) if ((await gh(env, `/actions/runs/${x.id}/cancel`, { method: "POST" })).ok) n++;
  return n;
}

async function dispatch(env, wf, inputs) {
  const go = () => gh(env, `/actions/workflows/${wf}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main", inputs }) });
  let r = await go();
  if (r.status === 422 && inputs.runner) { inputs = { ...inputs }; delete inputs.runner; r = await go(); }       // 그 워크플로에 runner 입력이 없으면(되돌린 때) 기본 러너로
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
async function flowRuns(env, today, fromHm, toHm, part, ms) {
  const r = await gh(env, `/actions/workflows/intraday-flow.yml/runs?per_page=20`);
  if (!r.ok) return null;
  const runs = ((await r.json()).workflow_runs || []).filter((x) => { const k = kst(Date.parse(x.created_at)); return k.date === today && k.hm >= fromHm && k.hm < toHm; });
  const mine = runs.filter((x) => String(x.display_title || "").endsWith("정시 시계 " + part)), stuck = waiting(mine, ms);
  return { on: mine.some((x) => x.status !== "completed" && !stuck.includes(x)) || runs.some((x) => x.event === "schedule" && x.status === "in_progress"),
           stuck, ended: mine.some((x) => x.status === "completed") };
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
  if (task === "bars2") return dispatch(env, "reach-bars.yml", { limit: "0", fit: "yes", kinds: "n20,owt,owm,om,owtx,owmx,omx" });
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
    const part = task.slice(0, 2), run = await flowRuns(env, t.date, a, b, part, t.ms);
    if (run && run.on) return `${part} 수급 수집 이미 진행 중`;
    // 2026-12-25 U-1224-15: 러너 자리를 못 얻고 기다리기만 하거나, 먼저 부른 실행이 벌써 끝나 버렸으면(시작하자마자 죽음) 다른 종류의 러너로
    const n = run && run.stuck.length ? await cancelRuns(env, run.stuck) : 0, other = run && (run.stuck.length || run.ended);
    return `${part} 수급 수집 없음${n ? ` · 러너 자리를 못 얻고 기다리던 실행 ${n}개 취소` : ""} → ` + await dispatch(env, "intraday-flow.yml", { part, ...(other ? { runner: X64 } : {}) });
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
  const stuck = waiting(live, ms);
  // 2026-12-29 U-1227-6: 실행은 도는데 값이 안 나오면(또는 복구를 다 썼으면) 감시를 부른다 — 15분 넘게 멈췄을 때 알림이 한 시간 주기를 기다리지 않게. 45분 뒤로는 매시 37분 감시가 이어서 봄
  const call = async (l) => age !== null && age > 900 && age < 2700 ? [l, "감시 부름: " + await dispatch(env, "watchdog.yml", {})] : [l];
  if (live.length > stuck.length) return call(head + " — 실행은 도는데 값이 없음(한국투자 조회 문제일 수 있음), 다시 출발시키지 않음");
  const fix = runs.filter((x) => x.event === "workflow_dispatch" && !/깨우기|넘겨받음/.test(x.display_title || ""));   // 2026-12-24 U-1224-6: 새 러너로 넘겨받은 실행은 복구로 세지 않음
  if (fix.length >= 3) return call(head + " — 복구 3번 시도함, 더 하지 않음(휴장일 밤이거나 한국투자 조회 문제)");
  // 2026-12-25 U-1224-15: 러너 자리를 못 얻고 기다리기만 하던 실행은 취소. 첫 복구는 다른 종류의 러너로, 다음은 기본 러너로 번갈아
  const n = stuck.length ? await cancelRuns(env, stuck) : 0;
  const out = [head + (n ? ` · 러너 자리를 못 얻고 기다리던 실행 ${n}개 취소` : "") + " → 복구 " + (fix.length + 1) + "번째: " + await dispatch(env, "night-rt.yml", stuck.length || fix.length % 2 === 0 ? { runner: X64 } : {})];
  if (fix.length >= 1) out.push("감시 부름: " + await dispatch(env, "watchdog.yml", {}));
  return out;
}

// ---- 실시간 토막 지킴이 (2026-12-22 사용자 지시 "모든 대시보드 실시간 작업들이 멈추지 않도록 지금 상태를 평가하고 보완")
// 실시간 수집 워크플로는 토막(한국 시각)마다 한 실행이 3~4시간을 돈다. 그 실행이 도중에 사라지면(12/22 09:41 theme-rt — 러너와 GitHub 연결 끊김, 12/18 20:00 stockpat-rt — 러너 종료 신호,
// 시작하자마자 값을 못 받아 끝남, 새 러너로 넘기기가 끊김) 다음 토막까지 빈칸이 된다. 3분(저녁·밤 5분)마다 '지금 토막인데 도는 실행이 없는' 워크플로를 찾아 같은 토막을 다시 출발시킨다.
//   · 도는 실행 = 그 워크플로의 in_progress 실행, 또는 6분 안에 만들어져 기다리는 실행(2026-12-25 전에는 10분). 6분 넘게 기다리기만 하면 러너 자리를 못 얻은 것 — 취소하고 다른 종류의 러너로 출발시킨다(U-1224-15).
//   · 첫 번째 다시 출발은 다른 종류의 러너(X64)로, 두 번째는 워크플로의 기본 러너로.
//   · 토막 시작 뒤 8분은 기다리고(깨우기·넘기기가 진행 중일 수 있음), 끝 6분 전부터는 하지 않는다. 그 워크플로에 6분 안에 만들어진 실행이 있으면 기다린다.
//   · 한 토막에 2번까지만 다시 출발(이름에 '깨우기'나 '넘겨받음'이 든 실행은 세지 않음 — 2026-12-24 U-1224-6: 다시 출발시킨 실행이 못 붙는 러너에 걸려 넘기면 그 실행까지 '다시 출발'로 세던 것). 두 번째부터는 감시(watchdog)도 불러 카카오톡 알림이 나가게 한다.
//   · 다시 출발시킨 실행은 입력이 until(끝 시각)뿐이라 워크플로가 지금 시각으로 시간대를 정한다(손으로 돌린 것과 같음) — 넘기기 횟수도 처음부터.
// 넣지 않은 것: intraday-flow(판 계산이 얽혀 있어 위 am?/pm? 와 지금판 감시가 맡음) · night-rt(아래 야간선물 감시가 맡음) · money-us-rt(미국 휴장일에는 스스로 일찍 끝남).
// 토막 표는 각 워크플로의 예약 식·끝 시각과 맞춰 둔다 — 워크플로의 시간이 바뀌면 여기도 고칠 것(SYSTEM.md '실시간 토막 지킴이').
const G = (s, e, until, night) => ({ s, e, until: until || e, night: !!night });
export const SEGS = {
  "money-rt.yml":    { segs: [G("07:57", "12:00"), G("11:58", "16:00"), G("15:58", "20:00", "20:12")], inputs: (g) => ({ until: g.until }) },
  "theme-rt.yml":    { segs: [G("07:54", "11:58"), G("11:55", "15:58"), G("15:55", "20:00", "20:02")], inputs: (g) => ({ until: g.until }) },
  "stockpat-rt.yml": { segs: [G("08:01", "12:00"), G("11:58", "16:00"), G("15:58", "20:02")], inputs: (g) => ({ until: g.until }) },
  "usx-rt.yml":      { segs: [G("07:58", "11:58"), G("11:59", "15:58"), G("15:59", "20:10")], inputs: (g) => ({ until: g.until }) },
  "lead-rt.yml":     { segs: [G("08:51", "12:20"), G("12:20", "15:40")], inputs: (g) => ({ until: g.until }) },
  "opt-live.yml":    { segs: [G("08:55", "12:25"), G("12:22", "15:47")], inputs: (g) => ({ mode: "live", until: g.until }) },
  "watch-rt.yml":    { segs: [G("07:56", "12:00"), G("11:58", "16:00"), G("15:58", "20:10"), G("20:08", "01:45", "01:45", true), G("01:43", "07:00", "07:30", true)], inputs: (g) => ({ until: g.until }) },
};
const mm = (hm) => Number(hm.slice(0, 2)) * 60 + Number(hm.slice(3));
const prevDate = (date) => new Date(Date.parse(date + "T00:00:00Z") - 864e5).toISOString().slice(0, 10);
const tradingDay = (date) => { const w = new Date(date + "T00:00:00Z").getUTCDay(); return w >= 1 && w <= 5 && !HOLIDAYS.has(date); };
// 지금(한국 시각)이 토막 g 의 지킴 구간[시작+8분, 끝-6분] 안이면 그 토막의 시작 시각(ms), 아니면 null. 밤 토막은 자정을 넘으므로 '세션 날짜'(저녁이 속한 날)가 거래일인지 본다.
export function segStart(g, t, ms) {
  const n = mm(t.hm), s = mm(g.s), e = mm(g.e), wrap = e < s;
  let since, sess = t.date;
  if (!wrap) { if (n < s + 8 || n > e - 6) return null; since = n - s; if (g.night && s < 12 * 60) sess = prevDate(t.date); }
  else if (n >= s + 8) since = n - s;                                    // 자정 전
  else if (n <= e - 6) { since = n + 1440 - s; sess = prevDate(t.date); } // 자정 뒤
  else return null;
  if (!tradingDay(sess)) return null;
  return ms - since * 60e3;
}

export async function segGuard(env, ms) {
  const t = kst(ms), due = [];
  for (const [wf, c] of Object.entries(SEGS)) for (const g of c.segs) { const st = segStart(g, t, ms); if (st !== null) { due.push([wf, c, g, st]); break; } }
  if (!due.length) return [`${t.date} ${t.hm} 토막 지킴이: 지킬 토막 없음`];
  if (!env.GH_TOKEN) return [`${t.date} ${t.hm} 토막 지킴이: GH_TOKEN 없음`];
  const live = new Set();
  for (const st of ["in_progress", "queued"]) {
    const r = await gh(env, `/actions/runs?status=${st}&per_page=100`);
    if (!r.ok) return [`${t.date} ${t.hm} 토막 지킴이: 실행 목록을 못 받음(${r.status}) — 이번에는 아무것도 하지 않음`];
    for (const x of (await r.json()).workflow_runs || []) {
      if (st === "queued" && ms - Date.parse(x.created_at) > STUCK) continue;      // 오래 기다리기만 하는 실행은 도는 것으로 치지 않음
      live.add(String(x.path || "").split("/").pop());
    }
  }
  const miss = due.filter(([wf]) => !live.has(wf));
  if (!miss.length) return [`${t.date} ${t.hm} 토막 지킴이: 정상(${due.length}개 도는 중)`];
  const out = [];
  for (const [wf, c, g, st] of miss) {
    const head = `${t.date} ${t.hm} 토막 지킴이: ${wf} ${g.s}~${g.e} 토막에 도는 실행 없음`;
    const r = await gh(env, `/actions/workflows/${wf}/runs?per_page=30`);
    if (!r.ok) { out.push(head + ` — 실행 목록을 못 받음(${r.status}), 건너뜀`); continue; }
    const runs = (await r.json()).workflow_runs || [];
    if (runs.some((x) => ms - Date.parse(x.created_at) < 6 * 60e3)) { out.push(head + " — 실행이 막 만들어짐, 기다림"); continue; }
    // 한 번 더 확인: 전체 목록에는 없었지만 이 워크플로의 목록에 도는 실행이 있으면(목록이 잠깐 어긋남) 건드리지 않는다 — 같은 수집기가 둘 도는 일을 막음
    const stuck = waiting(runs, ms);
    if (runs.some((x) => x.status !== "completed" && !stuck.includes(x))) { out.push(head + " — 이 워크플로 목록에는 도는 실행이 있음(목록 어긋남), 건드리지 않음"); continue; }
    const fix = runs.filter((x) => Date.parse(x.created_at) >= st && x.event === "workflow_dispatch" && !/깨우기|넘겨받음/.test(x.display_title || ""));
    if (fix.length >= 2) { out.push(head + " — 이 토막에서 2번 다시 출발시킴, 더 하지 않음"); continue; }
    const n = stuck.length ? await cancelRuns(env, stuck) : 0, inp = c.inputs(g);
    if (stuck.length || !fix.length) inp.runner = X64;
    out.push(head + (n ? ` · 러너 자리를 못 얻고 기다리던 실행 ${n}개 취소` : "") + ` → 다시 출발 ${fix.length + 1}번째: ` + await dispatch(env, wf, inp));
    if (fix.length >= 1) out.push("감시 부름: " + await dispatch(env, "watchdog.yml", {}));
  }
  return out;
}

// 2026-12-22 값이 멈춘 채널 찾기(같은 사용자 지시): 토막 지킴이는 '도는 실행이 있는가'만 본다 — 실행은 도는데 값이 안 나가는 경우(12/22 아침 돈의 흐름 4시간)는 못 본다.
// 그래서 15분마다(:00·:15·:30·:45) 중계(RT)에서 채널별 마지막 값의 시각을 읽어, 15분 넘게 멈춘 채널이 있으면 감시(watchdog)를 부른다. 여기서는 고치지 않는다 — 판정·카카오톡·수리 요청은 watchdog.py check_channels 몫.
// 보는 시간(거래일): 낮 = 지금판 감시 시작 10분 뒤 ~ 15:20, 저녁 = 16:20~19:45(저녁에도 값이 나오는 채널만). [채널, 글 종류, 저녁에도 봄] — watchdog.py 의 CHANNELS 와 같게 둘 것.
export const CHANS = [["money", "tick", true], ["theme", "tick", true], ["spat", "tick", true], ["watch", "q", true], ["lead", "tick", false], ["opt", "chain", false]];
export function chanAge(m, ms) {                       // 글 안의 시각 → 몇 초 전인가(모르면 null). ts 숫자(ms·초) · "YYYY-MM-DD HH:MM:SS"(한국) · at/t "HH:MM:SS"(한국, 날짜 없음)
  const v = m.ts;
  if (typeof v === "number") return (ms - (v > 1e11 ? v : v * 1000)) / 1000;
  const d = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})$/.exec(typeof v === "string" ? v : "");
  if (d) return (ms - Date.parse(`${d[1]}T${d[2]}+09:00`)) / 1000;
  const h = /^\d{2}:\d{2}:\d{2}$/.exec(typeof m.at === "string" ? m.at : typeof m.t === "string" ? m.t : "");
  if (!h) return null;
  const a = (ms - Date.parse(`${kst(ms).date}T${h[0]}+09:00`)) / 1000;
  return a < -300 ? a + 86400 : a;                     // 날짜 없는 시각이 지금보다 뒤면 어제 것
}
export async function chanCheck(env, ms) {
  const t = kst(ms);
  if (new Date(ms).getUTCMinutes() % 15 !== 0 || !env.RT || !tradingDay(t.date)) return [];
  const n = mm(t.hm), day = n >= mm(rtStart(t.date)) + 10 && n <= 15 * 60 + 20, eve = n >= 16 * 60 + 20 && n <= 19 * 60 + 45;
  if (!day && !eve) return [];
  const stale = []; let seen = 0;
  for (const [ch, type, evening] of CHANS) {
    if (!day && !evening) continue;
    let j;
    try { const r = await env.RT.fetch("https://rt/last?ch=" + ch); if (!r.ok) continue; j = await r.json(); } catch (e) { continue; }   // 중계를 못 읽으면 판단하지 않음
    seen++;
    const m = j && typeof j === "object" ? j[type] : null, a = m && typeof m === "object" ? chanAge(m, ms) : null;
    if (!m) stale.push(`${ch} 값 없음`); else if (a !== null && a > 15 * 60) stale.push(`${ch} ${Math.round(a / 60)}분 전`);
  }
  const head = `${t.date} ${t.hm} 채널 감시: `;
  if (!stale.length) return [head + (seen ? `정상(${seen}개)` : "중계를 읽지 못함")];
  if (!env.GH_TOKEN) return [head + `값 멈춤 ${stale.join(" · ")} — GH_TOKEN 없어 감시를 못 부름`];
  return [head + `값 멈춤 ${stale.join(" · ")} → 감시 부름: ` + await dispatch(env, "watchdog.yml", {})];
}
const guarded = async (env, ms) => {
  let out;
  try { out = await segGuard(env, ms); } catch (e) { out = ["토막 지킴이 오류 " + e]; }
  try { out = [...out, ...await chanCheck(env, ms)]; } catch (e) { out.push("채널 감시 오류 " + e); }
  return out;
};

export async function tick(env, ms) {
  const t = { ...kst(ms), ms };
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
    const c = String(event.cron || ""), ms = event.scheduledTime;
    // 2026-12-22: */3(한국 07:00~17:57)은 지금판 감시 + 토막 지킴이, */5(한국 18:00~06:55)는 토막 지킴이 + 15분마다(:00·:15·:30·:45) 야간선물 감시(전과 같은 간격). 앞 감시가 먼저 돌고 지킴이 오류는 따로 잡는다.
    let out;
    if (c.startsWith("*/3")) out = [...await rtCheck(env, ms), ...await guarded(env, ms)];
    else if (c.startsWith("*/5")) out = [...(new Date(ms).getUTCMinutes() % 15 === 0 ? await nightCheck(env, ms) : []), ...await guarded(env, ms)];
    else out = await tick(env, ms);
    for (const l of out) console.log(l);
  },
  async fetch(req, env) {
    const t = kst(Date.now());
    const body = { now_kst: `${t.date} ${t.hm}`, token: env.GH_TOKEN ? "있음" : "없음",
      slots_kst_weekdays: SLOTS };
    return new Response(JSON.stringify(body, null, 1), { headers: { "content-type": "application/json; charset=utf-8" } });
  },
};
