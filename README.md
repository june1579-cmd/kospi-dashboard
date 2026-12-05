# paper-data — 모의투자 연구소 자료 가지 (2026-12-05~)

main 을 무겁게 하지 않으려고 따로 둔 자료 가지. 코드는 main 의 `paper/`, 설명은 main 의 `PAPER_AGENT.md`.

- `bars/etfx/YYYY-MM.csv.gz` — KODEX 레버리지(122630)·인버스(114800)·200선물인버스2X(252670) 정규장 1분봉(한국투자 API, 조회만)
- `bars/stk/YYYY-MM.csv.gz` — 종목 에이전트(테마 강세·통합 명단)가 그날 살 수 있었던 종목의 정규장 1분봉
- `bars/state.json` — 받은 날·종목 기록(빈 응답은 두 번까지만 다시 받음)

칸: date, code, time(HHMMSS), o, h, l, c, v — reach-bars 가지와 같은 꼴.
만드는 곳: main 의 `paper/collect.py` · `.github/workflows/paper.yml`
