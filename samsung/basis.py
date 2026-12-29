#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""외국인·기관 가집계(하루 다섯 번)가 어느 시장 기준인지, 마감 확정과 얼마나 다른지 재는 시험(2026-12-29).
까닭: 한국투자 설명으로 가집계는 '증권사 직원이 장중에 집계·입력한 자료의 단순 누계'이고 시장 구분이 적혀 있지 않다. 화면의 14:30 뒤 외국인·기관 몫은 '마감 확정 − 14:30 가집계'라서
      ① 기준(KRX 만 / KRX+넥스트레이드)이 다르면 넥스트레이드 몫이 통째로 마지막 구간에 들어가고 ② 가집계가 덜 잡은 양도 마지막 구간에 들어간다.
방법: 중계에 남아 있는 오늘 14:30 가집계(종목 패턴 spat · 관심 100칸 watch)의 종목마다 한국투자 종목별 투자자매매동향 일별(FHPTJ04160001)을 KRX(J)·통합(UN)·넥스트레이드(NX)로 받아 최근 6거래일을 적어 둔다.
      → samsung-data 가지 basis/날짜.json. 예약에는 넣지 않음(`only=basis` 로 손으로 돌릴 때만). 종목마다 호출 3번."""
import json, os, urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'


def last(ch):
    u = f'https://kospi-rt-relay.june1579.workers.dev/last?ch={ch}'
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'samsung-daily'}), timeout=25).read())


def fnum(v):
    try: return float(str(v).replace(',', '').strip())
    except (TypeError, ValueError): return None


COLS = ['frgn_ntby_qty', 'orgn_ntby_qty', 'prsn_ntby_qty', 'acml_vol', 'scrt_ntby_qty', 'ivtr_ntby_qty', 'pe_fund_ntby_vol', 'bank_ntby_qty', 'insu_ntby_qty', 'mrbn_ntby_qty', 'fund_ntby_qty', 'etc_corp_ntby_vol']      # 외국인·기관·개인·거래량 · 기관 세부(금융투자·투신·사모·은행·보험·종금·연기금) · 기타법인


def run(k, sd, log=print, limit=200):
    today = now().strftime('%Y-%m-%d'); es = {}; p = os.path.join(sd, 'basis', today + '.json')
    try: es = json.load(open(p, encoding='utf-8'))['es']                                                 # 낮에 적어 둔 14:30 가집계(중계는 다음 날 아침 바뀜)
    except (OSError, ValueError, KeyError): pass
    try:
        t = last('spat')['tick']
        if t.get('date') == today:
            for c, px, f, o in zip(t['c'], t['p'], t['f'], t['o']):
                if px and f is not None and o is not None and c not in es: es[c] = [round(f * 1e8 / px), round(o * 1e8 / px), px, 'spat']          # 억원 → 주(그때 현재가로 나눔)
    except Exception as e: log('  종목 패턴 중계 못 읽음', type(e).__name__)
    try:
        q = last('watch')['q']
        if q.get('date') == today:
            for c, v in q['inv'].items():
                x = v.get('es') or []
                if len(x) == 3 and x[2] == '14:30': es[c] = [x[0], x[1], None, 'watch']
    except Exception as e: log('  관심 100칸 중계 못 읽음', type(e).__name__)
    if not es: log('  오늘 14:30 가집계가 중계에 없음'); return None
    fin = {}; calls = 0
    late = now().hour >= 20                                                                             # 통합·넥스트레이드 확정은 밤에 나온다
    for c in list(es)[-limit:]:
        for m in ('J', 'UN', 'NX') if late else ('J',):
            r = k.get(Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': m, 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': today.replace('-', ''), 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, tries=2); calls += 1
            for x in (r.get('output2') or [])[:6]:
                if isinstance(x, dict) and x.get('stck_bsop_date'):
                    fin.setdefault(c, {}).setdefault(x['stck_bsop_date'], {})[m] = [fnum(x.get(z)) for z in COLS]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({'date': today, 'at': now().strftime('%H:%M'), 'cols': COLS, 'es': es, 'fin': fin}, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    d8 = today.replace('-', ''); n = {m: sum(1 for v in fin.values() if any(((v.get(d8) or {}).get(m) or [])[:3])) for m in ('J', 'UN', 'NX')}
    log(f'  가집계 {len(es)}종목 · 호출 {calls} · 오늘 확정이 온 종목 {n}'); return {'es': len(es), 'calls': calls, 'today': n}
