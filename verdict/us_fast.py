# 통합 결론 — 간밤 미국 장(S&P500) 마감 직후 값 먼저 받기(2026-12-05 사용자 요청 "쓰이는 자료는 실시간으로 최대한 빠르게 추가").
# 「간밤 S&P500 등락」 판은 선물옵션 계산(06:37, 미국 일봉이 확정되는 뉴욕 16:30 뒤)이 끝나야 들어왔다. 뉴욕 장은 한국 06:00(서머타임 05:00)에 끝나므로 그 사이 30~40분이 빈다.
# 이 파일은 통합 결론 계산 바로 앞에서 돌며, 선물옵션 쪽 확정 값이 아직 없고 뉴욕 장이 끝났을 때만 야후 공개 일봉(^GSPC)을 한 번 받아 verdict/data/us_fast.json 에 적는다.
#   · 값의 정의는 선물옵션(fo/build.py overnight)과 같다: 기준일(한국 거래일) 종가 뒤에 끝난 미국 장들의 누적 등락(%) = 가장 늦게 끝난 미국 종가 ÷ 기준일보다 앞선 마지막 미국 종가 − 1
#   · 마감 직후 값이라 '잠정'이다(종가 확정 전 값과 소수 둘째 자리쯤 다를 수 있음). 선물옵션 06:37 확정 값이 오면 통합 결론은 그 값을 쓴다(verdict/build.py 의 순서).
#   · 로그인·비밀값 없음. 받지 못하면 아무것도 적지 않는다(추정으로 채우지 않음). 뉴욕 장이 아직 안 끝났거나 확정 값이 이미 있으면 야후를 부르지 않는다.
#   python verdict/us_fast.py            평소
#   python verdict/us_fast.py --force    확정 값이 있어도 받아서 견줘 보기만 함(파일은 쓰지 않음 — 시험용)
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
OUT = P('verdict', 'data', 'us_fast.json'); KST = timezone(timedelta(hours=9)); NY = ZoneInfo('America/New_York')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
URL = 'https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?range=1mo&interval=1d'
GRACE = 60          # 뉴욕 16:00 뒤 이만큼(초) 지나야 그날 값을 '끝난 장'으로 본다


def base_date():
    """기준일 = 코스피 종가가 들어온 마지막 한국 거래일(verdict/build.py 의 D0 와 같은 정의)"""
    last = None
    for r in csv.DictReader(open(P('out', 'market_daily.csv'), encoding='utf-8-sig')):
        if (r.get('kospi') or '').strip() not in ('', 'nan', 'NaN'): last = r['date']
    return last


def confirmed(d0):
    """선물옵션 계산이 이미 넣은 확정 값(tables.json us2kr_now). 없으면 None"""
    try:
        u = (json.load(open(P('docs', 'fo', 'data', 'tables.json'), encoding='utf-8')).get('us2kr_now') or [{}])[0]
        if u.get('kr_date') == d0 and u.get('us_on') is not None: return float(u['us_on'])
    except Exception: pass
    return None


def last_closed_us(now_ny):
    """지금 기준으로 이미 끝난 가장 늦은 미국 평일(휴장일은 야후 일봉에 없으므로 여기서는 요일만 본다)"""
    d = now_ny.date()
    for _ in range(8):
        close = datetime(d.year, d.month, d.day, 16, 0, tzinfo=NY) + timedelta(seconds=GRACE)
        if d.weekday() < 5 and close <= now_ny: return d.isoformat()
        d -= timedelta(days=1)
    return None


def fetch():
    last = None
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': UA}), timeout=20) as r:
                return json.loads(r.read().decode('utf-8'))['chart']['result'][0]
        except Exception as e:
            last = e; time.sleep(2 + 2 * k)
    raise last


def px_closes():
    """선물옵션이 이미 받아 둔 확정 종가(fo/data/px.csv 의 spx) {날짜: 종가} — 있으면 기준 종가로 이것을 쓴다"""
    try: return {r['date']: float(r['close']) for r in csv.DictReader(open(P('fo', 'data', 'px.csv'), encoding='utf-8-sig')) if r['sym'] == 'spx' and r['close']}
    except Exception: return {}


