# -*- coding: utf-8 -*-
# 예측 검증단 — 매일 채점(2026-12-03). 실제로 낸 기록(확정 예측)만 채점한다. 계산은 GitHub Actions(judge 워크플로). 키·로그인 없음.
#   ① 검증: 판마다 제시간에 났는지, 기준가가 맞는지, 빠진 판이 없는지, 뒤에 다시 계산돼 값이 바뀌지 않았는지
#        판은 같은 날 다시 계산하면 기록 파일을 덮어쓴다 → '처음 낸 값'을 장부(judge/ledger.json)에 얼려 두고 그 값으로만 채점한다.
#        처음 값은 그 파일의 맨 처음 커밋에서 읽는다(이미 덮어쓴 뒤여도 찾음). 대상일의 정해진 시각을 넘겨 계산된 기록은 채점에서 뺀다.
#   ② 평가: 판별 성적(대표 5칸 Brier, 80% 범위 적중·구간 점수), 판 사이 수정 폭과 방향, 통합 결론·선물옵션 기록
#   ③ 수정: 완충 값(앞 판 + λ × (뒤 판 − 앞 판))과 보정 범위를 그림자로 함께 채점. λ·보정 값도 예측을 얼릴 때의 것으로 얼린다(결과를 본 뒤의 값을 쓰지 않게)
#   ④ 업그레이드: 잠금 기준(judge/criteria.json)을 통과하면 자동 반영, 나빠지면 자동으로 되돌림 — 상태는 judge/state.json
#   python judge/daily.py --freeze   (얼리기만: 과거 재채점보다 먼저 돌린다)
#   python judge/daily.py            (얼리기 + 채점)
import glob, hashlib, io, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'docs', 'reach', 'data', 'log'); OUT = os.path.join(ROOT, 'docs', 'judge', 'data'); STATE = os.path.join(ROOT, 'judge', 'state.json'); LEDGER = os.path.join(ROOT, 'judge', 'ledger.json')
LV = ['0.5', '1.0', '1.5', '2.0', '3.0']; LVN = [0.5, 1.0, 1.5, 2.0, 3.0]; LVI = [4, 9, 14, 19, 29]
ORDER = ['eve', 'b2010', 'pre', 'b0810', 'b0850', 'post', 'b1000', 'b1300', 'b1450']
LABEL = {'eve': '16:20판', 'b2010': '20:10판', 'pre': '06:50판', 'b0810': '08:10판', 'b0850': '08:50판', 'post': '09:10판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판'}
PREV = {'b2010': 'eve', 'b0810': 'pre', 'b0850': 'pre', 'post': 'b0850'}                 # 완충의 '앞 판'(검증된 가장 가까운 판)
LAMKEY = {'b2010': 'eve>b2010', 'b0810': 'pre>b0810', 'b0850': 'pre>fo', 'post': 'fo>post'}
AB = {'eve': 'eve', 'pre': 'pre', 'b0850': 'fo', 'post': 'post'}                           # 범위 보정 값이 있는 판(과거 재채점의 이름)
# 판이 나와야 하는 시간대(KST, 시분). 앞 날 판은 대상일 전날 기준
WINDOW = {'eve': (1535, 2259), 'b2010': (2000, 2059), 'pre': (630, 859), 'b0810': (805, 835), 'b0850': (845, 905), 'post': (900, 930), 'b1000': (955, 1030), 'b1300': (1255, 1330), 'b1450': (1445, 1515)}
# 대상일의 이 시각(KST, 시분)을 넘겨 계산된 기록은 '미리 낸 예측'이 아니므로 채점에서 뺀다
DEADLINE = {'eve': 800, 'b2010': 800, 'pre': 859, 'b0810': 844, 'b0850': 905, 'post': 930, 'b1000': 1030, 'b1300': 1330, 'b1450': 1515}
START = '2026-12-02'                                                                       # 장부를 쓰기 시작한 날(그 전 기록은 채점만 하고 점검 문구는 내지 않는다)
REL = 'docs/reach/data/log/'
kst_now = lambda: datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
HOLD_B = ('post', 'b1000')                                                                  # 2026-12-15 업그레이드 요청 U-1213-8: 개장이 늦은 날 채점을 보류하는 장중 판(09:10판·10:00판)


def late_open():
    """2026-12-15 업그레이드 요청 U-1213-8(사용자 승인 (가)): 개장이 늦은 날 = pkg/holidays_kr.json short_sessions 가운데 open 이 09:00 뒤인 날.
    돌려주는 값 {날짜: '10:00(1시간 늦음)'}. 그날 장중 판(HOLD_B)은 채점 '보류'(채점 기준 judge/criteria.json 은 그대로 — 제외 날짜만)."""
    try: ss = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []
    except Exception: return {}
    out = {}
    for x in ss:
        o = str(x.get('open') or '')
        if len(o) != 5 or o <= '09:00': continue
        m = int(o[:2]) * 60 + int(o[3:]) - 540
        out[str(x.get('date'))] = f"{o}({((str(m // 60) + '시간') if m >= 60 else '') + ((' ' if m >= 60 else '') + str(m % 60) + '분' if m % 60 else '')} 늦음)"
    return out


def early_hold():
    """2026-12-22 업그레이드 요청 U-1219-2(사용자 승인 (가)): 아침 판 입력이 없는 날 = pkg/holidays_kr.json short_sessions 가운데
    nxt_premarket 이 false 인 날은 08:10판(NXT 프리마켓 시세로 계산), deriv_open 이 08:45 뒤인 날은 08:50판(08:45 선물 시가로 계산).
    돌려주는 값 {날짜: {'b0810': 까닭, 'b0850': 까닭}}. 그날 그 판은 대신 값으로 계산되므로 채점 '보류'(U-1213-8 과 같은 길 — 채점 기준은 그대로, 제외 날짜만)."""
    try: ss = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []
    except Exception: return {}
    out = {}
    for x in ss:
        e = {}
        if x.get('nxt_premarket') is False: e['b0810'] = 'NXT 프리마켓 없음'
        dv = str(x.get('deriv_open') or '')
        if len(dv) == 5 and dv > '08:45': e['b0850'] = f'선물 {dv} 개장'
        if e: out[str(x.get('date'))] = e
    return out


def rn(v, n=3):
    try: v = float(v)
    except Exception: return None
    return round(v, n) if np.isfinite(v) else None


