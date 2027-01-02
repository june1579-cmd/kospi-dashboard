# 모의투자 연구소 — 선물 10:00 매매의 '손실 회피법 조합 10위까지' 날마다 기록(연구 S-1227M · 2026-12-27 사용자 요청
#   "손실이 나고 있는 상태에서 반대 계약 증가시 손절 최고조건 조사 · 찾아낸 모든 손실회피법을 조합해서 전체합계가 가장높은 순으로 10위까지").
#   paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다). 계산만 한다: 주문 없음, 한국투자·KRX·카카오 호출 없음, 에이전트·장부·등록 장부·지금 설정을 바꾸지 않음.
#   무엇: '10시 이후 선물' 창과 같은 날·방향·비용에서, 대상(코스피200 선물 · 삼성전자 · 삼성전자 주식선물)마다 정해 둔 조합 10개와 '손실 중 반대 계약 손절' 8개(누구의 계약인가마다 첫째 7 + 세 대상 공통 1)를 썼다면 어땠을지를 날마다 적는다.
#   정의는 지난 18번(11-27~12-24)에서 합계가 큰 차례로 고른 것이다(손절 23,296가지 · 조합 11,796,480가지) — 무작위로 섞은 자료에서도 1위가 이만큼은 자주 나오므로 아직 쓰지 않고 기록만 한다.
#   정의·문턱·판정 기준은 고치지 않는다(paper/research/backlog.json S-1227M 의 pre). 새 조합은 가설을 backlog 에 먼저 적고 번호를 새로 받아 끝에 더한다.
#   차례: 쉬기 조건이 하나라도 걸리면 쉼 → 늦게 들어가기 조건을 모두 지키면 가장 늦은 시각에, 아니면 쉼 → 들어간 뒤 먼저 걸린 것으로 나옴. 손익·고점은 실제로 들어간 값부터, 수급의 기준은 10시부터 재고, 들어간 뒤의 신호만 본다.
#   아는 시각: 수급은 그 분이 끝난 뒤의 값(180초 안) → 다음 다음 봉 시가에 한 칸 불리하게 나온다. 손절 %는 봉 안에서 그 값에 닿으면 그 값(이미 넘어 시작했으면 시가)에 한 칸 불리하게.
#   2026-12-29 연구 S-1229C(사용자 요청 "10:15에 외국인 누적이 10시보다 반대쪽 …"): 조건 나5(10:15 외국인 반대면 10:16 에 나옴) · 늦5(반대가 아닐 때만 10:16 에 들어감)를 셀 수 있게 더함 — 정해 둔 조합·순위·판정은 그대로이고, 1위 조합에 하나씩 더한 기록은 paper/a10y.py 가 맡는다.
#   2026-12-29 연구 S-1229D(사용자 요청 "10:09 으로도 비교 분석"): 같은 18줄을 10:09 결정(모든 시각을 9분 뒤로)으로도 날마다 적는다 — a10r.json 의 combo9(build9). 10:00 쪽 정의·기록은 그대로.
#   만드는 것: docs/paper/data/a10r.json 의 combo · combo9 · paper/state/a10c.json(12-28 부터의 날마다 기록 — 한 번 적으면 고치지 않음).
from bisect import bisect_left, bisect_right
import numpy as np
from paper import agents as A
from paper import a10lib as L
from paper import a10r as R
from paper.after10 import TG, _cost, _won
from paper.core import simulate

FWD = '2026-12-28'                                         # 앞으로 쌓이는 날의 첫날
FWD9 = '2026-12-30'                                        # 10:09 결정으로 셈한 기록의 첫날(S-1229D — 정의를 적은 다음 거래일)
KEEP = 60                                                  # 웹판에 날짜별로 보일 최근 날 수
END, hm, r4 = R.END, R.hm, R.r4
UNTIL = {'10:30': 629, '11:00': 659, '12:00': 719, '끝까지': L.M_END}                       # 이 분까지의 신호만 봄
T_LATE = {'늦1': 100600, '늦2': 101100, '늦3': 100600, '늦4': 101600, '늦5': 101600}
# 수급 기록: 이름 → (파일, 칸, 나누는 수, 5초 기록이 비어 분 기록으로 대신한 날에 쓸 칸)
SRC = {'선물 외국인': ('', 'F', 1, None), '선물 기관합계': ('', 'f_orgn_ntby_qty', 1, 'fut_i_ct'), '선물 금융투자': ('', 'f_scrt_ntby_qty', 1, None), '선물 개인': ('', 'f_prsn_ntby_qty', 1, 'fut_p_ct'),
       '주식선물 외국인': ('_x', 's_frgn_ntby_tr_pbmn', 100, None), '코스피 외국인': ('_money', 'kospi_외국인', 1, None), '프로그램 NXT': ('_money', 'prog_kospi_nxt', 1, None)}
