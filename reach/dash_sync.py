# -*- coding: utf-8 -*-
"""claude.ai '장중 도달 확률' 대시보드 — 내용이 바뀐 파일만 올리기(2026-12-27, 업그레이드 요청 U-1224-19 (나) 사용자 승인).
예약 작업이 reach/dash_export.py 바로 뒤에 두 번 부른다. 값·계산은 건드리지 않는다. 표준 라이브러리만 쓰고 바깥에 접속하지 않는다.
  까닭: 그 판은 올릴 때마다 새 파일이 쌓이고 저절로 지워지지 않는다(판마다 5,000개까지). 하루 80개 가운데 절반이 지난번과 같은 내용이었다.
  ① python3 reach/dash_sync.py DOCS CSV폴더
       DOCS = db_list(collection "datasets", as_file true)가 저장한 파일(한 줄에 문서 하나). 내용(sha256)이 문서에 적힌 것과 다른 CSV 만 '올릴 파일' 로 낸다.
  ② python3 reach/dash_sync.py DOCS CSV폴더 '{"/_blob/…": "그 파일의 sha256", …}' "누가"
       upload_asset 결과(url·sha256)를 받아 db_write_files 에 그대로 넣을 목록(JSON 한 줄)을 낸다. 바뀌지 않은 파일의 문서는 지난 주소를 두고 갱신 시각만 고친다.
"""
import datetime
import hashlib
import json
import os
import sys

NAMES = ['ladder', 'quantiles', 'eval', 'info', 'hits', 'hits_sum', 'extra', 'eval_intra']


def stop(msg):
    print('멈춤:', msg)
    sys.exit(0)


def read_docs(path):
    out = {}
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line.startswith('{'):
            d = json.loads(line)
            if d.get('id') and isinstance(d.get('data'), dict): out[d['id']] = d
    return out


def main():
    if len(sys.argv) < 3: stop('쓰는 법: dash_sync.py DOCS CSV폴더 [올린 결과 JSON] [누가]')
    folder = os.path.abspath(sys.argv[2])
    try: docs = read_docs(sys.argv[1])
    except (OSError, ValueError) as e: stop('자료 문서 목록을 읽지 못함 ' + str(e)[:80])
    have = [n for n in NAMES if os.path.exists(os.path.join(folder, n + '.csv')) and os.path.getsize(os.path.join(folder, n + '.csv')) > 0]
    if 'ladder' not in have or 'info' not in have: stop('ladder.csv 나 info.csv 가 없음 — dash_export 결과를 확인')
    nodoc = [n for n in have if n not in docs]
    use = [n for n in have if n in docs]
    if len(use) < 5: stop('자료 문서가 너무 적음(%d개) — db_list 결과를 확인' % len(use))
    sha = {n: hashlib.sha256(open(os.path.join(folder, n + '.csv'), 'rb').read()).hexdigest() for n in use}
    # 문서의 sha256 은 sha256_url 이 지금 주소와 같을 때만 믿는다(다른 길로 새 파일을 올리고 sha256 을 안 고친 경우 옛 값과 견주지 않게)
    url = lambda n: str((docs[n]['data'].get('source') or {}).get('url') or '')
    same = lambda n: docs[n]['data'].get('sha256') == sha[n] and url(n).startswith('/_blob/') and docs[n]['data'].get('sha256_url') == url(n)
    new = [n for n in use if not same(n)]
    if len(sys.argv) < 4:
        print('CSV %d개 · 바뀐 것 %d개 · 그대로 %d개%s' % (len(use), len(new), len(use) - len(new), ' · 문서 없음 ' + ', '.join(nodoc) if nodoc else ''))
        print('올릴 파일:', json.dumps([{'name': n + '.csv', 'path': os.path.join(folder, n + '.csv')} for n in new], ensure_ascii=False))
        return
    try: got = {str(v): str(k) for k, v in json.loads(sys.argv[3] or '{}').items()}
    except ValueError: stop('올린 결과를 JSON 으로 읽지 못함')
    bad = [n for n in new if not got.get(sha[n], '').startswith('/_blob/')]
    if bad: stop('올린 파일의 sha256 이 맞지 않음 ' + ', '.join(bad))
    at = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    by = sys.argv[4] if len(sys.argv) > 4 else 'Claude 예약 작업(GitHub docs/reach/data)'
    ops = []
    for n in use:
        p = {'updated': {'at': at, 'by': by}}
        if n in new: p.update(source={'kind': 'file', 'url': got[sha[n]], 'name': n + '.csv', 'format': 'csv'}, sha256=sha[n], sha256_url=got[sha[n]])
        fp = os.path.join(folder, 'p_' + n + '.json')
        json.dump(p, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
        ops.append({'op': 'update', 'path': 'datasets/' + n, 'file_path': fp, 'ifVersion': docs[n]['version']})
    print(json.dumps(ops, ensure_ascii=False))


if __name__ == '__main__':
    main()
