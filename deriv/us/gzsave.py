"""gz CSV 저장 — 내용이 그대로면 파일을 다시 쓰지 않고, 바뀌면 gzip 머리 시각을 0 으로 고정해 쓴다.

2026-12-03 업그레이드 요청 U-1203-1(저장소 크기): 같은 내용이면 같은 바이트가 되고, 날짜 순으로 끝에 행이 붙는 꼴이면
압축된 앞부분이 판마다 같아 git 이 바뀐 끝부분만 저장한다. 열·값·파일 이름은 그대로(읽는 쪽 변화 없음).
행은 날짜 순으로 넘길 것 — 종목 순이면 새 날짜가 파일 곳곳에 끼어 git 압축이 안 된다.
"""
import gzip
import os


def save_csv_gz(df, path, **to_csv_kw):
    """df.to_csv(**to_csv_kw) 내용을 path 에 gzip 으로 저장. 바뀌었으면 True, 그대로라 안 썼으면 False."""
    data = df.to_csv(**to_csv_kw).encode('utf-8')
    if os.path.exists(path):
        try:
            with gzip.open(path, 'rb') as f:
                if f.read() == data:
                    return False
        except Exception:
            pass   # 깨진 파일이면 새로 쓴다
    tmp = path + '.tmp'
    with open(tmp, 'wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as g:
        g.write(data)
    os.replace(tmp, path)
    return True
