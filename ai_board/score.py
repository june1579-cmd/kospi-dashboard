# -*- coding: utf-8 -*-
"""AI 경고판 채점(2026-12-14 업그레이드 U-1211-12, 사용자 승인 12/13 — 연구소 3단계 앞당김).

맞힐 것(사용자가 정함): "경고 단계 뒤 60거래일 안에 반도체 지수(SOX·코스피 전기전자) −15% 큰 하락이 기준선보다 잦은가"
  신호 날   종합 단계가 '경고' 이상인 날(한국 날짜, 그날 마지막 계산 값) — ai_board/stage_daily.csv 에 날마다 한 줄 쌓는다
  실제      그날까지 나온 SOX 마지막 종가에서, 그 뒤 60거래일(뉴욕 거래일, usx/sessions.py) 안의 가장 낮은 종가가 −15% 이하이면 '큰 하락'
  기준선    단계와 상관없이 같은 방법으로 잰 모든 날의 '큰 하락' 비율
  SOX 종가  docs/ai/data/market.json(판이 날마다 쌓는 SOX 종가). 60거래일 가운데 90% 넘게 종가가 있어야 그날을 채점(빠지면 '확인 불가'로 셈에서 뺌)
  코스피 전기전자 — 일별 자료를 받는 경로가 저장소에 없어 확인 불가(남은 일: 사용자 결정)
등급  자료 부족 = 끝난 신호 날 20일 미만 또는 끝난 기준선 날 60일 미만 · 관찰 = 신호 날 큰 하락 비율 > 기준선 비율 · 미달 = 그 밖
      통과 문턱은 사용자가 아직 정하지 않아 관찰까지만(pass_rule: null).
단계 기록은 2026-12-14 부터 쌓는다 — 그 전 날의 종합 단계는 기록이 없어 채우지 않는다(추정으로 채우지 않음).
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(TOP, 'usx'))
LOG = os.path.join(HERE, 'stage_daily.csv')
OUT = os.path.join(TOP, 'docs', 'ai', 'data', 'score.json')
H = 60; DROP = -15.0; COVER = 0.9; MIN_SIG = 20; MIN_BASE = 60
SIGNAL = ('경고', '위험')
RULE = '관찰 = 끝난 신호 날 20일·기준선 날 60일 이상이고 신호 날 큰 하락 비율이 기준선보다 높음 · 미달 = 그 밖 · 자료 부족 = 그 아래'


def _read_log():
    try:
        with open(LOG, encoding='utf-8') as f: return list(csv.DictReader(f))
    except FileNotFoundError: return []


def record(date_kst, composite, by):
    """그날(한국 날짜) 종합 단계를 한 줄로 — 같은 날은 마지막 계산 값으로 바꾼다."""
    rows = [r for r in _read_log() if r.get('date') != date_kst]
    c = composite or {}; cnt = c.get('counts') or {}
    rows.append({'date': date_kst, 'pos': '' if c.get('pos') is None else c['pos'], 'stage': c.get('stage') or '',
                 'counts': ' '.join(f'{k}{cnt.get(k, 0)}' for k in ('정상', '주의', '경고', '위험')), 'by': by})
    rows.sort(key=lambda r: r['date'])
    with open(LOG, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['date', 'pos', 'stage', 'counts', 'by']); w.writeheader(); w.writerows(rows)
    return rows


def _outcome(d_kst, sox, sess):
    """d_kst 에 알 수 있던 SOX 마지막 종가 → 그 뒤 60거래일 최저 종가 수익률(%). 안 끝났으면 None, 종가가 모자라면 'gap'."""
    ds = [x for x in sox if x < d_kst]                       # 한국 날짜 d 에는 뉴욕 d−1 까지의 종가만 나와 있음
    if not ds: return 'gap'
    d0 = ds[-1]
    end = sess.next_trading_day(d0, H).isoformat()
    if not sox or max(sox) < end: return None
    days, x = [], d0
    for _ in range(H):
        x = sess.next_trading_day(x); days.append(x.isoformat())
    have = [sox[k] for k in days if k in sox]
    if len(have) < COVER * H: return 'gap'
    return (min(have) / sox[d0] - 1) * 100


def build(log_rows):
    import sessions as sess
    mk = json.load(open(os.path.join(TOP, 'docs', 'ai', 'data', 'market.json'), encoding='utf-8'))
    sox = {str(r['date'])[:10]: float(r['close']) for r in mk if r.get('index') == 'SOX' and r.get('close') is not None}
    sox = dict(sorted(sox.items()))
    stage = {r['date']: r['stage'] for r in log_rows}
    sig, base, gaps, pending = [], [], 0, {'signal': 0, 'base': 0}
    days = sorted(set(stage) | {sess.next_trading_day(d).isoformat() for d in sox})   # 기준선: SOX 가 있는 모든 날(다음 한국 날짜로)
    for d in days:
        o = _outcome(d, sox, sess)
        is_sig = stage.get(d) in SIGNAL
        if o is None:
            pending['base'] += 1; pending['signal'] += int(is_sig); continue
        if o == 'gap': gaps += 1; continue
        base.append(o <= DROP)
        if is_sig: sig.append(o <= DROP)
    f = lambda a: round(100.0 * sum(a) / len(a), 1) if a else None
    if len(sig) < MIN_SIG or len(base) < MIN_BASE: grade = '자료 부족'
    else: grade = '관찰' if f(sig) > f(base) else '미달'
    last = log_rows[-1] if log_rows else {}
    return {'task': '경고 단계 뒤 60거래일 안에 반도체 지수(SOX·코스피 전기전자) −15% 큰 하락이 기준선보다 잦은가', 'set_by': '사용자(2026-12-13 승인, U-1211-12)',
            'signal': '종합 단계 경고 이상인 날', 'horizon_days': H, 'drop_pct': DROP, 'baseline': '단계와 상관없이 모든 날의 큰 하락 비율',
            'grade': grade, 'grade_rule': RULE, 'pass_rule': None,
            'sox': {'signal_days_done': len(sig), 'signal_hits': sum(sig), 'signal_rate': f(sig), 'base_days_done': len(base), 'base_hits': sum(base),
                    'base_rate': f(base), 'pending': pending, 'skipped_gaps': gaps, 'first_close': next(iter(sox), None), 'last_close': next(reversed(sox), None) if sox else None,
                    'src': 'docs/ai/data/market.json 의 SOX 종가'},
            'kospi_elec': {'grade': '확인 불가', 'why': '코스피 전기전자 지수 일별 자료를 받는 경로가 저장소에 없음 — 사용자 결정 필요(수집 경로)'},
            'stage_log': {'from': log_rows[0]['date'] if log_rows else None, 'days': len(log_rows), 'signal_days': sum(1 for r in log_rows if r['stage'] in SIGNAL),
                          'now': {'date': last.get('date'), 'stage': last.get('stage'), 'pos': last.get('pos')}, 'file': 'ai_board/stage_daily.csv',
                          'note': '종합 단계 기록은 2026-12-14 부터 — 그 전 날은 기록이 없어 채우지 않음'}}


def update(date_kst, composite, by):
    rows = record(date_kst, composite, by)
    out = build(rows)
    txt = json.dumps(out, ensure_ascii=False, indent=1, allow_nan=False)
    try:
        if open(OUT, encoding='utf-8').read() == txt: return out
    except FileNotFoundError: pass
    with open(OUT, 'w', encoding='utf-8') as f: f.write(txt)
    return out
