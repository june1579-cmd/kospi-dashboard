# 오늘의 장중 도달 확률표 — pre(06:50판, 장 전 — 2026-12-01 08:30판에서 이름·시각 변경) · post(09:10판, 시가와 장 초반 고가·저가 반영)(2026-11-26).
# pre : python reach/live.py --pre [--wait 40]   (야간선물이 아직 안 들어왔으면 git pull 하며 기다림, 끝내 없으면 간밤 미국으로 대체하고 표시)
# post: reach/flow.py 가 09:12:30 에 run_post(idx, fut) 호출 — KIS 실시간 시가·고가·저가 사용
import argparse, json, os, subprocess, sys, time
from datetime import date, datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.model import Dist, LEVELS, TARGETS, NAME, load

OUT = os.path.join(ROOT, 'docs', 'reach', 'data')
QS = (0.1, 0.5, 0.9)


def holidays():
    try: return set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8'))['holidays'])
    except Exception: return set()


def next_trading(d, hol):
    d = d + timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in hol: d += timedelta(days=1)
    return d


def prev_trading(d, hol):
    d = d - timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in hol: d -= timedelta(days=1)
    return d


def params():
    return json.load(open(os.path.join(ROOT, 'reach', 'out', 'params.json')))


def r1(v): return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), 4)


def seen_aci_a():
    """U-1221-4(2026-12-22 수리): 09:10판 그림자 칸 q_sa 에 쓰는 반대쪽 끝 보정 a — 전날 저녁 judge 가 적은 docs/judge/data/audit.json
    post_seen_aci.rows.up/dn.a_last(판 계산 때 파일에 있는 값만). 없거나 읽기 실패면 그 쪽은 비움(q_sa 를 적지 않음)"""
    try:
        rows = json.load(open(os.path.join(ROOT, 'docs', 'judge', 'data', 'audit.json'), encoding='utf-8'))['post_seen_aci']['rows']
        return {sd: float(rows[sd]['a_last']) for sd in ('up', 'dn') if rows.get(sd, {}).get('a_last') is not None}
    except Exception as e:
        print('09:10판 그림자 칸(q_sa) a 읽기 실패 — q_sa 안 적음', type(e).__name__, str(e)[:80], flush=True); return {}


def ladders(row, P, time, cond=None, sa=None):
    """row: 한 줄 DataFrame. cond: {(inst,ref,side): 이미 찍은 값(%)} — 장 초반에 이미 닿은 칸은 100%, 그 위는 조건부 확률
    sa: {side: a} — 주면 S_c_up·S_c_dn 에 그림자 칸 q_sa(J-1217-J1 꼴 80% 범위 [아래 끝, 가운데, 위 끝])를 더함(U-1221-4, 09:10판만). q·p 는 그대로"""
    out = {}
    for inst, ref, side in TARGETS:
        key = f'{time}_{inst}_{side}_{ref}'
        if key not in P['models']: continue
        m = Dist.from_params(P['models'][key]); p = m.ladder(row, side, LEVELS)[0]
        mu, s = m.loc_scale(row); q = {str(qq): r1(mu[0] + s[0] * np.interp(qq, np.linspace(0.0005, 0.9995, 2000), m.z)) for qq in QS}
        seen = (cond or {}).get((inst, ref, side))
        if seen is not None and not np.isnan(seen):
            x = seen if side == 'up' else -seen                       # 이미 닿은 폭(양수, 반대 방향이면 음수)
            if x > 0:
                p_seen = m.ladder(row, side, [x])[0][0]
                p = np.where(LEVELS <= x + 1e-9, 1.0, np.minimum(1.0, p / max(p_seen, 1e-6)))
        out[f'{inst}_{ref}_{side}'] = dict(p=[round(float(v) * 100, 1) for v in p], q=q, seen=r1(seen), foreign=P['models'][key].get('foreign', False))
        # U-1221-4(2026-12-22 수리, 검증단 J-1217-J1 그림자 시험): 본 값 쪽 끝 = seen, 반대쪽 끝 = loc + s × z 분위수(1 − a/2 · 저가는 a/2), 본 값을 넘지 않게.
        #   a 는 judge/audit.py 와 같게 0.01~0.98 로 묶음. seen 이 없으면 적지 않음. 화면·카톡·q·p 는 이 칸을 쓰지 않음
        if sa and inst == 'S' and ref == 'c' and side in sa and seen is not None and not np.isnan(seen):
            aa = min(0.98, max(0.01, sa[side])); zq = lambda u: float(mu[0] + s[0] * np.interp(u, np.linspace(0.0005, 0.9995, 2000), m.z))
            if side == 'up': q_sa = [seen, max(zq(0.5), seen), max(zq(1 - aa / 2), seen)]
            else: q_sa = [min(zq(aa / 2), seen), min(zq(0.5), seen), seen]
            out[f'{inst}_{ref}_{side}']['q_sa'] = [r1(v) for v in q_sa]
    return out