# 손실 중 반대 계약 손절 — 대상마다 '누구의 계약인가' 일곱 갈래의 첫째(정식 계산 combo10.json 에서 그대로 옮김). sg 1 = 그 투자자가 우리 반대쪽으로 · −1 = 우리 쪽으로(외국인이 던진 것을 받는 쪽)
#   meas: ten 10시보다 · best 들어간 뒤(10시부터) 가장 좋았던 때보다 · last 최근 span 분 · over 누적이 넘어감 · run 10시보다 반대인 채 size 분. x = 손실 문턱(%)
CUTS = {
    'fut': [
        {'who': '외국인 선물', 'src': '선물 외국인', 'sg': 1, 'unit': '계약', 'meas': 'last', 'span': 15, 'size': 300, 'x': 0.3, 'until': '12:00'},
        {'who': '기관합계 선물', 'src': '선물 기관합계', 'sg': -1, 'unit': '계약', 'meas': 'ten', 'span': 0, 'size': 400, 'x': 0.3, 'until': '12:00'},
        {'who': '금융투자 선물', 'src': '선물 금융투자', 'sg': -1, 'unit': '계약', 'meas': 'best', 'span': 0, 'size': 300, 'x': 0.3, 'until': '12:00'},
        {'who': '개인 선물', 'src': '선물 개인', 'sg': -1, 'unit': '계약', 'meas': 'last', 'span': 5, 'size': 50, 'x': 0.3, 'until': '12:00'},
        {'who': '외국인 주식선물', 'src': '주식선물 외국인', 'sg': 1, 'unit': '억원', 'meas': 'last', 'span': 10, 'size': 500, 'x': 0.3, 'until': '끝까지'},
        {'who': '외국인 코스피', 'src': '코스피 외국인', 'sg': 1, 'unit': '억원', 'meas': 'best', 'span': 0, 'size': 500, 'x': 1.0, 'until': '끝까지'},
        {'who': '프로그램 넥스트레이드', 'src': '프로그램 NXT', 'sg': 1, 'unit': '억원', 'meas': 'run', 'span': 0, 'size': 20, 'x': 1.0, 'until': '끝까지'},
    ],
    'sam': [
        {'who': '외국인 선물', 'src': '선물 외국인', 'sg': 1, 'unit': '계약', 'meas': 'best', 'span': 0, 'size': 300, 'x': 0.0, 'until': '11:00'},
        {'who': '기관합계 선물', 'src': '선물 기관합계', 'sg': -1, 'unit': '계약', 'meas': 'ten', 'span': 0, 'size': 400, 'x': 0.0, 'until': '끝까지'},
        {'who': '금융투자 선물', 'src': '선물 금융투자', 'sg': -1, 'unit': '계약', 'meas': 'last', 'span': 15, 'size': 300, 'x': 0.0, 'until': '끝까지'},
        {'who': '개인 선물', 'src': '선물 개인', 'sg': -1, 'unit': '계약', 'meas': 'over', 'span': 0, 'size': 300, 'x': 0.1, 'until': '11:00'},
        {'who': '외국인 주식선물', 'src': '주식선물 외국인', 'sg': 1, 'unit': '억원', 'meas': 'last', 'span': 15, 'size': 700, 'x': 0.0, 'until': '끝까지'},
        {'who': '외국인 코스피', 'src': '코스피 외국인', 'sg': 1, 'unit': '억원', 'meas': 'best', 'span': 0, 'size': 3000, 'x': 0.7, 'until': '끝까지'},
        {'who': '프로그램 넥스트레이드', 'src': '프로그램 NXT', 'sg': 1, 'unit': '억원', 'meas': 'run', 'span': 0, 'size': 30, 'x': 0.0, 'until': '10:30'},
    ],
    'sf': [
        {'who': '외국인 선물', 'src': '선물 외국인', 'sg': 1, 'unit': '계약', 'meas': 'best', 'span': 0, 'size': 300, 'x': 0.0, 'until': '10:30'},
        {'who': '기관합계 선물', 'src': '선물 기관합계', 'sg': -1, 'unit': '계약', 'meas': 'ten', 'span': 0, 'size': 400, 'x': 0.0, 'until': '10:30'},
        {'who': '금융투자 선물', 'src': '선물 금융투자', 'sg': -1, 'unit': '계약', 'meas': 'best', 'span': 0, 'size': 300, 'x': 0.3, 'until': '12:00'},
        {'who': '개인 선물', 'src': '선물 개인', 'sg': -1, 'unit': '계약', 'meas': 'over', 'span': 0, 'size': 300, 'x': 0.5, 'until': '끝까지'},
        {'who': '외국인 주식선물', 'src': '주식선물 외국인', 'sg': 1, 'unit': '억원', 'meas': 'last', 'span': 30, 'size': 700, 'x': 0.0, 'until': '끝까지'},
        {'who': '외국인 코스피', 'src': '코스피 외국인', 'sg': 1, 'unit': '억원', 'meas': 'best', 'span': 0, 'size': 3000, 'x': 0.7, 'until': '끝까지'},
        {'who': '프로그램 넥스트레이드', 'src': '프로그램 NXT', 'sg': 1, 'unit': '억원', 'meas': 'run', 'span': 0, 'size': 30, 'x': 0.0, 'until': '10:30'},
    ],
}
# 세 대상 모두에서 합계가 늘고 손실이 준 규칙 가운데 늘어난 몫의 합이 가장 큰 것(참고)
COMMON = {'who': '개인 선물', 'src': '선물 개인', 'sg': -1, 'unit': '계약', 'meas': 'over', 'span': 0, 'size': 300, 'x': 0.5, 'until': '끝까지'}
# 조합 — 대상마다 전체 합계가 큰 차례(방법 묶음마다 하나, 날마다 결과가 같은 묶음은 하나만). cut = CUTS 의 번호
COMBOS = {
    'fut': [
        dict(rest=['쉬1'], late=[], out=['나2'], pull=1.5, back=None, stop=None, cut=None),
        dict(rest=['쉬1'], late=[], out=[], pull=1.5, back=None, stop=None, cut=1),
        dict(rest=['쉬2'], late=[], out=['나2'], pull=1.5, back=None, stop=None, cut=None),
        dict(rest=['쉬2'], late=[], out=[], pull=1.5, back=None, stop=None, cut=1),
        dict(rest=['쉬1'], late=[], out=['나2'], pull=None, back=None, stop=None, cut=None),
        dict(rest=['쉬1', '쉬4'], late=[], out=['나2'], pull=None, back=None, stop=None, cut=None),
        dict(rest=['쉬1', '쉬4'], late=[], out=['나2'], pull=2.0, back=None, stop=None, cut=None),
        dict(rest=['쉬1'], late=[], out=[], pull=1.5, back=None, stop=None, cut=None),
        dict(rest=['쉬1'], late=[], out=['나1', '나2'], pull=None, back=None, stop=None, cut=None),
        dict(rest=['쉬1'], late=[], out=['나1', '나2'], pull=2.0, back=None, stop=None, cut=None),
    ],
    'sam': [
        dict(rest=['쉬1'], late=[], out=[], pull=2.0, back=None, stop=None, cut=2),
        dict(rest=['쉬1'], late=[], out=[], pull=2.0, back=None, stop=None, cut=1),
        dict(rest=['쉬1'], late=[], out=[], pull=None, back=700, stop=None, cut=2),
        dict(rest=['쉬1'], late=[], out=['나1'], pull=2.0, back=None, stop=None, cut=2),
        dict(rest=['쉬4'], late=[], out=['나1'], pull=2.0, back=None, stop=None, cut=2),
        dict(rest=['쉬1'], late=[], out=[], pull=None, back=700, stop=None, cut=None),
        dict(rest=['쉬4'], late=[], out=[], pull=2.0, back=None, stop=None, cut=2),
        dict(rest=['쉬1'], late=['늦2'], out=[], pull=2.0, back=None, stop=None, cut=1),
        dict(rest=['쉬1'], late=[], out=[], pull=2.0, back=None, stop=None, cut=None),
        dict(rest=['쉬4'], late=[], out=[], pull=None, back=700, stop=None, cut=3),
    ],
    'sf': [
        dict(rest=['쉬1'], late=[], out=[], pull=None, back=None, stop=None, cut=1),
        dict(rest=['쉬1'], late=[], out=[], pull=None, back=None, stop=None, cut=None),
        dict(rest=['쉬2'], late=[], out=[], pull=None, back=None, stop=None, cut=1),
        dict(rest=['쉬2'], late=[], out=[], pull=None, back=None, stop=None, cut=None),
        dict(rest=['쉬1'], late=[], out=[], pull=None, back=None, stop=None, cut=0),
        dict(rest=['쉬1', '쉬4'], late=[], out=[], pull=None, back=None, stop=None, cut=1),
        dict(rest=['쉬2'], late=[], out=[], pull=None, back=None, stop=None, cut=0),
        dict(rest=[], late=['늦3'], out=['나2', '나3'], pull=None, back=None, stop=None, cut=1),
        dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=0),
        dict(rest=['쉬1'], late=['늦3'], out=['나2'], pull=None, back=None, stop=None, cut=0),
    ],
}
# 고를 때 본 우연의 정도(GitHub 계산 paper-research-combo10, 2026-12-27): p = 수급 기록의 날짜를 바꿔 끼웠을 때 조합 1위가 이만큼 나온 비율 · p2 = 쉬기 재료까지 다시 고른 비율 · loo = 하루씩 빼고 고른 1위를 뺀 날에 댄 합계 · near = 한 칸 옆 크기 가운데 기준보다 낮지 않은 것
STUDY = {'id': 'S-1227M', 'stops': 23296, 'combos': 11796480, 'tg': {'fut': {'n': 18, 'more': 335637, 'p': 0.2, 'p2': 0.4167, 'med2': 27.1128, 'loo': 13.1262, 'loo_base': 21.7675, 'stop_better': 3558, 'stop_p': 0.4695, 'stop_loo': 11.2016, 'near': [[6, 4], [6, 4], [6, 4], [5, 4], [5, 3], [4, 3], [4, 3], [5, 5]]}, 'sam': {'n': 12, 'more': 2480148, 'p': 0.16, 'p2': 0.7233, 'med2': 15.3151, 'loo': 5.9304, 'loo_base': 8.3805, 'stop_better': 2890, 'stop_p': 0.0725, 'stop_loo': 5.2883, 'near': [[5, 5], [4, 3], [4, 3], [6, 6], [4, 3], [4, 2], [3, 1], [5, 5]]}, 'sf': {'n': 18, 'more': 97111, 'p': 0.1267, 'p2': 0.61, 'med2': 30.6036, 'loo': 17.4451, 'loo_base': 25.3288, 'stop_better': 2206, 'stop_p': 0.1745, 'stop_loo': 14.8303, 'near': [[4, 2], [4, 2], [6, 4], [5, 5], [4, 3], [4, 3], [3, 1], [5, 5]]}}}
CUT_NM = ['외국인 선물', '기관합계 선물', '금융투자 선물', '개인 선물', '외국인 주식선물', '외국인 코스피', '프로그램']


