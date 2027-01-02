# 모의투자 연구소 — 선물 10:00 매매의 1위 조합에 조건 하나 더하기(연구 S-1229C · 2026-12-29 사용자 요청
#   "10:15에 외국인 누적이 10시보다 반대쪽 · 09:30~10:00에 개인이 반대쪽으로 780억 넘게 매매했으면 쉬기 · 10:05에 개인이 우리 쪽일 때만 들어가기 · 10:20에 외국인 누적이 10시보다 반대쪽이고 손실이면 나오기
#    · 10:20에 개인 코스피 누적이 10시보다 반대쪽이면 나오기 / 위 내용 근거 조사 / 28일까지 수익성 비교 1위 조건에 추가도 진행").
#   paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다). 계산만 한다: 주문 없음, 한국투자·KRX·카카오 호출 없음, 에이전트·장부·등록 장부·지금 설정을 바꾸지 않음.
#   무엇: 대상(코스피200 선물 · 삼성전자 · 삼성전자 주식선물)마다 S-1227M 의 1위 조합에 조건을 하나씩 더했다면, 그리고 그 조건만 썼다면 어땠을지를 날마다 적는다. 체결·차례·비용은 paper/a10c.trade 그대로.
#   정의·판정 기준은 2026-12-29 장이 열리기 전에 적었다(paper/research/backlog.json S-1229C 의 pre) — 고치지 않는다. 앞으로의 기록은 12-29 부터이고, 12-28 까지는 조건을 고르는 데 쓴 날이라 지난 자료로만 보인다.
#   만드는 것: docs/paper/data/a10r.json 의 add. 12-29 부터의 날은 처음 적은 것을 그대로 둔다(앞 계산의 add 에서 이어받음).
#   2026-12-29 연구 S-1229D(사용자 요청 "10:09 으로도 비교 분석"): 10:09 결정(모든 시각을 9분 뒤로)의 같은 기록 add9(build9, 12-30 부터)와, 두 시각을 견준 고정 결과 cross(paper/research/x1009_1229.json)를 함께 담는다. 10:00 쪽 정의·기록은 그대로.
import json, os
from paper import agents as A
from paper import a10c as C
from paper import a10lib as L
from paper import a10r as R
from paper.after10 import TG

FWD = '2026-12-29'                                         # 앞으로 쌓이는 날의 첫날
FWD9 = '2026-12-30'                                        # 10:09 결정으로 셈한 기록의 첫날(S-1229D)
CROSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'research', 'x1009_1229.json')
KEEP = 60                                                  # 웹판에 날짜별로 보일 최근 날 수
IDS = ['나3', '나1', '쉬3', '늦1', '나5', '늦5']              # 보이는 차례
NM = {'나3': ('10:20 에 외국인 선물이 10시보다 반대쪽이고 손실이면 나오기', '10:20 외국인 반대·손실'), '나1': ('10:20 에 개인 코스피가 10시보다 반대쪽이면 나오기', '10:20 개인 반대'),
      '쉬3': ('09:30~10:00 에 개인이 반대쪽으로 780억 넘게 매매했으면 쉬기', '개인 780억 반대면 쉼'), '늦1': ('10:05 에 개인 누적이 우리 쪽일 때만 10:06 에 들어가기', '10:05 개인 우리 쪽만'),
      '나5': ('10:15 에 외국인 선물이 10시보다 반대쪽이면 나오기', '10:15 외국인 반대면 나옴'), '늦5': ('10:15 에 외국인 선물이 반대쪽이 아닐 때만 10:16 에 들어가기', '10:15 외국인 보고 들어감')}
