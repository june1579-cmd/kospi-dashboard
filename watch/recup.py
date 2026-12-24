# -*- coding: utf-8 -*-
"""실시간 원자료 — 끝난 시간 파일을 바로 그 달 릴리스에 올리기 (2026-12-24 업그레이드 요청 U-1224-3, 사용자 승인).

까닭: 관심 100칸 원자료(★ 종목 통합·시간외 un_ · 선물 fx_ · 투자자별 inv_)는 토막(4~5시간)이 끝날 때 한꺼번에 올렸다. 러너가 도중에 통째로 사라지면 그 토막이 모두 없어진다
     (12/23 20:08~22:55 2시간 47분). 수집기는 한 시간마다 새 파일을 쓰므로, 시간이 바뀌어 더는 쓰지 않는 파일을 그때그때 올리면 잃는 것은 많아야 한 시간이다.
하는 일: 수집기(watch/rt.py)와 따로 도는 곁 작업(워크플로 '조회 → 중계' 단계가 함께 띄움). --every 초마다 --out 아래를 보고
     ① 시간별 파일(이름 끝 _HH.csv): 그 시간이 지났고 2분 넘게 바뀌지 않았으면 gzip 해 같은 이름.gz 로 올린다.
     ② 하루 파일(--snap, 시간이 없는 이름 — inv_): 한 시간에 한 번, 그때까지의 온전한 줄만 올린다(토막 끝 저장이 온전한 파일로 덮어씀).
     올린 뒤 릴리스에서 크기를 다시 읽어 같을 때만 --out/.up/<이름> 에 '올린 때의 파일 크기'를 적는다 → 토막 끝 저장 단계는 크기가 같은 파일을 건너뛰고 빠진 것·더 커진 것만 올린다.
하지 않는 일: 수집기 파일을 고치거나 지우지 않음(읽기만) · 한국투자 호출·웹소켓 없음 · 실패해도 수집에 영향 없음(다음 바퀴에 다시, 끝내 못 올리면 토막 끝 저장이 올림).
  python3 watch/recup.py --out _wout --spec un:rtrec --spec fx:futrec --snap inv:rtrec [--every 180] [--once]
GH_TOKEN(contents: write)·GITHUB_REPOSITORY 를 쓴다. 표준 라이브러리만."""
import argparse, gzip, json, os, re, signal, subprocess, sys, time
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
NAME = re.compile(r'^([a-z]+)_(\d{4}-\d{2}-\d{2})_([A-Za-z0-9]+)(?:_(\d{2}))?\.csv$')
# 그 달 릴리스가 아직 없을 때만 만든다 — 제목·설명은 watch-rt.yml 의 저장 단계와 같은 글
REL = {'rtrec': ('실시간 기록 {m} (★ 종목 통합 호가·체결 · KRX 시간외)',
                 "관심 100칸 수집 작업(watch/rt.py)이 받은 ★ 종목 통합(KRX+넥스트레이드) 호가·체결(08:00~20:00)과 KRX 시간외(15:40~18:00) 호가·체결. 파일 = un_날짜_작업_시.csv.gz, 줄 모양은 watch/rt.py '★ 종목 통합·시간외 기록' 설명. "
                 "inv_날짜_작업.csv.gz = ★ 종목 투자자별 조회 원문(samsung/hook.py). 투자 권유 아님."),
       'futrec': ('선물 원자료 {m} (코스피200·미니·주식선물 호가·체결)',
                  "관심 100칸 수집 작업(watch/rt.py FutRec)이 받은 선물 호가·체결 원문 — 낮 모의 키(H0IFASP0·H0IFCNT0·H0ZFASP0·H0ZFCNT0), 밤 실전 키(H0MFASP0·H0MFCNT0). 파일 = fx_날짜_작업_시.csv.gz, 줄 = 받은ms,TR,원문 필드(^). "
                  "1초~3분 입출강도 연구(xray/flowfut.py)용 — 2026-12-16 사용자 '선물 입출강도'.")}
STOP = {'v': False}
log = lambda *a: print('[기록 올리기]', datetime.now(KST).strftime('%H:%M:%S'), *a, flush=True)