def cut_txt(c):
    dr, u, z = ('반대쪽' if c['sg'] > 0 else '우리 쪽'), c['unit'], c['size']; who = c['who']; q = who[-1]; j = '이' if '가' <= q <= '힣' and (ord(q) - 44032) % 28 else '가'
    s = {'ten': f'10시보다 {dr}으로 {z:,}{u} 이상 갔으면', 'best': f'들어간 뒤 가장 {"유리했던" if c["sg"] > 0 else "불리했던"} 때보다 {dr}으로 {z:,}{u} 이상 갔으면', 'last': f'최근 {c["span"]}분에 {dr}으로 {z:,}{u} 이상 갔으면', 'over': f'{dr} 누적 {z:,}{u} 이상이면', 'run': f'10시보다 {dr}인 채 {z}분 이어지면'}[c['meas']]
    return f'손실{"" if not c["x"] else f" {c["x"]:g}% 이상"}인데 {who}{j} {s} 손절' + ('' if c['until'] == '끝까지' else f' ({c["until"]}까지만 봄)')


TXT = {'쉬1': '10시 값이 전날 저가에서 우리 쪽으로 2.2% 넘게 가 있으면 쉼', '쉬2': '09:30~10:00 에 연기금이 코스피를 우리 쪽으로 590억 넘게 매매했으면 쉼', '쉬3': '09:30~10:00 에 개인이 코스피를 반대쪽으로 780억 넘게 매매했으면 쉼',
       '쉬4': '09:30~10:00 에 넥스트레이드 프로그램이 우리 쪽으로 440억 넘게 매매했으면 쉼', '나1': '10:20 에 개인의 코스피가 10시보다 반대쪽이면 나옴', '나2': '12:00 에 손익이 +0.3% 아래면 나옴', '나3': '10:20 에 외국인 선물이 10시보다 반대쪽이고 손실이면 나옴',
       '나4': '10:10 에 투신·사모의 코스닥이 10시보다 반대쪽이면 나옴', '늦1': '10:05 에 개인의 코스피 누적이 우리 쪽일 때만 10:06 에 들어감', '늦2': '10:10 까지 투신·사모가 코스닥을 우리 쪽으로 더 매매했을 때만 10:11 에 들어감',
       '늦3': '10:05 에 연기금의 코스닥 누적이 우리 쪽일 때만 10:06 에 들어감', '늦4': '10:15 에 프로그램 차익 누적이 우리 쪽일 때만 10:16 에 들어감',
       '나5': '10:15 에 외국인 선물이 10시보다 반대쪽이면 나옴', '늦5': '10:15 에 외국인 선물이 10시보다 반대쪽이 아닐 때만 10:16 에 들어감'}


