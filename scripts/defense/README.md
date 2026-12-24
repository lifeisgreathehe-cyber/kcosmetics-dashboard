# 방산·항공우주 대시보드 (docs/defense, `--industry defense`)

- 기업 27개사: `config/defense/companies.json` ← `scripts/defense/universe.py` (체계·종합 방산 5 · 방산 전자·유도 7 · 방산 구동·방호 2 · 항공기 부품 6 · 우주·위성 7)
- 다른 대시보드에 있는 회사: 풍산(철강·비철), 한화오션·한화엔진·STX엔진(조선), 인텔리안테크·LIG아큐버(통신), SNT다이내믹스(자동차).
- 통계: `config/defense/kosis.json` (무기 및 총포탄 C252, 항공기·우주선 C313 생산·출하·재고지수), `config/defense/customs.json` (HS 9301·9305·9306·8710·8802·8803·8807·8806, 국가별 8710)
- 선행·동행 판정: `config/trends/defense.json`

## 분석 원고 고치는 법
1. `deep_a.py`(체계) · `deep_b.py`(전자·구동) · `deep_c.py`(항공 부품) · `deep_d.py`(우주)의 `C(...)`를 고쳐요. 업종 공통 해설은 `sector.py`, 공통 뉴스는 `news_sector.py`.
2. `python scripts/defense/build_deep.py` → deep.json · reviews.json · config/defense/valuation.json
3. `python scripts/build_valuation.py --industry defense`
- 첫 실적은 `seed_ed.py`(실적 랭킹 시드). 11개사는 최근 분기만 있어요 → Actions fill-gaps(매일 07:10)가 DART에서 채워요.
- 정상 이익(E1)은 수주잔고 소화 속도 기준이에요. 적자 회사는 `skip` → 공용 대체 적정가(altval).
