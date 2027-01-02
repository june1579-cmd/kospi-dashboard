# 모의투자 연구소 — 선물 10:00 매매의 '손실 줄이기 후보' 기록(연구 S-1227L · 2026-12-27 사용자 요청
#   "10:00 모의투자중 손실이 났던 날 정리" → "피할수 있는 조건을 가능한 모든 것으로 대조 · 피하거나 최소화하거나").
#   paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다). 계산만 한다: 주문 없음, 한국투자·KRX·카카오 호출 없음, 에이전트·장부·등록 장부·지금 설정을 바꾸지 않음.
#   무엇: '10시 이후 선물' 창과 같은 날·방향·들어가는 값(10:01 시가)·비용에서, 정해 둔 조건 12개(쉬기 4 · 일찍 나오기 4 · 늦게 들어가기 4)를 썼다면 어땠을지를 날마다 적는다. 기준 = 종가까지 들고 감.
#   후보는 등록 전 18번(11-27~12-24)을 보고 규칙 5,007가지에서 미리 적은 차례(paper/research/backlog.json S-1227L 의 pre)로 고른 것이다 — 결과를 무작위로 섞어도 이만큼은 나오므로 아직 쓰지 않고 기록만 한다.
#   정의·문턱·판정 기준은 고치지 않는다. 새 후보는 가설을 backlog 에 먼저 적고 번호를 새로 받아 끝에 더한다(더한 날부터 새로 셈).
#   아는 시각: 10:00 값 = 10:00:00 앞의 마지막 기록(400초 안), 그 뒤 시각 T 의 값 = T 앞의 마지막 기록(240초 안). 신호가 나온 분의 다음 봉 시가에 한 칸 불리하게 나오거나 들어간다. 값이 없는 날은 기준대로(쉬지 않음 · 종가까지 · 그 시각에 들어감).
#   만드는 것: docs/paper/data/a10r.json(후보마다 지난 날·앞으로 쌓이는 날 성적과 판정 + 날마다 한 일) · paper/state/a10r.json(12-28 부터의 날마다 기록 — 한 번 적으면 고치지 않음).
from bisect import bisect_left
from paper import agents as A
from paper import a10lib as L
from paper.after10 import CONFIRM, TG, _cost, _day, _won
from paper.core import simulate

FWD = '2026-12-28'                                         # 앞으로 쌓이는 날의 첫날
LATE = frozenset(CONFIRM['skip'] + ['2026-12-30'])                          # 2027-01-02 사용자 승인 U-0101-4: 개장이 늦은 날(1/4 — 10:00 누적이 75분이 아니라 15분치). 20거래일 확인과 같은 목록. 날마다 기록에는 적고 화면에도 보이되 '앞으로 쌓이는 날' 성적·판정에서만 뺀다
NEED_CHG, NEED_N = 10, 40                                  # 판정에 필요한 '결과가 바뀐 날' · 거래 수
ST10, STT = 400, 240                                       # 10:00(과 그 앞) 값 · 그 뒤 시각 값을 인정하는 오래된 정도(초)
T0930, T10 = 34200, L.T_SIG
KEEP = 60                                                  # 웹판에 날짜별로 보일 최근 날 수
END = {'fut': 154500, 'sam': 153000, 'sf': 154500}
r4 = lambda v: None if v is None or v != v else round(float(v), 4)
hm = lambda t: f'{int(t) // 10000:02d}:{int(t) // 100 % 100:02d}'
MONEY = '_money'
late_tag = lambda d: {'late': 1} if d in LATE else {}           # 웹판 날짜 줄의 표시(늦은 개장 — 성적에서 뺌). 그런 날이 없으면 자료가 전과 같다


class Dy:
    """하루의 재료: 방향 s, 대상마다의 1분봉, 그날 값 읽기. tm = 결정 시각 묶음(비우면 10:00 — 10:09 는 L.TM9)"""
    def __init__(self, X, d, s, fl, tm=L.TM0):
        self.X, self.d, self.s, self.fl, self.tm = X, d, s, fl, tm; self.days = {tg: _day(X, tg, d) for tg, *_ in TG}

    def ser(self, sfx, col): return self.fl if col == 'F' else self.X.flowx(self.d, sfx, col)

    def at(self, sfx, col, T, stale):
        q = self.ser(sfx, col)
        return None if q is None or not len(q[0]) else L.sig_at(q[0], q[1], T, stale)

    def move(self, sfx, col, T0, T1, st0=ST10, st1=ST10):
        """우리 쪽 기준 변화(매도한 날은 부호를 뒤집음)"""
        a, b = self.at(sfx, col, T0, st0), self.at(sfx, col, T1, st1)
        return None if a is None or b is None else self.s * (b - a)

    def level(self, sfx, col, T):
        v = self.at(sfx, col, T, STT); return None if v is None else self.s * v

    def pl(self, tg, t):
        """시각 t(HHMMSS) 앞 마지막 봉 종가로 본 손익(% — 비용 빼기 전, 10:01 시가 기준)"""
        b = self.days[tg]; i, j = bisect_left(b.t, self.tm.tin), bisect_left(b.t, t)
        return None if j <= i or j >= len(b.t) else self.s * (float(b.c[j - 1]) / float(b.o[i]) - 1) * 100