def parts(c, tg):
    """조합을 보이는 글로: [(짧은 이름, 뜻)]"""
    p = [(k, TXT[k]) for k in c['rest'] + c['late'] + c['out']]
    if c['pull']: p.append((f'꺾임 {c["pull"]:g}%', f'고점(매도는 저점)에서 {c["pull"]:g}% 꺾이면 나옴'))
    if c['back']: p.append((f'외국인 반대 {c["back"]:,}계약', f'외국인 선물 누적이 가장 유리했던 때보다 {c["back"]:,}계약 반대로 가면 나옴'))
    if c['stop']: p.append((f'손절 {c["stop"]:g}%', f'들어간 값에서 {c["stop"]:g}% 불리해지면 바로 나옴'))
    if c['cut'] is not None: p.append((f'손절 · {CUT_NM[c["cut"]]}', cut_txt(CUTS[tg][c['cut']])))
    return p


class Judge:
    """그날 수급이 알려 주는 것(대상과 무관한 판단)과 분마다의 값"""
    def __init__(self, D, sub):
        self.D, self.sub, self._v = D, sub, {}; fn = {c[0]: c[4] for c in R.CANDS}
        self.rest = {k: fn[k](D, 'fut')[0] == 'r' for k in ('쉬1', '쉬2', '쉬3', '쉬4')}; self.late = {k: fn[k](D, 'fut')[0] == 'e' for k in ('늦1', '늦2', '늦3', '늦4')}
        self.n1, self.n4 = fn['나1'](D, 'fut')[0] == 'x', fn['나4'](D, 'fut')[0] == 'x'; v = D.move('', 'F', D.tm.sig, D.tm.sec(620 * 60), R.ST10, R.STT); self.n3 = v is not None and v < 0
        self.m0 = D.tm.m0; self.v15 = D.move('', 'F', D.tm.sig, D.tm.sec(615 * 60), R.ST10, R.STT); self.n5 = self.v15 is not None and self.v15 < 0; self.late['늦5'] = not self.n5      # S-1229C

    def mins(self, src):
        """[10:00:00 앞의 마지막 값, 10:00 분이 끝났을 때, 10:01 분이 끝났을 때 …] (없거나 180초 넘게 오래됐으면 nan). 10시 값이 없으면 None"""
        if src not in self._v:
            sfx, col, k, alt = SRC[src]; q = self.D.ser('_money', alt) if self.sub and alt else self.D.ser(sfx, col); r = None
            if q is not None and len(q[0]):
                v0 = L.sig_at(q[0], q[1], self.D.tm.sig, R.ST10)
                if v0 is not None: r = np.concatenate([[v0], L.minute_vals(q[0], q[1], self.m0)[1]]) / k
            self._v[src] = r
        return self._v[src]


