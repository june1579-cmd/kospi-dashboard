# -*- coding: utf-8 -*-
"""ops/inbox_tool.py — 알림 경로 점검·도구(2026-12-24, 사용자 지시 '카카오톡 알림 정리'). 워크플로 inbox-tool.yml 이 부른다.

모든 알림 글은 kakao_send.py 를 거쳐 웹판 알림함(/__gate/inbox)으로 가고, 카카오톡은 정해 둔 종류만 간다(kakao_send.py 머리말).
이 도구는 그 길이 살아 있는지 본다. 비밀값은 찍지 않는다. KRX·한국투자는 부르지 않는다.

  check     알림함에 시험 글을 넣고 다시 읽어 본다 + 카카오 토큰 갱신이 되는지 본다(카카오톡은 보내지 않음).
            알림함이 고장이면 /tmp/inbox_alert_kakao.txt(카카오톡으로 보낼 '멈출 위험' 글), 카카오 토큰이 고장이면 /tmp/inbox_alert_inbox.txt(알림함에 남길 글)를 쓴다.
  paths     kakao_send.py 를 부르는 워크플로마다 그 명령 줄 그대로(파일만 시험 글로 바꿔) 시험 칸에 넣어 보고, 알림함 칸·카카오톡 대상 여부가 정해 둔 대로인지 본다.
            시험 칸은 알림 창에 보이지 않고 하루 뒤 사라진다. 카카오톡은 보내지 않는다.
  backfill  저장소 기록(git)에 남은 지난 알림 글을 원래 시각으로 알림함에 채운다(--days, 기본 14). 여러 번 돌려도 같은 글은 한 번만 들어간다.
  resend    모의투자 그날 결과·통과 글이 카카오톡으로 못 나갔으면 다시 보낸다(사흘 안에 쓴 글만). 이미 나간 글은 다시 가지 않는다(--once).
            paper 워크플로가 발송에 실패하면 부르고, check 도 매일 아침 한 번 같이 본다.
  say       글 한 통을 종류를 밝혀 보낸다(--kind, --text).
  retry     카카오톡으로 못 나간 글(알림 창의 '카톡 실패')을 다시 보낸다 — 하루 안의 멈춤·모의투자 글만, 한 번에 5통까지(목표가는 늦으면 뜻이 없어 빼 둠).
            못 붙는 실행기(카카오에 연결이 안 되는 GitHub 실행기)를 만나도 잃지 않게: 보내다 실패한 워크플로가 바로 부르고, 감시(watchdog.py)가 매시 남은 것이 있으면 부르고, check 도 아침에 본다.
  drop      잘못 나간 알림을 거둔다(--text 글 앞부분 — 맞는 글이 1~3통일 때만). 글은 남되 흐리게 '거둠'으로 보이고 새 글 수·다시 보내기에서 빠진다. --kind undo 면 되돌림.
끝 코드: 0 정상 · 1 문제 있음
"""
import argparse, datetime as dt, glob, hashlib, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import requests
import kakao_send as KS

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)


def gate_get(tst=False, n=500):
    r = requests.get(KS.INBOX_URL, params={'n': n, **({'tst': 1} if tst else {})}, headers={'X-Inbox-Key': KS.inbox_key()}, timeout=20)
    r.raise_for_status()
    return r.json().get('items') or []

def send(text, *args, test=False, wf=None, capture=True):
    """kakao_send.py 를 따로 띄워 돌린다(워크플로가 부르는 것과 같은 길). 돌려주는 값: (끝 코드, 찍힌 글)."""
    f = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8'); f.write(text); f.close()
    env = dict(os.environ)
    if test or os.environ.get('INBOX_TOOL_FORCE_TEST'): env['NOTIFY_TEST'] = '1'   # 뒤쪽은 이 도구 자체를 시험할 때만(카카오톡이 나가지 않게)
    else: env.pop('NOTIFY_TEST', None)
    if wf: env['GITHUB_WORKFLOW'] = wf
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'kakao_send.py'), '--file', f.name, *args], env=env, cwd=ROOT, capture_output=capture, text=True, timeout=180)
    os.unlink(f.name)
    return p.returncode, ((p.stdout or '') + (p.stderr or '')) if capture else ''