# 근거 검사(2026-12-29, GitHub 계산 52400221376 · 52400968160 — 코스피200 선물 11-27~12-28). a = 걸린 날과 안 걸린 날의 '그 시각부터 종가까지 우리 쪽 수익' 차이(%p) · p = 날을 섞었을 때 이만큼 벌어질 확률 ·
#   near = 시각(금액)을 한 칸씩 옮겨도 종가까지보다 합계가 큰 수 · w60 · wend = 같은 뜻의 조건을 09:30~14:30 의 5분마다 만들었을 때 걸린 때 − 안 걸린 때(괄호 = 날을 통째로 다시 뽑은 95% 범위)
PROOF = [dict(id='쉬3', nm='09:30~10:00 개인 780억 넘게 반대', a=-2.84, p='0.4%', near='21개 중 21', w60='−0.26 (−0.57~−0.06)', wend='−1.01 (−1.93~−0.32)', v='근거 있음'),
         dict(id='늦1', nm='10:05 개인 누적이 우리 쪽일 때만', a=-2.52, p='2.6%', near='20개 중 19', w60='−0.46 (−0.86~+0.03)', wend='−1.66 (−3.37~−0.28)', v='근거 약함'),
         dict(id='나1', nm='10:20 개인이 10시보다 반대쪽', a=-2.48, p='0.9%', near='39개 중 37', w60='−0.11 (−0.33~+0.12)', wend='−0.62 (−1.16~−0.11)', v='근거 약함'),
         dict(id='나3', nm='10:20 외국인 선물 반대쪽이고 손실', a=-2.42, p='0.7%', near='39개 중 8', w60='+0.05 (−0.17~+0.29)', wend='+0.17 (−0.26~+0.63)', v='근거 약함'),
         dict(id='나5', nm='10:15 외국인 선물이 10시보다 반대쪽', a=-0.94, p='21%', near='39개 중 0', w60='+0.04 (−0.16~+0.30)', wend='+0.16 (−0.30~+0.73)', v='근거 없음')]
V = {q['id']: q['v'] for q in PROOF}; V['늦5'] = V['나5']
SUM = ['12/28 까지 세 대상 모두에서 1위 조합보다 합계가 는 것은 「10:20 외국인 반대·손실이면 나오기」 하나이고, 늘어난 몫은 모두 12/28 하루에서 나왔습니다.',
       '「개인 780억 반대면 쉬기」는 근거가 가장 뚜렷하고 선물에서는 손실 난 날이 없었지만, 이긴 날까지 쉬어 선물·주식선물의 합계는 줄었습니다.', '「10:15 외국인 반대」는 손실 난 6일에 모두 나타났지만 가장 크게 번 12/4 에도 나타나 선물·주식선물의 합계가 크게 줄었습니다.']
NOTES = ['판단 기준(계산 전에 정함): 우연 확률 5% 아래 · 옮긴 이웃의 80% 이상이 종가까지보다 나음 · 하루 전체로 넓혀도 95% 범위가 0 을 넘지 않음(60분 뒤와 장 끝 모두). 셋 다면 근거 있음, 하나나 둘이면 약함, 없으면 근거 없음.',
         '네 조건(10:15 외국인 반대를 뺀 나머지)은 같은 날들에서 5,007가지 가운데 고른 것이라 우연 확률이 실제보다 좋게 나옵니다. 고르는 과정까지 넣으면 쉬기 19% · 나오기 76% · 늦게 들어가기 46% 입니다.',
         '개인 조건이 통한 까닭: 개인은 값과 반대로 매매합니다(2015년부터 2,942일, 코스피 등락과의 상관 −0.64). 개인이 반대쪽에 크게 서 있던 날은 대개 값이 전날 종가부터 이미 우리 쪽으로 많이 와 있었습니다(최근 15일 상관 −0.79). 다만 그 거리만으로는 지난 258일에서 뒤의 값을 가르지 못했습니다(상관 0.00).',
         '개인 코스피 기록이 없는 날(11/27 · 12/2 · 12/3 · 12/22)은 조건을 보지 못해 1위 조합 그대로 셉니다.']

