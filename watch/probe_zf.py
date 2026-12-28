#!/usr/bin/env python3
"""관심 100칸 — 시험(2026-12-28 사용자 "주식선물 종목도 추가").
  ① 한국투자 주식선물 마스터(fo_stk_code_mts)에서 주식선물이 있는 종목 수·줄 꼴·예
  ② 삼성전자 주식선물 최근월물로 선물 현재가(FHMIF10000000)·호가(FHMIF10010000)를 시장 JF 로 한 번씩 조회해 받은 칸 이름·값을 모두 찍는다
조회만 한다(주문·계좌 없음). 웹소켓은 열지 않는다(실전 키 웹소켓은 지금판이 쓰는 중). 키는 환경변수로만 읽고 찍지 않는다.
"""
import io, json, os, sys, zipfile
from datetime import date, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import requests
from reach.kis import KIS, second_thursday

M = 'https://new.real.download.dws.co.kr/common/master/fo_stk_code_mts.mst.zip'


def month_front(d, prod):
    y, m = d.year, d.month
    if d > second_thursday(y, m):
        m += 1
        if m > 12: m = 1; y += 1
    return f"A{prod}{y % 10}{m:02d}"


def main():
    b = requests.get(M, timeout=60).content; z = zipfile.ZipFile(io.BytesIO(b)); lines = []
    for nm in z.namelist(): lines += z.read(nm).decode('cp949', 'replace').splitlines()
    print('마스터 줄', len(lines))
    for ln in lines[:4]: print('  예', ln[:260])
    got, names, codes = {}, {}, {}
    for ln in lines:
        f = ln.split('|')
        if len(f) < 9: continue
        code, nmx = f[1].strip(), f[3]
        u = next((x.strip() for x in f[6:9] if len(x.strip()) == 6 and x.strip().isalnum() and x.strip()[0].isdigit()), '')
        if len(code) == 6 and code[0] == 'A' and ' F 2' in nmx and u:
            if u not in got: got[u] = code[1:3]; names[u] = nmx.strip(); codes[u] = []
            codes[u].append(code)
    print('주식선물 있는 종목', len(got))
    for u in list(got)[:15]: print('  ', u, got[u], names[u], codes[u][:3])
    alnum = [u for u in got if not u.isdigit()]
    print('숫자만이 아닌 기초 종목 코드', len(alnum), alnum[:10])
    # 삼성전자 줄 전체(칸 수·칸 자리)
    for ln in [x for x in lines if '005930' in x][:3]:
        f = ln.split('|'); print('  칸', len(f), [(i, s.strip()) for i, s in enumerate(f)])
    k = KIS(gap=0.5)
    if not k.ok(): print('실전 키 없음 — 조회 건너뜀'); return
    fc = month_front(date.today(), got.get('005930', '11'))
    for tr, path in (('FHMIF10000000', 'inquire-price'), ('FHMIF10010000', 'inquire-asking-price')):
        r = k.get('/uapi/domestic-futureoption/v1/quotations/' + path, tr, {'FID_COND_MRKT_DIV_CODE': 'JF', 'FID_INPUT_ISCD': fc}, tries=2)
        print('\n=====', tr, fc, r.get('rt_cd'), str(r.get('msg1', ''))[:60])
        for part in ('output', 'output1', 'output2', 'output3'):
            o = r.get(part)
            if isinstance(o, list): o = o[0] if o else {}
            if o: print('  ', part, json.dumps(o, ensure_ascii=False)[:4000])


if __name__ == '__main__':
    main()
