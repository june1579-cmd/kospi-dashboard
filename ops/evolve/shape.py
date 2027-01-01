# -*- coding: utf-8 -*-
"""ops/evolve/shape.py — 자료가 '늘 그렇던 모양'에서 벗어났는지 본다(2026-12-28 사용자 승인 U-1228-3 · U-1228-4).

왜: 사건마다 손으로 만든 규칙 13개는 살아 있는 자료 280여 가지 가운데 103가지만 봤고, 일부러 심은 고장 594개 가운데 28% 만 잡았다(2026-12-28 시험 — 이 파일을 더한 뒤 같은 594개에서 84%).
무엇: ① 배우기 — 지난 4주 판을 한 시간 간격으로 읽어 자료마다 늘 그랬던 것(늘 차 있던 칸 · 며칠 안에 갱신되던 것 · 줄지 않던 줄 수 …)을 profile.json 에 적는다
      ② 보기 — 지금 판이 거기서 벗어난 것을 적는다. 한 번도 어긴 적이 없는 것만 보므로, 원래 들쭉날쭉한 자료는 보지 않는다
      ③ 심기 — 매주 아무 자료에나 여러 방식으로 고장을 심어 몇 % 를 잡는지 잰다. 놓친 것이 다음에 고칠 곳이다
      ④ 맞추기 — 기준 숫자(P)를 한 번에 하나씩 조이거나 풀어 보고, 배우지 않은 마지막 주에서 헛걸림이 늘지 않으면서 더 많이 잡을 때만 바꾼다
안 하는 것: 자료·화면·계산·신호를 고치지 않는다. 고장은 메모리 안에서만 심고 저장소에는 쓰지 않는다. 비밀값·KRX·한국투자·알림 없음.
2027-01-01(사용자 승인 U-1231-2): 켠 뒤 사흘에 난 거짓 8건 가운데 6건의 까닭을 걸러냄 — 모든 줄의 날짜가 같은 표는 맨 끝 줄을 견주지 않고, 0·1 표시 칸은 '같은 값'을 재지 않음(사본이 함께 쉬는 것은 evolve.py k_shape).
쓰는 곳: ops/evolve/evolve.py(규칙 꼴 'shape', 명령 plant). 기준 숫자의 뜻은 ops/evolve/README.md '늘 그렇던 모양'.
"""
import csv, datetime as dt, io, json, re

csv.field_size_limit(10 ** 9)
KST = dt.timezone(dt.timedelta(hours=9))
EMPTY = {'', 'nan', 'NaN', 'None', 'null', '-', '—'}
FLAG = {'0', '1', '0.0', '1.0'}         # '있으면 1' 인 표시 칸의 값
DATE = re.compile(r'(20\d\d)-?(0[1-9]|1[0-2])-?(0[1-9]|[12]\d|3[01])(?!\d)')
NUM = re.compile(r'^[-+]?\d[\d,]*(\.\d+)?([eE][-+]?\d+)?%?$')
ZERO_OK = re.compile(r'err|fail|warn|miss|bad|late|lag|gap|skip|dup|retry|stale|오류|실패|주의|늦|빠짐', re.I)      # 0 이 되면 좋은 수

# 기준 숫자 — 매주 plant 가 시험을 거쳐 한 번에 하나씩 바꾼다(바뀐 값은 profile.json 의 P)
P0 = {'lag': 1,        # 멈춤: 늘 보던 가장 긴 뒤처짐보다 거래일로 이만큼 더 넘게 뒤처지면
      'cut': 0.90,     # 줄 빠짐: 앞서 배운 줄 수의 이 비율보다 적으면(줄어든 적 없는 자료만)
      'seen': 15,      # 맨 끝 줄 빈칸: 서로 다른 판을 이만큼 본 자료만
      'run': 2.0,      # 같은 값 되풀이: 가장 길게 이어졌던 것의 이 배수를 넘으면
      'jump': 5.0,     # 자릿수: 맨 끝 값이 앞 40줄 가운데 값의 몇 배였나 — 가장 컸던 배수의 이 배를 넘으면
      'small': 0.5,    # 작아짐: 가장 작았던 크기의 이 비율보다 작으면
      'lead': 7}       # 앞선 날짜: 늘 보던 것보다 이만큼(일) 넘게 앞서면
