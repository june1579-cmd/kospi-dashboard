#!/usr/bin/env python3
"""관심 100칸 — 지난 날의 입출·세력·체결강도 추이(날짜별 기록 fx)를 원문으로 다시 계산해 채움.
2026-12-18 사용자 "여러 날 보기에서 입출 세력 체결 그래프 표기": 여러 날 보기에 날마다 그날 추이를 그리는데, 추이 기록(fx)은 12/17 밤부터 저장해
그 전 날은 '기록 없음'이었음 → 그날 ★ 종목 통합 원문(릴리스 rtrec-YYYY-MM)을 판 계산(watch/rt.py XRBoard — xray/flowhit.py 와 같은 다시 돌리기)에 넣어
1분 끝마다 판 값(입출강도 fl · 세력강도 f · 체결강도 tr)을 적음(수집 작업 XH 와 같은 꼴: 그 분 마지막 값, % 정수, -1 = 없음).

  · 범위 08:00~20:00(넥스트레이드 장 전·시간외 포함) · 작업이 바뀐 때는 실제 판처럼 장부를 새로(flowhit.replay_day)
  · 세력강도 '전체' 조건(a)은 판이 매 초 적던 10호가 매수 쪽 비율의 60초 평균 — 다시 돌릴 때도 매 초 적음(on_sec)
  · 2분 넘게 새 호가가 없으면 그 분은 없음(판의 낡은 값 규칙)
  · 저장: docs/watch/data/vph/<종목>.json 그날 칸(이미 있는 날만)의 fx — 실시간으로 적힌 fx 가 있으면 그 값이 먼저(빈 분만 다시 계산한 값으로), src = 'replay' 또는 'live+replay'
한국투자 호출·키 없음(중계 공개 읽기 /xs·/last 만) · 실시간 수집 작업과 따로.
  python xray/fxfill.py --days 2026-12-14,2026-12-15 --un <원문 폴더> [--codes 005930,000660] [--dump fx.json]   ·   --apply fx.json   ·   --selftest
  --dump: 계산만 해서 파일로(작업 흐름은 main 을 새로 받은 뒤 --apply 로 넣음 — 같은 때 도는 날짜별 기록 작업(watch-vph)의 저장을 덮지 않게)
"""
import argparse, glob, json, os, sys, time
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'xray'))
import vph
import flowhit as FH

T_FROM, T_TO = 8 * 3600, 20 * 3600


def log(*a): print(*a, flush=True)
def pc(v): return -1 if v is None else int(round(float(v) * 100))


def fq_update(rt, XB, S_):
    """세력강도 '전체(a)' — 판의 one() 앞부분과 같게 10호가 매수 쪽 비율을 호가가 바뀐 초마다 적음(60초 평균의 재료)"""
    XA = XB.XA; t0 = S_.t
    tot = {s_: sum(sorted(XA.side(S_.lv, s_).items(), reverse=(s_ == 'b'))[i][1] for i in range(min(10, len(XA.side(S_.lv, s_))))) for s_ in ('a', 'b')}
    d_ = tot['a'] + tot['b']; fq = S_.fq
    if d_ > 0 and (not fq or fq[-1][0] < t0): fq.append((t0, tot['b'] / d_))
    while len(fq) > 1 and fq[1][0] <= t0 - rt.XB_FAVG: fq.popleft()


