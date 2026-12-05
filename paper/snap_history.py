# 모의투자 연구소 — 지난 날의 '전날 저녁 값'을 저장소 이력에서 되살리기(2026-12-05 사용자 지시 "판단과 검증에 필요한 과거 데이터")
#   통합 명단(docs/stocks/stocks.json)·AI 경고판(ai_board/status.json)은 매일 덮어쓰는 파일이라 지난 값이 파일에는 없다.
#   하지만 저장소 이력에는 그날그날의 파일이 남아 있다. 거래일 d 마다 'd 08:00(한국 시간) 전에 올라온 마지막 파일'을 읽어
#   paper/state/snap.json 에 채운다 — 그날 장이 열리기 전에 실제로 볼 수 있던 값이다. 이미 찍어 둔 날은 건드리지 않는다.
#   GitHub API(gh, 실행 토큰)만 쓴다. python paper/snap_history.py --bars _bars/bars [--since 2026-11-19]
import argparse, glob, gzip, json, os, subprocess, sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'


def gh(*a):
    r = subprocess.run(['gh', 'api', *a], capture_output=True, text=True, timeout=90)
    if r.returncode != 0: raise RuntimeError((r.stderr or r.stdout)[:160])
    return r.stdout


def last_before(path, d):
    """거래일 d 의 08:00 KST(= 전날 23:00 UTC) 전에 올라온 마지막 커밋 → (sha, 한국 시각 글자)"""
    until = (datetime.fromisoformat(d) - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    j = json.loads(gh(f'repos/{REPO}/commits?path={path}&until={until}&per_page=1'))
    if not j: return None, None
    t = datetime.strptime(j[0]['commit']['committer']['date'], '%Y-%m-%dT%H:%M:%SZ') + timedelta(hours=9)
    if (datetime.fromisoformat(d) - t).days > 5: return None, None                      # 닷새 넘게 묵은 값은 쓰지 않는다
    return j[0]['sha'], t.strftime('%Y-%m-%d %H:%M')


def file_at(path, sha):
    return json.loads(gh('-H', 'Accept: application/vnd.github.raw', f'repos/{REPO}/contents/{path}?ref={sha}'))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--since', default='2026-11-19'); a = ap.parse_args()
    dates = set()
    for f in sorted(glob.glob(os.path.join(a.bars, 'etf', '*.csv.gz'))):
        with gzip.open(f, 'rt') as fh:
            for line in fh:
                if line[:4].isdigit(): dates.add(line[:10])
    p = os.path.join(ROOT, 'paper', 'state', 'snap.json')
    try: S = json.load(open(p, encoding='utf-8'))
    except Exception: S = {}
    todo = [d for d in sorted(dates) if d >= a.since and d not in S]
    if not todo: print('되살릴 날 없음'); return 0
    add = 0
    for d in todo:
        s = {'src': '저장소 이력'}
        try:
            sha, t = last_before('docs/stocks/stocks.json', d)
            if sha:
                st = file_at('docs/stocks/stocks.json', sha)
                top = sorted([x for x in st if isinstance(x, dict) and x.get('st_rank')], key=lambda x: x['st_rank'])[:10]
                if top: s['stocks'] = [dict(code=x['code'], name=x.get('name'), rank=x['st_rank'], market=x.get('market')) for x in top]; s['made'] = t
            sha, t = last_before('ai_board/status.json', d)
            if sha:
                ai = file_at('ai_board/status.json', sha); stage = (ai.get('composite') or {}).get('stage')
                if stage: s['ai_stage'] = stage; s['ai_built'] = t; s.setdefault('made', t)
        except Exception as e:
            print(d, '읽지 못함', repr(e)[:120], flush=True); continue
        if 'stocks' in s or 'ai_stage' in s: S[d] = s; add += 1; print(d, '명단', len(s.get('stocks', [])), '종목 · AI 단계', s.get('ai_stage'), '· 기준', s.get('made'), flush=True)
    json.dump({k: S[k] for k in sorted(S)[-80:]}, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('되살린 날', add, '/', len(todo)); return 0


if __name__ == '__main__':
    sys.exit(main())