def back_min(J, size, m_in):
    """외국인 선물 누적이 10시부터 가장 유리했던 때보다 size 계약 반대로 가 있는 첫 분(들어간 봉의 앞 분부터 봄) — 10:01 에 들어가면 지금의 외국인 반대와 같다"""
    x = J.mins('선물 외국인'); s = J.D.s; ref = s * x[0]
    for i in range(1, len(x)):
        v = s * x[i]
        if v != v: continue
        ref = max(ref, v)
        if J.m0 + i - 1 >= m_in - 1 and ref - v >= size: return J.m0 + i - 1
    return None


def cut_min(J, c, m_in, pl):
    """손실이 x% 를 넘고 그 투자자가 정한 만큼 갔던 첫 분"""
    x = J.mins(c['src'])
    if x is None: return None
    y = c['sg'] * J.D.s * x; ref, run, z = y[0], 0, c['size']; m1 = UNTIL[c['until']] + (0 if c['until'] == '끝까지' else J.D.tm.ck)
    for i in range(1, len(y)):
        m = J.m0 + i - 1
        if m > m1: return None
        if y[i] != y[i]: continue
        ref = max(ref, y[i]); run = run + 1 if y[0] - y[i] > 0 else 0
        if m < m_in: continue
        k = c['meas']
        ok = (y[0] - y[i] >= z) if k == 'ten' else (ref - y[i] >= z) if k == 'best' else (i >= c['span'] and y[i - c['span']] - y[i] >= z) if k == 'last' else (-y[i] > 0 and -y[i] >= z) if k == 'over' else run >= z
        if ok:
            p = pl(m)
            if p is not None and p < -c['x']: return m
    return None


