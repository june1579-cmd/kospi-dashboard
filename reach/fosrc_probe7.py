# -*- coding: utf-8 -*-
"""시험 7(2026-12-07, 사용자 "kospi 시리즈 일별시세정보 신청완료"): KRX 공개 API idx/kospi_dd_trd 가 승인됐는지,
코스피·코스피200 일별(시·고·저·종·거래량·거래대금·상장시가총액)이 기존 KRX(pykrx) 줄과 같은지 대조. 로그인 없음·저장 없음.
실행: reach-probe 워크플로, script = fosrc_probe7.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fo.collect_open as co  # noqa: E402

DV = '_deriv/deriv/data'


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:6000], flush=True)


for d8 in ('20261204', '20261203', '20261127', '20200102'):
    rows, why = co.kopen('idx/kospi_dd_trd', d8)
    if rows is None: say('응답 없음', 날짜=d8, why=why); break
    say('응답', 날짜=d8, 줄=len(rows), 이름=[r.get('IDX_NM') for r in rows][:12], 칸=list(rows[0].keys()) if rows else None)
    for name, nm in (('k200_long', '코스피200'), ('kospi_long', '코스피')):
        r = next((x for x in rows if str(x.get('IDX_NM', '')).replace(' ', '') == nm), None)
        kk, _ = co.rd(DV, name); kk = kk.set_index(kk['날짜'].str[:10])
        ds = f'{d8[:4]}-{d8[4:6]}-{d8[6:]}'
        if r is None or ds not in kk.index: say('대조 못 함', 파일=name, 날짜=ds, 찾음=r is not None); continue
        k0 = kk.loc[ds]
        pairs = {c: (co.num(r.get(a)), co.num(k0[c])) for a, c in (('OPNPRC_IDX', '시가'), ('HGPRC_IDX', '고가'), ('LWPRC_IDX', '저가'), ('CLSPRC_IDX', '종가'),
                                                                   ('ACC_TRDVOL', '거래량'), ('ACC_TRDVAL', '거래대금'), ('MKTCAP', '상장시가총액'))}
        say('대조', 파일=name, 날짜=ds, 같음={c: (a is not None and b is not None and abs(a - b) < 0.006) for c, (a, b) in pairs.items()}, 값=pairs)
