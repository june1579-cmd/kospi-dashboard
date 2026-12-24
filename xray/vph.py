#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""관심 100칸 — 매물대·세력 체결 날짜별 기록(2026-12-16 사용자 "데이터가 있는 기간부터 세력 매집 내용 기간 확장해서 그래프에서 선택할수 있도록 추가,
3일간 세력 평균 매수가 매도가 최다 거래" → 고른 것: 날짜 직접 고르기(하루만 또는 고른 날 합쳐서) · 오늘 가격 선 + 기간 누적 선·막대 · 자세히 창 전체).

결과: docs/watch/data/vph/<종목>.json  {code, days: {날짜: {p 값(높은 순), v 거래량, b 매수 체결, s 매도 체결, fb 세력 매수 주문 체결, fs 세력 매도 주문 체결,
                                                        ac 그날 누적 거래량, fr 세기 시작(HHMM), src, at}}}
      docs/watch/data/vph/index.json    {asof, days: [날짜…], codes: {종목: [날짜…]}}
src: live   = 수집 작업이 그날 실시간으로 쌓아 화면에 보인 값 그대로(중계가 기억한 vpa·vp 글) — 매일 장 마감 뒤 자동(예약)
     replay = 그날 ★ 종목 통합 호가·체결 원문(GitHub 릴리스 rtrec-YYYY-MM 의 un_날짜_작업_시.csv.gz)을 수집 작업과 같은 계산(watch/rt.py XRBoard·vp_add)으로 다시 돌림
     krx    = 통합 원문이 없는 날(2026-12-11)만: X-Ray 검증 기록(xray-data 가지 rec/날짜 — 검증 종목의 KRX 호가·체결)으로 다시 돌림(넥스트레이드 체결은 없음)
  · 다시 돌릴 때 세력 기준은 '지금' 설정(중계 /xs)과 지금 한 달 평균 거래대금(중계 q 글 xf.adv)을 씀 — 그날 값이 따로 남아 있지 않아서. 추정으로 채우지 않고 src 로 구분해 둠.
  · live 값이 있는 날은 다시 돌린 값으로 덮지 않음(--force 일 때만). 한국투자 호출 없음(키 한도·다른 수집에 영향 없음).
  · mix = 그날 화면 값(live)에 세력 체결이 비거나 반도 안 될 때(수집 작업 장부가 장중에 지워졌던 날 — 2026-12-16 엑스게이트·아이씨티케이) 다시 돌린 값과 값마다 큰 쪽으로 합침.
  · 평균 거래대금: 중계 q 글 xf.adv → 없으면 st.xb.advv(2026-12-16~) → 없으면 --adv '{"종목": 원}'(작업 기록의 '평균 거래대금' 줄 값).

  · fx = 그날 입출·세력·체결강도 추이(2026-12-18 사용자 "장마감뒤 그래프 표기 오류" — 자정이 지나 그날이 '지난 날'이 되면 자세히 창의 추이 그래프가 사라졌음)
    {t0 분, s 눈금(분), fl 입출강도 %, f 세력강도 %, tr 체결강도 %, -1 = 없음} — 중계의 수집 작업 추이(sx 글, 20시간 치)에서 그날 분만. 예약 때마다 분마다 합침(새 값 우선),
    최근 FX_KEEP 날만 남김. 다시 돌린 날(replay)에는 없음(원문으로 다시 만들지 않음 — 추정으로 채우지 않음).
  · pk = 그날 최다 거래(거래량이 가장 많은 체결가)가 된 때(2026-12-22 사용자 "최다거래 위치가 표기된 시간 표시, 과거 현재 일 최다거래 % 기록표 추가")
    {p 최다 거래 값, t 그 값이 최다 거래가 된 체결의 거래소 시각 HHMMSS(그 뒤로 그날 끝까지 최다), n 그날 바뀐 횟수, src}
    — live 는 수집 작업 표(vpa·vp)의 pk, 그 밖은 xray/fxfill.py 가 그날 통합 원문 체결을 같은 계산(rt.vp_add)으로 다시 쌓아 넣음(put_pk).
    화면은 p 가 그날 표의 최다 거래 값과 같을 때만 시각을 보임(다르면 '확인 불가').
  · a20 = 그 날 앞 20거래일 하루 평균 거래량 {v 주, n 20, from·to YYYYMMDD}(2026-12-23 사용자 "매수 매도 최다거래 % 추가 표시 전 20거래일 일 평균 거래량 계산")
    — 수집 작업 전체 표(vpa)의 dv(기간별 시세 날마다 거래량 — 통합이면 KRX+넥스트레이드)로 셈. 저장 때 그날 것, 그리고 a20 이 없는 지난 날도 dv 가 덮는 만큼 채움.
  · px = 그날 가격 선(2026-12-16 사용자 "다른 날짜를 선택하면 날짜 별로 그래프를 그려") — 판의 오늘 선과 같은 꼴 {x0, x1, t0, s, b 전날 종가, v 2분 눈금 등락(만분율) 차이}.
    live 는 중계의 오늘 선(sa 글) 그대로, 다시 돌린 날은 체결 원문의 분별 마지막 체결가 + 원문 첫 체결 줄의 (체결가 − 전일 대비)로 전날 종가.

  python xray/vph.py                                   지금 중계가 기억한 오늘 표를 저장(live)
  python xray/vph.py --days 2026-12-14,2026-12-15 --un <un 파일 폴더> [--xd <xray-data 사본>]   그날을 다시 돌림
  python xray/vph.py --days … --un … --codes 356680,456010 [--adv '{"356680": 121300000000}']        그 종목만 다시 돌려 저장
  python xray/vph.py --selftest
