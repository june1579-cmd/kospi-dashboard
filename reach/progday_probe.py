# 프로그램 매매 일별(FHPPG04600001) 시험(2027-01-02 수리): 12/29 저녁부터 새 날짜가 안 들어온 까닭 — 기간을 바꿔 가며 어느 날짜까지 오는지 로그로만 본다(저장 안 함). 키는 Secrets 이름으로만.
import datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS

Q = '/uapi/domestic-stock/v1/quotations/'


def show(k, a, b, mkt='K', div='J'):
    r = k.get(Q + 'comp-program-trade-daily', 'FHPPG04600001', {'FID_COND_MRKT_DIV_CODE': div, 'FID_MRKT_CLS_CODE': mkt, 'FID_INPUT_DATE_1': a, 'FID_INPUT_DATE_2': b}, tries=1)
    if r.get('rt_cd') == 'E': print('연결 안 됨 — 이 러너는 한국투자에 못 붙음, 끝냄'); sys.exit(0)
    rows = r.get('output') or r.get('output1') or []
    if isinstance(rows, dict): rows = [rows]
    ds = [str(x.get('stck_bsop_date', '')) for x in rows]
    print(f"== {div}/{mkt} {a or '빈칸'}~{b or '빈칸'}: rt_cd={r.get('rt_cd')} {str(r.get('msg1', ''))[:50]} · {len(rows)}행 · 처음 {ds[:3]} 끝 {ds[-3:]}", flush=True)
    for x in sorted(rows, key=lambda x: str(x.get('stck_bsop_date', '')))[-5:]:
        print('   ', x.get('stck_bsop_date'), {c: x.get(c) for c in ('arbt_smtn_ntby_tr_pbmn', 'nabt_smtn_ntby_tr_pbmn', 'whol_smtn_ntby_tr_pbmn', 'whol_smtn_seln_tr_pbmn', 'whol_smtn_shnu_tr_pbmn')}, flush=True)


if __name__ == '__main__':
    k = KIS(gap=0.5)
    if not k.ok(): print('키 없음'); sys.exit(0)
    t = dt.date.today(); f = lambda n: (t - dt.timedelta(days=n)).strftime('%Y%m%d')
    for a, b in ((f(45), f(0)), (f(30), f(0)), (f(10), f(0)), (f(45), '20261230'), ('20261228', '20261230'), ('20261229', '20261229'), ('20261230', '20261230'), ('20261201', '20261231'), ('', '')): show(k, a, b)
    show(k, f(45), f(0), 'Q'); show(k, f(45), f(0), 'K', 'UN'); show(k, f(45), f(0), 'K', 'NX')