def _prev_low(X, d, t=100000):
    """10:00(t) 앞 마지막 선물 값이 전날 저가보다 얼마나 위인가(%) — 거래가 가장 많은 월물끼리, 전날과 월물이 다르면 None"""
    def f(x):
        g = X.B['fut'].get(x)
        if g is None or not len(g): return None
        c = g.groupby('code')['v'].sum().idxmax(); return c, g[g['code'] == c].sort_values('t')
    p = X.prev.get(d); a, b = f(d), (f(p) if p else None)
    if a is None or b is None or a[0] != b[0]: return None
    q = a[1][a[1]['t'] < t]
    return None if len(q) < 30 else (float(q['c'].iloc[-1]) / float(b[1]['l'].min()) - 1) * 100


# ── 후보: (번호, 방법, 이름, 함수) — 함수는 (하루, 대상) → (한 일, 시각, 본 값). 한 일: 0 기준대로 · 'r' 쉼 · 'x' 일찍 나옴 · 'e' 늦게 들어감 · None 값이 없어 기준대로
def rest(fv, cond):
    def f(D, tg):
        v = fv(D)
        return (None, None, None) if v is None else (('r', None, v) if cond(v) else (0, None, v))
    return f


def leave(sfx, col, T, t_out, loss=False):
    """T 까지 그 투자자가 10시보다 반대로 갔으면(loss 면 손실일 때만) t_out 봉 시가에 나옴"""
    def f(D, tg):
        v = D.move(sfx, col, D.tm.sig, D.tm.sec(T), ST10, STT)
        if v is None: return None, None, None
        p = D.pl(tg, D.tm.t(int(L.hms(T)))) if loss else None
        if loss and p is None: return None, None, v
        return ('x', D.tm.t(t_out), v) if v < 0 and (not loss or p < 0) else (0, None, v)
    return f


def leave_pl(t, x):
    def f(D, tg):
        q = D.tm.t(t); p = D.pl(tg, q); return (None, None, None) if p is None else (('x', q, p) if p < x else (0, None, p))
    return f


def late(fv, t_in):
    """값이 우리 쪽이면 t_in 봉 시가에 들어가고 아니면 쉼(값이 없으면 확인 없이 그 시각에 들어감)"""
    def f(D, tg):
        v = fv(D); return ('e', max(D.tm.tin, D.tm.t(t_in)), v) if v is None or v > 0 else ('r', None, v)
    return f


