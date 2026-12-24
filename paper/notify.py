# -*- coding: utf-8 -*-
"""paper/notify.py — 모의투자 알림 글 만들기(2026-12-24 사용자 지시 '카카오톡 알림 정리').

사용자가 고른 것(2026-12-24): 카카오톡은 ① 모의투자가 통과될 때 = 등급이 '통과'가 된 때 + 설정이 자동으로 바뀐 때(도전자가 잠금 기준을 넘음)
  ② 모의투자 결과를 매일 = 거래일 저녁 계산 직후(21:20쯤) 숫자만: 그날 거래 수·이긴 비율·합계, 가장 번·잃은 에이전트, 누적, 등급 수.
이 파일은 글만 쓴다 — 계산(run.py)·잠금 규칙(rules.json)·장부는 읽기만 한다. 보내는 일은 paper 워크플로의 notify 작업(kakao_send.py)이 한다.

읽는 것: docs/paper/data/paper.json(에이전트·등급·설정 변경 기록) · docs/paper/data/live.json(실전 장부 전체)
쓰는 것: alerts/paper_daily.txt(그날 결과 — 새 거래일일 때만) · alerts/paper_pass.txt(새 통과·새 설정 변경이 있을 때만) · paper/state/notify.json(어디까지 알렸나)
  notify.json: daily = 결과 글을 쓴 마지막 거래일 · pass_day = 통과 글을 쓴 마지막 거래일 · grades = 그때 등급 · promos = 알린 설정 변경.
  카카오톡이 나가지 못한 날은 inbox-tool(보충 발송 · 매일 07:53 점검)이 daily·pass_day 가 사흘 안이면 같은 글을 다시 보낸다(이미 나간 글은 다시 가지 않음).
  같은 거래일을 두 번 계산해도(예비 칸·손 실행) 글을 다시 쓰지 않는다. 처음 돌 때는 지금 등급을 적어 두기만 한다(이미 통과인 것을 새 통과로 알리지 않게).
수익률은 거래별 순수익률의 단순 합계(복리 아님 — 사용자 2026-11-24). 견줄 대상(매일 시가 매수 등)은 거래 수·합계에 넣지 않고 따로 한 줄.
사용: python paper/notify.py [--root 저장소 경로] [--dry]
"""
import argparse, json, os, sys

BASE_GRADE = '견줄 대상'
FIT = 200          # 카카오톡 한 통에 들어가는 글자 수