def rd_json(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d


def board_rec(L):
    """기록 한 건 → 고가·저가 사다리 대표 칸(%)과 10·50·90% 값"""
    o = {}
    for side, key in (('up', 'S_c_up'), ('dn', 'S_c_dn')):
        x = (L.get('ladders') or {}).get(key)
        if not x: continue
        if 'p' in x and len(x['p']) >= 30: p = [x['p'][i] for i in LVI]
        elif 'p_rep' in x: p = [x['p_rep'].get(k) for k in LV]
        else: continue
        q = x.get('q') or {}
        o[side] = dict(p=[rn(v, 1) for v in p], q=[rn(q.get('0.1'), 2), rn(q.get('0.5'), 2), rn(q.get('0.9'), 2)], seen=rn(x.get('seen'), 2))
        if x.get('q_sa'): o[side]['q_sa'] = [rn(v, 2) for v in x['q_sa']]      # 2026-12-29: 09:10판 그림자 범위(U-1221-4, J-1217-J1) — 따로 채점만
    return o


def slim(L):
    return dict(built=L.get('built') or L.get('asof'), status=L.get('status') or [], ref=(L.get('ref_price') or {}).get('S_c'), rec=board_rec(L))


# ------------------------------------------------------------------ ① 확정 예측 장부
def gh(url, raw=False):
    tok = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if not tok: raise RuntimeError('토큰 없음')
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github.raw+json' if raw else 'application/vnd.github+json',
                                               'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'kospi-dashboard-judge'})
    with urllib.request.urlopen(req, timeout=30) as r: b = r.read()
    return b if raw else json.loads(b.decode('utf-8'))


def versions(path):
    """그 파일의 커밋 이력(오래된 것부터): [(커밋 번호, 커밋 시각 KST)]"""
    repo = os.environ.get('GITHUB_REPOSITORY'); ref = os.environ.get('GITHUB_REF_NAME') or 'main'
    if not repo: raise RuntimeError('저장소 이름 없음')
    cs = gh(f'https://api.github.com/repos/{repo}/commits?' + urllib.parse.urlencode({'path': path, 'sha': ref, 'per_page': 100}))
    if not cs: raise RuntimeError('커밋 이력 없음')
    return [(c['sha'], to_kst(c['commit']['committer']['date'])) for c in cs][::-1]


def content_at(path, sha):
    repo = os.environ.get('GITHUB_REPOSITORY')
    return json.loads(gh(f'https://api.github.com/repos/{repo}/contents/{urllib.parse.quote(path)}?ref={sha}', raw=True).decode('utf-8'))


def to_kst(t):
    try: return (datetime.strptime(t[:19], '%Y-%m-%dT%H:%M:%S') + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M')
    except Exception: return None


def aci_band(q, m):
    if not m or None in q: return None
    return [rn(q[1] - m['k_lo'] * (q[1] - q[0]), 2), rn(q[1] + m['k_hi'] * (q[2] - q[1]), 2)]


def read_logs():
    days = {}
    for p in sorted(glob.glob(os.path.join(LOG, '*.json'))):
        nm = os.path.basename(p)[:-5]; d, b = nm[:10], nm[11:]
        if b not in LABEL: continue
        L = rd_json(p)
        if L: days.setdefault(d, {})[b] = slim(L)
    return days


def freeze(days, ledger, lam, aci):
    """처음 보는 기록을 장부에 얼린다(그때까지 저장소에 올라온 모든 판을 오래된 것부터). 이미 있는 것은 건드리지 않는다.
    2026-12-31 고침: 휴장일 아침에도 다음 거래일 것으로 06:50판이 만들어져(12/31 → 2027-01-04) 장부에 '대상일이 아닌 날 계산'만 얼려지면, 정작 대상일에 나온 처음 값이
    장부에 들어가지 못했다. 대상일 판(전날 저녁 판 둘을 뺀 나머지)은 장부에 대상일에 계산한 기록이 하나도 없고 지금 파일이 대상일 것일 때만 다시 읽는다(결과와 무관한 규칙 — choose 가 어차피 버리는 기록만 바뀜)."""
    new = 0; err = 0
    for d in sorted(days):
        if d < START: continue
        for b, x in days[d].items():
            key = f'{d}_{b}'
            dayb = b not in ('eve', 'b2010')
            if key in ledger and not (dayb and str(x.get('built'))[:10] == d and all(str(v.get('built'))[:10] != d for v in ledger[key].get('versions') or [])): continue
            ent = dict(frozen=kst_now().strftime('%Y-%m-%d %H:%M'), n_commits=None, source='저장소 이력', versions=[])
            try:
                vs = versions(REL + key + '.json'); ent['n_commits'] = len(vs)
                if dayb: vs = [v for v in vs if str(v[1] or '')[:10] >= d] or vs                        # 대상일 전에 올라온 커밋이 앞자리 7개를 채우지 않게
                for sha, t in vs[:-1][:7]:                                                              # 앞선 커밋들(오래된 것부터 많아야 7개)
                    try: ent['versions'].append(dict(slim(content_at(REL + key + '.json', sha)), sha=sha[:10], commit=t))
                    except urllib.error.HTTPError as e:
                        if e.code != 404: raise                                                         # 404 = 그 커밋에서 파일이 지워졌음 → 건너뜀
                ent['versions'].append(dict(x, sha=vs[-1][0][:10], commit=vs[-1][1]))                   # 마지막 커밋 = 지금 파일
            except Exception as e:
                err += 1; ent['source'] = '지금 파일만(이력 확인 못 함: ' + repr(e)[:70] + ')'; ent['versions'] = [dict(x, sha=None, commit=None)]
            if b in LAMKEY and lam.get(LAMKEY[b]) is not None: ent['lam'] = lam.get(LAMKEY[b])     # 그 시점의 완충 계수
            am = ((aci or {}).get('boards') or {}).get(AB.get(b, ''))
            if am and d > str((aci or {}).get('data_end', '9999')): ent['aci_m'] = am                # 그날 결과를 본 뒤의 보정 값은 쓰지 않는다
            ledger[key] = ent; new += 1
    return new, err


def choose(d, b, ent, cur, K):
    """확정 예측 고르기 — 결과와 무관한 규칙: 오래된 것부터 보아 ① 대상일의 시각 한도 안에 계산됐고 ② 너무 일찍(앞 거래일 장이 끝나기 전) 만든 것이 아니며
    ③ 기준가가 실제 전 거래일 종가와 같은 첫 기록. 반환: (기록 또는 None, 몇 번째, 건너뛴 까닭들)"""
    cands = list((ent or {}).get('versions') or [])
    if cur and all(cur['built'] != v['built'] for v in cands): cands.append(dict(cur, sha=None, commit=None, after=True))   # 장부 뒤에 올라온 것
    inK = d in K.index; before = K.index[K.index < d]; p = before[-1] if len(before) else None; pc = float(K.loc[d, 'prev']) if (inK and pd.notna(K.loc[d, 'prev'])) else None
    skip = []
    for j, v in enumerate(cands):
        bd = str(v['built'])[:10]
        if late_by(v['built'], d, DEADLINE[b]): skip.append(f"{v['built']} 시각 밖"); continue
        if b in ('eve', 'b2010'):
            if p and bd < p: skip.append(f"{v['built']} 너무 이름"); continue
            if p and bd == p and not late_by(v['built'], p, 1529): skip.append(f"{v['built']} 앞 거래일 장이 끝나기 전"); continue
        elif bd != d: skip.append(f"{v['built']} 대상일이 아닌 날 계산"); continue
        if pc and v.get('ref') and abs(float(v['ref']) / pc - 1) > 0.0005: skip.append(f"{v['built']} 기준가 {v['ref']} ≠ 전 거래일 종가 {pc}"); continue
        return v, j, skip
    return None, None, skip


def late_by(t, d, hm_limit, slack=0):
    """t('YYYY-MM-DD HH:MM…')가 대상일 d 의 시각 한도를 넘겼는가"""
    try: dd = str(t)[:10]; m = int(str(t)[11:13]) * 60 + int(str(t)[14:16])
    except Exception: return False
    return dd > d or (dd == d and m > (hm_limit // 100) * 60 + hm_limit % 100 + slack)


# ------------------------------------------------------------------ ② 채점
def score(rec, hi, lo, band=None):
    """대표 5칸 Brier(고가·저가), 80% 범위 안 여부, 구간 점수. band = {'up': [아래, 위], 'dn': …} 를 주면 그 범위로 채점"""
    out = {}
    for side, y in (('up', hi), ('dn', lo)):
        r = rec.get(side)
        if not r or any(v is None for v in r['p']): continue
        h = [(y >= L) if side == 'up' else (y <= -L) for L in LVN]; out['b_' + side] = float(np.mean([(p / 100 - float(a)) ** 2 for p, a in zip(r['p'], h)]))
        q = [r['q'][0], r['q'][2]] if band is None else (band.get(side) or [None, None])
        if None not in q:                                              # 2026-12-08 검증단: 범위 끝은 소수 둘째 자리로 적혀 있으므로 실제 값도 같은 자리로 맞춰 견줌
            yq = round(float(y), 2)                                    # (이미 닿은 저가·고가에 범위가 붙은 장중 판이 반올림 차이만으로 '벗어남'이 되던 문제)
            out['in_' + side] = bool(q[0] <= yq <= q[1]); out['is_' + side] = float((q[1] - q[0]) + 10 * max(q[0] - yq, 0) + 10 * max(yq - q[1], 0)); out['w_' + side] = float(q[1] - q[0])
    return out


def blend(prev, cur, lam):
    o = {}
    for side in ('up', 'dn'):
        a, b = prev.get(side), cur.get(side)
        if not a or not b or any(v is None for v in a['p'] + b['p']): continue
        mix = lambda x, y_: [rn(u + lam * (v - u), 2) if (u is not None and v is not None) else None for u, v in zip(x, y_)]
        o[side] = dict(p=[rn(u + lam * (v - u), 1) for u, v in zip(a['p'], b['p'])], q=mix(a['q'], b['q']), seen=b.get('seen'))
    return o


def agg(rows):
    """날짜별 점수 묶음 → 평균"""
    if not rows: return None
    f = lambda k: [r[k] for r in rows if k in r]
    m = lambda k: rn(np.mean(f(k)), 4) if f(k) else None
    bu, bd = f('b_up'), f('b_dn')
    return dict(n=len(rows), brier=rn(np.mean(bu + bd), 4) if (bu or bd) else None, brier_up=m('b_up'), brier_dn=m('b_dn'),
                cover=rn(100 * np.mean(f('in_up') + f('in_dn')), 1) if (f('in_up') or f('in_dn')) else None, iscore=rn(np.mean(f('is_up') + f('is_dn')), 3) if (f('is_up') or f('is_dn')) else None,
                width=rn(np.mean(f('w_up') + f('w_dn')), 2) if (f('w_up') or f('w_dn')) else None)


def fo_score(K, hold=()):
    """선물옵션 대시보드가 남긴 코스피200 기록(fo/data/pred_log.csv)을 실제 값과 견줌. 개장이 늦은 날(hold)의 개장 직후 판(k200o)은 열리기 전 값으로 셈했을 수 있어 뺀다(2027-01-02 사용자 승인 U-1230-4 — U-1213-8 과 같은 길)"""
    NM = {'k200e': '전날 저녁(야간선물 20시 반영)', 'k200': '아침(간밤 미국 장·야간선물 반영)', 'k200o': '시가 반영'}; R = {}
    try: pl = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'pred_log.csv'))
    except Exception as e: return {'error': repr(e)[:160]}
    for _, r in pl.iterrows():
        k = str(r['tkey']); d = str(r['target'])
        if k not in NM or d not in K.index or (k == 'k200o' and d in hold): continue
        try:
            base = float(r['base_close']); hi, lo, c = float(K.loc[d, 'high']), float(K.loc[d, 'low']), float(K.loc[d, 'close']); up = c > base; p = float(r['p_up']) / 100
            v = R.setdefault(k, dict(label=NM[k], n=0, hit=0, b=0.0, ch=0, cl=0, eh=0.0, el=0.0)); v['n'] += 1; v['hit'] += int((p > .5) == up); v['b'] += (p - float(up)) ** 2
            v['ch'] += int(float(r['h_lo']) <= hi <= float(r['h_hi'])); v['cl'] += int(float(r['l_lo']) <= lo <= float(r['l_hi']))
            v['eh'] += abs(hi - float(r['pred_h'])) / base * 100; v['el'] += abs(lo - float(r['pred_l'])) / base * 100
        except Exception: continue
    return {k: dict(label=v['label'], n=v['n'], acc=rn(100 * v['hit'] / v['n'], 1), brier=rn(v['b'] / v['n'], 4), cover_h=rn(100 * v['ch'] / v['n'], 1), cover_l=rn(100 * v['cl'] / v['n'], 1),
                    mae_h=rn(v['eh'] / v['n'], 2), mae_l=rn(v['el'] / v['n'], 2)) for k, v in R.items()}


def fo_sa_score(K, hold):
    """선물옵션 개장 직후 판(k200o)의 그림자 새 범위(fo/data/k200o_sa.csv — U-1230-3, J-1227-J1)를 판의 지금 범위(pred_log.csv)와 같은 날끼리 견줌.
    점수 = 폭 + (2/0.2) × 벗어난 만큼(기준 종가 대비 %, 고점·저점 평균, 낮을수록 좋음). 개장이 늦은 날(hold)은 09:05 까지 본 값이 없으므로 뺀다. 자동 반영 없음(관찰)"""
    o = dict(label='선물옵션 개장 직후 판 새 범위(본 고가·저가 반영)', n=0); p = os.path.join(ROOT, 'fo', 'data', 'k200o_sa.csv')
    if not os.path.exists(p): return o
    s = pd.read_csv(p, dtype={'target': str}).drop_duplicates('target', keep='first').set_index('target')
    q = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'pred_log.csv'), dtype={'target': str}); q = q[q['tkey'] == 'k200o'].drop_duplicates('target', keep='first').set_index('target')
    R = {0: [], 1: []}; n = 0
    for d in s.index:
        if d in hold or d not in K.index or d not in q.index: continue
        base = float(q.loc[d, 'base_close']); n += 1
        for i, T in ((0, q), (1, s)):
            for a, b, y in (('h_lo', 'h_hi', K.loc[d, 'high']), ('l_lo', 'l_hi', K.loc[d, 'low'])):
                lo, hi, y = round(float(T.loc[d, a]), 2), round(float(T.loc[d, b]), 2), round(float(y), 2)
                R[i].append((float(lo <= y <= hi), 100 * (hi - lo) / base, 100 * ((hi - lo) + 10 * max(lo - y, 0) + 10 * max(y - hi, 0)) / base))
    if n:
        m = {i: np.mean(R[i], axis=0) for i in R}
        o.update(n=n, cover=rn(100 * m[0][0], 1), cover_sa=rn(100 * m[1][0], 1), width=rn(m[0][1], 2), width_sa=rn(m[1][1], 2), iscore=rn(m[0][2], 3), iscore_sa=rn(m[1][2], 3))
    return o


