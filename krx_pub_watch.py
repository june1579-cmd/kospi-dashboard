# -*- coding: utf-8 -*-
"""krx_pub_watch.py — KRX 옵션 행사가별(시세·정산가·미결제) 당일분 공개 시각 재기 (2026-12-01 사용자 지시 "123 진행").

평일 16:10·16:30·17:05·17:25·18:05·18:25·18:50(KST)에 한 번씩, 오늘 날짜의 옵션 전종목 화면(MDCSTAT12501)을 읽어
행 수·미결제가 있는 행 수·미결제 합·거래량 합·정산가가 있는 행 수를 적는다. 일곱 칸을 모두 읽어 '처음 보인 시각'과
'마지막으로 값이 바뀐 시각(= 그 뒤로는 굳은 값)'을 남긴다(장 마감 뒤 값이 두 번 같아도 미결제가 늦게 바뀔 수 있어 일찍 멈추지 않는다). 결과는 krx-pub-watch 가지의 krx_pub_log.csv. 자료·대시보드는 고치지 않는다(기록만).
12/01~12/04 네 거래일만 재고, 마지막 날 끝에 통계를 notify.txt 로 남긴다(워크플로가 카카오톡으로 한 번 보냄).
KRX 로그인은 기존 줄(krx-lock)을 지나서만 한다. 비밀값(KRX_ID·KRX_PW)은 환경변수로만 받고 기록하지 않는다.
"""
import datetime as dt
import json
import os
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else 'kp'
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST); TODAY = NOW.date(); T = NOW.strftime('%H:%M')
LAST_DAY = dt.date(2026, 12, 4)
SLOTS = ['16:10', '16:30', '17:05', '17:25', '18:05', '18:25', '18:50', '21:30']   # + 다음 날 07:35(전 거래일 정산가 확인, 12/01 저녁 추가)
WINDOWS = [('16:05', '19:10'), ('21:20', '21:50'), ('07:25', '07:55')]
PRODS = {'KRDRVOPK2I': '코스피200 월물', 'KRDRVOPWKI': '위클리(목)', 'KRDRVOPWKM': '위클리(월)'}
os.makedirs(OUT, exist_ok=True)
SP, LP, NP = (os.path.join(OUT, n) for n in ('state.json', 'krx_pub_log.csv', 'notify.txt'))
st = json.load(open(SP, encoding='utf-8')) if os.path.exists(SP) else {}
if not os.path.exists(LP):
    open(LP, 'w', encoding='utf-8').write('date,checked,product,rows,oi_rows,oi_sum,vol_sum,settle_rows,note\n')
out = os.environ.get('GITHUB_OUTPUT')


