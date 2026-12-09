#!/usr/bin/env python3
"""관심 100칸 — 검색용 종목 목록(코스피·코스닥 주식·ETF·ETN·리츠 등)을 한국투자 종목 마스터에서 만든다(2026-12-09).
  python watch/master.py docs/watch/data/master.json
나오는 것: {"asof": "YYYY-MM-DD", "n": 개수, "s": [[코드, 이름, 시장(K/Q), 종류(주식/ETF/ETN/리츠/기타)], ...]}  — 이름 가나다순.
로그인·비밀값 없음(공개 파일). 받지 못하면 파일을 그대로 둔다(추정으로 채우지 않음).
"""
import io, json, os, sys, urllib.request, zipfile
from datetime import datetime, timedelta, timezone
KST = timezone(timedelta(hours=9))
SRC = {'K': ('https://new.real.download.dws.co.kr/common/master/kospi_code.mst.zip', 228),
       'Q': ('https://new.real.download.dws.co.kr/common/master/kosdaq_code.mst.zip', 222)}
KIND = {'ST': '주식', 'EF': 'ETF', 'EN': 'ETN', 'RT': '리츠', 'FE': 'ETF', 'MF': '기타', 'DR': '기타', 'IF': '기타', 'BC': '기타', 'SC': '기타', 'FS': '기타', 'IC': '기타'}


def rows(url, tail):
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'watch-master'}), timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode('cp949', errors='replace')
    for line in t.splitlines():
        if len(line) <= tail + 21: continue
        head, rest = line[:-tail], line[-tail:]
        code = head[0:9].strip(); name = head[21:].strip(); grp = rest[0:2]
        yield code, name, grp


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'master.json'
    S = []; cnt = {}
    for mk, (url, tail) in SRC.items():
        try:
            for code, name, grp in rows(url, tail):
                if not code or not name or len(code) != 6: continue
                kind = KIND.get(grp, '기타'); cnt[(mk, grp)] = cnt.get((mk, grp), 0) + 1
                if kind == '기타' and grp not in ('ST', 'EF', 'EN', 'RT', 'FE'): continue
                S.append([code, name, mk, kind])
        except Exception as e:
            print('받기 실패', mk, type(e).__name__, str(e)[:80]); return 1
    if len(S) < 2000:
        print('개수가 너무 적어 쓰지 않음', len(S)); return 1
    S.sort(key=lambda x: (x[1], x[0]))
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    json.dump({'asof': datetime.now(KST).strftime('%Y-%m-%d'), 'n': len(S), 's': S}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('종목 목록', len(S), '개 →', out, '| 그룹', sorted(cnt.items(), key=lambda x: -x[1])[:12])
    return 0


if __name__ == '__main__':
    sys.exit(main())
