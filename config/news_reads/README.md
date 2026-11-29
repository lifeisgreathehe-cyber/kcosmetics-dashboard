# Claude가 매일 쓰는 뉴스 해석 (업종별 오버레이)

`scripts/news/freshness.py` 가 하루 6번(뉴스 수집 직후) `reviews.json` 에 합친다. 자동 분류(`[자동 분류]`)보다 우선한다.

파일: `config/news_reads/<업종>.json` (화장품은 `cosmetics.json`)

```json
{
 "asof": "2026-11-29",
 "companies": {
  "068270": {
   "checked": "2026-11-29",
   "take": "(선택) 최신 뉴스를 반영한 판단 — 반도체처럼 화면에 판단 칸이 있는 업종만 보임",
   "asof": "2026-11-29",
   "items": [
    {"date": "2026-11-29", "src": "매체", "title": "news.json 원문 제목 그대로", "url": "news.json 원문 링크",
     "read": "어떻게 볼까: 사이클 요인인지 경쟁력(구조) 요인인지, 가치에 어떻게 반영했는지", "impact": "pos|neg|neu"}
   ]
  }
 }
}
```

- `checked`: 그날 Claude가 이 회사 뉴스를 확인했다는 표시(새 해석이 없어도 적는다). `scripts/news/pending.py` 가 7일 안에 모든 회사를 한 번씩 확인하도록 이 날짜가 오래된 회사부터 고른다.
- 회사당 `items` 는 최근 8건까지만 남긴다. 숫자는 기사에서 확인된 것만 쓴다.
