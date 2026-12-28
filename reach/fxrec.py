# -*- coding: utf-8 -*-
"""주식선물 호가·체결 원자료 기록 — 실전 키 접속에 얹음(2026-12-16 사용자 "모의키는 더이상 추가 할수 않나? 실전키로 진행해야 맞는 것 아닌가?").

한국투자 문서는 주식선물 실시간(H0ZFASP0 호가 10단계 · H0ZFCNT0 체결)을 실전 전용으로 적는다. 모의 접속은 지원 안 하는 TR 도 등록은 받고 글을 안 보내는 일이
있었다(12/14·12/15 시간외 H0STOAA0·H0STOUP0 0줄). 그래서 주식선물은 낮에 실전 키 접속을 쥐고 있는 장중 도달 확률 수집기(reach/rt.py)에 얹어 받는다
— 같은 키로 접속을 하나 더 열 수 없기 때문(두 번째 접속은 'ALREADY IN USE appkey').

  · 받는 것: 관심 100칸 ★ 관리 목록(중계 /xs) 종목 가운데 주식선물이 있는 것의 근월물(다달이 둘째 목요일 만기), 많아야 MAX_STK 종목. 08:59~15:46.
    NXT 프리마켓 묶음(30칸, ~08:50)을 푼 뒤에만 등록한다(한도 41칸).
  · 적는 것: --fx 폴더/fx/fx_날짜_r작업_시.csv — 줄 = 받은ms(KST 하루 안),TR,원문 필드(^). watch/rt.py FutRec 과 같은 꼴이고 작업 이름 앞 r 은 실전 접속.
    연구(xray/flowfut.py)는 같은 코드에 r 파일이 있으면 그것만 쓴다(모의 접속 기록과 섞지 않음). 작업 끝에 워크플로가 릴리스 futrec-YYYY-MM 에 올림.
  · 지킬 것: reach/rt.py 의 지수·선물 계산은 H0ZF 글을 보지 않는다(parse 가 모르는 TR 은 버림 — 미니 선물은 같은 TR(H0IFCNT0)이라 여기 얹지 않음).
    이 모듈의 오류는 기록만 끄고 중계는 그대로 둔다. 등록 뒤 20초 안에 연결이 두 번 끊기면 그날은 끈다(NXT 묶음과 같은 안전장치).
  · 한국투자 조회(REST) 호출 0 — 접속에 등록만 더함(종목당 2칸). 주문 없음. 키를 읽지 않는다(등록 글은 reach/rt.py 의 sub 가 만듦).
  · 2026-12-28 사용자 "주식선물 종목도 추가"(고른 것: 주식선물 있는 모든 종목 · 값은 실전 토큰): 관심 100칸 칸에 넣은 주식선물(중계 합친 목록의 'F' + 기초 종목,
    1분마다 다시 읽음 — 읽기만)도 이 접속에 등록한다. ★ 종목 선물(원래 받던 것)이 먼저, 칸 선물은 남는 칸으로만(MAX_STK 18종목 = 36칸 + 지수·선물 2칸 = 38 ≤ 41 − 3).
    칸이 바뀌면 5초에 한 번까지만 등록을 더하거나 푼다. 칸 선물의 원문은 파일에 적는 것과 별도로 중계 watchzf 채널(_zr, 0.5초마다 묶음 — 중계가 기억하지 않는
    돌려주기 글)로 넘겨 관심 100칸 수집기(watch/rt.py)가 칸 값·입출강도를 낸다. 15초마다 살아 있음(_zh: 등록한 선물·원하는 선물·남는 칸). 넘겨주기 오류는 기록·중계에 영향 없음.
"""
import asyncio, collections, io, json, os, time, zipfile, urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
now = lambda: datetime.now(KST)
TRS = ('H0ZFASP0', 'H0ZFCNT0')
ON, OFF = 8 * 60 + 59, 15 * 60 + 46          # 주식선물 연속 매매를 받는 때(분) — watch/rt.py ZF 칸과 같음
MAX_STK = 18                                  # 종목 수 한도(종목당 2칸 → 36칸 + 지수·선물 2칸 = 38 = 41 − 늘 비우는 3칸) — 2026-12-28 15 → 18(칸에 넣은 주식선물)
# 2026-12-16 사용자 "항상 키의 한도가 넘지 않도록 기준을 확실히하고, 기존에 수집중이던 자료가 절대 멈추지 않도록" — 실전 접속 기준:
#   · 한도 LIMIT 41칸에서 SPARE 3칸은 늘 비움. 원래 받던 것(지수·선물 2칸, 프리마켓 NXT 30칸)이 먼저고 주식선물은 남는 칸으로만(모자라면 뒤 종목부터 뺌).
#   · NXT 묶음을 받는 동안에는 주식선물을 등록하지 않음. 한국투자가 한도 넘음(MAX SUBSCRIBE OVER)을 한 번이라도 답하면 그날은 주식선물을 끔.
#   · 주식선물을 받는 중에 연결이 끊기거나 지수·선물 시세가 멎으면: 첫 번은 주식선물 없이 10분 돌린 뒤 다시, 두 번째는 그날 끔(원래 수집이 먼저).
LIMIT, SPARE, RETRY_S = 41, 3, 600
RELAY = os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/')
RKEY = os.environ.get('RT_RELAY_KEY', '')     # 2026-12-28 칸 선물 원문 넘겨주기(중계 보내는 쪽 키 — reach/rt.py 와 같은 환경변수, 찍지 않음)
FWD_CH = 'watchzf'                            # 넘겨주는 중계 채널(관심 100칸 수집기만 받음)
CELL_EVERY = 60                               # 칸에 넣은 주식선물을 다시 읽는 간격(초)
MASTER = 'https://new.real.download.dws.co.kr/common/master/fo_stk_code_mts.mst.zip'
# 못 읽을 때 쓰는 표(2026-12-16 마스터 확인 — watch/rt.py STKF_PROD · ★ 목록과 같음)
PROD = {'005930': '11', '000660': '50', '009150': '23', '036930': 'HR', '347850': '2V', '042700': '0Z'}
STARS = ['005930', '000660', '009150', '036930', '347850', '042700']