SUM9 = ['12/28 까지 1위 조합은 10:09 에서도 세 대상 모두 종가까지보다 합계가 크고 손실이 적었습니다. 다만 결정 시각을 1분씩 옮기면 선물은 10:11~10:19 에서 종가까지보다 합계가 작아 「일부만 확인」입니다.',
        '1위 조합에 더했을 때 세 대상의 합계가 모두 는 조건은 10:09 에서는 없습니다. 10:00 에서 셋 다 늘었던 「10:20 외국인 반대·손실」(여기서는 10:29)은 10:09 에서 셋 다 줄었습니다.',
        '「개인 780억 반대면 쉬기」를 혼자 쓰면 10:00 과 10:09 모두, 또 10:00~10:30 의 31개 결정 시각 모두에서 세 대상의 합계가 늘고 손실이 줄었습니다.']
NOTES9 = ['10:09 는 10:00 규칙의 모든 시각을 9분 뒤로 옮긴 것입니다(10:20 에 보던 것은 10:29 에, 09:30~10:00 의 매매는 09:39~10:09 의 매매로, 12:00 의 손익은 12:09 의 손익으로). 금액·계약 수·% 문턱은 그대로입니다.',
          '같은 날들의 거의 같은 값을 쓰므로 10:09 에서 되풀이된 것은 독립된 증거가 아니라, 시각을 조금 옮겨도 무너지지 않는지를 본 것입니다. 정의와 기준은 계산하기 전에 적어 두었고 12/30 거래부터 날마다 새로 기록합니다.',
          NOTES[0], NOTES[3]]


def add(c, k): return dict(c, rest=c['rest'] + ([k] if k[0] == '쉬' else []), late=c['late'] + ([k] if k[0] == '늦' else []), out=c['out'] + ([k] if k[0] == '나' else []))
def plus(tg, k): return add(C.COMBOS[tg][0], k)


def one_day(X, d, tm=L.TM0):
    """그날의 기록(거래가 없던 날은 None): 대상 → b 종가까지 · t 1위 조합 · o 조건 하나만 · p 1위 조합 + 조건 하나. 칸의 꼴은 a10c.trade 와 같음"""
    fl, sub = A.a10_flow(X, d, tm.sig)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], tm.sig, L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; D = R.Dy(X, d, s, fl, tm); J = C.Judge(D, sub); r = {}
    for tg, nm, mult, unit in TG:
        if (tg == 'sam' and s < 0) or D.days[tg] is None: continue                       # 삼성전자 현물은 매수하는 날만
        b = C.trade(J, tg, mult, C.ONE | dict(cut=None))
        if b[4] is not None: r[tg] = dict(b=b, t=C.trade(J, tg, mult, C.COMBOS[tg][0]), o={k: C.trade(J, tg, mult, add(C.ONE | dict(cut=None), k)) for k in IDS}, p={k: C.trade(J, tg, mult, plus(tg, k)) for k in IDS})
    return dict(s=s, v=None if J.v15 is None else int(round(J.v15)), r=r) if 'fut' in r else None


def stat(rows, base=None):
    """[(a10c.trade 의 줄)] → 성적. base = 견줄 줄(같은 날)"""
    x = [q for q in rows if q[4] is not None]; o = R.stat([[q[4], q[5]] for q in x]); o['day'] = len(rows)
    if base is not None:
        b = R.stat([[q[4], q[5]] for q in base if q[4] is not None]); z = [(a[4], c[4]) for a, c in zip(rows, base)]
        o.update(ds=R.r4((o['sum'] or 0) - (b['sum'] or 0)), dl=R.r4((o['lsum'] or 0) - (b['lsum'] or 0)), chg=sum(1 for a, c in z if (a is None) != (c is None) or (a is not None and abs(a - c) > 1e-9)))
    return o


def verdict(f, n):
    """미리 적은 판정: 1위 조합과 결과가 다른 날 10일 · 거래 40번이 쌓인 뒤 손실 합계가 줄고 전체 합계가 줄지 않으면 '쓸 만함', 아니면 '미달'"""
    return '쌓는 중' if f['chg'] < R.NEED_CHG or n < R.NEED_N else '쓸 만함' if f['dl'] > 0 and f['ds'] >= 0 else '미달'