"""
import argparse, glob, gzip, json, os, sys, time, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'watch', 'data', 'vph')
RELAY = (os.environ.get('RT_RELAY_URL') or 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/')
CH = os.environ.get('WATCH_CH') or 'watch'
KEEP = 60                       # 종목마다 남길 날 수
FX_KEEP = 20                    # 2026-12-18 입출·세력·체결강도 추이(fx)를 남길 최근 날 수(파일 크기 — 하루 약 6KB)
KST = timezone(timedelta(hours=9))
ARR = ('p', 'v', 'b', 's', 'fb', 'fs')


def log(*a): print(*a, flush=True)


def get(path):
    return json.loads(urllib.request.urlopen(urllib.request.Request(RELAY + path, headers={'User-Agent': 'watch-vph'}), timeout=25).read().decode())


def ok_item(it):
    try:
        n = len(it['p'])
        return n > 0 and all(len(it[k]) == n for k in ARR) and all(it['p'][i] > it['p'][i + 1] for i in range(n - 1))
    except (TypeError, KeyError): return False


def fsum(it): return sum(it.get('fb') or []) + sum(it.get('fs') or [])


def merge_max(a, b):
    """같은 날 live 값 둘 — 값마다 큰 쪽(쌓이기만 하는 수라 큰 쪽이 나중 값)"""
    rows = {}
    for it in (a, b):
        for i, p in enumerate(it['p']):
            r = rows.setdefault(p, [0, 0, 0, 0, 0])
            for k, name in enumerate(ARR[1:]): r[k] = max(r[k], it[name][i])
    ps = sorted(rows, reverse=True); out = dict(b); out['p'] = ps
    for k, name in enumerate(ARR[1:]): out[name] = [rows[p][k] for p in ps]
    out['ac'] = max(a.get('ac') or 0, b.get('ac') or 0) or None
    fr = [x for x in (a.get('fr'), b.get('fr')) if x]; out['fr'] = min(fr) if fr else None
    return out


def fx_day(it, day):
    """수집 작업 추이(sx 한 종목: t0·s·fl·f·tr, -1 = 없음) 가운데 그날(한국 시각 0~24시) 분만 → fx. 값이 두 개도 안 되면 None"""
    try:
        t0, st = int(it['t0']), max(1, int(it['s'])); A = [it.get(k) or [] for k in ('fl', 'f', 'tr')]
        d0 = int(datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=KST).timestamp() // 60)
        val = lambda a, j: int(a[j]) if j < len(a) and a[j] is not None and a[j] >= 0 else -1
        idx = [j for j in range(len(A[0])) if d0 <= t0 + j * st < d0 + 1440 and max(val(a, j) for a in A) >= 0]
        if len(idx) < 2: return None
        a_, b_ = idx[0], idx[-1] + 1
        out = dict({'t0': t0 + a_ * st, 's': st}, **{k: [val(a, j) for j in range(a_, b_)] for k, a in zip(('fl', 'f', 'tr'), A)})
        if it.get('d'): out['d'] = it['d']                    # 2026-12-24 막대 정의(2 = 입출 30초 · 세력 최우선 · 체결 10초의 1분 평균)
        return out
    except (KeyError, TypeError, ValueError): return None


def fx_map(fx):
    """fx → {분: [fl, f, tr]} (-1 = 없음)"""
    out = {}
    try:
        for j in range(len(fx['fl'])):
            v = [(fx.get(k) or [])[j] if j < len(fx.get(k) or []) else -1 for k in ('fl', 'f', 'tr')]
            if max(v) >= 0: out[int(fx['t0']) + j * int(fx['s'])] = v
    except (KeyError, TypeError, ValueError): pass
    return out


def fx_merge(old, new):
    """분마다 합침 — 새 값(≥0)이 있으면 새 값, 없으면 앞 값. 눈금은 둘 중 촘촘한 쪽"""
    a, b = fx_map(old), fx_map(new)
    if not b: return old
    da, db = (old or {}).get('d') or 1, (new or {}).get('d') or 1
    if a and da != db: return old if da > db else new          # 2026-12-24 정의가 다른 두 기록은 섞지 않음 — 새 정의 쪽만
    for m, v in b.items():
        if m in a: a[m] = [v[k] if v[k] >= 0 else a[m][k] for k in range(3)]
        else: a[m] = v
    st = min(int(x['s']) for x in (old, new) if x and x.get('s'))
    ms = sorted(a); t0 = ms[0]; n = (ms[-1] - t0) // st + 1; arr = [[-1] * n for _ in range(3)]
    for m in ms:
        j = (m - t0) // st
        if (m - t0) % st == 0 or arr[0][j] < 0: arr[0][j], arr[1][j], arr[2][j] = a[m]
    out = {'t0': t0, 's': st, 'fl': arr[0], 'f': arr[1], 'tr': arr[2]}
    if db > 1: out['d'] = db
    return out


class Store:
    def __init__(self, out=OUT):
        self.out = out; self.files = {}; self.changed = set()
        # 2026-12-16 종목별 평균 거래대금(세력 기준 '평균 거래대금의 %' 종목에 필요) — 저녁 8시 뒤 새 수집 작업에는 없어서 장중 저장 때 적어 두고 밤 다시 계산에 씀
        try: self.adv = {c: list(v) for c, v in (json.load(open(os.path.join(out, 'index.json'), encoding='utf-8')).get('adv') or {}).items() if isinstance(v, (list, tuple)) and len(v) == 2}
        except Exception: self.adv = {}

    def note_adv(self, c, v, day):
        try: v = float(v)
        except (TypeError, ValueError): return
        if v > 0 and day and (c not in self.adv or str(day) >= str(self.adv[c][1])): self.adv[c] = [round(v), str(day)]

    def code(self, c):
        if c not in self.files:
            try: j = json.load(open(os.path.join(self.out, f'{c}.json'), encoding='utf-8'))
            except Exception: j = None
            self.files[c] = j if isinstance(j, dict) and isinstance(j.get('days'), dict) else {'code': c, 'days': {}}
        return self.files[c]

    def put(self, c, day, it, src, force=False):
        if not ok_item(it): return 'bad'
        f = self.code(c); old = f['days'].get(day); new = {k: it[k] for k in ARR}
        new.update(ac=it.get('ac'), fr=it.get('fr'), src=src, at=datetime.now(KST).strftime('%Y-%m-%d %H:%M'))
        if it.get('th'): new['th'] = it['th']
        pkn = dict(it['pk'], src=it['pk'].get('src') or src) if isinstance(it.get('pk'), dict) and it['pk'].get('p') is not None else None   # 2026-12-22 최다 거래가 된 때
        a20 = dv_avg(it.get('dv'), day)                                                                                # 2026-12-23 전 20거래일 하루 평균 거래량
        # 2026-12-17 가격 선 고르기 — 원문 체결로 만든 선(px.src='trade')이 수집 작업 화면 선(sa: 체결 전에도 시세 조회 값으로 점을 찍어
        #   장 전 구간이 전날 종가로 채워짐)보다 우선. 둘 다 같은 종류면 새 것.
        pin = it.get('px') if isinstance(it.get('px'), dict) and it['px'].get('v') and it['px'].get('b') else None
        pold = old.get('px') if old else None
        px = pin if pin and (not pold or pin.get('src') == 'trade' or pold.get('src') != 'trade') else pold
        if px: new['px'] = px
        if old and not force:
            at = datetime.now(KST).strftime('%Y-%m-%d %H:%M'); osrc = old.get('src')
            if osrc in ('live', 'mix') and src not in ('live', 'mix'):           # 실시간으로 쌓은 값이 있으면 다시 돌린 값으로 덮지 않음 —
                if fsum(new) > 0 and fsum(old) < 0.5 * fsum(new):                #   다만 그날 세력 체결이 비었거나 반도 안 되면(장부가 지워졌던 날) 값마다 큰 쪽으로 합침
                    new = merge_max(old, new); new.update(src='mix', at=at, th=old.get('th') or it.get('th'))
                    if px: new['px'] = px
                else:
                    if px and old.get('px') != px: old['px'] = px; self.changed.add(c); return 'px'      # 가격 선만 보탬·바꿈
                    return 'keep'
            elif src not in ('live', 'mix') and fsum(old) > 0 and fsum(new) < 0.5 * fsum(old):   # 다시 돌린 값끼리 — 이번에 세력 체결이 비었거나 반도 안 되면(평균 거래대금을 몰라 기준을 못 세운 때) 앞서 값을 지킴(2026-12-16 엑스게이트·아이씨티케이 값이 지워졌던 일)
                if px and old.get('px') != px: old['px'] = px; self.changed.add(c); return 'px'
                return 'keep'
            elif osrc in ('live', 'mix') or (src == 'live' and fsum(old) > 0 and fsum(new) < 0.5 * fsum(old)):   # live 끼리, 또는 다시 돌린 값 위에 세력이 빈 live
                keep = 'mix' if (osrc == 'mix' or (osrc not in ('live', 'mix') and src == 'live')) else 'live'
                new = merge_max(old, new); new.update(src=keep, at=at, th=it.get('th') or old.get('th'))
                if px: new['px'] = px
                k_ = pick_pk(new, pkn, old.get('pk'))
                if k_: new['pk'] = k_
                if a20 or old.get('a20'): new['a20'] = a20 or old['a20']
                if all(old.get(k) == new.get(k) for k in ARR) and old.get('src') == keep and old.get('px') == new.get('px') and old.get('pk') == new.get('pk') and old.get('a20') == new.get('a20'): return 'same'
        if old and old.get('fx') and not new.get('fx'): new['fx'] = old['fx']          # 2026-12-18 추이는 따로 합침(put_fx) — 칸을 새로 써도 남김
        if not new.get('pk'):                                                           # 2026-12-22 최다 거래가 된 때 — 칸을 새로 써도 남김
            k_ = pick_pk(new, pkn, (old or {}).get('pk'))
            if k_: new['pk'] = k_
        if not new.get('a20') and (a20 or (old or {}).get('a20')): new['a20'] = a20 or old['a20']   # 2026-12-23
        f['days'][day] = new; self.changed.add(c); return 'put'

    def put_fx(self, c, day, fx):
        """그날 칸(이미 있는 날만)에 추이 합치기"""
        if not fx: return 'none'
        d = self.code(c)['days'].get(day)
        if not d: return 'noday'
        m = fx_merge(d.get('fx'), fx) if d.get('fx') else fx
        if m == d.get('fx'): return 'same'
        d['fx'] = m; self.changed.add(c); return 'fx'

    def put_a20(self, c, dv):
        """2026-12-23 a20 이 없는 날 모두(dv 가 그 날 앞 20거래일을 덮을 때만) — 바뀐 날 수"""
        n = 0
        for day, d in (self.code(c)['days'] or {}).items():
            if d.get('a20') or not d.get('p'): continue
            a = dv_avg(dv, day)
            if a: d['a20'] = a; n += 1
        if n: self.changed.add(c)
        return n

    def put_pk(self, c, day, pk):
        """2026-12-22 그날 칸(이미 있는 날만)에 최다 거래가 된 때(원문으로 다시 계산한 값) — 수집 작업이 적은 값(live)이 그날 표의 최다 거래 값과 같고
        시각을 알면 그대로 둠(실시간 값이 먼저), 아니면 다시 계산한 값으로"""
        if not isinstance(pk, dict) or pk.get('p') is None: return 'none'
        d = self.code(c)['days'].get(day)
        if not d: return 'noday'
        poc = row_poc(d); cur = d.get('pk')
        if isinstance(cur, dict) and cur.get('src') in ('live', 'mix') and cur.get('t') and cur.get('p') == poc: return 'keep'
        pk = dict(pk); tv = pk.pop('tv', None); ret = 'pk'
        try: rv = sum(d.get('v') or [])
        except TypeError: rv = 0
        if tv is not None and rv > 0:                # 원문이 빠진 날(토막 파일이 없는 등) — 그날 표와 거래량이 3% 넘게 다르면 시각을 믿을 수 없어 모름(확인 불가)
            pk['q'] = round(tv / rv, 3)
            if not 0.97 <= tv / rv <= 1.03: pk['t'] = None; ret = 'pk?'
        if cur == pk: return 'same'
        d['pk'] = pk; self.changed.add(c); return ret

    def save(self):
        os.makedirs(self.out, exist_ok=True); idx = {}
        for p in glob.glob(os.path.join(self.out, '*.json')):
            c = os.path.basename(p)[:-5]
            if c != 'index': self.code(c)
        for c, f in self.files.items():
            for d in sorted(f['days'])[:-KEEP]: f['days'].pop(d, None); self.changed.add(c)
            for d in sorted(f['days'])[:-FX_KEEP]:
                if 'fx' in f['days'][d]: f['days'][d].pop('fx', None); self.changed.add(c)
            if not f['days']: continue
            idx[c] = sorted(f['days'])
            if c in self.changed:
                json.dump(f, open(os.path.join(self.out, f'{c}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        days = sorted({d for v in idx.values() for d in v})
        new = {'days': days, 'codes': dict(sorted(idx.items())), 'adv': dict(sorted(self.adv.items()))}
        try: old = json.load(open(os.path.join(self.out, 'index.json'), encoding='utf-8'))
        except Exception: old = {}
        if self.changed or {k: old.get(k) for k in ('days', 'codes', 'adv')} != {k: new.get(k) for k in ('days', 'codes', 'adv')}:
            new['asof'] = datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S')
            json.dump(new, open(os.path.join(self.out, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        return len(self.changed), days


def dv_avg(dv, day, n=20):
    """그 날(YYYY-MM-DD) 앞 n 거래일 하루 평균 거래량 {v, n, from, to}(watch/rt.py dv_avg 와 같음) — 날이 모자라면 None"""
    try:
        ds = str(day).replace('-', ''); xs = [(dd, v) for dd, v in zip(dv['d'], dv['v']) if dd < ds and v and v > 0][-n:]
        if len(xs) < n: return None
        return {'v': round(sum(v for _, v in xs) / n), 'n': n, 'from': xs[0][0], 'to': xs[-1][0]}
    except (TypeError, KeyError, ValueError): return None


def pick_pk(rows, *cands):
    """2026-12-22 최다 거래가 된 때 고르기 — 앞에 준 것부터, 그날 표의 최다 거래 값과 맞고 시각을 아는 것 → 없으면 처음 것"""
    ks = [k for k in cands if isinstance(k, dict) and k.get('p') is not None]
    if not ks: return None
    poc = row_poc(rows); good = [k for k in ks if k.get('t') and k.get('p') == poc]
    return (good or ks)[0]


def row_poc(it):
    """그날 표의 최다 거래 값(거래량이 가장 많은 값, 같으면 높은 값 — 화면과 같은 고르기)"""
    try:
        best = None
        for i, p_ in enumerate(it['p']):
            if best is None or it['v'][i] > it['v'][best]: best = i
        return it['p'][best] if best is not None else None
    except (TypeError, KeyError, IndexError): return None


def snapshot(store):
    """중계가 기억한 오늘 표(vpa 전부 + vp 고른 종목) → live"""
    j = get(f'/last?ch={CH}'); n = defaultdict(int); q = j.get('q') or {}; pa = q.get('pa') or {}
    sx = j.get('sx') if isinstance(j.get('sx'), dict) else {}; sxi = sx.get('items') or {}; nfx = defaultdict(int); na20 = 0
    if sx and time.time() * 1000 - (sx.get('ts') or 0) > 26 * 3600e3: sxi = {}
    for c, v in ((((q.get('st') or {}).get('xb') or {}).get('advv')) or {}).items(): store.note_adv(c, v, q.get('date'))
    for c, v in (q.get('xf') or {}).items():
        if isinstance(v, dict) and v.get('adv'): store.note_adv(c, v['adv'], q.get('date'))
    for key in ('vpa', 'vp'):
        m = j.get(key)
        if not isinstance(m, dict) or not m.get('date'): continue
        if time.time() * 1000 - (m.get('ts') or 0) > 26 * 3600e3: log(key, '글이 26시간보다 오래됨 — 건너뜀', m.get('date')); continue
        for c, it in (m.get('items') or {}).items():
            it = dict(it)
            if q.get('date') == m['date'] and isinstance(pa.get(c), dict) and pa[c].get('th'): it['th'] = pa[c]['th']
            sa = j.get('sa') or {}; sx_ = (sa.get('items') or {}).get(c)
            if sa.get('date') == m['date'] and isinstance(sx_, dict) and sx_.get('v') and sx_.get('b'): it['px'] = {k: sx_.get(k) for k in ('x0', 'x1', 't0', 's', 'b', 'v')}
            n[store.put(c, m['date'], it, 'live')] += 1
            if isinstance(sxi.get(c), dict): nfx[store.put_fx(c, m['date'], fx_day(sxi[c], m['date']))] += 1
            if it.get('dv'): na20 += store.put_a20(c, it['dv'])      # 2026-12-23 지난 날 a20 채우기
        log(key, m.get('date'), m.get('at'), '종목', len(m.get('items') or {}))
    log('저장(live)', dict(n), '· 추이(fx)', dict(nfx), '· 지난 날 20거래일 평균 채움', na20); return n


# ───────────────────────── 다시 돌리기 ─────────────────────────
class Any(set):
    def __contains__(self, x): return True


def job_groups(paths, job_of):
    g = defaultdict(list)
    for p in sorted(paths): g[job_of(os.path.basename(p))].append(p)
    out = []
    for job, ps in g.items():
        first = None
        for p in ps:
            try:
                with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                    for line in f:
                        a = line.split(',', 2)
                        if len(a) > 2 and a[1].isdigit(): first = int(a[1]); break
            except (EOFError, OSError): pass
            if first is not None: break
        if first is not None: out.append((first, job, ps))
    return sorted(out)


def lines(groups):
    """작업(토막)이 겹치는 몇 분은 뒤 작업이 시작한 때부터 뒤 작업 것만 — 같은 체결을 두 번 세지 않게"""
    for i, (first, job, ps) in enumerate(groups):
        cut = groups[i + 1][0] if i + 1 < len(groups) else None
        for p in ps:
            try:
                with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                    for line in f:
                        a = line.split(',', 2)
                        if len(a) < 3 or not a[1].isdigit(): continue
                        ms = int(a[1])
                        if cut is not None and ms >= cut: break
                        yield ms, line.rstrip('\n')
            except (EOFError, OSError) as e: log('  파일 끝이 잘림(읽은 데까지)', os.path.basename(p), type(e).__name__)


def enc_px(mins, base, m0, step=2):
    """{하루 안의 분: 마지막 체결가} → 판의 오늘 선과 같은 꼴(watch/rt.py enc_series). m0 = 그날 00:00(KST)의 분(1970년부터)"""
    ms = sorted(m for m in mins if 480 <= m <= 1200)
    if not ms or not base: return None
    t0 = ms[0] - (ms[0] - 480) % step; vals = []; last = None; i = 0
    for m in range(t0, ms[-1] + 1, step):
        while i < len(ms) and ms[i] <= m + step - 1: last = mins[ms[i]]; i += 1
        if last is None: continue
        vals.append(int(round((last / base - 1) * 10000)))
    if not vals: return None
    return {'x0': m0 + 480, 'x1': m0 + 1200, 't0': m0 + t0, 's': step, 'b': base, 'v': [vals[0]] + [vals[k] - vals[k - 1] for k in range(1, len(vals))], 'src': 'trade'}   # 첫 체결 분부터


def replay_day(rt, groups, xs, adv, day=None):
    """그날 원문 줄 → 수집 작업과 같은 계산. 돌려줌: {종목: 표}"""
    pxm = defaultdict(dict); base = {}
    clk = [0.0]
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot()
    if not XB.ok: raise RuntimeError(XB.why)
    rt.XB = XB; rt.XS['xs'] = xs or {}; XB.want = Any(); XB.adv = {c: {'adv': a} for c, a in (adv or {}).items() if a}
    rt.VP.update(day=rt.now().strftime('%Y-%m-%d'), t={}, ac={}, fr={}, dirty={}, pk={}, chk=time.time() + 9e9)      # 날짜 확인(오늘이 바뀌면 비움)은 끔
    book = {}; n = defaultdict(int)
    for ms, line in lines(groups):
        k = line[:2]
        if k == 'T,':
            f = line.split(',')
            if len(f) < 8: continue
            r = [''] * 47; r[0], r[1], r[2], r[12], r[13], r[21] = f[2], f[3], f[4], f[5], f[6], f[7]
            clk[0] = ms / 1000.0; XB.on('H0UNCNT0', r); rt.vp_add(r); n['T'] += 1
            try:
                p_ = float(f[4])
                if p_ > 0: pxm[f[2]][ms // 60000] = p_
            except ValueError: pass
        elif k == 'R,':                                   # 받은 원문 그대로(종목·종류마다 처음 두 줄) — 체결 줄에서 전날 종가 = 체결가 − 전일 대비
            a = line.split(',', 3)
            if len(a) > 3 and a[2] in ('H0UNCNT0', 'H0STCNT0'):
                r = a[3].split('^')
                try:
                    if r[0] not in base and float(r[2]) > 0: base[r[0]] = float(r[2]) - float(r[4])
                except (ValueError, IndexError): pass
        elif k in ('F,', 'A,'):
            f = line.split(',', 8)
            if len(f) < 8: continue
            c = f[2]
            if k == 'F,': lv = book[c] = {}
            else:
                lv = book.get(c)
                if lv is None: continue
            for tok in (f[8].split(';') if len(f) > 8 and f[8] else []):
                try: kk, p, q = tok.split(':')
                except ValueError: continue
                lv[kk] = (p, q)
            r = [''] * 60; r[0], r[1], r[2], r[53], r[43], r[44] = c, f[3], f[4], f[5], f[6], f[7]
            for i in range(10):
                a = lv.get(f'a{i + 1}') or ('0', '0'); b = lv.get(f'b{i + 1}') or ('0', '0')
                r[3 + i], r[23 + i], r[13 + i], r[33 + i] = a[0], a[1], b[0], b[1]
            clk[0] = ms / 1000.0; XB.on('H0UNASP0', r); n[k[0]] += 1
    clk[0] += 10
    out = {}
    for c, t in rt.VP['t'].items():
        if not t: continue
        S_ = XB.st.get(c)
        if S_ is not None:
            try: XB.drain(c, force=True)
            except Exception as e: log('  마무리 실패', c, type(e).__name__)
        pb = (S_.pb if S_ is not None and S_.pb else None) or {}
        ps = sorted(t, reverse=True); g = lambda p_, i: round((pb.get(float(p_)) or (0.0, 0.0))[i])
        pth = None
        if S_ is not None:
            pth = S_.pth if getattr(S_, 'pth', None) is not None else S_.th
            if pth in (None, float('inf')): pth = None
        out[c] = {'p': ps, 'v': [round(t[p_][0]) for p_ in ps], 'b': [round(t[p_][1]) for p_ in ps], 's': [round(t[p_][2]) for p_ in ps],
                  'fb': [g(p_, 0) for p_ in ps], 'fs': [g(p_, 1) for p_ in ps], 'ac': round(rt.VP['ac'].get(c) or 0) or None, 'fr': rt.VP['fr'].get(c),
                  'th': round(pth) if pth else None}
        k = rt.pk_out(c) if hasattr(rt, 'pk_out') else None
        if k: out[c]['pk'] = dict(k, src='replay')
        if day and base.get(c):
            m0 = int(datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=KST).timestamp() // 60)
            px = enc_px(pxm.get(c) or {}, base[c], m0)
            if px: out[c]['px'] = px
    return out, dict(n), XB.err


def load_rt():
    os.environ.setdefault('RT_RELAY_URL', RELAY); os.environ.setdefault('RT_RELAY_KEY', 'x')
    for p in (ROOT, os.path.join(ROOT, 'watch')):
        if p not in sys.path: sys.path.insert(0, p)
    import rt
    return rt


def replay(store, days, un, xd, force, codes=None, adv_in=None):
    rt = load_rt()
    try:
        xs = (get(f'/xs?ch={CH}').get('xs')) or {}
        q = get(f'/last?ch={CH}').get('q') or {}
        adv = {c: (((q.get('st') or {}).get('xb') or {}).get('advv') or {}).get(c) for c in (((q.get('st') or {}).get('xb') or {}).get('advv') or {})}
        adv.update({c: v.get('adv') for c, v in (q.get('xf') or {}).items() if isinstance(v, dict) and v.get('adv')})
    except Exception as e:
        log('지금 세력 기준을 못 읽음 — 다시 돌리지 않음', type(e).__name__); return 1
    for c, v in (adv_in or {}).items():
        if not adv.get(c): adv[c] = float(v)
    for c, (v, d_) in store.adv.items():          # 중계에 없으면(저녁 8시 뒤 새 작업) 장중 저장 때 적어 둔 값
        if not adv.get(c): adv[c] = float(v)
    log('지금 세력 기준', xs, '· 평균 거래대금 아는 종목', sum(1 for a in adv.values() if a), '·', {c: round(a / 1e8, 1) for c, a in sorted(adv.items()) if a and (not codes or c in codes)})
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []; src = 'replay'
        groups = job_groups(paths, lambda b: b.split('_')[2])
        if not groups and xd:
            paths = sorted(glob.glob(os.path.join(xd, 'rec', day, '*.csv.gz'))); src = 'krx'
            groups = job_groups(paths, lambda b: b.split('_')[1].split('.')[0])
        if not groups: log(day, '원문 없음 — 확인 불가'); continue
        t0 = time.time(); items, n, err = replay_day(rt, groups, xs, adv, day); st = defaultdict(int)
        for c, it in items.items():
            if codes and c not in codes: continue
            st[store.put(c, day, it, src, force)] += 1
        log(day, src, '파일', len(paths), '· 작업', len(groups), '· 줄', n, '· 종목', len(items), '· 저장', dict(st), '· 계산 오류', err, f'· {time.time() - t0:.0f}초')
        for c, it in sorted(items.items())[:60]:
            if codes and c not in codes: continue
            tv = sum(it['v']); log('  ', c, '값', len(it['p']), '· 거래', tv, f"({tv / it['ac'] * 100:.0f}%)" if it.get('ac') else '', '· 세력 매수', sum(it['fb']), '매도', sum(it['fs']), '· 기준', it.get('th'), '· 가격 선', (len(it['px']['v']), it['px']['b']) if it.get('px') else '없음')
    return 0


def selftest():
    import tempfile
    d = tempfile.mkdtemp(); s = Store(d); R = []
    def ok(c, m): R.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    a = {'p': [200, 100], 'v': [5, 6], 'b': [1, 2], 's': [3, 4], 'fb': [0, 1], 'fs': [1, 0], 'ac': 20, 'fr': '0800'}
    ok(s.put('X', '2026-12-15', a, 'replay') == 'put', '다시 돌린 값 저장')
    ok(s.put('X', '2026-12-15', dict(a, v=[9, 9]), 'live') == 'put' and s.code('X')['days']['2026-12-15']['src'] == 'live', 'live 가 다시 돌린 값을 덮음')
    ok(s.put('X', '2026-12-15', a, 'replay') == 'keep' and s.code('X')['days']['2026-12-15']['v'] == [9, 9], 'live 는 다시 돌린 값으로 안 덮임')
    b = {'p': [300, 200], 'v': [7, 10], 'b': [7, 1], 's': [0, 9], 'fb': [2, 0], 'fs': [0, 5], 'ac': 40, 'fr': '0900'}
    ok(s.put('X', '2026-12-15', b, 'live') == 'put', 'live 둘은 합침')
    m = s.code('X')['days']['2026-12-15']
    ok(m['p'] == [300, 200, 100] and m['v'] == [7, 10, 9] and m['fs'] == [0, 5, 0] and m['ac'] == 40 and m['fr'] == '0800', f'값마다 큰 쪽 {m}')
    ok(s.put('X', '2026-12-15', b, 'live') == 'same', '같으면 그대로')
    ok(s.put('X', '2026-12-16', {'p': [1, 2], 'v': [1, 1], 'b': [0, 0], 's': [0, 0], 'fb': [0, 0], 'fs': [0, 0]}, 'live') == 'bad', '값 순서가 틀리면 버림')
    ok(s.put('X', '2026-12-15', a, 'replay', force=True) == 'put' and s.code('X')['days']['2026-12-15']['src'] == 'replay', '--force 면 덮음')
    z = {'p': [300, 200], 'v': [7, 10], 'b': [7, 1], 's': [0, 9], 'fb': [0, 0], 'fs': [0, 0], 'ac': 40, 'fr': '0800'}
    r_ = {'p': [300, 200], 'v': [7, 9], 'b': [7, 1], 's': [0, 9], 'fb': [3, 1], 'fs': [0, 4], 'ac': 40, 'fr': '0800', 'th': 99}
    ok(s.put('Y', '2026-12-16', z, 'live') == 'put' and s.put('Y', '2026-12-16', r_, 'replay') == 'put', '세력이 빈 live 위에 다시 돌린 값 → 합침')
    m = s.code('Y')['days']['2026-12-16']
    ok(m['src'] == 'mix' and m['fb'] == [3, 1] and m['fs'] == [0, 4] and m['v'] == [7, 10] and m['th'] == 99, f'mix: 세력은 다시 돌린 값, 거래량은 큰 쪽 {m}')
    ok(s.put('Y', '2026-12-16', z, 'live') == 'same' and s.code('Y')['days']['2026-12-16']['src'] == 'mix', '그 뒤 세력이 빈 live 가 와도 mix 유지')
    ok(s.put('Y', '2026-12-16', r_, 'replay') == 'keep', '같은 다시 돌린 값은 그대로')
    s.put('Z', '2026-12-16', r_, 'replay'); ok(s.put('Z', '2026-12-16', z, 'live') == 'put' and s.code('Z')['days']['2026-12-16']['src'] == 'mix' and s.code('Z')['days']['2026-12-16']['fb'] == [3, 1], '다시 돌린 값 위에 세력이 빈 live → 합침(mix)')
    s.put('W', '2026-12-16', r_, 'replay'); ok(s.put('W', '2026-12-16', dict(r_, fb=[2, 1], fs=[0, 3]), 'live') == 'put' and s.code('W')['days']['2026-12-16']['src'] == 'live', '세력이 제대로 있는 live 는 그대로 덮음')
    s2 = Store(tempfile.mkdtemp()); s2.put('V', '2026-12-15', r_, 'replay')
    ok(s2.put('V', '2026-12-15', dict(z, px={'b': 100, 'v': [0, 1]}), 'replay') == 'px' and s2.code('V')['days']['2026-12-15']['fb'] == [3, 1] and s2.code('V')['days']['2026-12-15']['px']['b'] == 100, '세력이 빈 다시 돌린 값은 앞서 값을 못 덮음(가격 선만 보탬)')
    ok(s2.put('V', '2026-12-15', dict(r_, fb=[4, 1]), 'replay') == 'put' and s2.code('V')['days']['2026-12-15']['fb'] == [4, 1], '세력이 제대로 있는 다시 돌린 값은 덮음')
    s.note_adv('X', 1.2e11, '2026-12-15'); s.note_adv('X', 0, '2026-12-16'); s.note_adv('X', 1.3e11, '2026-12-14')
    ok(s.adv['X'] == [120000000000, '2026-12-15'], f'평균 거래대금 적기(0·옛 날은 무시) {s.adv}')
    s3 = Store(tempfile.mkdtemp()); P_sa = {'b': 100, 'v': [0, 0, 5], 't0': 1}; P_tr = {'b': 100, 'v': [3, 2], 't0': 2, 'src': 'trade'}
    s3.put('W', '2026-12-16', dict(r_, px=P_sa), 'live'); s3.put('W', '2026-12-16', dict(r_, px=P_tr), 'replay')
    ok(s3.code('W')['days']['2026-12-16']['px'] == P_tr, '원문 체결 가격 선이 화면 선보다 우선(값은 화면 값 유지)')
    s3.put('W', '2026-12-16', dict(r_, px=P_sa), 'live')
    ok(s3.code('W')['days']['2026-12-16']['px'] == P_tr, '나중에 온 화면 선이 원문 체결 선을 덮지 않음')
    n, days = s.save(); idx = json.load(open(os.path.join(d, 'index.json')))
    ok(Store(d).adv.get('X') == [120000000000, '2026-12-15'] and idx.get('adv', {}).get('X'), '평균 거래대금은 목록 파일에 남고 다시 읽힘')
    ok(n == 4 and idx['days'] == ['2026-12-15', '2026-12-16'] and idx['codes']['X'] == ['2026-12-15'] and os.path.exists(os.path.join(d, 'X.json')), f'파일·목록 {idx}')
    # 다시 돌리기: 가짜 원문(두 작업이 겹침) → 같은 체결을 두 번 세지 않음
    un = tempfile.mkdtemp()
    def w(name, rows):
        with gzip.open(os.path.join(un, name), 'wt', encoding='utf-8') as f: f.write('\n'.join(rows) + '\n')
    lv = ';'.join([f'a{i + 1}:{10100 + 100 * i}:100' for i in range(10)] + [f'b{i + 1}:{10000 - 100 * i}:100' for i in range(10)])
    w('un_2026-12-15_111_09.csv.gz', [f'F,32400000,AAA,090000,0,0,1000,1000,{lv}', 'T,32401000,AAA,090001,10000,30,30,5', 'A,32401100,AAA,090001,0,30,1000,970,b1:10000:70',
                                      'T,32405000,AAA,090005,10100,20,50,1', 'T,32409000,AAA,090009,10100,5,55,1'])
    w('un_2026-12-15_222_09.csv.gz', [f'F,32408000,AAA,090008,0,50,980,970,{lv.replace("a1:10100:100", "a1:10100:80").replace("b1:10000:100", "b1:10000:70")}', 'T,32409000,AAA,090009,10100,5,55,1'])
    g = job_groups(sorted(glob.glob(os.path.join(un, '*.gz'))), lambda b_: b_.split('_')[2])
    ok([x[1] for x in g] == ['111', '222'] and g[1][0] == 32408000, '작업을 시작 순서로')
    L = list(lines(g)); ok(len(L) == 6 and sum(1 for _, x in L if x.startswith('T,')) == 3, f'겹친 구간은 뒤 작업 것만(줄 {len(L)})')
    try:
        rt = load_rt(); items, n_, err = replay_day(rt, g, {}, {})
        it = items.get('AAA') or {}
        w('un_2026-12-15_333_09.csv.gz', ['R,32400000,H0UNCNT0,AAA^090000^10000^5^-200^-1.96', f'F,32400000,AAA,090000,0,0,1000,1000,{lv}', 'T,32401000,AAA,090001,10000,30,30,5', 'T,32521000,AAA,090201,10100,5,35,1', 'T,32700000,AAA,090500,10302,5,40,1'])
        g3 = job_groups([os.path.join(un, 'un_2026-12-15_333_09.csv.gz')], lambda b_: b_.split('_')[2]); it3 = replay_day(rt, g3, {}, {}, '2026-12-15')[0]['AAA']; px = it3.get('px') or {}
        m0 = int(datetime(2026, 12, 15, tzinfo=KST).timestamp() // 60)
        ok(px.get('b') == 10200.0 and px.get('t0') == m0 + 540 and px.get('s') == 2 and px.get('v') == [-196, 98, 198] and px.get('x0') == m0 + 480 and px.get('x1') == m0 + 1200, f'가격 선: 전날 종가 10,200 · 2분 눈금 등락 {px}')
        s.put('P', '2026-12-15', dict(a), 'live'); ok(s.put('P', '2026-12-15', dict(a, px=px), 'replay') == 'px' and s.code('P')['days']['2026-12-15']['px'] == px and s.code('P')['days']['2026-12-15']['src'] == 'live', 'live 날에는 가격 선만 보탬')
        ok(s.put('P', '2026-12-15', dict(a), 'live') == 'same' and s.code('P')['days']['2026-12-15'].get('px') == px, '가격 선이 없는 live 가 다시 와도 가격 선은 남음')
        ok(it.get('p') == [10100, 10000] and it.get('v') == [25, 30] and it.get('b') == [25, 0] and it.get('s') == [0, 30] and it.get('ac') == 55 and err == 0, f'다시 돌린 표 {it}')
    except Exception as e: ok(False, f'다시 돌리기 {type(e).__name__} {e}')
    # 2026-12-18 추이(fx)
    d0 = int(datetime(2026, 12, 17, tzinfo=KST).timestamp() // 60)
    sxi = {'t0': d0 - 60, 's': 2, 'fl': [50] * 30 + [-1] * 300 + [51, 52, -1, 53] + [-1] * 300, 'f': [40] * 30 + [-1] * 300 + [-1, 60, -1, 61] + [-1] * 300, 'tr': [-1] * 634}
    fx = fx_day(sxi, '2026-12-17')
    ok(fx and fx['t0'] == d0 - 60 + 330 * 2 and fx['s'] == 2 and fx['fl'] == [51, 52, -1, 53] and fx['f'] == [-1, 60, -1, 61] and fx['tr'] == [-1] * 4, f'그날 분만 꺼냄(앞날 분 버림) {fx}')
    f2 = fx_day(dict(sxi, d=2), '2026-12-17'); ok(f2.get('d') == 2 and 'd' not in fx and fx_merge(fx, f2) == f2 and fx_merge(f2, fx) == f2 and fx_merge(f2, f2).get('d') == 2, '막대 정의가 다른 추이는 섞지 않고 새 정의만(2026-12-24)')
    ok(fx_day(dict(sxi, fl=[-1] * 634, f=[-1] * 634), '2026-12-17') is None and fx_day({'t0': 'x'}, '2026-12-17') is None, '값이 없거나 꼴이 틀리면 없음')
    s4 = Store(tempfile.mkdtemp()); s4.put('F', '2026-12-17', a, 'live')
    ok(s4.put_fx('F', '2026-12-17', fx) == 'fx' and s4.code('F')['days']['2026-12-17']['fx'] == fx, '그날 칸에 추이 저장')
    ok(s4.put_fx('F', '2026-12-18', fx) == 'noday' and s4.put_fx('F', '2026-12-17', None) == 'none' and s4.put_fx('F', '2026-12-17', fx) == 'same', '없는 날·빈 값·같은 값')
    fx2 = {'t0': fx['t0'] + 2, 's': 1, 'fl': [70, 71, 72, -1], 'f': [-1, -1, 62, -1], 'tr': [30, 31, 32, 33]}
    ok(s4.put_fx('F', '2026-12-17', fx2) == 'fx', '새 추이 합침')
    g = s4.code('F')['days']['2026-12-17']['fx']
    ok(g['s'] == 1 and g['t0'] == fx['t0'] and g['fl'] == [51, -1, 70, 71, 72, -1, 53] and g['f'] == [-1, -1, 60, -1, 62, -1, 61] and g['tr'] == [-1, -1, 30, 31, 32, 33, -1], f'분마다 새 값 우선·촘촘한 눈금 {g}')
    ok(s4.put('F', '2026-12-17', dict(a, v=[8, 9]), 'live') == 'put' and s4.code('F')['days']['2026-12-17'].get('fx') == g, '그날 칸을 새로 써도 추이는 남음')
    for k in range(25):
        dk = f'2026-11-{k + 1:02d}'; s4.put('F', dk, a, 'live'); s4.code('F')['days'][dk]['fx'] = dict(fx)
    s4.save(); dd = s4.code('F')['days']; withfx = [d_ for d_ in sorted(dd) if dd[d_].get('fx')]
    ok(len(withfx) == FX_KEEP and withfx[-1] == '2026-12-17', f'추이는 최근 {FX_KEEP}날만 남김 {len(withfx)}')
    # 2026-12-22 최다 거래가 된 때(pk)
    import tempfile
    st2 = Store(tempfile.mkdtemp()); a1 = {'p': [102, 101, 100], 'v': [5, 50, 10], 'b': [0, 0, 0], 's': [0, 0, 0], 'fb': [0, 1, 0], 'fs': [0, 0, 0], 'pk': {'p': 101, 't': '093000', 'n': 2}}
    ok(st2.put('X', '2026-12-21', a1, 'live') == 'put' and st2.code('X')['days']['2026-12-21']['pk'] == {'p': 101, 't': '093000', 'n': 2, 'src': 'live'}, 'live 표의 pk 를 적음')
    a2 = dict(a1, v=[5, 60, 10], pk={'p': 101, 't': '093000', 'n': 2})
    ok(st2.put('X', '2026-12-21', a2, 'live') == 'put' and st2.code('X')['days']['2026-12-21']['pk']['t'] == '093000', '다시 저장해도 남음')
    a3 = dict(a1, v=[5, 60, 10]); a3.pop('pk')
    ok(st2.put('X', '2026-12-21', a3, 'live') == 'same' and st2.code('X')['days']['2026-12-21']['pk']['t'] == '093000', 'pk 없는 글로 다시 저장해도 옛 pk 남음')
    ok(st2.put_pk('X', '2026-12-21', {'p': 101, 't': '093001', 'n': 2, 'src': 'replay'}) == 'keep', '실시간 값이 맞고 시각을 알면 다시 계산한 값은 그대로 둠')
    st2.code('X')['days']['2026-12-21']['pk']['t'] = None
    ok(st2.put_pk('X', '2026-12-21', {'p': 101, 't': '093001', 'n': 2, 'src': 'replay'}) == 'pk' and st2.code('X')['days']['2026-12-21']['pk']['t'] == '093001', '실시간 시각을 모르면 다시 계산한 값')
    ok(st2.put_pk('X', '2026-12-22', {'p': 1, 't': '1'}) == 'noday', '날짜별 기록이 없는 날은 건너뜀')
    ok(pick_pk(a2, {'p': 100, 't': '090000'}, {'p': 101, 't': '093000'}) == {'p': 101, 't': '093000'} and pick_pk(a2, {'p': 100, 't': '090000'}) == {'p': 100, 't': '090000'}, '표의 최다 값과 맞는 것 먼저')
    ok(row_poc({'p': [3, 2, 1], 'v': [5, 5, 1]}) == 3, '같은 거래량이면 높은 값')
    st2.code('X')['days']['2026-12-21']['pk'] = None
    ok(st2.put_pk('X', '2026-12-21', {'p': 101, 't': '093001', 'n': 2, 'src': 'replay', 'tv': 40}) == 'pk?' and st2.code('X')['days']['2026-12-21']['pk']['t'] is None
       and st2.code('X')['days']['2026-12-21']['pk']['q'] == 0.533, f"원문 거래량이 표와 다르면(원문 빠짐) 시각 모름 {st2.code('X')['days']['2026-12-21']['pk']}")
    ok(st2.put_pk('X', '2026-12-21', {'p': 101, 't': '093001', 'n': 2, 'src': 'replay', 'tv': 75}) == 'pk' and st2.code('X')['days']['2026-12-21']['pk'] == {'p': 101, 't': '093001', 'n': 2, 'src': 'replay', 'q': 1.0},
       f"거래량이 맞으면 시각 {st2.code('X')['days']['2026-12-21']['pk']}")
    # 2026-12-23 전 20거래일 하루 평균 거래량(a20)
    st3 = Store(tempfile.mkdtemp()); dvx = {'d': [f'2026{m:02d}{dd:02d}' for m in (10, 11, 12) for dd in range(1, 29) if f'2026{m:02d}{dd:02d}' < '20261221'], 'v': []}
    dvx['v'] = [1000 + i for i in range(len(dvx['d']))]
    a5 = dict(a1, dv=dvx, pk={'p': 101, 't': '093000', 'n': 2})
    ok(st3.put('X', '2026-12-21', a5, 'live') in ('put', 'same') and st3.code('X')['days']['2026-12-21']['a20'] == {'v': round(sum(dvx['v'][-20:]) / 20), 'n': 20, 'from': dvx['d'][-20], 'to': dvx['d'][-1]},
       f"저장 때 그날 앞 20거래일 평균 {st3.code('X')['days']['2026-12-21'].get('a20')}")
    st3.put('X', '2026-12-01', dict(a1), 'live'); st3.put('X', '2026-10-02', dict(a1), 'live')
    ok(st3.put_a20('X', dvx) == 1 and st3.code('X')['days']['2026-12-01']['a20']['to'] == '20261128' and 'a20' not in st3.code('X')['days']['2026-10-02'], 'a20 없는 지난 날 채움(앞 20거래일이 모자란 날은 비움)')
    ok(st3.put('X', '2026-12-21', dict(a1, v=[5, 61, 10]), 'live') == 'put' and st3.code('X')['days']['2026-12-21'].get('a20', {}).get('n') == 20, 'dv 없는 글로 다시 저장해도 a20 남음')
    ok(dv_avg(None, '2026-12-21') is None and dv_avg({'d': ['20261201'], 'v': [5]}, '2026-12-21') is None, '날이 모자라면 없음')
    print(f'{sum(R)}/{len(R)}'); return 0 if all(R) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--xd', default='')
    ap.add_argument('--force', action='store_true'); ap.add_argument('--out', default=OUT); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--no-snapshot', action='store_true')
    ap.add_argument('--codes', default='', help='이 종목만 저장(쉼표)'); ap.add_argument('--adv', default='', help='평균 거래대금 보충 JSON {"종목": 원}')
    A = ap.parse_args()
    if A.selftest: return selftest()
    store = Store(A.out); days = [d.strip() for d in A.days.split(',') if d.strip()]
    codes = {c.strip() for c in A.codes.split(',') if c.strip()} or None
    try: adv_in = json.loads(A.adv) if A.adv.strip() else None
    except ValueError: log('--adv 가 JSON 이 아님 — 무시'); adv_in = None
    if days: replay(store, days, A.un, A.xd, A.force, codes, adv_in)
    if not A.no_snapshot:
        try: snapshot(store)
        except Exception as e: log('중계 값 읽기 실패 — 오늘 표는 다음 예약 때', type(e).__name__, str(e)[:80])
    n, alld = store.save(); log('바뀐 종목', n, '· 기록된 날', alld)
    return 0


if __name__ == '__main__':
    sys.exit(main())
