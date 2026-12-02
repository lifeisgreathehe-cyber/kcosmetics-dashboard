#!/usr/bin/env python3
"""매일 조사 작업용: 실적이 크게 바뀐 해 중 '확인된 원인'(config/year_causes/<업종>.json)이 아직 없는 회사를 골라 준다.

우선순위: ① 최근 연도(2025→2024→…) 급변 해가 미확인인 회사 ② 시가총액 큰 순 ③ 확인한 지 오래된 순(90일 넘으면 다시).
각 회사에 조사 재료 경로를 같이 출력한다:
  - docs/<업종>/data/turns/<code>.json  years[y].head / f(자동 점검) / dart(회사 공시 사유) / orders(수주 공시)
  - raw/causes/biz/<code>.json           사업보고서 '사업의 개요'·'매출(및 수주상황)' 절(3년 간격, 부문별 매출 3개년)
  - raw/<업종>/dart_docs/<code>.json     최신 사업·분기보고서 '사업의 내용'
  - docs/<업종>/data/news_hist.json·research_hist.json  뉴스·증권사 리포트 제목
사용: python scripts/turns/research_queue.py --n 25 [--industry semi]  → JSON 목록
작성 규칙은 scripts/turns/RESEARCH_GUIDE.md
"""
import argparse, datetime as dt, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--industry", default="all")
    a = ap.parse_args()
    today = dt.date.today()
    rows = []
    inds = [("cosmetics", DOCS / "data")] + [(p.parent.parent.name, p.parent) for p in sorted(DOCS.glob("*/data/companies.json"))]
    for ind, data in inds:
        if a.industry != "all" and ind != a.industry:
            continue
        cos = (jload(data / "companies.json", {}) or {}).get("companies") or []
        quotes = (jload(data / "quotes.json", {}) or {}).get("quotes") or (jload(data / "quotes.json", {}) or {})
        done = jload(ROOT / "config/year_causes" / f"{ind}.json", {}) or {}
        for c in cos:
            code = c["code"]
            t = jload(data / "turns" / f"{code}.json", {}) or {}
            ys = sorted((t.get("years") or {}).keys(), reverse=True)
            if not ys:
                continue
            have = done.get(code) or {}
            todo = []
            for y in ys:
                h = have.get(y)
                if not h:
                    todo.append(y)
                    continue
                try:
                    if (today - dt.date.fromisoformat(h.get("checked", "2000-01-01"))).days > 90 and "확인 중" in json.dumps(h, ensure_ascii=False):
                        todo.append(y)
                except ValueError:
                    todo.append(y)
            if not todo:
                continue
            q = quotes.get(code) if isinstance(quotes, dict) else None
            sh = (c.get("shares") or {}).get("common") or 0
            cap = round(((q or {}).get("price") or 0) * sh / 1e8)  # 억원
            rows.append({"industry": ind, "code": code, "name": c["name"], "group": c.get("group", ""), "years": todo,
                         "recent": int(todo[0]), "cap": cap,
                         "materials": {"turns": str((data / "turns" / f"{code}.json").relative_to(ROOT)),
                                       "biz": f"raw/causes/biz/{code}.json" if (ROOT / f"raw/causes/biz/{code}.json").exists() else None,
                                       "dart_docs": next((str(p.relative_to(ROOT)) for p in ROOT.glob(f"raw/*/dart_docs/{code}.json")), None) or (
                                           f"raw/dart_docs/{code}.json" if (ROOT / f"raw/dart_docs/{code}.json").exists() else None),
                                       "config": f"config/year_causes/{ind}.json"}})
    rows.sort(key=lambda r: (-r["recent"], -(r["cap"] or 0)))
    print(json.dumps({"left": len(rows), "batch": rows[: a.n]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