S = 60
CANDS = [
    ('쉬1', '그날 쉬기', '10시 선물 값이 전날 저가에서 이미 2.2% 넘게 올라 있으면 매수를 쉼 (매도하는 날은 전날 저가보다 2.2% 넘게 내려가 있으면)', '%', rest(lambda D: (lambda v: None if v is None else D.s * v)(_prev_low(D.X, D.d, D.tm.t(100000))), lambda v: v > 2.2)),
    ('쉬2', '그날 쉬기', '09:30~10:00 에 연기금이 코스피를 우리 쪽으로 590억 넘게 매매했으면 쉼', '억원', rest(lambda D: D.move(MONEY, 'kospi_연기금', D.tm.sec(T0930), D.tm.sec(T10)), lambda v: v > 590)),
    ('쉬3', '그날 쉬기', '09:30~10:00 에 개인이 코스피를 우리 반대쪽으로 780억 넘게 매매했으면 쉼', '억원', rest(lambda D: D.move(MONEY, 'kospi_개인', D.tm.sec(T0930), D.tm.sec(T10)), lambda v: v < -780)),
    ('쉬4', '그날 쉬기', '09:30~10:00 에 넥스트레이드 코스피 프로그램이 우리 쪽으로 440억 넘게 매매했으면 쉼', '억원', rest(lambda D: D.move(MONEY, 'prog_kospi_nxt', D.tm.sec(T0930), D.tm.sec(T10)), lambda v: v > 440)),
    ('나1', '일찍 나오기', '10:20 에 개인의 코스피 누적이 10시보다 우리 반대쪽이면 나오기', '억원', leave(MONEY, 'kospi_개인', 620 * S, 102100)),
    ('나2', '일찍 나오기', '12:00 에 손익이 +0.3% 아래면 나오기', '%', leave_pl(120000, 0.3)),
    ('나3', '일찍 나오기', '10:20 에 외국인 선물 누적이 10시보다 우리 반대쪽이고 손실이면 나오기', '계약', leave('', 'F', 620 * S, 102100, loss=True)),
    ('나4', '일찍 나오기', '10:10 에 투신·사모의 코스닥 누적이 10시보다 우리 반대쪽이면 나오기', '억원', leave(MONEY, 'kosdaq_투신·사모', 610 * S, 101100)),
    ('늦1', '늦게 들어가기', '10:05 에 개인의 코스피 누적이 우리 쪽일 때만 10:06 에 들어가기', '억원', late(lambda D: D.level(MONEY, 'kospi_개인', D.tm.sec(605 * S)), 100600)),
    ('늦2', '늦게 들어가기', '10:10 까지 투신·사모가 코스닥을 우리 쪽으로 더 매매했을 때만 10:11 에 들어가기', '억원', late(lambda D: D.move(MONEY, 'kosdaq_투신·사모', D.tm.sig, D.tm.sec(610 * S), ST10, STT), 101100)),
    ('늦3', '늦게 들어가기', '10:05 에 연기금의 코스닥 누적이 우리 쪽일 때만 10:06 에 들어가기', '억원', late(lambda D: D.level(MONEY, 'kosdaq_연기금', D.tm.sec(605 * S)), 100600)),
    ('늦4', '늦게 들어가기', '10:15 에 프로그램 차익 누적이 우리 쪽일 때만 10:16 에 들어가기', '백만원', late(lambda D: D.level('_prog', 'arbt_smtn_ntby_tr_pbmn', D.tm.sec(615 * S)), 101600)),
]
REFS = [('참고1', '참고', '꺾임 1.5% (지금 있는 나오는 법)', 'pull'), ('참고2', '참고', '외국인 반대 700계약 (지금 있는 나오는 법)', 'back'), ('참고3', '참고', '손절 1.2% (들어간 값에서 1.2% 불리해지면 바로)', 'stop')]
# 고를 때 본 우연의 정도(GitHub 계산 paper-research-loss10, 2026-12-27): 그 후보의 기록만 날짜를 바꿔 끼웠을 때 이만큼 좋아질 비율 — 쉬기는 손실·이긴 날을 섞었을 때 가장 좋은 규칙이 이만큼 되는 비율
STUDY = dict(id='S-1227L', rules=5007, met=142, rest=dict(got=95, chance=73.9, p=0.19), exit=dict(got=6, chance=11.6, p=0.76), late=dict(got=6, chance=6.7, p=0.46), feats=304, feats05=5, feats05_exp=15)


def _res(day, tg, s, t_in, t_out, mult):
    r = simulate(day, s, t_in, t_out); return None if r is None else [r4(r['net']), _won(day, r, s, mult)]


def _stop(day, tg, s, pct, mult):
    """들어간 값(10:01 시가)에서 pct % 불리한 값에 닿으면 그 값(봉이 이미 넘어 시작했으면 그 시가)에 한 칸 불리하게 나옴. 안 닿으면 종가까지"""
    i = bisect_left(day.t, L.T_IN); j_end = bisect_left(day.t, END[tg]); raw = float(day.o[i]); lim = raw * (1 - s * pct / 100)
    for j in range(i, min(j_end, len(day.t))):
        lo = float(day.l[j]) if s > 0 else float(day.h[j])
        if s * (lo - lim) <= 0:
            o_ = float(day.o[j]); out = o_ if s * (o_ - lim) < 0 else lim; a, b = raw + s * day.slip(raw), out - s * day.slip(out); cc = _cost(day)
            return [r4(s * (b / a - 1) * 100 - cc['fee_pct'] * 2 - cc['sell_tax_pct']), _won(day, dict(px_in=a, px_out=b), s, mult)], hm(day.t[j])
    return _res(day, tg, s, L.T_IN, END[tg], mult), None


