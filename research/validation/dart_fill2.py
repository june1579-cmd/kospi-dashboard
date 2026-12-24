# -*- coding: utf-8 -*-
"""흑자 연수 빈칸 채우기(2차) — 2022년 영업이익이 저장 자료에 없는 명단 종목만 OpenDART 전체 재무제표(fnlttSinglAcntAll)로 받는다.

대상  dart_fill2_codes.txt (보통주 종목코드, 한 줄에 하나)
순서  2022년 사업보고서 당기 → 없으면 2023년 보고서 전기 → 없으면 2024년 보고서 전전기 (연결 우선, 없으면 별도)
      2023년 보고서는 대조용으로 항상 받는다(당기 = 2023년 값이 이미 있는 값과 같은지 확인).
결과  raw/dart_fill2.csv.gz — dart_fill.csv.gz 와 같은 칸 + bfefrmtrm_amount
비밀값은 출력하지 않는다. KRX 로그인 없음(dart-fill2.yml 에서만 실행).
"""
import os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(ROOT, 'raw')
SECRETS = [v for k, v in os.environ.items() if k.startswith('DKEY__') and v]
DART_NAME, DART_KEY = next(((k[6:], v) for k, v in sorted(os.environ.items()) if k.startswith('DKEY__') and v.strip()), ('', ''))
LOG = []; T0 = time.time()
OPID = ('dart_OperatingIncomeLoss', 'ifrs-full_ProfitLossFromOperatingActivities')


def log(*a):
    s = ' '.join(str(x) for x in a)
    for v in SECRETS:
        if len(v) >= 4: s = s.replace(v, '***')
    print(s, flush=True); LOG.append(s)


def call(key, corp, y, fs):
    import requests
    for k in range(3):
        try:
            return requests.get('https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json',
                                params={'crtfc_key': key, 'corp_code': corp, 'bsns_year': str(y), 'reprt_code': '11011', 'fs_div': fs}, timeout=40).json()
        except Exception as e:
            err = type(e).__name__; time.sleep(3 * (k + 1))
    return {'status': 'ERR', 'message': err}


def pick(js, code, corp, y, fs):
    """손익계산서의 영업이익 줄만. 앞에 붙은 번호(Ⅴ. 등)는 떼고 본다."""
    out = []
    for it in js.get('list', []):
        aid = it.get('account_id') or ''; nm = re.sub(r'^[\sⅠ-ⅻIVX0-9.()]+', '', (it.get('account_nm') or '').replace(' ', ''))
        if it.get('sj_div') in ('IS', 'CIS') and (aid in OPID or (re.match(r'영업(이익|손실|손익)', nm) and '률' not in nm)):
            out.append(dict(stock_code=code, corp_code=corp, bsns_year=y, fs_div=fs, kind='op', account_id=aid, account_nm=it.get('account_nm'),
                            thstrm_amount=it.get('thstrm_amount'), frmtrm_amount=it.get('frmtrm_amount'), bfefrmtrm_amount=it.get('bfefrmtrm_amount')))
    return out


def one(args):
    key, code, corp = args; rows, notes, have22 = [], [], False
    for y in (2022, 2023, 2024):
        if y == 2024 and have22: break
        got = False
        for fs in ('CFS', 'OFS'):
            js = call(key, corp, y, fs)
            if js.get('status') != '000':
                notes.append(f'{y}{fs}:{js.get("status")}'); continue
            r = pick(js, code, corp, y, fs)
            notes.append(f'{y}{fs}:{len(js.get("list", []))}줄·영업이익 {len(r)}')
            if not r: continue
            rows += r; got = True
            col = {2022: 'thstrm_amount', 2023: 'frmtrm_amount', 2024: 'bfefrmtrm_amount'}[y]
            have22 = have22 or any(str(x.get(col) or '').strip() not in ('', '-') for x in r)
            break
        if not got: notes.append(f'{y}:없음')
    return code, rows, notes, have22


def main():
    key = DART_KEY.strip()
    log('DART 비밀값', ('이름 ' + DART_NAME) if key else '찾지 못함')
    if not key: sys.exit(1)
    cp = pd.read_csv(os.path.join(RAW, 'dart_corps.csv.gz'), dtype=str).drop_duplicates('stock_code').set_index('stock_code')
    codes = open(os.path.join(ROOT, 'dart_fill2_codes.txt')).read().split()
    jobs = [(key, c, cp.at[c, 'corp_code']) for c in codes if c in cp.index]
    log('대상', len(codes), '회사 코드 있음', len(jobs))
    rows = []
    with ThreadPoolExecutor(3) as ex:
        for code, r, notes, ok in ex.map(one, jobs):
            rows += r; log(' ', code, cp.at[code, 'corp_name'], '2022년 값', '있음' if ok else '없음', '|', ' '.join(notes))
    pd.DataFrame(rows).to_csv(os.path.join(RAW, 'dart_fill2.csv.gz'), index=False, compression='gzip')
    log('끝', len(rows), '행', f'{(time.time() - T0) / 60:.1f}분')


if __name__ == '__main__':
    try:
        main()
    finally:
        os.makedirs(os.path.join(ROOT, 'qv_out'), exist_ok=True)
        open(os.path.join(ROOT, 'qv_out', 'dart_fill2_log.txt'), 'w', encoding='utf-8').write('\n'.join(LOG))