def night_from_kis(t, fc):
    """장 전 야간선물 종가: KIS 1분봉(시장 CM)에서 t 저녁 세션의 마지막 봉(06:00). 키가 없거나 실패하면 None"""
    try:
        from reach.kis import KIS, front_code, pick
        k = KIS(gap=0.45)
        if not k.ok() or not fc: return None, '키 없음'
        code, _ = front_code(date.fromisoformat(t) + timedelta(days=1))
        d1 = (date.fromisoformat(t) + timedelta(days=1)).strftime('%Y%m%d')
        t1 = time.time()
        r = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice', 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60',
                  'FID_PW_DATA_INCU_YN': 'Y', 'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d1, 'FID_INPUT_HOUR_1': '060000'})
        allr = r.get('output2') or []; s1 = time.time() - t1
        rows = [x for x in allr if x.get('stck_bsop_date') == t.replace('-', '')]
        if not rows:   # 요청 방식 둘째: 세션 날짜 t, 시각 300000(24시 넘는 표기)
            t2 = time.time()
            r2 = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice', 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60',
                       'FID_PW_DATA_INCU_YN': 'Y', 'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': t.replace('-', ''), 'FID_INPUT_HOUR_1': '300000'})
            all2 = r2.get('output2') or []; s2 = time.time() - t2; rows = [x for x in all2 if x.get('stck_bsop_date') == t.replace('-', '')]
            if not rows:
                seen = sorted({(x.get('stck_bsop_date'), x.get('stck_cntg_hour')) for x in allr + all2})
                # 2026-12-21 업그레이드 요청 U-1221-1 ②: 두 요청이 모두 빈 응답이면 KIS 가 준 rt_cd·msg_cd·msg1 과 걸린 초를 덧붙인다(12/21 06:34~06:43 빈 응답 3번 — 까닭이 남지 않았음). 값·식·기다림 그대로
                rc = (lambda x, sec: f"{x.get('rt_cd', '')}/{x.get('msg_cd', '')}/{str(x.get('msg1', '')).strip()[:28]} {sec:.1f}초")
                tail = f" · 응답 ①{rc(r, s1)} ②{rc(r2, s2)}" if not allr and not all2 else ''
                return None, f"KIS 야간 봉 없음({code}, 받은 {len(allr)}+{len(all2)}개 {seen[:1]}~{seen[-1:]}){tail}"[:160]
        last = max(rows, key=lambda x: x.get('stck_cntg_hour'))
        if last.get('stck_cntg_hour') < '295500': return None, f"야간 세션이 아직 안 끝남(마지막 {last.get('stck_cntg_hour')})"
        c = pick(last, 'prpr'); base, note = fc, ''
        if code != front_code(date.fromisoformat(t))[0]:
            # 2026-12-13: 만기일(분기 둘째 목요일) 저녁장은 다음 월물인데 fc 는 만기된 월물의 주간 종가라 기준이 어긋났다
            # (12/10 저녁장: 3월물 795.10 ÷ 12월물 827.25 → −3.89%, 맞는 값은 3월물 주간 종가 819.05 기준 −2.92% — kis/night.py 와 같은 정의).
            # 같은 월물의 그날 주간 종가(일봉, 시장 F)를 기준으로 쓴다. 못 받으면 계산하지 않는다(저장소 08:2x 수집값을 기다림).
            d0 = t.replace('-', '')
            r3 = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-daily-fuopchartprice', 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code,
                       'FID_INPUT_DATE_1': d0, 'FID_INPUT_DATE_2': d0, 'FID_PERIOD_DIV_CODE': 'D'})
            dc = [x for x in (r3.get('output2') or []) if x.get('stck_bsop_date') == d0]
            base = pick(dc[0], 'prpr') if dc else None
            if not base: return None, f'만기일 저녁장({code})인데 같은 월물 주간 종가를 못 받음 — 저장소 값을 기다림'
            note = f' · 기준 = 같은 월물 주간 종가 {base}(만기일 월물 교체)'
        return (100 * (c / base - 1) if c else None), f'KIS 야간 1분봉({code}) 종가 {c}{note}'
    except Exception as e:
        return None, repr(e)[:80]


