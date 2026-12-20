"""자료 출처 시험(수동 실행 전용 — 워크플로 src-probe).

2026-12-20 사용자 지시 '문제 3건 해결 방안 찾아서 해결 (한투 api 도 자료 수집이 가능한지 확인)'.
AI 경고판의 FRED 5개 항목(hy_oas·us10y·us_unemp·ramp_q·elec_cpi)이 12/19 07:39 부터 GitHub 러너에서 403
(U-1220-1 로 머리글 3가지를 다 써 봐도 403 → 러너 IP 거부로 봄). 같은 값을 받을 다른 길을 러너에서 직접 확인한다.

조회만 한다: 저장소·가지·웹판에 아무것도 쓰지 않는다. 한투 토큰은 보관함(reach/kis_vault.py) 것만 쓰고
새로 발급하지 않는다(발급 카톡 알림 없음). 비밀값·토큰은 찍지 않는다. 결과는 실행 기록과 요약에만 남긴다.
"""
import datetime as dt
import io
import json
import os
import sys
import time
import zipfile

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'reach'))
try:
    import kis_vault as vault
except Exception:
    vault = None

UA_ME = 'kospi-dashboard-src-probe/1.0 (+https://github.com/june1579-cmd/kospi-dashboard)'
KIS = 'https://openapi.koreainvestment.com:9443'
OUT = []


def say(*a):
    line = ' '.join(str(x) for x in a)
    print(line, flush=True)
    OUT.append(line)


def get(name, url, method='GET', timeout=20, **kw):
    t = time.time()
    try:
        r = requests.request(method, url, timeout=timeout, **kw)
        say(f'[{name}] HTTP {r.status_code} · {len(r.content)}B · {time.time() - t:.1f}s')
        return r
    except Exception as e:
        say(f'[{name}] 실패 {type(e).__name__}: {str(e)[:120]}')
        return None


def tail_csv(r, n=2):
    if r is None or r.status_code != 200: return
    lines = [x for x in r.text.strip().splitlines() if x.strip()]
    say('   머리:', lines[0][:160] if lines else '(빈 응답)')
    for x in lines[-n:]: say('   끝:', x[:160])


def fred_side():
    say('## 1. FRED 쪽')
    tail_csv(get('FRED 그래프 CSV DGS10(대조)', 'https://fred.stlouisfed.org/graph/fredgraph.csv',
                 params={'id': 'DGS10', 'cosd': '2026-12-01'}))
    r = get('FRED 공식 API(키 없이 — 400 이면 길은 열림)', 'https://api.stlouisfed.org/fred/series/observations',
            params={'series_id': 'DGS10', 'file_type': 'json'})
    if r is not None: say('   본문:', r.text[:200].replace('\n', ' '))
    tail_csv(get('ALFRED 그래프 CSV BAMLH0A0HYM2', 'https://alfred.stlouisfed.org/graph/alfredgraph.csv',
                 params={'id': 'BAMLH0A0HYM2', 'cosd': '2026-12-01'}))
    tail_csv(get('FRED 텍스트 파일 BAMLH0A0HYM2', 'https://fred.stlouisfed.org/data/BAMLH0A0HYM2.txt', headers={'User-Agent': UA_ME}))


def treasury():
    say('## 2. 미 재무부(10년물 금리 원출처)')
    y = dt.date.today().year
    r = get('재무부 일별 수익률 CSV', f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all',
            params={'type': 'daily_treasury_yield_curve', 'field_tdr_date_value': str(y), 'page': '', '_format': 'csv'},
            headers={'User-Agent': UA_ME})
    if r is not None and r.status_code == 200:
        lines = r.text.strip().splitlines()
        say('   머리:', lines[0][:200])
        for x in lines[1:4]: say('   최근:', x[:200])
    r = get('재무부 XML 피드(이번 달)', 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml',
            params={'data': 'daily_treasury_yield_curve', 'field_tdr_date_value_month': dt.date.today().strftime('%Y%m')},
            headers={'User-Agent': UA_ME})
    if r is not None and r.status_code == 200:
        say('   BC_10YEAR 개수:', r.text.count('BC_10YEAR'))


