#!/usr/bin/env python3
"""돈의 흐름 — 계산(임시: 수집 상태만 적는다. 본 계산은 이어지는 커밋에서)."""
import json
from pathlib import Path
R = Path(__file__).resolve().parent
try: st = json.load(open(R / 'data' / 'status.json', encoding='utf-8'))
except Exception: st = {}
out = R.parent / 'docs' / 'money' / 'data'; out.mkdir(parents=True, exist_ok=True)
json.dump({'status': st}, open(out / 'money.json', 'w', encoding='utf-8'), ensure_ascii=False)
