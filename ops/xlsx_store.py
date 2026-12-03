"""엑셀(xlsx)을 '압축 안 한 zip'으로 다시 묶는다 — 2026-12-03 업그레이드 요청 U-1203-1 ②(저장소 크기).

xlsx 는 zip 이라 시트 하나만 바뀌어도 압축된 파일 전체가 다른 바이트가 되어, 대시보드 갱신(하루 9번)마다
data/통합_원자료.xlsx 1.5MB 가 저장소에 통째로 쌓였다. 안의 XML 을 압축하지 않고(ZIP_STORED) 시각을 고정해 다시 묶으면
바뀌지 않은 시트는 판마다 바이트가 같아 git 이 바뀐 부분만 저장한다(git 은 저장할 때 스스로 압축하므로 저장소 몫은 그대로).
작업 폴더의 파일은 커지지만(약 1.5MB → 13MB대) 시트·셀 값은 한 글자도 바뀌지 않고, openpyxl·pandas·엑셀이 그대로 연다.

사용: python ops/xlsx_store.py data/통합_원자료.xlsx   (이미 이 꼴이면 아무것도 하지 않음, 검산이 틀리면 원본을 그대로 둠)
"""
import os
import sys
import zipfile

FIXED = (1980, 1, 1, 0, 0, 0)   # zip 안 파일 시각 고정(같은 내용 → 같은 바이트)


def store(path):
    with zipfile.ZipFile(path) as zi:
        infos = zi.infolist()
        if infos and all(i.compress_type == zipfile.ZIP_STORED and i.date_time == FIXED for i in infos):
            return '이미 압축 안 한 꼴'
        items = [(i, zi.read(i.filename)) for i in infos]   # read 가 CRC 를 확인한다
    tmp = path + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED) as zo:
        for i, data in items:
            ni = zipfile.ZipInfo(i.filename, date_time=FIXED)
            ni.compress_type = zipfile.ZIP_STORED; ni.external_attr = i.external_attr
            zo.writestr(ni, data)
    with zipfile.ZipFile(tmp) as zc:   # 검산: 이름·순서·내용이 원본과 같아야 바꾼다
        bad = zc.testzip() is not None or [x.filename for x in zc.infolist()] != [i.filename for i, _ in items] \
            or any(zc.read(i.filename) != d for i, d in items)
    if bad:
        os.remove(tmp); raise SystemExit(f'{path}: 다시 묶은 파일 검산 실패 — 원본 그대로 둠')
    before = os.path.getsize(path); os.replace(tmp, path)
    return f'압축 안 한 zip 으로 다시 묶음({before / 1e6:.2f}MB → {os.path.getsize(path) / 1e6:.2f}MB, 항목 {len(items)}개)'


if __name__ == '__main__':
    for p in sys.argv[1:]:
        if os.path.exists(p): print(p, store(p))
        else: print(p, '없음 — 건너뜀')
