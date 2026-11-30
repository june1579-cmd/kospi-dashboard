# -*- coding: utf-8 -*-
"""kofia_pc_ingest.py — PC(분봉 수집기)가 읽어 보낸 금투협 FreeSIS 자료를 data/kofia_pc/ 에 합친다 (2026-12-01, U-1130-2).

GitHub 서버는 11/27부터 FreeSIS 접속이 막혀, 한국 PC 가 같은 화면(증시자금추이·신용공여 잔고)을 읽어 kofia-pc 워크플로의
입력(payload = gzip+base64 JSON)으로 보낸다. 형식은 dashboard_collect.py 의 freesis_items 결과와 같게 쓴다
(일자 + TMPV2.. 열, 일자 순). 같은 일자는 새로 온 값으로 바꾼다. 비밀값을 다루지 않는다.
사용: KOFIA_PAYLOAD=<payload> python kofia_pc_ingest.py
"""
import base64, gzip, json, os, sys
import pandas as pd

NAMES = {'07': '07_금투협_증시자금추이', '08': '08_금투협_신용공여잔고추이'}
OUT = os.path.join('data', 'kofia_pc')

raw = os.environ.get('KOFIA_PAYLOAD', '')
if not raw: sys.exit('payload 없음')
js = json.loads(gzip.decompress(base64.b64decode(raw)).decode('utf-8'))
os.makedirs(OUT, exist_ok=True); summary = []
for k, fn in NAMES.items():
    rows = js.get('rows', {}).get(k) or []
    if not rows: summary.append(f'{fn}: 0줄(건너뜀)'); continue
    df = pd.DataFrame(rows)
    cols = ['TMPV1'] + sorted([c for c in df.columns if c.startswith('TMPV') and c != 'TMPV1'], key=lambda c: int(c[4:]))
    df = df[cols].rename(columns={'TMPV1': '일자'}); df['일자'] = df['일자'].astype(str)
    df = df[df['일자'].str.fullmatch(r'\d{8}')]
    p = os.path.join(OUT, fn + '.csv')
    if os.path.exists(p):
        old = pd.read_csv(p, encoding='utf-8-sig', dtype={'일자': str})
        df = pd.concat([old[~old['일자'].isin(df['일자'])], df], ignore_index=True)
    df = df.sort_values('일자').reset_index(drop=True)
    df.to_csv(p, index=False, encoding='utf-8-sig')
    summary.append(f'{fn}: {len(df)}줄, 마지막 {df["일자"].iloc[-1]}')
meta = {'fetched_at_pc': js.get('fetched_at'), 'files': summary}
json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('PC 수집 금투협 반영 —', js.get('fetched_at'), '·', ' / '.join(summary))
