#!/usr/bin/env python3
"""관심 100칸 — 미국 종목 네이버 증권 차트 코드표(2026-12-13 사용자 "종목명을 찍으면 다음 주식 종목 차트 open" → "네이버로 진행")
칸 이름을 누르면 네이버페이 증권 차트(…/fchart/foreign/stock/코드)를 여는데, 네이버 코드(로이터 코드)는
  나스닥 = 기호.O 로 정해지지만(시험 27/27) 뉴욕·아멕스는 '기호 그대로'와 '기호.K'가 섞이고(시험 뉴욕 13:14 · 아멕스 9:17),
  우선주·클래스·유닛('/' 든 기호)은 BRK/B → BRKb · PCG/D → PCG_pd · AAC/UN → AAC_u 처럼 꼴이 바뀐다(watch/probe10·11).
  → 네이버 목록에서 짝을 찾아 표로 둔다.
길: ① 네이버 거래소별 종목 목록(뉴욕·아멕스·나스닥)과 미국 ETF 목록을 100개씩 넘기며 한 번에
    ② 그래도 없는 종목만 네이버 자동완성으로 앞 기호(BRK/B → BRK)를 물어 짝을 찾음 — 한 번에 최대 900번, 0.3초 간격.
       찾은 것은 표에 두고 다시 묻지 않음 · 못 찾으면 ''(네이버에 없음 → 웹판은 네이버 검색)로 적고 다음에 돌릴 때 다시 물음
       · 자동완성이 잠깐 안 되면 '없음'으로 적지 않음(FULL=1 이면 처음부터 다시)
나오는 것: docs/watch/data/us_naver.json {asof, n, m: {기호: 네이버 코드 | ''}} — 나스닥은 규칙(기호.O)과 다른 것·없는 것만, 뉴욕·아멕스는 전부.
웹판은 칸에 뉴욕·아멕스 종목이 있을 때만 이 파일을 받는다. 조회만(네이버 공개 시세 화면이 쓰는 주소), 로그인·키 없음.
쓰기: python watch/us_naver.py [나올 파일]   (워크플로 watch-naver — 2026-12-13 사용자 "매일 다시 확인하지마 필요하면 다시 진행": 예약 없이 필요할 때만 손으로)"""
import json, os, random, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'docs/watch/data/us_naver.json')
MASTER = os.path.join(ROOT, 'docs/watch/data/us_master.json')
FULL = os.environ.get('FULL', '0') == '1'
KST = timezone(timedelta(hours=9))
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
     'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json, text/plain, */*'}
AC_MAX = 900


def get(u, tries=3):
    for i in range(tries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=15).read())
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(1.5 * (i + 1))


def kis_forms(code, name=''):
    """네이버 기호 꼴 → 한국투자 기호 꼴(여럿일 수 있음): 'BRK B' → BRK/B · 'PCG PRD' → PCG/D · 'AAC U' → AAC/UN(, AAC/U) · 'X WS' → X/WS"""
    c = re.sub(r'\s+', ' ', (code or '').strip().upper())
    m = re.fullmatch(r'([A-Z0-9]+)\.([A-Z]{1,2})', c)                # 'BRK.B' 꼴로 오면 'BRK B' 로
    if m: c = m.group(1) + ' ' + m.group(2)
    m = re.fullmatch(r'([A-Z0-9]+) PR([A-Z]?)', c)
    if m: return [m.group(1) + '/' + (m.group(2) or 'P')], 'pref'
    m = re.fullmatch(r'([A-Z0-9]+) U', c)
    if m: return [m.group(1) + '/UN', m.group(1) + '/U'], 'unit'
    m = re.fullmatch(r'([A-Z0-9]+) (WS|W|RT|R)', c)
    if m: return [m.group(1) + '/' + {'W': 'WS', 'R': 'RT'}.get(m.group(2), m.group(2))], 'right'
    m = re.fullmatch(r'([A-Z0-9]+) ([A-Z])', c)
    if m: return [m.group(1) + '/' + m.group(2)], 'class'
    return ([c], 'plain') if re.fullmatch(r'[A-Z0-9]+', c) else ([], '')


