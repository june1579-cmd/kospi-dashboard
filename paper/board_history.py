# 모의투자 연구소 — 장중 도달 확률(16:20판·06:50판·09:10판)의 과거 예측을 길게 다시 계산(2026-12-05 사용자 지시 "250일치 진행")
#   적중표(docs/reach/data/hits.json)는 최근 30거래일만 싣는다. 같은 함수(reach/hits.py build)를 날 수만 늘려 불러
#   '그날 전까지 자료로만 다시 학습해 낸 값'을 paper/state/hist_hits.json 에 쌓는다. 장중 도달 확률의 코드·화면·자료는 건드리지 않는다.
#   실제로 낸 기록(src '기록')이 있는 날은 그 값을 그대로 둔다. GitHub Actions(paper 워크플로)에서만 돌린다.
#   python paper/board_history.py --deriv _deriv/deriv/data --days 260
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
KEEP = ('src', 'p_up1', 'p_dn1', 'hi_q10', 'hi_q50', 'hi_q90', 'lo_q10', 'lo_q50', 'lo_q90')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', required=True); ap.add_argument('--days', type=int, default=260)
    ap.add_argument('--min-have', type=int, default=200, help='이미 이만큼 쌓여 있으면 건너뜀(--force 로 무시)'); ap.add_argument('--force', action='store_true'); a = ap.parse_args()
    p = os.path.join(ROOT, 'paper', 'state', 'hist_hits.json')
    try: cur = json.load(open(p, encoding='utf-8'))
    except Exception: cur = {}
    if len(cur) >= a.min_have and not a.force: print('과거 예측이 이미', len(cur), '일 — 건너뜀'); return 0
    from reach.model import load
    from reach import hits
    t0 = time.time(); D = load(a.deriv); H = hits.build(D, n_days=a.days, n_sum=20); add = keep = 0
    for r in H['rows']:
        d = r['date']; old = cur.get(d) or {}; new = {}
        for b, x in (r.get('boards') or {}).items():
            if (old.get(b) or {}).get('src') == '기록': new[b] = old[b]; keep += 1          # 실제로 낸 값이 먼저
            else: new[b] = {k: v for k, v in x.items() if k in KEEP}; add += 1
        for b, x in old.items(): new.setdefault(b, x)
        cur[d] = new
    json.dump({k: cur[k] for k in sorted(cur)[-400:]}, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    ds = sorted(cur); print(f'과거 예측 {len(ds)}일({ds[0]} ~ {ds[-1]}) · 다시 계산한 판 {add}개 · 기록 그대로 {keep}개 · {time.time() - t0:.0f}초', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
