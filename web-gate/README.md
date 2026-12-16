# 웹판 잠금 관문 (kospi-web)

2026-12-16 사용자 요청: "웹판 첫 화면만 우선 잠금 … 로그인 하기 전까지는 어떤 내용도 보이지 않도록".

- 새 주소: **https://kospi-web.june1579.workers.dev/kospi-dashboard/** (경로는 옛 github.io 와 같음 — `…/watch/`, `…/fo/#s11` 그대로)
- 로그인 전: 잠금 화면 하나(401)만. 메뉴·판 이름·숫자·자료 파일(json·js) 모두 안 나감. 자료를 부르는 요청은 본문 없는 401.
- 옛 주소(june1579-cmd.github.io/kospi-dashboard/…): 관문이 준비되면 웹판 파일을 하나도 내보내지 않고 같은 경로의 새 주소로 넘긴다
  (`pages-stub/` 의 404.html·_config.yml 을 web-gate 워크플로가 docs/ 에 넣음). 카톡 알림·즐겨찾기 링크는 그대로 써도 된다.

## 비밀번호 넣기·바꾸기 (사용자가 직접 — 저장소·워크플로·대화에 두지 않음)

1. Cloudflare 대시보드 → **Workers & Pages** → **kospi-web** → **Settings** → **Variables and Secrets** → **+ Add**
2. Type **Secret**, Variable name **`WEB_PASSWORD`**, Value 에 비밀번호 → **Deploy**
3. 바로 적용된다. 몇 분 안에 web-gate 워크플로가 옛 주소를 닫는다.

바꿀 때도 같은 자리에서 값을 고친다 → 모든 기기가 다시 로그인. 지우면 아무도 못 들어간다(잠긴 채).
`SESSION_KEY`(로그인 유지 서명 열쇠)는 워크플로가 처음 한 번 무작위로 만든다 — 지우면 다음 배포 때 새로 만들고 모든 기기가 다시 로그인.

## 어떻게 지키나

| 항목 | 방식 |
|---|---|
| 비밀번호 확인 | Worker 안에서 Cloudflare 비밀값과 비교(브라우저 코드에 정답·해시 없음) |
| 로그인 유지 | 서명 쿠키 `__Host-kw` 30일(15일 넘게 지나 다시 열면 새 30일). HttpOnly·Secure·SameSite=Lax |
| 틀린 시도 | 한 인터넷 주소 15분(직전 15분 포함) 5번, 전체 30번 넘으면 잠시 막음 · 틀린 답 0.8초 늦게 · 셈은 KV `kospi-web-gate` |
| 막힌 동안 | 맞는 비밀번호도 받지 않음(막힌 동안 맞히기를 못 이어 가게). 이미 로그인한 기기는 그대로 |
| 그 밖 | `X-Robots-Tag: noindex` · 다른 사이트 창(iframe)에 못 넣음 · 로그인 뒤 돌아갈 곳은 이 사이트 웹판 경로만 |
| 잠그기 | 관문 주소의 메뉴 1줄 끝 자물쇠 단추(`/__logout`) — 이 기기 로그인만 지움 |

## 아직 잠그지 않은 것(다음 단계)

- 실시간 중계소(kospi-rt-relay)·총괄 창구(kospi-ops-hub)의 읽기 주소, raw.githubusercontent.com 자료, 공개 저장소 자체.

## 무료 한도

Cloudflare Worker 요청은 계정 전체 하루 10만(UTC 0시 = 한국 오전 9시에 새로 셈). 이 관문은 웹판의 모든 요청을 받고(정적 파일도 Worker 를 거쳐야 잠글 수 있음),
넘으면 중계소까지 같이 막힌다. web-gate 워크플로가 한 시간에 한 번쯤 Worker 별 요청 수를 적고 8만을 넘으면 경고한다.

## 옛 주소의 화면 설정 옮기기

브라우저 저장값(localStorage — 관심 100칸 기기 번호·칸, 한번에 보기 배치, 검정 배경 등)은 주소마다 따로다.
옛 주소 링크로 들어가면 안내 쪽이 그 브라우저의 옛 저장값을 주소 뒤 `#kwmig=` 에 실어 넘기고(서버로는 안 감), 잠금 화면·webnav.js 가 받아 넣는다.
받는 쪽은 바로 앞 쪽이 옛 주소일 때만 받는다. 처음 한 번은 덮어쓰고 그 뒤로는 빈 값만 채운다. 옛 쪽은 7일에 한 번만 다시 보낸다.

## 파일

- `worker.js` 관문 · `test.mjs` 점검(`node test.mjs`, 무작위 시험 비밀번호) · `build.sh` docs/ → `_site/kospi-dashboard/`
- `wrangler.toml` (정적 파일 `run_worker_first = true`, KV `GATE_KV`) · `usage.py` 요청 수 · `pages-stub/` 옛 주소용 안내 쪽
- 배포: `.github/workflows/web-gate.yml` — web-gate/ push · docs/ 에 커밋하는 워크플로(목록)가 끝날 때 · 30분마다(예비) · 손 실행. docs/ 가 같으면 건너뜀.
  ('pages build and deployment' 는 workflow_run 으로 잡히지 않음 — 2026-12-16 확인. 새 수집 워크플로를 만들면 목록에 이름을 더하면 더 빨리 올라감)

## 되돌리기

- 옛 주소를 다시 공개로: `docs/_config.yml`·`docs/404.html` 삭제 + web-gate 워크플로의 '옛 주소 닫기' 단계를 끔(안 끄면 다시 넣음).
- 관문 끄기: Cloudflare 에서 kospi-web Worker 삭제(또는 web-gate 워크플로 끄기).