def check():
    bad_inbox, bad_kakao = [], []
    stamp = f'[알림 경로 점검] {NOW:%Y-%m-%d %H:%M:%S} KST'
    try:
        h = requests.get(KS.GATE + '/__gate/health', timeout=15).json()
        print('관문 상태:', json.dumps({k: h.get(k) for k in ('ok', 'ready', 'kv', 'inbox', 'v')}, ensure_ascii=False))
        if not h.get('inbox'): bad_inbox.append('관문에 알림함 열쇠가 없음(web-gate 워크플로를 손으로 한 번 실행)')
    except Exception as e: bad_inbox.append(f'관문에 붙지 못함({type(e).__name__})')
    if not KS.inbox_key(): print('KAKAO_REST_KEY 없음 — 점검할 수 없음'); return 1
    rc, out = send(stamp, '--src', 'inbox-tool', test=True)
    print(out.strip())
    if rc != 0: bad_inbox.append(f'시험 글 넣기 실패(끝 코드 {rc})')
    else:
        try:
            got = any(x.get('text') == stamp for x in gate_get(tst=True))
            print('시험 글 다시 읽기:', '있음' if got else '없음')
            if not got: bad_inbox.append('넣은 시험 글이 다시 읽히지 않음')
        except Exception as e: bad_inbox.append(f'알림함 읽기 실패({type(e).__name__})')
    try:      # 글 내용은 찍지 않는다(작업 기록은 누구나 볼 수 있음) — 수만
        its = gate_get(); by = {}
        for x in its: by[x.get('kind')] = by.get(x.get('kind'), 0) + 1
        last = dt.datetime.fromtimestamp(its[0]['t'] / 1000, KST).strftime('%m/%d %H:%M') if its else '-'
        day0 = NOW.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
        print(f"알림함 글 {len(its)}통(최근 것만) · 종류별 {json.dumps(by, ensure_ascii=False)} · 가장 새 글 {last} · 오늘 {sum(1 for x in its if x['t'] >= day0)}통(카톡 {sum(1 for x in its if x['t'] >= day0 and x.get('k') == 1)})")
    except Exception as e: print('알림함 읽기 실패:', type(e).__name__)
    net_fail = False
    try: tok, trc = KS.kakao_token()       # 카카오톡은 보내지 않는다 — 토큰 갱신이 되는지만(연장되면 state/ 에 저장, 워크플로가 커밋)
    except requests.exceptions.RequestException as e: print('카카오 토큰 받기 중 끊김:', type(e).__name__); tok, trc = None, 2; KS.TOKEN_WHY = 'net'
    if tok: print('카카오 토큰 갱신: 됨')
    elif trc == 0: print('카카오 열쇠 없음 — 토큰 확인 건너뜀')
    elif KS.TOKEN_WHY == 'deny':            # 카카오가 토큰을 거절 — 진짜 토큰 문제
        print('카카오 토큰 갱신: 카카오가 거절함'); bad_kakao.append('카카오가 토큰을 거절했습니다 — 지금은 카카오톡 알림이 나가지 못합니다. kakao_auth.py 를 다시 실행해 KAKAO_REFRESH_TOKEN 을 바꿔야 합니다')
    else:                                   # 붙지 못함 — 이 실행기의 연결 문제일 수 있어 토큰 탓으로 알리지 않는다(2026-12-24 10:06 잘못 나간 알림의 원인). 실패로 끝내면 감시가 새 실행기에서 다시 돌린다
        print('카카오 토큰 갱신: 이 실행기에서 카카오에 붙지 못함 — 토큰 문제인지 알 수 없어 알리지 않음(다시 돌리면 확인됨)'); net_fail = True
    if bad_inbox:
        open('/tmp/inbox_alert_kakao.txt', 'w', encoding='utf-8').write('!halt:risk\n[멈출 위험 · 알림함] 알림 글을 웹판 알림함에 넣지 못하고 있습니다 — ' + ' · '.join(bad_inbox)[:120] + '. 그동안 카카오톡 대상이 아닌 알림은 어디에도 남지 않습니다.\n')
    if bad_kakao:
        open('/tmp/inbox_alert_inbox.txt', 'w', encoding='utf-8').write('!halt:risk\n[멈출 위험 · 카카오톡] ' + bad_kakao[0] + '\n')
    print('점검 결과:', '정상' if not (bad_inbox or bad_kakao or net_fail) else '문제 — ' + ' / '.join(bad_inbox + bad_kakao + (['카카오에 붙지 못함(실행기 연결)'] if net_fail else [])))
    if tok and not bad_inbox:      # 길이 살아 있을 때만: 어제 저녁 모의투자 글이 못 나갔으면 보충 + 카카오톡으로 못 나간 글 다시 보내기
        try: resend()
        except Exception as e: print('보충 발송 확인 실패:', type(e).__name__, str(e)[:100])
        try: retry()
        except Exception as e: print('다시 보내기 실패:', type(e).__name__, str(e)[:100])
    return 1 if (bad_inbox or bad_kakao or net_fail) else 0


