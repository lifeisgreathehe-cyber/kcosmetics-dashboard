# 인터넷·게임·엔터·미디어 대시보드 원고 (docs/internet)

103개사, 8개 하위 업종: 포털·플랫폼, 게임(대형), 게임(중소형), 엔터·음악, 드라마·영화·극장, 애니·캐릭터·웹툰, 방송·언론, 광고·마케팅.
통신(스카이라이프·LG헬로비전)·금융(카카오페이·카카오뱅크)·지주(다우기술)는 해당 업종 대시보드에서 다뤄요.

| 파일 | 내용 |
|---|---|
| `universe.py` | 회사 목록·하위 업종·뉴스 검색어 → `config/internet/companies.json` |
| `seed_ed.py` | 첫 실적 시드(실적 랭킹 대시보드 DART 집계). 국내 PC에서 DART 수집하면 덮어써져요 |
| `sector.py` | 하위 업종별 전문가 해설(회사 해설 앞에 붙음) |
| `news_sector.py` | 3분기 실적 기사와 해석(회사 원고에서 씀) |
| `deep_a~d.py` | 103개사 심층 분석·리뷰·적정가 가정(정상 이익 E1, 성장률, 할인율). `X(...)` 한 번에 한 회사 |
| `build_deep.py` | 위 원고 → `docs/internet/data/deep.json`, `reviews.json`, `config/internet/valuation.json` |
| `valuation_head.json` | 적정가 방법 설명, 하위 업종별 사이클 위치 |

실행 순서
```
python scripts/internet/build_deep.py
python scripts/build_valuation.py --industry internet
```
- 산업 동향: KOSIS 서비스업생산지수(게임·포털·정보서비스·드라마/영화 제작·극장·방송·광고, `config/internet/kosis.json`), 관세청 음반 수출(`config/internet/customs.json`).
- 선행·동행 판정 지표: `config/trends/internet.json`(공용 모듈 `scripts/trends`).
- 적자가 이어지는 회사(`X(..., e1=None, ...)`)는 적정가를 계산하지 않아요. 흑자 전환이 2개 분기 이상 확인되면 E1을 넣으세요.
