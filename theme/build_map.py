#!/usr/bin/env python3
"""테마 강세 — 테마·업종 구성 종목표 만들기(2026-12-03 사용자 요청 "매일 테마별 강세를 실시간으로 분석·표시").

  · 세부 테마: 네이버 증권 테마(목록 3번 + 테마마다 1번 조회, 하루 한 번만 — 장중 시세는 한국투자에서 받는다)
  · 큰 흐름: KRX 업종(한국투자 종목 마스터의 지수업종 대·중분류 — 코스피·코스닥 따로)
  · 종목: 한국투자 종목 마스터의 보통주·우선주(스팩 제외). 기준가·전일 시가총액(억원)·거래정지·관리 여부
결과: theme/data/themes.json  (로그인 없음. 네이버가 막히면 앞의 표를 그대로 두고 끝낸다 — 추정으로 채우지 않음)
이 파일(theme/data/themes.json)을 읽는 곳 — theme/core.py · vp/collect.py · lead/bars.py·hist.py·pc2bars.py · paper/core.py·pc_extract.py·theme_combo.py(모의투자 연구소 R-42: 12/15 부터 stocks[코드][3] 시가총액으로 테마별 순서를 전날 저녁에 찍어 둠).
꼴(themes[].id·codes, stocks[코드] 칸 순서)을 바꾸면 그 일을 한 대기열 항목 result 에 "themes.json 꼴 바뀜: <무엇이 어떻게>"를 적고, 대기열 밖(대화)에서 바꾸면 ops/upgrade_queue.json 에 by "모의투자 연구소(공조)" 알림 항목을 done 으로 한 줄 남긴다(연구소가 매일 21:37 대기열을 읽음). (2026-12-16 U-1216-1)

  python theme/build_map.py            만들기
  python theme/build_map.py --check    있는 표의 요약만 찍음
"""
import io, json, os, sys, time, zipfile, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'data', 'themes.json')
KST = timezone(timedelta(hours=9))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
MST = 'https://new.real.download.dws.co.kr/common/master/'
# 종목 마스터 꼬리(고정 폭) 칸 — kis/pc/collector.py 와 같은 표. (꼬리 길이, 칸 폭, 스팩·기준가·거래정지·정리매매·관리·시가총액 칸 번호)
KOSPI = (227, [2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1, 1, 1, 2, 1, 1, 1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 1, 9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1],
         dict(spac=19, base=31, halt=34, clear=35, admin=36, cap=65))
KOSDAQ = (221, [2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1, 1, 1, 2, 1, 1, 1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1],
          dict(spac=14, base=26, halt=29, clear=30, admin=31, cap=59))


def get(url, tries=3, raw=False):
    err = None
    for i in range(tries):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=30).read()
            return b if raw else json.loads(b.decode('utf-8'))
        except Exception as e:
            err = e; time.sleep(2 + 3 * i)
    raise RuntimeError(f'{url[:80]} — {type(err).__name__} {str(err)[:80]}')


def mst(name):
    z = zipfile.ZipFile(io.BytesIO(get(MST + name + '.mst.zip', raw=True)))
    return z.read(z.namelist()[0]).decode('cp949', errors='replace')


def load_master():
    idx = {}
    for line in mst('idxcode').splitlines():
        if len(line) >= 6: idx[line[0:5]] = line[5:45].strip()
    stocks = {}; sectors = {}
    for mk, name, (tail, specs, I) in (('K', 'kospi_code', KOSPI), ('Q', 'kosdaq_code', KOSDAQ)):
        f = lambda t, i: t[sum(specs[:i]):sum(specs[:i]) + specs[i]].strip()
        for row in mst(name).splitlines():
            if len(row) < tail + 10: continue
            head, t = row[:len(row) - tail], row[-tail:]
            code, nm = head[0:9].strip(), head[21:].strip()
            if t[0:2] != 'ST' or f(t, I['spac']) == 'Y' or len(code) != 6: continue
            try: base = int(f(t, I['base']) or 0); cap = int(f(t, I['cap']) or 0)
            except ValueError: continue
            big, mid = f(t, 2), f(t, 3)
            sec = mid if mid not in ('', '0000') else big
            if sec in ('', '0000'): sec = None
            flag = ('H' if f(t, I['halt']) == 'Y' else '') + ('C' if f(t, I['clear']) == 'Y' else '') + ('A' if f(t, I['admin']) == 'Y' else '')
            stocks[code] = [nm, mk, base, cap, flag]      # 이름, 시장(K·Q), 기준가(원), 전일 시가총액(억원), 표시(H 거래정지·C 정리매매·A 관리)
            if sec:
                key = mk + sec; pre = '0' if mk == 'K' else '1'
                s = sectors.setdefault(key, {'id': key, 'code': sec, 'mk': mk, 'name': idx.get(pre + sec, sec), 'codes': []})
                s['codes'].append(code)
    return stocks, sectors


