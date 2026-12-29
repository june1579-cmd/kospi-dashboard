# 모의투자 연구소 — '10시 이후 선물' 판의 신호와 나오는 시각(2026-12-26 사용자 요청 "10시 이후 선물 … 정식 모의 에이전트로 등록").
#   연구 S-1224 덧붙임 7(10:00 외국인 선물 누적 부호) · 덧붙임 11(나오는 방식 셋: 종가까지 · 3번 = 고점·저점에서 꺾이면 · 7번 = 외국인이 반대로 가면)의 정의를 그대로 옮긴 것.
#   여기에는 계산만 있다(파일·장부·설정을 읽거나 쓰지 않음). 에이전트(paper/agents.py)와 창 자료(paper/after10.py)가 같은 함수를 쓴다 — 미래 값을 보지 않는다:
#   신호는 10:00:00 앞에 받은 마지막 값(2분 넘게 끊겼으면 없음), 꺾임은 봉이 끝난 뒤 다음 봉 시가에, 수급은 그 분이 끝난 뒤 다음 다음 봉 시가에 나온다.
from bisect import bisect_left
import re
import numpy as np

T_SIG = 36000            # 10:00:00(하루 중 초) — 이 시각 앞의 마지막 값이 신호
T_IN = 100100            # 들어가는 시각(HHMMSS): 10:01 봉 시가
STALE_SIG = 120          # 신호 값이 이보다 오래됐으면(초) 그날은 쉼 — 덧붙임 7 의 기준
STALE_SUB = 180          # 5초 기록이 비어 다른 수집기의 분 기록으로 대신할 때의 기준(1분에 한 줄이라 120초보다 넉넉히 — 2026-12-27 U-1226-7)
STALE_MIN = 180          # 분마다의 수급 값(나오는 신호용)이 이보다 오래됐으면 그 분은 건너뜀 — 덧붙임 11 의 기준
M_START, M_END = 600, 934   # 나오는 신호를 보는 분(10:00~15:34)
T_SIG9, T_IN9 = 36540, 101000   # 10:09 결정(10:09:00 앞의 마지막 값 → 10:10 봉 시가). 2026-12-29 사용자 요청 "10:09 비교할수있도록 표기, 교차 검증할것이기에 같은 비중" — 정의·기준은 연구 S-1229B(장 열리기 전에 적음)
PULL = [0.5, 0.7, 1.0, 1.5, 2.0]      # 3번: 꺾임 크기(%)
BACK = [300, 500, 700, 1000]          # 7번: 외국인 선물 누적이 반대로 간 계약 수
PULL0, BACK0 = 1.5, 700               # 기본 크기 — 등록 전 16번(11-27~12-23)에서 이긴 횟수가 가장 많았던 크기(사용자 요청 "확률이 높은 % · 계약수")
hms = lambda sec: (sec // 3600) * 10000 + (sec % 3600 // 60) * 100 + sec % 60


class Tm:
    """결정 시각 묶음(연구 S-1229D, 2026-12-29 사용자 요청 "10:09 으로도 비교 분석") — sig 방향을 보는 시각(하루 중 초) · tin 들어가는 시각(HHMMSS) · ck 나머지 시계 시각(09:30~10:00 · 10:05 · 10:20 · 12:00 …)을 뒤로 옮기는 분.
    비우면 10:00 규칙 그대로(ck 0). TM9 = 규칙 전체를 9분 뒤로(10:09 에 정하고 10:10 에 들어감, 10:20 에 보던 것은 10:29 에 봄)."""
    __slots__ = ('sig', 'tin', 'ck', 'm0')
    def __init__(s, sig=T_SIG, tin=T_IN, ck=0): s.sig, s.tin, s.ck, s.m0 = sig, tin, ck, sig // 60
    def sec(s, x): return x + s.ck * 60                    # 10:00 규칙의 시각(하루 중 초)을 옮긴 것
    def t(s, x): return x if not s.ck else int(hms((x // 10000 * 60 + x // 100 % 100 + s.ck) * 60))      # 같은 뜻(HHMMSS)
    def txt(s, w):
        """10:00 규칙을 적은 글의 시각을 옮긴 글"""
        if s.sig == T_SIG and not s.ck: return w
        z = f'{s.sig // 3600}:{s.sig % 3600 // 60:02d}'; w = re.sub(r'(\d\d):(\d\d)', lambda q: '%02d:%02d' % divmod(int(q[1]) * 60 + int(q[2]) + s.ck, 60), w); return re.sub(r'(?<!\d)10시(?= |보다|부터)', z, w)


TM0, TM9 = Tm(), Tm(T_SIG9, T_IN9, 9)


def sig_at(ts, q, T=T_SIG, stale=STALE_SIG):
    """T 앞(ts < T)의 마지막 값. 없거나 stale 초 넘게 오래됐으면 None"""
    ts = np.asarray(ts); i = int(np.searchsorted(ts, T, 'left')) - 1
    if i < 0 or ts[i] < T - stale: return None
    v = float(q[i])
    return None if v != v else v


def pick(fl, sub, T=T_SIG):
    """그날 쓸 선물 외국인 누적 기록: (기록, 분 기록으로 대신했나).
    5초 기록(fl)에 10:00 값이 있으면 그대로 쓴다(False). 없을 때만 다른 수집기의 분 기록(sub = 돈의 흐름 fut_f_ct)에 10:00:00 앞 180초 안의 줄이 있으면 그날은 그것을 쓴다(True).
    둘 다 없으면 지금처럼 쉰다. 2026-12-27 업그레이드 요청 U-1226-7 (가), 사용자 승인: 12-18 처럼 수집이 빠진 날(진 날이었음)이 성적에서 조용히 빠지지 않게.
    정해 둔 확인(S-1224 덧붙임 7 ⑨)과 도움 신호 기록(paper/a10x.py)은 이 함수를 쓰지 않는다 — 미리 정한 규칙대로 '기록 없음'으로 둔다."""
    if fl is not None and len(fl[0]) and sig_at(fl[0], fl[1], T) is not None: return fl, False
    if sub is not None and len(sub[0]) and sig_at(sub[0], sub[1], T, STALE_SUB) is not None: return sub, True
    return fl, False


def minute_vals(ts, q, m0=M_START, m1=M_END, stale=STALE_MIN):
    """분 m(자정부터 센 분)이 끝났을 때 알 수 있는 값 — (분 배열, 값 배열). 값이 없으면 nan"""
    ts = np.asarray(ts); q = np.asarray(q, float); ms = np.arange(m0, m1 + 1); cut = (ms + 1) * 60
    i = np.searchsorted(ts, cut, 'left') - 1; ok = (i >= 0) & (ts[np.clip(i, 0, None)] >= cut - stale)
    out = np.full(len(ms), np.nan); out[ok] = q[i[ok]]
    return ms, out


def pull_bar(t, h, l, k0, side, pull):
    """3번: 들어간 봉 k0 의 고가(매도면 저가)부터 세어, 그 뒤 고점(저점)에서 pull % 만큼 꺾인 것이 확인된 봉의 번호(없으면 None).
    그 봉이 끝나야 알 수 있으므로 나오는 것은 다음 봉 시가(out_after_bar)."""
    ext = float(h[k0]) if side > 0 else float(l[k0]); z = pull / 100.0
    for j in range(k0 + 1, len(t)):
        if (side > 0 and l[j] <= ext * (1 - z)) or (side < 0 and h[j] >= ext * (1 + z)): return j
        ext = max(ext, float(h[j])) if side > 0 else min(ext, float(l[j]))
    return None


def back_minute(ts, q, side, back, v0, m0=M_START):
    """7번: 10:00 값 v0 부터 센 누적의 최고(매도면 최저)에서 back 계약 만큼 반대로 간 첫 분(없으면 None).
    그 분이 끝나야 값이 모이므로 나오는 것은 그 분의 다음 다음 봉 시가(out_after_minute)."""
    ms, x = minute_vals(ts, q, m0); ref = float(v0)
    for m, v in zip(ms, x):
        if v != v: continue
        ref = max(ref, v) if side > 0 else min(ref, v)
        if side * (ref - v) >= back: return int(m)
    return None


def out_after_bar(t, j, t_end):
    """봉 j 다음 봉의 시각(HHMMSS). 다음 봉이 없으면 t_end(그날 마지막 값으로 나옴)"""
    return int(t[j + 1]) if j + 1 < len(t) else int(t_end)


def out_after_minute(m, t_end):
    """분 m 의 다음 다음 분 시각(HHMMSS) — t_end 를 넘지 않게"""
    return min(int(hms((m + 2) * 60)), int(t_end))


def decide(t, h, l, ts, q, how, size, t_end, allow_short=True, stale=STALE_SIG, T=T_SIG, t_in=T_IN):
    """하루의 결정: (방향 +1/−1, 10:00 값, 들어갈 봉 번호, 나오는 시각 HHMMSS, 나오는 까닭) 또는 None(쉼).
    T·t_in = 결정 시각(하루 중 초)과 들어가는 시각(HHMMSS) — 비우면 10:00 · 10:01. how = 'close'(종가까지) · 'pull'(3번) · 'back'(7번). t·h·l = 그 종목의 하루 1분봉, ts·q = 선물 외국인 누적(하루 중 초, 계약)."""
    v0 = sig_at(ts, q, T, stale)
    if v0 is None or v0 == 0: return None
    side = 1 if v0 > 0 else -1
    if side < 0 and not allow_short: return None
    k0 = bisect_left(t, t_in)
    if k0 >= len(t) - 1: return None
    t_out, why = int(t_end), 'close'
    if how == 'pull':
        j = pull_bar(t, h, l, k0, side, size)
        if j is not None: t_out, why = out_after_bar(t, j, t_end), 'pull'
    elif how == 'back':
        m = back_minute(ts, q, side, size, v0, T // 60)
        if m is not None: t_out, why = out_after_minute(m, t_end), 'back'
    if t_out <= int(t[k0]): return None
    return side, v0, k0, t_out, why
