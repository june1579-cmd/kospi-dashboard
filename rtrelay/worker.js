// 장중 도달 확률 실시간 중계 (2026-12-02 사용자 요청 "반영 시간을 최소로").
// 수집기(reach/rt.py, GitHub Actions)가 /pub 웹소켓으로 '지금판' 확률표를 보내면, 웹판(/sub 웹소켓)으로 바로 돌려 준다.
// 보내는 쪽만 키(RT_KEY, Worker 비밀)가 필요하다. 받는 쪽은 누구나(확률표·하루 고저 등락률만 지나가고 실시간 시세 값은 보내지 않는다).
const CORS = { "access-control-allow-origin": "*", "cache-control": "no-store" };

export class Hub {
  constructor(ctx, env) {
    this.ctx = ctx; this.last = null; this.saved = 0;
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }
  async latest() { return this.last ?? (this.last = (await this.ctx.storage.get("last")) || null); }
  async fetch(req) {
    const url = new URL(req.url);
    if (url.pathname === "/last") return new Response((await this.latest()) || "null", { headers: { ...CORS, "content-type": "application/json; charset=utf-8" } });
    if (req.headers.get("Upgrade") !== "websocket") return new Response("websocket only", { status: 426, headers: CORS });
    const role = url.pathname === "/pub" ? "pub" : "sub";
    if (role === "sub" && this.ctx.getWebSockets("sub").length >= 300) return new Response("busy", { status: 503 });
    const pair = new WebSocketPair();
    this.ctx.acceptWebSocket(pair[1], [role]);
    if (role === "sub") { const l = await this.latest(); if (l) pair[1].send(l); }
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
  async webSocketMessage(ws, msg) {
    if (!this.ctx.getTags(ws).includes("pub") || typeof msg !== "string" || msg.length > 60000) return;
    this.last = msg;
    for (const s of this.ctx.getWebSockets("sub")) { try { s.send(msg); } catch {} }
    if (Date.now() - this.saved > 10000) { this.saved = Date.now(); await this.ctx.storage.put("last", msg); }   // 새로 온 사람·재시작 때 보여 줄 마지막 값
  }
  async webSocketClose(ws, code) { try { ws.close(code === 1005 || code === 1006 ? 1000 : code, "bye"); } catch {} }
  async webSocketError(ws) { try { ws.close(1011, "error"); } catch {} }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (url.pathname === "/pub") {
      const a = req.headers.get("Authorization") || "";
      if (!env.RT_KEY || a !== "Bearer " + env.RT_KEY) return new Response("forbidden", { status: 403 });
    } else if (url.pathname !== "/sub" && url.pathname !== "/last") {
      return new Response(JSON.stringify({ what: "kospi reach realtime relay", paths: ["/sub (websocket)", "/last"] }), { headers: { ...CORS, "content-type": "application/json" } });
    }
    return env.HUB.get(env.HUB.idFromName("hub")).fetch(req);
  },
};
