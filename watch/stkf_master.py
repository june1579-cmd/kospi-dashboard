#!/usr/bin/env python3
"""관심 100칸 — 주식선물 검색 목록(2026-12-28 사용자 "주식선물 종목도 추가" → 선택 "주식선물 있는 모든 종목").
한국투자 주식선물옵션 종목 마스터(공개 파일 fo_stk_code_mts — 로그인·비밀값 없음)에서 주식선물이 있는 기초 종목과 그날 최근월물 코드를 뽑는다.
  python watch/stkf_master.py docs/watch/data/stkf.json      파일로(종목이 바뀌었을 때만 새로 씀)
  python watch/stkf_master.py                                 화면에 JSON 한 줄(시험 — 워크플로 watch-probe 로 돌려 볼 때)
나오는 것: {"asof": "YYYY-MM-DD", "n": 개수, "s": [[기초 종목 코드, 상품 코드(2자리), 기초 종목 이름, 최근월물 코드], …]} — 이름 가나다순.
마스터 줄 꼴(2026-12-28 확인): 1|A11701|KR4A11710006|삼성전자   F 202701 (  10)| |00000.00|1|005930|삼성전자 — 여덟 번째 칸 = 기초 종목 코드, 아홉 번째 = 이름.
받지 못하거나 줄이 너무 적으면(50종목 이하) 파일을 그대로 둔다(추정으로 채우지 않음).
"""
import io, json, os, sys, urllib.request, zipfile
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
SRC = 'https://new.real.download.dws.co.kr/common/master/fo_stk_code_mts.mst.zip'


def second_thursday(y, m):
    d = date(y, m, 1); d += timedelta(days=(3 - d.weekday()) % 7); return d + timedelta(days=7)


def month_front(d, prod):
    """다달이 만기(둘째 목요일) 선물의 최근월물 코드 — 만기 다음 날부터 다음 달물(watch/rt.py month_front 와 같은 규칙)"""
    y, m = d.year, d.month
    if d > second_thursday(y, m):
        m += 1
        if m > 12: m = 1; y += 1
    return f"A{prod}{y % 10}{m:02d}"


def build(today=None):
    today = today or datetime.now(KST).date()
    raw = urllib.request.urlopen(urllib.request.Request(SRC, headers={'User-Agent': 'watch-stkf'}), timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw)); got = {}
    for nm in z.namelist():
        for ln in z.read(nm).decode('cp949', 'replace').splitlines():
            f = ln.split('|')
            if len(f) < 9: continue
            code, nmx = f[1].strip(), f[3]
            ui = next((i for i in range(6, min(len(f), 10)) if len(f[i].strip()) == 6 and f[i].strip().isalnum() and f[i].strip()[0].isdigit()), None)
            if ui is None or len(code) != 6 or code[0] != 'A' or ' F 2' not in nmx: continue
            u = f[ui].strip(); name = (f[ui + 1].strip() if ui + 1 < len(f) else '') or nmx.split(' F ')[0].strip()
            if u not in got: got[u] = [u, code[1:3], name]
    rows = sorted(got.values(), key=lambda r: (r[2], r[0]))
    for r in rows: r.append(month_front(today, r[1]))
    return {'asof': today.isoformat(), 'n': len(rows), 's': rows}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    try: j = build()
    except Exception as e:
        print('주식선물 마스터를 받지 못함 — 그대로 둠', type(e).__name__, str(e)[:80]); return
    if j['n'] <= 50:
        print('주식선물 종목이 너무 적음', j['n'], '— 그대로 둠'); return
    if not out:
        print('STKF_JSON ' + json.dumps(j, ensure_ascii=False, separators=(',', ':'))); return
    old = None
    try: old = json.load(open(out, encoding='utf-8'))
    except Exception: pass
    if old and [r[:3] for r in old.get('s') or []] == [r[:3] for r in j['s']] and (old.get('s') or [[None] * 4])[0][3:] == j['s'][0][3:]:
        print('주식선물 목록 그대로', j['n']); return
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f: json.dump(j, f, ensure_ascii=False, separators=(',', ':'))
    print('주식선물 목록', j['n'], '종목 →', out)


if __name__ == '__main__':
    main()
