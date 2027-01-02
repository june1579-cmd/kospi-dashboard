# 장중 도달 확률 — 예측 그래프(08:00~20:00 경로) · 2026-12-13 사용자 요청
#   "실시간으로 변하지만 예측할 수 있는 모든 것을 동원해 8시부터 저녁 8시까지 그래프를 미리 그리고 평가 … 다른 대시보드 자료로 예측·평가하며 진화"
# 무엇을 그리나: 전날 종가 대비 %의 '가운데 경로'(중간값)와 10~90% 범위 띠를 5분 간격으로.
#   현물: 08:05~08:50 NXT 프리마켓 대형주 30 묶음 → 09:00~15:30 코스피200 → 20:00 시간외·NXT 애프터마켓 묶음(끝 값만)
#   선물: 08:45~15:45 주간 → 18:05~20:00 야간
# 판(다시 그리는 시각): 06:50판(첫 그림 — 고정, 평가 기준) · 08:10 · 09:10 · 10:00 · 13:00 · 14:50 · 15:40판. 각 판은 그 시각 이후만 다시 그린다.
# 모형: 시각마다 위치·폭 선형 + 표준화 잔차의 실제 분위(다른 판과 같은 방식)를 한꺼번에(여러 시각을 한 번의 최소제곱으로) 맞춘다.
# 검증: 걷기 전진(처음 100일 뒤부터 5일씩). 점수 = 분위 손실(10·50·90%, 시각 평균). 비교 대상 = 변동성만 쓴 모형(방향 정보 없음).
# 후보(도전) 모형: 다른 대시보드의 일별 자료를 하나씩 더해 같은 날들에서 비교. 3% 이상 낫고 p<0.05 면 '통과 — 승인 대기'.
#   승인은 사용자만(reach/path_approved.json). 승인 전에는 본 그래프 아래에 따로 그려 매일 나란히 채점한다. 승인하면 본 그래프에 다른 색으로 합친다.
# 확률을 높이는 실험(2026-12-26 사용자 지시): reach/exp.py 에 미리 적어 둔 가설(폭 · 장 전 그림 · 개장 뒤 방향 · 고가 저가 시간대 · 신뢰도 · 쌓는 자료)을
#   같은 걷기 전진·같은 통과 기준으로 지금 그리는 그림과 견줘 후보 표에 줄로 더한다(fit ⑤). 통과해도 본 그래프에는 넣지 않고 승인 요청만 보낸다.
# 승인된 실험(2026-12-28 사용자 승인 — reach/path_approved.json): ① 08:50판 = 08:10판 자료 + 프리마켓 08:50 값(「08:50에 한 번 더 그리기」), 시험한 구간(현물 정규장·선물 주간)만 초록 선으로.
#   ② 신호 세기 = 장 전 판(06:50·08:10·08:50)이 말하는 종가 등락의 크기를 과거 3분위로 강·중·약으로 나눠, 그 갈래의 과거 적중(전날 종가 대비 종가 방향)과 함께 한 줄로. 승인 목록에서 id 를 빼면 둘 다 꺼진다.
# 「10:00 이후 예측」 칸(2026-12-28 사용자 요청 — reach/ten.py): 그래프 바로 아래에 10:00판 예측과 모의투자 연구소의 '선물 10:00 신호'를 합치지 않고 나란히. 10:00 에 한 번 내고 고정(ten), 본 그래프에는 넣지 않는다.
# 이력: 한국투자 1분봉 약 1년 → 모두 '관찰 등급'.
#   python reach/path.py --fit --bars _bars/bars --deriv _deriv/deriv/data     학습·검증·채점(GitHub reach-bars, 평일 16:35)
#   python reach/path.py --draw                                              오늘 판 파일들로 그래프 다시 그리기(판을 저장할 때마다 불림)
import argparse, glob, json, os, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, 'docs', 'reach', 'data'); PARAMS = os.path.join(ROOT, 'reach', 'out', 'path_params.json')
LOGD = os.path.join(OUT, 'path_log'); APPROVED = os.path.join(ROOT, 'reach', 'path_approved.json')
warnings.filterwarnings('ignore'); KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
QZ = (0.1, 0.5, 0.9); START, STEP, KEEP_LOG = 100, 5, 30; VER = 4   # VER: 모형 꼴이 바뀌면 올린다(지난 날 '재계산' 그림을 다시 만듦)
GRADE = '관찰 등급 — 1분봉 이력이 약 1년뿐이라 06:50판·09:10판과 같은 통과 기준(2016년부터 두 구간)을 적용할 수 없음'
# 채점 설명 끝에 한동안 붙이는 알림(2027-01 까지): 12월 현물 실제 선의 환산 비율 고침 — 숫자가 왜 바뀌었는지 화면에서 알 수 있게
FIXNOTE = ' [2026-12-24 고침] 12/01~12/23 현물 실제 선은 지수÷ETF 환산 비율이 낡아 장중 값이 0.5~0.6%p 높게 잡혀 있었음 — 바로잡아 그 기간의 실제 선과 채점을 다시 붙였음(선물은 해당 없음).'


def approved():
    """사용자가 Claude 대화에서 승인한 후보·실험 id 목록(reach/path_approved.json)"""
    try: return list(json.load(open(APPROVED, encoding='utf-8')).get('approved', []))
    except Exception: return []


def grid(a, b, step=5): return [f'{m // 60:02d}{m % 60:02d}' for m in range(a, b + 1, step)]


G = {'S': {'pre': grid(485, 530), 'reg': grid(540, 930), 'eve': ['2000']}, 'F': {'day': grid(525, 945), 'ngt': grid(1085, 1200)}}
SEGN = {'pre': 'NXT 프리마켓 대형주 묶음', 'reg': '코스피200', 'eve': '시간외·NXT 애프터마켓 대형주 묶음(20:00 끝 값만)', 'day': '선물 주간', 'ngt': '선물 야간'}
BUCK = grid(540, 900, 30)                                  # 고가·저가 시간대: 09:00부터 30분씩 13칸
LAB = {'eve': '16:20판(전날)', 'b2010': '20:10판(전날)', 'pre': '06:50판', 'b0810': '08:10판', 'b0850': '08:50판', 'post': '09:10판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판', 'b1540': '15:40판'}


def _T(T):                                                 # 장중 판(10:00·13:00·14:50) 꼴
    return dict(t0=T, S=dict(a=f'S{T}', mu=[f'S{T}', f'roS{T}'], sc=['park', f'rngS{T}']), F=dict(a=f'F{T}', mu=[f'F{T}', f'roF{T}'], sc=['fpark', f'rngF{T}']))