def main():
    force = '--force' in sys.argv; d0 = base_date(); now = datetime.now(timezone.utc); now_ny = now.astimezone(NY)
    if not d0: print('기준일을 읽지 못함 — 끝'); return
    c = confirmed(d0)
    if c is not None and not force: print(f'기준일 {d0}: 선물옵션 확정 값이 이미 있음({c:+.4f}%) — 야후를 부르지 않음'); return
    lc = last_closed_us(now_ny)
    if lc is None or lc < d0: print(f'기준일 {d0}: 그 뒤에 끝난 미국 장이 아직 없음(끝난 마지막 미국 평일 {lc}) — 야후를 부르지 않음'); return
    try: res = fetch()
    except Exception as e: print('야후 일봉을 받지 못함 — 적지 않음', type(e).__name__, str(e)[:80]); return
    meta = res.get('meta') or {}; q = (res.get('indicators') or {}).get('quote', [{}])[0]; rows = {}
    for i, t in enumerate(res.get('timestamp') or []):
        cl = (q.get('close') or [None] * (i + 1))[i]
        if cl is None: continue
        d = datetime.fromtimestamp(t, NY).strftime('%Y-%m-%d')
        if d > lc: continue                      # 아직 안 끝난 날의 값은 종가로 쓰지 않는다
        rows.setdefault(d, float(cl))            # 같은 날짜에 봉이 하나 더 붙으면 첫 일봉만(fo/collect_us.py 와 같게)
    days = sorted(rows)
    if not days or days[-1] < d0: print(f'기준일 {d0}: 야후 일봉에 그 뒤 끝난 미국 장이 없음(마지막 {days[-1] if days else None}) — 적지 않음'); return
    us_d = days[-1]; close = rows[us_d]
    mt = meta.get('regularMarketTime'); mp = meta.get('regularMarketPrice')
    if mt and mp and datetime.fromtimestamp(mt, NY).strftime('%Y-%m-%d') == us_d and datetime.fromtimestamp(mt, NY).hour >= 16: close = float(mp)   # 그날 장이 끝난 뒤 찍힌 가장 늦은 값
    known = px_closes(); prev = sorted(d for d in set(days) | set(known) if d < d0)      # 야후가 바로 앞 날을 빼고 줄 때가 있어 받아 둔 날짜도 함께 봄(2026-12-28 사용자 승인 U-1228-8 — 12/24 아침 이틀치 +0.40%, 실제 +0.82%)
    if not prev: print('기준일보다 앞선 미국 종가가 없음 — 적지 않음'); return
    pd_ = prev[-1]; pc = known.get(pd_) or rows[pd_]
    us_on = round(100 * (close / pc - 1), 4)
    if force and c is not None: print(f'[시험] 기준일 {d0}: 야후 지금 값 {us_on:+.4f}% (미국 {pd_} {pc} → {us_d} {close}) · 선물옵션 확정 {c:+.4f}% · 차이 {us_on - c:+.4f}%p — 파일은 쓰지 않음'); return
    J = {'kr_date': d0, 'us_date': us_d, 'close': round(close, 4), 'prev_date': pd_, 'prev_close': round(pc, 4), 'us_on': us_on,
         'asof': now.astimezone(KST).strftime('%Y-%m-%d %H:%M KST'), 'src': '야후 ^GSPC 일봉 — 뉴욕 장 마감 직후 값(잠정)'}
    try:
        old = json.load(open(OUT, encoding='utf-8'))
        if all(old.get(k) == J[k] for k in ('kr_date', 'us_date', 'close', 'prev_close', 'us_on')): print(f'기준일 {d0}: 앞에 적은 값과 같음({us_on:+.4f}%) — 다시 쓰지 않음'); return
    except Exception: pass
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(J, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"기준일 {d0}: 간밤 S&P500 {us_on:+.4f}% (미국 {pd_} {pc} → {us_d} {close}) — 마감 직후 잠정 값을 적음")


if __name__ == '__main__':
    main()
