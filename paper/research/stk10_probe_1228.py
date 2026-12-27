# 선물 10:00 매매법이 잘 맞는 종목 찾기(2026-12-28 사용자 요청) — 코스닥 최근 분봉을 로그인 없는 공개 자료로 받을 수 있는지 살펴보기. 읽기만, 저장 없음, 비밀값 없음
import io, json, re, time, urllib.request, zipfile
from datetime import datetime, timezone, timedelta
import requests
KST = timezone(timedelta(hours=9)); UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'}; S = requests.Session(); S.headers.update(UA)
def get(u, p=None, ref=None):
    try: r = S.get(u, params=p, headers={'Referer': ref} if ref else None, timeout=25); return r.status_code, r.text
    except Exception as e: return 0, repr(e)[:160]
DAYS = ['20261127', '20261204', '20261210', '20261211', '20261214', '20261216', '20261218', '20261221', '20261224']
print('■ 네이버 종목 1분(api.stock)')
for c in ('247540', '005930'):
    for d in DAYS:
        st, tx = get(f'https://api.stock.naver.com/chart/domestic/item/{c}/minute', {'startDateTime': d + '0900', 'endDateTime': d + '1530'}, 'https://m.stock.naver.com/')
        try: j = json.loads(tx); j = j if isinstance(j, list) else j.get('priceInfos', []); print(c, d, st, len(j), json.dumps(j[61:62] or j[:1], ensure_ascii=False)[:230])
        except Exception: print(c, d, st, tx[:120].replace('\n', ' '))
print('■ 네이버 fchart 분')
for c in ('247540',):
    st, tx = get(f'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=minute&count=20000&requestType=0'); t = re.findall(r'data="(\d{12})\|', tx); print(c, st, len(t), t[:1], t[-1:], re.findall(r'data="[^"]+"', tx)[-2:])
    st, tx = get('https://fchart.stock.naver.com/siseJson.nhn', {'symbol': c, 'requestType': 1, 'startTime': '20261125', 'endTime': '20261225', 'timeframe': 'minute'}, 'https://finance.naver.com/'); t = re.findall(r'"(\d{12})"', tx); print(c, 'siseJson', st, len(t), t[:1], t[-1:], tx[:200].replace('\n', ' '))
print('■ 야후')
def yh(sym, **p):
    st, tx = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}', p)
    try:
        r = json.loads(tx)['chart']; 
        if not r.get('result'): return print(sym, p, st, str(r.get('error'))[:160])
        r = r['result'][0]; t = r.get('timestamp') or []; q = r['indicators']['quote'][0]; f = lambda x: datetime.fromtimestamp(x, KST).strftime('%m-%d %H:%M'); days = sorted({f(x)[:5] for x in t}); n = sum(v is not None for v in q.get('close') or []); k = [i for i, x in enumerate(t) if f(x) in ('12-21 10:01', '12-02 10:01', '12-21 10:02', '12-21 10:00')]
        print(sym, p, st, '줄', len(t), '값 있는 줄', n, '날', len(days), days[:1], days[-1:], [(f(t[i]), q['open'][i], q['close'][i], q['volume'][i]) for i in k])
    except Exception as e: print(sym, p, st, repr(e)[:100], tx[:100].replace('\n', ' '))
ep = lambda s: int(datetime.strptime(s, '%Y%m%d').replace(tzinfo=KST).timestamp())
for sym in ('247540.KQ', '005930.KS'):
    for a, b in (('20261127', '20261203'), ('20261130', '20261206'), ('20261214', '20261220'), ('20261221', '20261226')): yh(sym, interval='1m', period1=ep(a), period2=ep(b)); time.sleep(.4)
    yh(sym, interval='2m', range='60d'); yh(sym, interval='5m', range='60d'); time.sleep(.4)
print('■ 다음')
for u, p in (('https://finance.daum.net/api/charts/A247540/1/minutes', {'limit': 400, 'adjusted': 'true'}), ('https://finance.daum.net/api/charts/A247540/1/minutes', {'limit': 400, 'adjusted': 'true', 'before': '2026-12-14 15:30:00'})):
    st, tx = get(u, p, 'https://finance.daum.net/quotes/A247540'); 
    try: j = json.loads(tx)['data']; print(st, len(j), j[0].get('candleTime') or j[0], j[-1].get('candleTime'), json.dumps(j[0], ensure_ascii=False)[:220])
    except Exception: print(st, tx[:160].replace('\n', ' '))
print('■ 공개 종목 목록')
def master(n):
    z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(urllib.request.Request('https://new.real.download.dws.co.kr/common/master/' + n, headers={'User-Agent': 'x'}), timeout=60).read())); return sum((z.read(m).decode('cp949', 'replace').splitlines() for m in z.namelist()), [])
f = master('fo_stk_code_mts.mst.zip'); print('주식선물옵션 줄', len(f)); [print('  ', x[:200]) for x in f[:3]]
rows = [x.split('|') for x in f]; und = {}
for r in rows:
    if len(r) >= 9 and ' F ' in ' ' + r[3] + ' ': und.setdefault(r[7].strip(), (r[8].strip(), r[1].strip(), r[3].strip()))
print('선물이 있는 기초자산', len(und), list(und.items())[:6]); print('칸 수', {len(r) for r in rows[:2000]}, '첫 칸 종류', sorted({r[0] for r in rows}))
k = master('kosdaq_code.mst.zip'); print('코스닥 목록 줄', len(k), repr(k[5][:60]), len(k[5]))