# 판마다: t0 = 이 시각 뒤만 그림, a = 기준 값(있으면 '그 값에서 얼마나 더'를 맞춘다), mu = 위치에 쓰는 자료, sc = 폭에 쓰는 자료
ANCH = {
    # 2026-12-13 다음날 그래프: 전날 16:20판(오늘 등락·폭만 앎)과 20:10판(야간선물 20시·저녁 묶음 20:00)으로 다음 거래일 08:00~20:00 을 미리 그린다
    'eve': dict(t0='0000', S=dict(a=None, mu=['own'], sc=['park', 'abs_own']), F=dict(a=None, mu=['own'], sc=['fpark', 'abs_own'])),
    'b2010': dict(t0='0000', S=dict(a=None, mu=['nf20', 'ev20'], sc=['park', 'abs_nf20']), F=dict(a=None, mu=['nf20', 'ev20'], sc=['fpark', 'abs_nf20'])),
    'pre': dict(t0='0000', S=dict(a=None, mu=['night', 'us_on', 'vix_on', 'own'], sc=['park', 'abs_night']), F=dict(a=None, mu=['night', 'us_on', 'vix_on', 'own'], sc=['fpark', 'abs_night'])),
    'b0810': dict(t0='0810', S=dict(a=None, mu=['night', 'us_on', 'pm10'], sc=['park', 'abs_pm10']), F=dict(a=None, mu=['night', 'us_on', 'pm10'], sc=['fpark', 'abs_pm10'])),
    # 08:50판(2026-12-28 승인): 08:10판 자료 + 프리마켓 08:50 묶음 등락. need = 이 값이 모두 있는 날만(없는 날은 배우지도 그리지도 않음)
    'b0850': dict(t0='0850', S=dict(a=None, mu=['night', 'us_on', 'pm10', 'S0850'], sc=['park', 'abs_pm10', 'abs_pm50'], need=['pm10', 'S0850']),
                  F=dict(a=None, mu=['night', 'us_on', 'pm10', 'S0850'], sc=['fpark', 'abs_pm10', 'abs_pm50'], need=['pm10', 'S0850'])),
    'post': dict(t0='0905', S=dict(a='S0900', mu=['S0900', 'night'], sc=['park', 'abs_gapS']), F=dict(a='F0845', mu=['F0845', 'S0900'], sc=['fpark', 'abs_gapF'])),
    'b1000': _T('1000'), 'b1300': _T('1300'), 'b1450': _T('1450'),
    'b1540': dict(t0='1540', S=dict(a='S1530', mu=['S1530'], sc=['park', 'rng_d']), F=dict(a='F1535', mu=['S1530', 'basF'], sc=['fpark', 'rng_d'])),
}
# 승인된 실험으로 생긴 판 → 실험 id. 승인 목록에 없으면 그리지도 채점하지도 않는다. 시험한 구간(정규장·주간)만 그린다. EXFROM = 처음으로 실제로 그리는 날(그 전 날의 점수는 재계산)
EXB = {'b0850': 'x_pm50:b0810'}; EXFROM = '2026-12-29'
for _k in [k for k, x in EXB.items() if x not in approved()]: ANCH.pop(_k, None)
# 신호 세기를 매기는 판(장 전 판만 — 방향 자료가 통과한 판) → 승인 id · CL = 종가를 보는 구간·시가·종가 시각
TIERK = {'pre': 'x_tier:t_pre', 'b0810': 'x_tier:t_b0810', 'b0850': 'x_pm50:b0810'}; CL = {'S': ('reg', '0900', '1530'), 'F': ('day', '0845', '1545')}
# 후보(도전): 다른 대시보드의 일별 자료. 그날 06:50 전에 알 수 있는 값만(전 거래일 마감 값, 금투협은 하루 더 늦게 공표돼 이틀 전 값).
CANDS = {
    'iv': dict(label='내재변동성(IV)·IV/실현', board='선물·옵션(한국)', mu=[], sc=['iv', 'ivrv']),
    'optflow': dict(label='풋콜비율·베이시스 괴리·프로그램', board='선물·옵션(한국)', mu=['pcr', 'bdev', 'prog_na'], sc=[]),
    'frgn': dict(label='외국인 선물 전날 순매수·평가손익', board='선물·옵션(한국)', mu=['f1', 'pnl1'], sc=[]),
    'krfut': dict(label='외국인 선물 20일 누적·환율 변화', board='선물·옵션(한국)', mu=['fct20', 'fx1'], sc=[]),
    'vkospi': dict(label='VKOSPI·월물 풋콜 미결제', board='선물·옵션(한국)', mu=['m_pcoi'], sc=['vkospi']),
    'usvol': dict(label='VIX·VIX 기간구조·미국 주식 풋콜', board='선물·옵션(미국)', mu=['pce_dev'], sc=['vix', 'vix_ratio']),
    'verdict': dict(label='통합 결론 아침 상승 확률(재현값)', board='통합 결론', mu=['vd'], sc=['vd_abs']),
    'money': dict(label='전날 외국인·기관 순매수(코스피)', board='돈의 흐름', mu=['m_f', 'm_i'], sc=['m_fabs']),
    'margin': dict(label='신용잔고·예탁금 5일 변화·반대매매', board='미수 반대매매·신용 / 돈의 흐름', mu=['cr5', 'dep5'], sc=['liq']),
    'rng': dict(label='전날 하루 폭', board='장중 도달 확률(자체)', mu=[], sc=['rng_p']),
    'cal': dict(label='옵션 만기일·발표일(한은 금통위·중국 월간 지표)', board='달력(자체)', mu=[], sc=['exp_m', 'exp_w', 'evt']),
}
# 장중 후보(2026-12-13 "9시 반 이후 예측률을 올릴 추가 자료"): 10:00·13:00·14:50판에 그 시각까지 알 수 있는 값을 더해 본다. {I} = S·F, {T} = 판 시각.
#   비교 대상 = 지금 그리는 그 판의 그림(방향 통과 못 한 판은 '폭만'). 통과 기준은 같다(세 판 평균 3% 이상·p<0.05). 통과해도 승인 전에는 넣지 않는다.
IKEYS = ('b1000', 'b1300', 'b1450')
ICANDS = {
    'i_rng': dict(label='오늘 지금까지의 하루 폭', board='1분봉(자체)', mu=[], sc=['rng{I}{T}']),
    'i_rv': dict(label='오늘 지금까지의 실현 변동(5분 수익률 크기·최근 30분)', board='1분봉(자체)', mu=[], sc=['rv{I}{T}', 'rv30{I}{T}']),
    'i_rvrng': dict(label='하루 폭 + 실현 변동', board='1분봉(자체)', mu=[], sc=['rng{I}{T}', 'rv{I}{T}', 'rv30{I}{T}']),
    'i_mom': dict(label='최근 30분 등락(이어짐·되돌림)', board='1분봉(자체)', mu=['m30{I}{T}'], sc=[]),
    'i_oiv': dict(label='장중 옵션 하루 내재 변동(위클리 등가격)', board='옵션 1분봉', mu=[], sc=['oimw{T}']),
    'i_oivm': dict(label='장중 옵션 하루 내재 변동(월물 등가격)·09:30 대비 변화', board='옵션 1분봉', mu=[], sc=['oimd{T}', 'odimd{T}']),
    'i_opcr': dict(label='장중 옵션 풋/콜 거래량', board='옵션 1분봉', mu=['opcr{T}'], sc=[]),
    'i_oskew': dict(label='장중 옵션 풋/콜 비대칭', board='옵션 1분봉', mu=['oskew{T}'], sc=[]),
    'i_bas': dict(label='그 시각 선물 괴리(선물 − 현물)', board='1분봉(자체)', mu=['bas{T}'], sc=[]),
    'i_cal': dict(label='옵션 만기일·발표일', board='달력(자체)', mu=[], sc=['exp_m', 'exp_w', 'evt']),
}
# 달력: 한국은행 통화정책방향 결정회의(2026, 한국은행 공표 일정)·중국 국가통계국 '국민경제 운행' 발표일(2026 공표 일정, 한국 시각 11:00). 2025년 날은 확인하지 않아 넣지 않음.
BOK = {'2026-01-15', '2026-02-26', '2026-04-10', '2026-05-28', '2026-07-16', '2026-08-27', '2026-10-22', '2026-11-26'}
CNSTAT = {'2026-01-19', '2026-03-16', '2026-04-16', '2026-05-18', '2026-06-16', '2026-07-15', '2026-08-17', '2026-09-15', '2026-10-19', '2026-11-16', '2026-12-15'}


def cal_cols(dates):
    """달력 값: exp_m = 월물 옵션 만기일(둘째 목요일), exp_w = 위클리 만기일(그 밖의 월·목), evt = 한은 금통위·중국 월간 지표 발표일"""
    out = []
    for d in dates:
        t = pd.Timestamp(d); m2 = t.weekday() == 3 and 8 <= t.day <= 14
        out.append(dict(exp_m=float(m2), exp_w=float(t.weekday() in (0, 3) and not m2), evt=float(d in BOK or d in CNSTAT)))
    return pd.DataFrame(out, index=pd.Index(dates, name='date'))
NOHIST = [('미국 낮 시세(QQQ 등 23시간 분봉) — 장중 판', '2026-12-26 실험 「미국 주간거래 직전 30분 등락」으로 등록 — 위 실험 줄에서 값 있는 날 70일부터 정식 시험(주간거래 봉은 2026-12-08부터 온전)'),
          ('일본·대만·중국·홍콩 개장 반응(세계 지수 15초) — 장중 판', '과거 이력 없음 — 쌓는 중'),
          ('실시간 호가 잔량·체결 강도 — 장중 판', '2026-12-14부터 수집. 몇 초~3분 뒤를 보는 자료(사용자 기준 "1초~3분 안만 본다")라 2026-12-26 실험 등록에서 뺌 — 이것으로 그날 흐름을 미리 읽는 연구는 세력 입출 쪽 「그날 흐름」 연구가 맡음'),
          ('선물 1초 체결 불균형 — 장중 판', '7일(12/03~12/11) 참고 시험: 5초 뒤만 약한 힘(상관 0.05~0.07, 평균 0.3~0.4bp로 1틱 0.6bp 미만), 30초~3분 뒤와 3분 안 고점·저점에는 힘 없음 — 경로 그래프에는 쓰지 않음'),
          ('테마 강세', '일별 이력이 아직 짧음(2026-12-03~)'), ('매물대', '일별 이력이 아직 짧음(2026-12-09~)'), ('태양·그림자', '일별 이력이 아직 짧음(2026-12-07~)'),
          ('종목 패턴', '지수용 일별 값 없음'), ('AI 선행지표 경고판', '월·주 단위 지표라 하루 경로에 쓸 일별 값 없음'), ('모의투자 연구소', "「10시 이후 선물」 판의 10:00 신호는 2026-12-26 실험으로 등록(위 실험 줄) — 그 밖은 예측 자료가 아니라 결과 기록")]


