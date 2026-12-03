# -*- coding: utf-8 -*-
# 예측 검증단 — 다른 도구로 다시 재 보기(2026-12-03). audit.py 의 판정을 arch(Kevin Sheppard, 공개 라이브러리)로 따로 확인한다.
#   · SPA(Hansen 2005): 도전자를 여러 개 한꺼번에 시험하면 우연히 좋아 보이는 것이 나온다. 그 몫을 빼고도 '지금 꼴보다 나은 것이 하나라도 있는가'
#       p 가 작으면(0.05 미만) 나은 것이 있다는 뜻. 크면 '여러 개를 시험해서 생긴 우연'으로 봐야 한다
#   · MCS(Hansen·Lunde·Nason 2011): 앞 판·뒤 판 그대로·완충 값 가운데 '가장 좋은 것일 수 있는 묶음'(10% 기준). 묶음에서 빠지면 뚜렷이 나쁜 것
# 계산은 GitHub Actions(judge 워크플로)에서만. 실패해도 다른 계산에 영향 없음(continue-on-error). 키·로그인 없음.
#   python judge/xcheck.py --xc DIR
import argparse, json, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, 'docs', 'judge', 'data'); SEED = 20261122


def rn(v, n=3):
    try: v = float(v)
    except Exception: return None
    return round(v, n) if np.isfinite(v) else None


def pick(pv, name, pos):
    try: return rn(pv[name])
    except Exception:
        try: return rn(np.asarray(pv).ravel()[pos])
        except Exception: return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--xc', required=True); ap.add_argument('--out', default=OUT); a = ap.parse_args()
    import arch
    from arch.bootstrap import SPA, MCS
    Z = np.load(os.path.join(a.xc, 'xc.npz'), allow_pickle=False); M = json.load(open(os.path.join(a.xc, 'xc_meta.json'), encoding='utf-8')); idx = Z['idx'].astype(str)
    out = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), tool=f'arch {arch.__version__}', spa=[], mcs=[],
               note='SPA: 도전자 묶음을 한꺼번에 시험한 p(낮으면 지금 꼴보다 나은 것이 있음). MCS: 10% 기준으로 가장 좋은 것일 수 있는 묶음. 점수 = 날짜별 사다리 Brier.')
    fam = {}
    for m in M: fam.setdefault((m['name'], bool(m['full'])), []).append(m)
    for (name, full), ms in fam.items():
        try:
            ser = [pd.Series(Z[f"ch|{m['i']}|b1"] - Z[f"ch|{m['i']}|b0"], index=Z[f"ch|{m['i']}|ix"].astype(str), name=f"{m['board']} {m['target']}") for m in ms]
            df = pd.concat(ser, axis=1).dropna()
            if full: df = df[df.index >= '2021-06-24']                    # 보류 구간
            if len(df) < 60: continue
            spa = SPA(np.zeros(len(df)), df.to_numpy(float), block_size=20 if full else 5, reps=1000, seed=SEED); spa.compute(); pv = spa.pvalues
            mean = df.mean(); best = str(mean.idxmin())
            out['spa'].append(dict(family=name, seg='보류(2021-06~)' if full else '특징 있는 구간 전체', n=int(len(df)), k=int(df.shape[1]), models=list(map(str, df.columns)),
                                   p_lower=pick(pv, 'lower', 0), p_consistent=pick(pv, 'consistent', 1), p_upper=pick(pv, 'upper', 2), best=best, best_diff=rn(mean.min(), 6)))
        except Exception as e:
            out['spa'].append(dict(family=name, error=repr(e)[:200]))
    for key, prev, new in (('pre>b0810', 'pre', 'b0810'), ('eve>b2010', 'eve', 'b2010')):
        for side in ('up', 'dn'):
            try:
                cols = {'앞 판': Z[f'board|{prev}|{side}'], '뒤 판 그대로': Z[f'board|{new}|{side}'], '완충(전진)': Z[f'stab|{key}|{side}']}
                df = pd.DataFrame(cols, index=idx).dropna()
                if len(df) < 60: continue
                mcs = MCS(df, size=0.10, block_size=5, reps=1000, seed=SEED); mcs.compute(); pv = mcs.pvalues
                pv = pv.iloc[:, 0] if getattr(pv, 'ndim', 1) == 2 else pv
                out['mcs'].append(dict(key=key, side=side, n=int(len(df)), mean={c: rn(df[c].mean(), 5) for c in df.columns}, included=[str(x) for x in mcs.included], excluded=[str(x) for x in mcs.excluded],
                                       pvalues={str(k): rn(v) for k, v in pv.items()}))
            except Exception as e:
                out['mcs'].append(dict(key=key, side=side, error=repr(e)[:200]))
    os.makedirs(a.out, exist_ok=True); json.dump(out, open(os.path.join(a.out, 'xcheck.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('다시 재 보기 저장 ·', out['tool'], '· SPA', [(x.get('family'), x.get('p_consistent')) for x in out['spa']], '· MCS', [(x.get('key'), x.get('side'), x.get('included')) for x in out['mcs']], flush=True)


if __name__ == '__main__':
    main()
