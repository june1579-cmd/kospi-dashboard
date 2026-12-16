#!/usr/bin/env python3
"""테마 강세 — 실시간 수집·계산·중계(2026-12-03 사용자 요청 "매일 테마별 강세를 실시간으로 분석·표시, 몇 시까지 이어지는지, 어떤 테마가 오르면 어떤 테마가 약한지").

평일 08:00 ~ 20:00 동안 한국투자 '여러 종목 시세'(30종목씩, 통합 시세 UN = KRX + 넥스트레이드)로 보통주·우선주 전 종목(약 2,650개)을 한 바퀴(약 40초) 돌며 받아
테마(네이버 테마)·업종(KRX 지수업종)별 강세 점수를 계산(theme/core.py)하고 실시간 중계(rtrelay/, 채널 theme)로 보낸다. 조회만 하고 주문은 하지 않는다. KRX·금투협에 로그인하지 않는다.
  · 수급: 업종 = 업종별 투자자(09:00~15:40, 약 3분마다), 테마 = 외국인·기관 가집계 상위 종목(약 2분마다, 받은 종목만 — 가집계는 거래소가 하루 몇 번만 고친다)
  · 보내는 글: tick(한 바퀴마다 — 묶음별 지표·점수·판정·강세 시작 시각·유지 확률) · series(1분마다 — 5분 눈금 점수 추이와 오늘의 강세 구간) · carry(다음 작업이 이어받을 것)
  · 저장(--out): 날짜_grp5.csv(5분 눈금 묶음 지표) · 날짜_pred.csv(그 시각에 낸 유지 확률 — 나중에 채점) · 날짜_eod.csv(15:40 KRX 종가·거래대금) → 워크플로가 theme-data 가지에 올린다
개장 전(~09:00)에는 '이 수집기가 처음 본 값에서 거래대금이 바뀐 종목'만 센다(전날 값이 남아 있는 종목을 빼려는 것). 받지 못한 값은 비운다(추정으로 채우지 않음).

  python theme/rt.py --until 12:00 [--td _td] [--out _out]
  python theme/rt.py --once                 한 바퀴만 돌고 요약을 찍음(시험)
"""
import argparse, csv, gzip, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'theme'))
import core
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'
G5 = ['t', 'gid', 'n', 'ret', 'breadth', 'value', 'share', 'conc', 'flow', 'score', 'state']
PR = ['t', 'gid', 'layer', 'dur', 'n', 'band', 'p30', 'p60', 'pend', 'med', 'end']


def fnum(v):
    try: return float(str(v).replace(',', ''))
    except Exception: return None


def sess_of(n):
    hm = n.hour * 60 + n.minute
    if hm < 8 * 60: return 'wait'
    if hm < 9 * 60: return 'pre'           # 넥스트레이드 프리마켓(08:00~08:50) + KRX 동시호가
    if hm < 15 * 60 + 30: return 'reg'
    if hm < 20 * 60: return 'after'        # KRX 종가·시간외 + 넥스트레이드 애프터마켓
    return 'done'


def quotes(k, codes, mkt='UN', early=None, n_early=0):
    """여러 종목 시세 → {코드: (현재가, 기준가, 누적 거래대금 원)} 와 실패한 호출 수.
    early 가 있으면 앞쪽 n_early 종목을 받은 바로 그때 early(그때까지 받은 값)을 한 번 부른다(태양·그림자 lead 용, 2026-12-07 — 실패해도 조회는 이어진다)"""
    out = {}; bad = 0; fired = early is None
    for i in range(0, len(codes), 30):
        if not fired and i >= n_early:
            fired = True
            try: early(out)
            except Exception: pass
        p = {}
        for j, c in enumerate(codes[i:i + 30], 1): p[f'FID_COND_MRKT_DIV_CODE_{j}'] = mkt; p[f'FID_INPUT_ISCD_{j}'] = c
        r = k.get(Q + 'intstock-multprice', 'FHKST11300006', p, tries=3)
        if r.get('rt_cd') != '0': bad += 1; continue
        for o in r.get('output') or []:
            c = o.get('inter_shrn_iscd'); pr = fnum(o.get('inter2_prpr')); sd = fnum(o.get('inter2_sdpr')); v = fnum(o.get('acml_tr_pbmn'))
            if c and pr and sd: out[c] = (pr, sd, v or 0.0)
    return out, bad