def second_thursday(y, m):
    d = date(y, m, 1); d += timedelta(days=(3 - d.weekday()) % 7); return d + timedelta(days=7)


def month_front(d, prod):
    """다달이 만기(둘째 목요일) 선물의 최근월물 코드 — watch/rt.py month_front 와 같은 규칙"""
    y, m = d.year, d.month
    if d > second_thursday(y, m):
        m += 1
        if m > 12: m = 1; y += 1
    return f"A{prod}{y % 10}{m:02d}"


def load_prod(timeout=20):
    """주식선물 상품 코드표(기초 종목 → 상품 번호) — 공개 마스터. 못 읽으면 저장된 표"""
    try:
        b = urllib.request.urlopen(urllib.request.Request(MASTER, headers={'User-Agent': 'reach-rt'}), timeout=timeout).read()
        z = zipfile.ZipFile(io.BytesIO(b)); got = {}
        for nm in z.namelist():
            for ln in z.read(nm).decode('cp949', 'replace').splitlines():
                f = ln.split('|')
                if len(f) < 9: continue
                # 2026-12-25 기초 종목 코드는 여덟 번째 칸(전에는 열 칸짜리로 보고 아홉 번째 = 종목 이름을 읽어 늘 0종목 → 저장된 표로만 돌았음). 칸이 하나 밀려도 읽게 뒤 세 칸에서 찾음
                code, nmx, u = f[1].strip(), f[3], next((x.strip() for x in f[6:9] if len(x.strip()) == 6 and x.strip().isalnum() and x.strip()[0].isdigit()), '')
                if len(code) == 6 and code[0] == 'A' and ' F 2' in nmx and u: got.setdefault(u, code[1:3])
        if len(got) > 50: return {**PROD, **got}, f'마스터 {len(got)}종목'
        return dict(PROD), f'마스터 줄이 적음({len(got)}) — 저장된 표'
    except Exception as e:
        return dict(PROD), f'마스터 못 읽음({type(e).__name__}) — 저장된 표'


def load_stars(timeout=12):
    """관심 100칸 ★ 관리 목록(중계 /xs — 읽기만) — 못 읽으면 저장된 목록"""
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(RELAY + '/xs?ch=' + os.environ.get('WATCH_CH', 'watch'), headers={'User-Agent': 'reach-rt'}), timeout=timeout).read().decode())
        rt_ = j.get('rt') if isinstance(j.get('rt'), dict) else {}
        L = [str(x) for x in (rt_.get('list') or []) if len(str(x)) == 6][:60]
        if rt_.get('m') and L: return L, f'관리 목록 {len(L)}종목'
        return list(STARS), '관리 목록 없음 — 저장된 목록'
    except Exception as e:
        return list(STARS), f'관리 목록 못 읽음({type(e).__name__}) — 저장된 목록'


