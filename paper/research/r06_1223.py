"""R-06(2026-12-23): 두 다리 거래(종목 매수 + 같은 시각 코스피200 선물 매도)를 만들 가치가 있는가.
입력 = 시험 가지 paper-lab-1223 의 vs_k200 덤프(paper-try 묶음의 full/vs_dump.json). 저장소 코드는 쓰지 않고 덤프만 읽는다.
판정(계산 전, backlog R-06 pre_1223):
 (a) 뒤 구간 30건+ 에서 두 다리 평균>0 · 날 단위 t>2 (β=1 과 β=앞 구간 추정 둘 다) 인 에이전트가 하나라도 → 엔진 설계 진행
 (b) 네 에이전트 모두 두 β 에서 날 단위 t<1 → 보류  (c) 그 밖 → 관찰.  fo_stk 는 고른 기간이라 표시만.
 H2: stocks 앞 구간 β<0.6 이고 β 맞춘 실전 초과가 1:1 초과의 절반 미만이면 '베타 탓'.
쓰는 법: python3 r06_1223.py vs_dump.json > r06_1223.json"""
import json, sys, math, statistics as st

D = json.load(open(sys.argv[1]))


def t_of(x):
    if len(x) < 3: return None
    s = st.stdev(x)
    return round(st.mean(x) / (s / math.sqrt(len(x))), 2) if s > 0 else None


def day_t(rows, f):
    by = {}
    for r in rows: by.setdefault(r[0], []).append(f(r))
    v = [st.mean(x) for x in by.values()]
    return t_of(v), len(v)


def beta(xs, ys):
    if len(xs) < 10: return None
    mx, my = st.mean(xs), st.mean(ys)
    vx = sum((a - mx) ** 2 for a in xs)
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / vx if vx > 0 else None


def summ(rows, f):
    if not rows: return dict(n=0)
    x = [f(r) for r in rows]
    dt, nd = day_t(rows, f)
    ex1 = sum(x) - max(x, key=abs) if len(x) > 1 else None
    return dict(n=len(x), days=nd, mean=round(st.mean(x), 3), sum=round(sum(x), 2), t=t_of(x), t_day=dt,
                hit=round(100 * sum(v > 0 for v in x) / len(x), 1), sum_ex1=None if ex1 is None else round(ex1, 2))


out = {}
for aid, A in D.items():
    cut = A['cut'] or '9999'
    rep = [r for r in A['rep'] if r[8]]                 # 선물 짝이 있는 거래만
    fr = [r for r in rep if r[0] < cut]; te = [r for r in rep if r[0] >= cut]
    b_fr = beta([r[8][0] for r in fr], [r[4] for r in fr])
    b_te = beta([r[8][0] for r in te], [r[4] for r in te])
    b_all = beta([r[8][0] for r in rep], [r[4] for r in rep])
    bb = b_fr if b_fr is not None else 1.0
    own = lambda r: r[6]
    h1 = lambda r: r[6] - r[8][0] - r[8][1]
    hb = lambda r: r[6] - bb * r[8][0] - abs(bb) * r[8][1]
    k1 = lambda r: r[6] - r[7] if r[7] is not None else None
    lv = [r for r in A['live'] if r[7]]
    lown = lambda r: r[6]
    lh1 = lambda r: r[6] - r[7][0] - r[7][1]
    lhb = lambda r: r[6] - bb * r[7][0] - abs(bb) * r[7][1]
    lb = beta([r[7][0] for r in lv], [r[4] for r in lv if r[4] is not None]) if all(r[4] is not None for r in lv) else None
    out[aid] = dict(cut=cut, n_rep=len(A['rep']), n_pair=len(rep),
                    beta=dict(front=None if b_fr is None else round(b_fr, 2), test=None if b_te is None else round(b_te, 2), all=None if b_all is None else round(b_all, 2), live=None if lb is None else round(lb, 2), used=round(bb, 2)),
                    fut_gross_mean=dict(front=round(st.mean([r[8][0] for r in fr]), 3) if fr else None, test=round(st.mean([r[8][0] for r in te]), 3) if te else None),
                    test=dict(own=summ(te, own), hedge_b1=summ(te, h1), hedge_bf=summ(te, hb), vs_k200=summ([r for r in te if r[7] is not None], k1)),
                    front=dict(own=summ(fr, own), hedge_b1=summ(fr, h1), hedge_bf=summ(fr, hb)),
                    live=dict(own=summ(lv, lown), hedge_b1=summ(lv, lh1), hedge_bf=summ(lv, lhb), n_live_rows=len(A['live'])))


def verdict():
    elig = [a for a in ('theme', 'stocks', 'stockpat') if a in out]
    hit = [a for a in elig if all((out[a]['test'][k]['n'] >= 30 and out[a]['test'][k]['mean'] > 0 and (out[a]['test'][k]['t_day'] or 0) > 2) for k in ('hedge_b1', 'hedge_bf'))]
    if hit: return 'a', hit
    allfo = elig + (['fo_stk'] if 'fo_stk' in out else [])
    if all(abs(out[a]['test'][k]['t_day'] or 0) < 1 or (out[a]['test'][k]['t_day'] or 0) < 1 for a in allfo for k in ('hedge_b1', 'hedge_bf')): return 'b', []
    return 'c', []


v, who = verdict()
H2 = None
if 'stocks' in out:
    s = out['stocks']; ex1 = s['live']['own']
    l1 = s['live']['hedge_b1']; lb = s['live']['hedge_bf']
    H2 = dict(beta_front=s['beta']['front'], live_hedge_b1=l1.get('mean'), live_hedge_bf=lb.get('mean'),
              beta_low=(s['beta']['front'] is not None and s['beta']['front'] < 0.6),
              shrink=(l1.get('mean') is not None and lb.get('mean') is not None and l1['mean'] > 0 and lb['mean'] < 0.5 * l1['mean']))
    H2['verdict'] = '베타 탓' if H2['beta_low'] and H2['shrink'] else '베타 탓 아님(또는 모름)'
print(json.dumps(dict(verdict=v, who=who, H2=H2, agents=out), ensure_ascii=False, indent=1))
