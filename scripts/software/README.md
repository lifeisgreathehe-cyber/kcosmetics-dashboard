# 소프트웨어·보안 대시보드 (docs/software, `--industry software`)

160개사, 11개 그룹(IT서비스·SI·클라우드 / 사이버보안 / 물리보안·영상·생체인증 / 기업용 SW / 데이터·DB·IT운영 SW / AI 소프트웨어(기타) / 산업·임베디드·모빌리티 SW / 핀테크·금융 SW / 헬스케어 IT / 교육·HR·플랫폼·BPO / 디지털자산·기타).
AI 모델·비전·의료 AI는 기계·로봇·AI(docs/machine), 통신 SW는 통신, 지주회사는 지주 대시보드에 있어요.

## 다시 만들기
1. `python3 scripts/software/universe.py <시장 목록 json>` → config/software/companies.json
2. `python3 scripts/software/seed_ed.py <earnings-dashboard>/data/co` → docs/software/data/companies.json (DART 수집 전 시드)
3. 원고: `deep_a~d.py` (X()/Y(), common.py), 업종 해설 sector.py, 3분기 기사 news_sector.py
4. `python3 scripts/software/build_deep.py` → deep.json·reviews.json·config/software/valuation.json
5. `python3 scripts/build_valuation.py --industry software`
6. `python3 scripts/reviews/refresh.py --industry software` (build_deep 뒤 항상)

PC에서 `scripts\dart_all.bat` 를 한 번 돌리면 시드 회사가 DART 10년치로 바뀌어요(fill-gaps.yml도 매일 빈칸을 채워요).
손으로 갱신: docs/software/data/cycle.json, news_exports.json.