def trade(J, tg, mult, c):
    """하루 · 한 조합의 결과: [한 일, 들어간 시각, 나온 시각, 까닭, 순수익 %, 원]. 한 일 = '쉼' 또는 '거래'"""
    D = J.D; T = D.tm; why = [k for k in c['rest'] if J.rest[k]] + [k for k in c['late'] if not J.late[k]]
    if why: return ['쉼', None, None, '·'.join(why), None, None]
    b, s = D.days[tg], D.s; t_in = max([T.tin] + [T.t(T_LATE[k]) for k in c['late']]); i0, end = bisect_left(b.t, t_in), bisect_left(b.t, END[tg])
    if i0 >= end: return ['쉼', None, None, '봉 없음', None, None]
    raw, m_in = float(b.o[i0]), t_in // 10000 * 60 + t_in // 100 % 100; at = lambda t: min(max(bisect_left(b.t, t), i0 + 1), end)
    def pl_before(t):                                      # 시각 t 앞 마지막 봉 종가로 본 손익(%)
        j = bisect_left(b.t, t); return None if j <= i0 or j >= len(b.t) else s * (float(b.c[j - 1]) / raw - 1) * 100
    def pl_min(m):                                         # 분 m 이 끝났을 때의 손익(%)
        j = bisect_right(b.t, int(L.hms(m * 60)) + 59) - 1; return None if j < i0 else s * (float(b.c[j]) / raw - 1) * 100
    ev = []                                                # (봉 × 2 — 시가 0 · 봉 안 1, 까닭의 차례, 까닭)
    if '나5' in c['out'] and J.n5 and t_in < T.t(101600): ev.append((2 * at(T.t(101600)), 0, '나5'))
    if '나1' in c['out'] and J.n1: ev.append((2 * at(T.t(102100)), 1, '나1'))
    if '나2' in c['out']:
        p = pl_before(T.t(120000))
        if p is not None and p < 0.3: ev.append((2 * at(T.t(120000)), 2, '나2'))
    if '나3' in c['out'] and J.n3:
        p = pl_before(T.t(102000))
        if p is not None and p < 0: ev.append((2 * at(T.t(102100)), 3, '나3'))
    if '나4' in c['out'] and J.n4 and t_in < T.t(101000): ev.append((2 * at(T.t(101100)), 4, '나4'))
    if c['pull']:
        j = L.pull_bar(b.t, b.h, b.l, i0, s, c['pull'])
        if j is not None: ev.append((2 * min(j + 1, end), 5, '꺾임'))
    if c['back']:
        m = back_min(J, c['back'], m_in)
        if m is not None: ev.append((2 * at(L.out_after_minute(m, END[tg])), 6, '외국인 반대'))
    if c['cut'] is not None:
        m = cut_min(J, c['cut'] if isinstance(c['cut'], dict) else CUTS[tg][c['cut']], m_in, pl_min)
        if m is not None: ev.append((2 * at(L.out_after_minute(m, END[tg])), 7, '손절(반대 계약)'))
    lim = None
    if c['stop']:
        lim = raw * (1 - s * c['stop'] / 100)
        for j in range(i0, end):
            if s * ((float(b.l[j]) if s > 0 else float(b.h[j])) - lim) <= 0: ev.append((2 * j + (0 if s * (float(b.o[j]) - lim) < 0 else 1), 8, f'손절 {c["stop"]:g}%')); break
    ev = sorted(e for e in ev if e[0] < 2 * end)
    if ev and ev[0][0] % 2:                                # 봉 안에서 손절 값에 닿음
        j = ev[0][0] // 2; e_in, e_out, cc = raw + s * b.slip(raw), lim - s * b.slip(lim), _cost(b)
        return ['거래', hm(b.t[i0]), hm(b.t[j]), ev[0][2], r4(s * (e_out / e_in - 1) * 100 - cc['fee_pct'] * 2 - cc['sell_tax_pct']), _won(b, dict(px_in=round(e_in, 4), px_out=round(e_out, 4)), s, mult)]
    r = simulate(b, s, t_in, int(b.t[ev[0][0] // 2]) if ev else END[tg])
    if r is None: return ['쉼', None, None, '봉 없음', None, None]
    return ['거래', hm(r['t_in']), hm(r['t_out']), '·'.join(e[2] for e in ev if e[0] == ev[0][0]) if ev else '종가', r4(r['net']), _won(b, r, s, mult)]


ONE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None)
ROWS = {tg: COMBOS[tg] + [dict(ONE, cut=i) for i in range(7)] + [dict(ONE, cut=COMMON)] for tg in COMBOS}      # 조합 10 · 갈래마다 손절 7 · 세 대상 공통 손절 1


def one_day(X, d, tm=L.TM0):
    """그날의 기록(거래가 없던 날은 None): 방향 · 기준(종가까지) · 대상마다 18줄. tm = 결정 시각 묶음(비우면 10:00)"""
    fl, sub = A.a10_flow(X, d, tm.sig)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], tm.sig, L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; D = R.Dy(X, d, s, fl, tm); J = Judge(D, sub); out = dict(v0=int(round(v0)), side=s, **({'sub': 1} if sub else {}), b={}, r={})
    for tg, nm, mult, unit in TG:
        if tg == 'sam' and s < 0: continue                 # 삼성전자 현물은 매수하는 날만
        b = D.days[tg]; q = None if b is None else R._res(b, tg, s, tm.tin, END[tg], mult)
        if q is not None: out['b'][tg] = q; out['r'][tg] = [trade(J, tg, mult, c) for c in ROWS[tg]]
    return out if 'fut' in out['b'] else None


def score(days, ds, tg, k):
    q = [(days[d]['b'][tg], days[d]['r'][tg][k]) for d in ds if tg in days[d]['b'] and k < len(days[d]['r'].get(tg, []))]; res = lambda z: None if z[4] is None else [z[4], z[5]]
    a, b = R.stat([res(z) for _, z in q]), R.stat([g for g, _ in q])
    a.update(chg=sum(1 for g, z in q if z[4] is None or abs(z[4] - g[0]) > 1e-9), dl=r4((a['lsum'] or 0) - (b['lsum'] or 0)), ds=r4((a['sum'] or 0) - (b['sum'] or 0)), base=b); return a


def build(X, dates, now, state=None, tm=L.TM0, fwd=FWD):
    """(웹판 자료, 새 기록). 12-28 부터의 날은 처음 계산한 기록을 그대로 둔다(뒤에 자료가 고쳐져도 안 바뀜). tm · fwd = 결정 시각 묶음과 앞으로의 기록이 시작된 날(비우면 10:00 · 12-28)"""
    state = dict(state or {}); frozen = dict(state.get('days') or {}); days = {}; redo = 0; stamp = now.strftime('%Y-%m-%d %H:%M')
    for d in [x for x in dates if x >= A.A10_FROM]:
        r = one_day(X, d, tm)
        if d >= fwd and d in frozen:
            if r is None or r['b'] != frozen[d]['b'] or r['r'] != frozen[d]['r']: redo += 1
            r = {k: v for k, v in frozen[d].items() if k != 'at'}
        elif r is not None and d >= fwd: frozen[d] = dict(r, at=stamp)
        if r is not None: days[d] = r
    past, aft = [d for d in sorted(days) if d < fwd], [d for d in sorted(days) if d >= fwd and d not in R.LATE]; tgs = {}      # 개장이 늦은 날은 성적·판정에서 뺌(U-0101-4, 2027-01-02)
    for tg, *_ in TG:
        rows = []
        for k, c in enumerate(ROWS[tg]):
            kind = 'combo' if k < 10 else 'cut' if k < 17 else 'common'; f = score(days, aft, tg, k)
            it = dict(k=k, kind=kind, past=score(days, past, tg, k), fwd=f, verdict=R.verdict(f))
            if kind == 'combo': it.update(rank=k + 1, parts=[[tm.txt(z) for z in p] for p in parts(c, tg)])
            else: q = c['cut'] if kind == 'common' else CUTS[tg][c['cut']]; it.update(who='세 대상 공통' if kind == 'common' else CUT_NM[k - 10], txt=tm.txt(cut_txt(q)))
            rows.append(it)
        tgs[tg] = dict(base=dict(past=R.stat([days[d]['b'].get(tg) for d in past]), fwd=R.stat([days[d]['b'].get(tg) for d in aft])), rows=rows, study=STUDY['tg'][tg])
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), study=dict(id=STUDY['id'], stops=STUDY['stops'], combos=STUDY['combos']), fwd_from=fwd, need=dict(chg=R.NEED_CHG, n=R.NEED_N), n=dict(past=len(past), fwd=len(aft)), past=[past[0], past[-1]] if past else None, tg=tgs,
               days=[dict(d=d, live=int(d >= fwd), **R.late_tag(d), side=days[d]['side'], b=days[d]['b'], r=days[d]['r']) for d in sorted(days)[-KEEP:]], redo=redo)
    return doc, dict(study='S-1227M', note='선물 10:00 손실 회피법 조합·반대 계약 손절의 날마다 기록 — 한 번 적으면 고치지 않음(paper/a10c.py)', days=frozen)