def replay_fx(rt, groups, xs, adv, codes=None):
    """그날 원문 → {종목: {하루 안 분: (fl, f, tr)}}"""
    rec = {}; FH.T_FROM, FH.T_TO = T_FROM, T_TO

    def on_sec(s, XB):
        for c, S_ in list(XB.st.items()):
            if S_.lv is None or S_.t is None: continue
            if (XB.cfg.get(c) or rt.XB_DEF)['m'] == 'a':
                try: fq_update(rt, XB, S_)
                except Exception: pass
        if (s + 1) % 60: return
        for c, S_ in list(XB.st.items()):
            if S_.lv is None or S_.t is None or s - S_.t > FH.STALE: continue
            try: o = XB.one(c)
            except Exception: o = None
            if o: rec.setdefault(c, {})[(s + 1) // 60 - 1] = (pc(o.get('fl')), pc(o.get('f')), pc(o.get('tr')))
    _fl, _tr, meta = FH.replay_day(rt, groups, xs, adv, codes, 0, on_sec)
    return rec, meta


def to_fx(day, mins):
    """하루 안 분 → fx(t0 유닉스 분, 1분 눈금)"""
    d0 = int(datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=vph.KST).timestamp() // 60)
    ks = sorted(m for m, v in mins.items() if max(v) >= 0)
    if len(ks) < 2: return None
    a = ks[0]; n = ks[-1] - a + 1; arr = [[-1] * n for _ in range(3)]
    for m in ks:
        for i in range(3): arr[i][m - a] = mins[m][i]
    return {'t0': d0 + a, 's': 1, 'fl': arr[0], 'f': arr[1], 'tr': arr[2]}


def put(store, c, day, fx):
    d = store.code(c)['days'].get(day)
    if not d: return 'noday'
    old = d.get('fx')
    if old and old.get('src') in ('replay', 'live+replay'): old = None if old.get('src') == 'replay' else old    # 앞에 다시 계산한 값은 새로 바꿈
    m = vph.fx_merge(fx, old) if old else dict(fx)              # 실시간으로 적힌 값이 먼저(new = old)
    m['src'] = 'live+replay' if old else 'replay'
    if m == d.get('fx'): return 'same'
    d['fx'] = m; store.changed.add(c); return 'fx'


def apply(dump, out):
    """--dump 로 적은 값({날: {종목: fx}})을 날짜별 기록에 넣음"""
    st = vph.Store(out); nn = {}
    for day, cs in (json.load(open(dump, encoding='utf-8')) or {}).items():
        for c, fx in cs.items():
            r = put(st, c, day, fx); nn[r] = nn.get(r, 0) + 1
    n, alld = st.save(); log('넣음', nn, '· 바뀐 종목', n)
    return 0


def run(days, un, out, codes=None, dump=None):
    rt = vph.load_rt(); xs, adv = FH.settings(); st = None if dump else vph.Store(out); res = {}
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []
        groups = vph.job_groups(paths, lambda b: b.split('_')[2])
        if not groups: log(day, '통합 원문 없음 — 다시 계산 못 함(확인 불가)'); continue
        t0 = time.time(); rec, meta = replay_fx(rt, groups, xs, adv, codes)
        log(day, '원문', len(paths), '· 작업', len(groups), '· 판 새로', meta['resets'], '· 계산 오류', meta['err'], f'· {time.time() - t0:.0f}초')
        nn = {}
        for c in sorted(rec):
            if codes and c not in codes: continue
            fx = to_fx(day, rec[c])
            if not fx: continue
            if dump: res.setdefault(day, {})[c] = fx; r = 'dump'
            else: r = put(st, c, day, fx)
            nn[r] = nn.get(r, 0) + 1
            nv = sum(1 for k in ('fl', 'f', 'tr') for v in fx[k] if v >= 0)
            log('  ', c, r, f'{len(fx["fl"])}분 · 값 {nv}')
        log(day, '저장' if not dump else '적음', nn)
    if dump:
        json.dump(res, open(dump, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); log('적은 날', len(res), '→', dump)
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
    live = {'t0': d0 + 480, 's': 1, 'fl': [70, 71], 'f': [-1, 30], 'tr': [-1, -1]}
    st.code('X')['days']['2026-12-17']['fx'] = dict(live)
    ok(put(st, 'X', '2026-12-17', fx) == 'fx', '실시간 기록과 합침')
    g = st.code('X')['days']['2026-12-17']['fx']
    ok(g['src'] == 'live+replay' and g['fl'] == [70, 71, 51] and g['f'] == [40, 30, -1] and g['tr'] == [-1, -1, 60], f'실시간 값이 먼저 · 빈 분만 다시 계산 {g}')
    ok(put(st, 'Y', '2026-12-17', fx) == 'noday', '날짜별 기록이 없는 날은 건너뜀')
    g0 = json.loads(json.dumps(g)); ok(put(st, 'X', '2026-12-17', fx) == 'same' and st.code('X')['days']['2026-12-17']['fx'] == g0, '같은 값을 다시 넣으면 그대로')
    print(f'{sum(R)}/{len(R)}'); return 0 if all(R) else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--codes', default='')
    ap.add_argument('--out', default=vph.OUT); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--dump', default=''); ap.add_argument('--apply', default='')
    a = ap.parse_args()
    if a.selftest: return selftest()
    if a.apply: return apply(a.apply, a.out)
    days = [d.strip() for d in a.days.split(',') if d.strip()]; codes = set(c.strip() for c in a.codes.split(',') if c.strip()) or None
    return run(days, a.un, a.out, codes, a.dump or None)


if __name__ == '__main__': sys.exit(main())
