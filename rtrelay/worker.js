// 장중 도달 확률 실시간 중계 (2026-12-02 사용자 요청 "반영 시간을 최소로" · "실시간 시세 표시, 오류 감시").
// 수집기(reach/rt.py, GitHub Actions)가 /pub 웹소켓으로 '지금판' 확률표(+시세 px)를 보내면, 웹판(/sub 웹소켓)으로 바로 돌려 준다.
// · 누구나: 확률표만(px 를 떼고 보냄) — 공개 웹판이라 실시간 시세를 아무에게나 다시 내보내지 않는다.
// · 등록된 기기: 시세(px)까지. 기기는 웹판이 만든 임의 값(d)으로 구분하고, 화면에 뜬 6자리 코드를 /approve(보내는 쪽 키 필요)로 승인한다.
// 보내는 쪽 키(RT_KEY)는 Worker 비밀. 기기 값은 해시만 저장한다.
// 2026-12-03 채널 추가: 주소에 ?ch=이름(예 money — 돈의 흐름 실시간)을 붙이면 채널끼리만 주고받는다(기존 주소는 그대로 — 장중 도달 확률·통합 결론과 섞이지 않음).
//   채널은 받은 글을 종류(type)별로 마지막 것을 하나씩 기억해 새로 붙은 화면에 모두 보내고(/last?ch= 은 {종류: 글} 묶음), 글 하나는 200KB 까지. 시세를 떼지 않고 그대로 돌려 준다(공개 통계라서).
// 2026-12-09 관심 100칸(채널 watch) 추가 — 2026-12-13 사용자 "관심 100칸에서 관심 41칸으로 수정"으로 41칸으로 줄였다가 같은 날 "다시 관심 100칸으로 수정"으로 되돌림: 칸 100개. 기존 채널·지금판의 동작은 그대로:
//   · 종류 이름이 '_' 로 시작하는 글(예 _u = 1초 변화분)은 붙어 있는 화면에 돌려주기만 하고 기억·저장하지 않는다(저장 횟수·종류 8개 한도에 안 셈).
//   · /cfg?ch= — 칸 구성(100칸, 2026-12-13 한때 41칸) 저장. GET 은 누구나, POST 는 편집 비밀번호(처음 저장할 때 정함, 해시만 저장, 1시간 10번 틀리면 막힘).
//     저장되면 같은 채널 화면·수집기에 {type:"cfg"} 로 바로 알리고 종류 cfg 로 기억한다. /cfgreset?ch= (보내는 쪽 키 필요) = 비밀번호 지우기(잊었을 때).
//   · 2026-12-09 사용자 "비밀번호 제거": 채널에 '열림'(open) 표시가 있으면 비밀번호 없이 저장하고, 비밀번호를 새로 정할 수도 없다(남이 먼저 잠그지 못하게).
//   · 2026-12-09 사용자 "컴퓨터마다 각각 다른 관심목록(방어종목의 관심목록처럼)": /cfg?ch=&dev=<기기 번호> 는 그 기기 칸만 저장·읽기(기기 번호는 웹판이 브라우저에 만든 글자).
//     수집기는 /cfg?ch=&union=1 로 모든 기기 칸을 합친 목록(stocks·top·specials)을 읽고, 저장될 때마다 {type:"cfg", stocks, top, specials} 로 바로 받는다.
//     30일 동안 열지 않은 기기는 합치기에서 빼고 지운다. 합친 종목 300개까지(넘는 것은 over), 위쪽 40칸 즉시 호가는 가장 최근에 연 기기부터 40종목까지.
//   · 2026-12-10 사용자 "허락 없이 무조건 알림": /al?ch=&dev= 기기별 목표가·설정(GET·POST), /al?ch=&all=1(보내는 쪽 키) 전부, /alhit?ch=(보내는 쪽 키) 울림 적기.
//     수집기가 목표를 직접 보고 울림을 적으면 {type:"_alert", dh(기기 번호를 가린 값), code, p, d, hit, v, r} 를 같은 채널 화면에 보낸다(기억하지 않음). 카카오톡은 수집기가 보낸다.
//     열림·닫힘은 /cfgreset 글 {open:true|false} 로만 바꾼다(보내는 쪽 키 — 워크플로 watch-rt task=open_edit·lock_edit). GET /cfg 는 open 을 알려 준다.
//   · 2026-12-13 사용자 "각 종목마다 세력 기준을 정할수 있도록": /xs?ch= 종목별 세력 기준(평균 거래대금 %·금액·주식 수, 호가 1~10)과 실시간 41칸 고르기(뺀 것·더한 것).
//     GET 은 누구나, POST 는 칸 구성과 같은 비밀번호. 저장되면 {type:"_xscfg", v} 를 같은 채널 화면·수집기에 알린다(값은 다시 GET).
const CORS = { "access-control-allow-origin": "*", "cache-control": "no-store" };
const PRE = { ...CORS, "access-control-allow-methods": "GET, POST, OPTIONS", "access-control-allow-headers": "content-type, authorization", "access-control-max-age": "86400" };
const J = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { ...CORS, "content-type": "application/json; charset=utf-8" } });
// 2026-12-09 관심 100칸: 칸 검사·정리(이름의 꺾쇠·따옴표 제거). 틀리면 null
// 2026-12-13 다시 관심 100칸(한때 41칸): 칸 100개. 41개로 오면(41칸 때 저장·41칸 옛 화면) 뒤를 빈칸으로 채우고, 41칸으로 줄일 때 자리가 없어 lost 에 남았던 칸은 42번째부터 빈칸에 돌려놓음
const NCELL = 100, OLDN = 41;
const fitCells = (arr) => {
  const out = arr.slice(0, NCELL).map((c) => c || null); while (out.length < NCELL) out.push(null);
  const lost = [];
  for (const c of arr.slice(NCELL)) {
    if (!c) continue;
    if (out.some((x) => x && x.k === c.k && x.c === c.c)) continue;
    const i = out.indexOf(null); if (i < 0) { lost.push(c); continue; }
    out[i] = c;
  }
  return { cells: out, lost };
};
const growCfg = (c) => {                         // 저장된 칸이 41개거나 lost 가 있으면 100칸으로(빠졌던 칸은 42번째부터 빈칸에) — 바뀌었으면 새 값, 아니면 null
  if (!c || !Array.isArray(c.cells) || (c.cells.length === NCELL && !c.lost)) return null;
  const cells = fitCells(c.cells).cells;
  for (const x of Array.isArray(c.lost) ? c.lost : []) {
    if (!x || cells.some((y) => y && y.k === x.k && y.c === x.c)) continue;
    let i = cells.indexOf(null, OLDN); if (i < 0) i = cells.indexOf(null); if (i < 0) break; cells[i] = x;
  }
  const out = { ...c, cells, fit100: new Date().toISOString() }; delete out.lost; delete out.fit41; return out;
};
// 칸에 호가 10단계 표가 보이는가 — 내용을 직접 골랐으면 o 가 들어 있을 때, 자동이면 칸 넓이(가로×세로)가 4칸 이상일 때(화면 index.html 의 showOf 와 같은 규칙)
const obShown = (c) => typeof c.s === "string" ? c.s.includes("o") : (c.w || 1) * (c.h || 1) >= 4;
const vpShown = (c) => typeof c.s === "string" ? c.s.includes("m") : (c.w || 1) * (c.h || 1) >= 6;   // 2026-12-14 매물대 표 — 자동이면 넓이 6칸부터
const cleanCells = (cells) => { const r = cleanCells0(cells); return r ? fitCells(r) : null; };   // {cells: 100개, lost} 또는 null
const cleanCells0 = (cells) => {
  if (!Array.isArray(cells) || (cells.length !== NCELL && cells.length !== OLDN)) return null;
  const txt = (x, n) => String(x == null ? "" : x).replace(/[<>"'`\\]/g, "").slice(0, n); const out = [];
  for (const c of cells) {
    if (c === null || c === undefined || c === 0 || c === "") { out.push(null); continue; }
    if (typeof c !== "object" || !/^[sx]$/.test(String(c.k)) || !/^[0-9A-Za-z_]{1,12}$/.test(String(c.c))) return null;
    const o = { k: String(c.k), c: String(c.c), n: txt(c.n, 40), m: txt(c.m, 4) };
    // 2026-12-14 사용자 "종목 칸들의 칸을 각각 크기 조절 … 크기를 키우면 보이는 내용도 수정가능 하도록" — 칸 크기 w·h(2~10칸, 없으면 1) · 보이는 내용 s(c 큰 차트·o 호가 10단계·t 입출강도 추이·i 수급·p 세력 매수 가격·m 매물대 표, "-" 는 기본만, 없으면 크기에 맞춰 자동)
    const w = Number(c.w), h = Number(c.h);
    if (Number.isInteger(w) && w >= 2 && w <= 10) o.w = w;
    if (Number.isInteger(h) && h >= 2 && h <= 10) o.h = h;
    if (typeof c.s === "string" && /^(-|[coitpm]{1,6})$/.test(c.s)) o.s = c.s;
    out.push(o);
  }
  return out;
};
// 2026-12-10 목표가 알림(사용자 "허락 없이 무조건 알림") — 기기마다 {종목: [{p 목표, d 'u'|'d'(이상·이하), on, hit 울린 때(ms)·0, hv 울린 값, rearm 다시 켜기 표시}]} · 종목 100개·종목당 10개까지
const cleanAl = (t) => {
  if (!t || typeof t !== "object" || Array.isArray(t)) return null;
  const out = {}; const keys = Object.keys(t); if (keys.length > 100) return null; const now = Date.now();
  for (const c of keys) {
    if (!/^[0-9A-Za-z_]{1,12}$/.test(c) || !Array.isArray(t[c]) || t[c].length > 10) return null;
    const arr = [];
    for (const x of t[c]) {
      const p = Number(x && x.p); if (!x || typeof x !== "object" || !isFinite(p) || p <= 0 || p >= 1e9) return null;
      const hit = Number(x.hit) || 0;
      arr.push({ p, d: x.d === "u" || x.d === "d" ? x.d : null, on: x.on !== false, k: x.k === true, hit: hit > 0 && hit < now + 86400e3 ? Math.round(hit) : 0, hv: isFinite(Number(x.hv)) && x.hv !== null ? Number(x.hv) : null, rearm: x.rearm === true });
    }
    if (arr.length) out[c] = arr;
  }
  return out;
};
// 2026-12-13 사용자 "각 종목마다 세력 기준을 정할수 있도록 … 전 한달 거래금액 나누기 거래일수 대비(선택 0.01~0.5%), 거래 금액, 주식수, 호가 조절 1~10"
//   종목별 세력 기준 {코드: {m 'p'(평균 거래대금 %)·'w'(금액 원)·'q'(주식 수), v 값, n 호가 수 1~10}} — 종목 300개까지
//   실시간 41칸 {m: 1, list: 관리 목록(종목 코드, 앞이 먼저), off: 뺀 등록} — 목록 종목마다 통합 호가+통합 체결, off 는 'UC:코드'(체결만 뺌) 'IF:K200F'(선물 호가) 'XR:코드'(X-Ray 검증 두 칸)
//   2026-12-13 사용자 "추가하고 제거는 암호를 넣기 … 여러 컴퓨터에서 접속을 하고있기에 관리가 필요" → 선택 "비밀번호 관리 목록으로 고정"·"매번 물음":
//   실시간 종목은 각 기기 위쪽 40칸이 아니라 관리 목록으로 정하고(처음 읽을 때 그때 합친 위쪽 40칸 종목으로 시작), 41칸을 바꾸는 글은 41칸 전용 비밀번호(rtpin)가 맞아야 함.
//   비밀번호는 소금 친 해시만 저장(rtpin:채널), 1시간에 10번 틀리면 막음. 처음 비밀번호는 맨 처음 맞춰 보는 글이 정함(rtcheck). 지우기는 보내는 쪽 키 /cfgreset {rtpin_reset:true}.
const XS_RANGE = { p: [0.01, 0.5], w: [1e5, 1e12], q: [1, 1e9] };
const cleanXs = (x) => {
  if (!x || typeof x !== "object" || Array.isArray(x)) return null;
  const keys = Object.keys(x); if (keys.length > 300) return null; const out = {};
  for (const c of keys) {
    const o = x[c]; if (!/^[0-9A-Za-z_]{1,12}$/.test(c)) return null;
    if (o === null) { out[c] = null; continue; }                 // null = 그 종목 설정 지우기(기본값으로)
    if (!o || typeof o !== "object") return null;
    const m = String(o.m), v = Number(o.v), n = Number(o.n), r = XS_RANGE[m];
    if (!r || !isFinite(v) || v < r[0] || v > r[1] || !Number.isInteger(n) || n < 1 || n > 10) return null;
    out[c] = { m, v: m === "q" ? Math.round(v) : m === "w" ? Math.round(v) : Math.round(v * 1e4) / 1e4, n };
  }
  return out;
};
const cleanRt = (r) => {
  if (!r || typeof r !== "object" || Array.isArray(r)) return null;
  const off = []; if (r.off !== undefined) { if (!Array.isArray(r.off) || r.off.length > 120) return null;
    for (const t of r.off) { const x = String(t); if (!/^(UN|UC|XR):[0-9A-Za-z_]{1,12}$/.test(x) && x !== "IF:K200F") return null; if (!off.includes(x)) off.push(x); } }
  const list = []; if (r.list !== undefined) { if (!Array.isArray(r.list) || r.list.length > 60) return null;
    for (const c of r.list) { const x = String(c); if (!/^[0-9A-Za-z_]{1,12}$/.test(x)) return null; if (!list.includes(x)) list.push(x); } }
  return { m: 1, list, off: off.filter((x) => !(x.startsWith("UN:") && list.includes(x.slice(3)))) };   // 목록 종목의 'UN:' 뺌은 목록에서 빼는 것으로 대신
};
const cleanVs = (v) => {          // 목소리 설정(다른 창·알림 창이 이어받음)
  if (!v || typeof v !== "object") return null; const txt = (x) => String(x == null ? "" : x).replace(/[<>"'`\\]/g, "").slice(0, 80);
  const num = (x, a, b, d) => { const n = Number(x); return isFinite(n) ? Math.max(a, Math.min(b, n)) : d; };
  return { sound: v.sound !== false, voice: txt(v.voice), ko: v.ko !== false, koVoice: txt(v.koVoice), rate: num(v.rate, 0.5, 2, 1), vol: num(v.vol, 0, 1, 1) };
};
// 카카오톡 보내기 줄(2026-12-10 사용자 "카카오톡 알림은 설정시에만 발송, 발송 방식도 설정 추가") — 기기마다 akq:채널:기기 = {day 한국 날짜, sent 그날 보낸 통수, items [{at, code, p, d, m 자세한 글, s 한 줄}], lastSum 하루 요약 보낸 날}
//   km 'now' 닿을 때마다 바로 · 'dig' ki(1·5·15)분 모아 한 통 · 'day' 15:40 뒤 하루 요약 / kc 하루 최대(10·30·100통). 카카오톡 글 한 통 200자 한도.
const KM = ["now", "dig", "day"], KI = [1, 5, 15], KC = [10, 30, 100];
const kst = (ms) => { const d = new Date(ms + 9 * 3600e3), iso = d.toISOString(); return { day: iso.slice(0, 10), min: d.getUTCHours() * 60 + d.getUTCMinutes(), hm: iso.slice(11, 16), md: iso.slice(5, 7) + "/" + iso.slice(8, 10) }; };
const packBest = (head, items) => { const a = packMsgs(head, items.map((i) => i.s)); return a.length > 1 ? packMsgs(head, items.map((i) => i.c || i.s)) : a; };   // 자세한 한 줄로 한 통에 들어가면 그대로, 아니면 짧은 한 줄로(그래도 넘치면 이어서)
const rng = (a, z, withDay) => withDay ? `${a.md} ${a.hm}${a.md === z.md && a.hm === z.hm ? "" : "~" + (z.md === a.md ? "" : z.md + " ") + z.hm}` : `${a.hm}${a.hm === z.hm ? "" : "~" + z.hm}`;
const packMsgs = (head, lines) => { const out = []; let cur = head; for (const l of lines) { if ((cur + "\n" + l).length > 190) { out.push(cur); cur = "(이어서) " + l; } else cur += "\n" + l; } out.push(cur); return out.map((x) => x.slice(0, 200)); };
const sha = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))].map((b) => b.toString(16).padStart(2, "0")).join("");
// PX_OPEN="1"(wrangler.toml, 2026-12-02 사용자 결정 "나만 보는 거야 상관없어 그냥 보이게 해")이면 기기 등록 없이 모두에게 시세까지 보낸다. 끄려면 값을 "0"으로.
const strip = (msg) => { try { const j = JSON.parse(msg); delete j.px; delete j.path; if (j.ref_price) { delete j.ref_price.S_n; delete j.ref_price.F_n; } return JSON.stringify(j); } catch { return null; } };

export class Hub {
  constructor(ctx, env) {
    this.ctx = ctx; this.open = env.PX_OPEN === "1"; this.last = null; this.pub = null; this.saved = 0; this.ok = null; this.pend = {}; this.by = null; this.bySaved = {};
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }
  async load() {
    if (this.ok === null) { this.ok = (await this.ctx.storage.get("ok")) || []; this.pend = (await this.ctx.storage.get("pend")) || {}; }
    if (this.last === null) { this.last = (await this.ctx.storage.get("last")) || ""; this.pub = this.last ? strip(this.last) : ""; }
  }
  async loadBy(ch) { if (!this.by) this.by = {}; if (!(ch in this.by)) this.by[ch] = (await this.ctx.storage.get("by:" + ch)) || {}; return this.by[ch]; }
  async cfgShared(ch) {                          // 같이 쓰는 칸 구성(기기 번호 없이) — 처음 기본 칸·옛 화면·기기 목록이 하나도 없을 때
    if (!this.cfgs) this.cfgs = {};
    if (!(ch in this.cfgs)) {
      let c = (await this.ctx.storage.get("cfg:" + ch)) || null;
      const g = growCfg(c); if (g) { c = g; await this.ctx.storage.put("cfg:" + ch, c); }   // 2026-12-13 다시 100칸으로(한 번)
      this.cfgs[ch] = c;
    }
    return this.cfgs[ch];
  }
  async devCfg(key) {                            // 2026-12-13 기기 칸 구성 — 41칸(또는 빠진 칸 lost)으로 저장돼 있으면 100칸으로 돌려 저장(한 번, 버전은 그대로 — 옛 화면이 열려 있어도 저장이 부딪히지 않게)
    let cur = (await this.ctx.storage.get(key)) || null;
    const g = growCfg(cur); if (g) { cur = g; await this.ctx.storage.put(key, cur); }
    return cur;
  }
  async pinGate(ch, b, pinH) {                   // 잠긴 채널의 비밀번호 확인 — 통과면 {first}, 아니면 {resp}
    const pin = String(b.pin || ""); const okPin = (x) => /^[0-9A-Za-z]{4,16}$/.test(x);
    if (!okPin(pin)) return { resp: J({ ok: false, why: "비밀번호는 숫자·영문 4~16자" }, 400) };
    const fk = "pinfail:" + ch; let fail = (await this.ctx.storage.get(fk)) || { n: 0, t: 0 };
    if (Date.now() - fail.t > 3600e3) fail = { n: 0, t: Date.now() };
    if (fail.n >= 10) return { resp: J({ ok: false, why: "비밀번호를 10번 틀려 1시간 동안 막힘" }, 429) };
    let salt = await this.ctx.storage.get("salt:" + ch); if (!salt) { salt = crypto.randomUUID(); await this.ctx.storage.put("salt:" + ch, salt); }
    const h = await sha(salt + "|" + pin);
    if (pinH && h !== pinH) { fail.n += 1; await this.ctx.storage.put(fk, fail); return { resp: J({ ok: false, why: "비밀번호가 다름", left: 10 - fail.n }, 403) }; }
    if (fail.n) await this.ctx.storage.delete(fk);
    let first = false;
    if (!pinH) { await this.ctx.storage.put("pin:" + ch, h); first = true; }                 // 처음 저장하는 사람이 정한 비밀번호
    if (b.newpin !== undefined) { const np = String(b.newpin); if (!okPin(np)) return { resp: J({ ok: false, why: "새 비밀번호는 숫자·영문 4~16자" }, 400) }; await this.ctx.storage.put("pin:" + ch, await sha(salt + "|" + np)); }
    return { first };
  }
  async cfg(req, ch, url) {                      // 2026-12-09 관심 100칸(2026-12-13 관심 100칸) — 칸 구성 저장. &dev=기기 번호 면 그 기기 것(기기마다 따로), &union=1 이면 모든 기기를 합친 목록
    const pinH = await this.ctx.storage.get("pin:" + ch), open = !!(await this.ctx.storage.get("open:" + ch));
    const dev = url.searchParams.get("dev");
    if (dev !== null && !/^[a-z0-9]{6,24}$/.test(dev)) return J({ ok: false, why: "기기 번호 꼴 오류(영문 소문자·숫자 6~24자)" }, 400);
    if (url.searchParams.get("union") && req.method === "GET") return J(await this.union(ch));
    const key = dev ? "dcfg:" + ch + ":" + dev : null;
    const cur = dev ? await this.devCfg(key) : await this.cfgShared(ch);
    if (req.method === "GET") {
      if (dev && cur && Date.now() - (cur.seen || 0) > 3600e3) {    // 열어 본 때(한 시간에 한 번만 적음 · 30일 안 열면 합치기에서 뺌) — 순서가 바뀌어 위쪽 40종목이 달라지면 수집기에 알림
        cur.seen = Date.now(); await this.ctx.storage.put(key, cur);
        const u = await this.union(ch); let old = null; try { old = JSON.parse((await this.loadBy(ch)).cfg || "null"); } catch {}
        if (!old || JSON.stringify(old.top || null) !== JSON.stringify(u.top) || JSON.stringify(old.stocks || null) !== JSON.stringify(u.stocks)) await this.pushUnion(ch, old && Array.isArray(old.cells) ? old.cells : cur.cells);
      }
      return J({ ok: true, ch, dev: dev || undefined, v: cur ? cur.v : 0, at: cur ? cur.at : null, cells: cur ? cur.cells : null, cols: cur && cur.cols ? cur.cols : null, pin: !!pinH && !open, open, n: NCELL, lost: cur && cur.lost ? cur.lost : undefined });
    }
    if (req.method !== "POST") return J({ ok: false, why: "GET·POST 만" }, 405);
    let b = {}; try { b = JSON.parse(await req.text()); } catch { return J({ ok: false, why: "글 꼴 오류" }, 400); }
    let first = false;
    if (!open) { const g = await this.pinGate(ch, b, pinH); if (g.resp) return g.resp; first = g.first; }   // 열린 채널은 비밀번호 칸을 무시(새로 정할 수도 없음)
    if (b.check && !Array.isArray(b.cells)) return J({ ok: true, open, pin: !open, first: open ? undefined : first, v: cur ? cur.v : 0 });
    const cc = cleanCells(b.cells);
    if (!cc) return J({ ok: false, why: "칸은 100개(41칸 옛 화면의 41개도 받음), 칸마다 {k:s|x, c:코드, n:이름}" }, 400);
    let clean = cc.cells;
    if (b.cells.length === OLDN && cur && Array.isArray(cur.cells) && cur.cells.length === NCELL) {   // 41칸 옛 화면의 저장 — 42번째부터는 지금 저장된 것을 그대로(옛 화면이 뒤 칸을 지우지 않게, 앞에 옮긴 것은 뒤에서 뺌)
      const head = clean.slice(0, OLDN); clean = head.concat(cur.cells.slice(OLDN).map((x) => x && !head.some((y) => y && y.k === x.k && y.c === x.c) ? x : null));
    }
    if (b.v !== undefined && cur && Number(b.v) !== cur.v) return J({ ok: false, why: dev ? "다른 창에서 먼저 바뀜" : "다른 기기에서 먼저 바뀜", v: cur.v, at: cur.at, cells: cur.cells }, 409);
    let nv;
    // 2026-12-10 사용자 "칸 갯수 조절 기능 추가, 예) 한 줄에 1개 부터 20개까지" — 한 줄 칸 수(1~20)도 기기마다(안 보내면 앞 값 유지)
    const cols = Number.isInteger(Number(b.cols)) && Number(b.cols) >= 1 && Number(b.cols) <= 20 ? Number(b.cols) : (cur && cur.cols) || null;
    if (dev) { nv = { v: (cur ? cur.v : 0) + 1, at: new Date().toISOString(), seen: Date.now(), cells: clean, cols }; await this.ctx.storage.put(key, nv); await this.pushUnion(ch, clean); }   // 저장하면 lost(옮기다 못 넣은 것) 알림은 지움
    else nv = await this.saveCfg(ch, clean);
    return J({ ok: true, v: nv.v, at: nv.at, open, first: open ? undefined : first, n: NCELL, cells: b.cells.length !== NCELL ? clean : undefined, lost: cc.lost.length ? cc.lost : undefined });
  }
  async al(req, ch, url) {                       // 2026-12-10 목표가 알림 — GET/POST ?ch=&dev= 그 기기 목표·설정, GET ?ch=&all=1(보내는 쪽 키) 30일 안에 연 기기 전부(수집기)
    const pre = "dal:" + ch + ":";
    if (url.searchParams.get("all")) {
      const out = {}, now = Date.now();
      for (const [k, v] of await this.ctx.storage.list({ prefix: pre })) {
        const dev = k.slice(pre.length), dc = await this.ctx.storage.get("dcfg:" + ch + ":" + dev);
        if (!dc || now - (dc.seen || 0) > 30 * 86400e3) continue;
        out[dev] = { ...v, kakao: false };       // 카톡은 중계가 /alhit 에서 목표마다(k) 판단 — 옛 수집기(목표마다 카톡 이전, 모든 목표를 보냄)가 교대 전에 보내지 않게 늘 false
      }
      return J({ ok: true, ch, devs: out });
    }
    const dev = url.searchParams.get("dev");
    if (!dev || !/^[a-z0-9]{6,24}$/.test(dev)) return J({ ok: false, why: "기기 번호 꼴 오류(영문 소문자·숫자 6~24자)" }, 400);
    const key = pre + dev, cur = (await this.ctx.storage.get(key)) || null;
    const ksOf = async () => { const q = await this.ctx.storage.get("akq:" + ch + ":" + dev), d = kst(Date.now()).day; return q ? { day: q.day, sent: q.day === d ? q.sent || 0 : 0, n: (q.items || []).length, lastSum: q.lastSum || "" } : { day: d, sent: 0, n: 0, lastSum: "" }; };
    if (req.method === "GET") return J({ ok: true, ch, dev, v: cur ? cur.v : 0, al: cur, ks: await ksOf() });
    if (req.method !== "POST") return J({ ok: false, why: "GET·POST 만" }, 405);
    let b = {}; try { b = JSON.parse(await req.text()); } catch { return J({ ok: false, why: "글 꼴 오류" }, 400); }
    const pinH = await this.ctx.storage.get("pin:" + ch), open = !!(await this.ctx.storage.get("open:" + ch));
    if (!open) { const g = await this.pinGate(ch, b, pinH); if (g.resp) return g.resp; }
    const t = cleanAl(b.t); if (!t) return J({ ok: false, why: "목표 꼴 오류(종목 100개·종목당 10개까지)" }, 400);
    for (const [c, arr] of Object.entries(t)) {     // 울림은 수집기가 적는다 — 화면이 모르는 새 울림을 덮지 않게 같은 목표(값·방향)는 늦은 쪽을 남김(화면이 '다시 켜기'를 눌렀으면 0)
      const old = (cur && cur.t && cur.t[c]) || [];
      for (const x of arr) { const o = old.find((y) => y.p === x.p && y.d === x.d); if (x.rearm) { x.hit = 0; x.hv = null; } else if (o && (o.hit || 0) > (x.hit || 0)) { x.hit = o.hit; x.hv = o.hv; } delete x.rearm; }
    }
    const rec = { v: (cur ? cur.v : 0) + 1, at: new Date().toISOString(), t, rearm: [0, 0.5, 1, 2].includes(Number(b.rearm)) ? Number(b.rearm) : (cur ? cur.rearm || 0 : 0),
      kakao: b.kakao === undefined ? (cur ? cur.kakao !== false : true) : b.kakao !== false, on: b.on === undefined ? (cur ? cur.on !== false : true) : b.on !== false,
      vs: cleanVs(b.vs) || (cur ? cur.vs || null : null),
      km: KM.includes(b.km) ? b.km : (cur && KM.includes(cur.km) ? cur.km : "now"), ki: KI.includes(Number(b.ki)) ? Number(b.ki) : (cur && KI.includes(cur.ki) ? cur.ki : 5),
      kc: KC.includes(Number(b.kc)) ? Number(b.kc) : (cur && KC.includes(cur.kc) ? cur.kc : 30) };
    await this.ctx.storage.put(key, rec);
    if (!rec.kakao || !rec.on) { const qk = "akq:" + ch + ":" + dev, q = await this.ctx.storage.get(qk); if (q && (q.items || []).length) { q.items = []; await this.ctx.storage.put(qk, q); } }   // 전체 스위치·알림을 끄면 기다리던 카톡도 버림
    const msg = JSON.stringify({ type: "_alcfg", dh: (await sha("dev:" + dev)).slice(0, 16), v: rec.v });     // 기기 번호는 알리지 않고 가린 값만(같은 기기 다른 창·수집기가 다시 읽게)
    for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} }
    return J({ ok: true, v: rec.v, al: rec, ks: await ksOf() });
  }
  async rtGate(ch, b) {                          // 2026-12-13 실시간 41칸 전용 비밀번호 — 통과면 {first}, 아니면 {resp}. 칸 구성 비밀번호와 따로
    const pin = String(b.rtpin || "");
    if (!/^[0-9A-Za-z]{4,16}$/.test(pin)) return { resp: J({ ok: false, need: "rtpin", why: "실시간 41칸 관리 비밀번호를 넣어 주세요" }, 400) };
    const fk = "rtpinfail:" + ch; let fail = (await this.ctx.storage.get(fk)) || { n: 0, t: 0 };
    if (Date.now() - fail.t > 3600e3) fail = { n: 0, t: Date.now() };
    if (fail.n >= 10) return { resp: J({ ok: false, need: "rtpin", why: "관리 비밀번호를 10번 틀려 1시간 동안 막힘" }, 429) };
    let salt = await this.ctx.storage.get("rtsalt:" + ch); if (!salt) { salt = crypto.randomUUID(); await this.ctx.storage.put("rtsalt:" + ch, salt); }
    const h = await sha(salt + "|rt|" + pin), cur = await this.ctx.storage.get("rtpin:" + ch);
    if (cur && h !== cur) { fail.n += 1; await this.ctx.storage.put(fk, fail); return { resp: J({ ok: false, need: "rtpin", why: "관리 비밀번호가 다름", left: 10 - fail.n }, 403) }; }
    if (fail.n) await this.ctx.storage.delete(fk);
    if (!cur) { await this.ctx.storage.put("rtpin:" + ch, h); return { first: true }; }
    return { first: false };
  }
  async xsCur(ch) {                              // 저장된 값 — 실시간 41칸이 아직 관리 목록이 아니면 지금 합친 위쪽 40칸 종목으로 시작(한 번)
    const key = "xs:" + ch; let cur = (await this.ctx.storage.get(key)) || { v: 0, at: null, xs: {}, rt: null };
    if (!cur.rt || !cur.rt.m) {
      const u = await this.union(ch), old = cur.rt || {};
      const list = [...(u.top || [])]; for (const t of old.on || []) if (String(t).startsWith("UN:") && !list.includes(String(t).slice(3))) list.push(String(t).slice(3));
      cur = { ...cur, v: (cur.v || 0) + 1, at: new Date().toISOString(), rt: { m: 1, list: list.slice(0, 60), off: (old.off || []).filter((x) => !String(x).startsWith("UN:")) }, from: "union-top " + new Date().toISOString() };
      await this.ctx.storage.put(key, cur);
    }
    return cur;
  }
  async xs(req, ch) {                            // 2026-12-13 종목별 세력 기준·실시간 41칸 — GET 누구나(수집기도). POST: 세력 기준(set)은 칸 구성과 같은 비밀번호, 41칸(rt)은 41칸 전용 비밀번호(rtpin)
    const key = "xs:" + ch, cur = await this.xsCur(ch);
    const rtSet = !!(await this.ctx.storage.get("rtpin:" + ch));
    if (req.method === "GET") return J({ ok: true, ch, v: cur.v, at: cur.at, xs: cur.xs || {}, rt: cur.rt, rtpin: rtSet });
    if (req.method !== "POST") return J({ ok: false, why: "GET·POST 만" }, 405);
    let b = {}; try { b = JSON.parse(await req.text()); } catch { return J({ ok: false, why: "글 꼴 오류" }, 400); }
    let first = false;
    if (b.rt !== undefined || b.rtcheck) { const g = await this.rtGate(ch, b); if (g.resp) return g.resp; first = g.first; }
    if (b.rtcheck && b.rt === undefined && b.set === undefined) return J({ ok: true, rtpin: true, first, v: cur.v });   // 비밀번호만 맞춰 봄(처음이면 정함)
    if (b.set !== undefined) {
      const pinH = await this.ctx.storage.get("pin:" + ch), open = !!(await this.ctx.storage.get("open:" + ch));
      if (!open) { const g = await this.pinGate(ch, b, pinH); if (g.resp) return g.resp; }
    }
    let xs = { ...(cur.xs || {}) }, rt = cur.rt;
    if (b.set !== undefined) {                   // 종목별로 덮어씀(다른 종목 설정은 그대로 — 두 창이 서로 다른 종목을 바꿔도 안 부딪침)
      const s = cleanXs(b.set); if (!s) return J({ ok: false, why: "세력 기준 꼴 오류(평균 거래대금 0.01~0.5% · 금액 10만~1조 원 · 주식 1주 이상 · 호가 1~10)" }, 400);
      for (const [c, o] of Object.entries(s)) { if (o === null) delete xs[c]; else xs[c] = o; }
      if (Object.keys(xs).length > 300) return J({ ok: false, why: "종목 300개까지" }, 400);
    }
    if (b.rt !== undefined) {
      if (b.v !== undefined && Number(b.v) !== cur.v) return J({ ok: false, why: "다른 창에서 먼저 바뀜", v: cur.v, at: cur.at, xs: cur.xs || {}, rt: cur.rt }, 409);
      const r = cleanRt(b.rt); if (!r) return J({ ok: false, why: "실시간 칸 꼴 오류" }, 400); rt = r;
    }
    const rec = { v: cur.v + 1, at: new Date().toISOString(), xs, rt, from: cur.from };
    await this.ctx.storage.put(key, rec);
    const msg = JSON.stringify({ type: "_xscfg", v: rec.v });  // 같은 채널 화면·수집기가 다시 읽게(값은 GET 으로)
    for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} }
    return J({ ok: true, v: rec.v, at: rec.at, xs, rt, rtpin: rtSet || first, first: first || undefined });
  }
  async alhit(req, ch) {                         // 수집기(보내는 쪽 키): {dev, code, p, d, hit(ms|0), v, r} — 이미 울린 목표면 fresh:false(겹친 작업이 두 번 보내지 않게)
    let b = {}; try { b = JSON.parse(await req.text()); } catch { return J({ ok: false, why: "글 꼴 오류" }, 400); }
    if (!b.dev || !/^[a-z0-9]{6,24}$/.test(String(b.dev)) || !/^[0-9A-Za-z_]{1,12}$/.test(String(b.code))) return J({ ok: false, why: "dev·code 꼴 오류" }, 400);
    const key = "dal:" + ch + ":" + b.dev, cur = await this.ctx.storage.get(key);
    const t = cur && cur.t && ((cur.t[b.code] || []).find((y) => y.p === Number(b.p) && y.d === b.d) || (cur.t[b.code] || []).find((y) => y.p === Number(b.p) && y.d === null && (b.d === "u" || b.d === "d")));
    if (!t) return J({ ok: false, why: "그 목표가 없음" }, 404);
    if (t.d === null) t.d = b.d;                 // 값이 오기 전에 넣은 목표 — 수집기가 처음 본 값으로 정한 방향
    const hit = Number(b.hit) || 0;
    if (hit > 0 && t.hit) return J({ ok: true, fresh: false, hit: t.hit });
    if (hit === 0 && !t.hit) return J({ ok: true, fresh: false, hit: 0 });
    t.hit = hit > 0 ? Math.round(hit) : 0; t.hv = hit > 0 && isFinite(Number(b.v)) ? Number(b.v) : null; cur.v += 1; await this.ctx.storage.put(key, cur);
    let kq = false;
    if (hit > 0 && t.k === true && cur.kakao !== false && cur.on !== false && b.m) {
      const K0 = kst(Date.now()), qk = "akq:" + ch + ":" + b.dev, q = (await this.ctx.storage.get(qk)) || { day: K0.day, sent: 0, items: [], lastSum: K0.min >= 15 * 60 + 40 ? K0.day : "" };   // 15:40 뒤 처음 생긴 줄이면 오늘 요약은 지난 것으로
      q.items = (q.items || []).concat([{ at: t.hit, code: b.code, p: t.p, d: t.d, m: String(b.m).slice(0, 190), s: String(b.s || b.m).slice(0, 120), c: String(b.c || b.s || b.m).slice(0, 70) }]).slice(-300);
      await this.ctx.storage.put(qk, q); kq = true;
    }
    const msg = JSON.stringify({ type: "_alert", dh: (await sha("dev:" + b.dev)).slice(0, 16), code: b.code, p: t.p, d: t.d, hit: t.hit, v: isFinite(Number(b.v)) ? Number(b.v) : null, r: isFinite(Number(b.r)) && b.r !== null ? Number(b.r) : null, av: cur.v });
    for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} }
    return J({ ok: true, fresh: true, hit: t.hit, kq });
  }
  async alout(req, ch) {                         // 수집기(보내는 쪽 키): 지금 보낼 카카오톡 글을 기기마다 꺼내 감(꺼낸 글은 지움 — 겹친 작업이 두 번 보내지 않게). {now} 은 시험용 시각
    let b = {}; try { b = JSON.parse((await req.text()) || "{}"); } catch {}
    const now = Number(b.now) > 0 ? Number(b.now) : Date.now(), K = kst(now), pre = "akq:" + ch + ":", out = [];
    for (const [qk, q0] of await this.ctx.storage.list({ prefix: pre })) {
      const dev = qk.slice(pre.length), rec = await this.ctx.storage.get("dal:" + ch + ":" + dev), q = q0 || {};
      if (!rec || rec.kakao === false || rec.on === false) { if ((q.items || []).length) { q.items = []; await this.ctx.storage.put(qk, q); } continue; }
      let ch_ = false;
      if (q.day !== K.day) { q.day = K.day; q.sent = 0; ch_ = true; }
      const live = (it) => ((rec.t || {})[it.code] || []).some((y) => y.p === it.p && y.d === it.d && y.k === true);   // 그새 카톡을 끄거나 지운 목표는 빼고
      const items = (q.items || []).filter(live); if (items.length !== (q.items || []).length) { q.items = items; ch_ = true; }
      const km = KM.includes(rec.km) ? rec.km : "now", ki = KI.includes(rec.ki) ? rec.ki : 5, kc = KC.includes(rec.kc) ? rec.kc : 30;
      let msgs = null;
      if (km === "day") {
        if (K.min >= 15 * 60 + 40 && q.lastSum !== K.day) {      // 하루 한 번 15:40 뒤 — 앞 요약 뒤에 울린 것 전부(밤 사이 것은 다음 날)
          q.lastSum = K.day; ch_ = true;
          if (items.length) { const a = kst(items[0].at), z = kst(items[items.length - 1].at);
            msgs = packBest(`[관심 100칸] 하루 요약 · 알림 ${items.length}개 (${rng(a, z, true)})`, items); }
        }
      } else if (items.length && (km === "now" || now - items[0].at >= ki * 60e3)) {
        if (km === "now") msgs = items.map((i) => i.m);
        else { const a = kst(items[0].at), z = kst(items[items.length - 1].at); msgs = packBest(`[관심 100칸] 알림 ${items.length}개 · ${rng(a, z, false)} (${ki}분 모음)`, items); }
      }
      if (msgs) {
        const left = Math.max(0, kc - (q.sent || 0)); let dropped = 0;
        if (msgs.length > left) { dropped = msgs.length - left; msgs = msgs.slice(0, left); }
        if (msgs.length && (q.sent || 0) + msgs.length >= kc) { const i = msgs.length - 1; msgs[i] = (msgs[i] + `\n(오늘 카톡 한도 ${kc}통 — 여기까지)`).slice(0, 200); }
        q.sent = (q.sent || 0) + msgs.length; q.items = []; q.lastOut = now; ch_ = true;
        if (msgs.length || dropped) out.push({ dh: (await sha("dev:" + dev)).slice(0, 16), msgs, dropped });
      } else if ((q.sent || 0) >= kc && items.length) { q.items = []; ch_ = true; out.push({ dh: (await sha("dev:" + dev)).slice(0, 16), msgs: [], dropped: items.length }); }   // 오늘 한도를 넘은 뒤 울린 것은 버림
      if (ch_) await this.ctx.storage.put(qk, q);
    }
    return J({ ok: true, ch, at: K.day + " " + K.hm, out, n: out.reduce((a, o) => a + o.msgs.length, 0) });
  }
  async union(ch) {                              // 모든 기기 목록 합치기 — 가장 최근에 연 기기부터. 위쪽 40칸(즉시 호가)은 그 순서로 40종목까지, 종목은 300개까지
    const pre = "dcfg:" + ch + ":"; const now = Date.now(); const devs = [];
    for (const [k, v] of await this.ctx.storage.list({ prefix: pre })) {
      if (!v || !Array.isArray(v.cells) || now - (v.seen || 0) > 30 * 86400e3) { await this.ctx.storage.delete(k); continue; }
      devs.push(v.cells.length === NCELL && !v.lost ? v : { ...v, cells: (growCfg(v) || v).cells });   // 아직 안 연 41칸 때 기기 — 100칸으로 맞춰 셈
    }
    const nDev = devs.length;
    const sh = await this.cfgShared(ch); const shAt = sh && sh.at ? Date.parse(sh.at) || 0 : 0;
    if (sh && Array.isArray(sh.cells) && (now - shAt <= 30 * 86400e3 || !nDev)) devs.push({ seen: shAt, cells: sh.cells });   // 같이 쓰는 구성(옛 화면이 저장하던 곳) — 마지막 저장 뒤 30일까지는 함께 모음, 기기가 하나도 없으면 늘 씀
    devs.sort((x, y) => (y.seen || 0) - (x.seen || 0));
    const src = devs.slice(0, 21).map((d) => d.cells);
    const top = [], stocks = [], sp = new Set(), seen = new Set(), ob = new Set(), vp = new Set();
    for (const cells of src) for (let i = 0; i < OLDN && top.length < OLDN; i++) {   // 위쪽 41칸 종목(실시간 41칸 처음 목록·조회 우선순위)
      const c = cells[i]; if (c && c.k === "s" && !seen.has(c.c)) { seen.add(c.c); top.push(c.c); } }
    stocks.push(...top);
    for (const cells of src) for (const c of cells) { if (!c) continue; if (c.k === "x") sp.add(c.c); else if (!seen.has(c.c)) { seen.add(c.c); stocks.push(c.c); } }
    for (const cells of src) for (const c of cells) { if (c && c.k === "s" && obShown(c) && ob.size < 60) ob.add(c.c); if (c && c.k === "s" && vpShown(c) && vp.size < 60) vp.add(c.c); }   // 2026-12-14 칸 내용에 호가 10단계가 보이는 종목 — 수집기가 이 종목만 10단계 표를 보냄
    const over = stocks.length > 300 ? stocks.splice(300) : [];
    return { ok: true, ch, devs: nDev, stocks, top, specials: [...sp], over, ob: [...ob], vp: [...vp], uv: (await this.ctx.storage.get("uv:" + ch)) || 0 };
  }
  async pushUnion(ch, lastCells) {               // 합친 목록을 같은 채널 화면·수집기에 바로 알림(종류 cfg 로 기억). cells = 방금 바꾼 칸(claude.ai 사본·옛 화면용)
    const u = await this.union(ch); const uv = (u.uv || 0) + 1; await this.ctx.storage.put("uv:" + ch, uv);
    const msg = JSON.stringify({ type: "cfg", v: uv, at: new Date().toISOString(), cells: lastCells, stocks: u.stocks, top: u.top, specials: u.specials, over: u.over, ob: u.ob, vp: u.vp, devs: u.devs });
    const by = await this.loadBy(ch); by.cfg = msg; await this.ctx.storage.put("by:" + ch, by);
    for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} }
  }
  async saveCfg(ch, clean) {                     // 같이 쓰는 칸 구성 저장 → 합친 목록 알림
    const cur = await this.cfgShared(ch);
    const nv = { v: (cur ? cur.v : 0) + 1, at: new Date().toISOString(), cells: clean };
    this.cfgs[ch] = nv; await this.ctx.storage.put("cfg:" + ch, nv);
    await this.pushUnion(ch, clean);
    return nv;
  }
  async fetchCh(req, url) {                      // 채널(?ch=) — 종류별 마지막 글을 기억, 승인·기기 구분 없음. 같은 방 안에서 꼬리표(c:채널)로만 나눈다
    const ch = url.searchParams.get("ch");
    if (url.pathname === "/cfg") return this.cfg(req, ch, url);
    if (url.pathname === "/al") return this.al(req, ch, url);
    if (url.pathname === "/xs") return this.xs(req, ch);
    if (url.pathname === "/alhit") return this.alhit(req, ch);
    if (url.pathname === "/alout") return this.alout(req, ch);
    if (url.pathname === "/cfgreset") {          // 보내는 쪽 키로만: 비밀번호 지우기 + (글에 cells 가 있으면) 칸 구성 저장 — 수집기가 처음 기본 칸을 넣을 때 씀(비밀번호는 사용자가 정하게 둠)
      let b = {}; try { b = JSON.parse((await req.text()) || "{}"); } catch {}
      let nv = null;
      if (b.cells !== undefined) { const cc = cleanCells(b.cells); if (!cc) return J({ ok: false, why: "칸 꼴 오류" }, 400); nv = await this.saveCfg(ch, cc.cells); }
      if (b.open === true) await this.ctx.storage.put("open:" + ch, true);
      else if (b.open === false) await this.ctx.storage.delete("open:" + ch);
      if (!b.keep_pin || b.open === true) { await this.ctx.storage.delete("pin:" + ch); await this.ctx.storage.delete("pinfail:" + ch); }
      if (b.rtpin_reset === true) { await this.ctx.storage.delete("rtpin:" + ch); await this.ctx.storage.delete("rtpinfail:" + ch); }   // 2026-12-13 실시간 41칸 비밀번호 지우기(다음에 처음 맞춰 보는 글이 정함)
      return J({ ok: true, ch, pin: !!(await this.ctx.storage.get("pin:" + ch)), open: !!(await this.ctx.storage.get("open:" + ch)), rtpin: !!(await this.ctx.storage.get("rtpin:" + ch)), v: nv ? nv.v : undefined });
    }
    const by = await this.loadBy(ch);
    if (url.pathname === "/last") return new Response("{" + Object.keys(by).map((k) => JSON.stringify(k) + ":" + by[k]).join(",") + "}", { headers: { ...CORS, "content-type": "application/json; charset=utf-8" } });
    if (req.headers.get("Upgrade") !== "websocket") return new Response("websocket only", { status: 426, headers: CORS });
    const pair = new WebSocketPair();
    if (url.pathname === "/pub") { this.ctx.acceptWebSocket(pair[1], ["chpub", "c:" + ch]); return new Response(null, { status: 101, webSocket: pair[0] }); }
    if (this.ctx.getWebSockets().length >= 300) return new Response("busy", { status: 503 });
    this.ctx.acceptWebSocket(pair[1], ["chsub", "s:" + ch]);
    for (const k of Object.keys(by)) { try { pair[1].send(by[k]); } catch {} }
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
  async fetch(req) {
    const url = new URL(req.url);
    if (url.searchParams.get("ch")) return this.fetchCh(req, url);
    await this.load();
    if (url.pathname === "/last") return new Response((this.open ? this.last : this.pub) || "null", { headers: { ...CORS, "content-type": "application/json; charset=utf-8" } });
    if (url.pathname === "/approve") {
      const code = String((await req.json().catch(() => ({}))).code || "").trim(); const p = this.pend[code];
      if (!p || Date.now() - p.ts > 30 * 60e3) return J({ ok: false, why: "그 코드로 기다리는 기기가 없음(30분 지남·오타)" }, 404);
      if (!this.ok.includes(p.h)) this.ok = [...this.ok, p.h].slice(-20);
      delete this.pend[code]; await this.ctx.storage.put("ok", this.ok); await this.ctx.storage.put("pend", this.pend);
      for (const s of this.ctx.getWebSockets("h:" + p.h.slice(0, 16))) { try { s.close(4001, "approved"); } catch {} }   // 다시 붙으면 시세까지 받는다
      return J({ ok: true, devices: this.ok.length });
    }
    if (url.pathname === "/revoke") { this.ok = []; this.pend = {}; await this.ctx.storage.put("ok", []); await this.ctx.storage.put("pend", {});
      for (const s of this.ctx.getWebSockets("vip")) { try { s.close(4002, "revoked"); } catch {} } return J({ ok: true, devices: 0 }); }
    if (req.headers.get("Upgrade") !== "websocket") return new Response("websocket only", { status: 426, headers: CORS });
    if (url.pathname === "/pub") { const pair = new WebSocketPair(); this.ctx.acceptWebSocket(pair[1], ["pub"]); return new Response(null, { status: 101, webSocket: pair[0] }); }
    if (this.ctx.getWebSockets().length >= 300) return new Response("busy", { status: 503 });
    const d = url.searchParams.get("d") || ""; let role = this.open ? "vip" : "sub", h = "", code = null;
    if (!this.open && /^[A-Za-z0-9]{16,64}$/.test(d)) {
      h = await sha(d);
      if (this.ok.includes(h)) role = "vip";
      else { code = String(parseInt(h.slice(0, 8), 16) % 1000000).padStart(6, "0");
        const now = Date.now(); for (const k of Object.keys(this.pend)) if (now - this.pend[k].ts > 30 * 60e3) delete this.pend[k];
        if (Object.keys(this.pend).length < 50 || this.pend[code]) { this.pend[code] = { h, ts: now }; await this.ctx.storage.put("pend", this.pend); } else code = null; }
    }
    const pair = new WebSocketPair();
    this.ctx.acceptWebSocket(pair[1], h ? [role, "h:" + h.slice(0, 16)] : [role]);
    const first = role === "vip" ? this.last : this.pub; if (first) pair[1].send(first);
    pair[1].send(JSON.stringify({ type: "role", vip: role === "vip", code }));
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
  async webSocketMessage(ws, msg) {
    const tags = this.ctx.getTags(ws);
    if (tags.includes("chpub")) {
      if (typeof msg !== "string" || msg.length > 200000) return;
      const ch = (tags.find((x) => x.startsWith("c:")) || "").slice(2); if (!ch) return;
      let t = ""; try { t = String(JSON.parse(msg).type || ""); } catch { return; }
      if (!/^[a-z0-9_]{1,16}$/.test(t)) return;
      if (t[0] === "_") { for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} } return; }   // 2026-12-09: '_' 종류는 돌려주기만(기억·저장 안 함)
      const by = await this.loadBy(ch);
      if (!(t in by) && Object.keys(by).length >= 8) return;
      by[t] = msg;
      for (const s of this.ctx.getWebSockets("s:" + ch)) { try { s.send(msg); } catch {} }
      const key = ch + "/" + t;                  // 종류마다 20초에 한 번만 저장(1초마다 오는 글을 매번 쓰지 않게)
      if (Date.now() - (this.bySaved[key] || 0) > 20000) { this.bySaved[key] = Date.now(); await this.ctx.storage.put("by:" + ch, by); }
      return;
    }
    if (tags.includes("chsub")) return;
    if (!this.ctx.getTags(ws).includes("pub") || typeof msg !== "string" || msg.length > 60000) return;
    const pub = strip(msg); if (!pub) return;
    this.last = msg; this.pub = pub;
    for (const s of this.ctx.getWebSockets("vip")) { try { s.send(msg); } catch {} }
    for (const s of this.ctx.getWebSockets("sub")) { try { s.send(pub); } catch {} }
    if (Date.now() - this.saved > 10000) { this.saved = Date.now(); await this.ctx.storage.put("last", msg); }   // 새로 온 사람·재시작 때 보여 줄 마지막 값
  }
  async webSocketClose(ws, code) { try { ws.close(code === 1005 || code === 1006 ? 1000 : code, "bye"); } catch {} }
  async webSocketError(ws) { try { ws.close(1011, "error"); } catch {} }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") return new Response(null, { headers: PRE });
    const alAll = url.pathname === "/al" && !!url.searchParams.get("all");     // 2026-12-10 목표가 전부 읽기는 보내는 쪽(수집기)만
    if (["/pub", "/approve", "/revoke", "/cfgreset", "/alhit", "/alout"].includes(url.pathname) || alAll) {
      const a = req.headers.get("Authorization") || "";
      if (!env.RT_KEY || a !== "Bearer " + env.RT_KEY) return new Response("forbidden", { status: 403, headers: CORS });
      if (url.pathname !== "/pub" && !alAll && req.method !== "POST") return new Response("POST only", { status: 405 });
    } else if (url.pathname !== "/sub" && url.pathname !== "/last" && url.pathname !== "/cfg" && url.pathname !== "/al" && url.pathname !== "/xs") {
      return J({ what: "kospi reach realtime relay", paths: ["/sub (websocket)", "/last", "/cfg?ch="] });
    }
    const ch = url.searchParams.get("ch");
    if (ch !== null && !/^[a-z0-9-]{1,24}$/.test(ch)) return new Response("bad channel", { status: 400, headers: CORS });
    if (["/cfg", "/cfgreset", "/al", "/alhit", "/alout", "/xs"].includes(url.pathname) && !ch) return J({ ok: false, why: "?ch= 필요" }, 400);
    // 채널도 같은 방("hub")을 쓴다 — 방을 따로 두면 깨어 있는 시간이 방마다 따로 쌓여 Cloudflare 무료 한도(하루 13,000 GB·초)를 넘길 수 있다(2026-12-03).
    return env.HUB.get(env.HUB.idFromName("hub")).fetch(req);
  },
};
