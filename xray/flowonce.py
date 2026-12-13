"""하루에 딱 한 번, 장 최고점에서만 X%(기본 85%)를 넘는 입출강도 기준 찾기
(2026-12-13 사용자 "내일 장 최고점에서 하루에 딱 한번만 85%를 넘는 기준을 찾는것이 목적").

  · 입출강도 = xray/flowsec.py 와 같은 1초 계산(세력 기준 주식 수 · 5호가/10호가 · 창 N초, 판이 그 초에 안 사건만),
    그대로 또는 지난 M초 평균(xray/flowpick.avg). 매수 쪽·매도 쪽 둘 다 본다.
  · 넘음 = X% 아래(또는 값 없음)에서 X% 이상으로 올라선 초. 앞 넘음 뒤 60초 안에 다시 올라선 것은 같은 번으로 봄.
  · 최고점 구역 = 구간 최고 체결가에 처음 닿은 초의 3분 앞 ~ 1분 뒤. 5분·30분 뒤 등락은 계산하지 않는다.
  · 찾는 것: ① 구간 전체에서 딱 한 번 넘고 그 한 번이 최고점 구역 — '딱 한 번'
            ② 넘은 것이 모두 최고점 구역 안(구역 안에서 두세 번) — '구역 안만'
    각 조합의 여유 = X − (최고점 구역 밖에서 가장 높았던 값): 클수록 다른 날에도 버틸 가능성이 큼.
    이웃(주식 수·창·평균 한 칸씩 옆)도 ①·②인지 세어, 한 점에서만 맞는 조합(우연)과 넓게 맞는 조합을 가름.
  · --lock 파일(앞서 고른 조합 목록)을 주면 그 조합들이 이 날에도 ①·②인지 따로 적는다(미리 고른 것 검증).
  · --minvol: 창 안 세력 주문 합(매수+매도 주식 수)이 이만큼 안 되면 값을 '없음'으로(사건 한두 개로 100%가 되는 것 막기). 쉼표로 여러 개.
  · 결과: --out 폴더의 flowonce.json·flowonce.md. 한국투자·KRX 호출 없음.
"""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
import flowstudy as FS                # noqa: E402
import flowsec as FSC                 # noqa: E402
import flowturn as FT                 # noqa: E402
import flowpick as FP                 # noqa: E402

SHARES = [3000, 5000, 7600, 9200, 10000, 11000, 12000, 13000, 14000, 15000, 17000, 20000, 25000]
WINS = [5, 10, 20, 30, 40, 50, 60, 90, 120, 180, 300]
AVGS = [0, 30, 60, 90, 120, 180]
MINV = [0]
PRE, POST = 180, 60                   # 최고점 구역: 3분 앞 ~ 1분 뒤
REFRACT = 60


