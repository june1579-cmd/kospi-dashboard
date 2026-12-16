# claude.ai '통합 결론 대시보드'에 올릴 파일을 만든다(2026-12-02). 웹판과 같은 페이지 코드 + 자료 사본을 페이지 안에도 넣어 둔다(파일을 못 읽을 때 대비).
#   python verdict/export_artifact.py /home/claude/verdict_out   →  index.html, data/verdict.json, data/brief.json, data/log/<대상일>_<판>.json
# 2026-12-03 수리 U-1203-6: 웹판처럼 「확정 예측」 띠를 #sub 아래에 그린다. claude.ai 쪽은 바깥 자료(docs/judge·docs/reach)를 못 읽으므로
#   brief.json 과 그날 판 기록을 data/ 에 함께 올리고, 같은 사본을 페이지 안에도 넣는다. 띠 그리기는 docs/judge/embed.js 의 build() 를 그대로 쓴다.
#   올릴 때는 index.html 과 data/ 아래 파일을 모두 올린다.
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1] if len(sys.argv) > 1 else 'verdict_out'; os.makedirs(os.path.join(out, 'data'), exist_ok=True)
s = open(os.path.join(ROOT, 'docs', 'verdict', 'index.html'), encoding='utf-8').read(); V = open(os.path.join(ROOT, 'docs', 'verdict', 'data', 'verdict.json'), encoding='utf-8').read()
j = json.loads(V); s = s.replace('<script src="../webnav.js" defer></script>\n', ''); b = "<script>\n(function(){\n'use strict';"
if s.count(b) != 1: sys.exit('페이지 꼴이 바뀌어 사본을 넣을 자리를 찾지 못함')
esc = lambda t: t.replace('</', '<\\/')

# 「확정 예측」 띠: 웹판은 ../judge/embed.js 를 불러 스스로 그린다. 여기서는 그 줄을 빼고, 같은 build() 를 페이지 안에 넣어 data/ 의 사본으로 그린다.
strip, files, day = '', [], None
s = s.replace('<script src="../judge/embed.js" defer></script>\n', '')
s = s.replace('<script src="../usxlive.js" defer></script>\n', '')      # 2026-12-09 U-1208-7 ①: 미국 낮 시세 줄은 웹판에서만 실시간(claude.ai 판은 바깥 중계를 못 읽어 기본 글이 남는다)
try:
    sys.path.insert(0, os.path.join(ROOT, 'reach')); import judge_strip as JS
    day = JS.pick_day()
    if day:
        logs, brief = JS.load(day)
        os.makedirs(os.path.join(out, 'data', 'log'), exist_ok=True)
        json.dump(brief, open(os.path.join(out, 'data', 'brief.json'), 'w', encoding='utf-8'), ensure_ascii=False); files.append('data/brief.json')
        for k, L in logs.items():
            json.dump(L, open(os.path.join(out, 'data', 'log', f'{day}_{k}.json'), 'w', encoding='utf-8'), ensure_ascii=False); files.append(f'data/log/{day}_{k}.json')
        E = open(os.path.join(ROOT, 'docs', 'judge', 'embed.js'), encoding='utf-8').read()
        snap = json.dumps({'day': day, 'boards': list(logs), 'logs': logs, 'brief': brief}, ensure_ascii=False)
        strip = ('<script type="application/json" id="judge-snap">' + esc(snap) + '</script>\n'
                 '<script>\nwindow.__judgeStrip = 1; (function () { var module = {exports: {}};\n' + esc(E) + '\nwindow.__judgeBuild = module.exports.build; })();\n'
                 "(function () {  // 확정 예측 띠 — data/ 사본(올린 시각 기준)을 읽고, 못 읽으면 페이지 안 사본으로 그린다\n"
                 "  var S = {}; try { S = JSON.parse(document.getElementById('judge-snap').textContent); } catch (e) { return; }\n"
                 "  function get(u, d) { return fetch(u, {cache: 'no-store'}).then(function (r) { return r.ok ? r.json() : d; }).catch(function () { return d; }); }\n"
                 "  function draw() { if (!window.__judgeBuild || !S.day) return;\n"
                 "    Promise.all([get('data/brief.json', S.brief)].concat((S.boards || []).map(function (k) { return get('data/log/' + S.day + '_' + k + '.json', S.logs[k]); }))).then(function (r) {\n"
                 "      var logs = {}; (S.boards || []).forEach(function (k, i) { var L = r[i + 1]; if (L && L.for_date === S.day) logs[k] = L; });\n"
                 "      var html = window.__judgeBuild(S.day, logs, r[0] || S.brief, 'verdict'); if (!html) return;\n"
                 "      html = html.replace('href=\"../judge/\"', 'href=\"https://june1579-cmd.github.io/kospi-dashboard/judge/\" target=\"_blank\" rel=\"noopener\"');\n"
                 "      var box = document.getElementById('judge-strip'), sub = document.getElementById('sub');\n"
                 "      if (!box) { if (!sub || !sub.parentNode) return; box = document.createElement('div'); box.id = 'judge-strip'; box.style.cssText = 'border:1px solid var(--bd,#e3e6ea);border-radius:10px;padding:8px 10px;margin:8px 0'; sub.parentNode.insertBefore(box, sub.nextSibling); }\n"
                 "      box.innerHTML = html; });\n"
                 "  }\n"
                 "  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', draw); else draw();\n"
                 "})();\n</script>\n")
except Exception as e:                                         # 띠를 못 만들어도 페이지는 그대로 만든다
    print('확정 예측 띠를 넣지 못함:', e)

open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(s.replace(b, '<script type="application/json" id="snap">' + esc(V) + '</script>\n' + strip + b))
open(os.path.join(out, 'data', 'verdict.json'), 'w', encoding='utf-8').write(V)
# 2026-12-14 하루 움직임 예측: 채점·지난 날(data/daypath.json)과 오늘 장 전 판(장중 도달 확률의 path.json → data/rpath.json)을 함께 올린다
for src, dst in ((os.path.join(ROOT, 'docs', 'verdict', 'data', 'daypath.json'), 'daypath.json'), (os.path.join(ROOT, 'docs', 'reach', 'data', 'path.json'), 'rpath.json'),
                 (os.path.join(ROOT, 'docs', 'verdict', 'data', 'nxt_anchor.json'), 'nxt_anchor.json')):   # 2026-12-16 프리마켓(8시) 기준 검증표
    try: open(os.path.join(out, 'data', dst), 'w', encoding='utf-8').write(open(src, encoding='utf-8').read()); files.append('data/' + dst)
    except Exception as e: print('하루 경로 자료를 넣지 못함:', dst, e)
t = j['targets']['kospi']['h'][0]
print(f"계산 {j['built']} · {j['stage']} · 기준일 {j['base_date']} · 코스피 {t['target_date']} 상승 {t['p']}%(기준선 {t['base']}%, 반영 판 {t['k']}개)")
print('올릴 파일: index.html, data/verdict.json' + ''.join(', ' + f for f in files) + (f' · 확정 예측 대상일 {day}' if files else ' · 확정 예측 띠 없음'))