# ------------------------------------------------------------------ 종목 패턴(2026-12-09 편입 — 업그레이드 요청 U-1209-4 사용자 승인)
# 판(docs/stockpat/data/stockpat.json)은 저녁 계산(20:41 출발)과 아침 보정(07:47 출발) 때마다 통째로 다시 써진다. 그 파일의 커밋 이력에서
# 기준일·때(저녁/아침)마다 '처음 올라온 판'을 읽어, 1거래일 '시장 보정' 상승 확률(p1a) 상위·하위 묶음을 장부(judge/ledger.json 의 stockpat)에 얼린다.
# 채점: 대상일(기준일 다음 거래일)의 KRX 정규장 공식 종가(data/after_market/krx_close — 대시보드 수집이 15:53 에 올림) ÷ 그날 KRX 기준가
#       (theme-data 가지 eod/날짜.csv — 권리락·분할이면 조정된 값; 못 읽으면 기준일 공식 종가)로 종목 등락,
#       (2026-12-10 고침: 처음엔 15:40 에 찍은 eod 의 종가를 썼는데 공식 종가와 다른 종목이 있었다 — 12/09 는 2,657종목 중 143종목)
#       같은 시장 지수(data/idx_ohlc.csv 의 코스피·코스닥) 대비, 상위−하위 차이, 방향 적중, Brier. 채점 기준(judge/criteria.json)은 그대로 — 자동 반영 없음(관찰).
SP_PATH = 'docs/stockpat/data/stockpat.json'
SP_START = '2026-12-09 20:00'                  # 이 시각 뒤에 올라온 판만 본다(그 전은 시험 계산)
SP_N, SP_ADV = 10, 30.0                        # 묶음 크기(상위·하위 각각), 거래대금 20일 평균 30억 원 이상(판이 모의투자로 넘기는 신호와 같은 기준)
SP_LABEL = {'eve': '저녁 확정(장 마감 뒤 계산)', 'am': '아침 확정(통합 결론 아침 값으로 보정)'}
SP_MKT = {'K': 'kospi', 'Q': 'kosdaq'}


def sp_kind(J):
    """판 자료 한 판이 무엇인가 → ('eve' | 'am', 낸 시각) 또는 (None, None). 손으로 돌린 다시 계산(analyze)·시험(sample)은 보지 않는다"""
    if not isinstance(J, dict) or J.get('mode') != 'evening' or not J.get('ok', True): return None, None
    m = J.get('morning') or {}
    if m.get('made'): return 'am', m['made']                 # 아침 보정은 저녁 판에 'morning' 을 더해 다시 올린다(1거래일 시장 보정 확률만 바뀜)
    return 'eve', J.get('built')