def kis_fill(day):
    """코스피200 일봉(KRX 이어받기·대시보드 수집)이 늦은 날: KIS 지수 현재가(장 전이면 그 전 장 값)·선물 1분봉으로 그날 시가·고가·저가·종가·선물 종가를 받아
    reach/out/kis_spot.csv 에 적는다(model.load 가 빈 날짜에만 씀). 성공하면 설명 문자열, 실패하면 None"""
    kst_now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
    if day >= kst_now.date().isoformat() and (kst_now.hour, kst_now.minute) < (15, 35):
        return None   # 2026-12-01 사고: 장 전에 '오늘' 줄을 채우면 KIS 가 전날 값을 줘 가짜 줄이 생김 → 장 마감(15:35) 뒤에만 오늘 줄을 채운다
    try:
        from reach.kis import KIS, index_now, fut_bars_today, front_code
        k = KIS(gap=0.45)
        if not k.ok(): return None
        i = index_now(k)
        if not i.get('ok') or not i.get('open'): return None
        code, _ = front_code(date.fromisoformat(day)); fb = fut_bars_today(k, code, d=date.fromisoformat(day))
        row = dict(date=day, 시가=i['open'], 고가=i['high'], 저가=i['low'], 종가=i['cur'], 날짜=day, fc=fb.get('cur') if fb.get('ok') else None)
        p = os.path.join(ROOT, 'reach', 'out', 'kis_spot.csv'); os.makedirs(os.path.dirname(p), exist_ok=True)
        old = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
        pd.concat([old, pd.DataFrame([row])]).drop_duplicates('date', keep='last').to_csv(p, index=False)
        return f"KIS 실시간 값으로 {day} 코스피200 시고저종({i['open']}/{i['high']}/{i['low']}/{i['cur']})·선물 종가({row['fc']}) 채움"
    except Exception as e:
        print('KIS 일봉 채우기 실패:', repr(e)[:120], flush=True); return None


def log(res, board):
    """날짜별 적중 분석용 기록: docs/reach/data/log/대상날짜_판.json(같은 날 다시 계산하면 덮어씀)"""
    d = os.path.join(OUT, 'log'); os.makedirs(d, exist_ok=True)
    keep = {k: res[k] for k in ('kind', 'label', 'built', 'for_date', 'status', 'ref_price', 'ladders', 'pm50') if k in res}
    for v in keep['ladders'].values(): v['p'] = v['p'][:60]                    # 0.1~6% 만 남겨 가볍게
    json.dump(keep, open(os.path.join(d, f"{res['for_date']}_{board}.json"), 'w', encoding='utf-8'), ensure_ascii=False)
    try:                                                   # 예측 그래프(08:00~20:00 경로)를 새 판에 맞춰 다시 그린다(2026-12-13) — 실패해도 판 계산에는 영향 없음
        from reach import path as _path; _path.draw()
    except Exception as e: print('예측 그래프 다시 그리기 실패(판 계산에는 영향 없음)', type(e).__name__, str(e)[:80], flush=True)


