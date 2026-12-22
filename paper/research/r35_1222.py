"""R-35 등록 뒤 자료 셈(2026-12-22 연구소 — 12/21 판에 신호 시각 확인을 더함, backlog R-35 pre3) — 전날 외국인 순매수 세기 상위 5종목 → 다음 거래일 시가→종가.

셈법은 backlog R-35 pre2(계산 전에 적음)를 그대로 따른다. 저장소 코드는 쓰지 않고 자료만 읽는다.
  python3 r35_1221.py --sp <stockpat-data 가지 사본> --uni <12/11 stocks.json> --live <docs/paper/data/live.json> --out r35_1222.json
투자자 값은 그날 저녁 처음 적힌 판(d/ 파일의 첫 커밋)만 쓴다(git 으로 읽음). 12/11 은 얼린 바탕 s/.
"""
import argparse, csv, io, json, math, subprocess

FIRST_SIG = '20261211'   # 등록일 — 이날 저녁 값으로 12/14 부터 거래


def tick(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def net(o, c):
    bi, so = o + tick(o), c - tick(c)          # 호가 1칸씩 불리하게
    g = (so / bi - 1) * 100
    return g - 0.015 * 2 - 0.20 * so / bi, (c / o - 1) * 100


def rows_at(sp, path, rev):
    txt = subprocess.run(['git', '-C', sp, 'show', f'{rev}:{path}'], capture_output=True, text=True).stdout
    return list(csv.DictReader(io.StringIO(txt)))


def f(x):
    try: return float(x)
    except Exception: return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--sp'); ap.add_argument('--uni'); ap.add_argument('--live'); ap.add_argument('--out')
    a = ap.parse_args()
    uni = {x['code']: x['name'] for x in json.load(open(a.uni, encoding='utf-8'))}
    days = sorted(subprocess.run(['git', '-C', a.sp, 'ls-tree', '--name-only', 'HEAD', 'd/'], capture_output=True, text=True).stdout.split())
    days = [d[2:10] for d in days if d[2:10] >= FIRST_SIG]
    # 신호 값: 첫 판
    sig, made = {}, {}
    for d in days:
        if d == FIRST_SIG:
            rs = []
            for c in uni:
                for r in rows_at(a.sp, f's/{c}.csv', 'HEAD'):
                    if r.get('date') == d: r['code'] = c; rs.append(r)
        else:
            first = subprocess.run(['git', '-C', a.sp, 'log', '--reverse', '--format=%H', '--', f'd/{d}.csv'], capture_output=True, text=True).stdout.split()[0]
            rs = rows_at(a.sp, f'd/{d}.csv', first)
        sig[d] = {r['code']: r for r in rs if r['code'] in uni}
        if d != FIRST_SIG:
            made[d] = subprocess.run(['git', '-C', a.sp, 'log', '--reverse', '--format=%ci', '--', f'd/{d}.csv'], capture_output=True, text=True).stdout.splitlines()[0][:16]
    # 가격: 마지막 판
    px = {d: {r['code']: r for r in rows_at(a.sp, f'd/{d}.csv', 'HEAD') if r['code'] in uni} for d in days}
    live = json.load(open(a.live, encoding='utf-8'))
    ci = {k: i for i, k in enumerate(live['cols'])}
    k200 = {r[ci['date']].replace('-', ''): float(r[ci['net']]) for r in live['rows'] if r[ci['agent']] == 'base_long'}
    trades, per_day = [], []
    for i in range(len(days) - 1):
        d, n = days[i], days[i + 1]
        cand = []
        late = d in made and made[d] >= f'{n[:4]}-{n[4:6]}-{n[6:]} 09:00'
        if late:   # pre3: 신호 파일이 거래일 09:00 뒤에 처음 적힘 — 그 시각에 신호 없음
            per_day.append(dict(day=n, n=0, mean=None, k200=k200.get(n), n_cand=0, skip=f'신호 {d} 첫 판 {made[d]} — 거래 없음'))
            continue
        for c, r in sig[d].items():
            val, fr, fn = f(r.get('val')), f(r.get('n_frgn_reg')), f(r.get('n_frgn_nreg'))
            if not val or val < 1e9 or fr is None: continue
            cand.append(((fr + (fn or 0)) * 1e6 / val, c))
        cand.sort(reverse=True)
        top = cand[:5]
        day_tr = []
        for s, c in top:
            r = px[n].get(c)
            o, cl = (f(r.get('o')), f(r.get('c'))) if r else (None, None)
            if not o or not cl: continue
            nt, gr = net(o, cl)
            t = dict(sig_day=d, day=n, code=c, name=uni[c], strength=round(s * 100, 2), o=o, c=cl, gross=round(gr, 3), net=round(nt, 3))
            trades.append(t); day_tr.append(t)
        m = sum(t['net'] for t in day_tr) / len(day_tr) if day_tr else None
        per_day.append(dict(day=n, n=len(day_tr), mean=round(m, 3) if m is not None else None, k200=k200.get(n), n_cand=len(cand)))
    nets = [t['net'] for t in trades]
    N = len(nets); mu = sum(nets) / N if N else None
    sd = math.sqrt(sum((x - mu) ** 2 for x in nets) / (N - 1)) if N > 1 else None
    kd = [p['k200'] for p in per_day if p['k200'] is not None]
    out = dict(method='backlog R-35 pre2 그대로(계산 전에 적음).', n=N, mean=round(mu, 3) if mu is not None else None,
               sum=round(sum(nets), 2), t=round(mu / sd * math.sqrt(N), 2) if sd else None,
               hit=round(sum(x > 0 for x in nets) / N * 100, 1) if N else None,
               gross_mean=round(sum(t['gross'] for t in trades) / N, 3) if N else None,
               k200_days=len(kd), k200_mean=round(sum(kd) / len(kd), 3) if kd else None,
               verdict='30건 전 — 결론 없음' if N < 30 else None, per_day=per_day, trades=trades)
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k not in ('trades',)}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
