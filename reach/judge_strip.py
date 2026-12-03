# 「확정 예측」 띠의 값 — docs/judge/embed.js 의 build() 를 파이썬으로 옮긴 것(2026-12-03 수리 U-1203-6).
# claude.ai 대시보드는 바깥 자료를 못 읽으므로, 올리는 순간의 값을 미리 계산해 넣는다. 계산 규칙은 embed.js 와 똑같아야 한다
# (embed.js 를 고치면 여기도 고친다). 판의 계산·기록 파일·채점 기준은 건드리지 않고 읽기만 한다.
import datetime as dt, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, 'docs', 'reach', 'data')
J = os.path.join(ROOT, 'docs', 'judge', 'data')
ORDER = ['eve', 'b2010', 'pre', 'b0810', 'b0850', 'post', 'b1000', 'b1300', 'b1450']
NAME = {'eve': '16:20판', 'b2010': '20:10판', 'pre': '06:50판', 'b0810': '08:10판', 'b0850': '08:50판', 'post': '09:10판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판'}


def _rd(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def pick_day(now=None):
    """embed.js draw() 와 같은 규칙: 오늘(한국)이 후보에 있고 16:20판이 이미 다음 날 것이 아니면 오늘, 아니면 가장 늦은 대상일."""
    now = now or (dt.datetime.utcnow() + dt.timedelta(hours=9)).strftime('%Y-%m-%d')
    e, p = _rd(os.path.join(R, 'eve.json')) or {}, _rd(os.path.join(R, 'pre.json')) or {}
    cand = sorted(x for x in (e.get('for_date'), p.get('for_date')) if x)
    if now in cand and not (e.get('for_date') and e['for_date'] > now): return now
    return cand[-1] if cand else None


def load(day):
    """그날 판 기록(log/<day>_<판>.json)과 예측 검증 요약(brief.json)."""
    logs = {}
    for b in ORDER:
        L = _rd(os.path.join(R, 'log', f'{day}_{b}.json'))
        if L and L.get('for_date') == day: logs[b] = L
    return logs, _rd(os.path.join(J, 'brief.json')) or {}


def _rep(L, key):
    x = ((L or {}).get('ladders') or {}).get(key)
    if not x: return None
    if x.get('p') and len(x['p']) >= 30: p = [x['p'][9], x['p'][19], x['p'][29]]
    elif x.get('p_rep'): p = [x['p_rep'].get('1.0'), x['p_rep'].get('2.0'), x['p_rep'].get('3.0')]
    else: return None
    q = x.get('q') or {}
    return {'p': p, 'q': [q.get('0.1'), q.get('0.5'), q.get('0.9')]}


def _mix(a, b, lam):
    return [None if (u is None or b[i] is None) else u + lam * (b[i] - u) for i, u in enumerate(a)]


def _pc(v): return '–' if v is None else f'{v:.1f}%'


def _trust(o):
    """[(글, 'ok'|'bad'|''), …] — embed.js trust() 와 같은 문장."""
    t = []
    if not o: return t
    if o.get('dir_acc') is not None:
        t.append((f"방향 적중 {_pc(o['dir_acc'])}", 'ok') if o.get('dir_ok') else ('방향 실력 없음 — 폭만 참고', 'bad'))
    u, d = o.get('vs_prev_up'), o.get('vs_prev_dn')
    if u and d and o.get('prev'):
        clear = u['imp'] >= 3 and u['p'] < 0.05 and d['imp'] >= 3 and d['p'] < 0.05
        t.append((f"{o['prev']}보다 뚜렷이 나음", 'ok') if clear else (f"{o['prev']}보다 나은지 뚜렷하지 않음", ''))
    if o.get('lam') is not None and o['lam'] < 0.999:
        lh = sorted(round(100 * v) for v in (o.get('lam_hat') or []))
        if lh: t.append(('고친 폭 가운데 맞은 몫 ' + str(lh[0]) + (f'~{lh[-1]}' if len(lh) > 1 and lh[-1] != lh[0] else '') + '%', ''))
        else: t.append(('고친 폭이 지나침', ''))
    return t


def rows(day, logs, brief):
    """표의 줄 목록. 줄마다: board, name, built, on(완충 반영), up[3], dn[3], lo, hi, aci(보정), trust, sub(완충 줄 또는 None)."""
    B = (brief or {}).get('boards') or {}; seen = {}; out = []
    for b in ORDER:
        L = logs.get(b)
        if not L: continue
        u, d = _rep(L, 'S_c_up'), _rep(L, 'S_c_dn')
        if not u or not d: continue
        seen[b] = {'u': u, 'd': d}
        o = B.get(b) or {}; pv = seen.get(o.get('prev_key')) if o.get('prev_key') else None
        damp = bool(pv) and o.get('lam') is not None and o['lam'] < 0.999; on = damp and o.get('status') == 'on'
        su = _mix(pv['u']['p'], u['p'], o['lam']) if damp else None; sd = _mix(pv['d']['p'], d['p'], o['lam']) if damp else None
        mu, md = (su, sd) if on else (u['p'], d['p'])
        am = ((brief or {}).get('aci') or {}).get('fo' if b == 'b0850' else b)
        aon = (brief or {}).get('aci_status') == 'on' and am and am.get('up') and None not in u['q']
        rq = [u['q'][1] - am['up']['k_lo'] * (u['q'][1] - u['q'][0]), u['q'][1], u['q'][1] + am['up']['k_hi'] * (u['q'][2] - u['q'][1])] if aon else u['q']
        sub = None
        if damp:
            sub = {'label': '그대로(완충 전)' if on else '완충 값(그림자 시험)', 'up': u['p'] if on else su, 'dn': d['p'] if on else sd,
                   'note': f"{o.get('prev') or ''} 값에서 고친 폭의 {round(100 * o['lam'])}%만 움직인 값"}
        out.append({'board': b, 'name': NAME[b], 'built': str(L.get('built') or '')[5:16], 'on': on, 'up': mu, 'dn': md,
                    'lo': rq[0], 'hi': rq[2], 'aci': bool(aon), 'trust': _trust(o), 'sub': sub})
    return out
