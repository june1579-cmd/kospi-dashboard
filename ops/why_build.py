#!/usr/bin/env python3
"""수익이 나지 않는 이유 — why-test 워크플로 결과(why_test.json)를 총괄 웹판 칸 자료(docs/ops/data/why.json)로 줄인다. 2026-12-13 사용자 요청.
쓰는 법: python ops/why_build.py <why_test.json> [실행 번호]   (숫자는 전부 결과 파일에서 읽고, 글만 여기에 있다)"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]; run = sys.argv[2] if len(sys.argv) > 2 else ''
O = json.load(open(src, encoding='utf-8')); T, I, D = O['theme'], O['index'], O['daily']
V = {(r['name'], r['pick']): r for r in T['variants']}
m = lambda x, k='mean': None if not x else x[k]
s2 = lambda v: '확인 불가' if v is None else f'{v:+.2f}%'


def row(label, name, pick='대장주', note=''):
    r = V.get((name, pick))
    if not r: return None
    return dict(label=label, n=m(r['all'], 'n'), mean=m(r['all']), win=m(r['all'], 'win'), t=m(r['all'], 't'), y25=m(r['y25']), front=m(r['front']), back=m(r['back']), ok=r['ok'], note=note)


def irow(label, keys, veh, pat, note=''):
    r = next((x for x in I['rows'] if x['keys'] == keys and x['veh'] == veh and x['pat'] == pat), None)
    if not r: return None
    return dict(label=label, n=m(r['all'], 'n'), mean=m(r['all']), win=m(r['all'], 'win'), t=m(r['all'], 't'), y25=None, front=m(r['front']), back=m(r['back']), ok=r['ok'], note=note,
                fn=m(r['front'], 'n'), bn=m(r['back'], 'n'))


def brow(label, t, veh, pat, side, note=''):
    r = next((x for x in I['base'] if x['t'] == t and x['veh'] == veh and x['pat'] == pat and x['side'] == side), None)
    return dict(label=label, n=m(r['all'], 'n'), mean=m(r['all']), win=m(r['all'], 'win'), t=m(r['all'], 't'), y25=None, front=m(r['front']), back=m(r['back']),
                ok=bool(r['front'] and r['back'] and r['front']['mean'] > 0 and r['back']['mean'] > 0), note=note)


def orow(label, key, note=''):
    r = I['overnight']['trade'][key]
    return dict(label=label, n=m(r['all'], 'n'), mean=m(r['all']), win=m(r['all'], 'win'), t=m(r['all'], 't'), y25=None, front=m(r['front']), back=m(r['back']), ok=r['ok'], note=note)


def drow(label, name, pick, note=''):
    r = next((x for x in D['rows'] if x['name'] == name and x['pick'] == pick), None)
    return dict(label=label, n=m(r['all'], 'n'), mean=m(r['all']), win=m(r['all'], 'win'), t=m(r['all'], 't'), y25=None, front=m(r['front']), back=m(r['back']), ok=r['ok'], note=note)


st = T['study']; dc = {k: m(v['all']) for k, v in T['decomp'].items()}
mis = {x['key']: x for x in I['mismatch']}; ov = I['overnight']['parts']
can = [r for r in T['variants'] if not r['name'].startswith('들어가는 시각') and '세금이 없다면' not in r['name']]          # 실제로 할 수 있는 꼴(미리 알았다는 가정·세금 가정 제외)
can_ok = [r for r in can if r['ok']]
hedge_ok = [r for r in can_ok if '선물 매도' in r['name']]
iok = [r for r in I['rows'] if r['ok']]
istrong = [r for r in iok if r['excess'] and r['excess']['mean'] > 0 and (r['excess']['t'] or 0) >= 2 and r['all']['n'] >= 40]
cost = -(dc['slip'] + dc['fee'])
E = lambda off, pick: m(V[(f'들어가는 시각 {off:+d}분 · 식으면 나옴', pick)]['all'])
G = lambda off, pick: m(V[(f'들어가는 시각 {off:+d}분 · 비용 전', pick)]['all'])
keep = lambda xs: [x for x in xs if x]

out = dict(
    built=O['built'], run=run,
    scope=f"테마 쪽 = PC 분봉 수집기 자료 {len(T['days'])}거래일({T['days'][0]}~2025-12-10 · 2026-09-04~{T['days'][-1]}), 강세로 올라선 순간 {T['counts']['on']:,}건 전부 · "
          f"지수 쪽 = {I['start']}~{I['end']} {I['n_days']}거래일 · 일봉 = {D['span'][0]}~{D['span'][1]}",
    head='신호가 틀려서가 아니라, 신호가 켜질 때는 이미 올라 있어서입니다. 판정 뒤에 사면 비용 전 손익이 0이라 비용만큼 집니다.',
    reasons=[
        dict(t='강세 판정은 오른 뒤에 켜집니다', b=f"테마 평균은 판정 전 60분 동안 {-st['theme']['-12']:+.2f}%p 올랐고 판정 뒤 60분은 {st['theme']['12']:+.2f}%p 입니다. "
             f"대장주는 판정 전 60분 {-st['lead']['-12']:+.2f}% · 판정 뒤 60분 {st['lead']['12']:+.2f}%. 판정은 '올랐다'는 확인이고 '오를 것'이라는 예고가 아닙니다."),
        dict(t=f'종목 단타 한 번의 비용이 {cost:.2f}%p 입니다', b=f"대장주 거래 손익을 갈라 보면 시장 {dc['mkt']:+.2f} · 테마(시장 대비) {dc['rel']:+.2f} · 종목 고유 {dc['stock']:+.2f} · 호가 2칸 {dc['slip']:+.2f} · 수수료·세금 {dc['fee']:+.2f} "
             f"= 순 {dc['net']:+.2f}%. 손실 전부가 비용입니다. 판정 때 대장주는 이미 시가보다 {dc['lead_rise']:+.1f}% 올라 있습니다."),
        dict(t="'잘 맞는 부분'의 높은 적중률은 이미 지나간 움직임입니다", b=f"선물옵션 개장 직후 '강한 날': 전날 종가 대비 방향 적중 {mis['F1']['rec_hit']}% → 판단 시각(09:30) 뒤 방향 적중 {mis['F1']['trade_hit']}%. "
             f"예측한 쪽으로 09:30 전에 이미 {mis['F1']['before']:+.2f}% 움직였고 그 뒤는 {mis['F1']['after']:+.2f}% 입니다. "
             f"장중 도달 09:10판(저가 −1%)도 {mis['R3']['rec_hit']}% → {mis['R3']['trade_hit']}%, 통합 결론 코스피 방향도 {mis['V1']['rec_hit']}% → {mis['V1']['trade_hit']}%."),
        dict(t='지수 수익은 밤사이에 났고, 당일 청산은 그 구간을 갖지 못합니다', b=f"KODEX 200 1년: 밤사이(15:15 → 다음 날 시가) 하루 평균 {m(ov['밤사이(15:15 → 다음 날 시가)']['all']):+.2f}% · "
             f"09:30 → 15:15 는 {m(ov['09:30 → 15:15']['all']):+.2f}%. 모의투자 규칙은 그날 안에 정리하므로 오른 구간(밤사이)이 빠집니다."),
        dict(t='신호가 좋은 날을 가르지 못합니다', b=f"잘 맞는 부분 15개 신호를 단독·2개 겹침으로 1년 거래한 {len(I['rows']):,}꼴 가운데 앞·뒤 절반 모두 수익은 {len(iok)}꼴({100 * len(iok) / len(I['rows']):.1f}%), "
             f"그 가운데 같은 날 반대쪽으로 산 것보다 뚜렷이 나은(40건 이상) 것은 {len(istrong)}꼴입니다. 우연히 나올 수 있는 수준입니다."),
        dict(t='좋아 보였던 결과는 구간 효과였습니다', b=f"선물 매도(09:30 → 15:15)는 1년으로 보면 앞 절반 {brow('', 93000, 'fut', 'A', -1)['front']:+.2f}% · 뒤 절반 {brow('', 93000, 'fut', 'A', -1)['back']:+.2f}% 로 뒤집힙니다. "
             f"며칠 보유 + 선물 매도가 플러스로 나온 것도 같은 종목 무리와 견주면 {m(V[('5거래일 뒤 종가까지 + 시장 빼기(주도 종목 평균 대비)', '대장주')]['all']):+.2f}% 입니다(중소형주가 KODEX 200 보다 나았던 기간).")],
    path=dict(min=[5 * o for o in range(-12, 25)], theme=[st['theme'][str(o)] for o in range(-12, 25)], lead=[st['lead'][str(o)] for o in range(-12, 25)], all=[st['all'][str(o)] for o in range(-12, 25)], n=st['n']),
    entry=[dict(when=w, lead=E(o, '대장주'), all=E(o, '5종목 평균'), g_lead=G(o, '대장주'), g_all=G(o, '5종목 평균'), real=o > 0)
           for o, w in ((-14, '14분 먼저(가정)'), (-9, '9분 먼저(가정)'), (-4, '4분 먼저(가정)'), (1, '판정 직후(+1분)'), (6, '6분 뒤(앞선 시험)'))],
    dirs=[
        dict(d='비용 줄이는 길', v='비용 전 손익이 0이라 비용을 줄여도 0에 가까워질 뿐입니다.', rows=keep([
            row('지금대로(판정 직후 매수 · 식으면 매도)', '강세로 올라선 순간 · 바로 들어감 · 식으면 나옴'),
            row('세금이 없다고 가정(ETF 처럼)', '세금이 없다면(가정: ETF 처럼 매도세 0)', note='가정'),
            row('지정가 매수(체결 %d%%)' % round(100 * T['limit_fill'][1] / T['limit_fill'][0]), '지정가 매수(판정 때 값에 걸어 5분 안 체결될 때만) · 식으면 나옴'),
            row('수익 +1% 매도 추가', '수익 +1% 매도 추가'), row('점수 90 이상일 때만(거래 줄이기)', '점수 90 이상일 때만')])),
        dict(d='더 일찍 들어가는 길', v='지금 가진 자료(점수·오른 종목 비율·거래대금 쏠림)로 만든 앞선 신호는 모두 손실입니다. 가격보다 먼저 움직이는 새 자료가 필요합니다.', rows=keep([
            row('개장 직후 이미 강세(09:05~09:25)', '개장 직후 이미 강세(09:05~09:25) · 바로 들어감 · 식으면 나옴'),
            row('강세 문턱 아래 단계(점수 70↑) — %d%%만 나중에 강세' % round(100 * T['conv']['pre'][1] / T['conv']['pre'][0]), '강세 문턱 아래 단계(점수 70↑) · 바로 들어감 · 식으면 나옴'),
            row('점수가 빠르게 오르는 중', '점수가 빠르게 오르는 중(15분 +15) · 바로 들어감 · 식으면 나옴'),
            row('거래대금이 먼저 몰림(값은 아직)', '거래대금이 먼저 몰림(값은 아직) · 바로 들어감 · 식으면 나옴'),
            row('전날 마감 때 강세 → 다음 날 시가 매수 → 10:00', '전날 마감 때 강세 테마 · 다음 날 시가 매수 → 10:00')])),
        dict(d='더 길게 들고 가는 길', v='종목은 길게 들어도 같은 종목 무리보다 못합니다. 지수 밤사이 보유만 앞·뒤 절반 모두 플러스인데 아직 우연과 구분되지 않습니다.', rows=keep([
            row('종가까지', '종가까지'), row('다음 날 종가까지', '다음 날 종가까지'), row('5거래일 뒤 종가까지', '5거래일 뒤 종가까지'),
            row('5거래일 + 같은 종목 무리 대비', '5거래일 뒤 종가까지 + 시장 빼기(주도 종목 평균 대비)'),
            row('전날 15:16 매수 → 다음 날 시가', '전날 마감 때 강세 테마 · 15:16 매수 → 다음 날 시가'),
            drow('일봉 13개월: 마감 때 강세 → 5거래일', '마감 때 강세 테마 · 종가 매수 → 5거래일 뒤 종가', '대장주'),
            orow('지수: KODEX 200 15:15 매수 → 다음 날 시가(1년)', '밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200', note='할 수 있음 · t %.1f' % I['overnight']['trade']['밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200']['all']['t'])])),
        dict(d='매도·시장 빼기 쪽', v='장중에 시장을 빼도 그대로 손실이고, 선물 매도는 앞 절반과 뒤 절반이 반대입니다.', rows=keep([
            row('식으면 매도 + 선물 매도', '식으면 나옴 + 시장 빼기(선물 매도)'),
            row('5거래일 + 선물 매도(KODEX 200 대비)', '5거래일 뒤 종가까지 + 시장 빼기(선물 매도)', note='중소형주 효과'),
            brow('지수: 선물 매도 09:30 → 15:15(1년, 모든 날)', 93000, 'fut', 'A', -1),
            irow('지수: 위험 높은 날 쪽으로(코스피 대시보드, 선물)', ['K2'], 'fut', 'A')]))],
    counts=dict(theme_all=len(T['variants']), theme_can=len(can), theme_can_ok=len(can_ok), theme_hedge_ok=len(hedge_ok), index_all=len(I['rows']), index_ok=len(iok), index_strong=len(istrong)),
    watch=keep([irow('선물옵션 아침 06:37 방향 · 하락 추세 국면 · +1% 매도(선물)', ['F2'], 'fut', 'B'), irow('장중 도달 06:50판 고가 +1% · 하락 추세 국면 · +1% 매도(선물)', ['R2'], 'fut', 'B')]),
    needs=[
        dict(t='가격보다 10분쯤 먼저 움직이는 자료', b=f"판정보다 9~14분 먼저 대장주를 살 수 있었다면 거래당 {E(-9, '대장주'):+.2f}~{E(-14, '대장주'):+.2f}%(비용 뺀 뒤, 어느 종목이 대장주가 될지도 안다는 가정). "
             "점수·거래대금 쏠림으로는 못 만들었으므로 호가 잔량·체결 강도·종목별 수급처럼 값보다 앞서는 자료로 시험해야 합니다. 테마 주도 종목의 실시간 호가·체결 수집이 먼저입니다(수집 확대는 승인 사항)."),
        dict(t='보유 구간을 밤사이로 넓히는 시험', b=f"KODEX 200 을 15:15 에 사서 다음 날 시가에 팔면 하루 {orow('', '밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200')['mean']:+.2f}%"
             f"(앞 {orow('', '밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200')['front']:+.2f} · 뒤 {orow('', '밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200')['back']:+.2f}). "
             "모의투자의 '그날 안에 정리' 잠금 규칙을 바꿔야 시험할 수 있습니다(사용자 결정). 갭 하락을 그대로 맞는 위험이 있습니다."),
        dict(t='표본 늘리기(PC 자료 나머지 178일)', b=f"PC 에는 전 종목 1분봉 262일치가 있고 이번에는 {len(T['days'])}일만 올렸습니다(회선 속도 때문에). 나머지를 올리면 테마 쪽 결론을 1년으로 확인할 수 있습니다."),
        dict(t="적중률을 '판단 시각 뒤' 기준으로도 보이기", b="'가장 잘 맞는 부분' 칸에 전날 종가 대비 적중률만 있어 실제로 벌 수 있는 구간과 헷갈립니다. 판단 시각 뒤 적중률을 나란히 적어야 합니다."),
        dict(t='그만둘 것: 강세 판정 뒤 종목 단타', b=f"실제로 할 수 있는 {len(can)}꼴 가운데 앞·뒤 절반 모두 수익은 {len(can_ok)}꼴이고, 그 {len(hedge_ok)}꼴도 같은 종목 무리와 견주면 손실입니다.")],
    notes=['테마 구성·시가총액·주도 종목 목록은 지금 것을 지난 날에도 썼습니다.', "'먼저 들어감(가정)'은 나중에 강세가 될 테마와 대장주를 미리 안다는 조건이라 실제로는 얻을 수 없는 위쪽 한계입니다.",
           f"다시 계산한 강세 판정은 저장된 과거 계산과 {100 * T['valid']['same'] / T['valid']['n']:.1f}% 같았습니다(실시간 수집으로 쌓은 5일은 {100 * T['valid_rt']['same'] / T['valid_rt']['n']:.0f}%).",
           '지수 쪽 신호는 1년 전체를 보고 고른 것이라 실제보다 좋게 보일 수 있습니다.', '투자 권유 아님'])
import re
mns = lambda t: re.sub(r'(?<=[\s(·])-(?=\d)', '−', t)                 # 글 속의 빼기 표시를 표와 같은 글자로
for k in ('reasons', 'needs'):
    for r in out[k]: r['b'] = mns(r['b'])
p = os.path.join(ROOT, 'docs', 'ops', 'data', 'why.json')
with open(p, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, indent=1); f.write('\n')
print('썼음', p, os.path.getsize(p))