def gajip(k, detail=None):
    """외국인·기관 가집계 상위(코스피·코스닥 × 외국인·기관 × 순매수·순매도 상위 30) → {코드: 외국인+기관 순매수 억원}
    detail 이 있으면 {코드: (외국인, 기관) 억원} 도 채운다(종목 패턴 stockpat/hook.py 용, 2026-12-09 — 호출은 그대로)"""
    out = {}; ok = 0
    for mk in ('0001', '1001'):
        for etc in ('1', '2'):
            for srt in ('0', '1'):
                r = k.get(Q + 'foreign-institution-total', 'FHPTJ04400000', {'FID_COND_MRKT_DIV_CODE': 'V', 'FID_COND_SCR_DIV_CODE': '16449', 'FID_INPUT_ISCD': mk, 'FID_DIV_CLS_CODE': '1',
                                                                             'FID_RANK_SORT_CLS_CODE': srt, 'FID_ETC_CLS_CODE': etc}, tries=2)
                if r.get('rt_cd') != '0': continue
                ok += 1
                for o in r.get('output') or []:
                    c = o.get('mksc_shrn_iscd'); f = fnum(o.get('frgn_ntby_tr_pbmn')); g = fnum(o.get('orgn_ntby_tr_pbmn'))
                    if c and f is not None and g is not None:
                        out[c] = round((f + g) / 100, 1)
                        if detail is not None: detail[c] = (round(f / 100, 1), round(g / 100, 1))
    return (out if ok else None)


def sector_inv(k, sectors):
    """업종별 투자자 → {업종 id: 외국인+기관 순매수 억원}. 거래가 없으면(장 전) 비움"""
    out = {}
    for s in sectors:
        r = k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': 'KSP' if s['mk'] == 'K' else 'KSQ', 'FID_INPUT_ISCD_2': s['code']}, tries=2)
        o = r.get('output') or {}
        o = (o[0] if o else {}) if isinstance(o, list) else o
        f = fnum(o.get('frgn_ntby_tr_pbmn')); g = fnum(o.get('orgn_ntby_tr_pbmn'))
        gross = sum(abs(fnum(o.get(f'{x}_{y}_tr_pbmn')) or 0) for x in ('frgn', 'prsn', 'orgn') for y in ('seln', 'shnu'))
        if f is not None and g is not None and gross > 0: out[s['id']] = round((f + g) / 100, 1)
    return out


def merge(src, dst, keys):
    """날짜 파일 합치기(csv·csv.gz): 같은 키의 줄은 새 것(src)이 이긴다"""
    op = lambda p, m: gzip.open(p, m + 't', newline='', encoding='utf-8') if p.endswith('.gz') else open(p, m, newline='', encoding='utf-8')
    A = {}; cols = []
    for p in (dst, src):
        if not os.path.exists(p): continue
        with op(p, 'r') as f:
            rd = csv.DictReader(f); cols = cols if len(cols) >= len(rd.fieldnames or []) else list(rd.fieldnames)
            for r in rd: A[tuple(r.get(k) for k in keys)] = r
    if not A: return
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    with op(dst, 'w') as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        for kk in sorted(A): w.writerow(A[kk])
    print('합침', len(A), '줄 →', dst)


