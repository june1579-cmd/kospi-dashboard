#!/usr/bin/env python3
"""관심 100칸 — 검색용 미국 종목 목록(나스닥·뉴욕·아멕스 주식·ETF·ETN·ADR)을 한국투자 해외 종목 마스터에서 만든다(2026-12-10 사용자 "미국 종목 추가").
  python watch/us_master.py docs/watch/data/us_master.json
나오는 것: {"asof": "YYYY-MM-DD", "n": 개수, "s": [[기호, 한국어 이름, 영어 이름, 거래소(NAS/NYS/AMS), 종류(S 주식 · D ADR · E ETF · N ETN 등)], ...]} — 기호순.
  영어 이름은 한국어 이름과 같으면 비움(크기 줄이기). 칸 코드는 화면이 'U_' + 기호('/'→'_')로 만든다(세계 지수 열쇠 등과 겹치지 않게).
로그인·비밀값 없음(공개 파일). 셋 중 하나라도 받지 못하면 파일을 그대로 둔다(추정·반쪽 목록으로 채우지 않음).
"""
import io, json, sys, urllib.request, zipfile
from datetime import datetime, timedelta, timezone
KST = timezone(timedelta(hours=9))
SRC = {x: f'https://new.real.download.dws.co.kr/common/master/{x.lower()}mst.cod.zip' for x in ('NAS', 'NYS', 'AMS')}


def rows(url):
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'watch-master'}), timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode('cp949', errors='replace')
    for line in t.splitlines():
        r = line.split('\t')
        if len(r) >= 23: yield r


def kind(r):
    """종류: 증권 종류(2 주식 · 3 ETP) · DR 여부 · 구분코드(001 ETF · 002 ETN · 005 VIX ETF …) · 이름의 ADR/ADS"""
    ko, en, ty, dr, gb = r[6], r[7], r[8].strip(), r[17].strip(), r[22].strip()
    if ty == '3': return 'E' if gb in ('001', '005') else 'N'
    if ty == '2':
        if dr == 'Y' or '(ADR)' in ko or ' ADS' in f' {en}' or ' ADR' in f' {en}': return 'D'
        return 'S'
    return None                      # 1 지수 · 4 워런트 등은 넣지 않음


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'us_master.json'
    S = []; cnt = {}
    for x, url in SRC.items():
        try:
            n0 = len(S)
            for r in rows(url):
                k = kind(r); sym = r[4].strip()
                if not k or not sym or len(sym) > 10: continue
                ko = ' '.join(r[6].split())[:40].strip(); en = ' '.join(r[7].split())[:40].strip()
                S.append([sym, ko, '' if en.upper() == ko.upper() else en, x, k]); cnt[(x, k)] = cnt.get((x, k), 0) + 1
            if len(S) - n0 < 500: print(f'{x}: {len(S) - n0}개뿐 — 이상해서 그대로 둠'); return 1
        except Exception as e:
            print(f'{x} 받기 실패: {type(e).__name__} — 파일 그대로'); return 1
    S.sort(key=lambda s: (s[0], s[3]))
    try:                                   # 종목이 그대로면 파일을 건드리지 않음(날짜만 바뀐 커밋으로 저장소가 커지지 않게)
        if json.load(open(out, encoding='utf-8')).get('s') == S: print(f'미국 종목 {len(S)}개 — 그대로'); return 0
    except Exception: pass
    json.dump({'asof': datetime.now(KST).strftime('%Y-%m-%d'), 'n': len(S), 's': S}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'미국 종목 {len(S)}개 →', out, ' '.join(f'{x}{k}:{n}' for (x, k), n in sorted(cnt.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