def one_day(X, d):
    """그날의 기록(거래가 없던 날은 None): 방향 · 기준(종가까지) · 후보와 참고마다 한 일과 결과"""
    fl, sub = A.a10_flow(X, d)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], stale=L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; D = Dy(X, d, s, fl); base, use = {}, []
    for tg, nm, mult, unit in TG:
        if tg == 'sam' and s < 0: continue                 # 삼성전자 현물은 매수하는 날만
        b = D.days[tg]; q = None if b is None else _res(b, tg, s, L.T_IN, END[tg], mult)
        if q is not None: base[tg] = q; use.append((tg, mult))
    if 'fut' not in base: return None
    c = {}
    for cid, m, nm, unit, fn in CANDS:
        e = {}
        for tg, mult in use:
            a, t, v = fn(D, tg); n = base[tg]
            if a == 'r': n = None
            elif a == 'x': n = _res(D.days[tg], tg, s, L.T_IN, t, mult) or base[tg]
            elif a == 'e': n = _res(D.days[tg], tg, s, t, END[tg], mult)
            e[tg] = n
            if tg == 'fut': e.update(a=a, t=hm(t) if t else None, v=None if v is None else round(float(v), 2))
        c[cid] = e
    for cid, m, nm, how in REFS:
        e = dict(a=0, t=None, v=None)
        for tg, mult in use:
            if how == 'stop': n, t = _stop(D.days[tg], tg, s, 1.2, mult)
            else:
                pl = A.a10_plan_day(D.days[tg], fl, tg, how, L.PULL0 if how == 'pull' else L.BACK0, sub); t = None if pl is None or pl['a10']['why'] == 'close' else hm(pl['t_out'])
                n = base[tg] if t is None else (_res(D.days[tg], tg, s, L.T_IN, pl['t_out'], mult) or base[tg])
            e[tg] = n
            if tg == 'fut' and t: e.update(a='x', t=t)
        c[cid] = e
    w = D.move('', 'F', T10, 615 * S, ST10, STT)           # 지켜보는 차이: 10:00 → 10:15 외국인 선물 누적의 변화(우리 쪽 기준, 계약)
    return dict(v0=int(round(v0)), side=s, **({'sub': 1} if sub else {}), f15=None if w is None else int(round(w)), b=base, c=c)


def stat(rows):
    """[(순수익 %, 원) 또는 None(쉼)] → 거래 수 · 이긴 수 · 진 수 · 손실 합계 · 전체 합계 · 가장 나쁜 거래 · 원"""
    x = [r for r in rows if r is not None]; n = [r[0] for r in x]
    return dict(n=len(n), win=sum(v > 0 for v in n), loss=sum(v < 0 for v in n), lsum=r4(sum(v for v in n if v < 0)), sum=r4(sum(n)), worst=r4(min(n)) if n else None, won=int(sum(r[1] for r in x)))


def score(days, ds, cid, tg):
    """기준과 견준 성적: 후보 · 기준 · 결과가 바뀐 날 수 · 피한 손실 · 잃은 이김 · 차이"""
    q = [(days[d]['b'][tg], days[d]['c'][cid][tg]) for d in ds if tg in days[d]['b'] and cid in days[d]['c'] and tg in days[d]['c'][cid]]
    a, b = stat([x[1] for x in q]), stat([x[0] for x in q])
    a.update(chg=sum(1 for g, z in q if z is None or abs(z[0] - g[0]) > 1e-9), avoid=sum(1 for g, z in q if g[0] < 0 and (z is None or z[0] >= 0)), miss=sum(1 for g, z in q if g[0] > 0 and (z is None or z[0] <= 0)),
             dl=r4((a['lsum'] or 0) - (b['lsum'] or 0)), ds=r4((a['sum'] or 0) - (b['sum'] or 0)), base=b)
    return a


def watch(days, ds):
    """지켜보는 차이(판정 없음): 10:15 에 외국인 선물 누적이 10시보다 우리 반대쪽이던 날 — 손실 난 날과 이긴 날에 각각 며칠인가"""
    q = [(days[d]['b']['fut'][0], days[d]['f15']) for d in ds if days[d].get('f15') is not None]
    return dict(loss=[sum(1 for n, v in q if n < 0 and v < 0), sum(1 for n, v in q if n < 0)], win=[sum(1 for n, v in q if n > 0 and v < 0), sum(1 for n, v in q if n > 0)])


