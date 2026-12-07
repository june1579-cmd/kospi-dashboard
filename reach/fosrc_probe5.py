# -*- coding: utf-8 -*-
"""시험 5(2026-12-07): fo/collect_open.py 를 실제 응답으로 '복사본'에 끝까지 돌려 본다(저장소에는 쓰지 않음, KRX 로그인 없음).
deriv-research 의 deriv/data 를 임시 폴더로 복사 → kis·open 실행 → 파일마다 바뀐 줄을 '@@ ' JSON 으로 남긴다.
실행: reach-probe 워크플로, script = fosrc_probe5.py
"""
import json
import os
import shutil
import sys
import tempfile

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fo.collect_open as co  # noqa: E402

SRC = '_deriv/deriv/data'


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:7000], flush=True)


tmp = tempfile.mkdtemp(); dv = os.path.join(tmp, 'data'); shutil.copytree(SRC, dv); os.makedirs(os.path.join(tmp, 'out'))
NAMES = ['k200_long', 'kospi_long', 'fut_front_daily', 'program_daily', 'opt_chainx_daily', 'opt_chainwt_daily', 'opt_chainwm_daily']
before = {n: co.rd(dv, n)[0] for n in NAMES}
sys.argv = ['collect_open.py', 'kis', 'open', '--deriv', dv]
co.main()
for n in NAMES:
    a, b = before[n], co.rd(dv, n)[0]
    if a is None or b is None: say('파일 없음', 파일=n); continue
    key = lambda df: df.astype(str).apply('|'.join, axis=1)
    cols = [c for c in b.columns if c in a.columns and c != '수집시각']
    ka, kb = set(key(a[cols])), set(key(b[cols]))
    new = b[~key(b[cols]).isin(ka)]; gone = a[~key(a[cols]).isin(kb)]
    say(f'바뀐 줄 {n}', 전=len(a), 후=len(b), 칸=list(b.columns), 새_줄=len(new), 빠진_줄=len(gone),
        새_보기=new.head(4).to_dict('records'), 빠진_보기=gone.head(3).to_dict('records'))
say('기록', 줄=co.LOG[-25:])