def fut_close(day):
    """그날 선물 종가(15:45 동시호가)를 실시간 중계의 마지막 글에서 읽는다 — 한국투자 조회 없음. 못 읽거나 그날 것이 아니면 None.
    2026-12-29: 확정 자료가 오기 전의 16:20판은 15:53 자동 갱신의 선물 값을 전날 종가로 썼는데, 그것은 동시호가 전 값이라 조금 달랐다(12/29 801.40 — 종가 802.45, 12/28 778.90 — 778.70)"""
    try:
        import urllib.request
        m = json.loads(urllib.request.urlopen(urllib.request.Request('https://kospi-rt-relay.june1579.workers.dev/last', headers={'User-Agent': 'reach-eve'}), timeout=8).read()) or {}
        f = (m.get('px') or {}).get('F') or {}; d = time.strftime('%Y-%m-%d', time.gmtime(m.get('ts', 0) / 1000 + 32400)); t = str(f.get('t') or '')
        return float(f['p']) if d == day and len(t) == 6 and '154500' <= t < '160000' and f.get('p') else None
    except Exception as e: print('선물 종가를 중계에서 못 읽음 — 예비 자료 그대로:', type(e).__name__, flush=True); return None


def run_eve(wait=0, deriv=None):
    """16:20판: 오늘 장 마감 직후 알 수 있는 값(오늘 종가·고가·저가·변동성)만으로 다음 거래일 도달 확률"""
    _k = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
    if (_k.hour, _k.minute) < (15, 35) or _k.hour >= 23:   # 2026-12-01 사고: 늦게 온 16:20 예약이 새벽 05:23 에 돌아 가짜 '오늘' 줄을 만들고 16:20판을 덮어씀
        print(f'16:20판은 장 마감 뒤(15:35~22:59 KST)에만 계산 — 지금 {_k:%H:%M}, 늦게 온 예약이라 건너뜀'); return None
    hol = holidays(); deriv = deriv or os.path.join(ROOT, '_deriv', 'deriv', 'data')
    today = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).date()
    t0 = time.time(); kis_note = None
    while True:
        D = load(deriv); last = D.index[-1]
        if last >= today.isoformat() or time.time() - t0 > wait * 60: break
        if today.weekday() >= 5 or today.isoformat() in hol: print(f'오늘({today})은 쉬는 날이라 기다릴 자료 없음 — {last} 자료로 계산', flush=True); break   # 2026-12-27: 12/25 휴장일에 오지 않을 자료를 25분씩 두 번 기다림
        if today.weekday() < 5 and today.isoformat() not in hol and kis_note is None:   # 기다리지 말고 KIS 로 바로 채움(정해진 시각에 나오도록)
            kis_note = kis_fill(today.isoformat()) or ''
            if kis_note: print(kis_note, flush=True); continue
        print(f'오늘 코스피200 자료 기다림 (마지막 {last})', flush=True); time.sleep(120)
        # 2026-12-27: 앞 단계(model.py)가 학습값 파일을 바꿔 둔 채라 받기가 늘 거절됨("You have unstaged changes" — 12/25 24번) → 자료가 와도 못 보고 25분 뒤 어제 자료로 계산할 뻔. 아래 06:50판 기다리기와 같은 꼴로 치워 두고 받음
        subprocess.run(['git', 'stash', '-q'], cwd=ROOT); subprocess.run(['git', 'pull', '-q', '--rebase'], cwd=ROOT); subprocess.run(['git', 'stash', 'pop', '-q'], cwd=ROOT)
    fx = fut_close(last) if last == today.isoformat() else None
    if fx and pd.notna(D.at[last, 'fc']) and 0 < abs(fx / D.at[last, 'fc'] - 1) < 0.02:       # 2% 넘게 다르면 다른 월물이거나 잘못 읽은 값 — 쓰지 않음
        was = D.at[last, 'fc']; D = load(deriv, fc={last: fx}); print(f'선물 종가 {was} → {D.at[last, "fc"]}(15:45 동시호가)', flush=True)
    for_date = next_trading(date.fromisoformat(last), hol); st = []
    if last < today.isoformat() and today.weekday() < 5 and today.isoformat() not in hol: st.append(f'오늘({today}) 장 자료가 아직 없어 {last} 자료로 계산')
    P = params(); row = D.iloc[[-1]].copy(); lad = ladders(row, P, 'eve')
    g = lambda c: r1(row[c].iloc[0]) if c in row else None
    res = dict(kind='eve', label='16:20판', built=(datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), for_date=for_date.isoformat(),
               base_date=last, status=st, notes=[x for x in [kis_note] if x], levels=[float(x) for x in LEVELS], ref_price={'S_c': g('c'), 'F_c': g('fc'), 'S_o': None, 'F_o': None},
               inputs={'오늘 코스피200(%)': g('own'), '20일 변동성(%)': g('rv20'), '20일 평균 하루 폭(%)': g('park20'), '오늘 종가': g('c'), '오늘 선물 종가': g('fc')},
               ladders=lad, params_fitted=P.get('fitted'))
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'eve.json'), 'w', encoding='utf-8'), ensure_ascii=False); log(res, 'eve')
    print('16:20판 저장', for_date, '· 상태', st or '정상', flush=True)
    from reach import hits
    hits.save(D)
    return res