def resend():
    """모의투자 그날 결과·통과 보충 발송. 돌려주는 값: 문제 수(보내야 하는데 못 보낸 것)."""
    st = {}
    try: st = json.load(open(os.path.join(ROOT, 'paper/state/notify.json'), encoding='utf-8'))
    except Exception as e: print('paper/state/notify.json 없음 — 보충할 것 없음:', type(e).__name__); return 0
    bad = 0; link = KS.WEB + 'paper/'
    for key, path, kind in (('pass_day', 'alerts/paper_pass.txt', 'paper:pass'), ('daily', 'alerts/paper_daily.txt', 'paper:daily')):
        d = st.get(key); f = os.path.join(ROOT, path)
        try: age = (NOW.date() - dt.date.fromisoformat(d)).days if d else None
        except ValueError: age = None
        if age is None or age > 3 or not os.path.exists(f): print(f'보충 발송 {kind}: 대상 없음(마지막 {d})'); continue
        rc, out = send(open(f, encoding='utf-8').read(), '--kind', kind, '--once', '--src', 'paper', '--link', link, '--button', '모의투자 연구소 열기')
        skipped = '이미 보낸 같은 글' in out
        print(f"보충 발송 {kind}({d}): " + ('이미 나간 글 — 다시 보내지 않음' if skipped and rc == 0 else '다시 보냄' if rc == 0 else f'실패(끝 코드 {rc})'))
        for ln in out.strip().split('\n'):
            if ln.startswith(('발송', '알림함', '카톡', '카카오')): print('   ', ln[:160])
        if rc not in (0, 4): bad += 1
    return bad


# ── 카카오톡으로 못 나간 글 다시 보내기 · 잘못 나간 알림 거두기 ─────────────
RETRY_KINDS = ('halt', 'paper')     # 목표가(hit)는 늦게 가면 뜻이 없어 다시 보내지 않는다
RETRY_H = 24                        # 이보다 오래된 글은 다시 보내지 않는다(멈춤은 감시가 24시간마다 새로 알림)
RETRY_MAX = 5                       # 한 번에


def retry_candidates(its, now_ms):
    """알림함 글 가운데 다시 보낼 것(오래된 것부터). watchdog.py 의 check_kakao_pending 과 같은 기준."""
    out = [x for x in its if x.get('k') == 2 and x.get('x') != 1 and x.get('kind') in RETRY_KINDS and 0 <= now_ms - x.get('t', 0) <= RETRY_H * 3600e3
           and ((x['kind'], None) in KS.KAKAO_OK or (x['kind'], x.get('sub') or '') in KS.KAKAO_OK)]
    return sorted(out, key=lambda x: x['t'])