STEPS = {'lag': (0, 1, 2), 'cut': (0.98, 0.95, 0.90, 0.80), 'seen': (8, 15, 30), 'run': (1.25, 1.5, 2.0, 3.0), 'jump': (2.0, 3.0, 5.0, 10.0, 20.0), 'small': (0.8, 0.65, 0.5, 0.35), 'lead': (3, 7, 14)}
MIN_VER, MIN_DAY = 5, 5                 # 이만큼 보지 못한 자료는 '깨짐'만 본다


def pat(path):
    """날짜·번호가 든 이름을 한 가지로 묶음: reach/log/2026-12-28_b0650.json → reach/log/#-#-#_b#.json"""
    return re.sub(r'\d+', '#', path)

def day(x):
    m = DATE.match(str(x or '').strip())
    try: return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError: return None

def _no(c): raise ValueError('숫자가 아닌 값 ' + c)


# ── 파일 하나의 모양 ───────────────────────────────────────────
def feat(path, text):
    """글 → 모양(작은 dict). t = c(표)·j(JSON)"""
    if text is None: return None
    return _fj(text) if path.endswith('.json') else _fc(text)

def _fj(text):
    f = {'t': 'j', 'size': len(text)}
    try: d = json.loads(text, parse_constant=_no); f['ok'] = 1
    except ValueError: f['ok'] = 0; return f
    if isinstance(d, list): f['len'] = {'(맨 위)': len(d)}; return f
    if not isinstance(d, dict): return f
    if len(d) <= 80: f['keys'] = sorted(map(str, d))
    else: f['len'] = {'(맨 위)': len(d)}
    L, D, N = f.setdefault('len', {}), {}, {}
    def leaf(k, v):
        if isinstance(v, bool) or v is None: return
        if isinstance(v, (int, float)): N[k] = v
        elif isinstance(v, str) and day(v): D[k] = day(v).toordinal()
        elif isinstance(v, (list, dict)): L[k] = len(v)
    for k, v in list(d.items())[:80]:
        leaf(str(k), v)
        if isinstance(v, dict) and len(v) <= 40:
            for k2, v2 in v.items(): leaf(f'{k}.{k2}', v2)
    f['d'], f['num'] = D, N
    return f

