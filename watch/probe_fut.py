#!/usr/bin/env python3
"""관심 100칸 — 시험(2026-12-16 사용자 "선물 입출강도" — 빈 실시간 20칸에 코스피200 선물 원자료 기록·미니 코스피200 선물·주식선물(삼성전자·SK하이닉스 등)).
  ① 한국투자 종목 마스터(지수선물 fo_idx_code_mts · 주식선물 fo_stk_code_mts)에서 미니 코스피200 선물과 ★ 관리 목록 종목의 주식선물 최근월물 코드를 찾는다
  ② 그 코드로 선물 현재가(FHMIF10000000, 시장 F·JF)를 한 번씩 불러 코드가 맞는지 본다
  조회만 한다(주문·계좌 없음). 웹소켓은 열지 않는다(모의·실전 키 모두 관심 100칸·지금판이 쓰는 중). 키는 환경변수로만 읽고 찍지 않는다.
"""
import io, os, sys, zipfile
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import requests
from reach.kis import KIS

STAR = ['005930', '000660', '009150', '036930', '005935', '000500', '347850', '042700', '456010', '356680']      # 12/16 관리 목록(watch-data last.json plan)
M = 'https://new.real.download.dws.co.kr/common/master/'


def master(name):
    b = requests.get(M + name, timeout=60).content
    z = zipfile.ZipFile(io.BytesIO(b)); out = []
    for nm in z.namelist(): out += z.read(nm).decode('cp949', 'replace').splitlines()
    return out


def main():
    print('오늘', date.today())
    idx = master('fo_idx_code_mts.mst.zip'); print('\n===== 지수선물 마스터 줄 수', len(idx))
    for ln in idx[:3]: print('  예:', ln[:200])
    mini = [ln for ln in idx if '미니' in ln and 'F ' in ln[:40]][:12]
    print('\n[미니 코스피200 선물 줄 — 처음 12]'); [print('  ', ln[:200]) for ln in mini]
    k150 = [ln for ln in idx if ('코스닥150' in ln or 'KOSDAQ150' in ln) and 'F ' in ln[:40]][:4]
    print('\n[코스닥150 선물 줄 — 처음 4]'); [print('  ', ln[:200]) for ln in k150]
    k200 = [ln for ln in idx if ln.split('|')[1:2] == ['A01703'] or 'A01703' in ln[:30]][:2]
    print('\n[코스피200 선물 A01703 줄]'); [print('  ', ln[:200]) for ln in k200]

    stk = master('fo_stk_code_mts.mst.zip'); print('\n===== 주식선물옵션 마스터 줄 수', len(stk))
    for ln in stk[:3]: print('  예:', ln[:220])
    for c in STAR:
        rows = [ln for ln in stk if c in ln][:6]
        print(f'\n[{c}] 줄 {len([ln for ln in stk if c in ln])}개 — 처음 6'); [print('   ', ln[:220]) for ln in rows]

    k = KIS(gap=0.4)
    if not k.ok(): print('실전 키 없음 — 현재가 시험 건너뜀'); return
    P = '/uapi/domestic-futureoption/v1/quotations/inquire-price'
    cand = []
    for ln in mini[:3]:
        f = ln.split('|'); cand.append(('F', f[1].strip() if len(f) > 1 else ''))
    for c in STAR:
        for ln in [x for x in stk if c in x][:3]:
            f = ln.split('|'); cand.append(('JF', f[1].strip() if len(f) > 1 else ''))
    seen = set()
    for mk, code in cand:
        if not code or (mk, code) in seen: continue
        seen.add((mk, code))
        r = k.get(P, 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': mk, 'FID_INPUT_ISCD': code}, tries=2)
        o = r.get('output1') or r.get('output') or {}
        if isinstance(o, list): o = o[0] if o else {}
        keep = {x: o.get(x) for x in ('hts_kor_isnm', 'futs_prpr', 'futs_prdy_vrss', 'acml_vol', 'hts_otst_stpl_qty', 'futs_last_tr_date', 'stck_prpr', 'prpr') if x in o}
        print(f'현재가 {mk} {code}: rt_cd {r.get("rt_cd")} {str(r.get("msg1", ""))[:40]} | {keep}')


if __name__ == '__main__':
    main()
