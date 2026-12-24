# -*- coding: utf-8 -*-
"""지금 쓰는 점수식(ref/qv_formula.json 의 keys)을 '그대로 둔 채' 평점만 다시 잰다 — 대상 규칙·자료 처리를 고친 뒤 확인용.

qv.py 와 같은 기준일(2018Q1~2025Q3)·결과(다음 52주)·평점 규칙. 탐색(식 고르기)은 하지 않는다.
  python qv_recheck.py            # 평점만 출력하고 qv_out/recheck.json 에 저장
  python qv_recheck.py --write    # ref/qv_formula.json 의 check·check_old·design·design_old 를 다시 잰 값으로 바꿈(keys·adopt 는 그대로)
"""
import os, sys, json, time
import numpy as np, pandas as pd
import qv as Q

T0 = time.time()


def main():
    fp = os.path.join(Q.ROOT, 'ref', 'qv_formula.json')
    QF = json.load(open(fp))
    W = Q.load_weekly(); R = W[0]; IX = Q.load_index(R.index)
    S = {k: Q.snaps(k) for k in ('CAP', 'FUND', 'FR', 'SHORT', 'SECT')}
    DART, _ = Q.load_dart()
    anchors = []
    for q in pd.date_range('2018-03-31', '2025-09-30', freq='QE'):
        i = int(R.index.searchsorted(q, side='right')) - 1
        if i + Q.H < len(R.index) and i >= 103: anchors.append(i)
    RES = {k: {'new': [], 'old': []} for k in ('st', 'sc', 'd1')}; cnt = []
    for i in anchors:
        t = R.index[i]
        F = Q.features(i, W, IX, S['CAP'], S['FUND'], S['FR'], S['SHORT'], S['SECT'], DART)
        O, kret = Q.outcomes(i, R, IX)
        U = Q.universes(F)
        cnt.append({'anchor': str(t.date()), **{k: int(v.sum()) for k, v in U.items()}})
        for k in ('st', 'sc', 'd1'):
            Uk = F[U[k].reindex(F.index).fillna(False)]
            if len(Uk) < 30: continue
            keys = QF[k]['keys']
            s_new = np.mean([Q.pct(Uk[c].where(Uk[c] > 0, 99) if c == 'pbr' else Uk[c], Q.CN[c][0]).values for c in keys], axis=0)
            for lab, s in (('new', s_new), ('old', Q.current_score(k, Uk))):
                s = pd.Series(s, index=Uk.index); o = O.reindex(Uk.index)
                q5 = s >= s.quantile(0.8); q1 = s <= s.quantile(0.2)
                RES[k][lab].append({'anchor': str(t.date()), 'kret': kret, 'ic_safe': Q.rc(s, o.fwd_mdd), 'ic_ret': Q.rc(s, o.fwd_ex), 'ic_ind': Q.rc(s, -o.fwd_beta),
                                    'q5_ex': o.fwd_ex[q5].mean(), 'q1_ex': o.fwd_ex[q1].mean(), 'q5_mdd': o.fwd_mdd[q5].mean(), 'q1_mdd': o.fwd_mdd[q1].mean(),
                                    'q5_beta': o.fwd_beta[q5].mean(), 'q1_beta': o.fwd_beta[q1].mean(), 'n': len(Uk)})
    out = {'rule': 'qv.py 와 같은 평점 규칙 — 식(keys)은 그대로 두고 다시 잰 값', 'counts': cnt, 'lists': {}}
    for k in RES:
        d = {}
        for lab, per in RES[k].items():
            d[lab] = {'check': Q.rate([p for p in per if p['anchor'] >= '2022']), 'design': Q.rate([p for p in per if p['anchor'] < '2022']), 'all': Q.rate(per)}
        out['lists'][k] = d
        was = QF[k]
        Q.log(k, was['keys'], '| 새 식 확인 평점', was['check']['total'], '→', d['new']['check']['total'], '· 이전 식', was['check_old']['total'], '→', d['old']['check']['total'],
              '· 설계', was['design']['total'], '→', d['new']['design']['total'])
    json.dump(out, open(os.path.join(Q.OUT, 'recheck.json'), 'w'), ensure_ascii=False, indent=1, default=float)
    if '--write' in sys.argv:
        for k in ('st', 'sc', 'd1'):
            d = out['lists'][k]
            QF[k]['check'], QF[k]['check_old'] = d['new']['check'], d['old']['check']
            QF[k]['design'], QF[k]['design_old'] = d['new']['design'], d['old']['design']
        QF['rechecked'] = '2026-12-24 대상 규칙(이름 제외 규칙·우선주 판정)과 우선주 재무 처리를 고친 뒤 같은 식으로 다시 잰 값(qv_recheck.py)'
        json.dump(QF, open(fp, 'w'), ensure_ascii=False, indent=1)
        Q.log('ref/qv_formula.json 평점 갱신')
    Q.log('끝', f'{time.time() - T0:.0f}초')


if __name__ == '__main__':
    main()