def verdict(f):
    """미리 적은 판정(S-1227L): 바뀐 날 10일 · 거래 40번이 쌓인 뒤 손실 합계가 줄고 전체 합계가 줄지 않으면 '쓸 만함', 아니면 '미달'"""
    if f['chg'] < NEED_CHG or f['base']['n'] < NEED_N: return '쌓는 중'
    return '쓸 만함' if f['dl'] > 0 and f['ds'] >= 0 else '미달'


def build(X, dates, now, state=None):
    """(웹판 자료, 새 기록). state = paper/state/a10r.json 의 내용. 12-28 부터의 날은 처음 계산한 기록을 그대로 둔다(뒤에 자료가 고쳐져도 안 바뀜)."""
    state = dict(state or {}); frozen = dict(state.get('days') or {}); days = {}; redo = 0; stamp = now.strftime('%Y-%m-%d %H:%M')
    for d in [x for x in dates if x >= A.A10_FROM]:
        r = one_day(X, d)
        if d >= FWD and d in frozen:
            if r is None or any(r['b'].get(tg) != frozen[d]['b'].get(tg) for tg in frozen[d]['b']) or any(r['c'].get(k) != v for k, v in frozen[d]['c'].items() if k in r['c']): redo += 1
            r = {k: v for k, v in frozen[d].items() if k != 'at'}
        elif r is not None and d >= FWD: frozen[d] = dict(r, at=stamp)
        if r is not None: days[d] = r
    past, fwd = [d for d in sorted(days) if d < FWD], [d for d in sorted(days) if d >= FWD and d not in LATE]; tgs = [t[0] for t in TG]
    def item(cid, m, nm, ref):
        it = dict(id=cid, m=m, nm=nm, past={tg: score(days, past, cid, tg) for tg in tgs}, fwd={tg: score(days, fwd, cid, tg) for tg in tgs})
        it['na'] = [sum(1 for d in ds if days[d]['c'].get(cid, {}).get('a', 0) is None or (m == '늦게 들어가기' and days[d]['c'].get(cid, {}).get('a') == 'e' and days[d]['c'][cid].get('v') is None)) for ds in (past, fwd)]
        it['verdict'] = None if ref else verdict(it['fwd']['fut']); return it
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), study=STUDY, fwd_from=FWD, need=dict(chg=NEED_CHG, n=NEED_N), n=dict(past=len(past), fwd=len(fwd)), past=[past[0], past[-1]] if past else None,
               base=dict(past={tg: stat([days[d]['b'].get(tg) for d in past]) for tg in tgs}, fwd={tg: stat([days[d]['b'].get(tg) for d in fwd]) for tg in tgs}),
               cands=[dict(item(c, m, nm, False), unit=u) for c, m, nm, u, _ in CANDS], refs=[item(c, m, nm, True) for c, m, nm, _ in REFS],
               watch=dict(nm='10:15 에 외국인 선물 누적이 10시보다 우리 반대쪽인 날', past=watch(days, past), fwd=watch(days, fwd), pfam=0.39),
               days=[dict(d=d, live=int(d >= FWD), **late_tag(d), **days[d]) for d in sorted(days)[-KEEP:]], redo=redo,
               notes=['후보는 지난 18일을 보고 고른 것이라 지난 날 성적은 좋게 나오게 되어 있습니다. 결과를 무작위로 섞어도 비슷하게 나오는 정도라 아직 거래에 쓰지 않고, 앞으로 쌓이는 날로만 판정합니다.',
                      '기준은 10:01 에 들어가 종가까지 들고 가는 것입니다. 값이 없는 날(기록이 빈 날)은 기준대로 한 것으로 셉니다.'])
    return doc, dict(study='S-1227L', note='선물 10:00 손실 줄이기 후보의 날마다 기록 — 한 번 적으면 고치지 않음(paper/a10r.py)', days=frozen)


def summary(doc):
    b = doc['base']; out = [f"  기준(선물 종가까지): 지난 날 {b['past']['fut']['n']}번 합계 {b['past']['fut']['sum']} 손실 {b['past']['fut']['lsum']} · 앞으로 {b['fwd']['fut']['n']}번 합계 {b['fwd']['fut']['sum']} 손실 {b['fwd']['fut']['lsum']}"]
    for it in doc['cands'] + doc['refs']:
        p, f = it['past']['fut'], it['fwd']['fut']; out.append(f"  {it['id']} {it['nm'][:40]} | 지난 날 바뀐 날 {p['chg']} 손실 {p['lsum']} 합계 {p['sum']} | 앞으로 바뀐 날 {f['chg']}/{f['base']['n']} 손실 {f['lsum']} 합계 {f['sum']} | {it['verdict'] or '참고'}")
    return out