def build(X, dates, now, prev=None, tm=L.TM0, fwd=FWD):
    """a10r.json 의 add. prev = 앞 계산의 add(12-29 부터의 날은 거기 적힌 것을 그대로 쓴다). tm · fwd = 결정 시각 묶음과 앞으로의 기록이 시작된 날(비우면 10:00 · 12-29)"""
    old = {q['d']: q for q in (prev or {}).get('days') or [] if q['d'] >= fwd}; days = []; redo = 0
    for d in [x for x in dates if x >= A.A10_FROM]:
        r = one_day(X, d, tm)
        if d in old:
            if r is None or r['r'] != old[d]['r']: redo += 1
            r = {k: v for k, v in old[d].items() if k not in ('d', 'live', 'late')}
        if r is not None: days.append(dict(d=d, live=int(d >= fwd), **R.late_tag(d), **r))
    T = {}
    for tg, *_ in TG:
        Q = {w: [q['r'][tg] for q in days if tg in q['r'] and bool(q['live']) == w and not q.get('late')] for w in (False, True)}; g = lambda f, base=None: dict(past=stat([f(q) for q in Q[False]], None if base is None else [base(q) for q in Q[False]]), fwd=stat([f(q) for q in Q[True]], None if base is None else [base(q) for q in Q[True]]))
        T[tg] = dict(base=g(lambda q: q['b']), top=dict(g(lambda q: q['t'], lambda q: q['b']), txt=[tm.txt(p[0] if p[0][0] not in '쉬나늦' else {'쉬1': '전날 저가에서 2.2% 넘게 가 있으면 쉼', '나2': '12:00 손익 +0.3% 아래면 나옴'}.get(p[0], p[1])) for p in C.parts(C.COMBOS[tg][0], tg)]),
                     one={k: g(lambda q, k=k: q['o'][k], lambda q: q['b']) for k in IDS}, plus={k: g(lambda q, k=k: q['p'][k], lambda q: q['t']) for k in IDS})
        for k in IDS: T[tg]['plus'][k]['verdict'] = verdict(T[tg]['plus'][k]['fwd'], T[tg]['base']['fwd']['n'])
    return dict(built=now.strftime('%Y-%m-%d %H:%M KST'), study='S-1229C', fwd_from=fwd, first=days[0]['d'] if days else None, need=dict(chg=R.NEED_CHG, n=R.NEED_N), conds=[dict(id=k, nm=tm.txt(NM[k][0]), sh=tm.txt(NM[k][1]), txt=tm.txt(C.TXT[k]), proof=V[k]) for k in IDS], tg=T, days=days[-KEEP:], redo=redo, sum=SUM, proof=PROOF, notes=NOTES)


def cross():
    """10:00 과 10:09 를 견준 고정 결과(연구 S-1229D, 11-27~12-28)"""
    return json.load(open(CROSS, encoding='utf-8'))


def build9(X, dates, now, prev=None):
    """10:09 결정의 같은 기록(a10r.json 의 add9). 근거 칸은 10:09 로 다시 검사한 것(cross 의 proof)"""
    doc = build(X, dates, now, prev, L.TM9, FWD9); q = cross(); v = {p['id']: p['v'] for p in q['proof']}; v['늦5'] = v['나5']
    for c in doc['conds']: c['proof'] = v[c['id']]
    doc.update(study='S-1229D', tm=R.hm(L.hms(L.T_SIG9)), sum=SUM9, proof=q['proof'], notes=NOTES9); return doc


def summary(doc):
    out = []
    for tg, nm, *_ in TG: t = doc['tg'][tg]; out.append(f"  {nm} 종가까지 {t['base']['past']['sum']} · 1위 {t['top']['past']['sum']} · " + ' · '.join(f"+{k} {t['plus'][k]['past']['sum']}({t['plus'][k]['past']['ds']:+})" for k in IDS) + f" | 12-29 부터 {t['base']['fwd']['n']}번")
    return out