def bls():
    say('## 3. 미 노동통계국 BLS(실업률·전기요금 CPI 원출처)')
    body = {'seriesid': ['LNS14000000', 'CUUR0000SEHF01'], 'startyear': str(dt.date.today().year - 1), 'endyear': str(dt.date.today().year)}
    for ver in ('v1', 'v2'):
        r = get(f'BLS 공개 API {ver}(키 없이)', f'https://api.bls.gov/publicAPI/{ver}/timeseries/data/', method='POST',
                json=body, headers={'Content-Type': 'application/json', 'User-Agent': UA_ME})
        if r is None or r.status_code != 200: continue
        try:
            js = r.json()
        except Exception:
            say('   JSON 아님:', r.text[:160]); continue
        say('   상태:', js.get('status'), '·', ' / '.join(str(m) for m in (js.get('message') or []))[:200])
        for s in (js.get('Results') or {}).get('series') or []:
            d = s.get('data') or []
            say(f"   {s.get('seriesID')}: " + ', '.join(f"{x.get('year')}-{x.get('period')} {x.get('value')}" for x in d[:3]))
        if js.get('status') == 'REQUEST_SUCCEEDED': break
    get('BLS 내려받기 폴더(머리글 붙임)', 'https://download.bls.gov/pub/time.series/cu/', headers={'User-Agent': UA_ME + ' contact: dashboard-bot@users.noreply.github.com'})


def ramp():
    say('## 4. Ramp AI Index 원출처')
    r = get('ramp.com AI Index 쪽', 'https://ramp.com/data/ai-index', headers={'User-Agent': UA_ME})
    if r is not None and r.status_code == 200:
        t = r.text
        say('   "AI Index" 글자:', t.count('AI Index'), '· "adoption" 글자:', t.lower().count('adoption'), '· csv 링크:', t.count('.csv'))


def kis_get(tok, key, sec, path, tr, params):
    time.sleep(0.6)
    try:
        r = requests.get(KIS + path, timeout=15, params=params, headers={
            'content-type': 'application/json; charset=utf-8', 'authorization': f'Bearer {tok}',
            'appkey': key, 'appsecret': sec, 'tr_id': tr, 'custtype': 'P'})
        return r.json()
    except Exception as e:
        return {'rt_cd': 'E', 'msg1': repr(e)[:100]}


