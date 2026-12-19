"""R-49(2026-12-19): R-48 을 12년 일별 사전 시험으로 다시. 입력 = 시험 가지 paper-lab-1219 의 long.py 덤프(/tmp/paper_long.json, paper-try 50488597229).
판정(계산 전, backlog R-49 pre): ETF·처음 설정·10거래일 창·5건·합계>0 고정. 짝 = 이웃한 두 창 가운데 뒤 창도 5건 이상.
(a) 짝 300+ 차이 <5%p → 12년에서도 약한 거름망 (b) 짝 300+ 차이 ≥10%p → 예측력 있음 (c) 그 밖 → 모름."""
import json, sys, random, statistics as st
L = json.load(open(sys.argv[1]))
cal = [d for d, _, _ in L['dump_base']['long']]
mk = {d: g for d, _, g in L['dump_base']['long']}
WIN = [cal[i:i + 10] for i in range(0, len(cal) - 9, 10)]
def wins(tr):
    m = {}
    for d, _, net in tr: m[d] = m.get(d, 0) + net
    out = []
    for ds in WIN:
        v = [m[d] for d in ds if d in m]; out.append((len(v), sum(v)))
    return out
fill = lambda w: w[0] >= 5 and w[1] > 0
def persist(series, n2min=5, cond=None):
    pp = [0, 0]; fp = [0, 0]; rows = []
    for W in series:
        for i in range(len(W) - 1):
            (n1, s1), (n2, s2) = W[i], W[i + 1]
            if n2 < n2min: continue
            if cond and not cond(i): continue
            f = fill(W[i]); rows.append((i, f, s2 > 0))
            if f: pp[0] += s2 > 0; pp[1] += 1
            else: fp[0] += s2 > 0; fp[1] += 1
    r1 = pp[0] / pp[1] * 100 if pp[1] else None; r0 = fp[0] / fp[1] * 100 if fp[1] else None
    return dict(after_fill=f'{pp[0]}/{pp[1]}', after_fill_rate=None if r1 is None else round(r1, 1), after_nofill=f'{fp[0]}/{fp[1]}', after_nofill_rate=None if r0 is None else round(r0, 1),
                diff_pp=None if r1 is None or r0 is None else round(r1 - r0, 1), pairs=pp[1] + fp[1]), rows
def boot(rows, B=2000, seed=49):                 # 창 번호로 묶어 다시 뽑기(같은 창의 에이전트들은 같은 시장)
    by = {}
    for i, f, y in rows: by.setdefault(i, []).append((f, y))
    keys = list(by); rnd = random.Random(seed); ds = []
    for _ in range(B):
        a = [0, 0]; b = [0, 0]
        for k in (rnd.choice(keys) for _ in keys):
            for f, y in by[k]:
                if f: a[0] += y; a[1] += 1
                else: b[0] += y; b[1] += 1
        if a[1] and b[1]: ds.append(a[0] / a[1] * 100 - b[0] / b[1] * 100)
    ds.sort(); return [round(ds[int(len(ds) * .025)], 1), round(ds[int(len(ds) * .975)], 1)]
res = dict(cal=[cal[0], cal[-1], len(cal)], windows=len(WIN))
# (1) 견줄 대상 채움 비율
res['noskill'] = {}
for nm in ('long', 'short'):
    W = wins([[d, 0, n] for d, n, _ in L['dump_base'][nm]]); ok = sum(map(fill, W))
    res['noskill'][nm] = dict(windows=len(W), fill=ok, rate=round(ok / len(W) * 100, 1))
    res['noskill'][nm]['persist'] = persist([W])[0]
for nm in ('long', 'short'):
    W = wins([[d, 0, n] for d, n in L['dump_base_fut'][nm]]); ok = sum(map(fill, W))
    res['noskill']['fut_' + nm] = dict(windows=len(W), fill=ok, rate=round(ok / len(W) * 100, 1), persist=persist([W])[0])
# (2) 지속성 — 11개 처음 설정(ETF)
ag = [a for a in L['agents'] if a.get('dump')]
SE = [wins(a['dump']['etf']) for a in ag]; SF = [wins(a['dump']['fut']) for a in ag]
res['persist_etf'], rows = persist(SE); res['persist_etf']['ci95'] = boot(rows)
# 판정 밖
res['persist_fut'], rows_f = persist(SF); res['persist_fut']['ci95'] = boot(rows_f)
res['persist_etf_r48style'] = persist(SE, n2min=1)[0]
sd = [st.pstdev([mk[d] for d in ds]) for ds in WIN]; med = st.median(sd)
res['vol_median_sd'] = round(med, 3)
res['persist_etf_lowvol'] = persist(SE, cond=lambda i: sd[i] < med)[0]
res['persist_etf_highvol'] = persist(SE, cond=lambda i: sd[i] >= med)[0]
res['per_agent'] = {}
for a, W, WF in zip(ag, SE, SF):
    n5 = [w for w in W if w[0] >= 5]; ok = sum(map(fill, W))
    tr = [x[2] for x in a['dump']['etf']]
    res['per_agent'][a['id']] = dict(trades=len(tr), mean=round(st.mean(tr), 3), sd=round(st.pstdev(tr), 3), windows_ge5=len(n5), fill=ok,
                                     fill_rate_ge5=round(ok / len(n5) * 100, 1) if n5 else None, persist=persist([W])[0],
                                     fut_fill_rate_ge5=round(sum(map(fill, WF)) / max(1, sum(1 for w in WF if w[0] >= 5)) * 100, 1))
# 채움 비율 ↔ 거래당 평균(12년) 순위 상관
xs = [(v['mean'], v['fill_rate_ge5']) for v in res['per_agent'].values() if v['fill_rate_ge5'] is not None]
def rank(v): s = sorted(range(len(v)), key=lambda i: v[i]); r = [0] * len(v); [r.__setitem__(j, i) for i, j in enumerate(s)]; return r
ra, rb = rank([x[0] for x in xs]), rank([x[1] for x in xs]); n = len(xs)
res['spearman_mean_vs_fill'] = round(1 - 6 * sum((p - q) ** 2 for p, q in zip(ra, rb)) / (n * (n * n - 1)), 2)
json.dump(res, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
