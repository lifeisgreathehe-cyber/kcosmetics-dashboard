# 통신·통신장비·부품 대시보드 원고 (docs/telecom)

80개사, 11개 하위 업종: 통신 서비스, 유료방송, 통신 유통·고객센터·알뜰폰, 메시징·VAN·통신 SW, 통신망 구축·네트워크 SI,
기지국·중계기·안테나, RF 부품(GaN·필터), 유선·전송·가입자 장비, 광통신, 위성·측정·특수 무선, 단말 부품·홈네트워크·차량 기기.
경계: LG전자 → 전기전자, AP위성·제노코·휴니드 → 방산, 한화비전·슈프리마·파이오링크 → 소프트웨어·보안, 나이스정보통신 → 금융, 기가레인 → 반도체.

| 파일 | 내용 |
|---|---|
| `universe.py` | 회사 목록 → `config/telecom/companies.json` |
| `seed_ed.py` | 첫 실적 시드(실적 랭킹 대시보드 DART 집계). DART 수집(fill-gaps·PC)이 덮어써요 |
| `snapshot.json` | 재무상태표 없는 회사의 자기자본 임시값(시총÷PBR) |
| `sector.py` / `news_sector.py` | 하위 업종 전문가 해설 / 3분기 실적·업황 기사와 해석 |
| `deep_a~c.py` | 80개사 원고. `X(...)` 한 번에 한 회사, `e1=None`이면 적정가 대신 대체 적정가 |
| `build_deep.py` | 원고 → `docs/telecom/data/deep.json`, `reviews.json`, `config/telecom/valuation.json` |

실행
```
python scripts/telecom/build_deep.py
python scripts/build_valuation.py --industry telecom
```
산업 동향: KOSIS 전기통신·유선·무선·방송 서비스업생산지수, 통신·방송장비 생산·출하·재고(`config/telecom/kosis.json`),
관세청 기지국·네트워크 장비·안테나·광케이블 수출(`config/telecom/customs.json`), 선행·동행 지표 `config/trends/telecom.json`.
