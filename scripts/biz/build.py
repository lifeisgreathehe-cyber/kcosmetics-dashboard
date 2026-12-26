#!/usr/bin/env python3
"""사업 구조 설명(config/biz/<업종>/<코드>.json) → docs/<업종>/data/biz.json.

2026-12-11 채진 요청: 기업 설명에 핵심 공정·주요 제품 표, 부문/지역 매출 비중, 해자, 실적 체크포인트를 전 종목 보충.
형식·작성 원칙은 config/biz/README.md. 화면은 docs/shared/biz.js(nav.js가 자동 로드).

실행:
  python scripts/biz/build.py              # 전 업종 biz.json 재생성 + 검사
  python scripts/biz/build.py --queue 20   # 아직 없거나 오래된(180일) 회사를 시가총액 순으로 20개 출력(예약 작업이 사용)
"""
import argparse
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"
CFG = ROOT / "config/biz"
STALE_DAYS = 180


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def industries():
    out = []
    if (DOCS / "data/companies.json").exists():
        out.append(("cosmetics", DOCS / "data"))
    for p in sorted(DOCS.glob("*/data/companies.json")):
        if (p.parent / "deep.json").exists():
            out.append((p.parent.parent.name, p.parent))
    return out


def check(code, e):
    """필수 칸·출처 키 검사. 문제 목록을 돌려준다."""
    bad = []
    for k in ("name", "asof", "summary", "products", "moat", "checkpoints", "src"):
        if not e.get(k):
            bad.append(f"{k} 없음")
    keys = set((e.get("src") or {}).keys())
    for sec in ("products", "split", "moat", "checkpoints"):
        for it in e.get(sec) or []:
            for s in it.get("src") or []:
                if s not in keys:
                    bad.append(f"{sec} 출처 '{s}' 가 src에 없음")
    return bad


def build():
    total, problems = 0, []
    for ind, data in industries():
        cos = {c["code"]: c for c in (jload(data / "companies.json", {}) or {}).get("companies") or []}
        res = {}
        for f in sorted((CFG / ind).glob("*.json")):
            e = jload(f)
            if not e:
                problems.append(f"{ind}/{f.name}: JSON 오류")
                continue
            code = f.stem
            if code not in cos:
                problems.append(f"{ind}/{code}: 대시보드에 없는 회사")
                continue
            problems += [f"{ind}/{code}: {b}" for b in check(code, e)]
            res[code] = e
        (data / "biz.json").write_text(json.dumps({"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                                   "note": "사업 구조 설명(config/biz)", "companies": res},
                                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        total += len(res)
        print(f"{ind}: {len(res)}/{len(cos)}개사")
    print(f"합계 {total}개사")
    for p in problems:
        print("  점검:", p)
    return problems


def queue(n):
    today = dt.date.today()
    rows = []
    for ind, data in industries():
        cos = (jload(data / "companies.json", {}) or {}).get("companies") or []
        val = (jload(data / "valuation.json", {}) or {}).get("companies") or {}
        for c in cos:
            code = c["code"]
            e = jload(CFG / ind / f"{code}.json")
            if e:
                try:
                    age = (today - dt.date.fromisoformat(e.get("asof", "2000-01-01"))).days
                except ValueError:
                    age = 9999
                # 12/25 깊이 기준(케이엔제이 수준): deep·swot이 없는 예전 원고는 다시 쓸 대상
                if age < STALE_DAYS and e.get("deep") and e.get("swot"):
                    continue
            mcap = (val.get(code) or {}).get("mcap") or 0
            has_dart = (ROOT / f"raw/causes/biz/{code}.json").exists()
            rows.append((0, -mcap, ind, code, c.get("name", ""), has_dart))
    rows.sort()
    for r in rows[:n]:
        old = (CFG / r[2] / f"{r[3]}.json").exists()
        print(f"{r[2]}\t{r[3]}\t{r[4]}\t시총{-r[1] // 100:,}억\t{'DART절 있음' if r[5] else 'DART절 없음'}\t{'예전 원고 심화' if old else '새로 작성'}")
    print(f"# 남은 대상 {len(rows)}개사")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", type=int, default=0)
    a = ap.parse_args()
    if a.queue:
        queue(a.queue)
    else:
        build()