def sums(E, tf, L, lv, N):
    """flowsec.series 와 같은 셈 — 1초마다 창 N초 세력 매수·매도 주식 수 합"""
    if not len(E): return np.zeros(L), np.zeros(L)
    b = E[:, 2] if lv == 5 else E[:, 4]; s = E[:, 3] if lv == 5 else E[:, 5]
    st = np.clip(E[:, 1] - tf, 0, L).astype(int); en = np.clip(E[:, 0] + N - tf, 0, L).astype(int); ok = st < en
    db, ds = np.zeros(L + 1), np.zeros(L + 1)
    np.add.at(db, st[ok], b[ok]); np.add.at(db, en[ok], -b[ok]); np.add.at(ds, st[ok], s[ok]); np.add.at(ds, en[ok], -s[ok])
    return np.round(np.cumsum(db)[:L], 4), np.round(np.cumsum(ds)[:L], 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', required=True); ap.add_argument('--day', default='2026-12-11'); ap.add_argument('--code', default='005930')
    ap.add_argument('--name', default='삼성전자'); ap.add_argument('--from', dest='t_from', default='12:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--perm', type=int, default=0); ap.add_argument('--out', default='study_out'); ap.add_argument('--src', default='rec')
    ap.add_argument('--level', type=float, default=0.85); ap.add_argument('--shares', default=''); ap.add_argument('--lock', default='')
    ap.add_argument('--minvol', default='0'); ap.add_argument('--wins', default=''); ap.add_argument('--avgs', default=''); ap.add_argument('--hvs', default='5,10')
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    shares = [int(x) for x in A.shares.split(',') if x.strip()] if A.shares.strip() else SHARES
    ints = lambda t, d: [int(x) for x in t.split(',') if x.strip()] if t.strip() else d
    MV = ints(A.minvol, MINV); WS = ints(A.wins, WINS); AV = ints(A.avgs, AVGS); HV = ints(A.hvs, [5, 10])
    tf = FS.hms(A.t_from.replace(':', '') + '00'); tt = FS.hms(A.t_to.replace(':', '') + '00')
    msgs, trades = FS.load(A.xd, A.day, A.code, A.src)
    tr_in = [x for x in trades if tf <= x[0] < tt]
    if tr_in[0][0] > tf: tf = tr_in[0][0]
    L = tt - tf
    H, Lo, P = FT.secbars(trades, tf, L)
    hi = float(np.nanmax(H)); hi_i = int(np.nanargmax(H)); a0, b0 = max(0, hi_i - PRE), min(L, hi_i + POST + 1)
    zone = np.zeros(L, bool); zone[a0:b0] = True
    lvl = A.level; t0 = time.time(); R = {}
    adv = None
    for sh in shares:
        E, mt = FSC.events(msgs, A.code, sh)
        if not mt['n5']: continue
        for hv in HV:
            for N in WS:
                Bs, Ss = sums(E, tf, L, hv, N); T = Bs + Ss
                for mv in MV:
                  with np.errstate(invalid='ignore', divide='ignore'): f = np.where((T > 1e-6) & (T >= mv), Bs / np.maximum(T, 1e-9), np.nan)
                  for side in ('b', 's'):
                    x0 = f if side == 'b' else 1 - f
                    for M in AV:
                        x = FP.avg(x0, M); xv = np.nan_to_num(x, nan=-1.0)
                        st = FP.starts(x, lvl)                                             # 60초 안 다시 넘음은 같은 번
                        inz = [i for i in st if zone[i]]; outz = [i for i in st if not zone[i]]
                        mx_out = float(xv[~zone].max()) if (~zone).any() else -1.0
                        mx_in = float(xv[zone].max())
                        row = {'n': len(st), 'n_in': len(inz), 'n_out': len(outz), 'margin': round(lvl - max(mx_out, 0.0), 4), 'peak_in': round(max(mx_in, 0.0), 4),
                               'max_out': round(max(mx_out, 0.0), 4), 'gap': round(max(mx_in, 0.0) - max(mx_out, 0.0), 4),
                               'once': len(st) == 1 and len(inz) == 1, 'only': len(st) >= 1 and not outz}
                        if inz:
                            i = inz[0]; row['t'] = FS.hm(tf + i); row['before_hi'] = int(hi_i - i); row['ticks_below'] = round((hi - P[i]) / FT.tick(hi), 1)
                        if mx_in > max(mx_out, 0.0):
                            seg = xv[a0:b0]; j = a0 + int(np.argmax(seg)); row['pk_t'] = FS.hm(tf + j); row['pk_before_hi'] = int(hi_i - j)
                        if outz: row['first_out'] = FS.hm(tf + outz[0])
                        R[(sh, hv, N, side, M, mv)] = row
        print(f'  기준 {sh:>6,}주 끝 · {time.time() - t0:.0f}초', flush=True)
    # 이웃
    idx = {'sh': [s for s in shares if any(k[0] == s for k in R)], 'N': WS, 'M': AV, 'mv': MV}
    for k, r in R.items():
        sh, hv, N, side, M, mv = k; nb = []
        for dim, val, pos in (('sh', sh, 0), ('N', N, 2), ('M', M, 4), ('mv', mv, 5)):
            lst = idx[dim]; j = lst.index(val)
            for jj in (j - 1, j + 1):
                if 0 <= jj < len(lst):
                    kk = list(k); kk[pos] = lst[jj]; kk = tuple(kk)
                    if kk in R: nb.append(R[kk])
        r['nb'] = len(nb); r['nb_once'] = sum(1 for x in nb if x['once']); r['nb_only'] = sum(1 for x in nb if x['only'])
    key = lambda k: {'shares': k[0], 'hv': k[1], 'win': k[2], 'side': k[3], 'avg': k[4], 'mv': k[5]}
    rows = [dict(key(k), **v) for k, v in R.items()]
    res = {'day': A.day, 'code': A.code, 'name': A.name, 'from': FS.hm(tf), 'to': FS.hm(tt), 'level': lvl, 'hi': hi, 'hi_t': FS.hm(tf + hi_i),
           'zone': [FS.hm(tf + a0), FS.hm(tf + b0 - 1)], 'n_combo': len(rows), 'n_once': sum(r['once'] for r in rows), 'n_only': sum(r['only'] for r in rows),
           'rows': rows, 'built': time.strftime('%Y-%m-%d %H:%M:%S')}
    lock = []
    if A.lock and os.path.exists(A.lock):
        lk = json.load(open(A.lock, encoding='utf-8')); lk = lk.get('candidates', []) if isinstance(lk, dict) else lk
        for c in lk:
            k = (c['shares'], c['hv'], c['win'], c['side'], c['avg'], c.get('mv', 0)); r = R.get(k)
            lock.append(dict(c, **({'found': False} if r is None else dict(r, found=True))))
    res['lock'] = lock
    sd = lambda s: '매수' if s == 'b' else '매도'
    L_ = [f"# {A.name} {A.day} 하루 딱 한 번, 최고점에서만 {lvl * 100:.0f}% 넘는 기준 찾기({FS.hm(tf)}~{FS.hm(tt)})", '',
          f"구간 최고 {hi:,.0f}원 · 처음 닿은 때 {res['hi_t']} · 최고점 구역 {res['zone'][0]}~{res['zone'][1]} · 조합 {len(rows)}개 중 '딱 한 번' {res['n_once']}개 · '구역 안만' {res['n_only']}개", '',
          "여유 = 기준 − 최고점 구역 밖 최고값(클수록 단단함) · 이웃 = 주식 수·창·평균 한 칸 옆 조합 중 같은 결과 수", '']
    hdr = '| 기준 | 호가 | 쪽 | 창 | 평균 | 최소 합 | 넘은 때 | 최고점까지 | 최고가보다 | 구역 안 최고 | 여유 | 이웃 딱 한 번 / 구역 안만 |'
    for title, flt in (('딱 한 번(구간 전체에서 한 번, 그 한 번이 최고점 구역)', lambda r: r['once']), ('구역 안만(넘은 것이 모두 최고점 구역 안, 두 번 이상)', lambda r: r['only'] and not r['once'])):
        sel = sorted([r for r in rows if flt(r)], key=lambda r: (-r['margin'], -r['nb_once'], -r['nb_only']))
        L_ += [f'## {title} — {len(sel)}개(여유 큰 순)', '', hdr, '|' + '---|' * 12]
        for r in sel[:50]:
            L_.append(f"| {r['shares']:,}주 | {r['hv']} | {sd(r['side'])} | {r['win']}초 | {'그대로' if not r['avg'] else str(r['avg']) + '초'} | {r['mv']:,}주 | {r.get('t', '')} ({r['n']}번) | {r.get('before_hi', '')}초 | {r.get('ticks_below', '')}틱 | "
                      f"{r['peak_in'] * 100:.0f}% | {r['margin'] * 100:+.0f}%p | {r['nb_once']}·{r['nb_only']}/{r['nb']} |")
        L_.append('')
    sel = sorted([r for r in rows if r['gap'] > 0], key=lambda r: (-r['gap'], -r['peak_in']))
    L_ += [f"## 하루 최고값이 최고점 구역에서 나온 조합 — {len(sel)}개(차이 큰 순) · 기준을 '구역 밖 최고 ~ 구역 안 최고' 사이로 두면 딱 한 번", '',
           '| 기준 | 호가 | 쪽 | 창 | 평균 | 최소 합 | 구역 안 최고(시각·최고점까지) | 구역 밖 최고 | 차이 | 쓸 수 있는 기준 범위 |', '|' + '---|' * 10]
    for r in sel[:50]:
        L_.append(f"| {r['shares']:,}주 | {r['hv']} | {sd(r['side'])} | {r['win']}초 | {'그대로' if not r['avg'] else str(r['avg']) + '초'} | {r['mv']:,}주 | {r['peak_in'] * 100:.1f}% ({r.get('pk_t', '')} · {r.get('pk_before_hi', '')}초) | "
                  f"{r['max_out'] * 100:.1f}% | {r['gap'] * 100:.1f}%p | {r['max_out'] * 100:.1f}% 초과 ~ {r['peak_in'] * 100:.1f}% 이하 |")
    L_.append('')
    res['n_gap'] = len(sel)
    if lock:
        L_ += ['## 미리 고른 조합 — 이 날 결과', '', '| 기준 | 호가 | 쪽 | 창 | 평균 | 넘은 수 | 구역 안 | 딱 한 번 | 구역 안만 | 넘은 때 | 여유 |', '|' + '---|' * 11]
        for r in lock:
            if not r['found']: L_.append(f"| {r['shares']:,}주 | {r['hv']} | {sd(r['side'])} | {r['win']}초 | {r['avg']} | 확인 불가(세력 사건 없음) | | | | | |"); continue
            L_.append(f"| {r['shares']:,}주 | {r['hv']} | {sd(r['side'])} | {r['win']}초 | {'그대로' if not r['avg'] else str(r['avg']) + '초'} | {r['n']} | {r['n_in']} | {'예' if r['once'] else '아니오'} | {'예' if r['only'] else '아니오'} | "
                      f"{r.get('t') or r.get('first_out') or '—'} | {r['margin'] * 100:+.0f}%p |")
    open(os.path.join(A.out, 'flowonce.md'), 'w', encoding='utf-8').write('\n'.join(L_) + '\n')
    json.dump(res, open(os.path.join(A.out, 'flowonce.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('\n'.join(L_[:4]))


if __name__ == '__main__':
    main()
