# 금융 대시보드 (docs/finance, `--industry finance`)

은행·증권·보험·카드·캐피탈·GA·벤처캐피탈·부동산신탁·결제/핀테크 상장사 76개(비금융 지주·스팩 제외).

## 파일
| 파일 | 역할 |
|---|---|
| `universe.py` | 76개사·11개 하위 업종 → `config/finance/companies.json` |
| `seed_ed.py` | DART 수집 전 '실적 랭킹'(earnings-dashboard) 집계로 실적 시드(60개사) + `snapshot.json` |
| `fin_common.py` | 원고 함수 `F()`(금융용: 정상 ROE·성장률·자기자본비용)와 `NS()` 뉴스 |
| `fin_sector.py` | 하위 업종 해설(SECS)과 업종 공통 뉴스 |
| `fin_a.py`~`fin_d.py` | 회사별 원고(은행 / 증권 / 보험·카드·GA / VC·신탁·핀테크) |
| `build_deep.py` | deep.json·reviews.json·config/finance/valuation.json 생성 |
| `valuation_head.json` | 적정가 공통 가정(`fin_mode: true`, 영구성장률 2%) |

## 적정가(금융업 방식)
`scripts/finval.py`가 공용 `build_valuation.py`에 `fin_mode`일 때만 끼어들어요.
- 정상 이익 = 지배주주 자본 × 정상 ROE(최근 3년·사이클 판단), 순현금은 더하지 않아요(예금·차입이 영업 자산이라).
- 적정 PBR = (ROE − g) ÷ (r − g). 성장률 g는 ROE의 70%를 넘지 않게 묶어요.
- 삼성생명은 삼성전자 지분가치가 시총보다 커서 ROE 모형 대신 합산가치(SOTP) 설명만 둬요.

## 갱신
```
python scripts/finance/build_deep.py
python scripts/build_valuation.py --industry finance
python scripts/reviews/refresh.py --industry finance
```
DART 원자료는 국내 PC에서 `scripts\dart_all.bat`(finance 포함)로 수집해요. 뉴스 해석 추가는 `fin_news_YYYYMMDD.py`.