def kis_side():
    say('## 5. 한국투자증권 API(실전 키·보관함 토큰만)')
    key, sec = os.environ.get('KIS_REAL_APP_KEY'), os.environ.get('KIS_REAL_APP_SECRET')
    if not (key and sec and vault):
        say('   건너뜀: 실전 키 또는 보관함 코드 없음'); return
    tok, exp, why = vault.get(key, sec, min_left=120)
    if not tok:
        say('   건너뜀: 보관함 토큰 못 씀 —', why, '(새로 발급하지 않음)'); return
    say(f'   보관함 토큰 사용(만료 {exp:%m-%d %H:%M})')

    # (가) 금리 종합(국내채권/금리) FHPST07020000 — 공식 예제: comp_interest(fid_cond_mrkt_div_code="I", "20702", "1", "")
    for div in ('1', '2'):
        js = kis_get(tok, key, sec, '/uapi/domestic-stock/v1/quotations/comp-interest', 'FHPST07020000',
                     {'FID_COND_MRKT_DIV_CODE': 'I', 'FID_COND_SCR_DIV_CODE': '20702', 'FID_DIV_CLS_CODE': div, 'FID_DIV_CLS_CODE1': ''})
        say(f"[금리 종합 FID_DIV_CLS_CODE={div}] rt_cd={js.get('rt_cd')} · {str(js.get('msg1', ''))[:60]}")
        for k in ('output1', 'output2'):
            rows = js.get(k) or []
            if isinstance(rows, dict): rows = [rows]
            for x in rows[:40]:
                say(f"   {k}: {x.get('bcdt_code', '')} | {x.get('hts_kor_isnm', '')} | {x.get('bond_mnrt_prpr', '')} | {x.get('stck_bsop_date', '')}")

    # (나) 해외지수 마스터(frgn_code.mst)에서 국채 코드 찾기 — 공식 stocks_info/overseas_index_code.py 와 같은 자르기
    cands = []
    try:
        z = requests.get('https://new.real.download.dws.co.kr/common/master/frgn_code.mst.zip', timeout=30)
        say(f'[해외지수 마스터] HTTP {z.status_code} · {len(z.content)}B')
        with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
            txt = zf.read(zf.namelist()[0]).decode('cp949', errors='replace')
        kinds = {}
        for row in txt.splitlines():
            if not row.strip(): continue
            g = row[0:1]; sym = row[1:11].strip()
            if g == 'X': en, ko = row[11:40].strip(), row[40:80].strip()
            else: en, ko = row[11:50].strip(), row[50:75].strip()
            kinds[g] = kinds.get(g, 0) + 1
            blob = (en + ' ' + ko).upper()
            if ('국채' in ko or 'BOND' in blob or 'TREAS' in blob or 'NOTE' in blob or 'YIELD' in blob) and ('미국' in ko or 'US' in blob or 'U.S' in blob):
                cands.append((g, sym, en, ko))
        say('   구분별 줄 수:', json.dumps(kinds, ensure_ascii=False))
        for c in cands[:40]: say('   미국 국채 후보:', ' | '.join(c))
    except Exception as e:
        say('[해외지수 마스터] 실패', type(e).__name__, str(e)[:100])

    # (다) 해외 기간별시세 FHKST03030100(시장 I=국채) — 후보 코드마다 최근 값
    end = dt.date.today(); beg = end - dt.timedelta(days=40)
    tried = 0
    for g, sym, en, ko in cands:
        if tried >= 8: break
        tried += 1
        js = kis_get(tok, key, sec, '/uapi/overseas-price/v1/quotations/inquire-daily-chartprice', 'FHKST03030100',
                     {'FID_COND_MRKT_DIV_CODE': 'I', 'FID_INPUT_ISCD': sym, 'FID_INPUT_DATE_1': beg.strftime('%Y%m%d'),
                      'FID_INPUT_DATE_2': end.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
        o2 = js.get('output2') or []
        say(f"[기간별시세 I {sym} {ko or en}] rt_cd={js.get('rt_cd')} · {str(js.get('msg1', ''))[:50]} · 줄 {len(o2)}")
        for x in o2[:3]:
            say('   ', x.get('stck_bsop_date', ''), '종가', x.get('ovrs_nmix_prpr', ''), '시', x.get('ovrs_nmix_oprc', ''))
    # (라) 대조: 같은 API 로 다우(.DJI) — API 자체가 되는지
    js = kis_get(tok, key, sec, '/uapi/overseas-price/v1/quotations/inquire-daily-chartprice', 'FHKST03030100',
                 {'FID_COND_MRKT_DIV_CODE': 'N', 'FID_INPUT_ISCD': '.DJI', 'FID_INPUT_DATE_1': beg.strftime('%Y%m%d'),
                  'FID_INPUT_DATE_2': end.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
    o2 = js.get('output2') or []
    say(f"[기간별시세 N .DJI 대조] rt_cd={js.get('rt_cd')} · 줄 {len(o2)} · 최근 {o2[0].get('stck_bsop_date', '') if o2 else ''}")


def main():
    say(f'# 자료 출처 시험 {dt.datetime.utcnow():%Y-%m-%d %H:%M} UTC')
    for f in (fred_side, treasury, bls, ramp, kis_side):
        try:
            f()
        except Exception as e:
            say(f'[{f.__name__}] 예외 {type(e).__name__}: {str(e)[:120]}')
    p = os.environ.get('GITHUB_STEP_SUMMARY')
    if p:
        with open(p, 'a', encoding='utf-8') as fh:
            fh.write('```\n' + '\n'.join(OUT) + '\n```\n')


if __name__ == '__main__':
    main()
