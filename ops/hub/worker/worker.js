// kospi-ops-hub — 총괄 웹판(docs/ops/)의 실시간 창구 (2026-12-09 사용자 요청 "총괄 웹판 … 실시간 업무 상황")
// 브라우저가 GitHub 를 직접 읽으면 같은 인터넷 주소에서 시간당 60번까지만 된다. 이 Worker 가 대신 읽어(토큰 한도 시간당 5,000번)
// 짧게 묶어 둔 값을 웹판에 준다. 읽기만 한다 — 워크플로를 부르거나 무엇을 고치지 않는다.
//   GET /hub?lv=<live.json 의 gen_ts>  최근 실행 80개(12초 묶음) · 실시간 요약 live.json(바뀌었을 때만) · 최근 커밋(60초) · 실시간 중계 맥박(15초)
//   GET /runs   지난 26시간 실행(hub-data 가지 runs.json, 60초)      GET /dh   자료 수집 현황 status.json(datahub-data 가지, 60초)
// 비밀값: GH_TOKEN(이 저장소의 Actions 실행 권한 토큰 — 공개 저장소 읽기에도 씀). wrangler secret 으로만 넣는다(ops-hub-deploy 워크플로).
// 공개 저장소의 공개 자료만 정해진 주소로 읽으므로 토큰이 다른 곳에 쓰이지 않는다. 배포: .github/workflows/ops-hub-deploy.yml
const REPO = "june1579-cmd/kospi-dashboard";
const API = "https://api.github.com/repos/" + REPO;
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, OPTIONS", "Access-Control-Max-Age": "86400" };
const CC = { success: "s", failure: "f", cancelled: "x", skipped: "k", timed_out: "t", neutral: "n", action_required: "a", startup_failure: "u", stale: "x" };
const EV = { schedule: "S", workflow_dispatch: "D", push: "P", workflow_run: "R", dynamic: "Y" };
// 실시간 중계 채널: [맥박 이름, 채널(없으면 기본), 글 종류]
const HB = [["money:tick", "money", "tick"], ["theme:tick", "theme", "tick"], ["lead:tick", "lead", "tick"], ["spat:tick", "spat", "tick"], ["opt:chain", "opt", "chain"], ["usx:px", "usx", "px"]];   // 자료 수집 현황 registry.json 의 hb 와 같은 이름
const MEM = {};   // 같은 Worker 안에서 잠깐 묶어 두는 값 { 열쇠: {t, v, p} }