def is_pref_name(*names):
    s = ' '.join(n or '' for n in names).upper()
    return any(w in s for w in ('PFD', 'PREF', 'PRF', 'DEP SH', 'DEPOSITARY', 'SERIES', 'SER ', '%', '우선'))


def add_cand(cand, code, rc, name=''):
    forms, kind = kis_forms(code)
    for f in forms: cand.setdefault(f, []).append((rc, kind))


def pick(sym, en, ko, cands):
    """같은 한국투자 기호에 네이버 짝이 여럿이면(예: AGM/A 가 클래스 A·우선주 A 둘 다) 이름으로 고름"""
    if not cands: return None
    uniq = list(dict.fromkeys(cands))
    if len(uniq) == 1: return uniq[0][0]
    want = 'pref' if is_pref_name(en, ko) else 'class'
    for rc, kind in uniq:
        if kind == want: return rc
    return uniq[0][0]


def bulk():
    """네이버 거래소별 종목 목록 + 미국 ETF 목록 → {네이버 기호: [(코드, 꼴)]}"""
    cand = {}; got = {}
    for name, fmt, key in (('뉴욕', 'https://api.stock.naver.com/stock/exchange/NYSE/marketValue?page={p}&pageSize={n}', 'stocks'),
                           ('아멕스', 'https://api.stock.naver.com/stock/exchange/AMEX/marketValue?page={p}&pageSize={n}', 'stocks'),
                           ('나스닥', 'https://api.stock.naver.com/stock/exchange/NASDAQ/marketValue?page={p}&pageSize={n}', 'stocks'),
                           ('미국 ETF', 'https://api.stock.naver.com/etf/priceTop?page={p}&pageSize={n}&nationType=USA', 'etfs')):
        rows = []; total = None; n = None
        for size in (100, 60, 50, 40, 30, 20, 10):                       # ETF 목록은 100개씩이 안 됨(400) — 되는 크기를 찾음(2026-12-13 첫 실행)
            try:
                j = get(fmt.format(p=1, n=size), tries=1); n = size; break
            except Exception:
                time.sleep(0.3)
        if n is None:
            print(f'  {name}: 받지 못함'); got[name] = (0, None); continue
        for p in range(1, 1201):
            try:
                j = get(fmt.format(p=p, n=n))
            except Exception as e:
                print(f'  {name} {p}쪽 오류 {str(e)[:60]} — 여기까지'); break
            r = j.get(key) or []; total = j.get('totalCount', total); rows += r
            if not r or (total and len(rows) >= total): break
            time.sleep(0.15)
        for x in rows:
            rc = x.get('reutersCode'); sc = x.get('symbolCode')
            if rc and sc: add_cand(cand, sc, rc)
        got[name] = (len(rows), total)
        print(f'  {name}: {len(rows)}개 받음(네이버 총 {total}, {n}개씩)')
    return cand, got


def ac(q):
    """자동완성 — 못 받으면 None(그때는 '없음'으로 적지 않음: 잠깐 오류를 영영 없는 종목으로 굳히지 않게)"""
    try:
        return [x for x in get('https://ac.stock.naver.com/ac?' + urllib.parse.urlencode({'q': q, 'target': 'stock'}), tries=2).get('items') or []
                if x.get('nationCode') == 'USA']
    except Exception as e:
        print('  자동완성 오류', q, str(e)[:60]); return None