def rget(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'theme-rt'}), timeout=15).read().decode())


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='20:02'); ap.add_argument('--td', default=''); ap.add_argument('--out', default=''); ap.add_argument('--once', action='store_true')
    ap.add_argument('--gap', type=float, default=0.33); ap.add_argument('--period', type=float, default=40.0); ap.add_argument('--merge', nargs=3, metavar=('SRC', 'DST', 'KEYS')); a = ap.parse_args()
    if a.merge: return merge(a.merge[0], a.merge[1], a.merge[2].split(','))
    from reach.kis import KIS
    n0 = now(); today = n0.strftime('%Y-%m-%d')
    try: hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: hol = []
    hol = {(h if isinstance(h, str) else h.get('date', '')) for h in hol}
    if not a.once and (n0.weekday() >= 5 or today in hol): print('거래일이 아님 — 끝', today); return
    k = KIS(gap=a.gap)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return
    M, G = core.load_map(); codes = sorted(M['stocks'], key=lambda c: -M['stocks'][c][3]); layer = {g[0]: g[1] for g in G}; members = {g[0]: g[3] for g in G}
    # 태양·그림자(lead, 2026-12-07): 그 대상 종목(300)을 한 바퀴의 맨 앞에서 받고, 받자마자 중계 leadpx 채널로도 보낸다. 한국투자 호출은 늘지 않고, 실패해도 테마 강세는 그대로 돈다
    lead_hook = None; n_lead = 0
    try:
        from lead import hook as lead_hook
        codes, n_lead = lead_hook.order(codes)
    except Exception as e: lead_hook = None; n_lead = 0; print('lead 고리 없음(테마 강세는 그대로):', type(e).__name__, flush=True)
    # 종목 패턴(stockpat, 2026-12-09): 한 바퀴를 다 받은 뒤 그 대상 종목 값과 가집계를 중계 spatpx 채널로도 보낸다. 한국투자 호출은 늘지 않고, 실패해도 테마 강세는 그대로 돈다
    sp_hook = None; GJD = {}
    try:
        from stockpat import hook as sp_hook
    except Exception as e: sp_hook = None; print('종목 패턴 고리 없음(테마 강세는 그대로):', type(e).__name__, flush=True)
    try: BASE = json.load(open(os.path.join(ROOT, 'theme', 'data', 'base.json'), encoding='utf-8'))
    except Exception: BASE = {}
    base = BASE.get('share') or None
    try: surv = core.Survival((json.load(open(os.path.join(ROOT, 'docs', 'theme', 'data', 'theme.json'), encoding='utf-8')).get('surv') or {}).get('table'))
    except Exception: surv = core.Survival({})
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    # 2026-12-05 업그레이드 요청 U-1205-1: 끝 시각 3분 뒤에도 살아 있으면 모든 스레드의 멈춘 자리를 찍고 종료 코드 1로 끝냄(cancelled 대신 failure → 감시가 봄)
    if not a.once:
        import faulthandler; faulthandler.dump_traceback_later(max(60, (end - now()).total_seconds()) + 180, exit=True)
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY')

    # ── 이어받기: 오늘 앞 작업이 남긴 5분 눈금 기록(theme-data 가지) → 없으면 중계의 carry ──
    T5 = []; SC = {}; ST = {}                 # 5분 눈금 시각(분) · 묶음별 점수 · 판정
    since = {}; last_strong = {}; EP = {}     # 강세 시작·마지막 강세 시각(분) · 오늘의 강세 구간 {묶음: [[시작, 끝], ...]}
    rows5 = []; rowsP = []
    def from_rows(rs):
        ts = sorted({r['t'] for r in rs}); T5[:] = [core.hm2min(t) for t in ts]; ix = {t: i for i, t in enumerate(ts)}
        for r in rs:
            g = r['gid']; i = ix[r['t']]
            SC.setdefault(g, [None] * len(ts))[i] = fnum(r.get('score')); ST.setdefault(g, [0] * len(ts))[i] = int(fnum(r.get('state')) or 0)
        for g in ST:
            ep = core.episodes(T5, ST[g])
            if ep: EP[g] = [list(e) for e in ep]; last_strong[g] = ep[-1][1]; since[g] = ep[-1][0]
    if a.td:
        p = os.path.join(a.td, 'grp5', today + '.csv.gz')
        if os.path.exists(p):
            with gzip.open(p, 'rt', encoding='utf-8') as f: rows5 = list(csv.DictReader(f))
            from_rows(rows5); print('가지에 저장된 오늘 5분 기록', len(T5), '눈금 이어받음', flush=True)
        p = os.path.join(a.td, 'pred', today + '.csv.gz')
        if os.path.exists(p):
            with gzip.open(p, 'rt', encoding='utf-8') as f: rowsP = list(csv.DictReader(f))
    if relay and not a.once:
        try:
            cj = (rget(relay + '/last?ch=theme').get('carry') or {})
            if cj.get('date') == today and len(cj.get('t5') or []) > len(T5):
                T5[:] = cj['t5']; SC.clear(); ST.clear(); EP.clear(); since.clear(); last_strong.clear()
                for g, s in (cj.get('sc') or {}).items(): SC[g] = s
                for g, s in (cj.get('st') or {}).items(): ST[g] = s
                for g in ST:
                    ep = core.episodes(T5, ST[g])
                    if ep: EP[g] = [list(e) for e in ep]; last_strong[g] = ep[-1][1]; since[g] = ep[-1][0]
                print('중계의 carry', len(T5), '눈금 이어받음', flush=True)
        except Exception as e: print('carry 읽기 실패(새로 시작):', type(e).__name__, flush=True)

    ws = None; sent = 0
    def send(m):
        nonlocal ws, sent
        if not (relay and rkey): return
        try:
            if ws is None:
                from websockets.sync.client import connect
                ws = connect(relay.replace('https://', 'wss://') + '/pub?ch=theme', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10, max_size=None)
            s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
            if len(s) > 195000: print('글이 너무 큼 —', m.get('type'), len(s), flush=True); return
            ws.send(s); sent += 1
            if sent in (1, 5) or sent % 200 == 0: print('중계로 보냄', sent, '번째', now().strftime('%H:%M:%S'), m.get('type'), len(s), '자', flush=True)
        except Exception as e:
            print('중계 전송 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:80], flush=True)
            try: ws and ws.close()
            except Exception: pass
            ws = None

    first = None                              # 개장 전 기준: 이 수집기가 처음 본 누적 거래대금
    fl_t = 0.0; fl = None; fl_at = None; sv_t = 0.0; sv = {}; sv_at = None
    hist = []                                 # (분, {묶음: 점수}) 최근 35분 — 30분 전과 견주기
    cyc = []; t_series = 0.0; eod_done = False; last5 = T5[-1] if T5 else None; fails = 0; n_cycle = 0
    obs0 = T5[0] if T5 else None             # 오늘 처음 값을 본 시각(분) — 이때부터 강세였던 묶음은 '그 전부터'일 수 있다
    r1 = lambda v, d=2: None if v is None else round(v, d)
    print('테마 강세 실시간 시작', today, n0.strftime('%H:%M'), '→', end.strftime('%H:%M'), '· 종목', len(codes), '· 묶음', len(G), '· 평소 비중', '있음' if base else '없음',
          '· 유지 확률 표', '있음' if surv.t else '없음(쌓이는 중)', flush=True)
    while True:
        n = now(); ss = sess_of(n); t0 = time.time()
        if not a.once and (n >= end or ss == 'done'): break
        if ss == 'wait' and not a.once:
            if first is None and n.hour == 7 and n.minute >= 55:      # 개장 전 기준값(전날 값이 남아 있는지 가리려고 08:00 전에 한 번 받아 둔다)
                try:
                    q0, _ = quotes(k, codes)
                    if len(q0) > 0.7 * len(codes): first = {c: v[2] for c, v in q0.items()}; print('개장 전 기준값', len(first), '종목 · 거래대금이 남아 있는 종목', sum(1 for v in first.values() if v > 0), flush=True)
                except Exception as e: print('개장 전 기준값 실패', type(e).__name__, flush=True)
            time.sleep(min(20, max(1, (n.replace(hour=8, minute=0, second=0) - n).total_seconds()))); continue
        try:
            ev = (lambda o, _t=t0: lead_hook.push(o, _t, today)) if (lead_hook is not None and n_lead and ss == 'reg' and not a.once) else None
            q, bad = quotes(k, codes, early=ev, n_early=n_lead)
            if len(q) < 0.7 * len(codes): raise RuntimeError(f'시세 {len(q)}/{len(codes)}개뿐(실패한 호출 {bad})')
            if sp_hook is not None and not a.once:
                try: sp_hook.push(q, GJD, fl_at, t0, today, ss)
                except Exception: pass
            if first is None: first = {c: v[2] for c, v in q.items()}
            if ss == 'pre': snap = {c: (100.0 * (v[0] / v[1] - 1), v[2]) for c, v in q.items() if v[2] > 0 and (first.get(c, 0) == 0 or v[2] != first.get(c))}
            else: snap = {c: (100.0 * (v[0] / v[1] - 1), v[2]) for c, v in q.items() if v[2] > 0}
            if (ss in ('reg', 'after') or a.once) and time.time() - fl_t >= 120:
                fl_t = time.time(); gjd = {}; x = gajip(k, gjd)
                if x is not None: fl = x; fl_at = now().strftime('%H:%M:%S'); GJD = gjd
            if ((ss == 'reg' or (ss == 'after' and n.hour * 60 + n.minute < 15 * 60 + 45)) or a.once) and time.time() - sv_t >= 170:
                sv_t = time.time(); x = sector_inv(k, M['sectors'])
                if x: sv = x; sv_at = now().strftime('%H:%M:%S')
            flow = {}
            if fl:
                for gid, cs in members.items():
                    if layer[gid] != 'T': continue
                    hit = [fl[c] for c in cs if c in fl]
                    if hit: flow[gid] = (round(sum(hit), 1), len(hit))
            for gid, v in sv.items(): flow[gid] = (v, None)
            # 개장 전에는 넥스트레이드 종목만 거래돼 '시장 비중'의 분모가 달라진다 — 하루 기준 평소 비중과 견줄 수 없으므로 쏠림을 비운다(2026-12-04)
            mkt, rows = core.compute(snap, G, base=(None if ss == 'pre' else base), flow=flow)
            fails = 0
        except Exception as e:
            fails += 1
            if fails in (1, 5) or fails % 30 == 0: print('조회 실패', fails, '번', type(e).__name__, str(e)[:100], n.strftime('%H:%M:%S'), flush=True)
            if a.once: raise
            time.sleep(10); continue
        n = now(); mn = n.hour * 60 + n.minute; n_cycle += 1
        if obs0 is None: obs0 = mn
        cyc = (cyc + [time.time() - t0])[-30:]
        sess_end = core.sess_end_of(mn)
        # ── 강세 구간 이어가기 · 유지 확률 ──
        for gid, r in rows.items():
            if r['state'] == 2:
                if gid not in last_strong or mn - last_strong[gid] > core.GAP_MIN:
                    since[gid] = mn; EP.setdefault(gid, []).append([mn, mn])
                else: EP[gid][-1][1] = mn
                last_strong[gid] = mn
        prev = None
        for t, s in hist:
            if mn - t >= 30: prev = s
        hist.append((mn, {g: r['score'] for g, r in rows.items()})); hist = [(t, s) for t, s in hist if mn - t <= 36]
        out = []
        for gid, r in rows.items():
            pred = None
            if r['state'] == 2 and gid in since: pred = surv.look(r['layer'], mn, mn - since[gid], sess_end, r['score'])
            r['pred'] = pred; r['since'] = since.get(gid) if r['state'] == 2 else None
            d30 = None if (prev is None or prev.get(gid) is None or r['score'] is None) else round(r['score'] - prev[gid], 1)
            out.append([gid, r['n'], r1(r['ret']), r1(r['breadth'], 0), r1(r['value'], 0), r1(r['share'], 3), r1(r['conc']), r1(r['flow']), r1(r['flow_eok'], 0), r['flow_n'], r1(r['score'], 1), r['state'],
                        None if r['since'] is None else core.min2hm(r['since']), d30, r['lead'],
                        None if not pred else [pred['p30'], pred['p60'], pred['pend'], pred['end'], pred['n']]])
        tick = {'type': 'tick', 'date': today, 'at': n.strftime('%H:%M:%S'), 'sess': ss, 'cyc': round(sorted(cyc)[len(cyc) // 2], 1), 'bad': bad, 'mkt': mkt, 'sess_end': core.min2hm(sess_end),
                'flow_at': fl_at, 'sec_at': sv_at, 'from': core.min2hm(obs0), 'map_asof': M.get('theme_asof'), 'base_asof': BASE.get('asof'),
                'cols': ['gid', 'n', 'ret', 'breadth', 'value', 'share', 'conc', 'flow', 'flow_eok', 'flow_n', 'score', 'state', 'since', 'd30', 'lead', 'pred'], 'rows': out}
        send(tick)
        if a.once:
            nm = {g[0]: g[2] for g in G}
            print('시장', mkt, '· 한 바퀴', round(cyc[-1], 1), '초 · 실패한 호출', bad, '· 호출', k.calls, '· 한도·오류', k.errors, '· 가집계 종목', len(fl or {}), '· 업종 투자자', len(sv))
            for L in ('T', 'S'):
                top = sorted((r for r in out if layer[r[0]] == L and r[10] is not None), key=lambda r: -r[10])
                for r in top[:8] + top[-3:]: print(' ', L, nm[r[0]], '점수', r[10], '등락', r[2], '오른 비율', r[3], '대금', r[4], '쏠림', r[6], '수급', r[7], r[8], r[9], '판정', r[11], [M['stocks'][c][0] for c in r[14]])
            print('tick 글 크기', len(json.dumps(tick, ensure_ascii=False, separators=(',', ':'))), '자'); return
        # ── 5분 눈금: 기록 + 그 시각의 유지 확률 ──
        g5 = mn - mn % 5
        if last5 is None or g5 > last5:
            last5 = g5; hm = core.min2hm(g5); T5.append(g5)
            for gid in set(list(SC) + list(rows)):
                r = rows.get(gid)
                SC.setdefault(gid, [None] * (len(T5) - 1)).append(None if r is None else r1(r['score'], 1)); ST.setdefault(gid, [0] * (len(T5) - 1)).append(0 if r is None else r['state'])
            for gid, r in rows.items():
                rows5.append({'t': hm, 'gid': gid, 'n': r['n'], 'ret': r1(r['ret'], 3), 'breadth': r1(r['breadth'], 1), 'value': r1(r['value'], 1), 'share': r1(r['share'], 4), 'conc': r1(r['conc'], 3),
                              'flow': r1(r['flow'], 3), 'score': r1(r['score'], 1), 'state': r['state']})
                p = r.get('pred')
                if p: rowsP.append({'t': hm, 'gid': gid, 'layer': r['layer'], 'dur': mn - since[gid], 'n': p['n'], 'band': p['band'], 'p30': p['p30'], 'p60': p['p60'], 'pend': p['pend'], 'med': p['med'], 'end': p['end']})
            if a.out:
                os.makedirs(a.out, exist_ok=True)
                for nm_, cols, rs in (('grp5', G5, rows5), ('pred', PR, rowsP)):
                    with gzip.open(os.path.join(a.out, f'{today}_{nm_}.csv.gz'), 'wt', newline='', encoding='utf-8') as f:
                        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rs)
        # ── 15:40 KRX 종가·거래대금(하루 기록 — 평소 비중·일별 관계 계산용) ──
        if not eod_done and mn >= 15 * 60 + 40 and a.out:
            try:
                qj, b2 = quotes(k, codes, 'J')
                if len(qj) > 0.9 * len(codes):
                    with open(os.path.join(a.out, today + '_eod.csv'), 'w', newline='', encoding='utf-8') as f:
                        w = csv.writer(f); w.writerow(['date', 'code', 'close', 'base', 'value'])
                        for c in sorted(qj): w.writerow([today, c, int(qj[c][0]), int(qj[c][1]), int(qj[c][2])])
                    eod_done = True; print('KRX 종가 기록', len(qj), '종목', n.strftime('%H:%M:%S'), flush=True)
            except Exception as e: print('KRX 종가 기록 실패', type(e).__name__, str(e)[:80], flush=True)
        # ── 1분마다: 점수 추이(강세·약세였던 묶음만) + 오늘의 강세 구간 + 이어받을 것 ──
        if time.time() - t_series >= 60 and T5:
            t_series = time.time()
            keep = set(EP)
            cur = sorted(rows.items(), key=lambda kv: -(kv[1]['score'] or 0))
            for L in ('T', 'S'):
                ids = [g for g, r in cur if r['layer'] == L]; keep |= set(ids[:12]) | set(ids[-6:])
            keep = [g for g in keep if g in SC][:140]
            send({'type': 'series', 'date': today, 'at': n.strftime('%H:%M:%S'), 't5': T5, 'sc': {g: SC[g] for g in keep}, 'ep': EP})
            st_s = {g: s for g, s in ST.items() if any(s)}
            send({'type': 'carry', 'date': today, 't5': T5, 'st': st_s, 'sc': {g: SC[g] for g in keep}})
        if n_cycle in (1, 3) or n_cycle % 60 == 0:
            ns = sum(1 for r in rows.values() if r['state'] == 2)
            print(n.strftime('%H:%M:%S'), ss, '· 종목', mkt['n'], '· 시장 평균', mkt['ret'], '% · 강세 묶음', ns, '· 한 바퀴', round(cyc[-1], 1), '초 · 호출', k.calls, '· 한도·오류', k.errors, flush=True)
        left = a.period - (time.time() - t0)
        # 2026-12-16 연구소 실험(lab/20261216-theme-eod-tick): 애프터마켓 마지막(20:00) 5분 눈금이 바퀴가 떨어지는 자리에 따라 빠짐
        # (12-15 · 12-16: 19:59:5x 에 바퀴가 끝나고 다음 바퀴가 20:00 뒤라 그대로 끝남 — 12-14 는 바퀴가 20:00 을 걸쳐 눈금이 있음).
        # 다음 바퀴가 20:00 뒤에 시작될 차례인데 20:00 눈금이 아직 없으면 쉬지 않고 바로 한 바퀴 더 돌아 20:00 을 걸치게 한다.
        # 그런 날에만 한 바퀴(약 90번 조회) 늘어난다. 다른 시간대·한 번 돌리기(--once)는 그대로.
        if not a.once and left > 0 and ss == 'after' and (last5 is None or last5 < 20 * 60):
            nx = now() + timedelta(seconds=left)
            if nx.hour * 60 + nx.minute >= 20 * 60 and n.hour * 60 + n.minute >= 19 * 60 + 58: left = 0
        if left > 0: time.sleep(left)
    # 2026-12-05 업그레이드 요청 U-1205-1: 정상으로 빠져나왔으니 멈춤 감시를 끔
    faulthandler.cancel_dump_traceback_later()
    print('끝', now().strftime('%H:%M:%S'), '· 바퀴', n_cycle, '· 호출', k.calls, '· 한도·오류', k.errors, '· 5분 눈금', len(T5), flush=True)


if __name__ == '__main__':
    main()
