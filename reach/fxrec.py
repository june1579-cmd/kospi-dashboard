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
"""
import io, json, os, time, zipfile, urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
now = lambda: datetime.now(KST)
TRS = ('H0ZFASP0', 'H0ZFCNT0')
ON, OFF = 8 * 60 + 59, 15 * 60 + 46          # 주식선물 연속 매매를 받는 때(분) — watch/rt.py ZF 칸과 같음
MAX_STK = 15                                  # 종목 수 한도(종목당 2칸 → 30칸 + 지수·선물 2칸 = 32 ≤ 41)
RELAY = os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/')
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
                if len(f) < 10: continue
                code, nmx, u = f[1].strip(), f[3], f[8].strip()
                if len(code) == 6 and code[0] == 'A' and ' F 2' in nmx and len(u) == 6 and u.isdigit(): got.setdefault(u, code[1:3])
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
    def __init__(self, out, codes, note=''):
        self.dir = os.path.join(out, 'fx'); os.makedirs(self.dir, exist_ok=True)
        self.codes = list(codes); self.job = 'r' + str(int(time.time())); self.note = note
        self.on_ = False; self.t_sub = 0.0; self.fail = 0; self.dead = False
        self.f = None; self.key = None; self.n = {}; self.err = 0; self.files = 0; self.t_flush = time.time(); self.shown = 0

    # ── 등록 ──
    def window(self, n=None):
        n = n or now(); m = n.hour * 60 + n.minute
        return ON <= m < OFF

    def connected(self):
        self.on_ = False                                    # 새 연결에는 등록이 없음

    async def tick(self, ws, key, sub, busy, sleep):
        """등록할 때·풀 때만 일함. busy = NXT 묶음을 아직 받는 중(41칸 한도)"""
        if self.dead or not self.codes: return
        w = self.window()
        if w and not self.on_ and not busy:
            self.on_ = True; self.t_sub = time.time()
            for c, _u in self.codes:
                for tr in TRS: await ws.send(sub(key, tr, c)); await sleep(0.1)
            print('주식선물 원자료 등록', len(self.codes), '종목 ·', len(self.codes) * 2, '칸', now().strftime('%H:%M:%S'), flush=True)
        elif not w and self.on_:
            self.on_ = False
            for c, _u in self.codes:
                for tr in TRS: await ws.send(sub(key, tr, c, on=False)); await sleep(0.05)
            print('주식선물 원자료 등록 풂', now().strftime('%H:%M:%S'), '· 받은 줄', self.n, flush=True)

    def dropped(self):
        """연결이 끊김 — 등록 직후(20초 안)면 센다. 두 번이면 그날은 끔(지수·선물 중계를 지키기 위해)"""
        if self.on_ and time.time() - self.t_sub < 20:
            self.fail += 1
            if self.fail >= 2 and not self.dead:
                self.dead = True; print('주식선물 등록 직후 연결이 두 번 끊김 — 오늘은 주식선물 원자료를 받지 않음(지수·선물 중계는 그대로)', flush=True)
        self.on_ = False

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
        """'0|H0ZFASP0|001|칸^칸…' 한 글 — 건수만큼 줄로 적음"""
        try:
            _, tr, cnt, body = msg.split('|', 3)
            f = self._file()
            if f is None: return
            ms = int((time.time() + 9 * 3600) % 86400 * 1000)
            k = max(1, int(cnt or 1))
            if k == 1: f.write(f'{ms},{tr},{body}\n')
            else:
                r = body.split('^'); w = len(r) // k
                for i in range(k): f.write(f'{ms},{tr},' + '^'.join(r[i * w:(i + 1) * w]) + '\n')
            self.n[tr] = self.n.get(tr, 0) + k
            if self.shown < 2 and tr.endswith('CNT0'): self.shown += 1; print('주식선물 체결 한 줄(칸 수', body.count('^') + 1, ')', body[:80], flush=True)
            if time.time() - self.t_flush > 2: self.t_flush = time.time(); f.flush()
        except Exception as e:
            self.err += 1
            if self.err in (1, 100): print('주식선물 원자료 쓰기 오류', self.err, type(e).__name__, str(e)[:60], flush=True)

    def close(self):
        if self.f:
            try: self.f.close()
            except Exception: pass
            self.f = None
        print('주식선물 원자료 기록 끝', self.n, '· 파일', self.files, '· 쓰기 오류', self.err, '· 끔' if self.dead else '', flush=True)


def make(out):
    """--fx 폴더가 있으면 그날 계획을 세워 Fx 를 돌려줌 — 무엇이든 실패하면 None(기록만 안 함)"""
    if not out: return None
    try:
        prod, n1 = load_prod(); stars, n2 = load_stars()
        codes = plan(now().date(), prod, stars)
        fx = Fx(out, codes, f'{n1} · {n2}')
        print('주식선물 원자료 기록 준비(실전 접속) —', fx.note, '·', len(codes), '종목', [c for c, _ in codes], flush=True)
        return fx
    except Exception as e:
        print('주식선물 원자료 기록을 못 켬 — 중계는 그대로', type(e).__name__, str(e)[:80], flush=True); return None