def main():
    M = json.load(open(MASTER, encoding='utf-8'))['s']                       # [기호, 한국어, 영어, 거래소(NAS·NYS·AMS), 종류]
    old = {}
    if os.path.exists(OUT) and not FULL:
        try: old = json.load(open(OUT, encoding='utf-8')).get('m') or {}
        except Exception: old = {}
    print(f'미국 목록 {len(M)}개 · 앞 코드표 {len(old)}개{" (처음부터 다시)" if FULL else ""}')
    print('① 네이버 목록')
    cand, got = bulk()
    if sum(n for n, _ in got.values()) < 3000:
        print('네이버 목록이 너무 적음 — 코드표를 바꾸지 않음'); sys.exit(1)
    m = {}; todo = []
    for sym, ko, en, x, t in M:
        rc = pick(sym, en, ko, cand.get(sym))
        if rc is None and old.get(sym): rc = old[sym]                        # 앞서 자동완성으로 찾은 것
        if rc is None: todo.append((sym, ko, en, x)); continue               # 처음 보는 것 + 앞서 '없음'이었던 것(날마다 다시 물음 — 상장·이름 바뀜)
        if x == 'NAS' and rc == sym + '.O': continue                         # 나스닥 규칙 그대로면 적지 않음
        m[sym] = rc
    print(f'② 목록에 없는 종목 {len(todo)}개(앞서 없음 {sum(1 for t in todo if old.get(t[0]) == "")}) — 자동완성으로(최대 {AC_MAX}번)')
    bases = {}
    for sym, ko, en, x in todo: bases.setdefault(sym.split('/')[0], []).append((sym, ko, en, x))
    asked = 0; found = 0
    for base, group in sorted(bases.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if asked >= AC_MAX: break
        c2 = {}; its = ac(base)
        asked += 1; time.sleep(0.3)
        if its is None:                                                       # 못 받음 — 앞 값 그대로 두고 넘어감
            for sym, ko, en, x in group:
                if sym in old: m[sym] = old[sym]
            continue
        for it in its: add_cand(c2, it.get('code'), it.get('reutersCode'))
        for sym, ko, en, x in group:
            rc = pick(sym, en, ko, c2.get(sym))
            if rc: found += 1
            if x == 'NAS' and rc == sym + '.O': continue
            m[sym] = rc or ''                                                 # '' = 네이버에 없음(웹판은 네이버 검색으로) — 다음 날 다시 물음
    print(f'   물음 {asked}번 · 찾음 {found} · 못 찾음 {sum(1 for s, *_ in todo if m.get(s) == "")}')
    m = dict(sorted(m.items()))
    hit = sum(1 for v in m.values() if v); miss = sum(1 for v in m.values() if v == '')
    print(f'코드표: {len(m)}개(찾음 {hit} · 네이버에 없음 {miss}) · 뉴욕·아멕스 {sum(1 for r in M if r[3] in ("NYS", "AMS"))}개 중 표에 {sum(1 for r in M if r[3] in ("NYS", "AMS") and r[0] in m)}')
    # 확인: 표에서 몇 개 골라 차트 화면 제목이 나오는지(없는 코드는 제목 '-')
    random.seed(len(m)); smp = random.sample([k for k, v in m.items() if v], min(8, hit))
    for sym in ['BRK/B', 'KO', 'SPY', 'TSM', 'SOXL'] + smp:
        rc = m.get(sym) or (sym + '.O')
        try:
            b = urllib.request.urlopen(urllib.request.Request(f'https://m.stock.naver.com/fchart/foreign/stock/{rc}', headers=H), timeout=12).read()
            tt = re.search(rb'<title>(.*?)</title>', b, re.S)
            print(f'   {sym:8} → {rc:12} 차트 제목 {tt.group(1).decode("utf-8", "replace").strip()[:40] if tt else "-"}')
        except Exception as e:
            print(f'   {sym:8} → {rc:12} 오류 {str(e)[:50]}')
        time.sleep(0.25)
    if old and not FULL and m == old:
        print('코드표 그대로'); return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump({'asof': datetime.now(KST).strftime('%Y-%m-%d'), 'n': len(m), 'm': m}, f, ensure_ascii=False, separators=(',', ':'))
    print('씀', OUT, os.path.getsize(OUT), '바이트')


if __name__ == '__main__':
    main()