def retry():
    """돌려주는 값: 아직 못 보낸 글 수(0 이면 다 됨 또는 대상 없음)."""
    try: its = gate_get(n=300)
    except Exception as e: print('알림함 읽기 실패:', type(e).__name__); return 1
    now_ms = dt.datetime.now(KST).timestamp() * 1000
    day0 = dt.datetime.now(KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
    cand = retry_candidates(its, now_ms)
    if not cand: print('다시 보낼 글 없음(카카오톡으로 못 나간 글 0통)'); return 0
    room = max(0, KS.KAKAO_DAY_MAX - sum(1 for x in its if x.get('k') == 1 and x.get('t', 0) >= day0))
    todo = cand[:min(RETRY_MAX, room)]
    print(f'카카오톡으로 못 나간 글 {len(cand)}통 · 이번에 {len(todo)}통 다시 보냄' + ('' if room else f' — 하루 {KS.KAKAO_DAY_MAX}통 한도에 닿아 내일로'))
    if not todo: return len(cand)
    try: tok, trc = KS.kakao_token()
    except requests.exceptions.RequestException as e: print('카카오 토큰 받기 중 끊김:', type(e).__name__); tok = None; KS.TOKEN_WHY = 'net'
    if not tok:
        print('카카오에 붙지 못함 — 다음 번에 다시' if KS.TOKEN_WHY != 'deny' else '카카오가 토큰을 거절 — 다시 보내지 못함(kakao_auth.py 를 다시 실행해야 함)'); return len(cand)
    marks = []
    for x in todo:
        late = (now_ms - x['t']) > 20 * 60e3
        head = f"(늦게 보냄 · 원래 {dt.datetime.fromtimestamp(x['t'] / 1000, KST):%m/%d %H:%M}) " if late else ''
        try: r = KS.kakao_text(tok, head + x['text'], x.get('link') or KS.WEB, '')
        except requests.exceptions.RequestException as e: print('카카오톡 보내는 중 끊김:', type(e).__name__); r = None
        if r: marks.append({'id': x['id'], 'k': 1})
        elif r is None: break
    if marks:
        res = KS.inbox_post({'mark': marks})
        print('알림함 표시', '됨' if res and res.get('ok') else '안 됨 — 다음 번에 같은 글이 한 번 더 갈 수 있음')
    left = len(cand) - len(marks)
    print(f'다시 보냄 {len(marks)}통 · 남음 {left}통')
    return left


def drop(prefix, undo=False):
    """잘못 나간 알림 거두기(글 앞부분으로 고름). 글 내용은 찍지 않는다."""
    prefix = (prefix or '').strip()
    if len(prefix) < 12: print('글 앞부분을 12자 넘게 주세요(다른 글이 같이 걸리지 않게)'); return 1
    try: its = gate_get(n=500)
    except Exception as e: print('알림함 읽기 실패:', type(e).__name__); return 1
    hit = [x for x in its if x.get('text', '').startswith(prefix) and (x.get('x') == 1) == bool(undo)]
    print(f"맞는 글 {len(hit)}통" + ''.join(f" · {dt.datetime.fromtimestamp(x['t'] / 1000, KST):%m/%d %H:%M} {x.get('kind')}:{x.get('sub')}" for x in hit[:5]))
    if not 1 <= len(hit) <= 3: print('1~3통일 때만 거둡니다 — 앞부분을 더 길게 주세요' if hit else ('되돌릴 글이 없습니다' if undo else '거둘 글이 없습니다(이미 거뒀을 수 있음)')); return 1
    res = KS.inbox_post({'mark': [{'id': x['id'], 'x': 0 if undo else 1} for x in hit]})
    ok = bool(res and res.get('ok'))
    print(('되돌림' if undo else '거둠'), f"{res.get('marked')}통" if ok else '실패')
    return 0 if ok else 1


# ── 발송 경로 시험 ───────────────────────────────────────────
# 카카오톡으로도 나가야 하는 명령 줄(종류를 밝힌 것). 여기 없는 줄이 카카오톡 대상으로 나오거나, 여기 있는 줄이 사라지면 시험이 틀린 것으로 본다.
KAKAO_LINES = {('paper', 'paper:pass'), ('paper', 'paper:daily'), ('watch-alert', 'hit')}
# 글 첫 줄에 종류를 밝혀 카카오톡으로 보낼 수 있는 곳(감시·수리 보고·토큰 갱신 실패·알림 경로 점검·모의투자 예약 작업 글)
TAG_WF = ('watchdog', 'kis-token', 'inbox-tool', 'paper')


def call_sites():
    """워크플로 파일에서 kakao_send.py 를 부르는 줄을 모두 찾는다 → [(워크플로 이름, 파일, 줄 번호, 넘기는 값들)] . --file 은 뺀다."""
    import shlex
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, '.github/workflows/*.yml'))):
        txt = open(f, encoding='utf-8').read()
        m = re.search(r'^name:\s*(.+)$', txt, re.M); name = (m.group(1).strip().strip('"\'') if m else os.path.basename(f)[:-4])
        var = dict(re.findall(r'\b([A-Z_]+)="(https://[^"]*)"', txt))           # L="https://…" 같은 줄
        for i, line in enumerate(txt.split('\n'), 1):
            if 'kakao_send.py' not in line or line.lstrip().startswith('#'): continue
            tail = line.split('kakao_send.py', 1)[1]
            tail = re.split(r'\s(?:\|\||&&|;)\s|;\s*fi\b', tail)[0]
            tail = re.sub(r'\$\{\{.*?\}\}', 'X', tail)
            try: tok = shlex.split(tail, comments=False)
            except ValueError: tok = tail.split()
            args, j = [], 0
            while j < len(tok):
                t = tok[j]
                if t == '--file': j += 2; continue
                if t.startswith('$') and t[1:] in var: t = var[t[1:]]
                t = t.replace('$GITHUB_REPOSITORY', os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard'))
                if t.startswith('$'): j += 1; continue                                # 풀 수 없는 값은 뺀다
                args.append(t); j += 1
            out.append((name, os.path.basename(f), i, args))
    return out


def paths():
    """발송 경로 시험. 워크플로마다 그 명령 줄 그대로 시험 칸에 넣어 보고 알림함 칸·카카오톡 대상 여부를 본다. 돌려주는 값: 틀린 수."""
    sites = call_sites(); bad = 0; stamp = f'{NOW:%m%d-%H%M%S}'; rows = []; want = []
    print(f'kakao_send.py 를 부르는 줄 {len(sites)}곳 · 워크플로 {len({x[0] for x in sites})}개 (시험 표시 {stamp})')
    for n, (wf, fn, ln, args) in enumerate(sites):
        kind = args[args.index('--kind') + 1] if '--kind' in args else ''
        src = args[args.index('--src') + 1] if '--src' in args else wf
        text = f'[경로 시험 {stamp}] {wf} {fn}:{ln}'
        rc, out = send(text, *args, test=True, wf=wf)
        m = re.search(r'카카오톡 대상 (\d+)통', out); kk = int(m.group(1)) if m else -1
        exp_kk = 1 if (wf, kind) in KAKAO_LINES else 0
        base = KS.SRC.get(src, ('etc', src, 'ops/'))
        exp_kind = kind.split(':')[0] if kind else base[0]
        okk = rc == 0 and kk == exp_kk and '알림함 200' in out and ('발송 2' not in out)
        rows.append((wf, f'{fn}:{ln}', kind or '(밝히지 않음)', kk, exp_kk, rc, okk)); want.append((text, src, exp_kind, base[1] if '--sys' not in args else args[args.index('--sys') + 1]))
        if not okk: bad += 1; print(f'  ✗ {wf} {fn}:{ln} 끝 코드 {rc} · 카카오톡 대상 {kk}(기대 {exp_kk})\n' + '\n'.join('      ' + x for x in out.strip().split('\n')[-4:]))
    got_lines = {(w, k) for w, _, k, kk, _, _, _ in rows if kk == 1}
    if got_lines != KAKAO_LINES: bad += 1; print('  ✗ 카카오톡 대상 줄이 정해 둔 것과 다름:', sorted(got_lines), '≠', sorted(KAKAO_LINES))
    # 글 첫 줄에 종류를 밝히는 길(감시 등): 밝힌 통만 카카오톡 대상
    for wf in TAG_WF:
        text = f'!halt:stop\n[경로 시험 {stamp}] {wf} 수집 멈춤 통\n=====\n[경로 시험 {stamp}] {wf} 보통 통\n=====\n!paper:pass\n[경로 시험 {stamp}] {wf} 통과 통'
        rc, out = send(text, test=True, wf=wf)
        m = re.search(r'카카오톡 대상 (\d+)통', out); kk = int(m.group(1)) if m else -1
        okk = rc == 0 and kk == 2 and out.count('시험이라 보내지 않음') == 2
        rows.append((wf, '(글 첫 줄 종류)', '!halt:stop · 보통 · !paper:pass', kk, 2, rc, okk))
        want += [(f'[경로 시험 {stamp}] {wf} 수집 멈춤 통', wf, 'halt', None), (f'[경로 시험 {stamp}] {wf} 보통 통', wf, KS.SRC.get(wf, ('etc',))[0], None), (f'[경로 시험 {stamp}] {wf} 통과 통', wf, 'paper', None)]
        if not okk: bad += 1; print(f'  ✗ {wf} 글 첫 줄 종류: 끝 코드 {rc} · 카카오톡 대상 {kk}(기대 2)')
    # 알림함(시험 칸)에 정해 둔 칸으로 들어갔는지 다시 읽어 본다
    try: items = {x.get('text'): x for x in gate_get(tst=True)}
    except Exception as e: items = {}; bad += 1; print('  ✗ 시험 칸을 읽지 못함:', type(e).__name__)
    miss = 0
    for text, src, kind, sysn in want:
        it = items.get(text)
        good = bool(it) and it.get('src') == re.sub(r'[^A-Za-z0-9_.\-]', '-', src)[:40] and it.get('kind') == kind and (sysn is None or it.get('sys') == sysn[:30]) and it.get('k') == 0 and str(it.get('link', '')).startswith('https://')
        if not good: miss += 1; bad += 1; print(f'  ✗ 알림함 칸이 다름: {text[:60]} → {json.dumps({k: it.get(k) for k in ("src", "sys", "kind", "sub", "k", "link")}, ensure_ascii=False) if it else "없음"} (기대 {src}/{kind}/{sysn})')
    main_leak = 0
    try: main_leak = sum(1 for x in gate_get() if stamp in (x.get('text') or ''))
    except Exception: pass
    if main_leak: bad += 1; print(f'  ✗ 시험 글 {main_leak}통이 알림 창 쪽에 들어감')
    print('\n워크플로 | 줄 | 밝힌 종류 | 카카오톡 대상(기대) | 결과')
    for wf, where, kind, kk, ek, rc, okk in rows: print(f"{wf} | {where} | {kind} | {kk}({ek}) | {'맞음' if okk else '틀림'}")
    print(f"\n발송 경로 시험: 줄 {len(sites)}곳 + 글 첫 줄 종류 {len(TAG_WF)}곳 · 알림함 다시 읽기 {len(want) - miss}/{len(want)} · 카카오톡 대상 줄 {sorted(got_lines)} · 틀린 것 {bad}")
    return bad


# ── 지난 글 채우기 ───────────────────────────────────────────
# 저장소에 남아 있는 지난 알림 글 파일 → 그때 보낸 워크플로 이름. 이 파일들은 내용이 있을 때 카카오톡으로 나갔다(그래서 '카톡' 표시를 붙여 넣는다).
BACKFILL = (('alerts/watchdog.txt', 'watchdog'), ('alerts/repair.txt', 'watchdog'), ('alerts/upgrade.txt', 'ops-notify'), ('alerts/judge.txt', 'judge'), ('alerts/lab.txt', 'lab-ledger'),
            ('alerts/paper.txt', 'paper'), ('alerts/ai_board.txt', 'ai-board-alert'), ('alerts/usx.txt', 'usx-alert'), ('alerts/audit.txt', 'audit'),
            ('report/kakao.txt', 'dashboard-update'), ('uswalls/kakao.txt', 'us-walls'), ('uswalls/occ_kakao.txt', 'occ-walls'))


def gh_get(api, **params):
    tok = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''
    repo = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
    r = requests.get(f'https://api.github.com/repos/{repo}/{api}', params=params, timeout=30,
                     headers={'Accept': 'application/vnd.github+json', **({'Authorization': 'Bearer ' + tok} if tok else {})})
    r.raise_for_status(); return r


def backfill(days, until=''):
    """지난 days 일의 알림 글을 그 글이 올라온 시각으로 알림함에 넣는다. until(ISO 시각) 뒤의 것은 넣지 않는다(새 길로 이미 들어간 글과 겹치지 않게)."""
    since = (NOW - dt.timedelta(days=days)).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    stop = dt.datetime.fromisoformat(until).astimezone(dt.timezone.utc) if until else None
    items, seen = [], set()
    for path, wf in BACKFILL:
        n0 = len(items); page = 1; commits = []
        while page <= 5:
            rows = gh_get('commits', path=path, since=since, per_page=100, page=page).json()
            commits += rows
            if len(rows) < 100: break
            page += 1
        base = KS.SRC.get(wf, ('etc', wf, 'ops/'))
        for c in commits:
            t = dt.datetime.fromisoformat(c['commit']['committer']['date'].replace('Z', '+00:00'))
            if stop and t >= stop: continue
            try: txt = gh_get(f'contents/{path}', ref=c['sha']).json()
            except requests.HTTPError: continue
            import base64
            try: body = base64.b64decode(txt.get('content') or '').decode('utf-8')
            except Exception: continue
            for m in KS.read_msgs(body, None, wf):
                key = (wf, m['text'], t.astimezone(KST).strftime('%Y-%m-%d'))
                if key in seen: continue                      # 같은 글이 그날 다시 올라온 것(내용이 안 바뀐 커밋)
                seen.add(key)
                items.append({'t': int(t.timestamp() * 1000), 'src': wf, 'sys': base[1], 'kind': m['kind'], 'sub': m['sub'], 'text': m['text'], 'link': KS.WEB + base[2], 'k': 1})
        print(f'{path}: 커밋 {len(commits)}개 → 글 {len(items) - n0}통')
    items.sort(key=lambda x: x['t'])
    print(f'모두 {len(items)}통 · {days}일 치' + (f' · {until} 앞까지' if until else ''))
    added = 0; bad = 0
    for i in range(0, len(items), 200):
        r = KS.inbox_post({'bulk': True, 'items': items[i:i + 200]})
        if r and r.get('ok'): added += r.get('added', 0); print(f'  넣음 {i + 1}~{min(i + 200, len(items))}: 새 글 {r.get("added")} · 알림함 모두 {r.get("total")}')
        else: bad += 1; print(f'  ✗ 넣지 못함 {i + 1}~: {r}')
    print(f'지난 글 채우기: 새로 들어간 글 {added}통(이미 있던 글은 다시 넣지 않음) · 실패 묶음 {bad}')
    return bad


def say(kind, text, link):
    if not text.strip(): print('보낼 글 없음'); return 1
    args = ['--src', 'inbox-tool'] + (['--kind', kind] if kind else []) + (['--link', link] if link else [])
    rc, out = send(text, *args)
    print(out.strip()); return 0 if rc == 0 else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('mode', choices=['check', 'paths', 'backfill', 'say', 'resend', 'retry', 'drop'])
    ap.add_argument('--days', type=int, default=14); ap.add_argument('--kind', default=''); ap.add_argument('--text', default=''); ap.add_argument('--link', default='')
    ap.add_argument('--until', default='', help="backfill: 이 시각(예: 2026-12-24T09:18:00+09:00) 앞의 글만")
    a = ap.parse_args()
    if a.mode == 'check': return check()
    if a.mode == 'say': return say(a.kind, a.text, a.link)
    if a.mode == 'resend': return 1 if resend() else 0
    if a.mode == 'retry':               # 모의투자 보충 발송(글은 만들어졌는데 알림 작업이 못 돈 경우)도 같이 본다 — 이미 나간 글은 다시 가지 않는다
        r1 = resend(); r2 = retry(); return 1 if (r1 or r2) else 0
    if a.mode == 'drop': return drop(a.text, undo=(a.kind.strip() == 'undo'))
    if a.mode == 'paths': return 1 if paths() else 0
    if a.mode == 'backfill': return 1 if backfill(a.days, a.until) else 0
    return 1

if __name__ == '__main__': sys.exit(main())
