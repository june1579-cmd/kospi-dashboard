# 프로그램 매매 API 시험(2026-12-02): 한국투자로 '과거 시간대별' 프로그램 매매를 받을 수 있는지 로그로만 확인한다(저장 안 함). 키는 Secrets 이름으로만.
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS

k = KIS(gap=0.3) if __name__ == '__main__' else None
if __name__ == '__main__' and not k.ok(): print('키 없음'); sys.exit(0)
Q = '/uapi/domestic-stock/v1/quotations/'


def show(name, r):
    if not isinstance(r, dict): print(f'{name}: 응답 없음 {r!r}'[:200]); return
    print(f"== {name}: rt_cd={r.get('rt_cd')} msg={str(r.get('msg1', ''))[:60]}")
    for key in ('output', 'output1', 'output2'):
        o = r.get(key)
        if o is None: continue
        rows = o if isinstance(o, list) else [o]
        rows = [x for x in rows if isinstance(x, dict) and any(str(v).strip() for v in x.values())]
        if not rows: print(f'  {key}: 0행'); continue
        dk = [c for c in rows[0] if 'date' in c or 'dt' in c or c.endswith('_dd')]
        tk = [c for c in rows[0] if 'hour' in c or 'time' in c or c.endswith('_tm')]
        print(f'  {key}: {len(rows)}행 · 칸 {list(rows[0].keys())[:14]}')
        for c in dk + tk: print(f'    {c}: 처음 {rows[0].get(c)} · 끝 {rows[-1].get(c)}')
        print('    첫 줄', json.dumps(rows[0], ensure_ascii=False)[:300])


if __name__ == '__main__':
    # A. 코스피 프로그램 매매 종합현황(시간) — 날짜 칸이 없다. 시각만 / 시각+지난 날짜(무시되는지)
    base = {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': 'K', 'FID_SCTN_CLS_CODE': '', 'FID_INPUT_ISCD': '', 'FID_COND_MRKT_DIV_CODE1': '', 'FID_INPUT_HOUR_1': ''}
    show('A1 종합(시간) 오늘', k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', base))
    show('A2 종합(시간) 시각 100000', k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', dict(base, FID_INPUT_HOUR_1='100000')))
    show('A3 종합(시간) + 날짜 20261127', k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', dict(base, FID_INPUT_DATE_1='20261127', FID_INPUT_HOUR_1='153000')))
    # B. 종목별 프로그램 매매 추이(체결, 시간대별) — 삼성전자
    sb = {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930'}
    show('B1 종목(체결) 오늘', k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', sb))
    show('B2 종목(체결) + 날짜 20261127', k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', dict(sb, FID_INPUT_DATE_1='20261127', FID_INPUT_HOUR_1='153000')))
    # C. 코스피 프로그램 매매 종합현황(일별) — 얼마나 거슬러 가나
    for a, b in (('20261101', '20261201'), ('20250101', '20250131'), ('20200102', '20200131'), ('20150102', '20150130')):
        show(f'C 종합(일별) {a}~{b}', k.get(Q + 'comp-program-trade-daily', 'FHPPG04600001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': 'K', 'FID_INPUT_DATE_1': a, 'FID_INPUT_DATE_2': b}))
    # D. 프로그램 매매 투자자 매매 동향(당일)
    show('D 투자자 매매동향(당일)', k.get(Q + 'investor-program-trade-today', 'HHPPG046600C1', {'EXCH_DIV_CLS_CODE': 'J', 'MRKT_DIV_CLS_CODE': '1'}))