def _fc(text):
    rows = [r for r in csv.reader(io.StringIO(text.lstrip('\ufeff'))) if r]; f = {'t': 'c', 'size': len(text)}
    h, b = (rows[0], rows[1:]) if rows else ([], []); f['cols'], f['n'] = h, len(b)
    if len(b) < 8: return f
    dc = next((i for i in range(min(len(h), 8)) if _share([r[i] for r in b[-20:] if len(r) > i]) >= 0.9), None); asc = True
    if dc is not None:
        ds = [x for x in (day(r[dc]) for r in b if len(r) > dc) if x]
        if ds: f['last'], asc = max(ds).toordinal(), ds[-1] >= ds[0]
    W = b[-260:] if asc else b[:260][::-1]; R = W[-5:]                      # 가장 새 줄이 끝에 오게
    one = dc is not None and len({r[dc].strip() for r in W if len(r) > dc} - EMPTY) == 1      # 날짜가 모두 같은 표(순위·명단)는 줄 순서가 시간이 아니라 맨 끝 줄을 앞줄과 견주지 않음. 시각까지 적힌 장중 기록은 글이 저마다 달라 그대로 봄
    f['b5'] = [h[i] for i in range(len(h)) if sum(1 for r in R if len(r) <= i or r[i].strip() in EMPTY) >= 3]      # 끝 다섯 줄 가운데 셋 넘게 빈 칸
    f['b1'] = [] if one else [h[i] for i in range(len(h)) if len(R[-1]) <= i or R[-1][i].strip() in EMPTY]         # 맨 끝 줄이 빈 칸
    f['any'] = [h[i] for i in range(len(h)) if any(len(r) <= i or r[i].strip() in EMPTY for r in R)]
    f['run'], f['mag'] = {}, {}
    for i, c in enumerate(h):
        if one or i == dc: continue
        v = [r[i].strip() for r in W if len(r) > i and r[i].strip() not in EMPTY]
        if len(v) < 30 or sum(1 for x in v[-20:] if NUM.match(x)) < 18: continue
        k = 1
        while k < len(v) and v[-1 - k] == v[-1]: k += 1
        m = c0 = 1
        for a, z in zip(v[:-k], v[1:len(v) - k]): c0 = c0 + 1 if a == z else 1; m = max(m, c0)
        if not set(v) <= FLAG: f['run'][c] = [k, m]                         # 표시 칸은 0 이 이어지는 것이 정상
        try: x = [abs(float(y.replace(',', '').rstrip('%'))) for y in v]
        except ValueError: continue
        q = sorted(x[-41:-1]); md = q[len(q) // 2]
        if md > 0: f['mag'][c] = round(x[-1] / md, 3)                       # 맨 끝 값 ÷ 바로 앞 40줄의 가운데 값
    f['dup'] = sum(1 for r in R if W.count(r) > 1)
    return f

def _share(s): return sum(1 for x in s if day(x)) / len(s) if len(s) >= 8 else 0


# ── 거래일 ────────────────────────────────────────────────────
class Cal:
    """휴장일 표(pkg/holidays_kr.json)로 '끝난 거래일'을 센다 — 주말·휴장은 뒤처짐으로 세지 않는다"""
    def __init__(s, text):
        try: h = json.loads(text or '{}').get('holidays') or []
        except ValueError: h = []
        s.off = {str(x.get('date') if isinstance(x, dict) else x)[:10] for x in h}; s.memo = {}
    def open(s, o):
        """장이 서는 날인가(o = 날짜 번호)"""
        d = dt.date.fromordinal(o); return d.weekday() < 5 and str(d) not in s.off
    def lag(s, last, now):
        e = now.date() - dt.timedelta(days=now.hour < 21); k = (last, e)      # 오늘은 밤 9시가 지나야 끝난 날
        if k not in s.memo:
            d = dt.date.fromordinal(last) + dt.timedelta(days=1); n = 0
            if (e - d).days > 500: n = 400
            else:
                while d <= e: n += s.open(d.toordinal()); d += dt.timedelta(days=1)
            s.memo[k] = n
        return s.memo[k]


# ── 배우기 ────────────────────────────────────────────────────
def add(st, f, now, cal, new):
    """모양 하나를 배운 것(st)에 더함. new = 앞 판과 내용이 다름(같은 내용이면 '얼마나 뒤처졌나'만 다시 봄)"""
    o = now.date().toordinal(); st['t'] = f['t']; st.setdefault('_d', set()).add(o)
    if 'last' in f: l = cal.lag(f['last'], now); st['lag'] = max(st.get('lag', 0), l); st['lead'] = max(st.get('lead', -9999), f['last'] - o); st['_l'] = st.get('_l', 0) + 1
    for k, v in (f.get('d') or {}).items():
        x = st.setdefault('dl', {}).setdefault(k, [0, -9999, 0, v, 0]); x[0] = max(x[0], cal.lag(v, now)); x[1] = max(x[1], v - o); x[2] += 1; x[4] += v != x[3]; x[3] = v
    st['_n'] = st.get('_n', 0) + 1
    if not new: return
    st['v'] = st.get('v', 0) + 1; st['smin'] = min(st.get('smin', 1 << 60), f['size']); keep = lambda k, cur: st.__setitem__(k, set(cur) if k not in st else st[k] & set(cur))
    if f['t'] == 'j':
        st['ok'] = 1 if f['ok'] and st.get('ok', 1) else 0
        if not f['ok']: return
        if 'keys' in f: keep('keys', f['keys'])
        for n in ('len', 'num'):
            m, cur = st.setdefault(n, {}), f.get(n) or {}
            if st['v'] == 1: m.update({k: [v, v] for k, v in cur.items()})
            for k in list(m):
                if k not in cur: del m[k]                                          # 한 번이라도 없던 칸은 보지 않음
                else: m[k] = [min(m[k][0], cur[k]), max(m[k][1], cur[k])]
        return
    keep('cols', f['cols'])
    if st.get('n'): st['rmin'] = min(st.get('rmin', 9), f['n'] / st['n'])
    st['n'] = f['n']; st['nmin'] = min(st.get('nmin', 1 << 60), f['n'])
    if 'b5' not in f: return
    keep('full', [c for c in f['cols'] if c not in f['b5']]); keep('end', [c for c in f['cols'] if c not in f['b1']])
    for c, (a, m) in f['run'].items(): x = st.setdefault('run', {}); x[c] = max(x.get(c, 0), a, m)
    for c, r in f['mag'].items(): x = st.setdefault('mag', {}); x[c] = max(x.get(c, 0), r)
    st['dup'] = max(st.get('dup', 0), f['dup'])

def pack(st):
    """배운 것 → profile.json 에 적을 꼴(집합은 줄 세운 목록, 판정에 안 쓰는 칸은 뺌)"""
    o = {'t': st['t'], 'v': st.get('v', 0), 'd': len(st['_d']), 'size': st.get('smin')}
    if st['t'] == 'j':
        o['ok'] = st.get('ok', 0); o['keys'] = sorted(st.get('keys', ())); o['len'] = {k: v for k, v in st.get('len', {}).items() if v[0] >= 5 and v[1] <= 3 * v[0]}      # 길이가 늘 비슷한 목록만
        o['num'] = sorted(k for k, v in st.get('num', {}).items() if v[0] >= 3 and not ZERO_OK.search(k))                                                                                      # 늘 3 이상이던 수
        o['dl'] = {k: v[:2] for k, v in st.get('dl', {}).items() if v[0] <= 3 and v[2] >= 0.95 * st['_n'] and v[4] >= 3}                                             # 늘 사흘 안에 갱신되던 날짜(글에 박아 둔 날짜는 뺌)
    else:
        o.update(cols=sorted(st.get('cols', ())), n=st.get('n'), full=sorted(st.get('full', ())), end=sorted(st.get('end', ())), run=st.get('run', {}), mag=st.get('mag', {}), dup=st.get('dup', 0), nmin=st.get('nmin'), rmin=round(st.get('rmin', 9), 3))
        if st.get('_l', 0) >= 0.95 * st['_n']: o['lag'], o['lead'] = st['lag'], st['lead']
    return o


# ── 보기 ──────────────────────────────────────────────────────
def check(p, f, now, cal, P, fresh=True):
    """배운 것(p)에서 벗어난 것 [(무엇, 자세히)]. fresh=False 면 줄 수는 보지 않음(배운 때보다 앞선 판)"""
    o = []
    if f['t'] == 'j':
        if not f['ok']: return [('깨짐', '읽을 수 없는 JSON(숫자가 아닌 값이나 끊긴 글)')] if p.get('ok') else []
        if p['v'] < MIN_VER or p['d'] < MIN_DAY: return o
        if f['size'] < P['small'] * p['size']: o.append(('작아짐', f"크기 {f['size']:,}자 — 가장 작았던 {p['size']:,}자의 {f['size'] / p['size'] * 100:.0f}%"))
        gone = [k for k in p['keys'] if 'keys' in f and k not in f['keys']]
        if gone: o.append(('칸 사라짐', '늘 있던 칸 ' + _few(gone)))
        z = [k for k in p['len'] if not (f.get('len') or {}).get(k) and k.split('.')[0] not in gone]
        if z: o.append(('빈 목록', '늘 차 있던 목록 ' + _few(z)))
        z = [k for k in p['num'] if (f.get('num') or {}).get(k) == 0]
        if z: o.append(('0 이 됨', '늘 3 이상이던 수 ' + _few(z)))
        for k, (l, ld) in p['dl'].items():
            if k not in (f.get('d') or {}): continue
            x, a = cal.lag(f['d'][k], now), f['d'][k] - now.date().toordinal()
            if x > l + P['lag']: o.append(('멈춤', f"{k} = {dt.date.fromordinal(f['d'][k])} — 거래일 {x}일 뒤처짐(늘 {l}일 안)")); break
            if a > max(ld, 0) + P['lead']: o.append(('앞선 날짜', f"{k} = {dt.date.fromordinal(f['d'][k])}")); break
        return o
    if p['v'] < MIN_VER or p['d'] < MIN_DAY: return o
    if p.get('nmin', 0) >= 5 and f['n'] == 0: return [('비었음', f"줄 0개 — 가장 적었을 때 {p['nmin']}줄")]
    gone = [c for c in p['cols'] if c not in f['cols']]
    if gone: o.append(('칸 사라짐', '늘 있던 칸 ' + _few(gone)))
    if fresh and p.get('n') and p['n'] >= 20 and ((p['rmin'] >= 0.98 and f['n'] < P['cut'] * p['n'] - 5) or (p['rmin'] >= 0.8 and f['n'] < 0.5 * p['n'])):
        o.append(('줄 빠짐', f"{f['n']:,}줄 — 앞서 {p['n']:,}줄이었고 줄어든 적 없음"))
    if 'b5' in f:
        z = [c for c in p['full'] if c in f['b5']]
        if not z and p['v'] >= P['seen']: z = [c for c in p['end'] if c in f['b1']]
        if z: o.append(('빈칸', '늘 차 있던 칸이 빔: ' + _few(z)))
        z = [c for c, (a, m) in f['run'].items() if c in p['run'] and a > max(8, P['run'] * max(p['run'][c], m))]
        if z: o.append(('같은 값', f"{_few(z)} 이 {max(f['run'][c][0] for c in z)}줄째 똑같음(가장 길었을 때 {max(max(p['run'][c], f['run'][c][1]) for c in z)}줄)"))
        z = [c for c, r in f['mag'].items() if c in p['mag'] and r > P['jump'] * max(p['mag'][c], 1)]
        if 0 < len(z) <= 3: o.append(('자릿수', f"{_few(z)} 의 맨 끝 값이 앞 40줄 가운데 값의 {max(f['mag'][c] for c in z):,.0f}배(가장 컸을 때 {max(p['mag'][c] for c in z):,.1f}배)"))
        if f['dup'] > p['dup'] + 1: o.append(('겹친 줄', f"끝 다섯 줄 가운데 {f['dup']}줄이 앞줄과 똑같음"))
    if 'last' in f and 'lag' in p:
        x, a = cal.lag(f['last'], now), f['last'] - now.date().toordinal()
        if p['lag'] <= 3 and x > p['lag'] + P['lag']: o.append(('멈춤', f"마지막 {dt.date.fromordinal(f['last'])} — 거래일 {x}일 뒤처짐(늘 {p['lag']}일 안)"))
        if a > max(p['lead'], 0) + P['lead']: o.append(('앞선 날짜', f"마지막 {dt.date.fromordinal(f['last'])}"))
    return o                                                              # 자릿수: 넷 넘는 칸이 함께 뛰면 단위가 아니라 다른 대상의 줄이 온 것이라 보지 않음

def _few(xs, n=3): return ', '.join(map(str, xs[:n])) + (f' 외 {len(xs) - n}칸' if len(xs) > n else '')


# ── 고장 심기 ──────────────────────────────────────────────────
STYLES = {'c': ('빈칸', '끝줄 빈칸', '멈춤', '반쪽', '칸 사라짐', '같은 값', '자릿수', '빈 파일', '앞선 날짜', '겹친 줄'), 'j': ('NaN', '끊김', '빈 목록', '옛 시각', '칸 사라짐', '0 이 됨')}

def plant(path, text, style, rnd):
    """글에 고장 하나를 심은 새 글. 이 자료에 심을 수 없으면 None. rnd = random.Random"""
    try: new = _pj(text, style, rnd) if path.endswith('.json') else _pc(text, style, rnd)
    except (ValueError, IndexError, KeyError): return None
    return new if new and new != text else None

def _pj(text, style, rnd):
    if style == 'NaN':
        m = list(re.finditer(r'":\s*-?\d+(\.\d+)?(?=\s*[,}])', text)); 
        if not m: return None
        x = rnd.choice(m[:400]); return text[:x.start()] + '": NaN' + text[x.end():]
    if style == '끊김': return text[:int(len(text) * rnd.uniform(0.3, 0.95))]
    d = json.loads(text)
    if not isinstance(d, dict): return None
    if style == '빈 목록':
        c = [k for k, v in d.items() if isinstance(v, (list, dict)) and len(v) >= 5]
        if not c: return None
        k = rnd.choice(c); d[k] = type(d[k])()
    elif style == '칸 사라짐':
        if not 2 <= len(d) <= 80: return None
        d.pop(rnd.choice(sorted(d)))
    elif style == '0 이 됨':
        c = [(d, k) for k, v in d.items() if type(v) in (int, float) and v >= 3 and not ZERO_OK.search(str(k))] + [(v, k2) for k, v in d.items() if isinstance(v, dict) and len(v) <= 40 for k2, v2 in v.items() if type(v2) in (int, float) and v2 >= 3 and not ZERO_OK.search(f'{k}.{k2}')]
        if not c: return None
        o, k = rnd.choice(c); o[k] = 0
    elif style == '옛 시각':                                                  # 판이 멈춘 꼴 — 모든 날짜가 열흘 앞
        n = [0]
        def back(m):
            n[0] += 1; x = dt.date(int(m[1]), int(m[2]), int(m[3])) - dt.timedelta(days=10); return str(x)
        t = re.sub(r'(20\d\d)-(\d\d)-(\d\d)', lambda m: back(m) if day(m[0]) else m[0], text); return t if n[0] else None
    return json.dumps(d, ensure_ascii=False)

def _pc(text, style, rnd):
    rows = list(csv.reader(io.StringIO(text.lstrip('\ufeff')))); h, b = rows[0], [r for r in rows[1:] if r]
    if len(b) < 12: return None
    if style == '빈 파일': return text[:text.index('\n') + 1]
    dc = next((i for i in range(min(len(h), 8)) if _share([r[i] for r in b[-20:] if len(r) > i]) >= 0.9), None)
    ds = [day(r[dc]) if dc is not None and len(r) > dc else None for r in b]; asc = not (ds[0] and ds[-1]) or ds[-1] >= ds[0]
    tail = lambda k: range(len(b) - k, len(b)) if asc else range(k)          # 가장 새 k 줄
    nc = [i for i in range(len(h)) if i != dc and all(len(b[j]) > i and NUM.match(b[j][i].strip()) for j in tail(3))]
    if style in ('빈칸', '끝줄 빈칸', '칸 사라짐', '같은 값', '자릿수'):
        if not nc: return None
        i = rnd.choice(nc)
        if style == '칸 사라짐': h = h[:i] + h[i + 1:]; b = [r[:i] + r[i + 1:] for r in b]
        elif style == '같은 값':
            v = b[tail(12)[0] if asc else 11][i]
            for j in tail(12): b[j] = b[j][:i] + [v] + b[j][i + 1:]
        elif style == '자릿수':
            j = tail(1)[0]; v = float(b[j][i].replace(',', '').rstrip('%'))
            if not v: return None
            b[j] = b[j][:i] + [f'{v * 100:g}'] + b[j][i + 1:]
        else:
            for j in tail(5 if style == '빈칸' else 1): b[j] = b[j][:i] + [''] + b[j][i + 1:]
    elif style == '반쪽': b = b[len(b) // 3:] if asc else b[:-(len(b) // 3)]
    elif style == '겹친 줄': x = [b[j] for j in tail(3)]; b = b + x if asc else x + b
    elif style in ('멈춤', '앞선 날짜'):
        u = sorted({x for x in ds if x})
        if dc is None or len(u) < 8: return None
        if style == '멈춤': b = [r for r, x in zip(b, ds) if not x or x < u[-4]]                                     # 마지막 네 날 치가 없는 꼴
        else:
            j = tail(1)[0]; m = DATE.match(b[j][dc].strip()); b[j] = b[j][:dc] + [b[j][dc].replace(m[1], str(int(m[1]) + 1), 1)] + b[j][dc + 1:]
    o = io.StringIO(); w = csv.writer(o, lineterminator='\n'); w.writerow(h); w.writerows(b)
    return o.getvalue()
