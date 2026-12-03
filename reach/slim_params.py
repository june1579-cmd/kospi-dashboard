"""장중 도달 확률 학습 결과(reach/out/params.json · intra_params.json)를 작게 저장 — 2026-12-03 업그레이드 요청 U-1203-1 ③(저장소 크기).

다시 학습할 때마다 실수 6만여 개가 17자리로 새로 바뀌어 판마다 약 1.3MB(git 저장 몫 약 0.59MB)가 저장소에 쌓였다.
실수를 유효숫자 10자리로 반올림하고 JSON 빈칸을 빼서 약 0.85MB(git 저장 몫 약 0.37MB)로 줄인다.
10자리 반올림의 상대 차이는 5e-11 이하 — 확률은 소수 넷째 자리까지 쓰므로 화면·판 결과는 그대로다(바꾸기 전 시험으로 확인).
글자(이름·날짜)와 정수, NaN 은 그대로 둔다. 이미 줄인 파일은 다시 줄여도 같은 바이트(반복해도 안전).
학습 코드(model.py·intra.py)는 건드리지 않으려고 따로 둔다 — model.py 를 고치면 reach 검증이 다시 돌기 때문.

사용: python reach/slim_params.py reach/out/params.json reach/out/intra_params.json
"""
import json
import math
import os
import sys

SIG = 10


def rnd(o):
    if isinstance(o, float):
        return float(f'{o:.{SIG}g}') if math.isfinite(o) else o
    if isinstance(o, dict):
        return {k: rnd(v) for k, v in o.items()}
    if isinstance(o, list):
        return [rnd(v) for v in o]
    return o


def slim(path):
    raw = open(path, encoding='utf-8').read()
    new = json.dumps(rnd(json.loads(raw)), separators=(',', ':'))
    if new == raw:
        return '이미 줄인 꼴'
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    return f'{len(raw) / 1e6:.2f}MB → {len(new) / 1e6:.2f}MB'


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print(p, slim(p) if os.path.exists(p) else '없음 — 건너뜀')
