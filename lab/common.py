# -*- coding: utf-8 -*-
"""대시보드 연구소 — 공통 도구(2026-12-07). 표준 라이브러리만 쓴다(설치할 것 없음).
계산은 GitHub Actions(lab-ledger·lab-gate)에서만 돈다. 키·로그인·한국투자 호출 없음 — 저장소에 이미 있는 자료만 읽는다."""
import datetime
import json
import math
import os

KST = datetime.timezone(datetime.timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def now():
    return datetime.datetime.now(KST)


def today():
    return now().strftime('%Y-%m-%d')


def stamp():
    return now().strftime('%Y-%m-%d %H:%M KST')


def jload(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def jsave(path, obj):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, path)


def num(x):
    """숫자로 읽히면 float, 아니면 None(빈 칸·NaN 포함)."""
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(v) or math.isinf(v)) else v


def config(root=None):
    return jload(os.path.join(root or ROOT, 'lab', 'config.json'), {}) or {}


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None
