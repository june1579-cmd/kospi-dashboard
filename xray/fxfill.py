#!/usr/bin/env python3
"""관심 100칸 — 지난 날의 입출·세력·체결강도 추이(날짜별 기록 fx)를 원문으로 다시 계산해 채움.
2026-12-18 사용자 "여러 날 보기에서 입출 세력 체결 그래프 표기": 여러 날 보기에 날마다 그날 추이를 그리는데, 추이 기록(fx)은 12/17 밤부터 저장해
그 전 날은 '기록 없음'이었음 → 그날 ★ 종목 통합 원문(릴리스 rtrec-YYYY-MM)을 판 계산(watch/rt.py XRBoard — xray/flowhit.py 와 같은 다시 돌리기)에 넣어
1분마다 판 값(입출강도 fl · 세력강도 f · 체결강도 tr)을 적음(수집 작업 XH 와 같은 꼴: % 정수, -1 = 없음).
2026-12-24 사용자 "바꿔": 판 막대가 입출 30초 · 세력 최우선 호가 잔량 · 체결 10초로 바뀌어, 추이도 그 값의 1분 평균(초마다 본 값의 평균 — 수집 작업 XRBoard.mm_note 와 같음). 정의 표시 d = 2.
  d 가 다른 앞 기록(5분 창의 그 분 마지막 값)과는 합치지 않고 새 정의로 바꿈.

  · 범위 08:00~20:00(넥스트레이드 장 전·시간외 포함) · 작업이 바뀐 때는 실제 판처럼 장부를 새로(flowhit.replay_day)
  · 2분 넘게 새 호가가 없으면 그 분은 없음(판의 낡은 값 규칙)
  · 저장: docs/watch/data/vph/<종목>.json 그날 칸(이미 있는 날만)의 fx — 실시간으로 적힌 fx 가 있으면 그 값이 먼저(빈 분만 다시 계산한 값으로), src = 'replay' 또는 'live+replay'
한국투자 호출·키 없음(중계 공개 읽기 /xs·/last 만) · 실시간 수집 작업과 따로.
  · 2026-12-22 사용자 "최다거래 위치가 표기된 시간 표시, 과거 현재 일 최다거래 % 기록표 추가" — 같은 원문의 체결만 다시 쌓아(수집 작업과 같은 rt.vp_add)
    그날 최다 거래 값(거래량이 가장 많은 체결가)이 최다 거래가 된 때(거래소 시각)·바뀐 횟수도 계산해 날짜별 기록의 pk 로(수집 작업이 적은 값이 맞으면 그대로) — 가벼움(판 계산 없음)
  python xray/fxfill.py --days 2026-12-14,2026-12-15 --un <원문 폴더> [--codes 005930,000660] [--only pk] [--dump fx.json]   ·   --apply fx.json   ·   --selftest
  --dump: 계산만 해서 파일로(작업 흐름은 main 을 새로 받은 뒤 --apply 로 넣음 — 같은 때 도는 날짜별 기록 작업(watch-vph)의 저장을 덮지 않게)
"""
import argparse, glob, json, os, sys, time
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'xray'))
import vph
import flowhit as FH

T_FROM, T_TO = 8 * 3600, 20 * 3600


def log(*a): print(*a, flush=True)
KEYS = ('fl30', 'q1', 'tr10')                          # 입출 · 세력 · 체결(판에 보이는 빠른 막대 — watch/rt.py XRBoard.fast)


