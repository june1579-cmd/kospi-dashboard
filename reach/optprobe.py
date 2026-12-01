# 옵션·실시간 수급 API 시험(2026-12-01): 무엇을 받을 수 있는지 로그로만 확인한다(저장 안 함). 키는 Secrets 이름으로만.
import io, json, os, sys, urllib.request, zipfile
from datetime import date, timedelta
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, num, fut_now, front_code

k = KIS(gap=0.12)
if not k.ok(): print('키 없음'); sys.exit(0)
FQ = '/uapi/domestic-futureoption/v1/quotations/'
# A. 종목 마스터
try:
    raw = urllib.request.urlopen('https://new.real.download.dws.co.kr/common/master/fo_idx_code_mts.mst.zip', timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode('cp949')
    M = pd.read_table(io.StringIO(t), sep='|', header=None)
    M.columns = ['kind', 'short', 'std', 'name', 'atm', 'K', 'mmcode', 'under'][:M.shape[1]] + [f'c{i}' for i in range(max(0, M.shape[1] - 8))]
    print('마스터', M.shape, M['kind'].value_counts().to_dict())
    for kw in ('코스피200', '위클리'):
        x = M[M['name'].astype(str).str.contains(kw)]
        print(f'-- {kw}', len(x)); print(x[['kind', 'short', 'std', 'name', 'atm', 'K']].head(6).to_string()); print(x[['kind', 'short', 'std', 'name', 'atm', 'K']].tail(4).to_string())
    big = M[pd.to_numeric(M['K'], errors='coerce') >= 1000]
    print('-- 행사가 1000 이상', len(big)); print(big[['short', 'std', 'name', 'K']].head(12).to_string())
    M['s3'] = M['std'].astype(str).str[3:11]; print('단축코드 == 표준코드[3:11] 비율', round(float((M['s3'] == M['short'].astype(str)).mean()), 3))
    M.to_csv('/tmp/master.csv', index=False)
except Exception as e:
    print('마스터 실패', repr(e)[:200]); M = None

def bars(code, d, hh='154500', mkt='O'):
    r = k.get(FQ + 'inquire-time-fuopchartprice', 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                                                     'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d, 'FID_INPUT_HOUR_1': hh}, tries=6)
    o2 = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
    same = [x for x in o2 if x.get('stck_bsop_date') == d]
    o1 = r.get('output1') or {}
    return f"{r.get('rt_cd')} {r.get('msg1', '')[:30]} | 받은 {len(o2)} 그날 {len(same)} | {same[0]['stck_cntg_hour'] if same else '-'}~{same[-1]['stck_cntg_hour'] if same else '-'} | 이름 {o1.get('hts_kor_isnm')} | 미결제 {o1.get('hts_otst_stpl_qty')} | 첫 행 {json.dumps(same[0], ensure_ascii=False)[:200] if same else ''}"

# B. 옵션 분봉 과거
tests = []
if M is not None:
    for kw in ('코스피200', '위클리'):
        x = M[M['name'].astype(str).str.contains(kw) & M['atm'].astype(str).str.strip().isin(['1', 'A', 'ATM'])]
        x = x if len(x) else M[M['name'].astype(str).str.contains(kw)]
        for s in x['short'].astype(str).head(2): tests.append((f'지금 {kw} {s}', s, (date.today() - timedelta(days=1 if date.today().weekday() else 3)).strftime('%Y%m%d')))
# 지난 위클리(KRX 표준코드 → [3:11])
tests += [('지난 위클리 2606W1 C1172.5', 'B09F2A70', '20260601'), ('지난 위클리 2606W1 P1172.5', 'C09F2A70', '20260601'), ('지난 위클리 2512W1 C515 옛체계', '209EG515', '20251201'),
          ('지난 위클리M 2611W5 C607.5', 'BAFC8607', '20261127')]
# 지난 월물 추정 코드
tests += [('지난 월물 2606 C 추정 B01606', 'B01606' + '117', '20260601'), ('지난 월물 2512 C 추정 201W12', '201W12' + '515', '20251201'), ('지난 월물 2512 C 추정 201WC', '201WC515', '20251201')]
for nm, c, d in tests: print('분봉', nm, c, d, '→', bars(c, d))

# C. 실시간 항목
code, _ = front_code(date.today()); f = fut_now(k, code); print('선물 시세 필드', [x for x in f.get('fields', []) if 'otst' in x or 'stpl' in x])
r = k.get(FQ + 'inquire-price', 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code}); o = r.get('output1') or {}
print('선물 미결제', {kk: o.get(kk) for kk in o if 'otst' in kk or 'stpl' in kk})
for a, b in (('999', 'S001'), ('0001', 'S001'), ('K2I', 'F001')):
    r = k.get('/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}); o = r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    print('투자자 시간', a, b, r.get('msg1', '')[:20], {kk: o.get(kk) for kk in ('frgn_ntby_qty', 'frgn_ntby_tr_pbmn', 'orgn_ntby_tr_pbmn', 'prsn_ntby_tr_pbmn')})
for mk in ('K',):
    r = k.get('/uapi/domestic-stock/v1/quotations/comp-program-trade-today', 'FHPPG04600101', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': mk, 'FID_SCTN_CLS_CODE': '', 'FID_INPUT_ISCD': '', 'FID_COND_MRKT_DIV_CODE1': '', 'FID_INPUT_HOUR_1': ''})
    o = r.get('output') or r.get('output1') or []
    print('프로그램(시간)', mk, r.get('rt_cd'), r.get('msg1', '')[:30], '행', len(o) if isinstance(o, list) else 1, json.dumps(o[:2] if isinstance(o, list) else o, ensure_ascii=False)[:600])
for cls, mt in (('', '202612'), ('WKI', ''), ('WKM', ''), ('WKI', '202612'), ('WKM', '202612')):
    r = k.get(FQ + 'display-board-callput', 'FHPIF05030100', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_COND_SCR_DIV_CODE': '20503', 'FID_MRKT_CLS_CODE': 'CO', 'FID_MTRT_CNT': mt, 'FID_MRKT_CLS_CODE1': 'PO', 'FID_COND_MRKT_CLS_CODE': cls})
    o1 = r.get('output1') or []; o2 = r.get('output2') or []
    print('시세판', repr(cls), mt, r.get('rt_cd'), r.get('msg1', '')[:30], '콜', len(o1), '풋', len(o2), json.dumps(o1[:1], ensure_ascii=False)[:500])
print('호출', k.calls, '오류', k.errors)
