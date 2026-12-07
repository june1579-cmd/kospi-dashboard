# -*- coding: utf-8 -*-
"""시험 9(2026-12-07): 옵션 수집기 3줄 동시·초당 4건 묶음의 속도·오류(가까운 60종목만, 저장·중계 없음)."""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fo.opt_live as ol  # noqa: E402
t = time.time(); sys.argv = ['opt_live.py', '--mode', 'test']; ol.main(); print('@@ 걸린 초', round(time.time() - t, 1), flush=True)
