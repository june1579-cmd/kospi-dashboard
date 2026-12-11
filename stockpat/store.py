# -*- coding: utf-8 -*-
"""종목 패턴 — 자료 가지(stockpat-data) 저장 방식(2026-12-11 업그레이드 요청 U-1211-3, 사용자 승인).

왜: 예전에는 저녁마다 종목별 1년 파일(s/코드.csv 885개, 56MB)을 통째로 다시 써서(12분마다 중간 커밋까지) 저장소가 하루 약 25MB 커졌다.
지금: s/코드.csv 는 2026-12-11 저녁 상태로 얼려 두고(지우지도 고치지도 않음 — '바탕'), 그 뒤로 새로 생기거나 바뀐 줄만
      d/YYYYMMDD.csv(그 날짜 줄을 가진 종목들, 칸 = code + collect.COLS)에 적는다. 저녁마다 바뀌는 파일은 오늘 날짜 파일과
      늦게 확정돼 고쳐 받은 며칠(공매도·대차·신용)의 날짜 파일뿐이다.
읽기: 종목 하나 = 바탕 s/코드.csv 의 줄 위에, 같은 날짜가 d/ 에 있으면 d/ 의 줄로 바꿔 끼운 것(날짜 순). 1년 묶음은 계산할 때 모은다.
      예전 s/ 한 파일과 같은 꼴이 필요하면: python stockpat/store.py --sd <stockpat-data 사본> --export <폴더>
표준 라이브러리만 쓴다. 값은 받은 글자 그대로 옮긴다(추정으로 채우지 않음).
"""
import argparse, csv, glob, io, os, sys

DDIR, SDIR = 'd', 's'


def _line(vals):
    b = io.StringIO(); csv.writer(b).writerow(vals); return b.getvalue()


def _parse(line):
    return next(csv.reader([line]))


def _norm(v):
    return '' if v is None else str(v)


class Store:
    """sd = stockpat-data 사본 폴더. d/ 는 처음에 한 번 다 읽어(줄 글자 그대로) 들고 있다 — 1년치 약 22만 줄이면 80MB 안팎."""

    def __init__(self, sd):
        self.sd = sd; self.by_date = {}; self.hdr = {}; self.by_code = {}; self.dirty = set()
        for p in sorted(glob.glob(os.path.join(sd, DDIR, '*.csv'))):
            d = os.path.basename(p)[:-4]
            with open(p, encoding='utf-8', newline='') as f:
                rd = csv.reader(f); hdr = next(rd, None)
                if not hdr: continue
                self.hdr[d] = tuple(hdr); m = self.by_date.setdefault(d, {})
                for vals in rd:
                    if not vals: continue
                    c = vals[0]; ln = _line(vals); m[c] = ln; self.by_code.setdefault(c, {})[d] = ln

    def _base(self, code):
        p = os.path.join(self.sd, SDIR, code + '.csv'); R = {}; hdr = None
        if os.path.exists(p):
            with open(p, encoding='utf-8', newline='') as f:
                rd = csv.DictReader(f); hdr = list(rd.fieldnames or [])
                for r in rd: R[r['date']] = r
        return R, hdr

    def rows(self, code, cols=None):
        """→ {날짜: {칸: 글자}} (바탕 + d/). 자료가 하나도 없으면 빈 dict. cols 를 주면 그 칸으로 맞춘다(없는 칸은 '')"""
        R, hdr = self._base(code)
        for d, ln in (self.by_code.get(code) or {}).items():
            h = self.hdr.get(d); vals = _parse(ln)
            R[d] = {k: v for k, v in zip(h[1:], vals[1:])} if h else {}
        if cols is None:
            cols = hdr or (list(self.hdr[next(iter(self.by_code[code]))][1:]) if self.by_code.get(code) else [])
        return {d: {k: r.get(k, '') for k in cols} for d, r in R.items()}

    def has(self, code):
        return bool(self.by_code.get(code)) or os.path.exists(os.path.join(self.sd, SDIR, code + '.csv'))

    def list_rows(self, code, cols=None):
        """→ 날짜 순 줄 목록(load_stock 이 읽는 꼴). 자료가 없으면 None"""
        if not self.has(code): return None
        R = self.rows(code, cols)
        return [R[d] for d in sorted(R)]

    @staticmethod
    def sig(R, cols):
        return {d: tuple(_norm(r.get(k)) for k in cols) for d, r in R.items()}

    def update(self, code, R, cols, before):
        """fill 뒤의 R 을 fill 앞 서명(before = sig(R, cols))과 견주어 새로 생기거나 바뀐 날짜 줄만 d/ 로 보낸다. → 바뀐 줄 수"""
        n = 0
        for d, r in R.items():
            t = tuple(_norm(r.get(k)) for k in cols)
            if before.get(d) == t: continue
            h = ('code',) + tuple(cols); m = self.by_date.setdefault(d, {})
            if self.hdr.get(d) not in (None, h):                       # 칸이 바뀐 날짜 파일이면 그 날짜 줄을 새 칸으로 옮겨 쓴다
                old = self.hdr[d]
                for c, ln in list(m.items()):
                    dd = dict(zip(old, _parse(ln))); nl = _line([dd.get(k, '') for k in h]); m[c] = nl; self.by_code.setdefault(c, {})[d] = nl
            self.hdr[d] = h
            ln = _line((code,) + t); m[code] = ln; self.by_code.setdefault(code, {})[d] = ln
            self.dirty.add(d); n += 1
        return n

    def flush(self):
        """바뀐 날짜 파일만 쓴다(종목 코드 순). → 쓴 파일 수"""
        if not self.dirty: return 0
        os.makedirs(os.path.join(self.sd, DDIR), exist_ok=True); k = 0
        for d in sorted(self.dirty):
            p = os.path.join(self.sd, DDIR, d + '.csv'); tmp = p + '.tmp'; m = self.by_date.get(d) or {}
            with open(tmp, 'w', encoding='utf-8', newline='') as f:
                f.write(_line(self.hdr[d]))
                for c in sorted(m): f.write(m[c])
            os.replace(tmp, p); k += 1
        self.dirty = set()
        return k


def export(sd, out, cols=None):
    """모든 종목을 예전 s/코드.csv 꼴(바탕 + d/ 를 합친 1년 파일)로 out 에 쓴다 — 대조·다른 연구가 예전 꼴로 읽을 때"""
    st = Store(sd); os.makedirs(out, exist_ok=True)
    codes = {os.path.basename(p)[:-4] for p in glob.glob(os.path.join(sd, SDIR, '*.csv'))} | set(st.by_code)
    for c in sorted(codes):
        R = st.rows(c, cols)
        if not R: continue
        cc = list(next(iter(R.values())).keys())
        with open(os.path.join(out, c + '.csv'), 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, cc); w.writeheader()
            for d in sorted(R): w.writerow(R[d])
    return len(codes)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--sd', required=True); ap.add_argument('--export', required=True)
    a = ap.parse_args(); print('종목', export(a.sd, a.export), '개 →', a.export); sys.exit(0)
