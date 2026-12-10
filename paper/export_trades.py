# 모의투자 연구소 — 지금 쓰는 설정의 거래를 하나도 빼지 않고 CSV 로 내보내기(시험용 · 아무것도 저장하지 않음).
#   2026-12-10 사용자 요청: "100만원을 모의 투자 했다면 … 진행하고 각 거래마다 손익·손실 거래를 보고".
#   paper-try(export=yes)에서만 돈다. 한국투자·KRX 를 부르지 않는다(받아 둔 분봉 가지만 읽음) → 장중에도 돌려도 된다.
#   설정 = paper/state/champions.json(지금 쓰는 설정) · 앞·뒤 구간을 나눈 날 = docs/paper/data/paper.json 의 cut(마지막 본 계산과 같게).
#   본 계산(run.py)과 같은 함수(trades_of · ensemble_trades)를 그대로 부르므로 거래가 같아야 한다 — 끝에 웹판의 뒤 구간 건수·합계와 맞춰 본다.
#   python paper/export_trades.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --out /tmp/paper_trades.csv
import argparse, csv, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from paper.core import Data, jload, HERE
from paper import agents as A
from paper.run import trades_of, ensemble_trades, stats, hm

COLS = ['agent', 'name_agent', 'board', 'group', 'base', 'seg', 'cut', 'date', 'inst', 'name', 'side', 'dir', 't_in', 'px_in', 't_out', 'px_out',
        'why', 'gross', 'cost', 'net', 'prem', 'dte', 'synth', 'note']


def main():
    ap = argparse.ArgumentParser()
    for k in ('bars', 'pdata', 'flow', 'theme', 'deriv'): ap.add_argument('--' + k, default=None)
    ap.add_argument('--out', default='/tmp/paper_trades.csv'); a_ = ap.parse_args()
    t0 = time.time()
    X = Data(a_.bars, a_.pdata, a_.flow, a_.theme, a_.deriv); dates = X.dates
    print('분봉', dates[0], '~', dates[-1], len(dates), '일', flush=True)
    cs = jload(os.path.join(HERE, 'state', 'champions.json'), {}) or {}
    champs = {a['id']: dict((cs.get(a['id']) or {}).get('params') or a['default']) for a in A.AGENTS + [A.ENSEMBLE]}
    web = {x['id']: x for x in (jload(os.path.join(ROOT, 'docs', 'paper', 'data', 'paper.json'), {}) or {}).get('agents', [])}
    ctr = {a['id']: trades_of(X, a, champs[a['id']], dates) for a in A.AGENTS}
    ctr['ensemble'] = ensemble_trades(X, champs['ensemble'], champs, ctr, dates)
    n, chk = 0, []
    with open(a_.out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader()
        for aid, tr in ctr.items():
            a = A.BY_ID.get(aid) or A.ENSEMBLE
            cut = (web.get(aid) or {}).get('cut') or '9999'
            for t in sorted(tr, key=lambda t: (t['date'], t['t_in'])):
                w.writerow(dict(agent=aid, name_agent=a['name'], board=a['board'], group='opt' if a.get('opt') else 'main', base=int(bool(a.get('base'))),
                                seg='뒤' if t['date'] >= cut else '앞', cut=cut, date=t['date'], inst=t.get('inst'), name=t.get('name'), side=t.get('side'), dir=t.get('dir'),
                                t_in=hm(t['t_in']), px_in=t.get('px_in'), t_out=hm(t['t_out']), px_out=t.get('px_out'), why=t.get('why'), gross=t.get('gross'),
                                cost=t.get('cost'), net=t.get('net'), prem=t.get('prem'), dte=t.get('dte'), synth=int(bool(t.get('synth'))), note=t.get('note')))
                n += 1
            s = stats([t for t in tr if t['date'] >= cut]); ws = ((web.get(aid) or {}).get('champ') or {}).get('test') or {}
            chk.append((aid, s.get('n', 0), s.get('sum'), ws.get('n', 0), ws.get('sum')))
    bad = [c for c in chk if c[1] != c[3] or (c[2] is not None and c[4] is not None and abs(c[2] - c[4]) > 0.02)]
    for c in chk: print(f"{c[0]:12s} 뒤 구간 {c[1]:4d}건 합계 {c[2]} | 웹판 {c[3]}건 {c[4]}" + ('  ← 다름' if c in bad else ''), flush=True)
    print('줄', n, '· 웹판과 다른 에이전트', len(bad), '·', round(time.time() - t0), '초', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