def gh(*a, timeout=240):
    r = subprocess.run(['gh', *a], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, (r.stderr or '').strip()[-160:]


def asset_size(tag, name):
    """릴리스에 올라간 그 이름 파일의 크기(없거나 덜 올라갔으면 None)"""
    rc, out, _ = gh('api', f'repos/{REPO}/releases/tags/{tag}', '--jq', '.id', timeout=60)
    if rc or not out.strip().isdigit(): return None
    rid = out.strip()
    for p in range(1, 21):
        rc, out, _ = gh('api', f'repos/{REPO}/releases/{rid}/assets?per_page=100&page={p}', '--jq', f'.[] | select(.name=="{name}") | "\\(.state) \\(.size)"', timeout=60)
        if rc: return None
        if out.strip(): s = out.split(); return int(s[1]) if s[0] == 'uploaded' else None
        rc, n, _ = gh('api', f'repos/{REPO}/releases/{rid}/assets?per_page=100&page={p}', '--jq', 'length', timeout=60)
        if rc or int(n or 0) < 100: return None
    return None


def ensure(tag, base, month):
    if gh('release', 'view', tag, '-R', REPO, '--json', 'tagName', timeout=60)[0] == 0: return True
    t, note = REL.get(base, (base + ' {m}', '실시간 원자료'))
    rc, _, e = gh('release', 'create', tag, '-R', REPO, '--prerelease', '--target', 'main', '--title', t.format(m=month), '--notes', note, timeout=90)
    if rc: log('릴리스를 만들지 못함', tag, e)
    return rc == 0


def put(path, base, month, tmp, whole):
    """gzip → 올리기 → 크기 확인. 돌려주는 값: 올린 원본 크기(실패면 None)"""
    name = os.path.basename(path); t0 = time.time(); raw = open(path, 'rb').read()
    if not whole: raw = raw[:raw.rfind(b'\n') + 1]                       # 아직 쓰는 파일은 온전한 줄까지만
    if not raw: return None
    gz = os.path.join(tmp, name + '.gz')
    with open(gz, 'wb') as f, gzip.GzipFile(filename=name, mode='wb', fileobj=f, compresslevel=6, mtime=0) as g: g.write(raw)
    tag = f'{base}-{month}'
    try:
        if not ensure(tag, base, month): return None
        rc, _, e = gh('release', 'upload', tag, gz, '-R', REPO, '--clobber')
        if rc: log('못 올림(다음 바퀴에 다시)', name, e); return None
        sz = os.path.getsize(gz)
        if asset_size(tag, name + '.gz') != sz: log('올렸지만 크기를 확인하지 못함(토막 끝에 다시 올림)', name); return None
        log(f'{name} {raw.count(10):,}줄 → {tag} {sz / 1048576:.1f}MB ({time.time() - t0:.1f}초)'); return len(raw)
    finally:
        try: os.remove(gz)
        except OSError: pass


def scan(a, state, tmp, up):
    now = datetime.now(KST); did = 0
    for sub, base in a.spec:
        d = os.path.join(a.out, sub)
        if not os.path.isdir(d): continue
        for fn in sorted(os.listdir(d)):
            m = NAME.match(fn); p = os.path.join(d, fn)
            if not m or not m.group(4) or STOP['v']: continue
            end = datetime.strptime(m.group(2) + m.group(4), '%Y-%m-%d%H').replace(tzinfo=KST) + timedelta(hours=1)
            try: sz, mt = os.path.getsize(p), os.path.getmtime(p)
            except OSError: continue
            if not sz or (now - end).total_seconds() < 120 or time.time() - mt < 120: continue      # 아직 쓰는 시간이거나 막 닫힌 파일
            mk = os.path.join(up, fn)
            if os.path.exists(mk) and open(mk).read().strip() == str(sz): continue
            if state['fail'].get(fn, 0) >= 5: continue                                               # 다섯 번 못 올린 것은 토막 끝 저장에 맡김
            n = put(p, base, m.group(2)[:7], tmp, True)
            if n is None: state['fail'][fn] = state['fail'].get(fn, 0) + 1
            else: open(mk, 'w').write(str(n)); did += 1
    for sub, base in a.snap:
        d = os.path.join(a.out, sub)
        if not os.path.isdir(d): continue
        for fn in sorted(os.listdir(d)):
            m = NAME.match(fn); p = os.path.join(d, fn)
            if not m or m.group(4) or STOP['v'] or time.time() - state['snap'].get(fn, state['t0']) < 3600: continue
            state['snap'][fn] = time.time()
            n = put(p, base, m.group(2)[:7], tmp, False)
            if n is not None: open(os.path.join(up, fn), 'w').write(str(n)); did += 1                 # 뒤에 더 커지면 크기가 달라져 토막 끝에 다시 올라감
    return did


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); ap.add_argument('--spec', action='append', default=[]); ap.add_argument('--snap', action='append', default=[])
    ap.add_argument('--every', type=float, default=180); ap.add_argument('--once', action='store_true'); a = ap.parse_args()
    a.spec = [x.split(':') for x in a.spec]; a.snap = [x.split(':') for x in a.snap]
    signal.signal(signal.SIGTERM, lambda *_: STOP.__setitem__('v', True)); signal.signal(signal.SIGINT, lambda *_: STOP.__setitem__('v', True))
    up = os.path.join(a.out, '.up'); tmp = os.path.join(os.environ.get('RUNNER_TEMP') or a.out, 'recup'); os.makedirs(up, exist_ok=True); os.makedirs(tmp, exist_ok=True)
    state = {'fail': {}, 'snap': {}, 't0': time.time()}; tot = 0
    if not a.once: log('켬 · 끝난 시간 파일을', f'{a.every:.0f}초마다 봄')
    while not STOP['v']:
        try: tot += scan(a, state, tmp, up)
        except Exception as e: log('이번 바퀴 건너뜀', type(e).__name__, str(e)[:120])
        if a.once: break
        t = time.time() + a.every
        while time.time() < t and not STOP['v']: time.sleep(1)
    if not a.once or tot: log('끝 · 올린 파일', tot)


if __name__ == '__main__': main()