def run_pre(wait=0, deriv=None):
    hol = holidays(); deriv = deriv or os.path.join(ROOT, '_deriv', 'deriv', 'data'); night_src = '코스피 대시보드 수집(한국투자 API·실패 시 KRX)'
    today = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).date()
    for_date = today if (today.weekday() < 5 and today.isoformat() not in hol) else next_trading(today, hol)
    t_exp = prev_trading(for_date, hol).isoformat()
    # 간밤 미국 일봉이 밀려 있으면 직접 받아 둔다(저장소 fo/data 는 커밋하지 않음 — 이 계산에만 씀)
    if subprocess.run([sys.executable, 'fo/us_due.py'], cwd=ROOT).returncode == 0:
        subprocess.run([sys.executable, 'fo/collect_us.py', 'px', 'vix'], cwd=ROOT)
    t0 = time.time(); kis_note = None
    while True:
        D = load(deriv); last = D.index[-1]
        if last < t_exp and kis_note is None:                                   # 전날 일봉이 아직 없으면 KIS 로(장 전 지수 현재가 = 전날 값)
            kis_note = kis_fill(t_exp) or ''
            if kis_note: print(kis_note, flush=True); continue
        night_ok = last == t_exp and not np.isnan(D['night'].iloc[-1])
        if night_ok or time.time() - t0 > wait * 60: break
        if last == t_exp and np.isnan(D['night'].iloc[-1]):                 # 야간선물: KIS 에서 직접(대시보드 08:23 수집보다 빠름)
            v, why = night_from_kis(last, D['fc'].iloc[-1]); print('야간선물 KIS:', v, why, flush=True)
            if v is not None:
                D.loc[last, 'night'] = v; night_src = why; break
        print(f'야간선물·전날 자료 기다림 (마지막 {last}, 야간 {D["night"].iloc[-1]})', flush=True); time.sleep(120)
        subprocess.run(['git', 'stash', '-q'], cwd=ROOT); subprocess.run(['git', 'pull', '-q', '--rebase'], cwd=ROOT); subprocess.run(['git', 'stash', 'pop', '-q'], cwd=ROOT)
    if last >= for_date.isoformat():                                   # 장 마감 뒤 손으로 돌린 경우: 다음 거래일 것
        for_date = next_trading(date.fromisoformat(last), hol); t_exp = last
    if os.environ.get('NIGHT_KIS_TEST'):
        v, why = night_from_kis(last, D['fc'].iloc[-1]); print(f"[시험] KIS 야간선물 {v} ({why}) vs 저장소 값 {D['night'].iloc[-1]}", flush=True)
    P = params(); row = D.iloc[[-1]].copy(); st = []
    if last != t_exp: st.append(f'전날({t_exp}) 자료가 아직 없어 {last} 자료로 계산')
    if np.isnan(row['night'].iloc[0]): st.append('야간선물 값이 없어 간밤 미국·VIX로 대신 계산'); night_src = '없음'
    us_dates = [d for d in pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'px.csv')).query("sym == 'spx'")['date'] if d >= last]
    if not us_dates and subprocess.run([sys.executable, 'fo/us_due.py'], cwd=ROOT).returncode == 0: st.append('간밤 미국 일봉을 받지 못함')
    elif not us_dates: st.append('간밤 미국 장이 열리지 않음(휴장) — 간밤 S&P500·VIX 없이 계산')
    # 빠진 입력은 모형이 학습 기간 중앙값으로 대신하므로 '정상'으로 두지 않고 적는다(2026-11-27 사용자 지적)
    miss = [nm for c, nm in (('own', '전날 코스피200'), ('rv20', '20일 변동성'), ('park20', '20일 평균 하루 폭'), ('us_on', '간밤 S&P500'), ('vix_on', '간밤 VIX'))
            if c in row and np.isnan(row[c].iloc[0])]
    DN = {'iv': '내재변동성', 'ivchg': '내재변동성 변화', 'ivrv': 'IV÷실현변동성', 'pcr': '풋콜비율', 'bdev': '베이시스 괴리', 'prog_na': '프로그램 비차익', 'prog_ar': '프로그램 차익', 'wall_c': '콜 벽 거리', 'wall_p': '풋 벽 거리'}
    used = {c for m in P['models'].values() for c in m.get('mu_cols', []) + m.get('sc_cols', []) if c in DN}       # 검증을 통과해 쓰는 일별 파생 자료만
    miss += [DN[c] for c in sorted(used) if c in row and np.isnan(row[c].iloc[0])]
    if miss: st.append('빠진 입력: ' + '·'.join(miss) + ' (과거 중앙값으로 대신)')
    lad = ladders(row, P, 'pre')
    g = lambda c: r1(row[c].iloc[0]) if c in row else None
    res = dict(kind='pre', label='06:50판', built=(datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), for_date=for_date.isoformat(), base_date=last,
               status=st, notes=[x for x in [kis_note] if x], levels=[float(x) for x in LEVELS], night_source=night_src,
               ref_price={'S_c': g('c'), 'F_c': g('fc'), 'S_o': None, 'F_o': None},
               inputs={'야간선물(%)': g('night'), '간밤 S&P500(%)': g('us_on'), '간밤 VIX 변화(%)': g('vix_on'), '전날 코스피200(%)': g('own'), '20일 변동성(%)': g('rv20'),
                       '20일 평균 하루 폭(%)': g('park20'), '외국인 전날 순매수(평소 대비)': g('f1'), '외국인 야간 순매수(평소 대비)': g('n1'), **{f'{DN[c]}(쓰는 중)': g(c) for c in sorted(used)}},
               features={c: g(c) for c in ('night', 'us_on', 'vix_on', 'own', 'rv20', 'park20', 'fpark20', 'f1', 'pnl1', 'n1', 'c', 'fc', 'iv', 'ivchg', 'ivrv', 'pcr', 'bdev', 'prog_na', 'prog_ar', 'wall_c', 'wall_p')},
               ladders=lad, params_fitted=P.get('fitted'))
    try:                                                                # 아침 NXT 프리마켓 예상(관찰 등급, reach/intra.py) — 실패해도 06:50판은 그대로 낸다
        from reach import intra
        res['extra'] = intra.pre_extra(res['features'])
    except Exception as e: print('NXT 덧붙이기 건너뜀:', repr(e)[:100], flush=True)
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'pre.json'), 'w', encoding='utf-8'), ensure_ascii=False); log(res, 'pre')
    print('06:50판 저장', for_date, '· 상태', st or '정상', flush=True)
    for kk in ('S_c_up', 'S_c_dn'):
        v = lad.get(kk)
        if v: print(' ', kk, '1%', v['p'][9], '2%', v['p'][19], '3%', v['p'][29], flush=True)
    return res