# ------------------------------------------------------------------ 자료
def build(bars, D):
    """날짜 × (시각별 전날 종가 대비 %) 표. 판에 쓰는 그 시각까지의 값(고가·저가·폭)도 함께."""
    from reach.intra import rd_bars, basket, wavg, parts, etf_k
    W = basket(); idx = list(D.index); pos = {d: i for i, d in enumerate(idx)}
    fut, etf, n20, nxp, futn = (rd_bars(bars, k) for k in ('fut', 'etf', 'n20', 'nxp', 'futn'))
    FG = dict(tuple(fut.groupby('date'))); EG = dict(tuple(etf.groupby('date'))); NG = dict(tuple(n20.groupby('date'))); XG = dict(tuple(nxp.groupby('date')))
    XB = {kx: float(gx.c.iloc[-1]) for kx, gx in futn[futn.time <= '154500'].groupby(['date', 'code'])} if len(futn) else {}
    kc = parts('krx_close'); kc = kc[kc.code.isin(W)]; kc['close'] = pd.to_numeric(kc['close'], errors='coerce'); KC = {d: dict(zip(g.code, g.close)) for d, g in kc.groupby('date')}
    eod = parts('nxt_stock_eod'); eod = eod[eod.code.isin(W)]; eod['last_prc'] = pd.to_numeric(eod['last_prc'], errors='coerce'); AM = {}
    for d, g in eod.groupby('date'):
        k_ = KC.get(d, {}); AM[d] = wavg({c: 100 * (p / k_[c] - 1) for c, p in zip(g.code, g.last_prc) if c in k_ and k_[c] and k_[c] > 0 and p and p > 0}, W)
    snap = lambda tt, cc, ts: np.where((i := np.searchsorted(tt, [t + '00' for t in ts])) > 0, cc[np.maximum(i - 1, 0)], np.nan)
    rows = []; K_last = None
    for d in sorted((set(FG) | set(EG) | set(XG)) & set(pos)):
        i = pos[d]
        if i == 0: continue
        p = idx[i - 1]; Dd, Dp = D.loc[d], D.loc[p]; c_p, c_d, o_d = Dp['c'], Dd['c'], Dd['o']; fprev = Dd['fprev'] if pd.notna(Dd.get('fprev')) else Dp['fc']
        r = dict(date=d, night=Dp['night'], us_on=Dp['us_on'], vix_on=Dp['vix_on'], own=Dp['own'], park=Dp['park20'], fpark=Dp['fpark20'], c_p=c_p, fprev=fprev,
                 rng_d=100 * (Dd['h'] - Dd['l']) / c_p if pd.notna(Dd['h']) else np.nan, rng_p=100 * (Dp['h'] - Dp['l']) / Dp['c'],
                 **{c: Dp.get(c, np.nan) for c in ('iv', 'ivrv', 'pcr', 'bdev', 'prog_na', 'f1', 'pnl1')})
        e = EG.get(d); k_, full = etf_k(e, Dd, K_last) if e is not None and len(e) > 300 and e.time.iloc[-1] >= '151500' else (np.nan, False)
        if pd.notna(k_) and pd.notna(c_d) and pd.notna(o_d):
            # 환산 비율 = 그날 지수 고가·저가·종가 ÷ ETF 의 가운데 값(reach.intra.etf_k, 2026-12-24 고침). 15:30 봉이 없는 날(12/01~)은 지수 종가로 붙인다
            K_last = k_
            if not full: e = pd.concat([e, pd.DataFrame([dict(date=d, code='', time='153000', o=c_d / k_, h=c_d / k_, l=c_d / k_, c=c_d / k_, v=0)])], ignore_index=True)
            tt = e.time.to_numpy(str); v = snap(tt, e.c.to_numpy(float) * k_, G['S']['reg']); v[0] = o_d; v[-1] = c_d
            for t, x in zip(G['S']['reg'], v): r['S' + t] = 100 * (x / c_p - 1)
            hh, ll = e.h.to_numpy(float) * k_, e.l.to_numpy(float) * k_; r['_chk'] = max(abs(100 * (hh.max() / Dd['h'] - 1)), abs(100 * (ll.min() / Dd['l'] - 1)))
            mn = lambda s: int(s[:2]) * 60 + int(s[2:4])
            r['S_hit'] = min(12, max(0, (mn(tt[int(np.argmax(hh))]) - 540) // 30)); r['S_lot'] = min(12, max(0, (mn(tt[int(np.argmin(ll))]) - 540) // 30))
            for T in ('1000', '1300', '1450'):
                m = tt < T + '00'
                if m.sum() >= 5:
                    hi, lo = max(hh[m].max(), o_d), min(ll[m].min(), o_d); r['hiS' + T] = 100 * (hi / c_p - 1); r['loS' + T] = 100 * (lo / c_p - 1)
                    r['rngS' + T] = 100 * (hi - lo) / c_p; r['roS' + T] = r['S' + T] - r['S0900']
                    r['nhS' + T] = float(hh[~m].max() > hi) if (~m).any() else 0.0; r['nlS' + T] = float(ll[~m].min() < lo) if (~m).any() else 0.0
        f = FG.get(d)
        if f is not None and len(f) > 300 and f.time.iloc[-1] >= '153000' and pd.notna(fprev):
            tt = f.time.to_numpy(str); cc = f.c.to_numpy(float); v = snap(tt, cc, G['F']['day']); v[0] = f.o.iloc[0]
            if np.isnan(v[-1]) or f.time.iloc[-1] < '154500': v[-1] = cc[-1]
            for t, x in zip(G['F']['day'], v): r['F' + t] = 100 * (x / fprev - 1)
            hh, ll = f.h.to_numpy(float), f.l.to_numpy(float)
            for T in ('1000', '1300', '1450'):
                m = tt < T + '00'
                if m.sum() >= 5: r['rngF' + T] = 100 * (hh[m].max() - ll[m].min()) / fprev; r['roF' + T] = r['F' + T] - r['F0845']
            g = NG.get(d)
            if g is not None and len(g) > 30 and g.time.iloc[-1] >= '195000':
                nb_ = XB.get((d, g.code.iloc[-1])) if g.code.iloc[-1] != f.code.iloc[-1] else cc[-1]
                if nb_:
                    vn = snap(g.time.to_numpy(str), g.c.to_numpy(float), G['F']['ngt'])
                    for t, x in zip(G['F']['ngt'], vn): r['F' + t] = 100 * ((1 + r['F1545'] / 100) * (x / nb_) - 1)
        x = XG.get(d); k_ = KC.get(p, {})
        if x is not None and k_:
            per = {c: (gc.time.to_numpy(str), gc.c.to_numpy(float)) for c, gc in x.groupby('code') if c in k_ and k_[c] and k_[c] > 0}
            for t in G['S']['pre']:
                vals = {}
                for c, (tt, cc) in per.items():
                    j = np.searchsorted(tt, t + '00')
                    if j > 0: vals[c] = 100 * (cc[j - 1] / k_[c] - 1)
                r['S' + t] = wavg(vals, W)
        if pd.notna(AM.get(d, np.nan)) and 'S1530' in r: r['S2000'] = 100 * ((1 + r['S1530'] / 100) * (1 + AM[d] / 100) - 1)
        rows.append(r)
    P = pd.DataFrame(rows).set_index('date').sort_index()
    for c in [c for c in P.columns if c[0] in 'SF' and c[1:].isdigit()]: P.loc[P[c].abs() > 25, c] = np.nan
    P['abs_night'] = P['night'].abs(); P['pm10'] = P.get('S0810'); P['abs_pm10'] = P['pm10'].abs(); P['abs_pm50'] = P['S0850'].abs() if 'S0850' in P else np.nan; P['abs_gapS'] = P['S0900'].abs(); P['abs_gapF'] = P['F0845'].abs()
    P['basF'] = P['F1535'] - P['S1530']
    # 전날 저녁 값: 야간선물 20시(같은 월물 주간 종가 대비 %) · 저녁 묶음 20:00(KRX 종가 대비 %) — 20:10판과 같은 정의, 다음 거래일 줄에 싣는다
    nfo = 100 * ((1 + P['F2000'] / 100) / (1 + P['F1545'] / 100) - 1); evo = 100 * ((1 + P['S2000'] / 100) / (1 + P['S1530'] / 100) - 1)
    prv = [idx[pos[d] - 1] if pos[d] > 0 else None for d in P.index]
    P['nf20'] = [nfo.get(x, np.nan) if x else np.nan for x in prv]; P['ev20'] = [evo.get(x, np.nan) if x else np.nan for x in prv]
    P['abs_nf20'] = P['nf20'].abs(); P['abs_own'] = P['own'].abs()
    # 장중 후보 값(그 시각까지): 실현 변동 rv = 5분 등락 제곱합의 제곱근, rv30 = 최근 30분, m30 = 최근 30분 등락, bas = 선물 − 현물(둘 다 전날 종가 대비 %)
    new = {}
    for T in ('1000', '1300', '1450'):
        for I, t0 in (('S', '0900'), ('F', '0845')):
            cols = [I + t for t in G[I]['reg' if I == 'S' else 'day'] if t0 <= t <= T]; X = P.reindex(columns=cols).to_numpy(float); dX = np.diff(X, axis=1)
            new[f'rv{I}{T}'] = np.sqrt((dX ** 2).sum(1)); new[f'rv30{I}{T}'] = np.sqrt((dX[:, -6:] ** 2).sum(1)); new[f'm30{I}{T}'] = X[:, -1] - X[:, -7]
        new[f'bas{T}'] = (P[f'F{T}'] - P[f'S{T}']).to_numpy(float)
    P = pd.concat([P, pd.DataFrame(new, index=P.index), cal_cols(list(P.index))], axis=1)
    try:                                                   # 장중 옵션 값: 새 판 학습이 만든 표(reach/out/intra_table.csv — 같은 워크플로에서 바로 앞 단계가 새로 씀)
        it = pd.read_csv(os.path.join(ROOT, 'reach', 'out', 'intra_table.csv')).set_index('date')
        oc = {f'{T}_{c}': f'{c}{T}' for T in ('1000', '1300', '1450') for c in ('opcr', 'oimd', 'oimw', 'oskew', 'odimd') if f'{T}_{c}' in it.columns}
        P = P.join(it[list(oc)].rename(columns=oc))
    except Exception as e: print('장중 옵션 값 못 읽음', type(e).__name__, flush=True)
    return P


def cand_cols(dates, D=None):
    """후보 자료: 날짜(예측 대상일) → 그날 06:50 전에 알 수 있는 값. 저장소 안의 다른 대시보드 파일에서 읽는다(없으면 빈칸)."""
    X = pd.DataFrame(index=pd.Index(dates, name='date')); dd = pd.Series(dates, index=dates)

    def asof(s, lag=1):                                    # s: 날짜 색인 시계열 → 대상일보다 앞선 마지막(lag 번째) 값
        s = s[~s.index.duplicated()].sort_index().dropna(); ix = np.searchsorted(s.index.to_numpy(str), np.array(dates, str)) - lag
        return np.where(ix >= 0, s.to_numpy(float)[np.maximum(ix, 0)], np.nan)
    try:
        b = json.load(open(os.path.join(ROOT, 'docs', 'verdict', 'data', 'back_long.json'), encoding='utf-8'))['rows']['k200']
        s = pd.Series({r['target_date']: r['p'] for r in b if r.get('p') is not None}); X['vd'] = dd.map(s).to_numpy(float) - 50; X['vd_abs'] = np.abs(X['vd'])
    except Exception as e: print('후보 자료(통합 결론) 못 읽음', type(e).__name__, flush=True)
    try:
        m = json.load(open(os.path.join(ROOT, 'docs', 'money', 'data', 'money.json'), encoding='utf-8'))['series']; ds = m['dates']
        f = pd.Series(m['net']['kospi']['외국인'], index=ds, dtype=float); X['m_f'] = asof(f); X['m_fabs'] = np.abs(X['m_f']); X['m_i'] = asof(pd.Series(m['net']['kospi']['기관 합계'], index=ds, dtype=float))
        cr = pd.Series(m['kof']['credit'], index=ds, dtype=float).dropna(); dp = pd.Series(m['kof']['deposit'], index=ds, dtype=float).dropna()
        X['cr5'] = asof(100 * (cr / cr.shift(5) - 1), 2); X['dep5'] = asof(100 * (dp / dp.shift(5) - 1), 2); X['liq'] = asof(pd.Series(m['kof']['liq'], index=ds, dtype=float), 2)
    except Exception as e: print('후보 자료(돈의 흐름) 못 읽음', type(e).__name__, flush=True)
    try:
        u = pd.read_csv(os.path.join(ROOT, 'docs', 'fo', 'data', 'us_daily.csv')).set_index('date')
        X['vix'] = asof(u['vix']); X['vix_ratio'] = asof(u['vix_ratio']); X['pce_dev'] = asof(u['pc_equity'] - u['pc_equity_ma10'])
        k = pd.read_csv(os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_fut.csv')).set_index('date'); X['fct20'] = asof(k['foreign_ct_c20']); X['fx1'] = asof(100 * k['usdkrw'].pct_change())
        o = pd.read_csv(os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_opt.csv')).set_index('date'); X['vkospi'] = asof(o['vkospi']); X['m_pcoi'] = asof(o['m_pcoi'])
    except Exception as e: print('후보 자료(선물·옵션) 못 읽음', type(e).__name__, flush=True)
    return X.join(cal_cols(list(dates)))


# ------------------------------------------------------------------ 모형
class MLS:
    """여러 시각을 한꺼번에: 위치 = 선형, 폭 = |잔차| 선형(바닥 있음), 표준화 잔차의 10·50·90% 분위"""
    def fit(self, M, S, Y):
        self.mmed = np.nan_to_num(np.nanmedian(M, 0)) if M.shape[1] else np.zeros(0); self.smed = np.nan_to_num(np.nanmedian(S, 0)) if S.shape[1] else np.zeros(0)
        Xm, Xs = self._X(M, S); self.bm = np.linalg.lstsq(Xm, Y, rcond=None)[0]; R = Y - Xm @ self.bm; A = np.abs(R)
        self.floor = np.maximum(0.02, 0.3 * np.median(A, 0)); self.bs = np.linalg.lstsq(Xs, A, rcond=None)[0]
        self.zq = np.quantile(R / np.maximum(Xs @ self.bs, self.floor), QZ, axis=0); return self

    def _X(self, M, S):
        M = np.where(np.isnan(M), self.mmed, M) if M.shape[1] else M; S = np.where(np.isnan(S), self.smed, S) if S.shape[1] else S
        return np.c_[np.ones(len(M)), M], np.c_[np.ones(len(S)), S]

    def predict(self, M, S):                               # → (날, 시각, 분위)
        Xm, Xs = self._X(M, S); mu = Xm @ self.bm; s = np.maximum(Xs @ self.bs, self.floor)
        return mu[:, :, None] + s[:, :, None] * self.zq.T[None]

    def params(self): return {k: np.round(getattr(self, k), 6).tolist() for k in ('mmed', 'smed', 'bm', 'bs', 'floor', 'zq')}

    @classmethod
    def load(cls, p):
        m = cls()
        for k, v in p.items(): setattr(m, k, np.array(v, float))
        return m


def segs(key, I):
    """판·대상별로 그릴 구간: [(구간 이름, [시각…])] — 그 판의 t0 뒤 시각만"""
    t0 = ANCH[key]['t0']; out = []
    for sg, ts in G[I].items():
        ts = [t for t in ts if t > t0]
        if key == 'b1540' and sg == 'eve': ts = ['2000']
        if key == 'b1540' and sg == 'day': ts = []
        if key in EXB and sg not in ('reg', 'day'): ts = []      # 승인된 실험 판은 시험한 구간만
        if ts: out.append((sg, ts))
    return out


def xy(P, key, I, sg, ts, extra=((), ()), base=False):
    """base=True: 방향 자료 없이(위치 = 평소 쏠림만, 폭 = 첫 폭 자료) — 후보 자료(extra)는 그대로 더한다"""
    sp = ANCH[key][I]; mu = ([] if base else sp['mu']) + list(extra[0]); sc = (sp['sc'][:1] if base else sp['sc']) + list(extra[1])
    Y = P.reindex(columns=[I + t for t in ts]).to_numpy(float)
    a = P[sp['a']].to_numpy(float) if sp['a'] else np.zeros(len(P))
    need = [sp['a']] if sp['a'] else []
    ok = ~np.isnan(Y).any(1) & ~np.isnan(a) & P.reindex(columns=need + sp['mu'][:1] + sp.get('need', [])).notna().all(1).to_numpy()
    return P.reindex(columns=mu).to_numpy(float), P.reindex(columns=sc).to_numpy(float), Y - a[:, None], a, ok, mu, sc


def walk(P, key, I, sg, ts, extra=((), ()), base=False):
    """걷기 전진 예측 (날, 시각, 분위) — 시험하지 않은 날은 빈칸. base=True 면 변동성만(방향 자료 없음)"""
    M, S, Y, a, ok, mu, sc = xy(P, key, I, sg, ts, extra, base)
    Q = np.full(Y.shape + (len(QZ),), np.nan); rows = np.flatnonzero(ok)
    for st in range(START, len(rows), STEP):
        tr, te = rows[:st], rows[st:st + STEP]; Q[te] = MLS().fit(M[tr], S[tr], Y[tr]).predict(M[te], S[te]) + a[te, None, None]
    return Q, Y + a[:, None]


def pin(Q, Y):                                             # 날마다: 분위 손실(시각·분위 평균)
    d = Y[:, :, None] - Q; q = np.array(QZ)[None, None, :]
    return np.where(np.isnan(d).any((1, 2)), np.nan, np.maximum(q * d, (q - 1) * d).mean((1, 2)))


def calib(Q, Y):
    """띠 보정 배수: 걷기 전진 예측에서 실제 값의 80% 가 10~90% 띠 안에 들어오게 하는 띠 폭 배수(0.8~1.6 으로 제한)"""
    m = ~np.isnan(Q).any((1, 2)) & ~np.isnan(Y).any(1)
    if m.sum() < 40: return 1.0
    q, y = Q[m], Y[m]; up = (y - q[:, :, 1]) / np.maximum(q[:, :, 2] - q[:, :, 1], 1e-6); dn = (q[:, :, 1] - y) / np.maximum(q[:, :, 1] - q[:, :, 0], 1e-6)
    return round(float(min(1.6, max(0.8, np.quantile(np.maximum(up, dn), 0.8)))), 3)


def cmp_(Lm, Lb, rng=None):
    from reach.model import block_ci
    m = ~np.isnan(Lm) & ~np.isnan(Lb)
    if m.sum() < 40: return dict(n=int(m.sum()), imp=None, p=None)
    d = (Lm - Lb)[m]; bs = block_ci(d, B=1000, L=10)
    return dict(n=int(m.sum()), imp=round(100 * (1 - Lm[m].mean() / Lb[m].mean()), 2), p=round(float((bs >= 0).mean()), 4))


def timing(P):
    """고가·저가가 나오는 시간대(30분 칸)의 과거 빈도. 장중 판은 '지금까지의 고가에서 얼마나 떨어져 있나'(20일 폭 대비)로 나눠 새 고가 확률을 따로."""
    out = {}
    for side, col in (('hi', 'S_hit'), ('lo', 'S_lot')):
        b = P[col].dropna().astype(int).to_numpy(); n = len(b); freq = [(int((b == k).sum()) + 0.5) / (n + 6.5) for k in range(13)]
        o = dict(n=n, all=[round(x, 4) for x in freq], T={})
        for T in ('1000', '1300', '1450'):
            k0 = (int(T[:2]) * 60 + int(T[2:]) - 540) // 30; ext = P['hiS' + T] if side == 'hi' else P['loS' + T]; new = P[('nh' if side == 'hi' else 'nl') + 'S' + T]
            dist = ((ext - P['S' + T]).abs() / P['park']).where(new.notna()); ok = dist.notna(); q1, q2 = dist[ok].quantile([1 / 3, 2 / 3])
            grp = np.where(dist <= q1, 0, np.where(dist <= q2, 1, 2)); pn = [round(float((new[ok & (grp == g)].sum() + 1) / ((ok & (grp == g)).sum() + 2)), 4) for g in range(3)]
            later = b[(b >= k0)]; fl = [(int((later == k).sum()) + 0.5) / (len(later) + 0.5 * (13 - k0)) for k in range(k0, 13)]
            o['T'][T] = dict(k0=k0, cut=[round(float(q1), 4), round(float(q2), 4)], p_new=pn, later=[round(x, 4) for x in fl])
        out[side] = o
    return out


def _tiers3(sig, good, hit, start=30):
    """날을 차례로 보며: 그 전날까지의 |sig| 3분위로 갈래(0 약·1 중·2 강)를 정하고 맞은 날을 센다 → ({날 번호: (경계, 그날 전까지의 [날 수, 맞은 날] 셋)}, 끝까지 센 것, 지금 경계)"""
    idx = np.flatnonzero(good); T = [[0, 0], [0, 0], [0, 0]]; per = {}
    for k, i in enumerate(idx):
        if k < start: continue
        cut = np.quantile(np.abs(sig[idx[:k]]), [1 / 3, 2 / 3]); per[int(i)] = ([float(x) for x in cut], [list(v) for v in T])
        a = abs(sig[i]); t = 0 if a <= cut[0] else (1 if a <= cut[1] else 2); T[t][0] += 1; T[t][1] += int(hit[i])
    return per, T, ([float(x) for x in np.quantile(np.abs(sig[idx]), [1 / 3, 2 / 3])] if len(idx) >= start else None)


def tier_track(Q, Y, ts, I):
    """신호 세기(실험 x_tier 와 같은 규칙 — reach/exp.py tier_eval): 세기 = 가운데 선의 종가 값(전날 종가 대비 %)의 크기. 맞음 = 그 부호와 실제 종가의 부호가 같음.
    ao = 시가 뒤 방향(예상 종가 − 예상 시가의 부호 ↔ 실제 종가 − 실제 시가의 부호)도 같은 갈래로 센 것 — 강한 날이라고 개장 뒤까지 맞는 것은 아님을 함께 보이려고."""
    a0, a1 = CL[I][1:]; j0, j1 = (ts.index(a0) if a0 in ts else 0), ts.index(a1); sig, y = Q[:, j1, 1], Y[:, j1]; mv, ya = Q[:, j1, 1] - Q[:, j0, 1], Y[:, j1] - Y[:, j0]
    per, T, cut = _tiers3(sig, ~np.isnan(sig) & ~np.isnan(y) & (y != 0) & (sig != 0), np.sign(sig) == np.sign(y))
    pa, A, _ = _tiers3(sig, ~np.isnan(sig) & ~np.isnan(ya) & (ya != 0) & (mv != 0) & (sig != 0), np.sign(mv) == np.sign(ya))
    return dict(per=per, T=T, cut=cut, pa=pa, A=A)


def tier_of(v, cut, T, ao):
    """오늘(그날) 값 v 의 갈래와 그 갈래의 과거 적중. t = 0 약·1 중·2 강, n·h = 그 갈래의 날 수·맞은 날, N·H = 전체, ao = '강' 갈래의 시가 뒤 방향 [날 수, 맞은 날]"""
    t = 0 if abs(v) <= cut[0] else (1 if abs(v) <= cut[1] else 2)
    return dict(v=round(float(v), 2), t=t, n=T[t][0], h=T[t][1], N=sum(x[0] for x in T), H=sum(x[1] for x in T), ao=list(ao[2]) if ao else None)


def tiers_for(anchors, get):
    """그린 판들의 종가 예상 → {판: {S·F: 갈래}}. get(판, 대상) = (경계, 갈래별 셈, 시가 뒤 셈) 또는 None"""
    out = {}
    for a in anchors:
        for I in 'SF':
            g = get(a['key'], I); sg = next((x for x in a.get(I) or [] if x['seg'] == CL[I][0]), None)
            if not g or not g[0] or not sg or sg['t'][-1] != CL[I][2]: continue
            if not sg['q50'][-1]: continue                  # 0.00 이면 방향이 없음
            out.setdefault(a['key'], {})[I] = tier_of(sg['q50'][-1], *g)
    return out


def fit(bars, deriv):
    from reach.model import load
    D = load(deriv); P = build(bars, D); C = cand_cols(list(P.index)); P = P.join(C[[c for c in C.columns if c not in P.columns]])
    print('경로 표', P.index[0], '~', P.index[-1], len(P), '일 · 현물 정규장', int(P['S1000'].notna().sum()), '· 선물', int(P['F1000'].notna().sum()), '· 프리마켓', int(P['S0810'].notna().sum()),
          '· 저녁 묶음', int(P['S2000'].notna().sum()), '· 야간', int(P['F1900'].notna().sum()), flush=True)
    ap = approved(); dates = list(P.index); models, ev, W, DOK = {}, [], {}, {}
    # ① 본 모형: 걷기 전진 + 전체 자료로 맞춘 최종 모형
    for key in ANCH:
        for I in 'SF':
            SG = segs(key, I)
            for sg, ts in SG:
                Q, Y = walk(P, key, I, sg, ts); Qb, _ = walk(P, key, I, sg, ts, base=True); W[(key, I, sg)] = (Q, Qb, Y)
            # 2026-12-13: 방향 자료가 통과(변동성만 쓴 모형보다 3% 이상·p<0.05, 현물 정규장·선물 주간 기준)하지 못한 판은 '폭만' 그린다
            #   (가운데 선 = 평소 쏠림만 · 판의 기준 값에서 평평하게). 통과 못 한 자료로 선을 기울이면 실제와 더 벌어진다(20:10판 야간선물 기울기 2.1배 등).
            main = ('eve' if I == 'S' else 'ngt') if key == 'b1540' else ('reg' if I == 'S' else 'day')
            c0 = cmp_(pin(W[(key, I, main)][0], W[(key, I, main)][2]), pin(W[(key, I, main)][1], W[(key, I, main)][2])) if (key, I, main) in W else {}
            dok = c0.get('imp') is not None and c0['imp'] >= 3 and c0['p'] < 0.05; DOK[(key, I)] = dok
            for sg, ts in SG:
                Q, Qb, Y = W[(key, I, sg)]
                M, S, Yd, a, ok, mu, sc = xy(P, key, I, sg, ts, base=not dok)
                if ok.sum() < 60: continue
                models[f'{key}|{I}|{sg}'] = dict(MLS().fit(M[ok], S[ok], Yd[ok]).params(), mu=mu, sc=sc, a=ANCH[key][I]['a'], t=ts, n=int(ok.sum()), cal=calib(Q if dok else Qb, Y), use='방향+폭' if dok else '폭만')
                Lm, Lb = pin(Q, Y), pin(Qb, Y); c = cmp_(Lm, Lb); m = ~np.isnan(Lm)
                if m.sum():
                    cov = float(((Y[m] >= Q[m][:, :, 0]) & (Y[m] <= Q[m][:, :, 2])).mean() * 100); mae = float(np.abs(Y[m] - Q[m][:, :, 1]).mean()); maeb = float(np.abs(Y[m] - Qb[m][:, :, 1]).mean())
                    e1, e0 = Q[m][:, -1, 1], (P[ANCH[key][I]['a']].to_numpy(float)[m] if ANCH[key][I]['a'] else 0.0); yy = Y[m][:, -1]; big = np.abs(e1 - e0) >= 0.1
                    ev.append(dict(key=key, board=LAB[key], inst='현물' if I == 'S' else '선물', seg=sg, seg_name=SEGN[sg], n=int(ok.sum()), n_test=c['n'], imp=c['imp'], p=c['p'], cover=round(cov, 1),
                                   mae=round(mae, 3), mae_base=round(maeb, 3), dir=round(float((np.sign(e1 - e0) == np.sign(yy - e0))[big].mean() * 100), 1) if big.sum() >= 20 else None, dir_n=int(big.sum()),
                                   use='방향+폭' if dok else '폭만(방향 통과 못 함)'))
                if not dok: W[(key, I, sg)] = (Qb, Qb, Y)       # 그리는 것과 날짜별 채점이 같게
    # ①-2 신호 세기(2026-12-28 승인): 승인된 장 전 판 가운데 방향 자료가 통과한 판만. 걷기 전진 예측으로 갈래별 과거 적중을 센다.
    TR = {}
    for key, xid in TIERK.items():
        for I in 'SF':
            if xid in ap and key in ANCH and (key, I, CL[I][0]) in W and DOK.get((key, I)):
                Q, _, Y = W[(key, I, CL[I][0])]; TR[(key, I)] = tier_track(Q, Y, dict(segs(key, I))[CL[I][0]], I)
    tier = {}
    for (key, I), r in TR.items():
        if r['cut']: tier.setdefault(key, {})[I] = dict(cut=[round(x, 4) for x in r['cut']], T=r['T'], ao=r['A'])
        print('신호 세기', LAB[key], '현물' if I == 'S' else '선물', '약·중·강 [날 수, 맞은 날]', r['T'], '· 경계', [round(x, 2) for x in r['cut'] or []], '· 시가 뒤(강)', r['A'][2], flush=True)
    # ①-3 10:00 이후 예측 칸(2026-12-28 — reach/ten.py): 연구소의 10:00 신호와 그 뒤 움직임. 여기서 틀려도 본 계산은 그대로 간다
    TT = None
    try:
        from reach import ten as TN
        TT = TN.prep(P, bars)
    except Exception as e: print('10:00 이후 예측 준비 실패(본 계산은 그대로):', type(e).__name__, str(e)[:160], flush=True)
    # ② 후보: 06:50판(첫 그림)의 현물 정규장·선물 주간 분위 손실로 비교. 모든 판에 같은 자료를 더해 그린다.
    def day_loss(extra=((), ()), base=False):
        L = []
        for I, sg in (('S', 'reg'), ('F', 'day')):
            Q, Y = (W[('pre', I, sg)][1 if base else 0], W[('pre', I, sg)][2]) if not extra[0] and not extra[1] else walk(P, 'pre', I, sg, G[I][sg], extra)
            L.append(pin(Q, Y))
        return np.nanmean(np.array(L), 0) if not np.isnan(np.array(L)).all() else L[0]
    L0 = day_loss(); cands = []
    for cid, c in CANDS.items():
        cols = c['mu'] + c['sc']; have = P.reindex(columns=cols).notna().all(1) & P['S1000'].notna()
        row = dict(id=cid, label=c['label'], board=c['board'], days=int(have.sum()), approved=cid in ap)
        if have.sum() < 150: row.update(status='이력 부족', note=f'값이 있는 날 {int(have.sum())}일(150일부터 시험)')
        else:
            L1 = day_loss((c['mu'], c['sc'])); L1 = np.where(have.to_numpy(), L1, np.nan); r = cmp_(L1, L0); row.update(n_test=r['n'], imp=r['imp'], p=r['p'])
            row['status'] = '통과 — 승인 대기' if (r['imp'] is not None and r['imp'] >= 3 and r['p'] < 0.05) else '시험 중 — 통과 전'
            if row['approved']: row['status'] = '승인됨 — 본 그래프에 합쳐 그림' + ('' if '통과' in row['status'] else ' (지금은 통과 기준 아래)')
            m = ~np.isnan(L1) & ~np.isnan(L0); row['last20'] = round(100 * (1 - L1[m][-20:].mean() / L0[m][-20:].mean()), 2) if m.sum() >= 20 else None
            row['_L'] = L1
        cands.append(row); print('후보', cid, row.get('status'), row.get('imp'), row.get('p'), '일수', row['days'], flush=True)
    tested = [r for r in cands if r.get('imp') is not None]; top = max(tested, key=lambda r: r['imp'])['id'] if tested else None
    # ②-2 장중 후보: 10:00·13:00·14:50판(현물 정규장·선물 주간)에 그 시각까지의 값을 더해, 지금 그리는 그림과 같은 날들에서 비교
    icands = []
    for cid, c in ICANDS.items():
        per, hv = {}, []
        for key in IKEYS:
            T = ANCH[key]['t0']; Ls, L0s = [], []; have = np.ones(len(P), bool)
            for I, sg in (('S', 'reg'), ('F', 'day')):
                if (key, I, sg) not in W: continue
                ex = ([x.format(I=I, T=T) for x in c['mu']], [x.format(I=I, T=T) for x in c['sc']]); ts = [t for t in G[I][sg] if t > T]
                have &= P.reindex(columns=ex[0] + ex[1]).notna().all(1).to_numpy()
                Q, Y = walk(P, key, I, sg, ts, ex, base=not DOK.get((key, I), True)); Ls.append(pin(Q, Y)); L0s.append(pin(W[(key, I, sg)][0], Y))
            if not Ls: continue
            L1 = np.where(have, np.nanmean(np.array(Ls), 0), np.nan); L0_ = np.nanmean(np.array(L0s), 0); per[key] = (L1, L0_); hv.append(have)
        days_ = int(np.all(hv, 0).sum()) if hv else 0
        row = dict(id=cid, label=c['label'], board=c['board'], days=days_, approved=cid in ap, scope='장중 판(10:00·13:00·14:50)')
        if days_ < 150: row.update(status='이력 부족', note=f'장중 판 · 값이 있는 날 {days_}일(150일부터 시험)')
        else:
            A1 = np.nanmean(np.array([v[0] for v in per.values()]), 0); A0 = np.nanmean(np.array([v[1] for v in per.values()]), 0); A1 = np.where(np.all(hv, 0), A1, np.nan)
            r = cmp_(A1, A0); row.update(n_test=r['n'], imp=r['imp'], p=r['p'])
            by = {LAB[k]: cmp_(v[0], v[1]) for k, v in per.items()}
            row['status'] = '통과 — 승인 대기' if (r['imp'] is not None and r['imp'] >= 3 and r['p'] < 0.05) else ('이력 부족' if r['imp'] is None else '시험 중 — 통과 전')
            m = ~np.isnan(A1) & ~np.isnan(A0); row['last20'] = round(100 * (1 - A1[m][-20:].mean() / A0[m][-20:].mean()), 2) if m.sum() >= 20 else None
            row['note'] = '장중 판 · ' + ' · '.join(f"{k} {v['imp']:+.1f}%" for k, v in by.items() if v.get('imp') is not None)
            if r['imp'] is None: row['note'] = f"장중 판 · 시험할 날이 모자람({r['n']}일)"
        icands.append(row); print('장중 후보', cid, row.get('status'), row.get('imp'), row.get('p'), '일수', row['days'], '|', row.get('note', ''), flush=True)
    show = sorted(set(([top] if top else []) + [r['id'] for r in cands if r['approved'] or '통과 —' in r['status']]))
    CW = {}
    for cid in show:                                         # 그려 둘 후보: 모든 판의 모형 + 걷기 전진 예측
        ex = (CANDS[cid]['mu'], CANDS[cid]['sc'])
        for key in ANCH:
            for I in 'SF':
                for sg, ts in segs(key, I):
                    bb = not DOK.get((key, I), True); M, S, Yd, a, ok, mu, sc = xy(P, key, I, sg, ts, ex, bb)
                    if ok.sum() < 60: continue
                    CW[(cid, key, I, sg)] = walk(P, key, I, sg, ts, ex, bb)[0]
                    models[f'{key}|{I}|{sg}|{cid}'] = dict(MLS().fit(M[ok], S[ok], Yd[ok]).params(), mu=mu, sc=sc, a=ANCH[key][I]['a'], t=ts, n=int(ok.sum()), cal=calib(CW[(cid, key, I, sg)], Yd + a[:, None]))
    tm = timing(P); last = D.iloc[-1]; nowS = now().strftime('%Y-%m-%d %H:%M KST')
    for r in cands: r.pop('_L', None)
    os.makedirs(os.path.dirname(PARAMS), exist_ok=True); os.makedirs(LOGD, exist_ok=True)
    nxt = cand_cols([(pd.Timestamp(D.index[-1]) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')]).iloc[0]
    json.dump(dict(fitted=nowS, last=D.index[-1], n=len(P), models=models, timing=tm, top=top, show=show, tier=tier, ten=(TT or {}).get('now'),
                   next=dict(base_date=D.index[-1], rng_p=round(float(100 * (last['h'] - last['l']) / last['c']), 4), **{k: (None if pd.isna(v) else round(float(v), 6)) for k, v in nxt.items()})),
              open(PARAMS, 'w'), separators=(',', ':'))
    # ③ 날짜별 채점(걷기 전진 재계산) + 기록된 날은 기록으로
    days = []
    def score_day(i, getq, tag):
        out = []
        for key in ANCH:
            row = dict(date=dates[i], key=key, board=LAB[key], src=tag)
            for I, sg in (('S', 'reg'), ('F', 'day')) if key != 'b1540' else (('S', 'eve'), ('F', 'ngt')):
                if (key, I, sg) not in W: continue
                Qb, Y = W[(key, I, sg)][1][i], W[(key, I, sg)][2][i]; Q = getq(key, I, sg)
                if Q is None or np.isnan(Q).any() or np.isnan(Y).any(): continue
                lm, lb = pin(Q[None], Y[None])[0], (pin(Qb[None], Y[None])[0] if not np.isnan(Qb).any() else np.nan)
                row[I] = dict(mae=round(float(np.abs(Y - Q[:, 1]).mean()), 2), cover=round(float(((Y >= Q[:, 0]) & (Y <= Q[:, 2])).mean() * 100)), skill=None if np.isnan(lb) or lb <= 0 else round(100 * (1 - lm / lb), 1), pin=round(float(lm), 4), pinb=None if np.isnan(lb) else round(float(lb), 4))
            if 'S' in row or 'F' in row: out.append(row)
        return out
    logs = {os.path.basename(f)[:10]: f for f in glob.glob(os.path.join(LOGD, '*.json'))}
    def from_log(L, which):
        def g(key, I, sg):
            for a in (L.get(which) or {}).get('anchors', []) if which != 'base' else L.get('anchors', []):
                if a['key'] == key:
                    for s in a.get(I, []):
                        if s['seg'] == sg and len(s['t']) == W[(key, I, sg)][0].shape[1]: return np.array([s['q10'], s['q50'], s['q90']], float).T
            return None
        return g
    n_show = min(len(dates), 60); cand_days = []; HK = hold_keys()
    for i in range(len(dates) - n_show, len(dates)):
        d = dates[i]; L = None
        if d in logs:
            try: L = json.load(open(logs[d], encoding='utf-8'))
            except Exception: L = None
        rec = L is not None and L.get('src') == '기록'; hk = HK.get(d, ()) if rec else ()      # hk = 늦게 연 날 채점하지 않는 판(U-1230-2)
        days += [r for r in score_day(i, from_log(L, 'base') if rec else (lambda key, I, sg: W[(key, I, sg)][0][i]), '기록' if rec else '재계산') if r['key'] not in hk]
        if rec and d < EXFROM and any(k in ANCH for k in EXB):
            have_ = {a['key'] for a in L.get('anchors') or []}
            days += [r for r in score_day(i, lambda key, I, sg: W[(key, I, sg)][0][i] if key in EXB else None, '재계산') if r['key'] not in have_]
        for cid in show:
            if rec and (L.get('cand') or {}).get('id') == cid: rr = score_day(i, from_log(L, 'cand'), '기록')
            else: rr = score_day(i, lambda key, I, sg: CW.get((cid, key, I, sg), W[(key, I, sg)][0])[i] if (cid, key, I, sg) in CW else None, '재계산')
            cand_days += [dict(r, cand=cid) for r in rr if r['key'] not in hk]
    # ④ 지난 날 그래프(기록이 없는 날은 재계산으로 채움) + 실제 경로 붙이기
    act = lambda i: {I: [dict(seg=sg, t=ts, v=[None if pd.isna(x) else round(float(x), 2) for x in P.iloc[i].reindex([I + t for t in ts])]) for sg, ts in G[I].items()] for I in 'SF'}
    def curves(i, get):
        out = []
        for key in ANCH:
            a = dict(key=key, label=LAB[key], **({'exp': EXB[key]} if key in EXB else {}))
            for I in 'SF':
                ss = []
                for sg, ts in segs(key, I):
                    Q = get(key, I, sg)
                    if Q is None or np.isnan(Q).any(): continue
                    ss.append(dict(seg=sg, t=ts, q10=np.round(Q[:, 0], 2).tolist(), q50=np.round(Q[:, 1], 2).tolist(), q90=np.round(Q[:, 2], 2).tolist()))
                a[I] = ss
            if a['S'] or a['F']: out.append(a)
        return out
    for i in range(max(START, len(dates) - KEEP_LOG), len(dates)):
        d = dates[i]; f = os.path.join(LOGD, d + '.json'); L = None
        if os.path.exists(f):
            try: L = json.load(open(f, encoding='utf-8'))
            except Exception: L = None
        if L is not None and L.get('src') == '재계산' and L.get('ver') == VER and L.get('actual') and (L.get('cand') or {}).get('id') == top and i < len(dates) - 3 and not (TT and TN.wants(TT, L, d)): continue   # 지난 날 재계산은 그대로(매일 다시 쓰지 않음)
        if L is None or L.get('src') != '기록':
            L = dict(src='재계산', ver=VER, for_date=d, built=nowS, base=dict(S_c=round(float(P['c_p'].iloc[i]), 2), F_c=round(float(P['fprev'].iloc[i]), 2)), anchors=curves(i, lambda key, I, sg: W[(key, I, sg)][0][i] if (key, I, sg) in W else None))
            if top: L['cand'] = dict(id=top, label=CANDS[top]['label'], anchors=curves(i, lambda key, I, sg: CW.get((top, key, I, sg), np.full((1, 1, 3), np.nan))[i] if (top, key, I, sg) in CW else None))
        if not (L.get('src') == '기록' and L.get('tier') and not L.get('tier_late')):      # 지난 날의 신호 세기: 그날 전까지의 값만으로. 그날 화면에 있던 것(기록)은 그대로 둔다
            ti = tiers_for(L.get('anchors') or [], lambda key, I: None if (key, I) not in TR or i not in TR[(key, I)]['per'] else (*TR[(key, I)]['per'][i], (TR[(key, I)]['pa'].get(i) or (None, None))[1]))
            L.pop('tier', None); L.pop('tier_late', None)
            if ti: L['tier'] = ti; L.update({'tier_late': True} if L.get('src') == '기록' else {})
        try: TT and TN.attach(TT, L, d, nowS)
        except Exception as e: print('10:00 이후 예측 붙이기 실패', d, type(e).__name__, str(e)[:120], flush=True)
        L['actual'] = act(i); L['hl'] = dict(hi=None if pd.isna(P['S_hit'].iloc[i]) else int(P['S_hit'].iloc[i]), lo=None if pd.isna(P['S_lot'].iloc[i]) else int(P['S_lot'].iloc[i]))
        json.dump(L, open(f, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    keep = set(dates[-KEEP_LOG:]) | {now().strftime('%Y-%m-%d')}
    for d, f in logs.items():
        if d not in keep and d < dates[-1]: os.remove(f)
    try: TT and TN.finish(TT, nowS)
    except Exception as e: print('10:00 이후 예측 날짜별 기록 실패(본 계산은 그대로):', type(e).__name__, str(e)[:160], flush=True)
    def summ(rows):
        out = []
        for key in ANCH:
            for I in 'SF':
                x = [r[I] for r in rows if r['key'] == key and I in r]
                if not x: continue
                y = [v for v in x if v.get('pinb')]
                out.append(dict(key=key, board=LAB[key], inst='현물' if I == 'S' else '선물', n=len(x), mae=round(float(np.mean([v['mae'] for v in x])), 2), cover=round(float(np.mean([v['cover'] for v in x])), 1),
                                skill=round(float(100 * (1 - sum(v['pin'] for v in y) / sum(v['pinb'] for v in y))), 1) if y else None))
        return out
    # ⑤ 확률을 높이는 실험(2026-12-26 사용자 지시 "확률을 높이기 위해 할수있는 실험을 준비해" — reach/exp.py). 지금 그리는 그림(W)과 견줘 후보 표에 줄로 더한다.
    #   여기서 틀려도 본 채점은 그대로 간다. 통과해도 본 그래프에는 넣지 않는다(승인 요청만 — 승인은 사용자만).
    xrows = []
    try:
        from reach import exp as EX
        xrows = EX.run(P, W, DOK, D, ap, us=os.path.join(os.path.dirname(os.path.normpath(deriv)), 'us', 'data'))
    except Exception as e: print('실험 채점을 하지 못함(본 채점은 그대로):', type(e).__name__, str(e)[:200], flush=True)
    # 고가·저가 시간대: 가장 흔한 두 칸에 실제가 들어온 비율(06:50판, 걷기 전진 대신 전체 빈도 — 참고)
    hb = np.argsort(tm['hi']['all'])[-2:]; lb_ = np.argsort(tm['lo']['all'])[-2:]
    json.dump(dict(meta=dict(built=nowS, data=[P.index[0], P.index[-1]], n=len(P), grade=GRADE, top=top, show=show,
                             rule='걷기 전진(처음 100일 뒤 5일씩). 점수 = 분위 손실(10·50·90%, 5분 간격 평균). 비교 대상 = 변동성만 쓴 모형. 개선 = 비교 대상보다 손실을 몇 % 낮췄는지, p = 블록 부트스트랩. '
                                  '가운데 경로 오차 = 실제와 가운데 선의 평균 거리(%p). 방향 적중 = 가운데 선이 0.1%p 이상 움직인다고 본 날에 끝 방향이 맞은 비율.' + (FIXNOTE if now().strftime('%Y-%m-%d') < '2027-02-01' else '')),
                   results=ev, cands=cands + icands + xrows, nohist=[dict(board=a, note=b) for a, b in NOHIST],
                   days=days[-len(ANCH) * 30:], cand_days=cand_days[-len(ANCH) * 30 * max(1, len(show)):], sum20=summ([r for r in days if r['date'] in set(dates[-20:])]),
                   cand_sum20={cid: summ([r for r in cand_days if r['cand'] == cid and r['date'] in set(dates[-20:])]) for cid in show},
                   timing=dict(buckets=BUCK, hi=tm['hi']['all'], lo=tm['lo']['all'], n=tm['hi']['n'], top2_hi=round(float(np.isin(P['S_hit'].dropna(), hb).mean() * 100), 1), top2_lo=round(float(np.isin(P['S_lot'].dropna(), lb_).mean() * 100), 1))),
              open(os.path.join(OUT, 'path_eval.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for e in ev:
        if e['seg'] in ('reg', 'day', 'eve', 'ngt'): print(f"{e['board']} {e['inst']} {e['seg']}: 시험 {e['n_test']}일 · 개선 {e['imp']}% (p {e['p']}) · 범위 적중 {e['cover']}% · 가운데 오차 {e['mae']}%p(비교 {e['mae_base']}) · 방향 {e['dir']}%({e['dir_n']})", flush=True)
    newly = [r for r in cands + icands + xrows if '통과 — 승인 대기' in r['status']]
    return newly


def hold_keys():
    """2027-01-02 사용자 승인 U-1230-2: 개장이 늦은 날, 그날 실제로 낸 기록으로 채점하지 않는 판 {날짜: {판}} — pkg/holidays_kr.json short_sessions 를 읽고 범위는 예측 검증단(judge/daily.py late_open · early_hold)과 같음:
    정규장이 09:00 뒤에 열면 09:10판·10:00판, 넥스트레이드 프리마켓이 없으면 08:10판, 파생이 08:45 뒤에 열면 08:50판. 전날 판·06:50판·13:00판부터는 그대로 채점. 표를 못 읽으면 빈 묶음(평소대로)"""
    try: ss = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []
    except Exception: return {}
    out = {}
    for x in ss:
        k = ({'post', 'b1000'} if str(x.get('open') or '') > '09:00' else set()) | ({'b0810'} if x.get('nxt_premarket') is False else set()) | ({'b0850'} if str(x.get('deriv_open') or '') > '08:45' else set())
        if k: out[str(x.get('date'))] = k
    return out


# ------------------------------------------------------------------ 그리기(판 파일 → path.json)
def _j(k):
    try: return json.load(open(os.path.join(OUT, k + '.json'), encoding='utf-8'))
    except Exception: return None


def _pred(P, key, I, feats, a_val, cid=None):
    out = []
    for sg, _ in segs(key, I):
        m = P['models'].get(f'{key}|{I}|{sg}' + (f'|{cid}' if cid else ''))
        if not m: continue
        if m['a'] and a_val is None: continue
        if any(feats.get(c) is None for c in m['mu'][:1]): continue
        row = lambda cols: np.array([[np.nan if feats.get(c) is None else float(feats[c]) for c in cols]], float)
        Q = MLS.load({k: m[k] for k in ('mmed', 'smed', 'bm', 'bs', 'floor', 'zq')}).predict(row(m['mu']), row(m['sc']))[0] + (a_val or 0.0)
        k_ = m.get('cal') or 1.0; Q[:, 0] = Q[:, 1] - k_ * (Q[:, 1] - Q[:, 0]); Q[:, 2] = Q[:, 1] + k_ * (Q[:, 2] - Q[:, 1])
        if np.isnan(Q).any(): continue
        out.append(dict(seg=sg, t=m['t'], q10=np.round(Q[:, 0], 2).tolist(), q50=np.round(Q[:, 1], 2).tolist(), q90=np.round(Q[:, 2], 2).tolist()))
    return out


def _hl(P, key, st):
    """고가·저가 시간대 확률(현물 정규장 30분 칸) — 장중 판은 '이미 나왔을 확률'을 따로"""
    tm = P.get('timing') or {}; out = {}
    for side in ('hi', 'lo'):
        t = tm.get(side)
        if not t: continue
        T = {'b1000': '1000', 'b1300': '1300', 'b1450': '1450'}.get(key)
        if key == 'b1540': continue
        if not T or st.get('ext_' + side) is None: out[side] = dict(p=[round(100 * x, 1) for x in t['all']], done=None); continue
        c = t['T'][T]; dist = abs(st['ext_' + side] - st['now']) / st['park'] if st.get('park') else 0; g = 0 if dist <= c['cut'][0] else 1 if dist <= c['cut'][1] else 2; pn = c['p_new'][g]
        out[side] = dict(p=[0.0] * c['k0'] + [round(100 * pn * x, 1) for x in c['later']], done=round(100 * (1 - pn), 1))
    return out


def draw(verbose=False):
    try: P = json.load(open(PARAMS))
    except Exception: return None
    live_ = lambda b: b and b.get('for_date') and not any('시험' in x for x in (b.get('status') or []))
    fds = [b['for_date'] for b in (_j('pre'), _j('eve'), _j('b2010')) if live_(b)]
    if not fds: return None
    d = max(fds); ap = approved(); nx = P.get('next') or {}        # 그릴 날 = 판들이 보는 가장 늦은 거래일(16:20 뒤에는 다음 거래일)
    if now().strftime('%Y-%m-%d') > d: return None        # 지난 날은 다시 그리지 않는다(나중 자료로 맞춘 모형이 '기록'으로 남지 않게)
    def board(k):
        b = _j(k); return b if live_(b) and b.get('for_date') == d else None
    pre, eve, b20 = board('pre'), board('eve'), board('b2010')
    if pre and not pre.get('features'): pre = None
    if not (pre or eve or b20): return None
    num = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)
    if pre:
        f = pre['features']; base = dict(night=f.get('night'), us_on=f.get('us_on'), vix_on=f.get('vix_on'), own=f.get('own'), park=f.get('park20'), fpark=f.get('fpark20') or f.get('park20'))
        for k in ('iv', 'ivrv', 'pcr', 'bdev', 'prog_na', 'f1', 'pnl1'): base[k] = f.get(k)
    else:
        src = (eve or {}).get('inputs') or (b20 or {}).get('observed') or {}
        own_, pk = num(src.get('오늘 코스피200(%)')), num(src.get('20일 평균 하루 폭(%)'))
        base = dict(night=None, us_on=None, vix_on=None, own=own_, park=pk, fpark=pk)
    base['abs_night'] = None if base.get('night') is None else abs(base['night']); base['abs_own'] = None if base.get('own') is None else abs(base['own'])
    if b20:
        ob = b20.get('observed') or {}; base['nf20'], base['ev20'] = num(ob.get('야간선물 20시(주간 종가 대비 %)')), num(ob.get('저녁 묶음 등락 20:00(%)'))
        base['abs_nf20'] = None if base['nf20'] is None else abs(base['nf20'])
    cc = cand_cols([d]).iloc[0]; base.update({k: (None if pd.isna(v) else float(v)) for k, v in cc.items()})
    base['rng_p'] = nx.get('rng_p') if nx.get('base_date') == (pre or eve or b20 or {}).get('base_date') else None
    rp0 = next((b.get('ref_price') for b in (pre, eve, b20) if b and (b.get('ref_price') or {}).get('S_c')), {}) or {}
    S_c, F_c = rp0.get('S_c'), rp0.get('F_c'); st = {}
    A = []
    if eve: A.append(('eve', dict(base), {'S': None, 'F': None}, eve.get('built'), {}))
    if b20 and base.get('nf20') is not None: A.append(('b2010', dict(base), {'S': None, 'F': None}, b20.get('asof') or b20.get('built'), {}))
    if pre: A.append(('pre', dict(base), {'S': None, 'F': None}, pre.get('built'), {}))
    b = board('b0810') if pre else None
    if b:
        pm = (b.get('observed') or {}).get('NXT 프리마켓 묶음 08:10(%)')
        if pm is not None: A.append(('b0810', dict(base, pm10=pm, abs_pm10=abs(pm)), {'S': None, 'F': None}, b.get('asof'), {}))
    miss = {}; b5 = board('b0850') if pre and 'b0850' in ANCH else None      # 08:50판(2026-12-28 승인): 08:10·08:50 프리마켓 값이 둘 다 있는 날만 — 없으면 까닭만 적고 그리지 않음
    if b5:
        pm = ((b or {}).get('observed') or {}).get('NXT 프리마켓 묶음 08:10(%)'); p5 = b5.get('pm50') or {}; x5 = p5.get('x')
        if pm is not None and x5 is not None: A.append(('b0850', dict(base, pm10=pm, abs_pm10=abs(pm), S0850=x5, abs_pm50=abs(x5)), {'S': None, 'F': None}, b5.get('asof'), {}))
        else: miss['b0850'] = '08:10 프리마켓 값이 없음' if pm is None else (p5.get('why') or '08:50 프리마켓 값이 없음')
    b = board('post') if pre else None; F_c2 = F_c
    if b:
        rp = b['ref_price']; F_c2 = rp.get('F_c') or F_c
        if rp.get('S_o') and rp.get('S_c'):
            gS = 100 * (rp['S_o'] / rp['S_c'] - 1); gF = 100 * (rp['F_o'] / rp['F_c'] - 1) if rp.get('F_o') and rp.get('F_c') else None
            A.append(('post', dict(base, S0900=gS, F0845=gF, abs_gapS=abs(gS), abs_gapF=None if gF is None else abs(gF)), {'S': gS, 'F': gF}, b.get('asof'), {}))
            st['gS'], st['gF'] = gS, gF
    for k, T in (('b1000', '1000'), ('b1300', '1300'), ('b1450', '1450')):
        b = board(k) if pre else None
        if not b: continue
        rp, ob = b['ref_price'], b.get('observed') or {}; F_c2 = rp.get('F_c') or F_c2
        if not (rp.get('S_n') and rp.get('S_c')): continue
        pc = lambda x, c: None if not x or not c else 100 * (x / c - 1)
        aS, aF = pc(rp['S_n'], rp['S_c']), pc(rp.get('F_n'), rp.get('F_c')); hiS, loS = pc(ob.get('현물 고가(지금까지)'), rp['S_c']), pc(ob.get('현물 저가(지금까지)'), rp['S_c'])
        hiF, loF = ob.get('선물 고가(지금까지)'), ob.get('선물 저가(지금까지)'); gS, gF = pc(rp.get('S_o'), rp['S_c']), pc(rp.get('F_o'), rp.get('F_c'))
        ft = dict(base); ft.update({f'S{T}': aS, f'F{T}': aF, f'roS{T}': None if gS is None else aS - gS, f'roF{T}': None if (gF is None or aF is None) else aF - gF,
                                    f'rngS{T}': None if hiS is None or loS is None else hiS - loS, f'rngF{T}': None if not (hiF and loF and rp.get('F_c')) else 100 * (hiF - loF) / rp['F_c']})
        A.append((k, ft, {'S': aS, 'F': aF}, b.get('asof'), dict(now=aS, ext_hi=hiS, ext_lo=loS, park=base['park'])))
    b = board('b1540') if pre else None
    if b:
        ob = b.get('observed') or {}; own_d = ob.get('오늘 코스피200(%)'); fl = ob.get('마감 직전 선물(15:34)'); aF = 100 * (fl / F_c2 - 1) if fl and F_c2 else None
        if own_d is not None: A.append(('b1540', dict(base, S1530=own_d, rng_d=ob.get('오늘 하루 폭(%)'), basF=None if aF is None else aF - own_d), {'S': own_d, 'F': aF}, b.get('asof'), {}))
    def anchors(cid=None):
        out = []
        for key, ft, av, asof, hs in A:
            a = dict(key=key, label=LAB[key], asof=asof, S=_pred(P, key, 'S', ft, av['S'], cid), F=_pred(P, key, 'F', ft, av['F'], cid))
            a['use'] = (P['models'].get(f'{key}|S|reg') or P['models'].get(f'{key}|S|eve') or {}).get('use')
            if key in EXB: a['exp'] = EXB[key]
            if not cid: a['hl'] = _hl(P, key, hs)
            if a['S'] or a['F']: out.append(a)
        return out
    lv = {}
    L = ((pre or eve or b20 or {}).get('ladders') or {})
    for side, k in (('hi', 'S_c_up'), ('lo', 'S_c_dn')):
        if k in L and L[k].get('q'): lv[side] = L[k]['q']
    res = dict(src='기록', built=now().strftime('%Y-%m-%d %H:%M KST'), for_date=d, base=dict(S_c=S_c, F_c=F_c2 or F_c), anchors=anchors(), levels=lv, buckets=BUCK,
               model=dict(fitted=P.get('fitted'), n=P.get('n')), approved=ap, grade=GRADE)
    if miss: res['miss'] = miss
    show = [c for c in (P.get('show') or []) if c in CANDS]; top = P.get('top')
    if top in show: res['cand'] = dict(id=top, label=CANDS[top]['label'], board=CANDS[top]['board'], anchors=anchors(top), missing=[c for c in CANDS[top]['mu'] + CANDS[top]['sc'] if base.get(c) is None])
    res['merged'] = [dict(id=c, label=CANDS[c]['label'], board=CANDS[c]['board'], anchors=anchors(c)) for c in ap if c in show]
    os.makedirs(LOGD, exist_ok=True); lf = os.path.join(LOGD, d + '.json')
    try: old = json.load(open(lf, encoding='utf-8'))
    except Exception: old = {}
    try: pj = json.load(open(os.path.join(OUT, 'path.json'), encoding='utf-8')); res['prev_day'] = pj['for_date'] if pj.get('for_date') and pj['for_date'] < d else pj.get('prev_day')
    except Exception: pass
    tget = lambda key, I: (lambda m: None if not m or TIERK.get(key) not in ap else (m['cut'], m['T'], m['ao']))(((P.get('tier') or {}).get(key) or {}).get(I))
    if old.get('src') == '기록':                             # 고정: 한 번 그린 판은 다시 그리지 않는다(06:50판만 그래프가 시작되는 08:00 전까지 고칠 수 있음)
        fz = now().strftime('%Y-%m-%d %H%M') >= d + ' 0800'
        def keep(new, prev):
            pk = {a['key']: a for a in (prev or [])}
            return [pk[a['key']] if a['key'] in pk and (a['key'] != 'pre' or fz) else a for a in new]
        res['anchors'] = keep(res['anchors'], old.get('anchors'))
        if res.get('cand') and (old.get('cand') or {}).get('id') == res['cand']['id']: res['cand']['anchors'] = keep(res['cand']['anchors'], old['cand'].get('anchors'))
        om = {m['id']: m for m in old.get('merged') or []}
        for m in res['merged']:
            if m['id'] in om: m['anchors'] = keep(m['anchors'], om[m['id']].get('anchors'))
        if fz and old.get('levels'): res['levels'] = old['levels']
        if fz and old.get('built'): res['first_built'] = old.get('first_built') or old['built']
        if fz and {a['key'] for a in res['anchors']} == {a['key'] for a in old.get('anchors') or []} and (old.get('miss') or {}) == miss and os.path.exists(os.path.join(OUT, 'path.json')): return old   # 새 판이 없으면 그대로(그린 시각도 그대로)
    res['tier'] = tiers_for(res['anchors'], tget)
    if old.get('src') == '기록':                             # 이미 그린 판의 세기는 그때 적은 그대로(그림과 같은 규칙)
        kept = {a['key'] for a in old.get('anchors') or []} - (set() if fz else {'pre'}); res['tier'].update({k: v for k, v in (old.get('tier') or {}).items() if k in kept})
    try:                                                   # 10:00 이후 예측 칸(2026-12-28): 10:00판이 나온 때 한 번 만들고 그 뒤로는 그대로
        from reach import ten as TN
        t10 = TN.today(d, P.get('ten'), board('b1000') if pre else None, next((a for a in res['anchors'] if a['key'] == 'b1000'), None), old.get('ten') if old.get('src') == '기록' else None, res['built'])
        if t10: res['ten'] = t10
    except Exception as e: print('10:00 이후 예측을 만들지 못함(그래프는 그대로):', type(e).__name__, str(e)[:160], flush=True)
    json.dump(res, open(os.path.join(OUT, 'path.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump({**res, **{k: old[k] for k in ('actual', 'hl') if k in old}}, open(lf, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    if verbose: print('예측 그래프', d, '·', [a['key'] for a in res['anchors']], '· 후보', (res.get('cand') or {}).get('id'), flush=True)
    return res


if __name__ == '__main__':
    ap_ = argparse.ArgumentParser(); ap_.add_argument('--fit', action='store_true'); ap_.add_argument('--draw', action='store_true'); ap_.add_argument('--bars'); ap_.add_argument('--deriv'); ap_.add_argument('--alert', default='')
    a = ap_.parse_args()
    if a.fit:
        newly = fit(a.bars, a.deriv)
        if a.alert:                                          # 새로 통과한 후보가 있으면 승인 요청 글(워크플로가 kakao_send.py 로 보냄 — 2026-12-24 알림 정리 뒤로는 종류를 밝히지 않은 글이라 웹판 알림함으로만 감)
            seen_f = os.path.join(ROOT, 'reach', 'out', 'path_asked.json')
            try: seen = set(json.load(open(seen_f)))
            except Exception: seen = set()
            new = [r for r in newly if r['id'] not in seen and not r['approved']]
            if new:
                open(a.alert, 'w', encoding='utf-8').write('[장중 도달 확률 · 예측 그래프] 후보 자료가 통과 기준을 넘었습니다 — 승인 요청\n' + '\n'.join(f"· {r['label']}({r['board']}): 개선 {r['imp']}% · p {r['p']} · 시험 {r['n_test']}일" + (' · 등록한 실험 — 여러 개를 함께 시험하므로 등록 뒤 성적도 함께 보세요' if r.get('kind') == 'exp' else '') for r in new)
                                                         + '\n웹판 예측 그래프 아래 후보 그래프와 날짜별 채점을 보시고, Claude 대화에 "후보 승인"이라고 말씀해 주세요. 투자 권유 아님')
                json.dump(sorted(seen | {r['id'] for r in new}), open(seen_f, 'w'))
    if a.draw or a.fit: draw(verbose=True)