def replay_fx(rt, groups, xs, adv, codes=None):
    """그날 원문 → {종목: {하루 안 분: (입출, 세력, 체결 % — 그 분 1초 값들의 평균, -1 = 없음)}}"""
    acc = {}; FH.T_FROM, FH.T_TO = T_FROM, T_TO

    def on_sec(s, XB):
        for c in list(XB.st):
            try: o = XB.fast(c)
            except Exception: continue
            for k, key in enumerate(KEYS):
                if o[key] is None: continue
                a = acc.setdefault(c, {}).setdefault(s // 60, [[0.0, 0], [0.0, 0], [0.0, 0]])[k]; a[0] += o[key]; a[1] += 1
    _fl, _tr, meta = FH.replay_day(rt, groups, xs, adv, codes, 0, on_sec, bar='fl30')
    return {c: {m: tuple(int(round(x / n * 100)) if n else -1 for x, n in v) for m, v in mins.items()} for c, mins in acc.items()}, meta


def to_fx(day, mins):
    """하루 안 분 → fx(t0 유닉스 분, 1분 눈금)"""
    d0 = int(datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=vph.KST).timestamp() // 60)
    ks = sorted(m for m, v in mins.items() if max(v) >= 0)
    if len(ks) < 2: return None
    a = ks[0]; n = ks[-1] - a + 1; arr = [[-1] * n for _ in range(3)]
    for m in ks:
        for i in range(3): arr[i][m - a] = mins[m][i]
    return {'t0': d0 + a, 's': 1, 'fl': arr[0], 'f': arr[1], 'tr': arr[2], 'd': 2}


def put(store, c, day, fx):
    d = store.code(c)['days'].get(day)
    if not d: return 'noday'
    old = d.get('fx')
    if old and old.get('d') != fx.get('d'): old = None          # 2026-12-24 앞 정의(5분 창) 기록은 섞지 않고 새 정의로 바꿈
    if old and old.get('src') in ('replay', 'live+replay'): old = None if old.get('src') == 'replay' else old    # 앞에 다시 계산한 값은 새로 바꿈
    m = vph.fx_merge(fx, old) if old else dict(fx)              # 실시간으로 적힌 값이 먼저(new = old)
    m['src'] = 'live+replay' if old else 'replay'
    if m == d.get('fx'): return 'same'
    d['fx'] = m; store.changed.add(c); return 'fx'


def pk_day(rt, groups, codes=None, src='replay'):
    """그날 원문 체결 → {종목: {p 최다 거래 값, t 최다 거래가 된 때(HHMMSS), n 바뀐 횟수, src}} — 수집 작업과 같은 쌓기(rt.vp_add · 토막이 겹치는 몇 분은 뒤 작업 것만)"""
    rt.VP.update(day=rt.now().strftime('%Y-%m-%d'), t={}, ac={}, fr={}, dirty={}, pk={}, chk=time.time() + 9e9)
    n = 0
    for ms, line in vph.lines(groups):
        if line[:2] != 'T,': continue
        f = line.split(',')
        if len(f) < 8 or (codes and f[2] not in codes): continue
        r = [''] * 47; r[0], r[1], r[2], r[12], r[13], r[21] = f[2], f[3], f[4], f[5], f[6], f[7]
        rt.vp_add(r); n += 1
    out = {}
    for c, t in rt.VP['t'].items():
        k = rt.pk_out(c)
        if k and k.get('p') is not None: out[c] = dict(k, src=src, tv=round(sum(r_[0] for r_ in t.values())))   # tv = 원문 거래량 합(그날 표와 견줘 빠진 원문을 가림)
    rt.VP['dirty'] = {}
    return out, n


def apply(dump, out):
    """--dump 로 적은 값({'fx': {날: {종목: fx}}, 'pk': {날: {종목: pk}}} — 옛 꼴 {날: {종목: fx}} 도)을 날짜별 기록에 넣음"""
    st = vph.Store(out); nn = {}; j = json.load(open(dump, encoding='utf-8')) or {}
    fxs, pks = (j.get('fx') or {}, j.get('pk') or {}) if ('fx' in j or 'pk' in j) else (j, {})
    for day, cs in fxs.items():
        for c, fx in cs.items():
            r = put(st, c, day, fx); nn[r] = nn.get(r, 0) + 1
    for day, cs in pks.items():
        for c, pk in cs.items():
            r = 'pk:' + st.put_pk(c, day, pk); nn[r] = nn.get(r, 0) + 1
    n, alld = st.save(); log('넣음', nn, '· 바뀐 종목', n)
    return 0


def run(days, un, out, codes=None, dump=None, only='', xd=''):
    rt = vph.load_rt(); xs, adv = (None, None) if only == 'pk' else FH.settings(); st = None if dump else vph.Store(out); res = {'fx': {}, 'pk': {}}
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []
        groups = vph.job_groups(paths, lambda b: b.split('_')[2]); src = 'replay'
        if not groups and xd:                    # 통합 원문이 없는 날(12/11) — X-Ray 검증 기록(KRX 체결 — 그날 날짜별 기록 표도 이것으로 만듦)으로 최다 거래가 된 때만
            paths = sorted(glob.glob(os.path.join(xd, 'rec', day, '*.csv.gz'))); src = 'krx'
            groups = vph.job_groups(paths, lambda b: b.split('_')[1].split('.')[0])
        if not groups: log(day, '통합 원문 없음 — 다시 계산 못 함(확인 불가)'); continue
        t0 = time.time(); pks, npk = pk_day(rt, groups, codes, src); nn = {}
        for c in sorted(pks):
            if dump: res['pk'].setdefault(day, {})[c] = pks[c]; r = 'dump'
            else: r = st.put_pk(c, day, pks[c])
            nn[r] = nn.get(r, 0) + 1
        log(day, '최다 거래가 된 때', f'체결 {npk}', '·', ' '.join(f"{c}:{k['p']}@{k['t']}({k['n']})" for c, k in sorted(pks.items())), '·', nn, f'· {time.time() - t0:.0f}초')
        if only == 'pk' or src != 'replay': continue
        t0 = time.time(); rec, meta = replay_fx(rt, groups, xs, adv, codes)
        log(day, '원문', len(paths), '· 작업', len(groups), '· 판 새로', meta['resets'], '· 계산 오류', meta['err'], f'· {time.time() - t0:.0f}초')
        nn = {}
        for c in sorted(rec):
            if codes and c not in codes: continue
            fx = to_fx(day, rec[c])
            if not fx: continue
            if dump: res['fx'].setdefault(day, {})[c] = fx; r = 'dump'
            else: r = put(st, c, day, fx)
            nn[r] = nn.get(r, 0) + 1
            nv = sum(1 for k in ('fl', 'f', 'tr') for v in fx[k] if v >= 0)
            log('  ', c, r, f'{len(fx["fl"])}분 · 값 {nv}')
        log(day, '저장' if not dump else '적음', nn)
    if dump:
        json.dump(res, open(dump, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); log('적은 날 — 추이', len(res['fx']), '· 최다 거래', len(res['pk']), '→', dump)
        return 0
    n, alld = st.save(); log('바뀐 종목', n)
    return 0


def selftest():
    R = []
    def ok(c, m): R.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    fx = to_fx('2026-12-17', {8 * 60: (50, 40, -1), 8 * 60 + 2: (51, -1, 60), 8 * 60 + 3: (-1, -1, -1)})
    d0 = int(datetime(2026, 12, 17, tzinfo=vph.KST).timestamp() // 60)
    ok(fx and fx['t0'] == d0 + 480 and fx['fl'] == [50, -1, 51] and fx['f'] == [40, -1, -1] and fx['tr'] == [-1, -1, 60], f'분 → fx {fx}')
    ok(to_fx('2026-12-17', {480: (-1, -1, -1)}) is None, '값이 없으면 없음')
    import tempfile
    st = vph.Store(tempfile.mkdtemp()); a = {'p': [1], 'v': [1], 'b': [1], 's': [0], 'fb': [0], 'fs': [0]}
    st.put('X', '2026-12-17', a, 'live')
    ok(put(st, 'X', '2026-12-17', fx) == 'fx' and st.code('X')['days']['2026-12-17']['fx']['src'] == 'replay', '기록이 없던 날 — 다시 계산한 값')
    was = {'t0': d0 + 480, 's': 1, 'fl': [70, 71], 'f': [-1, 30], 'tr': [-1, -1]}; st.code('X')['days']['2026-12-17']['fx'] = dict(was)
    ok(put(st, 'X', '2026-12-17', fx) == 'fx' and st.code('X')['days']['2026-12-17']['fx'] == dict(fx, src='replay'), '앞 정의(d 없음) 실시간 기록은 새 정의로 통째 바꿈')
    live = dict(was, d=2)
    st.code('X')['days']['2026-12-17']['fx'] = dict(live)
    ok(put(st, 'X', '2026-12-17', fx) == 'fx', '실시간 기록과 합침')
    g = st.code('X')['days']['2026-12-17']['fx']
    ok(g['src'] == 'live+replay' and g.get('d') == 2 and g['fl'] == [70, 71, 51] and g['f'] == [40, 30, -1] and g['tr'] == [-1, -1, 60], f'실시간 값이 먼저 · 빈 분만 다시 계산 {g}')
    ok(put(st, 'Y', '2026-12-17', fx) == 'noday', '날짜별 기록이 없는 날은 건너뜀')
    g0 = json.loads(json.dumps(g)); ok(put(st, 'X', '2026-12-17', fx) == 'same' and st.code('X')['days']['2026-12-17']['fx'] == g0, '같은 값을 다시 넣으면 그대로')
    # 2026-12-22 최다 거래가 된 때 — 원문 두 토막(겹치는 몇 분은 뒤 작업 것만)
    import gzip
    rt = vph.load_rt(); dd = tempfile.mkdtemp(); ms0 = 9 * 3600 * 1000
    def w(name, rows):
        with gzip.open(os.path.join(dd, name), 'wt', encoding='utf-8') as f:
            for r_ in rows: f.write(r_ + '\n')
    w('un_2026-12-17_100_09.csv.gz', [f'T,{ms0 + 1000},A,090001,100,10,10,1', f'T,{ms0 + 2000},A,090002,101,5,15,1', f'T,{ms0 + 9000},A,090009,101,6,21,1',
                                      f'T,{ms0 + 12000},A,090012,100,9,30,1'])          # 뒤 작업 시작(11초) 뒤 줄 — 세지 않음
    w('un_2026-12-17_200_09.csv.gz', [f'T,{ms0 + 11000},A,090011,100,2,23,1', f'T,{ms0 + 13000},B,090013,50,3,3,5'])
    gr = vph.job_groups(sorted(glob.glob(os.path.join(dd, '*.csv.gz'))), lambda b: b.split('_')[2])
    pks, n_ = pk_day(rt, gr)
    ok(n_ == 5 and pks.get('A') == {'p': 100, 't': '090011', 'n': 3, 'src': 'replay', 'tv': 23} and pks.get('B', {}).get('p') == 50, f'원문 체결로 최다 거래가 된 때 {pks} ({n_})')
    st.code('X')['days']['2026-12-17']['p'] = [101, 100]; st.code('X')['days']['2026-12-17']['v'] = [11, 12]
    for k in ('b', 's', 'fb', 'fs'): st.code('X')['days']['2026-12-17'][k] = [0, 0]
    dump = os.path.join(dd, 'd.json'); json.dump({'fx': {}, 'pk': {'2026-12-17': {'X': pks['A']}}}, open(dump, 'w'))
    st.save(); apply(dump, st.out); g2 = vph.Store(st.out).code('X')['days']['2026-12-17']
    ok(g2.get('pk') == {'p': 100, 't': '090011', 'n': 3, 'src': 'replay', 'q': 1.0} and g2.get('fx', {}).get('src') == 'live+replay', f"--apply 로 pk 넣음(원문 거래량 = 표, 추이는 그대로) {g2.get('pk')}")
    print(f'{sum(R)}/{len(R)}'); return 0 if all(R) else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--codes', default='')
    ap.add_argument('--out', default=vph.OUT); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--dump', default=''); ap.add_argument('--apply', default=''); ap.add_argument('--only', default='', help='pk = 최다 거래가 된 때만(판 계산 없음)')
    ap.add_argument('--xd', default='', help='통합 원문이 없는 날의 X-Ray 검증 기록(xray-data 가지 사본) — 최다 거래가 된 때만')
    a = ap.parse_args()
    if a.selftest: return selftest()
    if a.apply: return apply(a.apply, a.out)
    days = [d.strip() for d in a.days.split(',') if d.strip()]; codes = set(c.strip() for c in a.codes.split(',') if c.strip()) or None
    return run(days, a.un, a.out, codes, a.dump or None, a.only, a.xd)


if __name__ == '__main__': sys.exit(main())