def load_cells(timeout=12):
    """2026-12-28 관심 100칸 칸에 넣은 주식선물 — 중계 합친 목록(/cfg?ch=watch&union=1, 읽기만)의 specials 가운데 'F' + 기초 종목 코드. 못 읽으면 None"""
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(RELAY + '/cfg?ch=' + os.environ.get('WATCH_CH', 'watch') + '&union=1', headers={'User-Agent': 'reach-rt'}), timeout=timeout).read().decode())
        out = []
        for c in j.get('specials') or []:
            if isinstance(c, str) and len(c) == 7 and c[0] == 'F' and c[1:].isalnum() and c[1].isdigit() and c[1:] == c[1:].upper() and c[1:] not in out: out.append(c[1:])
        return out
    except Exception:
        return None


def plan(d=None, prod=None, stars=None):
    """그날 받을 [(선물 코드, 기초 종목)] — ★ 목록 차례대로, 주식선물이 있는 것만, MAX_STK 까지"""
    d = d or now().date(); out = []; seen = set()
    for u in stars or []:
        pr = (prod or {}).get(u)
        if not pr or u in seen: continue
        seen.add(u); out.append((month_front(d, pr), u))
        if len(out) >= MAX_STK: break
    return out


class Fx:
    """reach/rt.py 가 쓰는 한 덩어리 — make() 로 만들고, 연결마다 connected(), 돌 때마다 tick(), H0ZF 글마다 on(), 끊기면 dropped(), 끝에 close()"""
    def __init__(self, out, codes, note='', prod=None):
        self.dir = os.path.join(out, 'fx'); os.makedirs(self.dir, exist_ok=True)
        self.codes = list(codes); self.job = 'r' + str(int(time.time())); self.note = note
        # 2026-12-28 칸에 넣은 주식선물: 상품표 · 칸 기초 종목 · 지금 등록한 선물 · 넘겨줄 선물 · 넘겨줄 줄 · 넘겨주기 일꾼
        self.prod = dict(prod or {}); self.cells = []; self.subd = []; self.fwd = set(); self.buf = collections.deque(maxlen=40000)
        self.t_cells = 0.0; self.cell_task = None; self.t_change = 0.0; self.fwd_task = None; self.closed = False; self.n_fwd = 0; self.room = None
        self.on_ = False; self.t_sub = 0.0; self.fail = 0; self.dead = False; self.hold = 0.0; self.n_on = 0
        self.f = None; self.key = None; self.n = {}; self.err = 0; self.files = 0; self.t_flush = time.time(); self.shown = 0

    # ── 등록 ──
    def window(self, n=None):
        n = n or now(); m = n.hour * 60 + n.minute
        return ON <= m < OFF

    def connected(self):
        self.on_ = False; self.subd = []                    # 새 연결에는 등록이 없음

    def set_cells(self, L):
        if L != self.cells: print('칸에 넣은 주식선물', len(L), '종목', L[:20], now().strftime('%H:%M:%S'), flush=True)
        self.cells = list(L)

    def want(self, used=2):
        """등록할 [(선물 코드, 기초 종목)] — ★ 종목 선물(원래 받던 것) 먼저, 칸에 넣은 주식선물은 남는 칸으로만(MAX_STK · 한도 41에서 SPARE 칸은 늘 비움)"""
        d = now().date(); out = []; seen = set(); cf = set()
        for fc, u in self.codes:
            if fc not in seen: seen.add(fc); out.append((fc, u))
        for u in self.cells:
            pr = self.prod.get(u)
            if not pr: continue
            fc = month_front(d, pr); cf.add(fc)
            if fc not in seen: seen.add(fc); out.append((fc, u))
        self.fwd = cf; self.room = max(0, (LIMIT - SPARE - used) // 2)
        return out[:max(0, min(len(out), MAX_STK, self.room))], out

    async def tick(self, ws, key, sub, busy, sleep, used=2):
        """등록·풀기·칸 다시 읽기만 함. busy = NXT 묶음을 아직 받는 중 · used = 이 접속에 이미 등록된 칸 수(원래 받던 것)"""
        if self.dead: return
        t = time.time()
        if self.cell_task is None and t - self.t_cells >= CELL_EVERY:      # 칸에 넣은 주식선물(1분마다 — 뒤에서 읽어 연결을 붙잡지 않음)
            self.t_cells = t; self.cell_task = asyncio.ensure_future(asyncio.to_thread(load_cells))
        if self.cell_task is not None and self.cell_task.done():
            try: L = self.cell_task.result()
            except Exception: L = None
            self.cell_task = None
            if L is not None: self.set_cells(L)
        if RKEY and self.fwd_task is None and not self.closed: self.fwd_task = asyncio.ensure_future(self.fwd_loop())
        w = self.window()
        if not w or busy:
            if self.subd: await self.off(ws, key, sub, sleep, '시간 끝' if not w else '다른 등록이 먼저')
            return
        if t < self.hold: return
        take, _ = self.want(used); tk = [fc for fc, _u in take]
        if tk == self.subd: return
        if self.subd and t - self.t_change < 5: return                     # 칸이 바뀌어도 5초에 한 번까지만 고침
        rm = [fc for fc in self.subd if fc not in tk]; add = [fc for fc in tk if fc not in self.subd]
        self.subd = [fc for fc in self.subd if fc not in rm]; self.t_change = t
        for fc in rm:
            for tr in TRS: await ws.send(sub(key, tr, fc, on=False)); await sleep(0.05)
        for fc in add:
            for tr in TRS: await ws.send(sub(key, tr, fc)); await sleep(0.1)
            self.subd.append(fc)
        self.subd = [fc for fc in tk if fc in self.subd]; self.on_ = bool(self.subd); self.n_on = len(self.subd)
        if add: self.t_sub = t
        print('주식선물 등록', ('더함 ' + ','.join(add) + ' ') if add else '', ('풂 ' + ','.join(rm) + ' ') if rm else '', '· 지금', len(self.subd), '종목 ·', len(self.subd) * 2, '칸 · 이 접속 합계',
              used + len(self.subd) * 2, '/', LIMIT, '· 칸 선물', len(self.fwd), now().strftime('%H:%M:%S'), flush=True)

    async def off(self, ws, key, sub, sleep, why=''):
        rm = list(self.subd); self.on_ = False; self.subd = []
        for c in rm:
            for tr in TRS: await ws.send(sub(key, tr, c, on=False)); await sleep(0.05)
        print('주식선물 원자료 등록 풂', why, len(rm), '종목', now().strftime('%H:%M:%S'), '· 받은 줄', self.n, '· 넘겨준 줄', self.n_fwd, flush=True)

    async def fwd_loop(self):
        """2026-12-28 칸 선물 원문을 중계 watchzf 로 — 0.5초마다 쌓인 줄을 묶어(글 하나 15만 자 안) 보냄, 15초마다 살아 있음. 어떤 오류든 이 일꾼만 쉬었다 다시"""
        import websockets
        url = RELAY.replace('https://', 'wss://') + '/pub?ch=' + FWD_CH; ws = None; seq = 0; t_hb = 0.0; back = 2
        while not self.closed:
            try:
                if not self.fwd and not self.buf and time.time() - t_hb < 300: await asyncio.sleep(1); continue       # 칸 선물이 없으면 5분에 한 번 살아 있음만
                if ws is None:
                    ws = await websockets.connect(url, additional_headers={'Authorization': 'Bearer ' + RKEY}, open_timeout=10, ping_interval=None, max_size=None)
                    back = 2; print('주식선물 넘겨주기 — 중계', FWD_CH, '연결', now().strftime('%H:%M:%S'), flush=True)
                if self.buf:
                    out = []; size = 0
                    while self.buf and size < 150000 and len(out) < 3000:
                        x = self.buf.popleft(); out.append(x); size += len(x[2]) + 30
                    seq += 1
                    await ws.send(json.dumps({'type': '_zr', 'job': self.job, 'seq': seq, 'ts': int(time.time() * 1000), 'r': out}, ensure_ascii=False, separators=(',', ':')))
                    self.n_fwd += len(out)
                    if self.buf: continue
                if time.time() - t_hb >= 15:
                    t_hb = time.time()
                    why = '끔' if self.dead else '쉼(연결 끊김 뒤 10분)' if time.time() < self.hold else '' if self.window() else '시간 밖'
                    await ws.send(json.dumps({'type': '_zh', 'job': self.job, 'live': list(self.subd), 'want': sorted(self.fwd), 'k': len(self.subd), 'room': self.room, 'why': why},
                                             ensure_ascii=False, separators=(',', ':')))
                await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                break
            except Exception as e:
                print('주식선물 넘겨주기 오류(기록·지금판 중계는 그대로)', type(e).__name__, str(e)[:60], flush=True)
                try:
                    if ws is not None: await ws.close()
                except Exception: pass
                ws = None; await asyncio.sleep(back); back = min(back * 2, 60)
        try:
            if ws is not None: await ws.close()
        except Exception: pass

    def over(self):
        """한국투자가 등록 한도 넘음을 답함 — 그날은 주식선물을 끔(풀기는 reach/rt.py 가 off 로)"""
        if not self.dead: self.dead = True; print('등록 한도 넘음 응답 — 오늘은 주식선물 원자료를 받지 않음(원래 수집이 먼저)', flush=True)

    def dropped(self, stall=False):
        """연결이 끊김 — 주식선물을 받는 중이었으면 센다. 첫 번은 10분 쉬고 다시, 두 번째는 그날 끔(지수·선물 중계를 지키기 위해)"""
        if self.on_ and not self.dead:
            self.fail += 1
            if self.fail >= 2:
                self.dead = True; print('주식선물을 받는 중 연결이 두 번 끊김 — 오늘은 주식선물 원자료를 받지 않음(지수·선물 중계는 그대로)', flush=True)
            else:
                self.hold = time.time() + RETRY_S; print('주식선물을 받는 중 연결이 끊김 — 10분 동안 주식선물 없이 돌린 뒤 다시 등록', flush=True)
        self.on_ = False; self.subd = []

    # ── 기록 ──
    def _file(self):
        n = now(); key = f'fx_{n:%Y-%m-%d}_{self.job}_{n:%H}'
        if key != self.key:
            if self.f:
                try: self.f.close()
                except Exception: pass
            self.f = None; self.key = key
            try: self.f = open(os.path.join(self.dir, key + '.csv'), 'a', encoding='utf-8'); self.files += 1
            except Exception: self.err += 1
        return self.f

    def on(self, msg):
        """'0|H0ZFASP0|001|칸^칸…' 한 글 — 건수만큼 줄로 적음(2026-12-28 칸 선물이면 넘겨줄 줄에도)"""
        try:
            _, tr, cnt, body = msg.split('|', 3)
            ms = int((time.time() + 9 * 3600) % 86400 * 1000)
            k = max(1, int(cnt or 1))
            if k == 1: recs = [body]
            else:
                r = body.split('^'); w = len(r) // k; recs = ['^'.join(r[i * w:(i + 1) * w]) for i in range(k)]
            if self.fwd:
                for rec in recs:
                    if rec.split('^', 1)[0] in self.fwd: self.buf.append([ms, tr, rec])
            f = self._file()
            if f is None: return
            for rec in recs: f.write(f'{ms},{tr},{rec}\n')
            self.n[tr] = self.n.get(tr, 0) + k
            if self.shown < 2 and tr.endswith('CNT0'): self.shown += 1; print('주식선물 체결 한 줄(칸 수', body.count('^') + 1, ')', body[:80], flush=True)
            if time.time() - self.t_flush > 2: self.t_flush = time.time(); f.flush()
        except Exception as e:
            self.err += 1
            if self.err in (1, 100): print('주식선물 원자료 쓰기 오류', self.err, type(e).__name__, str(e)[:60], flush=True)

    def close(self):
        self.closed = True
        if self.fwd_task is not None:
            try: self.fwd_task.cancel()
            except Exception: pass
        if self.f:
            try: self.f.close()
            except Exception: pass
            self.f = None
        print('주식선물 원자료 기록 끝', self.n, '· 파일', self.files, '· 쓰기 오류', self.err, '· 넘겨준 줄', self.n_fwd, '· 끔' if self.dead else '', flush=True)


def make(out):
    """--fx 폴더가 있으면 그날 계획을 세워 Fx 를 돌려줌 — 무엇이든 실패하면 None(기록만 안 함)"""
    if not out: return None
    try:
        prod, n1 = load_prod(); stars, n2 = load_stars()
        codes = plan(now().date(), prod, stars)
        fx = Fx(out, codes, f'{n1} · {n2}', prod)
        print('주식선물 원자료 기록 준비(실전 접속) —', fx.note, '·', len(codes), '종목', [c for c, _ in codes], flush=True)
        return fx
    except Exception as e:
        print('주식선물 원자료 기록을 못 켬 — 중계는 그대로', type(e).__name__, str(e)[:80], flush=True); return None