def build9(X, dates, now, prev=None):
    """10:09 결정의 같은 18줄(a10r.json 의 combo9, 연구 S-1229D). prev = 앞 계산의 combo9 — 12-30 부터의 날은 거기 적힌 것을 그대로 쓴다(따로 상태 파일 없음)"""
    old = {q['d']: {k: v for k, v in q.items() if k not in ('d', 'live', 'late')} for q in (prev or {}).get('days') or [] if q['d'] >= FWD9}
    doc, _ = build(X, dates, now, dict(days=old), L.TM9, FWD9); doc['study'] = dict(id='S-1229D'); doc['tm'] = R.hm(L.hms(L.T_SIG9))
    for t in doc['tg'].values(): t.pop('study', None)      # 우연의 정도는 10:00 으로 고를 때 셈한 것이라 넣지 않는다(두 시각의 순위는 a10r.json 의 cross)
    return doc


def summary(doc):
    out = []
    for tg, nm, *_ in TG:
        t = doc['tg'][tg]; b = t['base']; out.append(f"  {nm} 기준(종가까지): 지난 날 {b['past']['n']}번 {b['past']['sum']} · 앞으로 {b['fwd']['n']}번 {b['fwd']['sum']}")
        for it in t['rows'][:3] + t['rows'][-1:]: p, f = it['past'], it['fwd']; out.append(f"    {it.get('rank') or it['who']} | 지난 날 {p['sum']} 손실 {p['lsum']} | 앞으로 바뀐 날 {f['chg']}/{f['base']['n']} 합계 {f['sum']} 손실 {f['lsum']} | {it['verdict']}")
    return out