def run_post(idx, fut, fut_code=None, asof=None):
    pre = json.load(open(os.path.join(OUT, 'pre.json'), encoding='utf-8')); P = params()
    today = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).date().isoformat(); st = []
    if asof and asof[11:16] > '09:30': st.append(f'정해진 09:12 계산이 아닌 시험 계산({asof[11:16]} 기준 고가·저가)')
    if pre.get('for_date') != today: st.append(f"06:50판이 오늘 것이 아님({pre.get('for_date')}) — 그 입력으로 계산")
    f = pre['features']; row = pd.DataFrame([f])
    row['night'] = f.get('night'); s_prev = (idx or {}).get('prev') or f.get('c'); f_prev = (fut or {}).get('prev') or f.get('fc')
    pct = lambda a, b: 100 * (a / b - 1) if (a is not None and b) else np.nan
    so, sh, sl = (idx or {}).get('open'), (idx or {}).get('high'), (idx or {}).get('low')
    fo, fh, fl = (fut or {}).get('open'), (fut or {}).get('high'), (fut or {}).get('low')
    row['S_gap'] = pct(so, s_prev); row['F_gap'] = pct(fo, f_prev)
    if np.isnan(row['S_gap'].iloc[0]): st.append('현물 시가를 받지 못함')
    if np.isnan(row['F_gap'].iloc[0]): st.append('선물 시가를 받지 못함')
    cond = {('S', 'c', 'up'): pct(sh, s_prev), ('S', 'c', 'dn'): pct(sl, s_prev), ('S', 'o', 'up'): pct(sh, so), ('S', 'o', 'dn'): pct(sl, so),
            ('F', 'c', 'up'): pct(fh, f_prev), ('F', 'c', 'dn'): pct(fl, f_prev), ('F', 'o', 'up'): pct(fh, fo), ('F', 'o', 'dn'): pct(fl, fo)}
    lad = ladders(row, P, 'post', cond, sa=seen_aci_a())
    res = dict(kind='post', label='09:10판', built=(datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), asof=asof, for_date=today, status=st,
               levels=[float(x) for x in LEVELS], fut_code=fut_code,
               ref_price={'S_c': r1(s_prev), 'F_c': r1(f_prev), 'S_o': r1(so), 'F_o': r1(fo)},
               observed={'현물 시가': r1(so), '현물 고가(지금까지)': r1(sh), '현물 저가(지금까지)': r1(sl), '선물 시가(08:45)': r1(fo), '선물 고가(지금까지)': r1(fh), '선물 저가(지금까지)': r1(fl),
                         '현물 갭(%)': r1(row['S_gap'].iloc[0]), '선물 갭(%)': r1(row['F_gap'].iloc[0])},
               ladders=lad, params_fitted=P.get('fitted'))
    json.dump(res, open(os.path.join(OUT, 'post.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    if not st or all('시험 계산' not in x for x in st): log(res, 'post')
    print('09:10판 저장', today, '· 상태', st or '정상', flush=True)
    return res


RELAY = 'https://kospi-rt-relay.june1579.workers.dev'        # 실시간 중계(웹판이 읽는 곳) — /last = 마지막으로 보낸 글


def pm50_now(today, f=None, relay=RELAY):
    """08:50 직전 NXT 프리마켓 대형주 30종목 묶음의 등락(%) — 예측 그래프 08:50판(2026-12-28 사용자 승인)에만 쓴다.
    실시간 접속(reach/rt.py)이 이미 받고 있는 값을 읽기만 한다(한국투자 조회를 늘리지 않음): ① 같은 러너의 _ticks/pm.json ② 없으면(조회만 다른 러너로 넘어간 날 등) 중계의 마지막 글.
    그날 것이고 마지막 체결이 08:48 뒤인 값만 쓴다. 없으면 x=None 과 까닭 — 추정으로 채우지 않는다(그날은 08:50판 선을 그리지 않음).
    1분봉으로 만든 과거 값(학습에 쓰는 S0850)과 견줌: 2026-12-03~12-28 16일 차이 평균 0.014%p · 최대 0.043%p."""
    why = []
    def ok(v, d):
        if not isinstance(v, dict) or v.get('p') is None: return '값이 없음'
        if d != today: return f'오늘 값이 아님({d})'
        t = str(v.get('t') or '')
        return None if '084800' <= t <= '085959' else f'마지막 체결이 {t[:2]}:{t[2:4]} — 08:48 전에 끊김'
    try:
        v = json.load(open(f or os.path.join(ROOT, '_ticks', 'pm.json'), encoding='utf-8')); e = ok(v, v.get('d'))
        if not e: return dict(x=round(float(v['p']), 4), n=v.get('n'), t=v.get('t'), src='실시간 접속')
        why.append('실시간 접속: ' + e)
    except Exception as ex: why.append(f'실시간 접속: {type(ex).__name__}')
    try:
        import requests
        j = requests.get(relay + '/last', timeout=4).json() or {}; v = (j.get('px') or {}).get('N') or {}; e = ok(v, j.get('for_date'))
        if not e: return dict(x=round(float(v['p']), 4), n=v.get('n'), t=v.get('t'), src='중계')
        why.append('중계: ' + e)
    except Exception as ex: why.append(f'중계: {type(ex).__name__}')
    return dict(x=None, why='프리마켓 08:50 값을 받지 못함', detail=' · '.join(why))      # why = 화면에 보이는 글, detail = 기록용


def run_fo(fut, fut_code=None, asof=None, late=None, pm=None):
    """08:50판(2026-12-01): 06:50판 입력 + 선물 시가 갭(08:45 개장). 선물이 08:45~08:50 에 이미 닿은 칸은 100%.
    pm(2026-12-28) = 08:50 직전 프리마켓 묶음 값(pm50_now) — 이 판의 확률표에는 쓰지 않고, 예측 그래프의 08:50판 선(reach/path.py)에만 쓴다."""
    pre = json.load(open(os.path.join(OUT, 'pre.json'), encoding='utf-8')); P = params()
    today = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).date().isoformat(); st = [late] if late else []
    if pre.get('for_date') != today: st.append(f"06:50판이 오늘 것이 아님({pre.get('for_date')}) — 그 입력으로 계산")
    f = pre['features']; row = pd.DataFrame([f]); row['night'] = f.get('night'); f_prev = (fut or {}).get('prev') or f.get('fc')
    pct = lambda a, b: 100 * (a / b - 1) if (a is not None and b) else np.nan
    fo, fh, fl = (fut or {}).get('open'), (fut or {}).get('high'), (fut or {}).get('low'); row['F_gap'] = pct(fo, f_prev)
    if np.isnan(row['F_gap'].iloc[0]): st.append('선물 시가를 받지 못함')
    cond = {('F', 'c', 'up'): pct(fh, f_prev), ('F', 'c', 'dn'): pct(fl, f_prev), ('F', 'o', 'up'): pct(fh, fo), ('F', 'o', 'dn'): pct(fl, fo)}
    lad = ladders(row, P, 'fo', cond)
    if not lad: st.append('08:50판 모형이 아직 없음(검증 계산 뒤 생김)')
    res = dict(kind='fo', label='08:50판', built=(datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), asof=asof, for_date=today, status=st,
               levels=[float(x) for x in LEVELS], fut_code=fut_code, ref_price={'S_c': r1(f.get('c')), 'F_c': r1(f_prev), 'S_o': None, 'F_o': r1(fo)},
               observed={'선물 시가(08:45)': r1(fo), '선물 고가(지금까지)': r1(fh), '선물 저가(지금까지)': r1(fl), '선물 갭(%)': r1(row['F_gap'].iloc[0]), '야간선물(%)': r1(f.get('night')),
                         '간밤 S&P500(%)': r1(f.get('us_on')), '20일 평균 하루 폭(%)': r1(f.get('park20'))},
               ladders=lad, extra=[], params_fitted=P.get('fitted'), note='06:50판 입력에 선물 시가 갭(08:45 개장)을 더한 판입니다. 현물 시가 기준 칸은 현물이 열리기 전이라 가격이 비어 있습니다.')
    if pm: res['pm50'] = pm; print('08:50 프리마켓 묶음(예측 그래프용):', pm, flush=True)
    json.dump(res, open(os.path.join(OUT, 'b0850.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    if not any('시험' in x for x in st): log(res, 'b0850')
    print('08:50판 저장', today, '· 상태', st or '정상', flush=True)
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--pre', action='store_true'); ap.add_argument('--eve', action='store_true'); ap.add_argument('--wait', type=float, default=0); ap.add_argument('--deriv', default=None)
    a = ap.parse_args()
    if a.pre: run_pre(a.wait, a.deriv)
    if a.eve: run_eve(a.wait, a.deriv)
