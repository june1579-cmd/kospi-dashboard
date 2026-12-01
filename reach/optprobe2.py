# 옵션 시험 2(2026-12-01): 지난 만기 종목의 1분봉이 받아지는지, 위클리 시세판 코드
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
k = KIS(gap=0.12); FQ = '/uapi/domestic-futureoption/v1/quotations/'
def bars(code, d, hh='150000'):
    r = k.get(FQ + 'inquire-time-fuopchartprice', 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                                                     'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d, 'FID_INPUT_HOUR_1': hh}, tries=6)
    o2 = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]; same = [x for x in o2 if x.get('stck_bsop_date') == d]; o1 = r.get('output1') or {}
    return f"받은 {len(o2)} 그날 {len(same)} | {same[-1]['stck_cntg_hour'] if same else '-'}~{same[0]['stck_cntg_hour'] if same else '-'} | 이름 {o1.get('hts_kor_isnm')} | 날짜들 {sorted({x.get('stck_bsop_date') for x in o2})[:3]} | {json.dumps(same[0], ensure_ascii=False)[:160] if same else ''}"
for nm, c, d in [('위클리 2612W1 C810 오늘 전 11/30', 'B09FNW810', '20261130'), ('위클리 2612W1 C810 11/27', 'B09FNW810', '20261127'),
                 ('지난 위클리 2611W4 추정', 'B09FMW810', '20261125'), ('지난 위클리 2606W1 C1172.5', 'B09F2WA70', '20260601'), ('지난 위클리M 2611W5 C607.5', 'BAFC8W607', '20261127'),
                 ('옛 위클리 2512W1 C515', '209EGW515', '20251201'), ('지난 월물 2611 C800', 'B01611800', '20261105'), ('지난 월물 2611 C900', 'B01611900', '20261105'),
                 ('지난 월물 2609 C900', 'B01609900', '20260901'), ('월물 2612 C810 11/03', 'B01612810', '20261103'), ('월물 2612 C810 9/01', 'B01612810', '20260901'),
                 ('월물 2612 C810 6/01', 'B01612810', '20260601'), ('옛 월물 2512 C515 201WC515', '201WC515', '20251201'), ('옛 월물 2512 C515 201W12515', '201W12515', '20251201')]:
    print('분봉', nm, c, d, '→', bars(c, d))
for cls, mt in (('WKI', '2612W1'), ('WKI', '202612W1'), ('WKM', '2612W1'), ('WKM', '2611W5'), ('WKI', '202612'), ('', '2612W1')):
    r = k.get(FQ + 'display-board-callput', 'FHPIF05030100', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_COND_SCR_DIV_CODE': '20503', 'FID_MRKT_CLS_CODE': 'CO', 'FID_MTRT_CNT': mt, 'FID_MRKT_CLS_CODE1': 'PO', 'FID_COND_MRKT_CLS_CODE': cls})
    print('시세판', repr(cls), mt, r.get('msg1', '')[:25], '콜', len(r.get('output1') or []), '풋', len(r.get('output2') or []))
for cls in ('', 'WKI', 'WKM', 'MKI'):
    r = k.get(FQ + 'display-board-option-list', 'FHPIO056104C0', {'FID_COND_SCR_DIV_CODE': '509', 'FID_COND_MRKT_DIV_CODE': '', 'FID_COND_MRKT_CLS_CODE': cls})
    o = r.get('output') or r.get('output1') or []
    print('만기목록', repr(cls), r.get('msg1', '')[:25], len(o) if isinstance(o, list) else 1, json.dumps(o[:4] if isinstance(o, list) else o, ensure_ascii=False)[:400])
r = k.get(FQ + 'display-board-callput', 'FHPIF05030100', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_COND_SCR_DIV_CODE': '20503', 'FID_MRKT_CLS_CODE': 'CO', 'FID_MTRT_CNT': '202612', 'FID_MRKT_CLS_CODE1': 'PO', 'FID_COND_MRKT_CLS_CODE': ''})
print('시세판 월물 필드', list((r.get('output1') or [{}])[0].keys()))
print('호출', k.calls, '오류', k.errors)