def jload(p, default=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return default

def pct(x, nd=2):
    """+1.35% · −0.27% (빼기표는 −)"""
    s = f'{abs(x):.{nd}f}%'
    return ('+' if x > 0 else '−' if x < 0 else '') + s

def md(d):
    """2026-12-24 → 12/24"""
    return f'{int(d[5:7])}/{int(d[8:10])}' if d and len(d) >= 10 else str(d)

def cut(s, n):
    s = ' '.join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + '…'

def rows_of(live, key_cols, key_rows):
    cols = live.get(key_cols) or []
    return [dict(zip(cols, r)) for r in (live.get(key_rows) or [])]


def daily_text(doc, live, lost=()):
    """그날 결과 글(200자 안쪽 — 카카오톡 한 통). 그날 본 장부 거래가 없으면 None. lost = 통과에서 내려온 에이전트 이름들(있으면 한 줄)."""
    day = doc.get('last_date'); ag = {a['id']: a for a in doc.get('agents', [])}
    base = {i for i, a in ag.items() if a.get('grade') == BASE_GRADE}
    main = [r for r in rows_of(live, 'cols', 'rows') if r.get('agent') not in base]
    opt = [r for r in rows_of(live, 'opt_cols', 'opt_rows') if r.get('agent') not in base]
    today = [r for r in main if r.get('date') == day]
    if not day or not today: return None
    n = len(today); win = sum(1 for r in today if r['net'] > 0); tot = sum(r['net'] for r in today)
    by = {}
    for r in today: by[r['agent']] = by.get(r['agent'], 0.0) + r['net']
    best = max(by, key=lambda k: by[k]); worst = min(by, key=lambda k: by[k])
    bl = [r for r in rows_of(live, 'cols', 'rows') if r.get('date') == day and r.get('agent') == 'base_long']
    g = {}
    for a in ag.values():
        if a.get('grade') != BASE_GRADE: g[a.get('grade')] = g.get(a.get('grade'), 0) + 1
    start = doc.get('start_live') or (main[0]['date'] if main else day)
    od = max((r['date'] for r in opt), default=None); o = [r for r in opt if r['date'] == od]

    def build(nl, base_desc, drop):
        nm = lambda i: cut((ag.get(i) or {}).get('name') or i, nl)
        L = [f'[모의투자 {md(day)}] 거래 {n}건 · 이긴 {win}건({round(win * 100 / n)}%) · 합계 {pct(tot)}']
        if lost: L.append('통과 풀림: ' + cut(', '.join(lost), 40))
        if len(by) > 1 and by[best] > by[worst] and 'agent' not in drop: L.append(f'번 것: {nm(best)} {pct(by[best])} · 잃은 것: {nm(worst)} {pct(by[worst])}')
        if bl and 'base' not in drop: L.append(f'견줄 값({base_desc}) {pct(bl[0]["net"])}')
        L.append(f'누적({md(start)}~) {len(main)}건 {pct(sum(r["net"] for r in main), 1)} · 통과 {g.get("통과", 0)} · 관찰 {g.get("관찰", 0)} · 미달 {g.get("미달", 0)}')
        if o and 'opt' not in drop: L.append(f'옵션({md(od)}) {len(o)}건 {pct(sum(r["net"] for r in o))}')
        L.append('모의 거래 · 투자 권유 아님')
        return '\n'.join(L)
    # 200자를 넘으면 차례로 줄인다(2026-12-24 — 전에는 줄부터 빼서 거래일 14일 가운데 여러 날 옵션 줄이 말없이 빠질 뻔함):
    #   견줄 값 설명 짧게 → 이름 짧게 → 그래도 넘치면 견줄 값 줄 → 옵션 줄 → 번 것·잃은 것 줄. 거래·합계·누적·등급 수는 빼지 않는다.
    t = ''
    for v in ((16, '시가 매수→15:15', ()), (16, '시가 매수', ()), (12, '시가 매수', ()), (9, '시가 매수', ()), (9, '', ('base',)), (9, '', ('base', 'opt')), (9, '', ('base', 'opt', 'agent'))):
        t = build(*v)
        if len(t) <= FIT: break
    return t


def pass_texts(doc, st):
    """새 통과·새 설정 변경 글들. st(알린 기록)를 고친다. 돌려주는 값: (글 목록, 통과가 풀린 이름들)."""
    out, lost = [], []
    day = doc.get('last_date'); first = 'grades' not in st
    old = st.get('grades') or {}; new = {}
    for a in doc.get('agents', []):
        g = a.get('grade')
        if g == BASE_GRADE: continue
        new[a['id']] = g
        if first: continue
        was = old.get(a['id'])
        if g == '통과' and was != '통과':
            c = a.get('champ') or {}; t = c.get('test') or {}; f = c.get('fwd') or {}
            L = [f"[모의투자 통과] {cut(a.get('board', ''), 14)} · {cut(a.get('name', a['id']), 18)} — {was or '새 에이전트'} → 통과 ({md(day)})"]
            if t.get('n'): L.append(f"시험 구간 {t['n']}건 · 평균 {pct(t.get('mean', 0), 3)} · 이긴 비율 {round(t.get('hit', 0))}%")
            if f.get('days') is not None: L.append(f"실전 확인 {f.get('days')}거래일 {f.get('n')}건 합계 {pct(f.get('sum', 0))}")
            L.append('잠금 기준과 실전 확인을 모두 채움 · 투자 권유 아님')
            out.append('\n'.join(L))
        elif was == '통과' and g != '통과': lost.append(f"{cut(a.get('name', a['id']), 14)}({g})")
    st['grades'] = new
    seen = set(st.get('promos') or [])
    for x in (doc.get('promotions') or [])[::-1]:     # 옛 것부터
        key = f"{x.get('at', '')}|{x.get('agent', '')}"
        if key in seen: continue
        seen.add(key)
        if first: continue
        t = x.get('test') or {}
        L = [f"[모의투자 설정 자동 변경] {cut(x.get('name', x.get('agent', '')), 30)} ({md(str(x.get('at', ''))[:10])})",
             f"전: {cut(x.get('before', ''), 52)}", f"후: {cut(x.get('after', ''), 52)}"]
        if t.get('n'): L.append(f"시험 구간 {t['n']}건 · 평균 {pct(t.get('mean', 0), 3)} · 이긴 비율 {round(t.get('hit', 0))}% · p {x.get('p')}")
        out.append('\n'.join(L))
    st['promos'] = sorted(seen)[-400:]
    return out, lost


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args(); R = a.root
    doc = jload(os.path.join(R, 'docs/paper/data/paper.json')); live = jload(os.path.join(R, 'docs/paper/data/live.json'), {})
    if not doc: print('paper.json 을 못 읽음 — 알림 글을 쓰지 않음'); return 0
    sp = os.path.join(R, 'paper/state/notify.json'); st = jload(sp, {}) or {}
    first = 'grades' not in st
    day = doc.get('last_date')
    passes, lost = pass_texts(doc, st)
    daily = None
    if day and day > (st.get('daily') or ''):
        daily = daily_text(doc, live, lost)
        if daily: st['daily'] = day
    print(f"모의투자 알림 글: 거래일 {day} · 매일 결과 {'씀' if daily else '없음(이미 알렸거나 그날 거래 없음)'} · 통과·설정 변경 {len(passes)}건" + (' · 처음 실행(지금 등급·설정 변경 기록만 적어 둠)' if first else ''))
    if daily: print('--- 매일 결과 ---\n' + daily)
    for p in passes: print('--- 통과 ---\n' + p)
    if a.dry: return 0
    os.makedirs(os.path.join(R, 'alerts'), exist_ok=True); os.makedirs(os.path.dirname(sp), exist_ok=True)
    if daily: open(os.path.join(R, 'alerts/paper_daily.txt'), 'w', encoding='utf-8').write(daily + '\n')
    if passes: open(os.path.join(R, 'alerts/paper_pass.txt'), 'w', encoding='utf-8').write('\n=====\n'.join(passes) + '\n'); st['pass_day'] = day
    json.dump(st, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True); open(sp, 'a', encoding='utf-8').write('\n')
    return 0

if __name__ == '__main__': sys.exit(main())