function J(obj, status, extra) {
  return new Response(typeof obj === "string" ? obj : JSON.stringify(obj), { status: status || 200, headers: { ...CORS, "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...(extra || {}) } });
}

async function once(key, ttl, fn) {
  const m = MEM[key], now = Date.now();
  if (m && now - m.t < ttl) return m.v;
  if (m && m.p) return m.p;                       // 이미 받는 중이면 같은 결과를 기다림
  const p = fn().then((v) => { MEM[key] = { t: Date.now(), v }; return v; }, (e) => { if (MEM[key]) MEM[key].p = null; if (m) return m.v; throw e; });
  MEM[key] = { t: m ? m.t : 0, v: m ? m.v : null, p };
  return p;
}

async function gh(env, path, raw) {
  const h = { "Accept": raw ? "application/vnd.github.raw+json" : "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "kospi-ops-hub" };
  if (env.GH_TOKEN) h.Authorization = "Bearer " + env.GH_TOKEN;
  const r = await fetch(API + path, { headers: h, cf: { cacheTtl: 0 } });
  const rl = r.headers.get("x-ratelimit-remaining");
  if (rl !== null) MEM.rl = { t: Date.now(), v: +rl };
  if (!r.ok) throw new Error("GitHub " + r.status + " " + path.split("?")[0]);
  return raw ? r.text() : r.json();
}

function ms(s) { const t = Date.parse(s || ""); return isNaN(t) ? null : t; }

async function runs(env) {
  return once("runs", 12000, async () => {
    const j = await gh(env, "/actions/runs?per_page=80&exclude_pull_requests=true");
    return (j.workflow_runs || []).map((r) => {
      const a = ms(r.run_started_at || r.created_at), b = ms(r.updated_at), done = r.status === "completed";
      const f = ((r.path || "").split("/").pop() || "").split("@")[0] || r.name || "";
      return [r.id, f, done ? (CC[r.conclusion] || "n") : (r.status === "in_progress" ? "r" : "q"), EV[r.event] || String(r.event || "?").slice(0, 1).toUpperCase(),
        Math.floor((a || 0) / 1000), done && a && b ? Math.floor((b - a) / 1000) : null, /깨우기/.test(r.name || "") ? 1 : 0, r.run_attempt || 1];
    });
  });
}

async function commits(env) {
  return once("commits", 60000, async () => {
    const j = await gh(env, "/commits?sha=main&per_page=30");
    return (j || []).map((c) => [String(c.sha || "").slice(0, 7), ms((c.commit && c.commit.committer || {}).date), String((c.commit && c.commit.message) || "").split("\n")[0].slice(0, 110), (c.commit && c.commit.author || {}).name || ""]);
  });
}

async function fileOf(env, key, path, ref, ttl) {
  return once(key, ttl, async () => {
    const t = await gh(env, "/contents/" + path + "?ref=" + ref, true);
    const m = /"gen_ts"\s*:\s*(\d{13})/.exec(t.slice(0, 600));
    return { text: t, gen: m ? +m[1] : null };
  });
}

// 응답 앞부분만 읽기(채널 글이 수백 KB 라서 — 시각만 필요)
async function head(resp, max) {
  if (!resp.body) return (await resp.text()).slice(0, max);
  const rd = resp.body.getReader(), dec = new TextDecoder();
  let buf = "";
  while (buf.length < max) { const o = await rd.read(); if (o.done) break; buf += dec.decode(o.value, { stream: true }); }
  try { await rd.cancel(); } catch (e) { }
  return buf.slice(0, max);
}
function hbTime(txt, type) {
  const i = txt.indexOf('"' + type + '":{'); if (i < 0) return null;
  const s = txt.substr(i, 420), m = /"ts":(\d{13})/.exec(s); if (m) return +m[1];
  const d = /"date":"(\d{4}-\d{2}-\d{2})"/.exec(s), t = /"(?:at|asof|t)":"(\d{2}):(\d{2}):(\d{2})"/.exec(s);
  return d && t ? Date.parse(d[1] + "T" + t[1] + ":" + t[2] + ":" + t[3] + "+09:00") : null;
}
async function beats(env) {
  return once("hb", 15000, async () => {
    const out = {}; if (!env.RT) return out;
    const jobs = [env.RT.fetch("https://rt/last").then((r) => r.text()).then((t) => {
      const m = /"ts":(\d{13})/.exec(t); if (m) out[/"night"\s*:\s*(true|1)/.test(t) ? ":night" : ":now"] = +m[1];
    }).catch(() => { })];
    for (const [k, ch, type] of HB) jobs.push(env.RT.fetch("https://rt/last?ch=" + ch).then((r) => head(r, 3000)).then((t) => { const v = hbTime(t, type); if (v) out[k] = v; }).catch(() => { }));
    await Promise.all(jobs);
    return out;
  });
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (req.method !== "GET") return J({ ok: false, why: "GET 만" }, 405);
    const url = new URL(req.url), p = url.pathname;
    try {
      if (p === "/hub") {
        const lv = +(url.searchParams.get("lv") || 0);
        const [rs, cm, hb, lf] = await Promise.all([runs(env).catch((e) => ({ err: String(e.message || e) })), commits(env).catch(() => null), beats(env).catch(() => ({})),
          fileOf(env, "live", "live.json", "hub-data", 15000).catch(() => null)]);
        const meta = { v: 1, at: Date.now(), runs: Array.isArray(rs) ? rs : null, runs_err: Array.isArray(rs) ? null : rs.err, commits: cm, hb, live_gen: lf ? lf.gen : null, rl: MEM.rl ? MEM.rl.v : null };
        const same = lf && lf.gen && lv && lf.gen === lv;
        const body = JSON.stringify(meta);
        return J(body.slice(0, -1) + ',"live":' + (lf && !same ? lf.text : "null") + "}");
      }
      if (p === "/runs") { const f = await fileOf(env, "runsf", "runs.json", "hub-data", 60000); return J(f.text); }
      if (p === "/dh") { const f = await fileOf(env, "dh", "status.json", "datahub-data", 60000); return J(f.text); }
      if (p === "/" || p === "/health") return J({ ok: true, name: "kospi-ops-hub", repo: REPO, token: env.GH_TOKEN ? "있음" : "없음", relay: env.RT ? "연결" : "없음", endpoints: ["/hub", "/runs", "/dh"], rl: MEM.rl ? MEM.rl.v : null });
      return J({ ok: false, why: "없는 주소" }, 404);
    } catch (e) {
      return J({ ok: false, why: String(e && e.message || e) }, 502);
    }
  },
};
