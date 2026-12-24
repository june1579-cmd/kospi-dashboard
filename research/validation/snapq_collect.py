# -*- coding: utf-8 -*-
"""선정 기준 검증용 '기준일 그날' 단면 수집 — 시가총액·상장주식수(CAP), PBR·배당(FUND), 외국인 지분율(FR)

그동안의 검증(qv.py)은 급락 고점일에 받아 둔 단면(2018-01-29, 2019-04-16 …)을 써서, 기준일보다 최대 14개월 앞선 PBR·배당·외국인 보유율로
점수를 매겼다. 매일 점수는 그날 값으로 계산하므로(2026-12-24 고침) 검증도 기준일 그날 값으로 맞춘다.
기준일  2018년 1분기 ~ 2026년 3분기 매 분기 마지막 주(주간 자료의 주말일) + 6/22 급락 직전 주 2026-06-19 (9/23 급락은 그날이 3분기 마지막 주말일)
결과    raw/snapq/<종류>_<시장>_<날짜>.csv.gz (이미 있으면 건너뜀). KRX 는 pykrx 로그인으로만(crit-eval.yml 에서 줄을 선 뒤), 비밀값은 출력하지 않음.
"""
import os, sys, time
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(ROOT, 'raw'); OUT = os.path.join(RAW, 'snapq')
SECRETS = [v for k, v in os.environ.items() if k in ('KRX_API_KEY', 'KRX_ID', 'KRX_PW') and v]
BUDGET = float(os.environ.get('SNAPQ_MIN', '20')) * 60; T0 = time.time()


def log(*a):
    s = ' '.join(str(x) for x in a)
    for v in SECRETS:
        if len(v) >= 4: s = s.replace(v, '***')
    print(s, flush=True)


def dates():
    ws = sorted({f[2:-7].split('_')[1] for f in os.listdir(os.path.join(RAW, 'weekly'))})
    out = []
    for q in pd.date_range('2018-03-31', '2026-09-30', freq='QE'):
        out.append(max(w for w in ws if w <= q.strftime('%Y%m%d')))
    return sorted(set(out) | {max(w for w in ws if w <= '20260619')})


def todo():
    os.makedirs(OUT, exist_ok=True)
    return [(k, m, t) for t in dates() for k in ('CAP', 'FUND', 'FR') for m in ('KOSPI', 'KOSDAQ') if not os.path.exists(os.path.join(OUT, f'{k}_{m}_{t}.csv.gz'))]


def main():
    T = todo(); log('기준일', len(dates()), dates()[0], '~', dates()[-1], '· 받을 단면', len(T))
    if '--need' in sys.argv:
        env = os.environ.get('GITHUB_ENV')
        if env: open(env, 'a').write(f'SNAPQ_NEED={1 if T else 0}\n')
        return
    if not T: return
    from pykrx import stock
    fn = {'CAP': lambda t, m: stock.get_market_cap_by_ticker(t, market=m), 'FUND': lambda t, m: stock.get_market_fundamental_by_ticker(t, market=m),
          'FR': lambda t, m: stock.get_exhaustion_rates_of_foreign_investment_by_ticker(t, m)}
    ok = bad = 0
    for k, m, t in T:
        if time.time() - T0 > BUDGET: log('시간 한도 — 다음 실행에서 이어 받음'); break
        for n in range(3):
            try:
                d = fn[k](t, m); time.sleep(0.8)
                if d is None or len(d) < 300: raise ValueError(f'행 {0 if d is None else len(d)}')
                d.to_csv(os.path.join(OUT, f'{k}_{m}_{t}.csv.gz'), encoding='utf-8', compression='gzip'); ok += 1; break
            except Exception as e:
                log(f'  실패 {k} {m} {t} ({n + 1}/3): {e!r}'[:200]); time.sleep(4 * (n + 1))
        else: bad += 1
        if ok and ok % 40 == 0: log(f'  {ok}개 받음 ({t})', f'{(time.time() - T0) / 60:.1f}분')
    log('끝: 받음', ok, '실패', bad, f'{(time.time() - T0) / 60:.1f}분')


if __name__ == '__main__':
    main()