def done(msg):
    print(msg); json.dump(st, open(SP, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); sys.exit(0)


hol = set()
try: hol = set(json.load(open('pkg/holidays_kr.json', encoding='utf-8')).get('holidays', []))
except Exception: pass
if not any(a <= T <= b for a, b in WINDOWS): done(f'{T} — 측정 시간대 밖(늦게 온 예약) — 로그인하지 않고 끝')
is_trd = lambda d: d.weekday() < 5 and d.isoformat() not in hol
if T < '12:00':                                   # 아침 칸: 전 거래일 정산가·기초자산가가 채워졌는지
    D = TODAY - dt.timedelta(days=1)
    while not is_trd(D): D -= dt.timedelta(days=1)
else:
    D = TODAY
    if not is_trd(D): done('휴장일 — 끝')
if D > LAST_DAY: done('측정 기간(12/01~12/04)이 끝남 — 아무것도 하지 않음')
day = st.setdefault(D.isoformat(), {'checks': []})
if os.environ.get('KRX_SKIP') == '1': done('KRX 줄이 비지 않아 이번 칸은 건너뜀')

from pykrx.website.krx.krxio import KrxWebIo  # noqa: E402,F401  (import 할 때 KRX_ID/PW 로 로그인)
from pykrx.website.comm.webio import get_session  # noqa: E402
import requests  # noqa: E402

URL = 'https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd'
HDR = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://data.krx.co.kr/contents/MDC/MDI/outerLoader/index.cmd', 'X-Requested-With': 'XMLHttpRequest'}


def fetch(prod):
    data = dict(trdDd=D.strftime('%Y%m%d'), prodId=prod, mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1',
                bld='dbms/MDC/STAT/standard/MDCSTAT12501')
    s = get_session()
    if s is None: r = requests.post(URL, headers=HDR, data=data, timeout=40)
    else:
        h = s.get_headers(); h.update(HDR); r = s.session.post(URL, headers=h, data=data, timeout=40)
    t = r.text.strip()
    if not t.startswith('{'): raise ValueError('응답 이상: ' + t[:40])
    js = r.json(); key = 'output' if 'output' in js else next((k for k in js if isinstance(js[k], list)), None)
    return js.get(key) or []


num = lambda v: float(str(v).replace(',', '')) if str(v).replace(',', '').replace('.', '', 1).replace('-', '', 1).isdigit() else 0.0
res = {}
for prod, label in PRODS.items():
    try:
        rows = fetch(prod)
        oi = [num(x.get('ACC_OPNINT_QTY', '')) for x in rows]; vol = [num(x.get('ACC_TRDVOL', '')) for x in rows]
        settle = [x for x in rows if num(x.get('SETL_PRC', '')) > 0]
        r = dict(rows=len(rows), oi_rows=sum(1 for v in oi if v > 0), oi_sum=int(sum(oi)), vol_sum=int(sum(vol)), settle_rows=len(settle), note='')
    except Exception as e:
        r = dict(rows=0, oi_rows=0, oi_sum=0, vol_sum=0, settle_rows=0, note=repr(e)[:80].replace(',', ' '))
    res[prod] = r
    open(LP, 'a', encoding='utf-8').write(f"{D},{TODAY.strftime('%m-%d')} {T},{label},{r['rows']},{r['oi_rows']},{r['oi_sum']},{r['vol_sum']},{r['settle_rows']},{r['note']}\n")
    print(T, label, r)

m = res['KRDRVOPK2I']; prev = day['checks'][-1] if day['checks'] else None
CT = f"{TODAY.strftime('%m-%d')} {T}" if D != TODAY else T
if m['settle_rows'] and not day.get('first_settle'): day['first_settle'] = CT
day['checks'].append({'t': CT, 'rows': m['rows'], 'oi_sum': m['oi_sum'], 'vol_sum': m['vol_sum'], 'oi_rows': m['oi_rows']})
if m['rows'] and not day.get('first_rows'): day['first_rows'] = CT
if m['oi_rows'] and not day.get('first_oi'): day['first_oi'] = CT
key = lambda c: (c['rows'], c['oi_sum'], c['vol_sum'], c.get('settle_rows'))
day['checks'][-1]['settle_rows'] = m['settle_rows']
if m['rows'] and (prev is None or key(prev) != key(day['checks'][-1])): day['last_change'] = CT

# 마지막 날(12/04)의 다음 거래일 아침 칸이면 통계를 남긴다 — 한 번만
if D == LAST_DAY and D != TODAY and not st.get('notified'):
    lines = ['[KRX 옵션 행사가별 당일분 공개 시각] 12/01~12/04']
    for d in sorted(k for k in st if k[:4] == '2026' and k[4] == '-'):
        v = st[d]; lines.append(f"{d[5:]} 처음 {v.get('first_rows') or '없음'} · 미결제 {v.get('first_oi') or '없음'} · 정산가 {v.get('first_settle') or '없음'} · 마지막 변경 {v.get('last_change') or '없음'}")
    lines.append('현재 수집 19:17 시작 · 확인 칸 16:10~18:50·21:30·다음 날 07:35 · 투자 권유 아님')
    parts, cur = [], ''                      # kakao_send.py 는 ===== 로 나눈 한 통을 200자 안으로 보낸다
    for ln in lines:
        if cur and len(cur) + len(ln) + 1 > 190: parts.append(cur); cur = ''
        cur = (cur + '\n' + ln) if cur else ln
    parts.append(cur)
    open(NP, 'w', encoding='utf-8').write('\n=====\n'.join(parts) + '\n')
    st['notified'] = TODAY.isoformat()
    if out: open(out, 'a').write('send=1\n')
done('기록함')
