# claude.ai '통합 결론 대시보드'에 올릴 파일을 만든다(2026-12-02). 웹판과 같은 페이지 코드 + 자료 사본을 페이지 안에도 넣어 둔다(파일을 못 읽을 때 대비).
#   python verdict/export_artifact.py /home/claude/verdict_out   →  index.html, data/verdict.json
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1] if len(sys.argv) > 1 else 'verdict_out'; os.makedirs(os.path.join(out, 'data'), exist_ok=True)
s = open(os.path.join(ROOT, 'docs', 'verdict', 'index.html'), encoding='utf-8').read(); V = open(os.path.join(ROOT, 'docs', 'verdict', 'data', 'verdict.json'), encoding='utf-8').read()
j = json.loads(V); s = s.replace('<script src="../webnav.js" defer></script>\n', ''); b = "<script>\n(function(){\n'use strict';"
if s.count(b) != 1: sys.exit('페이지 꼴이 바뀌어 사본을 넣을 자리를 찾지 못함')
open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(s.replace(b, '<script type="application/json" id="snap">' + V.replace('</', '<\\/') + '</script>\n' + b))
open(os.path.join(out, 'data', 'verdict.json'), 'w', encoding='utf-8').write(V)
t = j['targets']['kospi']['h'][0]
print(f"계산 {j['built']} · {j['stage']} · 기준일 {j['base_date']} · 코스피 {t['target_date']} 상승 {t['p']}%(기준선 {t['base']}%, 반영 판 {t['k']}개)")