def sp_basket(J):
    """1거래일 시장 보정 확률 상위·하위 묶음 — 결과와 무관한 고정 규칙(거래대금 20일 평균 30억 원 이상 가운데 확률 순, 같으면 종목 번호 순)"""
    cols = J.get('cols') or []; ix = {c: i for i, c in enumerate(cols)}
    if any(k not in ix for k in ('code', 'name', 'mk', 'c', 'adv', 'p1', 'p1a')): return None
    pool = []
    for r in J.get('rows') or []:
        p, adv, c = r[ix['p1a']], r[ix['adv']], r[ix['c']]
        try:
            if p is None or c is None or adv is None or float(adv) < SP_ADV: continue
        except Exception: continue
        pool.append(dict(code=str(r[ix['code']]), name=r[ix['name']], mk=r[ix['mk']], c=rn(c, 2), p=rn(p, 4), p_raw=rn(r[ix['p1']], 4)))
    n = min(SP_N, len(pool) // 2)
    if n < 2: return None
    return dict(n_pool=len(pool), n=n, top=sorted(pool, key=lambda x: (-x['p'], x['code']))[:n], bot=sorted(pool, key=lambda x: (x['p'], x['code']))[:n])


def sp_freeze(sp, now_s):
    """판 자료의 커밋 이력에서 아직 보지 않은 판을 읽어, 저녁·아침 판의 처음 값을 얼린다 → (새로 얼린 수, 오류 글 또는 None)"""
    fz = sp.setdefault('frozen', {}); seen = sp.setdefault('seen', []); ss = set(seen); new = 0
    try: vs = versions(SP_PATH)
    except Exception as e: return 0, '판 자료의 커밋 이력을 못 읽음: ' + repr(e)[:90]
    for sha, t in vs:
        if not t or t < SP_START or sha in ss: continue
        try: J = content_at(SP_PATH, sha)
        except urllib.error.HTTPError as e:
            if e.code == 404: ss.add(sha); seen.append(sha); continue
            return new, f'판 자료({sha[:7]})를 못 읽음: HTTP {e.code}'
        except Exception as e: return new, f'판 자료({sha[:7]})를 못 읽음: ' + repr(e)[:80]
        ss.add(sha); seen.append(sha)
        kind, made = sp_kind(J); asof = str(J.get('asof') or '') if isinstance(J, dict) else ''
        if not kind or len(asof) != 8: continue
        d = f'{asof[:4]}-{asof[4:6]}-{asof[6:]}'; key = f'{d}_{kind}'
        if key in fz: continue                                                   # 처음 값만 — 같은 기준일·같은 때의 뒤 커밋은 보지 않는다
        b = sp_basket(J) or dict(n_pool=0, n=0, top=[], bot=[], note='묶음을 만들 수 없음(시장 보정 확률이 있는 종목이 4개 미만)')
        fz[key] = dict(base=d, kind=kind, made=made, commit=t, sha=sha[:10], ver=J.get('ver'), frozen=now_s, **b); new += bool(b.get('n'))
    sp['seen'] = seen[-400:]
    return new, None


def sp_krx(dates):
    """KRX 정규장 공식 종가(data/after_market/krx_close/YYYY-MM.csv.gz, pykrx 전종목 시세) → {날짜: {코드: 종가}} — 필요한 달만 읽는다"""
    out = {}
    for ym in sorted({str(x)[:7] for x in dates if x}):
        fp = os.path.join(ROOT, 'data', 'after_market', 'krx_close', ym + '.csv.gz')
        if not os.path.exists(fp): continue
        f = pd.read_csv(fp, dtype={'code': str}, encoding='utf-8-sig')
        f = f[f['basis'].astype(str).str.contains('pykrx') & (pd.to_numeric(f['close'], errors='coerce') > 0)]     # 다음날 NXT 기준가로 보충한 줄은 쓰지 않음
        for d_, g in f.groupby('date'): out[str(d_)] = dict(zip(g['code'].astype(str).str.zfill(6), g['close'].astype(float)))
    return out


def sp_eod(d, cache):
    """대상일 KRX 종가·기준가(theme-data 가지 eod/날짜.csv) → {코드: (종가, 기준가)}, 아직 없으면 None"""
    if d in cache: return cache[d]
    repo = os.environ.get('GITHUB_REPOSITORY'); v = None
    if not repo: raise RuntimeError('저장소 이름 없음')
    try:
        f = pd.read_csv(io.StringIO(gh(f'https://api.github.com/repos/{repo}/contents/eod/{d}.csv?ref=theme-data', raw=True).decode('utf-8')), dtype={'code': str})
        v = {str(r.code).zfill(6): (float(r.close), float(r.base)) for r in f.itertuples() if pd.notna(r.close) and pd.notna(r.base) and float(r.base) > 0}
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
    cache[d] = v
    return v


def sp_score(sp, A, prev, C):
    """얼린 묶음마다 대상일 결과로 채점. 이미 채점한 날은 앞 계산 결과(prev)를 그대로 쓴다(같은 장부 값·같은 종가) → 웹판에 넣을 dict"""
    fz = sp.get('frozen') or {}; cal = list(A['kospi'].index); prev = prev or {}
    old = {x['key']: x for x in prev.get('hist') or [] if x.get('status') == '채점' and x.get('src') == 'krx'}     # 공식 종가로 채점한 것만 다시 씀
    need = set()
    for e_ in fz.values():
        later_ = [y for y in cal if y > e_['base']]
        need |= {e_['base']} | ({later_[0]} if later_ else set())
    KRX = sp_krx(need)
    old_det = {x['key']: (x.get('top'), x.get('bot')) for x in prev.get('recent') or [] if x.get('top')}
    hist, det, checks, cache, err = [], {}, [], {}, None
    for key in sorted(fz):
        e = fz[key]; d, kind = e['base'], e['kind']; lab = '종목 패턴 ' + ('저녁' if kind == 'eve' else '아침')
        x = dict(key=key, base=d, kind=kind, made=e.get('made'), commit=e.get('commit'), n=e.get('n', 0), n_pool=e.get('n_pool'))
        later = [y for y in cal if y > d]
        if not e.get('top'): x['status'] = '묶음 없음'; hist.append(x); continue
        if not later: x['status'] = '결과 기다림'; hist.append(x); continue
        T = later[0]; x['target'] = T
        lo_t, hi_t = f'{d} 15:30', f'{T} 09:00'                                 # 기준일 장이 끝난 뒤 ~ 대상일 장이 열리기 전에 내고 올린 것만(낸 시각·커밋 시각 둘 다)
        bad = [nm for nm, v in (('낸 시각', e.get('made')), ('커밋 시각', e.get('commit'))) if not v or not (lo_t <= str(v)[:16] < hi_t)]
        if bad:
            x['status'] = '시각 밖(채점 제외)'; hist.append(x)
            checks.append(dict(date=T, board=lab, kind='시각 밖(채점 제외)', text=f"{' · '.join(bad)} — 낸 {e.get('made')} · 커밋 {e.get('commit')} (허용 {lo_t} ~ {hi_t} 전)")); continue
        if key in old and old[key].get('target') == T:
            hist.append(old[key])
            if key in old_det: det[key] = dict(top=old_det[key][0], bot=old_det[key][1])
            continue
        KT, KD = KRX.get(T) or {}, KRX.get(d) or {}
        if not KT: x['status'] = '결과 기다림(KRX 공식 종가 없음 — 대시보드 수집 15:53)'; hist.append(x); continue
        E = None
        if not err:
            try: E = sp_eod(T, cache)
            except Exception as ex: err = '그날 KRX 기준가 파일을 못 읽음(기준일 공식 종가로 대신): ' + repr(ex)[:90]
        mret = {mk: float(A[nm].loc[T, 'close']) / float(A[nm].loc[d, 'close']) - 1 for mk, nm in SP_MKT.items() if nm in A and T in A[nm].index and d in A[nm].index}
        if not mret: x['status'] = '결과 기다림(지수 없음)'; hist.append(x); continue
        side, ys, ps, miss, cmis = {}, [], [], [], []
        for nm in ('top', 'bot'):
            rr = []
            for s in e[nm]:
                cT = KT.get(s['code']); bT = ((E or {}).get(s['code']) or (None, None))[1] or KD.get(s['code'])
                if not cT or not bT: miss.append(s['name']); continue
                r = cT / bT - 1; m = mret.get(s['mk'])
                if abs(r) > 0.30: miss.append(f"{s['name']}(30% 넘게 움직임 — 권리락·분할로 보고 뺌)"); continue      # 하루 가격 제한은 ±30%
                if s.get('c') and abs(bT / float(s['c']) - 1) > 0.0005: cmis.append(f"{s['name']} {float(s['c']):,.0f}→{bT:,.0f}")
                rr.append(dict(code=s['code'], name=s['name'], p=s['p'], r=rn(100 * r, 2), x=rn(100 * (r - m), 2) if m is not None else None))
                ys.append(1.0 if r > 0 else 0.0); ps.append(float(s['p']))
            side[nm] = rr
        if not side['top'] or not side['bot']: x['status'] = '결과 기다림(종가에 종목 없음)'; hist.append(x); continue
        mean = lambda L, k: (lambda v: float(np.mean(v)) if v else None)([y[k] for y in L if y[k] is not None])
        tr, br_, tx, bx = mean(side['top'], 'r'), mean(side['bot'], 'r'), mean(side['top'], 'x'), mean(side['bot'], 'x')
        P, Y = np.array(ps), np.array(ys)
        x.update(status='채점', src='krx', top_r=rn(tr, 3), bot_r=rn(br_, 3), top_x=rn(tx, 3), bot_x=rn(bx, 3), spread=rn(tr - br_, 3), m=int(len(P)), hit=int(np.sum((P > 0.5) == (Y == 1))),
                 up=int(Y.sum()), brier=rn(float(np.mean((P - Y) ** 2)), 4), mkt={k: rn(100 * v, 2) for k, v in mret.items()}, missing=miss[:5])
        chk = []                                                                  # 그날 채점의 점검 문구는 그 줄에 함께 둔다(다음 계산이 앞 결과를 그대로 쓸 때도 남게)
        if miss: chk.append(dict(date=T, board=lab, kind='공식 종가·기준가가 없는 종목(그 종목만 빼고 채점)', text=', '.join(map(str, miss))[:160]))
        if cmis: chk.append(dict(date=T, board=lab, kind=f'판 종가와 KRX 기준가가 다름 {len(cmis)}종목(권리락·분할이거나 판이 공식 종가가 아닌 값을 씀 — 채점은 KRX 값)', text=', '.join(cmis)[:160]))
        if chk: x['chk'] = chk
        det[key] = side; hist.append(x)
    checks += [c for y in hist if y.get('status') == '채점' for c in (y.get('chk') or [])]
    checks.sort(key=lambda c: (c['date'], c['board']))
    summ = {}
    for kind in ('eve', 'am'):
        H = [y for y in hist if y['kind'] == kind and y.get('status') == '채점']; o = dict(label=SP_LABEL[kind], days=len(H), frozen=sum(1 for y in hist if y['kind'] == kind))
        if H:
            S = np.array([y['spread'] for y in H], float); M = sum(y['m'] for y in H); sd = float(S.std(ddof=1)) if len(S) >= 3 else 0.0
            avg = lambda k: (lambda v: rn(np.mean(v), 3) if v else None)([y[k] for y in H if y.get(k) is not None])
            o.update(spread=rn(S.mean(), 3), spread_t=rn(S.mean() / (sd / np.sqrt(len(S))), 2) if sd > 0 else None, win=rn(100 * float(np.mean(S > 0)), 1),
                     top_r=avg('top_r'), bot_r=avg('bot_r'), top_x=avg('top_x'), bot_x=avg('bot_x'), m=M, acc=rn(100 * sum(y['hit'] for y in H) / M, 1),
                     brier=rn(sum(y['brier'] * y['m'] for y in H) / M, 4), up_rate=rn(100 * sum(y['up'] for y in H) / M, 1), first=H[0]['target'], last=H[-1]['target'])
        mt = int((C.get('grade') or {}).get('min_test_days', 60))
        o['grade'] = f'관찰 등급(채점 {len(H)}일 < {mt}일)' if len(H) < mt else '점수만 — 기준 파일에 이 판의 반영 규칙이 없음(관찰)'
        summ[kind] = o
    recent = []
    for y in sorted(hist, key=lambda z: (z.get('target') or z['base'], z['kind']), reverse=True)[:20]:
        z = dict(y)
        if y['key'] in det: z.update(det[y['key']])
        recent.append(z)
    return dict(rule=f'1거래일 시장 보정 상승 확률 상위·하위 {SP_N}종목씩(거래대금 20일 평균 {SP_ADV:g}억 원 이상) · 기준일 장 마감 뒤~대상일 09:00 전에 처음 올라온 판만 · 대상일 KRX 공식 종가로 채점',
                note='종목 패턴 판이 낸 확정 예측을 검증단이 따로 얼려 채점합니다(2026-12-09 편입). 등락은 KRX 정규장 공식 종가 ÷ 그날 KRX 기준가. 묶음 차이 = 상위 묶음 평균 등락 − 하위 묶음 평균 등락. 지수 대비 = 같은 시장 지수(코스피·코스닥)보다 얼마나 더 올랐나. 점수 = 묶음 종목의 방향 Brier(낮을수록 좋음, 늘 50% 로 찍으면 0.25). 자동 반영은 없습니다.',
                start=SP_START, frozen=sum(1 for v in fz.values() if v.get('n')), summary=summ, hist=hist[-600:], recent=recent, checks=checks[-30:], error=err)


# ------------------------------------------------------------------ 그림자 값 채점(2026-12-29 검증단) — 판이 화면 본값과 따로 적어 두는 값. 점수만 내고 자동 반영은 없다(잠금 기준 rule_short '관찰' 등급)
#   ① 09:10판 새 범위 q_sa(J-1217-J1 · U-1221-4) — 고친 환산으로 적힌 SA_START 부터 셈
#   ② 통합 결론 p_flip(J-1222-L1 1거래일 · J-1227-J2 시가 갭) — 야간선물·간밤 S&P500 부호가 엇갈린 날 간밤 S&P500 을 뺀 확률.
#      고르는 규칙(결과와 무관): 대상일 06:00~08:59 에 올라온 verdict.json 가운데 1거래일 p_flip 이 있는 첫 판. 장부의 'vflip' 에 얼리고 다시 고치지 않는다
#   ③ 통합 결론 p_fo(J-1211-C1 · U-1229-4 — 선물옵션 아침 판을 더한 1거래일 확률): 같은 시간대에 p_fo 가 있는 첫 판(선물옵션이 06:37 뒤라 ②보다 늦은 판일 수 있음) — 그 판의 p 와 짝지음
SA_START = '2026-12-28'; VF_START = '2026-12-28'; VF_PATH = 'docs/verdict/data/verdict.json'
LEDX = ('stockpat', 'vflip')                       # 장부에서 '날짜_판' 꼴이 아닌 칸


def vf_freeze(vf, dates, now_s):
    """대상일마다 아침 첫 판의 p·p_flip 을 얼린다 → (새로 얼린 수, 오류 글 또는 None). 판이 없던 날은 09:00 이 지난 뒤 '없음'으로 적는다"""
    new = 0; repo = os.environ.get('GITHUB_REPOSITORY'); ref = os.environ.get('GITHUB_REF_NAME') or 'main'
    if not repo: return 0, '저장소 이름 없음'
    for d in dates:
        if d < VF_START or d in vf or now_s < d + ' 09:00': continue
        y = (datetime.strptime(d, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        try:
            cs = gh(f'https://api.github.com/repos/{repo}/commits?' + urllib.parse.urlencode({'path': VF_PATH, 'sha': ref, 'since': y + 'T21:00:00Z', 'until': y + 'T23:59:59Z', 'per_page': 100})); got = None; fo = {}
            for c in cs[::-1]:
                if got and fo: break
                J = content_at(VF_PATH, c['sha']); pick = {}
                for tk in ('kospi', 'k200'):
                    x = next((z for z in ((J.get('targets') or {}).get(tk) or {}).get('h') or [] if z.get('h') == 1), {})
                    if x.get('target_date') == d and x.get('p') is not None and x.get('p_flip') is not None: pick[tk] = [x['p'], x['p_flip']]
                    if 'fo_built' not in fo and x.get('target_date') == d and x.get('p') is not None and x.get('p_fo') is not None: fo['fo_' + tk] = [x['p'], x['p_fo']]
                if fo and 'fo_built' not in fo: fo['fo_built'] = J.get('built')
                if got or not pick: continue
                g = J.get('gap') or {}
                if g.get('target_date') == d and g.get('p') is not None and g.get('p_flip') is not None: pick['gap'] = [g['p'], g['p_flip']]
                got = dict(built=J.get('built'), sha=c['sha'][:10], commit=to_kst(c['commit']['committer']['date']), base=J.get('base_date'), v=pick)
            fb_ = fo.pop('fo_built', None)
            if fo: got = got or dict(v={}); got['v'].update(fo); got['fo_built'] = fb_
        except Exception as e: return new, f'{d} 통합 결론 이력을 못 읽음: ' + repr(e)[:90]
        vf[d] = dict(got or dict(v={}, note='아침 판에 p_flip 없음'), frozen=now_s); new += 1
    return new, None


def vf_score(vf, A):
    """p 와 p_flip 을 같은 날끼리 견줌(전체·엇갈린 날). 1거래일 = 종가가 전 거래일 종가보다 높은가, 갭 = 코스피200 시가가 전 거래일 종가보다 높은가"""
    out = {}; NM = dict(kospi='코스피 1거래일', k200='코스피200 1거래일', gap='코스피200 시가 갭', fo_kospi='코스피 1거래일 + 선물옵션 판', fo_k200='코스피200 1거래일 + 선물옵션 판')
    for k, nm in NM.items():
        g = A['k200' if k == 'gap' else k.replace('fo_', '')]; R = []
        for d in sorted(vf):
            v = (vf[d].get('v') or {}).get(k)
            if not v or d not in g.index or pd.isna(g.loc[d, 'prev']): continue
            u = float(float(g.loc[d, 'open' if k == 'gap' else 'close']) > float(g.loc[d, 'prev'])); R.append(dict(date=d, p=v[0], p_flip=v[1], up=int(u), b0=(v[0] / 100 - u) ** 2, b1=(v[1] / 100 - u) ** 2))
        f = lambda z: dict(n=len(z), brier=rn(np.mean([r['b0'] for r in z]), 4), brier_flip=rn(np.mean([r['b1'] for r in z]), 4), acc=rn(100 * np.mean([(r['p'] > 50) == bool(r['up']) for r in z]), 1),
                           acc_flip=rn(100 * np.mean([(r['p_flip'] > 50) == bool(r['up']) for r in z]), 1)) if z else dict(n=0)
        out[k] = dict(label=nm, all=f(R), flip=f([r for r in R if ((r['p'] > 50) != (r['p_flip'] > 50) if k[:3] == 'fo_' else r['p'] != r['p_flip'])]), days=[{q: r[q] for q in ('date', 'p', 'p_flip', 'up')} for r in R[-60:]])
    return out


def main():
    only_freeze = '--freeze' in sys.argv
    now = kst_now(); C_raw = open(os.path.join(ROOT, 'judge', 'criteria.json'), 'rb').read(); C = json.loads(C_raw.decode('utf-8')); csha = hashlib.sha256(C_raw).hexdigest()
    locked = os.environ.get('CRITERIA_SHA', ''); lock_ok = (not locked) or locked == csha
    stab = rd_json(os.path.join(OUT, 'stab.json'), {}) or {}; lam = stab.get('lam') or {}; aci = rd_json(os.path.join(OUT, 'aci.json'), {}) or {}
    st = rd_json(STATE, {}) or {}; st.setdefault('stabilizer', {}); st.setdefault('history', [])
    ledger = rd_json(LEDGER, {}) or {}; cur = read_logs()
    new, err = freeze(cur, ledger, lam, aci)
    sp = ledger.setdefault('stockpat', {}); sp_new, sp_err = sp_freeze(sp, now.strftime('%Y-%m-%d %H:%M'))        # 종목 패턴(2026-12-09 편입 — U-1209-4)
    vf = ledger.setdefault('vflip', {}); vf_new, vf_err = vf_freeze(vf, sorted({k[:10] for k in ledger if k not in LEDX}), now.strftime('%Y-%m-%d %H:%M'))   # 통합 결론 그림자 값(2026-12-29)
    print('통합 결론 그림자 값: 새로 얼린 날', vf_new, '· 모두', len(vf), '일' + (' · ' + vf_err if vf_err else ''), flush=True)
    json.dump(ledger, open(LEDGER, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    n_led = sum(1 for k in ledger if k not in LEDX)
    print('장부: 새로 얼린 기록', new, '건 · 이력 확인 못 한 것', err, '건 · 모두', n_led, '건', flush=True)
    print('종목 패턴 장부: 새로 얼린 판', sp_new, '· 모두', len(sp.get('frozen') or {}), '판' + (' · ' + sp_err if sp_err else ''), flush=True)
    if only_freeze: return
    # 실제 값(코스피200·코스피 일별)
    ox = pd.read_csv(os.path.join(ROOT, 'data', 'idx_ohlc.csv')); A = {}
    for nm, g in ox.groupby('idx'):
        g = g.drop_duplicates('date', keep='last').sort_values('date').set_index('date'); g['prev'] = g['close'].shift(1); A[nm] = g
    K = A['k200']; last_out = K.index[-1]
    days = {}
    for d in sorted(set(cur) | {k[:10] for k in ledger if k not in LEDX}):
        for b in ORDER:
            c_, f_ = (cur.get(d) or {}).get(b), ledger.get(f'{d}_{b}')
            if c_ or f_: days.setdefault(d, {})[b] = (c_, f_)
    LATE = late_open()   # 2026-12-15 업그레이드 요청 U-1213-8
    EARLY = early_hold()   # 2026-12-22 업그레이드 요청 U-1219-2
    checks = []; rows = []; SC = {b: [] for b in ORDER}; SS = {b: [] for b in PREV}; SR = {b: [] for b in PREV}; REV = {}; AF = {b: [] for b in AB}; AA = {b: [] for b in AB}; SA0, SA1 = [], []
    chk = lambda d, b, kind, text: checks.append(dict(date=d, board=b, kind=kind, text=text)) if d >= START else None
    for d in sorted(days):
        have = d in K.index and pd.notna(K.loc[d, 'prev']); hi = lo = cc = None
        if have:
            pv = float(K.loc[d, 'prev']); hi = 100 * (float(K.loc[d, 'high']) / pv - 1); lo = 100 * (float(K.loc[d, 'low']) / pv - 1); cc = 100 * (float(K.loc[d, 'close']) / pv - 1)
        row = dict(date=d, hi=rn(hi, 2), lo=rn(lo, 2), close=rn(cc, 2), boards={}); use = {}
        for b in ORDER:
            if b not in days[d]: continue
            c_, f_ = days[d][b]; x, j, skip = choose(d, b, f_, c_, K)
            if x is None:
                y_ = c_ or ((f_ or {}).get('versions') or [{}])[-1]
                row['boards'][b] = dict(label=LABEL[b], built=y_.get('built'), rec=y_.get('rec') or {}, frozen=bool(f_), late=True, note='맞는 기록 없음')
                chk(d, LABEL[b], '맞는 기록 없음(채점 제외)', ' / '.join(skip)[:200]); continue
            e = dict(label=LABEL[b], built=x['built'], rec=x['rec'], frozen=bool(f_) and not x.get('after'))
            # ① 검증
            if skip: e['note'] = f'{j + 1}번째 기록 사용'; chk(d, LABEL[b], '앞 기록이 맞지 않아 건너뜀', ' / '.join(skip)[:200])
            if x.get('after'): chk(d, LABEL[b], '장부 뒤에 올라온 기록', f"{x['built']} — 처음 값인지 확인 못 함")
            try:
                t = str(x['built'])[11:16]; hm = int(t[:2]) * 100 + int(t[3:5]); lo_w, hi_w = WINDOW[b]
                if not (lo_w <= hm <= hi_w): chk(d, LABEL[b], '늦거나 이른 계산', f"{x['built']} (정해진 시간대 {lo_w:04d}~{hi_w:04d})")
            except Exception: pass
            if x['status']: chk(d, LABEL[b], '판의 상태 문구', ' / '.join(map(str, x['status']))[:160])
            if c_ and c_['built'] != x['built'] and not x.get('after'):
                e['recomputed'] = c_['built']; chk(d, LABEL[b], '다시 계산됨', f"확정 {x['built']} → 지금 파일 {c_['built']} · 채점은 확정 값으로")
            if f_ and str(f_.get('source', '')).startswith('지금 파일만'): chk(d, LABEL[b], '장부: 이력 확인 못 함', str(f_['source'])[:120])
            if b in HOLD_B and d in LATE:   # 2026-12-15 업그레이드 요청 U-1213-8: 개장이 늦은 날 장중 판은 채점 보류(점수·완충·보정·판 사이 수정에 넣지 않음)
                e['hold'] = '보류'; e['note'] = (e['note'] + ' · ' if e.get('note') else '') + f'채점 보류 — 이날 개장 {LATE[d]}'
                chk(d, LABEL[b], '채점 보류', f'이날 개장 {LATE[d]} — 판 시각은 그대로라 장중 값이 개장 시각과 어긋남(pkg/holidays_kr.json short_sessions)')
                row['boards'][b] = e; continue
            if b in EARLY.get(d, {}):   # 2026-12-22 업그레이드 요청 U-1219-2: 아침 판 입력(NXT 프리마켓·08:45 선물 시가)이 없는 날 그 판은 채점 보류(같은 길)
                why = EARLY[d][b]
                e['hold'] = '보류'; e['note'] = (e['note'] + ' · ' if e.get('note') else '') + f'채점 보류 — 이날 {why}'
                chk(d, LABEL[b], '채점 보류', f'이날 {why} — 이 판의 입력이 없어 대신 값으로 계산됨(pkg/holidays_kr.json short_sessions)')
                row['boards'][b] = e; continue
            use[b] = x
            if have:
                s = score(x['rec'], hi, lo); e['score'] = {k: (rn(v, 4) if not isinstance(v, bool) else v) for k, v in s.items()}
                if s: SC[b].append(s)
            # ③ 완충 값(그림자) — 계수는 얼릴 때의 것, 장부 전 기록은 지금 것
            pb = PREV.get(b); lm = (f_ or {}).get('lam', lam.get(LAMKEY.get(b, '')))
            if pb and pb in use and lm is not None:
                srec = blend(use[pb]['rec'], x['rec'], float(lm)); e['stab'] = dict(prev=LABEL[pb], lam=lm, rec=srec)
                if have and srec:
                    s2 = score(srec, hi, lo); s1 = score(x['rec'], hi, lo)
                    if s2 and s1: SS[b].append(dict(s2, date=d)); SR[b].append(dict(s1, date=d)); e['stab']['score'] = {k: (rn(v, 4) if not isinstance(v, bool) else v) for k, v in s2.items()}
            # ③ 보정 범위(그림자)
            if f_ and f_.get('aci_m'):
                am = f_['aci_m']; e['aci'] = {sd: dict(band=aci_band(x['rec'][sd]['q'], am[sd]), alpha=am[sd]['alpha']) for sd in ('up', 'dn') if sd in am and sd in x['rec']}
                bd = {sd: v['band'] for sd, v in e['aci'].items() if v.get('band')}
                if have and bd:
                    s3 = score(x['rec'], hi, lo, band=bd); s0 = score(x['rec'], hi, lo)
                    if s3 and s0: AA[b].append(dict(s3, date=d)); AF[b].append(dict(s0, date=d))
            # 그림자 새 범위(09:10판 q_sa — J-1217-J1). 장부에 얼린 기록에 없으면(12/29 전에 얼린 것) 같은 계산 시각의 지금 파일에서 읽는다
            if b == 'post' and d >= SA_START:
                src = x['rec'] if any('q_sa' in (x['rec'].get(sd) or {}) for sd in ('up', 'dn')) else (c_['rec'] if c_ and c_['built'] == x['built'] else {})
                bd = {sd: [src[sd]['q_sa'][0], src[sd]['q_sa'][2]] for sd in ('up', 'dn') if (src.get(sd) or {}).get('q_sa')}
                if bd: e['sa'] = dict(band=bd)
                if have and len(bd) == 2:
                    s4 = score(x['rec'], hi, lo, band=bd); s0 = score(x['rec'], hi, lo); e['sa']['score'] = {k: v if isinstance(v, bool) else rn(v, 4) for k, v in s4.items() if k[:2] != 'b_'}
                    SA0.append(dict(s0, date=d)); SA1.append(dict(s4, date=d))
            row['boards'][b] = e
        # ② 판 사이 수정
        seq = [b for b in ORDER[:6] if b in use and use[b]['rec'].get('up')]
        for a_, b_ in zip(seq[:-1], seq[1:]):
            for side, y in (('up', hi), ('dn', lo)):
                pa, pb_ = use[a_]['rec'].get(side), use[b_]['rec'].get(side)
                if not pa or not pb_: continue
                for j, L in ((1, 1.0), (3, 2.0), (4, 3.0)):
                    if pa['p'][j] is None or pb_['p'][j] is None: continue
                    dlt = pb_['p'][j] - pa['p'][j]; r = REV.setdefault(f'{a_}>{b_}', dict(n=0, abs=0.0, toward=0, moved=0)); r['n'] += 1; r['abs'] += abs(dlt)
                    if have and abs(dlt) >= 0.05:
                        hit = (y >= L) if side == 'up' else (y <= -L); r['moved'] += 1; r['toward'] += int((dlt > 0) == bool(hit))
        need = ['eve', 'pre', 'post'] if d <= last_out else []
        miss = [LABEL[b] for b in need if b not in days[d]]
        if miss: chk(d, ' · '.join(miss), '빠진 판', '기록 파일이 없음')
        rows.append(row)
    board_score = {b: dict(label=LABEL[b], **(agg(SC[b]) or {'n': 0})) for b in ORDER}
    # ④ 완충: 그림자 채점과 자동 반영·되돌림
    pr = C['promotion']; shadow = {}; alerts = []
    for b, key in LAMKEY.items():
        lm = lam.get(key); cur_ = st['stabilizer'].get(key) or dict(status='none', since=None)
        raw, stb = agg(SR[b]), agg(SS[b]); o = dict(board=LABEL[b], prev=LABEL[PREV[b]], lam=lm, n_live=(raw or {}).get('n', 0), brier_raw=(raw or {}).get('brier'), brier_stab=(stb or {}).get('brier'))
        diff = 100 * (stb['brier'] / raw['brier'] - 1) if (raw and stb and raw.get('brier')) else None; o['diff_pct'] = rn(diff, 1)
        damp = lm is not None and float(lm) < 0.999; new_ = cur_['status']
        if not damp: new_ = 'none'
        elif cur_['status'] in ('none', None): new_ = 'shadow'
        if damp and lock_ok:
            if new_ == 'shadow' and o['n_live'] >= pr['min_live_days'] and diff is not None and diff <= pr['max_worse_pct']: new_ = 'on'
            elif new_ == 'on' and cur_.get('since'):
                since = [(a_, c2) for a_, c2 in zip(SR[b], SS[b]) if a_['date'] > cur_['since']][-pr['rollback_days']:]
                if len(since) >= 10:
                    ra, sa = agg([x for x, _ in since]), agg([y for _, y in since])
                    if ra and sa and ra.get('brier') and 100 * (sa['brier'] / ra['brier'] - 1) > pr['rollback_worse_pct']: new_ = 'off'
        if new_ != cur_['status']:
            word = {'shadow': '그림자 시험 시작', 'on': '자동 반영', 'off': '자동 되돌림', 'none': '완충 없음(뒤 판 그대로)'}[new_]
            st['history'].append(dict(date=now.strftime('%Y-%m-%d %H:%M'), key=key, frm=cur_['status'], to=new_, lam=lm, n_live=o['n_live'], diff_pct=o['diff_pct']))
            if new_ in ('on', 'off'): alerts.append(f"[예측 검증] {LABEL[b]} 완충 {word} — λ {lm}, 실시간 {o['n_live']}일, 그대로 대비 {o['diff_pct']}%")
            cur_ = dict(status=new_, since=now.strftime('%Y-%m-%d'))
        st['stabilizer'][key] = cur_; o['status'] = cur_['status']; o['since'] = cur_.get('since'); shadow[key] = o
    if not lock_ok: alerts.append('[예측 검증] 채점 기준 파일이 바뀌었습니다 — 자동 반영을 멈췄습니다. 사용자가 확인해 주세요.')
    # 보정 범위(그림자) 성적
    acs = {}
    for b in AB:
        f0, f1 = agg(AF[b]), agg(AA[b]); m = ((aci.get('boards') or {}).get(AB[b]) or {})
        acs[b] = dict(label=LABEL[b], n=(f0 or {}).get('n', 0), cover_fixed=(f0 or {}).get('cover'), cover_aci=(f1 or {}).get('cover'), iscore_fixed=(f0 or {}).get('iscore'), iscore_aci=(f1 or {}).get('iscore'),
                      width_fixed=(f0 or {}).get('width'), width_aci=(f1 or {}).get('width'), now=m)
    # 보정 범위: 반영·되돌림(잠금 기준 aci)
    ac = C['aci']; P0 = [x for b in AB for x in AF[b]]; P1 = [x for b in AB for x in AA[b]]; cur_a = st.get('aci') or dict(status='shadow', since=None)
    isc = lambda rows: (lambda v: float(np.mean(v)) if v else None)([r[k] for r in rows for k in ('is_up', 'is_dn') if k in r])
    days_a = sorted({x['date'] for x in P0}); i0, i1 = isc(P0), isc(P1); dif = 100 * (i1 / i0 - 1) if (i0 and i1 is not None) else None; new_a = cur_a['status']; bt_ok = bool(aci.get('backtest_ok'))
    if lock_ok and 'min_live_days' in ac:
        if cur_a['status'] == 'shadow' and bt_ok and len(days_a) >= ac['min_live_days'] and dif is not None and dif <= ac['max_worse_pct']: new_a = 'on'
        elif cur_a['status'] == 'on':
            rec = set([x for x in days_a if x > (cur_a.get('since') or '')][-ac['rollback_days']:]); r0 = isc([x for x in P0 if x['date'] in rec]); r1 = isc([x for x in P1 if x['date'] in rec])
            if not bt_ok or (len(rec) >= 20 and r0 and r1 is not None and 100 * (r1 / r0 - 1) > ac['rollback_worse_pct']): new_a = 'off'
    if new_a != cur_a['status']:
        st['history'].append(dict(date=now.strftime('%Y-%m-%d %H:%M'), key='범위 보정', frm=cur_a['status'], to=new_a, lam=None, n_live=len(days_a), diff_pct=rn(dif, 1)))
        alerts.append(f"[예측 검증] 범위 자동 보정 {'자동 반영' if new_a == 'on' else '자동 되돌림'} — 그림자 {len(days_a)}일, 범위 점수 그대로 대비 {rn(dif, 1)}%"); cur_a = dict(status=new_a, since=now.strftime('%Y-%m-%d'))
    st['aci'] = cur_a; aci_state = dict(status=cur_a['status'], since=cur_a.get('since'), n_live=len(days_a), diff_pct=rn(dif, 1), backtest_ok=bt_ok, backtest=aci.get('backtest'), gamma=aci.get('gamma'))
    # 통합 결론(확정 기록) 채점
    V = {}
    try:
        pl = pd.read_csv(os.path.join(ROOT, 'verdict', 'data', 'pred_log.csv'))
        pl = pl[~pl.duplicated(['stage', 'base_date', 'target', 'h'], keep='first')]      # 2026-12-29 사용자 승인 U-1227-10: 한 단계에서 처음 낸 값만 셈(다시 만든 줄은 파일에는 남음 — verdict/build.py 와 같은 규칙)
        for _, r in pl.iterrows():
            g = A.get(str(r['target']))
            if g is None or r['target_date'] not in g.index: continue
            c = float(g.loc[r['target_date'], 'close'])
            # 2026-12-14 업그레이드 요청 U-1213-11(사용자 승인): 기준 종가가 빈 줄(12/03~12/08 장 마감 뒤 k200 40줄 — 지난 줄은 고쳐 쓰지 않음)은
            #   그 기준일의 실제 종가로 방향을 정한다(판 verdict/build.py·연구소 성적표와 같은 방식). 범위가 빈 줄은 범위 적중의 분모에서 뺀다(낸 적 없는 범위)
            bc = float(r['base_close']) if pd.notna(r['base_close']) else (float(g.loc[str(r['base_date']), 'close']) if str(r['base_date']) in g.index else None)
            if bc is None: continue
            up = c > bc; k = f"{str(r['stage'])[:14]} · {int(r['h'])}거래일 뒤" if int(r['h']) <= 1 else f"{str(r['stage'])[:14]} · 2~10거래일 뒤"
            v = V.setdefault(k, dict(n=0, hit=0, b=0.0, base=0.0, cov=0, nc=0)); v['n'] += 1; v['hit'] += int((float(r['p_up']) > 50) == up); v['b'] += (float(r['p_up']) / 100 - float(up)) ** 2
            v['base'] += (float(r['base_rate']) / 100 - float(up)) ** 2
            if pd.notna(r['lo80']) and pd.notna(r['hi80']): v['nc'] += 1; v['cov'] += int(float(r['lo80']) <= c <= float(r['hi80']))
        V = {k: dict(n=v['n'], acc=rn(100 * v['hit'] / v['n'], 1), brier=rn(v['b'] / v['n'], 4), brier_base=rn(v['base'] / v['n'], 4), cover=rn(100 * v['cov'] / v['nc'], 1) if v['nc'] else None, n_cover=v['nc']) for k, v in V.items()}
    except Exception as e: V = {'error': repr(e)[:160]}
    # 그림자 값(판이 따로 적은 것) 성적 — 점수만, 자동 반영 없음
    try:
        a0, a1 = agg(SA0) or {}, agg(SA1) or {}; side_ = lambda Z, k: rn(100 * np.mean([r[k] for r in Z]), 1) if Z else None
        SV = dict(note='판이 화면 본값과 따로 적어 둔 그림자 값의 실시간 성적. 자동 반영 없음(관찰). 60일 전에는 참고만.',
                  post_sa=dict(label='09:10판 새 범위(본 고가·저가 반영)', start=SA_START, n=len(SA0), cover=a0.get('cover'), cover_sa=a1.get('cover'), iscore=a0.get('iscore'), iscore_sa=a1.get('iscore'), width=a0.get('width'), width_sa=a1.get('width'),
                               cover_up=[side_(SA0, 'in_up'), side_(SA1, 'in_up')], cover_dn=[side_(SA0, 'in_dn'), side_(SA1, 'in_dn')]),
                  verdict_flip=dict(label='통합 결론 — 엇갈린 날 간밤 S&P500 뺌', start=VF_START, frozen=len(vf), error=vf_err, rows=vf_score(vf, A)))
        try: SV['fo_open_sa'] = fo_sa_score(K, LATE)
        except Exception as e: SV['fo_open_sa'] = dict(n=0, error='개장 직후 판 새 범위 채점 실패: ' + repr(e)[:120])
    except Exception as e: SV = dict(error='그림자 값 채점 실패: ' + repr(e)[:160])
    print('그림자 값:', json.dumps(SV, ensure_ascii=False)[:900], flush=True)
    rev = {k: dict(n=v['n'], abs=rn(v['abs'] / v['n'], 1), toward=rn(100 * v['toward'] / v['moved'], 1) if v['moved'] else None, moved=v['moved']) for k, v in REV.items()}
    # 실제 값 따로 확인(2026-12-09 업그레이드 요청 U-1206-10 ②안 — 로그인 없는 GitHub 대조): 같은 실행에서 먼저 돈 judge/realcheck.py 의 결과를 읽어
    #   0.05% 넘게 다른 날을 점검(checks)에 올린다. 오늘 만든 결과가 아니면(그 단계가 실패) 점검에 올리지 않고 stale 로만 적는다
    RC = rd_json(os.path.join(OUT, 'realcheck.json'), {}) or {}; rc_fresh = str(RC.get('built') or '')[:10] == now.strftime('%Y-%m-%d')
    if rc_fresh:
        for m in RC.get('mismatch') or []: chk(m.get('date') or now.strftime('%Y-%m-%d'), '실제 값 따로 확인', '출처 간 차이 0.05% 초과', str(m.get('text'))[:200])
    RCX = dict({k: RC.get(k) for k in ('built', 'status', 'note', 'src', 'dates', 'n_compared', 'max_diff')}, stale=not rc_fresh) if RC else dict(status='확인 불가', note='대조 결과 파일 없음', stale=True)
    # 종목 패턴 확정 예측 묶음 채점(2026-12-09 편입 — U-1209-4). 실패해도 다른 채점은 그대로 저장
    try: SPX = sp_score(sp, A, (rd_json(os.path.join(OUT, 'daily.json'), {}) or {}).get('stockpat'), C)
    except Exception as e: SPX = dict(error='종목 패턴 채점 실패: ' + repr(e)[:160], summary={}, recent=[], hist=[])
    SPX.update(frozen_new=sp_new, freeze_error=sp_err)
    print('종목 패턴 채점:', {k: (v.get('days'), v.get('spread')) for k, v in (SPX.get('summary') or {}).items()}, SPX.get('error') or '', flush=True)
    os.makedirs(OUT, exist_ok=True)
    out = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), last_outcome=last_out, live_days=sum(1 for r in rows if r['hi'] is not None), lock_ok=lock_ok, criteria_sha=csha[:16], ledger_n=n_led, ledger_start=START,
               levels=LVN, boards=board_score, revisions=rev, shadow=shadow, shadow_vals=SV, aci=acs, aci_state=aci_state, aci_info=dict(data_end=aci.get('data_end'), gamma=aci.get('gamma'), built=aci.get('built')), verdict=V, fo=fo_score(K, LATE), stockpat=SPX, realcheck=RCX,
               checks=checks[-60:], days=rows[-30:][::-1], history=st['history'][-30:], criteria={k: C[k] for k in ('challenger', 'stabilizer', 'promotion', 'aci', 'grade') if k in C},
               note='확정 예측 = 판이 정해진 시각에 처음 낸 값(장부에 얼려 두고 다시 고치지 않음). 점수 = 대표 5칸(0.5·1·1.5·2·3%) 평균 Brier, 낮을수록 좋음. 완충 값·보정 범위는 그림자로 함께 채점한다.')
    json.dump(out, open(os.path.join(OUT, 'daily.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(dict(built=out['built'], lock_ok=lock_ok, boards={b: dict(prev=PREV[b], key=LAMKEY[b], lam=lam.get(LAMKEY[b]), status=(st['stabilizer'].get(LAMKEY[b]) or {}).get('status', 'none')) for b in PREV}),
              open(os.path.join(OUT, 'active.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(st, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # 다른 웹판에 붙는 띠(docs/judge/embed.js)가 읽는 짧은 요약: 판마다 믿을 만한 정도와 완충 계수
    AU = rd_json(os.path.join(OUT, 'audit.json'), {}) or {}; HOLD = '보류(2021-06~)'; brief = dict(built=out['built'], lock_ok=lock_ok, boards={}, aci=aci.get('boards'), aci_from=aci.get('data_end'), aci_status=cur_a['status'])
    for b in ORDER[:6]:
        ab = AB.get(b, b); o = dict(label=LABEL[b], grade='관찰 등급' if b in ('b2010', 'b0810') else '검증된 판')
        dr = (((AU.get('dir') or {}).get('by_board') or {}).get(ab) or {}).get(HOLD)
        if dr: o.update(dir_acc=dr.get('acc'), dir_base=dr.get('acc_base'), dir_n=dr.get('n'), dir_ok=bool(dr.get('p') is not None and dr['p'] < 0.05 and (dr.get('skill') or 0) > 0))
        if b in PREV:
            key = LAMKEY[b]; o.update(prev_key=PREV[b], prev=LABEL[PREV[b]], lam=lam.get(key), status=(st['stabilizer'].get(key) or {}).get('status', 'none'))
            bs = ((stab.get('detail') or {}).get(key) or {}).get('by_side') or {}; o['lam_hat'] = [bs[sd]['lam'] for sd in ('up', 'dn') if sd in bs and bs[sd].get('lam') is not None]   # 맞은 몫(고가·저가)
            for sd in ('up', 'dn'):
                sg_ = (((AU.get('ladder') or {}).get(sd) or {}).get('stage') or {}).get(key) or {}; x = sg_.get(HOLD) or next(iter(sg_.values()), None)
                if x: o['vs_prev_' + sd] = dict(imp=x.get('imp'), p=x.get('p'), n=x.get('n'))
        brief['boards'][b] = o
    json.dump(brief, open(os.path.join(OUT, 'brief.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    ap = os.path.join(ROOT, 'alerts', 'judge.txt')
    if alerts:
        os.makedirs(os.path.dirname(ap), exist_ok=True); open(ap, 'w', encoding='utf-8').write('\n=====\n'.join(a[:190] for a in alerts) + '\n'); print('알림', alerts, flush=True)
    print('매일 채점 저장 · 실시간 기록', out['live_days'], '일 · 점검', len(checks), '건 · 완충 상태', {k: v['status'] for k, v in shadow.items()}, flush=True)


if __name__ == '__main__':
    main()