def load_naver(stocks):
    themes = []; page = 1; groups = []
    while True:
        j = get(f'https://m.stock.naver.com/api/stocks/theme?page={page}&pageSize=100')
        g = j.get('groups') or []; groups += g
        if not g or len(groups) >= int(j.get('totalCount') or 0): break
        page += 1; time.sleep(0.5)
    miss = 0
    for g in groups:
        codes = []; p = 1
        while True:
            j = get(f"https://m.stock.naver.com/api/stocks/theme/{g['no']}?page={p}&pageSize=100")
            ss = j.get('stocks') or []; codes += [s.get('itemCode') for s in ss if s.get('itemCode')]
            if not ss or len(codes) >= int(j.get('totalCount') or 0): break
            p += 1; time.sleep(0.4)
        keep = [c for c in dict.fromkeys(codes) if c in stocks]; miss += len(codes) - len(keep)
        if len(keep) >= 3: themes.append({'id': 'T%d' % g['no'], 'no': g['no'], 'name': g['name'], 'codes': keep})
        time.sleep(0.4)                                   # 네이버에 부담을 주지 않게 천천히(전체 2~3분)
    return themes, len(groups), miss


def main():
    if '--check' in sys.argv:
        j = json.load(open(OUT, encoding='utf-8'))
        u = {c for t in j['themes'] for c in t['codes']}
        print('기준', j['asof'], '· 테마', len(j['themes']), '· 업종', len(j['sectors']), '· 종목', len(j['stocks']), '· 테마에 든 종목', len(u)); return
    stocks, sectors = load_master()
    if len(stocks) < 2000: raise SystemExit(f'종목 마스터가 너무 짧음({len(stocks)}) — 앞의 표 유지')
    try:
        themes, n_all, miss = load_naver(stocks)
        if len(themes) < 150: raise RuntimeError(f'테마 {len(themes)}개뿐')
        src = 'naver'
    except Exception as e:                                # 네이버를 못 받으면 앞의 테마 구성을 그대로 쓴다(종목·업종은 새 마스터)
        print('네이버 테마 받기 실패 —', str(e)[:120], flush=True)
        try: old = json.load(open(OUT, encoding='utf-8'))
        except Exception: raise SystemExit('앞의 표도 없음 — 끝')
        themes = [dict(t, codes=[c for c in t['codes'] if c in stocks]) for t in old['themes']]; n_all = len(themes); miss = 0
        src = 'kept ' + str(old.get('theme_asof') or old.get('asof'))
    secs = [s for s in sorted(sectors.values(), key=lambda s: s['id']) if len(s['codes']) >= 3]
    now = datetime.now(KST)
    j = {'asof': now.strftime('%Y-%m-%d %H:%M'), 'theme_asof': now.strftime('%Y-%m-%d') if src == 'naver' else src[5:], 'theme_src': src,
         'note': '세부 테마 = 네이버 증권 테마, 업종 = KRX 지수업종(한국투자 종목 마스터). stocks = 코드: [이름, 시장, 기준가, 전일 시가총액(억원), 표시]',
         'themes': themes, 'sectors': secs, 'stocks': stocks}
    try:                                                  # 구성이 그대로면 파일을 다시 쓰지 않는다(기준가·시가총액만 매일 바뀌어 저장소가 불어나는 것을 막음)
        old = json.load(open(OUT, encoding='utf-8')); sig = lambda x: (x['themes'], x['sectors'], {c: [v[0], v[1], v[4]] for c, v in x['stocks'].items()})
        if sig(old) == sig(j) and '--force' not in sys.argv: print('구성 변화 없음 — 그대로 둠(기준', old.get('asof'), ')'); return
    except Exception: pass
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(j, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    u = {c for t in themes for c in t['codes']}
    print(f'테마 {len(themes)}개(네이버 {n_all}개 중 3종목 이상) · 업종 {len(secs)}개 · 종목 {len(stocks)}개 · 테마에 든 종목 {len(u)}개 · 마스터에 없어 뺀 구성 {miss}건 · {src}')


if __name__ == '__main__':
    main()
