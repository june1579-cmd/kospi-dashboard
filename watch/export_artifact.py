#!/usr/bin/env python3
"""관심 100칸 — claude.ai 대시보드에 올릴 한 파일짜리 페이지를 만든다(2026-12-09, 사용자 선택 '웹판+claude.ai — claude.ai 는 마지막 저장값').
평소 갱신(예약 작업)은 이 스크립트를 돌리지 않고 파일 세 개를 그대로 올린다: index.html(= docs/watch/index.html) · data/last.json(중계 /last?ch=watch, 안 되면 watch-data 가지 last.json) ·
data/verdict.json(= docs/verdict/data/verdict.json). 페이지가 GitHub Pages 가 아닌 곳에서 열리면 스스로 이 파일들을 읽어 '마지막 저장값' 꼴로 그린다.
이 스크립트는 그 값을 페이지 안에 넣은 한 파일을 만들 때(손으로 확인·예비용) 쓴다.
2026-12-16: 자세히 창의 세력 매집 기간 고르기는 data/vph/index.json·data/vph/<종목>.json(= docs/watch/data/vph/)도 읽는다 — 갱신할 때 이 파일들도 같은 경로로 함께 올린다.
웹판(docs/watch/index.html)과 같은 페이지 코드에 마지막 저장값(watch-data 가지 last.json)과 통합 결론 요약(docs/verdict/data/verdict.json)을 넣는다.
claude.ai 대시보드는 바깥 주소(실시간 중계·GitHub)를 읽지 못해 실시간 연결·칸 넣기/빼기는 웹판에서만 된다(페이지가 스스로 '마지막 저장값' 꼴로 그린다).
  python watch/export_artifact.py /tmp/watch_out [last.json 경로 또는 주소]   →  /tmp/watch_out/index.html
"""
import json, os, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELAY = 'https://kospi-rt-relay.june1579.workers.dev/last?ch=watch'                       # 실시간 중계가 기억한 마지막 값(가장 새것)
SRC = 'https://raw.githubusercontent.com/june1579-cmd/kospi-dashboard/watch-data/last.json'   # 토막이 끝날 때 올린 값(예비)


def get(src):
    if src.startswith('http'):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(src, headers={'User-Agent': 'watch-export'}), timeout=30).read().decode())
        except Exception:
            if src != SRC: raise
            sys.path.insert(0, ROOT); import ghread                          # 공개 주소로 못 읽을 때의 예비 길(2027-01-02)
            return json.loads(ghread.api('watch-data', 'last.json').decode())
    return json.load(open(src, encoding='utf-8'))


def load(src=None):
    """last.json 꼴로 돌려준다. 중계 /last 꼴({cfg:{type:'cfg'…}, q:{…}, sa:{…}})이면 바꿔 준다"""
    tried = [src] if src else [RELAY, SRC]
    for u in tried:
        try:
            j = get(u)
            if isinstance(j.get('cfg'), dict) and j['cfg'].get('type') == 'cfg':
                q = j.get('q') or {}
                j = {'saved': f"{q.get('date', '')} {q.get('at', '')}".strip() or None, 'cfg': {'v': j['cfg'].get('v'), 'cells': j['cfg'].get('cells')}, 'q': q or None, 'sa': j.get('sa'), 'sx': j.get('sx'), 'vpa': j.get('vpa'), 'vp': j.get('vp')}
            if j.get('cfg'): print('읽음', u); return j
        except Exception as e: print('못 읽음', u, type(e).__name__)
    sys.exit('마지막 값을 읽지 못함')


def verdict():
    try:
        v = json.load(open(os.path.join(ROOT, 'docs', 'verdict', 'data', 'verdict.json'), encoding='utf-8'))
        t = (v.get('targets') or {}).get('kospi') or {}; h = (t.get('h') or [{}])[0]; b = h.get('band') or {}
        p = h.get('p'); lo, hi = b.get('lo'), b.get('hi')
        text = (f"코스피 {h.get('target_date', '')} 종가가 {t.get('base_date', '')} 종가({t.get('close', 0):,.2f})보다 높을 확률 {p:.1f}%"
                + (f" · 80% 범위 {lo:,.0f}~{hi:,.0f}" if lo and hi else '') + f" · {v.get('stage', '')}") if p is not None else '통합 결론 값 없음'
        return {'p': p, 'text': text, 'built': v.get('built')}
    except Exception as e:
        return {'p': None, 'text': f'통합 결론 값을 읽지 못함({type(e).__name__})', 'built': None}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'watch_out'; src = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(out, exist_ok=True)
    last = load(src)
    snap = {'saved': last.get('saved'), 'cfg': last.get('cfg'), 'q': last.get('q'), 'sa': last.get('sa'), 'sx': last.get('sx'), 'vpa': last.get('vpa'), 'vp': last.get('vp'), 'verdict': verdict()}
    s = open(os.path.join(ROOT, 'docs', 'watch', 'index.html'), encoding='utf-8').read()
    s = s.replace('<script src="../webnav.js" defer onerror="this.remove()"></script>\n', '')
    mark = "<script>\n{\n'use strict';"
    if s.count(mark) != 1: sys.exit('페이지 꼴이 바뀌어 사본을 넣을 자리를 찾지 못함')
    js = json.dumps(snap, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    s = s.replace(mark, '<script>window.__WATCH_SNAP = ' + js + ';</script>\n' + mark)
    open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(s)
    print('만듦', os.path.join(out, 'index.html'), f'{len(s) // 1024}KB · 저장 시각', snap['saved'], '· 칸 구성 v', (snap['cfg'] or {}).get('v'))


if __name__ == '__main__':
    main()
