# -*- coding: utf-8 -*-
"""watchdog.py — 감시·재시도·수리 요청(2026-11-23 추가). GitHub 가 한 시간마다 돌린다(.github/workflows/watchdog.yml).

하는 일
  1 워크플로 실패 감시: 대시보드·AI 경고판·선물옵션 대시보드·연구소·미국 한국 연동의 마지막 실행이 실패했는지 본다.
     · 다시 돌려도 안전한 것(공개 자료 수집·읽기 전용 계산)은 GitHub 에서 실패한 작업만 최대 2번 다시 돌린다.
     · KRX 로그인이 들어가는 작업, 총괄 세션이 관리하는 연구소 라운드는 다시 돌리지 않는다(계정 잠김·옛 설정으로 덮어쓰기 위험) — 알리기만 한다.
  2 자료 멈춤 감시: 각 대시보드의 결과 파일이 와 있어야 할 시각까지 갱신됐는지 본다.
  3 재시도로도 안 풀리면: 카카오톡으로 알리고(alerts/watchdog.txt) state/repair_request.json 에 수리 요청을 적는다.
     Claude 수리 에이전트(예약 작업)가 이 파일에 열린 요청이 있을 때만 일한다. 문제가 사라지면 요청을 지우고 '해결됨'을 알린다.
비밀값은 읽지 않는다(GitHub 가 준 실행 토큰만 쓴다). 상태 파일은 문제 목록이 바뀔 때만 커밋되게 시각을 넣지 않는다.
2026-12-24 사용자 지시(알림 정리 — "카카오톡으로는 더이상 기존 메세지가 오지 않도록 … 수집이 멈춰지거나 시스템이 해결할 수 없는 상태가 되어 멈추거나 멈출 수 있을 때만"):
  알림 글(alerts/watchdog.txt)은 모두 웹판 알림함으로 가고, 카카오톡은 통 첫 줄에 종류를 밝힌 것만 간다(kakao_send.py 가 읽고 그 줄은 보내지 않음).
    !halt:stop   수집 멈춤 — 스스로 못 살렸을 때(다시 돌리기·넘기기·다시 출발로 풀린 것은 '[자동 복구]' 글로 알림함에만). 풀릴 때까지 24시간마다 다시
    !halt:stuck  수집이 아닌 문제가 24시간째 그대로일 때(스스로 풀지 못함). 그 뒤로는 사흘마다
    !halt:risk   멈출 위험 — 토큰·키 만료와 갱신 실패 · 한도에 가까워질 때(Cloudflare 요청·저장소 크기) · 같은 실패가 하루 3번 넘게 되풀이될 때. 사흘마다 다시
    !halt:ok     위 셋으로 카카오톡이 나간 문제가 풀렸을 때 '해결' 한 통
  어느 문제가 어느 쪽인지는 아래 klass(). 되풀이 셈은 state/watchdog_hist.json(문제가 열린 때·다시 돌린 때, 48시간치).
2026-11-26: 업그레이드 에이전트(UPGRADE_AGENT.md)가 ops/upgrade_queue.json 에 적은 요청 중 '열림(open)·승인됨(approved)'도 수리 요청에 함께 넣는다(키 upgrade:<번호>).
  끝난 요청(done·failed 등)은 빠진다. `python3 watchdog.py --sync-only` 는 감시 점검 없이 수리 요청 파일만 다시 맞춘다(ops-sync.yml).
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time

KST = dt.timezone(dt.timedelta(hours=9))
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
NOW = dt.datetime.now(KST)
BAD = ('failure', 'timed_out', 'startup_failure')
MAX_RERUN = 2
STATE, REQ, MD, KAKAO = 'state/watchdog.json', 'state/repair_request.json', 'report/watchdog.md', 'alerts/watchdog.txt'
QUEUE = 'ops/upgrade_queue.json'   # 2026-11-26 업그레이드 요청 대기열
REQ_NOTE = '열린 요청이 있을 때만 Claude 수리 에이전트가 일한다(REPAIR_AGENT.md). 문제가 사라지면 watchdog.py 가 지운다. upgrade: 요청은 ops/upgrade_queue.json 에서 끝남으로 바뀌면 빠진다. evolve: 는 진화 장치가 찾은 조용한 고장(ops/evolve/out/found.json 에서 번호가 붙거나 풀리면 빠진다). 새 요청이 열리면 ops/wake_repair.py 가 수리 에이전트를 바로 부른다(열쇠가 있을 때).'

# 2026-12-24 알림 정리: 문제 갈래 — 'col' 수집(받아 쌓는 일이 멈춤) · 'risk' 멈출 위험 · 'sys' 그 밖(계산·게시·알림 보내기 등).
# 수집 워크플로(실패가 곧 받기 멈춤인 것). 새 수집 워크플로를 RUNS 에 넣을 때 여기에도 넣는다. 자료 멈춤(stale:)·실시간(rt:)은 모두 수집으로 본다.
COL_RUNS = {'run:update', 'run:fo', 'run:ai-board', 'run:short', 'run:collect', 'run:uswalls', 'run:occwalls', 'run:flow', 'run:reach-bars', 'run:usx', 'run:usx-rt',
            'run:night-rt', 'run:kofia-pc', 'run:money-rt', 'run:theme-rt', 'run:lead-bars', 'run:lead-rt', 'run:theme-hist', 'run:theme-map', 'run:opt-live',
            'run:stockpat', 'run:stockpat-rt', 'run:watch-rt', 'run:money-roll', 'run:money-us', 'run:money-us-rt', 'run:watch-vph',
            'run:samsung-daily'}   # 2026-12-29 U-1227-6 ②: 12/25 에 RUNS 에만 넣고 여기 빠져 있었음
RISK_KEYS = {'run:kis-token', 'stale:kis-token', 'stale:kakao-token', 'run:inbox-tool', 'wake:down', 'clock:down', 'cf:usage', 'mock:ws'}
HIST = 'state/watchdog_hist.json'
REPEAT_N = 3            # 24시간에 이 횟수를 넘게 끊기면(다시 돌림 + 문제 열림) '같은 실패가 되풀이됨'
REPO_MB_WARN = 1800     # 저장소 크기 알림 선(MB) — 운영 점검이 보는 2GB 선의 약 90%
SEG_CLS = {'rt:seg': 'sys'}   # 2026-12-24 U-1224-12: check_rt_seg 가 고쳐 씀


def klass(key):
    if key in SEG_CLS: return SEG_CLS[key]      # 2026-12-24 U-1224-12: rt:seg 는 check_rt_seg 가 정함(한 토막 = 그 밖 · 같은 파일 두 토막 내리 = 수집)
    if key in RISK_KEYS or key.startswith(('limit:', 'expiry:')): return 'risk'
    if key in COL_RUNS or key.startswith(('stale:', 'rt:')) or key == 'src:money-rt': return 'col'
    return 'sys'


# 워크플로 실패 감시: need = 연속 실패 몇 번이면 문제로 보나, grace_h = 실패 뒤 주인이 스스로 고칠 시간, rerun = GitHub 에서 다시 돌려도 되는가(safe_jobs 가 있으면 그 작업만 실패했을 때)
RUNS = [
    dict(key='run:update', wf='update.yml', br='main', label='코스피 대시보드 갱신', need=2, grace_h=0, rerun=False, repair=True, why='하루 3번씩 예약된 다음 실행이 재시도 역할'),
    dict(key='run:fo', wf='fo-dashboard.yml', br='main', label='선물옵션 대시보드 갱신', need=1, grace_h=0, rerun=True, safe_jobs=['build'], repair=True),
    dict(key='run:ai-board', wf='ai-board.yml', br='main', label='AI 경고판 계산(원자료 수집 포함)', need=2, grace_h=0, rerun=True, repair=True, why='하루 여러 번 도는 다음 실행이 재시도 역할'),
    dict(key='run:audit', wf='audit.yml', br='main', label='신호·종목 명단 검증', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:short', wf='short-backfill.yml', br='main', label='공매도 수집', need=1, grace_h=0, rerun=False, repair=True),
    dict(key='run:lab-a', wf='deriv-lab.yml', br='deriv-research', label='연구소 갈래 A 라운드', need=1, grace_h=3, rerun=False, repair=True),
    dict(key='run:lab-b', wf='deriv-lab-b.yml', br='deriv-research', label='연구소 갈래 B 라운드', need=1, grace_h=3, rerun=False, repair=True),
    dict(key='run:lab-d', wf='deriv-lab-d.yml', br='deriv-research', label='연구소 갈래 D 라운드', need=1, grace_h=3, rerun=False, repair=True),
    dict(key='run:usk', wf='usk.yml', br='main', label='미국·한국 연동 계산', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:criteria', wf='criteria-study.yml', br='deriv-research', label='통과 기준 검증 계산', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:uni', wf='uni-lab.yml', br='main', label='통합 예측 연구소 계산(정해진 시각)', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:uni-push', wf='uni-lab.yml', br='deriv-research', label='통합 예측 연구소 계산(실험)', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:collect', wf='deriv-research.yml', br='deriv-research', label='선물·옵션 원자료 수집(KRX)', need=1, grace_h=3, rerun=False, repair=False),
    dict(key='run:lab-notify', wf='deriv-notify.yml', br='deriv-research', label='연구소 카카오 알림', need=1, grace_h=0, rerun=False, repair=True),
    # 2026-11-24: 미국 옵션 아침 추정(화~토 07:40 카톡)과 공개 시각 측정
    dict(key='run:uswalls', wf='us-walls.yml', br='main', label='미국 옵션 아침 추정(07:40 카톡)', need=1, grace_h=0, rerun=True, repair=True, event='schedule'),
    dict(key='run:occwalls', wf='occ-walls.yml', br='main', label='미국 옵션 공식 확정(OCC, 낮 카톡)', need=1, grace_h=0, rerun=True, repair=True, event='schedule'),
    # 2026-11-26: 장중 도달 확률(06:50판 — 옛 08:30판)·장중 선물 수급 수집(09:10판 포함)
    dict(key='run:reach', wf='reach.yml', br='main', label='장중 도달 확률(06:50판·검증)', need=1, grace_h=0, rerun=True, repair=True),
    dict(key='run:flow', wf='intraday-flow.yml', br='main', label='장중 선물 수급 수집·09:10판', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='수집 시간대가 지나면 다시 돌려도 의미 없음'),
    # 2026-12-01: 장중 도달 확률 새 판 — 1분봉 더하기·다시 학습(평일 16:35), 20:10판(평일 20:07). 08:10·08:50·10:00·13:00·14:50·15:40판은 intraday-flow 작업 안에서 계산
    dict(key='run:reach-bars', wf='reach-bars.yml', br='main', label='장중 도달 확률 새 판 자료·모형', need=1, grace_h=0, rerun=True, repair=True, why='받은 날은 건너뛰므로 다시 돌려도 안전'),
    dict(key='run:reach-night', wf='reach-night.yml', br='main', label='장중 도달 확률 20:10판', need=1, grace_h=0, rerun=False, repair=True, why='20시대가 지나면 다시 돌려도 의미 없음'),
    dict(key='run:pubwatch', wf='pub-watch.yml', br='main', label='미국 옵션 공개 시각 측정', need=2, grace_h=0, rerun=False, repair=True, why='한 시간마다 도는 다음 실행이 재시도 역할'),
    # 2026-11-30 업그레이드 요청 U-1129-4: 불릴 때 한 번만 도는 카톡 워크플로 2개 — 실패하면 그 카톡이 사라지므로 알림 + 수리 요청. 다음 실행이 성공하면 스스로 닫힘
    dict(key='run:ops-notify', wf='ops-notify.yml', br='main', label='운영 점검 카톡 보내기', need=1, grace_h=0, rerun=False, repair=True, why='이미 나간 글이 한 번 더 갈 수 있음 — 실패 로그에 발송 200 이 없을 때만 손으로 한 번 다시 실행'),
    dict(key='run:ai-alert', wf='ai-board-alert.yml', br='main', label='AI 경고판 변동 카톡 보내기', need=1, grace_h=0, rerun=False, repair=True, why='이미 나간 글이 한 번 더 갈 수 있음 — 실패 로그에 발송 200 이 없을 때만 손으로 한 번 다시 실행'),    # 2026-12-01 업그레이드 요청 U-1201-2
    # 2026-12-02: 통합 결론(verdict/) — 저장소 파일만 읽는 계산(로그인·카톡 없음)이라 다시 돌려도 안전
    dict(key='run:verdict', wf='verdict.yml', br='main', label='통합 결론 계산', need=1, grace_h=0, rerun=True, repair=True, why='저장소 파일만 읽어 다시 돌려도 안전 — 값이 같으면 아무것도 바꾸지 않음'),
    # 2026-12-02 사용자 지시 "쓸 수 있는 에이전트를 전부 연동": 야간선물 실시간(18:00·23:57 출발). 다시 돌리면 남은 야간장만 돌고 야간장 밖이면 바로 끝나므로 안전(조회만, 웹소켓·KRX·카톡 없음)
    # 2026-12-08 사용자 요청 "미국장 운영시간 변화로 업그레이드": 미국 23시간 분봉(화~금 07:27 · 토 10:12 · 평일 15:49·18:07). 한국 장중에 한국투자 조회 한도를 실시간 수집과 나눠 쓰지 않으려고 감시가 다시 돌리지는 않는다
    dict(key='run:usx', wf='usx.yml', br='main', label='미국 23시간 분봉·세션 요약', need=2, grace_h=0, rerun=False, repair=True, why='다음 예약 실행이 빠진 날을 이어 받음(us-bars 가지 state.json 의 pending) — 장중에는 다시 돌리지 않음'),
    # 2026-12-09 업그레이드 요청 U-1208-7(사용자 승인): 미국 낮 시세 실시간 중계(07:58·11:59·15:59 출발) + 급변 카톡(불릴 때만)
    dict(key='run:usx-rt', wf='usx-rt.yml', br='main', label='미국 낮 시세 실시간 중계', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음 — 한국 장중에는 손으로 돌리지 않음(한국투자 조회 한도)'),
    dict(key='run:usx-alert', wf='usx-alert.yml', br='main', label='미국 낮 시세 급변 카톡 보내기', need=1, grace_h=0, rerun=False, repair=True, why='이미 나간 글이 한 번 더 갈 수 있음 — 실패 로그에 발송 200 이 없고 알림 글이 60분 안의 것일 때만 손으로 한 번 다시 실행(늦은 알림은 스스로 건너뜀)'),
    dict(key='run:night-rt', wf='night-rt.yml', br='main', label='야간선물 실시간 중계', need=1, grace_h=0, rerun=True, repair=True, why='다시 돌리면 남은 야간장만 돎 — 야간장 밖이면 바로 끝남'),
    dict(key='run:kofia-pc', wf='kofia-pc.yml', br='main', label='금투협 PC 사본 받기', need=1, grace_h=0, rerun=True, repair=True, why='같은 자료를 다시 합치는 것이라 다시 돌려도 안전 — KRX·카톡 없음'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:money', wf='money.yml', br='main', label='돈의 흐름 계산', need=2, grace_h=0, rerun=False, repair=True, why='KRX 로그인이 들어갈 수 있음 — 다음 대시보드 갱신 뒤 실행이 채움'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:money-rt', wf='money-rt.yml', br='main', label='돈의 흐름 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:theme', wf='theme.yml', br='main', label='테마 강세 통계', need=1, grace_h=0, rerun=True, repair=True, why='저장소 자료만 읽어 다시 돌려도 안전 — 한국투자·KRX 안 부름'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:theme-rt', wf='theme-rt.yml', br='main', label='테마 강세 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),
    # 2026-12-07 태양·그림자(lead) 추가
    dict(key='run:lead', wf='lead.yml', br='main', label='태양·그림자 과거 검증', need=1, grace_h=0, rerun=True, repair=True, why='저장소 자료만 읽어 다시 돌려도 안전 — 한국투자·KRX 안 부름'),
    dict(key='run:lead-bars', wf='lead-bars.yml', br='main', label='태양·그림자 그날 1분봉 받기', need=2, grace_h=0, rerun=False, repair=True, why='다음 날 실행이 빠진 날을 다시 받음'),
    dict(key='run:lead-rt', wf='lead-rt.yml', br='main', label='태양·그림자 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:theme-hist', wf='theme-hist.yml', br='main', label='테마 강세 과거 자료', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='한국투자 조회가 많음 — 다음 날 이어 받음'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:theme-map', wf='theme-map.yml', br='main', label='테마·업종 구성표', need=2, grace_h=0, rerun=False, repair=True, event='schedule', why='네이버를 천천히 받음 — 막히면 앞 표를 그대로 씀'),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='run:judge', wf='judge.yml', br='main', label='예측 검증 채점', need=1, grace_h=0, rerun=False, repair=False, why='예측 검증단(평일 18:37 Claude)이 확인·다시 부름 — 채점 기준·장부는 검증단 담당'),
    # 2026-12-06 업그레이드 요청 U-1206-3
    dict(key='run:paper', wf='paper.yml', br='main', label='모의투자 연구소 계산', need=2, grace_h=0, rerun=False, repair=False, why='모의투자 연구소 예약 작업(평일 21:37)이 확인·다시 부름 — 잠금 규칙·장부는 그 작업 담당'),
    # 2026-12-28 사용자 요청(10시 이후 선물 창의 실시간 칸 · 상위 10위 종목 표): 둘 다 한국투자·KRX 를 부르지 않음
    dict(key='run:paper-live', wf='paper-live.yml', br='main', label='모의투자 연구소 오늘 선물 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),
    dict(key='run:paper-top', wf='paper-top.yml', br='main', label='모의투자 연구소 상위 10위 종목 계산', need=1, grace_h=0, rerun=True, repair=True, why='저장소 자료와 네이버 공개 분봉만 읽어 다시 돌려도 안전 — 이미 받은 날은 다시 받지 않음'),
    # 2026-12-14 업그레이드 요청 U-1213-7: pc-watchdog 예약을 내려(손 실행만) 이 줄도 끔 — 수집을 다시 시작하면 # 를 지워 되살림
    # dict(key='run:pc-watchdog', wf='pc-watchdog.yml', br='main', label='PC 분봉 수집기 감시', need=1, grace_h=0, rerun=False, repair=False, event='schedule', why='이미 보낸 카톡이 다시 갈 수 있음 — 다음 날 07:05 에 다시 봄'),   # 2026-12-07 업그레이드 요청 U-1207-3
    dict(key='run:fpanic-yearly', wf='fpanic-yearly.yml', br='main', label='외국인 투매 신호 그해 조합 뽑기(1월 1일)', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='1월 3일 예비 실행이 있음 — 이미 뽑았으면 건너뜀'),   # 2026-12-07 업그레이드 요청 U-1207-3
    dict(key='run:opt-live', wf='opt-live.yml', br='main', label='선물옵션 행사가별 장중·마감 뒤 임시값', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음 — 마감 뒤 값은 19:17 fo-dashboard KRX 값이 대신함'),   # 2026-12-08 업그레이드 요청 U-1208-4
    dict(key='run:lab-ledger', wf='lab-ledger.yml', br='main', label='대시보드 연구소 매일 계산', need=1, grace_h=0, rerun=False, repair=False, event='schedule', why='연구소 총괄(월~토 22:40)이 확인·다시 부름 — 잠금 파일은 그 작업 담당'),   # 2026-12-08 업그레이드 요청 U-1208-4
    dict(key='run:paper-long', wf='paper-long.yml', br='main', label='모의투자 12년 일별 사전 시험', need=1, grace_h=0, rerun=False, repair=False, event='schedule', why='한국투자 조회가 있어 장중에 다시 돌리지 않음 — 모의투자 연구 작업(매일 21:37)이 부름'),   # 2026-12-08 업그레이드 요청 U-1208-4
    # 2026-12-09 사용자 요청 "총괄 웹판 — 워크플로·에이전트·도구 각각 하는 일·예약 시간·실시간 업무 상황": 총괄 요약 만들기(저장소 파일만 읽고 hub-data 가지에 덮어씀 — 다시 돌려도 안전)
    dict(key='run:ops-hub', wf='ops-hub.yml', br='main', label='총괄 웹판 요약 만들기', need=2, grace_h=0, rerun=True, repair=True, why='저장소 파일만 읽어 다시 돌려도 안전 — 운영 파일 push·자료 수집 현황 뒤 실행이 곧 다시 만듦'),
    dict(key='run:stockpat', wf='stockpat.yml', br='main', label='종목 패턴 저녁 수집·분석·아침 보정', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='한국투자 조회가 많음 — 다음 저녁 실행이 이어 받음'),   # 2026-12-10 업그레이드 요청 U-1210-2
    dict(key='run:stockpat-rt', wf='stockpat-rt.yml', br='main', label='종목 패턴 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),   # 2026-12-10 업그레이드 요청 U-1210-2
    dict(key='run:watch-rt', wf='watch-rt.yml', br='main', label='관심 100칸 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음'),   # 2026-12-10 업그레이드 요청 U-1210-2
    dict(key='run:vp', wf='vp.yml', br='main', label='매물대 계산', need=2, grace_h=0, rerun=False, repair=True, why='다른 워크플로가 끝날 때마다 다시 돎 — 다음 실행이 채움'),   # 2026-12-10 업그레이드 요청 U-1210-2
    # 2026-12-24 업그레이드 요청 U-1224-1: 12/24 06:10 토큰 갱신이 한국투자·카카오 둘 다 못 붙는 러너에 걸려 실패했는데 실패 카톡도 못 가고 감시 목록 밖이라 조용히 지나감
    dict(key='run:kis-token', wf='kis-token.yml', br='main', label='한국투자 토큰 보관함 갱신', need=1, grace_h=0, rerun=True, repair=True, why='보관함 남은 수명을 보고 필요할 때만 받으므로 다시 돌려도 안전 — 실패 카톡이 같은 러너에서 막힐 수 있음'),
    dict(key='run:money-roll', wf='money-roll.yml', br='main', label='돈의 흐름 선물 롤오버 수집(만기 주간)', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음 — 만기 주간이 아니면 몇 초에 끝남'),   # 2026-12-11 업그레이드 요청 U-1211-2
    dict(key='run:watch-alert', wf='watch-alert.yml', br='main', label='관심 100칸 목표가 카톡 보내기', need=1, grace_h=0, rerun=False, repair=True, why='이미 나간 글이 한 번 더 갈 수 있음 — 다시 돌리지 않음(15분 넘은 알림은 스스로 건너뜀)'),   # 2026-12-11 업그레이드 요청 U-1211-2
    # 2026-12-16 뺌: run:xray — X-Ray 검증 12/15 로 끝, xray 예약 내림(손 실행만, 사용자 U-1213-13 ③)
    dict(key='run:fut-study', wf='fut-study.yml', br='main', label='선물 입출강도 1초~3분 연구(평일 16:27 낮 · 화~토 08:23 밤)', need=1, grace_h=0, rerun=True, repair=True, event='schedule', why='릴리스 기록만 읽어 다시 돌려도 안전 — 한국투자 계좌·KRX 안 부름(결과 md 는 같은 이름 덮어씀)'),   # 2026-12-16 사용자 "선물 입출강도"(U-1213-13 ③)
    dict(key='run:bestfit', wf='bestfit.yml', br='main', label='판별 가장 잘 맞는 부분(토 11:37)', need=1, grace_h=0, rerun=True, repair=True, why='저장소·선물옵션 원자료만 읽어 다시 돌려도 안전 — 한국투자·KRX·카톡 없음'),  # 2026-12-14 업그레이드 요청 U-1214-1
    dict(key='run:money-us', wf='money-us.yml', br='main', label='돈의 흐름 미국판 늦은 자료 수집', need=1, grace_h=0, rerun=True, repair=True, why='공개 주소만 읽음 — 로그인·키·한국투자 없음, 다시 돌려도 안전'),   # 2026-12-17 업그레이드 요청 U-1217-2
    dict(key='run:money-us-rt', wf='money-us-rt.yml', br='main', label='돈의 흐름 미국판 실시간', need=1, grace_h=0, rerun=False, repair=True, event='schedule', why='시간대가 지나면 다시 돌려도 의미 없음 — 한국투자 조회 한도'),   # 2026-12-17 업그레이드 요청 U-1217-2
    dict(key='run:watch-vph', wf='watch-vph.yml', br='main', label='관심 100칸 날짜별 기록', need=1, grace_h=0, rerun=True, repair=True, why='중계 공개 읽기·릴리스 원문만 — 한국투자 호출 없음, 값마다 큰 쪽으로 합쳐 다시 돌려도 안전'),   # 2026-12-17 업그레이드 요청 U-1217-2
    dict(key='run:watch-flowhit', wf='watch-flowhit.yml', br='main', label='관심 100칸 입출강도 맞힘 점수(평일 16:33·20:47)', need=1, grace_h=0, rerun=True, repair=True, event='schedule', why='릴리스 원문·중계 공개 읽기만 — 한국투자 호출 없음, 같은 날 다시 돌려도 같은 값이면 그대로'),   # 2026-12-18 업그레이드 요청 U-1218-1
    dict(key='run:web-gate', wf='web-gate.yml', br='main', label='웹판 잠금 관문 배포', need=2, grace_h=0, rerun=True, repair=True, skip_skipped=True, why='docs/ 를 관문에 다시 올릴 뿐 — 같으면 건너뜀'),   # 2026-12-17 업그레이드 요청 U-1217-2(skipped 실행이 절반이라 세지 않음)
    # 2026-12-24 사용자 지시(알림 정리): 알림 경로 점검(매일 07:53 — 알림함 넣기·읽기 + 카카오 토큰 갱신 확인). 실패 = 알림이 나가지 못할 수 있음 → 멈출 위험
    dict(key='run:inbox-tool', wf='inbox-tool.yml', br='main', label='알림 경로 점검(알림함·카카오 토큰)', need=1, grace_h=0, rerun=True, repair=True, event='schedule', why='시험 글만 넣고 읽음 — 다시 돌려도 안전(같은 글은 한 번만 나감)'),
    dict(key='run:samsung-daily', wf='samsung-daily.yml', br='main', label='삼성전자 분석창 일별 수집(평일 21:17·화~토 06:57)', need=1, grace_h=0, rerun=True, repair=True, event='schedule', why='한국투자 조회 20건 안팎·KRX 로그인 없음 — 다시 돌려도 같은 날 자료를 다시 이음'),   # 2026-12-25 업그레이드 요청 U-1225-1
    dict(key='run:samsung-intraday', wf='samsung-intraday.yml', br='main', label='삼성전자 분석창 하루치 처리(관심 100칸 토막 끝)', need=1, grace_h=0, rerun=True, repair=True, why='GitHub 릴리스 기록만 읽음(한국투자·KRX 없음) — 다시 돌려도 같은 날을 다시 만듦'),   # 2026-12-25 업그레이드 요청 U-1225-1
    dict(key='run:stocks-daily', wf='stocks-daily.yml', br='validation', label='방어종목 통합 명단 갱신(평일 20:25 요청)', need=1, grace_h=0, rerun=False, repair=True, why='KRX 로그인이 들어감 — 감시가 스스로 다시 돌리지 않음. 수리 에이전트가 KRX 줄(krx-lock)을 거쳐 한 번 다시 돌리거나, 다음 평일 20:25 요청이 이어받음'),   # 2026-12-25 업그레이드 요청 U-1225-2
]
# 자료 멈춤 감시: rule = age(max_h 시간 넘게 그대로면 멈춤) | trading_am(거래일 11:30 뒤인데 오늘 갱신 없음) | weekday_pm(평일 21:30 뒤인데 오늘 19시 뒤 갱신 없음)
#                | us_am(화~토 08:40 뒤인데 오늘 06:30 뒤 갱신 없음 — 미국 장 다음 날 아침 자료) | us_pm(화~토 16:30 뒤인데 오늘 09:00 뒤 갱신 없음 — OCC 확정)
#                | trading_by(거래일 by(HH:MM) 뒤인데 오늘 갱신 없음 — 2026-12-29 업그레이드 요청 U-1229-1: 아침 판을 장 전에 찾기)
FRESH = [
    dict(key='stale:kospi', br='main', path='docs/meta.json', label='코스피 대시보드 웹판', rule='trading_am', repair=True),
    dict(key='stale:ai', br='main', path='out/ai_feed.csv', label='AI 경고판 원자료', rule='age', max_h=30, repair=True),
    dict(key='stale:ai-board', br='main', path='ai_board/status.json', label='AI 경고판 계산 결과', rule='age', max_h=30, repair=True),
    dict(key='stale:fo', br='main', path='docs/fo/data', label='선물옵션 대시보드 자료', rule='weekday_pm', repair=True),
    # 2026-11-24: Signal A 프로젝트 동안 갈래 A·B·D 총괄 예약을 멈춰 두었으므로(사용자 지시) 이 세 줄의 '세션이 돌지 않음' 감시도 끈다. 예약을 다시 켜면 주석을 풀 것
    # dict(key='stale:lab-a', br='deriv-research', path='deriv/lab/state/latest_status.json', label='연구소 갈래 A(총괄 세션)', rule='age', max_h=15, repair=False, hint='Claude 예약 세션이 돌지 않음(사용량 한도일 수 있음)'),
    # dict(key='stale:lab-b', br='deriv-research', path='deriv/lab/state_b/latest_status.json', label='연구소 갈래 B(총괄 세션)', rule='age', max_h=16, repair=False, hint='Claude 예약 세션이 돌지 않음(사용량 한도일 수 있음)'),
    # dict(key='stale:lab-d', br='deriv-research', path='deriv/lab/state_d/latest_status.json', label='연구소 갈래 D(총괄 세션)', rule='age', max_h=12, repair=False, hint='Claude 예약 세션이 돌지 않음(사용량 한도일 수 있음)'),
    # 2026-12-29 업그레이드 요청 U-1229-1: trading_am(11:30) → trading_by 07:30. 12/28 은 06:50판이 빠진 것을 11:38 에야 찾아(4시간 48분 뒤) 장 전에 다시 만들지 못했음.
    #   평소 06:31 실행이 06:32~06:33 에 올리므로 07:37 감시에서 봄. 늦은 개장일(2027-01-04)도 reach.yml 06:50판 실행·live.py --pre 는 그대로 돌아 뺄 날 없음
    dict(key='stale:reach', br='main', path='docs/reach/data/pre.json', label='장중 도달 확률 06:50판', rule='trading_by', by='07:30', repair=True),
    dict(key='stale:usk', br='deriv-research', path='deriv/us/out/dash.json', label='미국·한국 연동 자료(웹판 10절)', rule='age', max_h=40, repair=True, skip_weekend=True),   # 2026-12-09 업그레이드 요청 U-1207-4: 토·일 시간은 빼고 셈(토 07:27 ~ 월 19:27 쉬는 예약이라 주말마다 거짓 경보)
    dict(key='stale:uswalls', br='main', path='uswalls/latest.json', label='미국 옵션 아침 추정(웹판 11절)', rule='us_am', repair=True),
    dict(key='stale:occwalls', br='main', path='uswalls/occ_latest.json', label='미국 옵션 공식 확정(웹판 11절)', rule='us_pm', repair=True),
    # 2026-11-26 업그레이드 요청 U-1126-1: 방어종목 통합 명단 웹판(stocks-daily 가 매 거래일 갱신).
    # 2026-12-20 업그레이드 요청 U-1220-3: 80 → 128시간(다른 'age' 줄과 같은 기준) — 평일 휴장이 끼면 80시간을 넘김(12/24 저녁 → 12/28 저녁 96시간, 12/30 저녁 → 1/4 저녁 120시간). 128시간 = 연말 휴장을 넘기는 기준
    dict(key='stale:stocks', br='main', path='docs/stocks/stocks.json', label='방어종목 통합 명단 웹판', rule='age', max_h=128, repair=True),
    # 2026-11-29 업그레이드 요청 U-1128-3: 선물·옵션 원자료(fo-dashboard 가 평일 저녁 이어받음). 128시간 = 연말 휴장(12/31·1/1, 수 저녁 → 다음 월 저녁 약 120시간)을 넘기는 기준. 알림만(수리 요청은 열지 않음)
    dict(key='stale:deriv-data', br='deriv-research', path='deriv/data', label='선물·옵션 원자료', rule='age', max_h=128, repair=False, hint='fo-dashboard 의 KRX 이어받기 실행 확인 — 수리 에이전트는 deriv/collect.py·deriv/trigger.txt 를 건드리지 않음'),
    # 2026-11-30 업그레이드 요청 U-1129-4: 장중 분봉 기록 가지(Claude 예약 「장중 분봉 매일 쌓기」 평일 16:13 만 채움). 128시간 = 연말 휴장(12/31·1/1, 수 16시 → 다음 월 16시 120시간)을 넘기는 기준. 알림만(수리 요청은 열지 않음)
    dict(key='stale:intraday', br='intraday-data', path='intraday', label='장중 분봉 기록', rule='age', max_h=128, repair=False, hint='Claude 예약 「장중 분봉 매일 쌓기」(평일 16:13)가 돌았는지 확인'),    # 2026-12-01 업그레이드 요청 U-1201-2
    dict(key='stale:kofia-pc', br='main', path='data/kofia_pc', label='금투협 PC 사본', rule='age', max_h=128, repair=False, hint='PC 분봉 수집기(금투협 읽기 스레드)가 켜져 있는지 — 금투협은 평일 하루 한 번 새 기준일, 주말·휴일엔 안 바뀜'),
    # 2026-12-02 사용자 지시 "에이전트 전부 연동": 통합 결론 웹판 자료(거래일마다 바뀜)·야간선물 분 기록(야간장이 끝날 때 저장). 128시간 = 연말 휴장을 넘기는 기준
    dict(key='stale:verdict', br='main', path='docs/verdict/data', label='통합 결론 웹판 자료', rule='age', max_h=128, repair=True),
    dict(key='stale:night-rt', br='intraday-flow', path='flow', label='야간선물·장중 수급 기록 가지', rule='age', max_h=128, repair=False, hint='night-rt·intraday-flow 가 돌았는지 확인'),
    # 2026-12-02 업그레이드 요청 U-1202-1
    dict(key='stale:reach-am', br='main', path='docs/reach/data/b1000.json', label='장중 도달 확률 10:00판', rule='trading_am', repair=True),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='stale:money', br='main', path='docs/money/data/money.json', label='돈의 흐름 웹판 자료', rule='age', max_h=128, repair=True),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='stale:theme', br='main', path='docs/theme/data/theme.json', label='테마 강세 웹판 통계', rule='age', max_h=128, repair=True),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='stale:theme-data', br='theme-data', path='grp5', label='테마 강세 5분 기록 가지', rule='age', max_h=128, repair=False, hint='theme-rt 저장 단계·theme-hist 가 돌았는지 확인'),
    # 2026-12-07 태양·그림자(lead) 추가
    dict(key='stale:lead', br='main', path='docs/lead/data/lead.json', label='태양·그림자 웹판 자료', rule='age', max_h=128, repair=True),
    # 2026-12-04 업그레이드 요청 U-1204-2
    dict(key='stale:judge', br='main', path='docs/judge/data/daily.json', label='예측 검증 매일 채점', rule='age', max_h=128, repair=False, hint='judge(평일 17:51)·예측 검증단(18:37)이 돌았는지 확인'),
    # 2026-12-06 업그레이드 요청 U-1206-3
    dict(key='stale:paper', br='main', path='docs/paper/data/paper.json', label='모의투자 연구소 웹판 자료', rule='age', max_h=128, repair=False, hint='paper(평일 21:11)·모의투자 연구소 예약 작업(21:37)이 돌았는지 확인'),
    # 2026-12-06 업그레이드 요청 U-1206-3 · 2026-12-24 U-1224-1: 30 → 22시간(토큰 수명 24시간이 끝나기 전에 알림. 평소 가장 오래된 나이는 06:10 직전 17.5시간,
    #   손으로 받은 다음 날 새벽은 06:10 까지 최대 23.5시간이 될 수 있어 20 이 아니라 22 — 12/24 08:53 손 갱신 → 12/25 05:37 감시 때 20.7시간)
    dict(key='stale:kis-token', br='kis-token', path='token.json', label='한국투자 토큰 보관함', rule='age', max_h=22, repair=False, hint='kis-token(매일 06:10 깨우기)이 돌았는지 확인 — 멈추면 한투 작업이 토큰을 따로 받아 한투 카톡이 늘어남'),
    # 2026-12-10 업그레이드 요청 U-1210-2
    dict(key='stale:stockpat', br='main', path='docs/stockpat/data/stockpat.json', label='종목 패턴 웹판 자료', rule='age', max_h=128, repair=True),
    # 2026-12-10 업그레이드 요청 U-1210-2
    dict(key='stale:vp', br='main', path='docs/vp/data/vp.json', label='매물대 웹판 자료', rule='age', max_h=128, repair=True),
    # 2026-12-24 사용자 지시(알림 정리 — 토큰·키 만료 미리 알림): 카카오 refresh 토큰은 60일. 남은 날이 한 달 아래면 갱신 때 새 토큰이 오고 state/kakao_token.json 이 커밋된다.
    #   50일(1,200시간) 넘게 커밋이 없으면 연장이 안 되고 있는 것 — 60일에 끊기기 전에 알린다(멈출 위험).
    dict(key='stale:kakao-token', br='main', path='state/kakao_token.json', label='카카오 토큰 연장', rule='age', max_h=1200, repair=False, hint='60일이면 카카오톡 알림이 끊김 — kakao_auth.py 를 다시 실행해 KAKAO_REFRESH_TOKEN 을 바꿔야 함'),
]


def gh(*args, parse=True):
    r = subprocess.run(['gh', *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0: raise RuntimeError((r.stderr or r.stdout).strip()[:200])
    return json.loads(r.stdout) if parse else r.stdout


def t(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(KST)


def trading_day(d):
    try: hol = set(json.load(open('pkg/holidays_kr.json', encoding='utf-8')).get('holidays', []))
    except Exception: hol = set()
    return d.weekday() < 5 and d.isoformat() not in hol


# 2026-12-06 업그레이드 요청 U-1206-7: 작업 시간 제한(timeout-minutes)에 걸려 끊긴 실행도 '취소'로 끝나므로 따로 가려낸다.
# 끝난 지 36시간 안의 취소 실행만, 실제로 돌기 시작한(steps 가 있는) 작업이 30분 이상 돌다 취소된 것이 있으면 시간 초과로 본다.
# 줄에서 기다리다 밀려난 작업은 steps 가 비어 있고, 늦게 온 예약이 스스로 취소한 실행은 1분 안에 끝난다. 읽기 실패·36시간 지난 것은 False.
# 2026-12-29 수리(run:paper-live): 30분 넘게 돈 취소라도 사람·다음 토막이 취소한 것은 시간 초과가 아니다(52412052512 — 새 코드로 넘겨받으며 손으로 취소). ops/audit.py 와 같은 글(작업 주석)로 가린다.
#   주석을 읽지 못하거나 비어 있으면 전처럼 시간 초과로 본다(놓치지 않는 쪽). watchdog.yml 의 checks: read 가 이 읽기에 쓰인다.
TIMEOUT_MSG = 'exceeded the maximum execution time'


def cut_by_limit(job):
    try: an = gh('api', f'repos/{REPO}/check-runs/{job["id"]}/annotations?per_page=50')
    except Exception as ex:
        print('작업 주석 읽기 실패(시간 초과로 봄)', job.get('id'), ex)
        return True
    return not an or any(TIMEOUT_MSG in (x.get('message') or '') for x in an)


def timed_out(r):
    try:
        if r.get('conclusion') != 'cancelled': return False
        if (NOW - t(r['updated_at'])).total_seconds() > 36 * 3600: return False
        jobs = gh('api', f'repos/{REPO}/actions/runs/{r["id"]}/jobs?per_page=50').get('jobs', [])
        for j in jobs:
            if j.get('conclusion') != 'cancelled' or not j.get('steps'): continue
            if not j.get('started_at') or not j.get('completed_at'): continue
            if (t(j['completed_at']) - t(j['started_at'])).total_seconds() >= 30 * 60 and cut_by_limit(j): return True
        return False
    except Exception as ex:
        print('시간 초과 확인 실패', r.get('id'), ex)
        return False


def check_run(c, st):
    """돌려주는 값: (문제 글 or None, 방금 다시 돌렸는지)"""
    if c.get('event') == 'schedule':   # 예약 실행만 본다(손으로 돌린 시험 실행은 빼기). 2026-11-26: 깨우기 장치(ops/wake)가 부른 실행(이름에 '깨우기')도 예약 실행으로 본다
        rs = gh('api', f'repos/{REPO}/actions/workflows/{c["wf"]}/runs?branch={c["br"]}&per_page=20').get('workflow_runs', [])
        # 2026-12-02 업그레이드 요청 U-1202-1: 정시 시계(cfclock)가 부른 실행(이름에 '정시 시계')도 예약 실행으로 본다
        rs = [r for r in rs if r['event'] == 'schedule' or (r['event'] == 'workflow_dispatch' and ('깨우기' in (r.get('display_title') or '') or '정시 시계' in (r.get('display_title') or '')))][:6]
    else:
        ev = f'&event={c["event"]}' if c.get('event') else ''   # event 가 있으면 그 실행만 본다
        rs = gh('api', f'repos/{REPO}/actions/workflows/{c["wf"]}/runs?branch={c["br"]}&per_page={30 if c.get("skip_skipped") else 6}{ev}').get('workflow_runs', [])
    if c.get('skip_skipped'):   # 2026-12-17 업그레이드 요청 U-1217-2: 건너뛴(skipped) 실행은 세지 않음(web-gate — 건너뜀이 절반이라 실패를 가리지 않게). 다른 줄은 그대로
        rs = [r for r in rs if r.get('conclusion') != 'skipped'][:6]
    if not rs: return None, False
    if rs[0]['status'] != 'completed': return ('__keep__' if c['key'] in st else None), False     # 지금 도는 중(재시도 포함) — 판단 미룸
    # 2026-12-06 업그레이드 요청 U-1206-7: 취소 실행 중 시간 제한에 걸려 끊긴 것은 남겨 실패로 본다(여기까지 남은 cancelled 는 시간 초과뿐)
    done = [r for r in rs if r['status'] == 'completed' and (r['conclusion'] != 'cancelled' or timed_out(r))][:c['need']]
    if len(done) < c['need'] or not all(r['conclusion'] in BAD or r['conclusion'] == 'cancelled' for r in done): return None, False
    last = done[0]; age_h = (NOW - t(last['updated_at'])).total_seconds() / 3600
    if age_h < c['grace_h']: return ('__keep__' if c['key'] in st else None), False
    n = st.get(c['key'], {}).get('reruns', 0)
    # 2026-12-06 업그레이드 요청 U-1206-7: 시간 초과로 끊긴 실행은 자동으로 다시 돌리지 않음
    if c['rerun'] and last['conclusion'] != 'cancelled' and n < MAX_RERUN and last.get('run_attempt', 1) <= MAX_RERUN:
        ok = True
        if c.get('safe_jobs'):
            jobs = gh('api', f'repos/{REPO}/actions/runs/{last["id"]}/jobs?per_page=50').get('jobs', [])
            ok = all(j['name'] in c['safe_jobs'] for j in jobs if j.get('conclusion') in BAD)
        if ok:
            try:
                if os.environ.get('WATCHDOG_DRY') == '1': raise RuntimeError('시험 실행 — 다시 돌리지 않음')
                gh('run', 'rerun', str(last['id']), '--failed', '-R', REPO, parse=False)
                st.setdefault(c['key'], {})['reruns'] = n + 1
                return f'__rerun__{n + 1}', True
            except Exception as ex:
                print('다시 돌리기 실패', c['wf'], ex)
    if last['conclusion'] == 'cancelled':   # 2026-12-06 업그레이드 요청 U-1206-7: 시간 초과 글
        return f"{c['label']} 시간 제한에 걸려 끊김({t(last['updated_at']):%m/%d %H:%M}) · 실행 번호 {last['id']}", False
    why = '' if c['rerun'] else f" · 자동 재시도 안 함({c.get('why') or 'KRX 로그인 또는 총괄 세션 담당'})"
    return f"{c['label']} 실패({t(last['updated_at']):%m/%d %H:%M}{', 재시도 ' + str(n) + '번 뒤에도' if n else ''}){why} · 실행 번호 {last['id']}", False


# 2026-12-09 업그레이드 요청 U-1207-4: a~b 사이에 든 토·일(한국 시각 00:00~24:00) 시간 수 — skip_weekend 인 'age' 감시가 이만큼 빼고 잰다(기준 시간·글의 'N시간 전'은 그대로)
def weekend_h(a, b):
    s, d = 0.0, a.date()
    while d <= b.date():
        if d.weekday() >= 5:
            lo = max(a, dt.datetime.combine(d, dt.time(0), KST)); hi = min(b, dt.datetime.combine(d + dt.timedelta(days=1), dt.time(0), KST))
            if hi > lo: s += (hi - lo).total_seconds() / 3600
        d += dt.timedelta(days=1)
    return s


def check_fresh(c):
    cm = gh('api', f'repos/{REPO}/commits?sha={c["br"]}&path={c["path"]}&per_page=1')
    if not cm: return f"{c['label']}: 파일이 없음({c['path']})"
    last = t(cm[0]['commit']['committer']['date']); age_h = (NOW - last).total_seconds() / 3600; stale = False
    if c['rule'] == 'age': stale = (age_h - (weekend_h(last, NOW) if c.get('skip_weekend') else 0)) > c['max_h']   # 2026-12-09 업그레이드 요청 U-1207-4
    elif c['rule'] == 'trading_am': stale = trading_day(NOW.date()) and (NOW.hour, NOW.minute) >= (11, 30) and last.date() < NOW.date()
    elif c['rule'] == 'trading_by': stale = trading_day(NOW.date()) and NOW.strftime('%H:%M') >= c['by'] and last.date() < NOW.date()   # 2026-12-29 업그레이드 요청 U-1229-1
    elif c['rule'] == 'weekday_pm': stale = NOW.weekday() < 5 and (NOW.hour, NOW.minute) >= (21, 30) and last < NOW.replace(hour=19, minute=0, second=0, microsecond=0)
    elif c['rule'] == 'us_pm': stale = 1 <= NOW.weekday() <= 5 and (NOW.hour, NOW.minute) >= (16, 30) and last < NOW.replace(hour=9, minute=0, second=0, microsecond=0)
    elif c['rule'] == 'us_am': stale = 1 <= NOW.weekday() <= 5 and (NOW.hour, NOW.minute) >= (8, 40) and last < NOW.replace(hour=6, minute=30, second=0, microsecond=0)
    return f"{c['label']} 멈춤(마지막 갱신 {last:%m/%d %H:%M}, {age_h:.0f}시간 전){' · ' + c['hint'] if c.get('hint') else ''}" if stale else None


def check_content():
    """수집은 돌았지만 일부 출처를 못 받은 경우(파일 안의 상태 칸) — 기본 가지 checkout 에서 읽는다."""
    out = {}
    try:
        import csv
        bad = [r.get('name') or r.get('key') for r in csv.DictReader(open('out/ai_feed.csv', encoding='utf-8')) if (r.get('status') or '').strip() not in ('정상', '')]
        out['src:ai'] = ('AI 경고판 수집 일부 실패', f"AI 경고판 원자료 {len(bad)}개 항목을 못 받음: {', '.join(bad[:3])}{' 외' if len(bad) > 3 else ''}" if bad else None)
    except Exception as ex: print('AI 경고판 상태 읽기 실패', ex)
    try:
        S = json.load(open('fo/data/status.json', encoding='utf-8')); bad = [k for k, v in S.items() if isinstance(v, dict) and v.get('ok') is False]
        out['src:fo'] = ('선물옵션 대시보드 수집 일부 실패', f"선물옵션 대시보드 미국 자료 {len(bad)}개 출처를 못 받음: {', '.join(bad[:4])}" if bad else None)
    except Exception as ex: print('선물옵션 대시보드 상태 읽기 실패', ex)
    try:   # 2026-11-24: 미국 옵션 아침 추정 — 오늘 실행이 일부/전부 실패로 끝났는지
        U = json.load(open('uswalls/latest.json', encoding='utf-8'))
        fresh = str(U.get('at_kst', ''))[:10] == NOW.strftime('%Y-%m-%d') and not U.get('test')
        bad = fresh and U.get('status') in ('partial', 'fail')
        out['src:uswalls'] = ('미국 옵션 아침 추정 일부 실패', f"미국 옵션 아침 추정 {U.get('status')}: {' / '.join(U.get('errors') or [])[:120]}" if bad else None)
    except Exception as ex: print('미국 옵션 아침 추정 상태 읽기 실패', ex)
    try:   # 2026-11-24: 미국 옵션 공식 확정(OCC) — 오늘 실행이 시간 초과·실패로 끝났는지
        O = json.load(open('uswalls/occ_latest.json', encoding='utf-8'))
        fresh = str(O.get('at_kst', ''))[:10] == NOW.strftime('%Y-%m-%d') and not O.get('test')
        bad = fresh and O.get('status') in ('partial', 'fail', 'timeout')
        out['src:occwalls'] = ('미국 옵션 공식 확정 문제', f"미국 옵션 공식 확정(OCC) {O.get('status')}: {(O.get('note') or ' / '.join(O.get('errors') or []))[:120]}" if bad else None)
    except Exception as ex: print('미국 옵션 공식 확정 상태 읽기 실패', ex)
    # 2026-12-20 업그레이드 요청 U-1220-6: 미국 돈의 흐름 — 수집기는 항목이 실패해도 앞 값을 두고(stale) 성공으로 끝나므로 내용을 본다.
    # '확인 불가'이거나, stale 이면서 마지막으로 받은 때(collected — fail_at 은 실패할 때마다 새로 적혀 '처음 실패한 때'가 남지 않음)가 24시간 넘은 항목이 있으면 수리 요청.
    try:
        M = json.load(open('docs/money-us/data/money_us.json', encoding='utf-8')); bad = []
        for x in M.get('delayed', []):
            if x.get('status') == '확인 불가': bad.append(f"{x.get('name') or x.get('id')}({str(x.get('why') or '')[:40]})")
            elif x.get('status') == 'stale':
                ref = x.get('collected') or x.get('fail_at')
                try: old = (NOW - dt.datetime.strptime(str(ref)[:16], '%Y-%m-%d %H:%M').replace(tzinfo=KST)).total_seconds() > 24 * 3600
                except Exception: old = True
                if old: bad.append(f"{x.get('name') or x.get('id')}({str(x.get('fail_why') or '')[:40]})")
        out['src:money-us'] = ('미국 돈의 흐름 수집 일부 실패', f"미국 돈의 흐름 {len(bad)}개 항목을 못 받음: {', '.join(bad[:2])}{' 외' if len(bad) > 2 else ''}" if bad else None)
    except Exception as ex: print('미국 돈의 흐름 상태 읽기 실패', ex)
    return out


# 2026-12-20 업그레이드 요청 U-1220-6: 그날 호가·체결 원문은 토막 끝에 릴리스(rtrec-YYYY-MM · futrec-YYYY-MM)로 올리는데, 못 올려도 경고만 남기고 성공으로 끝난다.
# 어제가 거래일이면 오늘 08:40 뒤에 어제 원문이 릴리스에 있는지 자산 이름만 본다(rtrec 에 un_<날짜>_* · futrec 에 fx_<날짜>_* 1개 이상). 알림만(수리 요청 없음).
# 어제가 휴장일·주말이거나 08:40 전이면 보지 않고 앞 상태를 둔다('__keep__').
def release_assets(tag):
    try: rid = gh('api', f'repos/{REPO}/releases/tags/{tag}')['id']
    except RuntimeError as ex:
        if '404' in str(ex) or 'Not Found' in str(ex): return []
        raise
    names, page = [], 1
    while page <= 20:
        rows = gh('api', f'repos/{REPO}/releases/{rid}/assets?per_page=100&page={page}')
        names += [a.get('name', '') for a in rows]
        if len(rows) < 100: break
        page += 1
    return names


def check_rec():
    y = NOW.date() - dt.timedelta(days=1)
    keys = {'stale:rtrec': ('rtrec', 'un_', '실시간 원문(★ 종목 통합 호가·체결) 릴리스'), 'stale:futrec': ('futrec', 'fx_', '선물 원문(주식선물 호가·체결) 릴리스')}
    if not trading_day(y) or (NOW.hour, NOW.minute) < (8, 40): return {k: (v[2], '__keep__') for k, v in keys.items()}
    out = {}
    for k, (rel, pre, lab) in keys.items():
        tag = f'{rel}-{y:%Y-%m}'; have = [n for n in release_assets(tag) if n.startswith(f'{pre}{y.isoformat()}_')]
        if not have:
            out[k] = (lab, f"{lab} 빠짐 — {y:%m/%d} {pre}{y.isoformat()}_* 가 {tag} 에 없음 · 토막 끝 올리기 경고 확인"); continue
        miss = rec_missing(have, pre, y)
        out[k] = (lab, f"원문 시간대 빠짐 {y:%m/%d} {pre.rstrip('_')} {'·'.join(miss)}시 — {tag} 에 그 시각 파일 없음(수집 토막이 못 붙었는지 확인)" if len(miss) >= 2 else None)
    return out


# 2026-12-22 업그레이드 요청 U-1222-2: 이름만 보면 시간대 빠짐을 못 봄(12/21 watch-rt 오전 토막 50691559621 이 모의 서버에 못 붙어 un 08~11시·fx 09~11시가 없는데 '있음').
# 파일 이름 <머리>_<날짜>_<번호>_<HH> 의 HH 가 거래 시간대(un 08~15시 8칸 · fx 09~15시 7칸, 번호가 r 로 시작하는 intraday-flow 몫 fx 는 빼고 watch-rt 몫만)에
# 다 있는지 본다. 늦은 개장 날(short_sessions)은 시작 시를 그날 open(un)·deriv_open(fx)의 시로 옮김. 2칸 이상 빠질 때만 알림(수리 요청 없음 — 지난 시간대는 다시 못 받음).
def rec_hours(pre, d):
    lo = 8 if pre == 'un_' else 9
    try: ss = json.load(open('pkg/holidays_kr.json', encoding='utf-8')).get('short_sessions', [])
    except Exception: ss = []
    for x in ss:
        if x.get('date') == d.isoformat():
            hm = x.get('open') if pre == 'un_' else (x.get('deriv_open') or x.get('open'))
            if hm: lo = max(lo, int(hm.split(':')[0]))
    return [f'{h:02d}' for h in range(lo, 16)]


def rec_missing(names, pre, d):
    got = set()
    for n in names:
        p = n.split('.')[0].split('_')            # un_2026-12-21_1797821945_12 · fx_2026-12-21_r123_09
        if len(p) < 4 or (pre == 'fx_' and p[2].startswith('r')): continue
        got.add(p[3][:2])
    return [h for h in rec_hours(pre, d) if h not in got]


# 2026-12-21 업그레이드 요청 U-1220-7: Cloudflare Worker 요청(무료 계정 전체 하루 10만, 5개 Worker 가 같이 씀 — 넘으면 중계소·깨우기까지 막힐 수 있음).
# web-gate 가 적는 docs/ops/data/cf_usage.json 의 어제·오늘(UTC) total 이 8만 이상이면 알림만(수리 요청 없음). 파일이 없으면 볼 것 없음.
def check_cf():
    lab = 'Cloudflare 하루 요청 수'
    try: rows = json.load(open('docs/ops/data/cf_usage.json', encoding='utf-8')).get('days', [])
    except FileNotFoundError: return {'cf:usage': (lab, None)}
    u = dt.datetime.now(dt.timezone.utc).date(); days = {u.isoformat(), (u - dt.timedelta(days=1)).isoformat()}
    hot = [r for r in rows if r.get('date') in days and int(r.get('total') or 0) >= 80_000]
    if not hot: return {'cf:usage': (lab, None)}
    r = max(hot, key=lambda x: int(x['total'])); n = int(r['total'])
    return {'cf:usage': (lab, f"Cloudflare 요청 하루 {n:,} — 한도 10만의 {n // 1000}%({r['date']} UTC{'' if r.get('final') else ' 지금까지'}) · 넘으면 중계소·깨우기까지 막힐 수 있음")}


# 2026-12-21 업그레이드 요청 U-1221-2: 작업(jobs) 없이 30분 넘게 '대기(queued)'인 실행 — GitHub 에서 멈춘 실행(예: reach 50693973713, 12/21 08:20 만든 뒤 08:47 까지 작업 0개).
# 판 쓰는 시각 뒤에 늦게 돌아 덮어쓰는 것을 사람이 미리 막도록 수리 요청 stuck:<워크플로 파일 이름>(실행 번호·만든 시각)만 연다 — 스스로 취소·다시 돌리지 않음(수리 에이전트 판단).
# 다음 감시에서 그 워크플로에 그런 실행이 없으면 닫힘. 목록을 못 받으면 예외 → '확인 불가'만(열린 stuck 요청은 그대로 둠).
# 2026-12-22 업그레이드 요청 U-1221-6: 돈의 흐름 실시간(money-rt)은 한국투자에 못 붙어도 '성공'으로 끝난다(12/21 11:58 실행 50717919821 — 조회 1,698번 중 오류 1,697, 4시간 빈칸).
# 최근 12시간 안에 끝난 실행의 로그 끝 줄 '끝 — … 조회 N 번 · 오류 M …' 에서 오류가 절반을 넘으면 알림만(수리 요청 없음 — 지난 시간대는 다시 돌려도 의미 없음).
# 끝 줄이 없는 실행(연결 확인 뒤 새 러너로 넘기고 끝난 실행·도는 중)은 건너뜀. 목록·로그를 못 받으면 예외 → '확인 불가'만.
def job_log(jid):
    # 러너의 새 gh 는 로그에 색 문자(escape)가 있으면 --allow-escape-sequences 없이는 거절함(12/22 감시 50939715847 '확인 불가') — 그 옵션이 없는 옛 gh 면 옵션 없이 다시
    try: return gh('api', f'repos/{REPO}/actions/jobs/{jid}/logs', '--allow-escape-sequences', parse=False)
    except RuntimeError as ex:
        if 'unknown flag' not in str(ex): raise
        return gh('api', f'repos/{REPO}/actions/jobs/{jid}/logs', parse=False)


def check_money_rt():
    import re
    lab = '돈의 흐름 실시간 조회 오류'; bad = []
    rs = gh('api', f'repos/{REPO}/actions/workflows/money-rt.yml/runs?branch=main&status=completed&per_page=10').get('workflow_runs', [])
    for r in rs:
        if (NOW - t(r['updated_at'])).total_seconds() > 12 * 3600: continue
        for j in gh('api', f'repos/{REPO}/actions/runs/{r["id"]}/jobs?per_page=10').get('jobs', []):
            m = re.findall(r'끝 — .*?조회 (\d+) 번 · 오류 (\d+)', job_log(j['id']))
            if not m: continue
            n, e = map(int, m[-1])
            if n > 0 and e * 2 > n: bad.append(f"{t(r['created_at']):%m/%d %H:%M} 출발 실행 {r['id']} 조회 {n:,}번 중 오류 {e:,}")
    if not bad: return {'src:money-rt': (lab, None)}
    return {'src:money-rt': (lab, f"돈의 흐름 실시간 조회 오류가 절반 넘음 — {bad[0]}{' 외 ' + str(len(bad) - 1) + '개' if len(bad) > 1 else ''} · 작업은 성공으로 끝나 빈칸이 생김(러너 연결 문제 의심)")}


# 2026-12-24 업그레이드 요청 U-1224-12: '성공'으로 끝났지만 조회가 거의 다 거절된 미국 실시간 토막(12/14·12/18 두 토막·12/22)이 토막 기록에만 남고 아무도 못 봄.
# 두 토막 기록(main)의 마지막 줄 하나씩 — 그 줄의 날짜가 오늘·어제(한국)일 때만 — 조회 100번 이상·거절 50% 이상이면 'rt:seg' 로 연다(알리기만 · 다시 돌리지 않음 · 수리 요청 없음).
# 한 토막이면 '그 밖'(알림함), 같은 파일에서 두 토막 내리 걸리면 '수집'(카카오톡). 다음 토막 줄이 정상이면 스스로 닫힘. 파일이 없거나 못 읽으면 아무것도 하지 않음.
# 수집기(usx/rt.py·money_us/rt.py)·워크플로·조회 간격·넘기기 규칙은 그대로 — 도는 도중 넘기기가 놓치는 꼴(연결은 되는데 거절만 옴)의 뒷문.
RT_LOGS = [('usx/data/rt_log.csv', '미국 낮 시세'), ('money_us/data/rt_log.csv', '돈의 흐름 미국판 실시간')]


def _seg(r):
    """토막 기록 한 줄 → (조회, 거절, 비율, 값 없음인가). 칸이 비거나 숫자가 아니면 ValueError."""
    n, e, p = int(float(r['calls'])), int(float(r['errors'])), float(r['err_pct'])
    return n, e, p, n >= 100 and p >= 50


def check_rt_seg(logs=None):
    import csv
    lab = '미국 실시간 토막 값 없음'; bad = []; ok = 0; col = False
    days = {NOW.date().isoformat(), (NOW.date() - dt.timedelta(days=1)).isoformat()}
    for path, name in (logs or RT_LOGS):
        try:
            with open(path, encoding='utf-8', newline='') as f: rows = list(csv.DictReader(f))
            if not rows or rows[-1].get('date') not in days: continue      # 오늘·어제 줄이 아니면 안 봄
            r = rows[-1]; n, e, p, hit = _seg(r)
        except Exception: continue                                         # 파일이 없거나 못 읽으면 아무것도 하지 않음
        if not hit: ok += 1; continue
        s = f"{name} {r['date'][5:].replace('-', '/')} {r.get('start', '')}→{r.get('time', '')} 토막: 조회 {n:,}번 가운데 거절 {e:,}번({p:.0f}%) · 보낸 글 {r.get('sent', '')} — 성공으로 끝났지만 값이 거의 없음"
        try: prev = len(rows) > 1 and _seg(rows[-2])[3]
        except Exception: prev = False
        if prev: col = True; s += f" · 앞 토막({rows[-2].get('start', '')}→{rows[-2].get('time', '')})도 같음 — 두 토막 내리"
        bad.append(s)
    SEG_CLS['rt:seg'] = 'col' if col else 'sys'
    if bad:
        print(f"미국 실시간 토막(rt:seg): 열림 — {len(bad)}개 파일{' · 두 토막 내리(수집)' if col else ''}")
        return {'rt:seg': (lab, ' / '.join(bad) + ' · 끝난 토막은 되돌릴 수 없음 — 다음 토막은 연결 확인·넘기기가 맡음')}
    if ok: print(f'미국 실시간 토막(rt:seg): 정상 — 본 줄 {ok}개'); return {'rt:seg': (lab, None)}
    print('미국 실시간 토막(rt:seg): 볼 줄 없음(오늘·어제 줄 없음 또는 파일 없음) — 앞 상태 둠'); return {'rt:seg': (lab, '__keep__')}


# 2026-12-24 사용자 지시(알림 정리 — "한도에 가까워질 때"): 저장소 크기(GitHub 가 알려 주는 값, 모든 가지 합). REPO_MB_WARN 을 넘으면 멈출 위험으로 알린다(알림만).
def check_size():
    lab = '저장소 크기'
    mb = int(gh('api', f'repos/{REPO}').get('size') or 0) / 1024
    if mb < REPO_MB_WARN: return {'limit:repo': (lab, None)}
    return {'limit:repo': (lab, f"저장소 크기 {mb:,.0f}MB — 2GB 선의 {mb / 2048 * 100:.0f}% · 자료 가지 정리가 필요(그대로 두면 받기·올리기가 느려지거나 막힐 수 있음)")}


# 2026-12-24 사용자 지시(알림 정리 — "토큰·키 만료"): ops/expiry.json 에 적어 둔 만료일이 14일 안이면 멈출 위험으로 알린다(알림만). 날짜가 비어 있는 줄은 보지 않는다.
# 키·토큰의 만료일은 발급한 사람만 알 수 있어 스스로 알아내지 못한다 — 날짜는 사용자가 알려 준 것만 적는다(추정으로 채우지 않음).
def check_expiry(path='ops/expiry.json'):
    try: items = json.load(open(path, encoding='utf-8')).get('items', [])
    except FileNotFoundError: return {}
    out = {}
    for it in items:
        k = f"expiry:{it.get('key')}"; lab = f"{it.get('name')} 만료"
        try: d = dt.date.fromisoformat(str(it.get('expires') or ''))
        except ValueError: continue
        left = (d - NOW.date()).days
        if left > 14: out[k] = (lab, None)
        elif left >= 0: out[k] = (lab, f"{it.get('name')} 만료 {left}일 전({d:%m/%d}){' · ' + it['note'] if it.get('note') else ''}")
        else: out[k] = (lab, f"{it.get('name')} 만료일({d:%m/%d})이 {-left}일 지남{' · ' + it['note'] if it.get('note') else ''}")
    return out


def inbox_recent():
    """2026-12-24(알림 정리): 웹판 알림함의 최근 글(읽기만, 찍지 않음). 알림함 열쇠는 KAKAO_REST_KEY 에서 만든다(kakao_send.inbox_key 와 같은 식).
    열쇠가 없거나 시험 실행이면 None — 이때 아래 두 안전망은 쉰다."""
    key = ''.join(os.environ.get('KAKAO_REST_KEY', '').split())
    if not key or os.environ.get('WATCHDOG_DRY') == '1': return None
    import hashlib, urllib.request
    url = (os.environ.get('INBOX_URL') or 'https://kospi-web.june1579.workers.dev/__gate/inbox') + '?n=400'
    rq = urllib.request.Request(url, headers={'X-Inbox-Key': hashlib.sha256(('kospi-inbox/v1:' + key).encode()).hexdigest(), 'User-Agent': 'kospi-watchdog'})
    with urllib.request.urlopen(rq, timeout=20) as r: return json.load(r).get('items') or []


def kakao_pending(its):
    """카카오톡으로 나가야 하는데 못 나간 글이 있으면 다시 보내기(inbox-tool retry — 모의투자 보충 발송을 같이 함)를 새 실행기에서 부른다. 매시 안전망.
      ① 알림함에 '카톡 실패'로 남은 멈춤·모의투자 글(하루 안) — 못 붙는 실행기(카카오에 연결이 안 되는 GitHub 실행기)를 만난 경우. 기준은 ops/inbox_tool.py retry_candidates 와 같다.
      ② 모의투자 그날 결과·통과 글이 만들어졌는데(paper/state/notify.json + alerts 파일) 그날 21:30 이 지나도록 카카오톡으로 나간 흔적이 없음 — 알림 작업이 줄에서 밀려 취소된 경우 등.
    돌려주는 값: (①의 글 수, ②의 종류 목록) | None(확인 안 함)."""
    if its is None: return None
    now = NOW.timestamp() * 1000
    n = sum(1 for x in its if x.get('k') == 2 and x.get('x') != 1 and x.get('kind') in ('halt', 'paper') and 0 <= now - x.get('t', 0) <= 24 * 3600e3)
    need = []
    try: pn = json.load(open('paper/state/notify.json', encoding='utf-8'))
    except Exception: pn = {}
    for key, sub, path in (('daily', 'daily', 'alerts/paper_daily.txt'), ('pass_day', 'pass', 'alerts/paper_pass.txt')):
        try: d0 = dt.datetime.fromisoformat(str(pn.get(key)) + 'T00:00:00+09:00')
        except ValueError: continue
        if not os.path.exists(path) or not (dt.timedelta(hours=21.5) <= NOW - d0 <= dt.timedelta(days=3)): continue
        if not any(x.get('kind') == 'paper' and x.get('sub') == sub and x.get('k') == 1 and x.get('t', 0) >= d0.timestamp() * 1000 for x in its): need.append(sub)
    if n or need: gh('workflow', 'run', 'inbox-tool.yml', '-R', REPO, '--ref', 'main', '-f', 'mode=retry', parse=False)
    return n, need


def check_queued(st):
    out = {k: (v.get('label', k), None) for k, v in st.items() if k.startswith('stuck:')}   # 지금 안 걸리면 닫힘
    rs = gh('api', f'repos/{REPO}/actions/runs?status=queued&per_page=100').get('workflow_runs', [])
    hit = {}
    for r in rs:
        if (NOW - t(r['created_at'])).total_seconds() < 30 * 60: continue
        if gh('api', f'repos/{REPO}/actions/runs/{r["id"]}/jobs?per_page=1').get('total_count', 0): continue
        wf = os.path.splitext(os.path.basename(r.get('path') or ''))[0] or str(r.get('workflow_id'))
        hit.setdefault(wf, []).append(r)
    for wf, rows in hit.items():
        r = min(rows, key=lambda x: x['created_at']); c = t(r['created_at'])
        more = f' 외 {len(rows) - 1}개' if len(rows) > 1 else ''
        out[f'stuck:{wf}'] = (f"{r.get('name') or wf} 실행 대기", f"{r.get('name') or wf} 실행 {r['id']}{more} — {c:%m/%d %H:%M} 만든 뒤 {(NOW - c).total_seconds() / 60:.0f}분째 작업 없이 대기(queued) · 스스로 취소·다시 돌리지 않음")
    return out


def check_wake():
    """2026-11-26(U-1126-2): 깨우기 장치(Cloudflare Worker)가 켜져 있으면(ops/wake/active.json) 감시 자신이 최근 3시간 안에 깨워졌는지 본다.
    장치가 멈추면(토큰 만료·Cloudflare 문제) GitHub 예비 예약만 남아 다시 몇 시간씩 늦어지므로 알린다.
    2027-01-01 업그레이드 요청 U-0101-1: GitHub 이 약 40시간 묵은 실행 목록을 준 적이 있어(실행 53042379350 — 자신이 깨우기로 시작됐는데 '멈춤' 카카오톡이 나감)
      ① 이 감시 실행 자신이 깨우기로 시작됐으면 바로 정상으로 보고 ② 아니면 목록을 보되 오래됐으면 20초씩 쉬고 두 번까지 다시 받아 가장 새 것으로 판단한다."""
    try: A = json.load(open('ops/wake/active.json', encoding='utf-8'))
    except Exception: return {}
    if not A.get('active'): return {}
    try:
        on = dt.datetime.strptime(A.get('since', ''), '%Y-%m-%d %H:%M').replace(tzinfo=KST)
        if (NOW - on).total_seconds() < 3 * 3600: return {}                 # 막 켰으면 기다린다
    except Exception: pass
    fresh = lambda c: bool(c) and (NOW - c).total_seconds() < 3 * 3600
    woke = lambda r: t(r['created_at']) if r.get('event') == 'workflow_dispatch' and '깨우기' in (r.get('display_title') or '') else None
    try: me = woke(gh('api', f"repos/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"))      # 목록이 아니라 실행 하나라 묵지 않음
    except Exception: me = None                                             # 번호가 없거나 못 읽으면 목록으로
    if fresh(me): return {'wake:down': ('정해진 시각 깨우기 장치', None)}
    last = me
    for i in range(3):
        if i: time.sleep(20)
        rs = gh('api', f'repos/{REPO}/actions/workflows/watchdog.yml/runs?event=workflow_dispatch&per_page=20').get('workflow_runs', [])
        last = max([c for c in [last, *map(woke, rs)] if c], default=None)
        if fresh(last): return {'wake:down': ('정해진 시각 깨우기 장치', None)}
    head = f"마지막 깨우기 {last:%m/%d %H:%M}" if last else '깨운 기록 없음'
    return {'wake:down': ('정해진 시각 깨우기 장치', f"정해진 시각 깨우기(Cloudflare Worker) 멈춤 — {head} · 비밀값 WAKE_GITHUB_TOKEN(만료?)·Cloudflare 계정 확인 필요, 그동안은 GitHub 예비 예약만 돎")}


def check_clock():
    """2026-12-24 업그레이드 요청 U-1224-6: 정시 시계(Cloudflare Worker kospi-reach-clock)가 살아 있는지 — 거래일 08:02·12:02 에 부르는 장중 수급 수집(실행 이름 '… 정시 시계 am·pm')이 오늘 있는지 본다.
    이 시계가 멈추면(토큰 만료·Cloudflare 문제) 08:10~20:10 판의 정시 계산과 실시간 토막 지킴이(3분마다)가 함께 조용히 멈추는데 그때까지는 보는 곳이 없었다. 거래일 08:35~15:30 에만 보고 그 밖은 앞 상태를 둔다.
    시계가 부를 차례(08:30·12:15) 전에 다른 실행이 이미 있었으면 시계가 부르지 않은 것이 맞을 수 있어 판단하지 않는다.
    2027-01-01 업그레이드 요청 U-0101-5: GitHub 이 묵은 실행 목록을 줄 수 있어(U-0101-1) 멈춤으로 보일 때만 20초씩 쉬고 두 번까지 다시 받아, 세 번 모두 멈춤일 때만 알린다."""
    lab = '정시 시계(Cloudflare)'; hm = (NOW.hour, NOW.minute)
    if not trading_day(NOW.date()) or not (8, 35) <= hm <= (15, 30): return {'clock:down': (lab, '__keep__')}
    a, b, at = ((11, 30), (12, 15), '12:02') if hm >= (12, 20) else ((0, 0), (8, 30), '08:02')
    for i in range(3):
        if i: time.sleep(20)
        rs = [(t(r['created_at']).astimezone(KST), r.get('display_title') or '') for r in gh('api', f'repos/{REPO}/actions/workflows/intraday-flow.yml/runs?per_page=30').get('workflow_runs', [])]
        rs = [(c, n) for c, n in rs if c.date() == NOW.date() and (c.hour, c.minute) >= a]
        if any('정시 시계' in n for _, n in rs): return {'clock:down': (lab, None)}
        if any((c.hour, c.minute) <= b for c, _ in rs): return {'clock:down': (lab, '__keep__')}
    return {'clock:down': (lab, f"정시 시계(Cloudflare Worker) 멈춤 — 오늘 {at} 에 불러야 할 장중 수급 수집이 없음 · 08:10~20:10 판의 정시 계산과 실시간 토막 지킴이가 함께 멈췄을 수 있음 · 비밀값 CF_GH_DISPATCH_TOKEN(만료?)·Cloudflare 확인 필요, 그동안은 GitHub 예비 예약만 돎")}


def upgrade_requests():
    """2026-11-26: 업그레이드 대기열에서 수리 에이전트가 할 차례인 것(open = 위험 낮음 자동, approved = 사용자 승인)만 고른다."""
    try: items = json.load(open(QUEUE, encoding='utf-8')).get('items', [])
    except Exception: return []
    out = []
    for i in items:
        if i.get('status') in ('open', 'approved'):
            out.append(dict(key=f"upgrade:{i.get('id')}", label=f"업그레이드 {i.get('id')} · {i.get('system', '')}",
                            text=f"{i.get('title', '')} — 할 일·확인 방법은 ops/upgrade_queue.json 의 {i.get('id')}(do·check) · 위험 {i.get('risk', '')}{' · 사용자 승인됨' if i.get('status') == 'approved' else ''}"[:300],
                            since=i.get('created', '')))
    return out


def evolve_requests():
    """2026-12-26 사용자 승인 U-1224-24(고장이 열리면 수리 에이전트를 바로 깨우기): 진화 장치(ops/evolve)가 찾은 조용한 고장 가운데
    아직 대기열 번호가 없는 것(known 없음 — '끝났다고 적혔는데 아직 걸림' 포함)과 코드 검사에서 새로 생긴 것을 수리 요청에 넣는다.
    수리 에이전트가 맞음·거짓을 적고 고치거나 대기열에 올려 known 이 붙으면, 또는 더는 걸리지 않으면 빠진다. 파일이 없거나 못 읽으면 빈 목록(감시는 그대로)."""
    out = []
    try:
        for x in json.load(open('ops/evolve/out/found.json', encoding='utf-8')).get('items', []):
            if x.get('known'): continue
            out.append(dict(key=f"evolve:{x.get('id')}", label=f"조용한 고장 · {x.get('rule', '')}",
                            text=f"{x.get('reopen') + ' — ' if x.get('reopen') else ''}{x.get('say', '')} — 확인·처리 순서는 REPAIR_AGENT.md 2단계(ops/evolve/out/found.json)"[:300], since=x.get('since', '')))
    except Exception: pass
    try:
        c = json.load(open('ops/evolve/out/code.json', encoding='utf-8')); n = len(c.get('new') or []) + len(c.get('errors') or [])
        if n: out.append(dict(key='evolve:code', label='코드 검사 · 새로 생긴 것', text=f"배운 점의 꼴이 새로 생긴 곳 {len(c.get('new') or [])} · 문법·이름 오류 {len(c.get('errors') or [])} — ops/evolve/out/code.json"[:300], since=c.get('at', '')))
    except Exception: pass
    return out


def write_req(st):
    """감시가 연 문제(repair=True) + 업그레이드 요청 → state/repair_request.json. 내용이 바뀐 때만 쓴다. 돌려주는 값: 바뀌었는지."""
    opn = {k: v for k, v in st.items() if v.get('open')}
    req = {'open': [dict(key=k, label=v['label'], text=v['text'], since=v['since']) for k, v in sorted(opn.items()) if v.get('repair')] + upgrade_requests() + evolve_requests(),
           'note': REQ_NOTE}
    new = json.dumps(req, ensure_ascii=False, indent=1)
    old = open(REQ, encoding='utf-8').read() if os.path.exists(REQ) else ''
    if new == old: return False
    os.makedirs('state', exist_ok=True); open(REQ, 'w', encoding='utf-8').write(new)
    return True


def sync_only():
    st = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) else {}
    ch = write_req(st)
    print(f"수리 요청 동기화: {'바뀜' if ch else '그대로'} · 업그레이드 요청 {len(upgrade_requests())}건")
    out = os.environ.get('GITHUB_OUTPUT')
    if out: open(out, 'a').write(f"changed={'1' if ch else '0'}\n")
    return 0


# 2026-12-20 업그레이드 요청 U-1220-3: 늦은 개장일(pkg/holidays_kr.json short_sessions — 예: 2027-01-04 개장 10:00·파생 09:45)에는
# 지금판 감시 시작을 (deriv_open·open 가운데 이른 시각 + 10분)으로 미룬다. 표에 없는 날은 지금처럼 09:10. 정시 시계(cfclock/worker.js rtStart)도 같은 식.
def rt_start(d):
    try: ss = json.load(open('pkg/holidays_kr.json', encoding='utf-8')).get('short_sessions', [])
    except Exception: ss = []
    for s in ss:
        if s.get('date') == d.isoformat():
            hms = [x for x in (s.get('deriv_open'), s.get('open')) if x]
            if hms:
                h, m = map(int, min(hms).split(':')); return h * 60 + m + 10
    return 9 * 60 + 10


def check_rt():
    """2026-12-02(사용자 요청 '오류 감시'): 지금판(실시간) 중계의 마지막 값이 장중(평일 09:10~15:25)에 5분 넘게 멈춰 있으면 알린다.
    자동 복구는 정시 시계(cfclock)가 3분마다 한다 — 여기는 그래도 안 풀릴 때 카카오톡으로 알리는 몫."""
    hm = NOW.hour * 60 + NOW.minute; lab = '지금판(실시간 도달 확률)'
    if not trading_day(NOW.date()) or not (rt_start(NOW.date()) <= hm <= 15 * 60 + 25): return {'rt:down': (lab, '__keep__')}   # 2026-12-20 U-1220-3: 늦은 개장일은 시작을 미룸
    import urllib.request
    try:
        j = json.load(urllib.request.urlopen(urllib.request.Request('https://kospi-rt-relay.june1579.workers.dev/last', headers={'User-Agent': 'kospi-watchdog'}), timeout=15))
        age = NOW.timestamp() - j['ts'] / 1000
    except Exception as ex:
        return {'rt:down': (lab, f'지금판(실시간) 중계에 닿지 않음 — {str(ex)[:60]} · Cloudflare 중계(kospi-rt-relay) 확인 필요')}
    if age < 300: return {'rt:down': (lab, None)}
    return {'rt:down': (lab, f"지금판(실시간) 멈춤 — 마지막 값 {j.get('asof', '')[11:]}({age / 60:.0f}분 전) · 자동 복구(3분마다, 하루 3번)로 안 풀림 — 한국투자 실시간 연결·수집 작업 확인 필요")}


# 2026-12-22 사용자 지시("모든 대시보드 실시간 작업들이 멈추지 않도록 지금 상태를 평가하고 보완"): 실행은 도는데 값이 안 나가는 경우를 본다.
# (12/22 아침 돈의 흐름: 실행은 4시간 '도는 중'·끝은 '성공'인데 값 0 — 연결 확인·넘기기·토막 지킴이는 '실행이 있는가'·'연결이 되는가'만 봄.)
# 중계(kospi-rt-relay)의 채널별 마지막 글 시각이 15분 넘게 전이면 알리고 수리 요청에 넣는다. 고치지는 않는다.
# 보는 시간(거래일): 낮 = 지금판 감시 시작 10분 뒤(보통 09:20) ~ 15:20, 저녁 = 16:20~19:45(저녁에도 값이 나오는 채널만). 그 밖에는 앞 상태를 둔다.
# (채널, 글 종류, 판 이름, 저녁에도 봄) — cfclock/worker.js 의 CHANS 와 같게 둘 것(거기서 15분마다 보고 멈춘 채널이 있으면 이 감시를 부른다).
CHANNELS = [('money', 'tick', '돈의 흐름', True), ('theme', 'tick', '테마 강세', True), ('spat', 'tick', '종목 패턴', True),
            ('watch', 'q', '관심 100칸', True), ('lead', 'tick', '태양·그림자', False), ('opt', 'chain', '옵션 실시간', False)]


def chan_age(m, now):
    """글 안의 시각 → 몇 초 전인가(모르면 None). ts 숫자(ms·초) · 'YYYY-MM-DD HH:MM:SS'(한국) · at/t 'HH:MM:SS'(한국, 날짜 없음)."""
    v = m.get('ts')
    if isinstance(v, (int, float)) and not isinstance(v, bool): return now.timestamp() - (v / 1000 if v > 1e11 else v)
    if isinstance(v, str):
        try: return (now - dt.datetime.strptime(v, '%Y-%m-%d %H:%M:%S').replace(tzinfo=KST)).total_seconds()
        except ValueError: pass
    s = m.get('at') if isinstance(m.get('at'), str) else m.get('t')
    if isinstance(s, str) and len(s) == 8 and s[2] == ':' and s[5] == ':' and s.replace(':', '').isdigit():
        h, mi, se = int(s[:2]), int(s[3:5]), int(s[6:])
        if h > 23 or mi > 59 or se > 59: return None
        a = (now - now.replace(hour=h, minute=mi, second=se, microsecond=0)).total_seconds()
        return a + 86400 if a < -300 else a            # 날짜 없는 시각이 지금보다 뒤면 어제 것
    return None


def check_channels(fetch=None):
    lab = '실시간 채널(값 멈춤)'; hm = NOW.hour * 60 + NOW.minute
    day = rt_start(NOW.date()) + 10 <= hm <= 15 * 60 + 20; eve = 16 * 60 + 20 <= hm <= 19 * 60 + 45
    if not trading_day(NOW.date()) or not (day or eve): return {'rt:chan': (lab, '__keep__')}
    if fetch is None:
        import urllib.request
        def fetch(ch): return json.load(urllib.request.urlopen(urllib.request.Request(f'https://kospi-rt-relay.june1579.workers.dev/last?ch={ch}', headers={'User-Agent': 'kospi-watchdog'}), timeout=15))
    stale = []; seen = 0
    for ch, typ, name, evening in CHANNELS:
        if not day and not evening: continue
        try: j = fetch(ch)
        except Exception: continue                     # 중계를 못 읽으면 판단하지 않음(중계 자체는 '지금판' 확인이 봄)
        seen += 1
        m = j.get(typ) if isinstance(j, dict) else None
        a = chan_age(m, NOW) if isinstance(m, dict) else None
        if not m: stale.append(f'{name}({ch}) 값 없음')
        elif a is not None and a > 15 * 60: stale.append(f'{name}({ch}) {a / 60:.0f}분 전')
    if not seen: return {'rt:chan': (lab, '__keep__')}
    if not stale: return {'rt:chan': (lab, None)}
    return {'rt:chan': (lab, f"실시간 값이 15분 넘게 멈춘 채널 — {', '.join(stale)} · 실행은 돌아도 값이 안 나가는 상태(새 러너로 넘기기·토막 지킴이로 안 풀림) — 그 수집 작업의 로그 확인 필요")}


# 2026-12-29 사용자 승인 U-1227-6 ①·U-1227-11: 야간선물 — 수집 실행은 도는데 값만 멈추면 다음 날까지 아무도 몰랐다. 알리기만 한다(고치지 않음).
# 멈춤은 '봉 시각'이 아니라 중계 글의 '보낸 시각'(ts)으로 본다: 조회가 되는 동안은 거래가 없어도 15초마다 새로 보내므로, 한산한 밤(미국 조기 마감 뒤·새벽)을 멈춤으로 보지 않는다.
# 야간장 = 시작일이 거래일인 날 18:00 ~ 다음 날 06:00(휴장 전날 밤은 열리고 휴장일 밤은 열리지 않음). 실행이 도는 중이면 15분, 없으면 30분(정시 시계가 다시 출발시키는 동안은 기다림) 넘을 때.
def night_day(n):
    hm = n.hour * 60 + n.minute
    d = n.date() if hm >= 18 * 60 + 10 else n.date() - dt.timedelta(days=1) if hm <= 5 * 60 + 45 else None
    return d if d and trading_day(d) else None


def relay_last(ch=''):
    import urllib.request
    return json.load(urllib.request.urlopen(urllib.request.Request('https://kospi-rt-relay.june1579.workers.dev/last' + (f'?ch={ch}' if ch else ''), headers={'User-Agent': 'kospi-watchdog'}), timeout=15))


def check_night(fetch=relay_last, wait=time.sleep):
    lab = '야간선물 실시간(값 멈춤)'; d = night_day(NOW)
    if d is None: return {'rt:night': (lab, '__keep__')}
    read = False; last = None
    for i in range(3):                                 # 다른 글이 끼어 있으면 조금 뒤 다시(야간 글은 15초 안에 새로 옴)
        if i: wait(20)
        try: j = fetch()
        except Exception: continue
        read = True
        if isinstance(j, dict) and j.get('night') and isinstance(j.get('ts'), (int, float)): last = j; break
    if not read: return {'rt:night': (lab, '__keep__')}   # 중계를 못 읽으면 판단하지 않음
    at = dt.datetime.fromtimestamp(last['ts'] / 1000, KST) if last else None; start = dt.datetime.combine(d, dt.time(18, 0), KST)
    if at and at < start: at = None                    # 지난 밤 글이 남아 있는 것 — 오늘 밤은 아직 한 번도 안 옴
    age = (NOW - (at or start)).total_seconds() / 60
    if age <= 15: return {'rt:night': (lab, None)}
    on = bool(gh('api', f'repos/{REPO}/actions/workflows/night-rt.yml/runs?status=in_progress&per_page=5').get('workflow_runs'))
    if not on and age <= 30: return {'rt:night': (lab, '__keep__')}
    return {'rt:night': (lab, f"야간선물 값이 {age:.0f}분째 멈춤({'마지막 ' + at.strftime('%H:%M') if at else '오늘 밤 한 번도 안 옴'}) — " + ('수집은 도는데 새 값이 안 나옴(한국투자 조회 문제일 수 있음)' if on else '도는 수집이 없고 자동으로 다시 출발시켜도 안 살아남') + ' · 통합 결론의 밤 숫자가 멈춰 있습니다')}


# 2026-12-29 사용자 승인 U-1224-7 (나): 모의 키(관심 100칸 ★ 종목 실시간 호가·체결, 주식선물 기록)가 끊겨도 알려 주는 것이 없었다 — 참가기간·키 기한이 끝나면 조용히 3초 조회로만 돈다.
# 거래일 정규장에 관심 100칸 글의 접속 표시(q.st.ws)를 25초 간격으로 세 번까지 봐서 '붙어 있고 받은 글 수가 늘면' 정상. 아니면 한 번은 적어만 두고, 다음 시간에도 그대로면 '멈출 위험'으로 알린다
# (잠깐 끊긴 것·모의 서버 점검으로 알리지 않게). 글 자체가 멈춘 것은 rt:chan 이 본다. 실전 키는 토큰 갱신 실패(run:kis-token)가 알린다.
def check_mock(st, fetch=relay_last, wait=time.sleep):
    key, lab = 'mock:ws', '모의 키 실시간'; hm = NOW.hour * 60 + NOW.minute
    if not trading_day(NOW.date()) or not rt_start(NOW.date()) + 10 <= hm <= 15 * 60 + 20: return {key: (lab, '__keep__')}
    seen = []
    for i in range(3):
        if i: wait(25)
        try: q = (fetch('watch') or {}).get('q') or {}
        except Exception: continue
        w = (q.get('st') or {}).get('ws') or {}; a = chan_age(q, NOW) if q else None
        if not w or q.get('mode') != 'day' or a is None or a > 5 * 60: continue
        cur = (q.get('id'), w.get('msgs'), bool(w.get('on')))
        if cur[2] and any(cur[:2] != x[:2] for x in seen): return {key: (lab, None)}
        seen.append(cur)
    if len(seen) < 2: return {key: (lab, '__keep__')}      # 관심 100칸 글을 못 읽음·묵음 — 여기서는 판단하지 않음
    if key not in st:
        st[key] = {'label': lab, 'open': False, 'text': '한 번 안 붙음 — 다음 시간에도 그대로면 알림', 'since': f'{NOW:%Y-%m-%d %H:%M}'}
        return {key: (lab, '__keep__')}
    if not st[key].get('open') and _age_h(st[key]['since'].replace(' ', 'T') + '+09:00') < 0.75: return {key: (lab, '__keep__')}   # 같은 시간에 감시가 한 번 더 불린 것
    return {key: (lab, '모의 키가 한 시간 넘게 안 붙음 — 모의투자 참가기간이나 키 기한이 끝났을 수 있습니다 · 관심 100칸 ★ 종목 실시간과 주식선물 기록이 쉬고 3초 조회만 돕니다 · 모의투자를 다시 신청하고 키를 새로 받아야 하는지 확인해 주세요')}


# 2026-12-24 알림 정리: 되풀이 셈 — 문제가 열린 때·다시 돌린 때를 열쇠별로 48시간치 적어 둔다(state/watchdog_hist.json).
#   {"ev": {열쇠: {"label": 이름, "t": [시각…]}}, "rep": {열쇠: 마지막으로 '되풀이'를 알린 시각}}
def hist_load():
    try:
        h = json.load(open(HIST, encoding='utf-8'))
        if isinstance(h, dict) and isinstance(h.get('ev'), dict): h.setdefault('rep', {}); h['_before'] = json.dumps({'ev': h['ev'], 'rep': h['rep']}, ensure_ascii=False, sort_keys=True); return h
    except Exception: pass
    return {'ev': {}, 'rep': {}, '_before': json.dumps({'ev': {}, 'rep': {}}, ensure_ascii=False, sort_keys=True)}


def hist_add(h, key, label):
    e = h['ev'].setdefault(key, {'label': label, 't': []}); e['label'] = label; e['t'].append(NOW.isoformat(timespec='minutes'))


def _age_h(iso):
    try: return (NOW - dt.datetime.fromisoformat(iso)).total_seconds() / 3600
    except Exception: return 1e9


def hist_repeats(h):
    """24시간 안에 REPEAT_N 번 넘게 끊긴 열쇠들 [(열쇠, 횟수, 이름)] — 알린 것은 rep 에 적어 24시간 동안 다시 알리지 않는다."""
    out = []
    for key, e in sorted(h['ev'].items()):
        n = sum(1 for x in e.get('t', []) if _age_h(x) <= 24)
        if n > REPEAT_N and _age_h(h['rep'].get(key, '')) > 24:
            out.append((key, n, e.get('label') or key)); h['rep'][key] = NOW.isoformat(timespec='minutes')
    return out


def hist_save(h):
    """48시간 지난 것은 지우고, 바뀐 때만 쓴다. 돌려주는 값: 바뀌었는지."""
    ev = {}
    for key, e in h['ev'].items():
        ts = [x for x in e.get('t', []) if _age_h(x) <= 48]
        if ts: ev[key] = {'label': e.get('label') or key, 't': ts[-20:]}
    rp = {k: v for k, v in h['rep'].items() if _age_h(v) <= 48}
    new = json.dumps({'ev': ev, 'rep': rp}, ensure_ascii=False, sort_keys=True)
    if new == h.get('_before'): return False
    os.makedirs('state', exist_ok=True)
    json.dump({'ev': ev, 'rep': rp}, open(HIST, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    return True


def how_long(since):
    """'2026-12-23 10:37' 부터 지금까지 → '24시간' · '3일'"""
    try: h = (NOW - dt.datetime.strptime(since, '%Y-%m-%d %H:%M').replace(tzinfo=KST)).total_seconds() / 3600
    except Exception: return '24시간'
    return f'{h:.0f}시간' if h < 47.5 else f'{h / 24:.0f}일'


def main():
    st = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) else {}
    before = json.dumps(st, ensure_ascii=False, sort_keys=True); msgs = []; errs = []
    try: wake = check_wake()
    except Exception as ex: wake = {}; errs.append(f'깨우기 장치: 확인 불가({str(ex)[:80]})')
    try: wake = {**wake, **check_clock()}   # 2026-12-24 업그레이드 요청 U-1224-6: 정시 시계 생존
    except Exception as ex: errs.append(f'정시 시계: 확인 불가({str(ex)[:80]})')
    try: rtc = check_rt()
    except Exception as ex: rtc = {}; errs.append(f'지금판 실시간: 확인 불가({str(ex)[:80]})')
    try: chs = check_channels()   # 2026-12-22 사용자 지시: 실시간 채널별 값 멈춤(수리 요청)
    except Exception as ex: chs = {}; errs.append(f'실시간 채널: 확인 불가({str(ex)[:80]})')
    try: rec = check_rec()   # 2026-12-20 업그레이드 요청 U-1220-6: 실시간·선물 원문 릴리스(알림만)
    except Exception as ex: rec = {}; errs.append(f'원문 릴리스: 확인 불가({str(ex)[:80]})')
    try: cfu = check_cf()   # 2026-12-21 업그레이드 요청 U-1220-7: Cloudflare 하루 요청 수(알림만)
    except Exception as ex: cfu = {}; errs.append(f'Cloudflare 사용량: 확인 불가({str(ex)[:80]})')
    try: stq = check_queued(st)   # 2026-12-21 업그레이드 요청 U-1221-2: 작업 없이 30분 넘게 대기인 실행(수리 요청)
    except Exception as ex: stq = {}; errs.append(f'대기 실행: 확인 불가({str(ex)[:80]})')
    try: mrt = check_money_rt()   # 2026-12-22 업그레이드 요청 U-1221-6: 돈의 흐름 실시간 끝 줄 오류가 절반 넘음(알림만)
    except Exception as ex: mrt = {}; errs.append(f'돈의 흐름 실시간 로그: 확인 불가({str(ex)[:80]})')
    try: siz = check_size()   # 2026-12-24 알림 정리: 저장소 크기(알림만)
    except Exception as ex: siz = {}; errs.append(f'저장소 크기: 확인 불가({str(ex)[:80]})')
    try: exp = check_expiry()   # 2026-12-24 알림 정리: 적어 둔 만료일(알림만)
    except Exception as ex: exp = {}; errs.append(f'만료일: 확인 불가({str(ex)[:80]})')
    extra = [dict(key=k, label=lab, text=txt, repair=True, content=True) for k, (lab, txt) in {**check_content(), **wake, **rtc, **chs, **stq}.items()]
    try: seg = check_rt_seg()   # 2026-12-24 업그레이드 요청 U-1224-12: 값 0 으로 끝난 미국 실시간 토막(알림만)
    except Exception as ex: seg = {}; errs.append(f'미국 실시간 토막: 확인 불가({str(ex)[:80]})')
    try: ngt = check_night()   # 2026-12-29 U-1227-6 ①: 야간선물 값 멈춤(알림만 — 대부분 한국투자 조회 문제라 수리 에이전트가 고칠 것이 없음. 매일 점검이 열린 문제를 봄)
    except Exception as ex: ngt = {}; errs.append(f'야간선물 실시간: 확인 불가({str(ex)[:80]})')
    try: mok = check_mock(st)   # 2026-12-29 U-1224-7 (나): 모의 키 끊김(알림만 — 사용자가 새로 신청해야 풀림)
    except Exception as ex: mok = {}; errs.append(f'모의 키 실시간: 확인 불가({str(ex)[:80]})')
    extra += [dict(key=k, label=lab, text=txt, repair=False, content=True) for k, (lab, txt) in {**rec, **cfu, **mrt, **siz, **exp, **seg, **ngt, **mok}.items()]
    hist = hist_load()
    try: ibx = inbox_recent()      # 알림함 최근 글(안전망용 — 못 읽으면 쉰다)
    except Exception as ex: ibx = None; print(f'알림함 읽기 불가({str(ex)[:80]}) — 알림 안전망은 이번에 쉼')
    for c in RUNS + FRESH + extra:
        try:
            if c.get('content'): txt = c['text']
            elif 'wf' in c: txt, _ = check_run(c, st)
            else: txt = check_fresh(c)
        except Exception as ex:
            errs.append(f"{c['label']}: 확인 불가({str(ex)[:80]})"); continue      # 확인 자체가 안 되면 문제로 치지 않고 기록만(다음 시간에 다시 봄)
        cur = st.get(c['key']); cls = klass(c['key'])
        if txt == '__keep__': continue
        if txt and txt.startswith('__rerun__'):
            st[c['key']].update(label=c['label'], open=False, since=st[c['key']].get('since') or f'{NOW:%Y-%m-%d %H:%M}')
            print(f"{c['label']}: 실패한 작업만 다시 돌림({txt[9:]}번째)")
            hist_add(hist, c['key'], c['label']); msgs.append(('', f"[자동 복구] {c['label']} — 실패해서 실패한 작업만 다시 돌림({txt[9:]}번째)")); continue
        if txt:
            e = st.setdefault(c['key'], {}); first = not e.get('open')
            # 다시 알리는 간격: 수집 멈춤은 24시간마다 · 멈출 위험과 이미 '해결 못 함'으로 알린 문제는 사흘마다 · 그 밖은 24시간 뒤 한 번('해결 못 함'으로 올림)
            gap_h = 72 if (cls == 'risk' or (cls == 'sys' and e.get('kk'))) else 24
            last_n = e.get('notified'); due = first or (last_n and (NOW - dt.datetime.fromisoformat(last_n)).total_seconds() > gap_h * 3600)
            if c['key'] in SEG_CLS and cls == 'col' and not e.get('kk'): due = True   # 2026-12-24 U-1224-12: '그 밖'으로 연 rt:seg 가 두 토막 내리로 '수집'이 되면 바로 알림
            # 안전망: 카카오톡으로 알린 문제인데 그 글이 알림함에 없으면(알림 작업이 줄에서 밀려 취소됐거나 아예 못 돈 경우) 한 번만 다시 알린다
            if not due and e.get('kk') and last_n and e.get('ntext') and ibx is not None and not e.get('renote'):
                age_m = (NOW - dt.datetime.fromisoformat(last_n)).total_seconds() / 60
                if 50 <= age_m <= 26 * 60 and not any(x.get('src') == 'watchdog' and e['ntext'] in x.get('text', '') for x in ibx):
                    due = True; e['renote'] = True; print(f"{c['label']}: 지난 알림이 알림함에 없음 — 한 번 다시 알림")
            e.update(label=c['label'], text=txt, open=True, repair=bool(c.get('repair')), since=e.get('since') or f'{NOW:%Y-%m-%d %H:%M}')
            if first: hist_add(hist, c['key'], c['label'])
            if due:
                e['notified'] = NOW.isoformat(timespec='minutes')
                if cls == 'col': tag, head = 'halt:stop', '수집 멈춤'
                elif cls == 'risk': tag, head = 'halt:risk', '멈출 위험'
                elif first: tag, head = '', '감시'                      # 수집이 아닌 문제: 처음에는 알림함에만(수리 에이전트가 먼저 본다)
                else: tag, head = 'halt:stuck', '해결 못 함'            # 24시간이 지나도 그대로 → 스스로 풀지 못함
                if tag: e['kk'] = True; e['ntext'] = txt[:80]            # 카카오톡이 나간 문제 — 풀리면 '해결'도 카카오톡으로. ntext = 알림함에 들어갔는지 다음 시간에 볼 글 앞부분
                msgs.append((tag, f"[{head}] {txt}" + (' · 수리 에이전트에 넘김' if c.get('repair') and first else '') + ('' if first else f" ({how_long(e.get('since'))}째 그대로)")))
        elif cur:
            if cur.get('open') and cur.get('notified'):
                if cur.get('kk'): msgs.append(('halt:ok', f"[해결] {cur.get('label')} — 정상으로 돌아옴({NOW:%m/%d %H:%M} 확인)"))
                else: msgs.append(('', f"[감시 해결] {cur.get('label')} — 정상으로 돌아옴({NOW:%m/%d %H:%M} 확인)"))
            elif cur.get('reruns'):
                print(f"{cur.get('label')}: 다시 돌린 뒤 정상"); msgs.append(('', f"[자동 복구] {cur.get('label')} — 다시 돌린 뒤 정상({NOW:%m/%d %H:%M} 확인)"))
            st.pop(c['key'], None)
    # 같은 실패가 되풀이됨: 24시간 안에 REPEAT_N 번 넘게 끊긴 것(다시 돌려 살렸더라도) → 멈출 위험. 같은 것은 24시간에 한 번만 알린다.
    for key, n, lab in hist_repeats(hist):
        msgs.append(('halt:risk', f"[멈출 위험] {lab} — 24시간 안에 {n}번 끊김. 그때마다 다시 살렸지만 되풀이되고 있어 멈출 수 있습니다"))
    hist_changed = hist_save(hist)
    os.makedirs('state', exist_ok=True); os.makedirs('report', exist_ok=True); os.makedirs('alerts', exist_ok=True)
    after = json.dumps(st, ensure_ascii=False, sort_keys=True)
    if after != before:
        json.dump(st, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
        L = ['# 감시 상태', '', f'- 바뀐 시각: {NOW:%Y-%m-%d %H:%M} KST', '']
        L += [f"- {'열림' if v.get('open') else '다시 돌리는 중'} · {v.get('label')} · {v.get('text', '')} · {v.get('since')}부터 · 재시도 {v.get('reruns', 0)}번" for k, v in sorted(st.items())] or ['- 열린 문제 없음']
        open(MD, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    # 2026-12-26 사용자 승인 U-1224-27: 조용한 고장이 새로 걸리면 알림함 한 통(카카오톡 아님 — 종류 줄 없음). 이미 대기열 번호가 있는 것은 보내지 않고, 하루 3통까지.
    try:
        EN = 'state/evolve_note.json'; d0 = f'{NOW:%Y-%m-%d}'; evs = [x for x in evolve_requests() if x['key'] != 'evolve:code']
        try: en = json.load(open(EN, encoding='utf-8'))
        except Exception: en = {}
        seen = [k for k in en.get('seen', []) if k in {x['key'] for x in evs}]          # 풀린 것은 잊는다(다시 걸리면 다시 알림). 수리 요청에 먼저 들어갔더라도(ops-sync) 알림은 여기서 한 번
        fresh = [x for x in evs if x['key'] not in seen]; n = en.get('n', 0) if en.get('day') == d0 else 0
        if fresh and n < 3:
            msgs.append(('', f"[조용한 고장] 실행은 성공인데 값이 틀린 것 {len(fresh)}건을 새로 찾았습니다 — " + ' / '.join(x['text'].split(' — 확인·처리 순서')[0] for x in fresh[:3]) + (f' 외 {len(fresh) - 3}건' if len(fresh) > 3 else '') + ' · 수리 에이전트가 확인해 고치거나 대기열에 올립니다(총괄 웹판 대기열 칸)'))
            seen += [x['key'] for x in fresh]; n += 1
        new_en = {'day': d0 if n else en.get('day', d0), 'n': n, 'seen': sorted(seen)}
        if (fresh and n) or sorted(en.get('seen', [])) != new_en['seen']:
            os.makedirs('state', exist_ok=True); json.dump(new_en, open(EN, 'w', encoding='utf-8'), ensure_ascii=False)
    except Exception as ex: errs.append(f'조용한 고장 알림: 확인 불가({str(ex)[:80]})')
    req_changed = write_req(st)      # 2026-11-26: 감시 상태가 그대로여도 업그레이드 요청이 바뀌면 다시 쓴다
    # 알림 글: 카카오톡 대상(첫 줄에 '!종류')을 앞에 둔다. 알림함은 긴 글도 받으므로 600자까지(카카오톡은 kakao_send.py 가 200자로 자름). 한 번에 12통까지.
    cut = lambda m: m if len(m) <= 600 else m[:599] + '…'
    msgs.sort(key=lambda x: 0 if x[0] else 1)
    if msgs: open(KAKAO, 'w', encoding='utf-8').write('\n=====\n'.join((f'!{tag}\n' if tag else '') + cut(m) for tag, m in msgs[:12]) + '\n')
    for e in errs: print(e)
    try:      # 카카오톡으로 못 나간 글이 남아 있으면 다시 보내기를 부른다(실패해도 감시는 그대로)
        left = kakao_pending(ibx)
        if left and (left[0] or left[1]): print(f"카카오톡으로 못 나간 글 {left[0]}통 · 모의투자 보충 {'·'.join(left[1]) or '없음'} — 다시 보내기(inbox-tool retry)를 부름")
        elif left: print(f'알림 안전망: 알림함 최근 {len(ibx)}통 확인 · 카카오톡으로 못 나간 글 0 · 모의투자 보충 없음')
    except Exception as ex: print(f'카카오톡 다시 보내기 확인 불가({str(ex)[:80]})')
    print(f'감시: 항목 {len(RUNS) + len(FRESH)}개 · 열린 문제 {sum(1 for v in st.values() if v.get("open"))}개 · 알림 {len(msgs)}통(카카오톡 대상 {sum(1 for x in msgs[:12] if x[0])}) · 확인 불가 {len(errs)}개')
    out = os.environ.get('GITHUB_OUTPUT')
    if out: open(out, 'a').write(f"send={'1' if msgs else '0'}\nchanged={'1' if after != before or msgs or req_changed or hist_changed else '0'}\n")


if __name__ == '__main__':
    sys.exit(sync_only() if '--sync-only' in sys.argv else main())
