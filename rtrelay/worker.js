// 장중 도달 확률 실시간 중계 (2026-12-02 사용자 요청 "반영 시간을 최소로" · "실시간 시세 표시, 오류 감시").
// 수집기(reach/rt.py, GitHub Actions)가 /pub 웹소켓으로 '지금판' 확률표(+시세 px)를 보내면, 웹판(/sub 웹소켓)으로 바로 돌려 준다.
// · 누구나: 확률표만(px 를 떼고 보냄) — 공개 웹판이라 실시간 시세를 아무에게나 다시 내보내지 않는다.
// · 등록된 기기: 시세(px)까지. 기기는 웹판이 만든 임의 값(d)으로 구분하고, 화면에 뜬 6자리 코드를 /approve(보내는 쪽 키 필요)로 승인한다.
// 보내는 쪽 키(RT_KEY)는 Worker 비밀. 기기 값은 해시만 저장한다.
// 2026-12-03 채널 추가: 주소에 ?ch=이름(예 money — 돈의 흐름 실시간)을 붙이면 채널끼리만 주고받는다(기존 주소는 그대로 — 장중 도달 확률·통합 결론과 섞이지 않음).
//   채널은 받은 글을 종류(type)별로 마지막 것을 하나씩 기억해 새로 붙은 화면에 모두 보내고(/last?ch= 은 {종류: 글} 묶음), 글 하나는 200KB 까지. 시세를 떼지 않고 그대로 돌려 준다(공개 통계라서).
const CORS = { "access-control-allow-origin": "*", "cache-control": "no-store" };
const J = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { ...CORS, "content-type": "application/json; charset=utf-8" } });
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
  async fetchCh(req, url) {                      // 채널(?ch=) — 종류별 마지막 글을 기억, 승인·기기 구분 없음. 같은 방 안에서 꼬리표(c:채널)로만 나눈다
    const ch = url.searchParams.get("ch"); const by = await this.loadBy(ch);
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
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (["/pub", "/approve", "/revoke"].includes(url.pathname)) {
      const a = req.headers.get("Authorization") || "";
      if (!env.RT_KEY || a !== "Bearer " + env.RT_KEY) return new Response("forbidden", { status: 403 });
      if (url.pathname !== "/pub" && req.method !== "POST") return new Response("POST only", { status: 405 });
    } else if (url.pathname !== "/sub" && url.pathname !== "/last") {
      return J({ what: "kospi reach realtime relay", paths: ["/sub (websocket)", "/last"] });
    }
    const ch = url.searchParams.get("ch");
    if (ch !== null && !/^[a-z0-9-]{1,24}$/.test(ch)) return new Response("bad channel", { status: 400, headers: CORS });
    // 채널도 같은 방("hub")을 쓴다 — 방을 따로 두면 깨어 있는 시간이 방마다 따로 쌓여 Cloudflare 무료 한도(하루 13,000 GB·초)를 넘길 수 있다(2026-12-03).
    return env.HUB.get(env.HUB.idFromName("hub")).fetch(req);
  },
};
