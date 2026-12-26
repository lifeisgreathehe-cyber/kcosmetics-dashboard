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


# 12/26 채진 기준: "그 기업의 사업을 충분히 이해할 수 있게. 피상적이고 의미 없는 숫자나 글의 나열이 아니라."
# 어느 회사에나 붙일 수 있는 상투 문장을 잡아낸다(경고만, 원고 작성자가 고친다).
GENERIC = ["경쟁력을 갖추고", "경쟁력을 보유", "성장이 기대", "기대돼요", "다양한 제품", "다양한 고객", "꾸준히 성장",
           "지속적으로 성장", "업계 평균", "중앙값", "시장 지위를 공고", "입지를 강화", "기술력을 바탕으로", "주목할 만해요",
           "긍정적이에요", "우려가 있어요", "변동성이 있어요", "업황에 따라 달라요"]
CORE = ("summary", "chain", "products", "deep", "checkpoints")          # 사업 이해 핵심(1순위)
FULL = CORE + ("moat", "invest", "swot", "caveats")                      # 전체 깊이 기준


def is_deep(e):
    return bool(e) and all(e.get(k) for k in FULL)


def check(code, e):
    """필수 칸·출처 키·상투 문장 검사. 문제 목록을 돌려준다."""
    bad = []
    for k in ("name", "asof", "summary", "products", "moat", "checkpoints", "src"):
        if not e.get(k):
            bad.append(f"{k} 없음")
    keys = set((e.get("src") or {}).keys())
    for sec in ("products", "split", "moat", "checkpoints", "deep"):
        for it in e.get(sec) or []:
            for s in it.get("src") or []:
                if s not in keys:
                    bad.append(f"{sec} 출처 '{s}' 가 src에 없음")
    if e.get("deep") or e.get("swot"):                                  # 깊이 기준 원고만 상투 문장 검사
        txt = json.dumps({k: e.get(k) for k in ("summary", "chain", "deep", "moat", "checkpoints")}, ensure_ascii=False)
        hit = [g for g in GENERIC if g in txt]
        if hit:
            bad.append("상투 문장(이 회사만의 설명으로 바꿀 것): " + ", ".join(hit))
        if len(e.get("deep") or []) < 3:
            bad.append("deep 소제목 3개 미만(사업 이해 설명 부족)")
    return bad


def all_codes():
    """종목코드 → [업종…] (두 대시보드에 있는 회사 포함), 이름."""
    m, names = {}, {}
    for ind, data in industries():
        for c in (jload(data / "companies.json", {}) or {}).get("companies") or []:
            m.setdefault(c["code"], []).append(ind)
            names[c["code"]] = c.get("name", "")
    return m, names


def sync():
    """같은 회사가 여러 대시보드에 있으면 가장 깊고 최신인 원고를 나머지 폴더에도 복사한다(중복 작성·중복 집계 방지)."""
    m, _ = all_codes()
    n = 0
    for code, inds in m.items():
        if len(inds) < 2:
            continue
        cands = [(is_deep(e), e.get("asof", ""), i, e) for i in inds if (e := jload(CFG / i / f"{code}.json"))]
        if not cands:
            continue
        best = max(cands, key=lambda x: (x[0], x[1]))
        for i in inds:
            cur = jload(CFG / i / f"{code}.json")
            if cur != best[3]:
                (CFG / i).mkdir(parents=True, exist_ok=True)
                (CFG / i / f"{code}.json").write_text(json.dumps(best[3], ensure_ascii=False, indent=2), encoding="utf-8")
                n += 1
    if n:
        print(f"두 대시보드 회사 원고 복사 {n}건")


def build():
    sync()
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
        out = data / "biz.json"
        old = jload(out, {}) or {}
        if res or out.exists():
            if old.get("companies") != res:                              # 내용이 같으면 파일을 건드리지 않음(갱신 시각만 바뀌는 변경 방지)
                out.write_text(json.dumps({"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                           "note": "사업 구조 설명(config/biz)", "companies": res},
                                          ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        total += len(res)
    print(f"원고 {total}건(업종별 합계)")
    status()
    for p in problems:
        print("  점검:", p)
    return problems


def open_pr_codes():
    """열린 claude/biz- PR이 이미 쓰고 있는 회사(다른 실행과 겹치지 않게). gh가 없거나 실패하면 빈 집합."""
    import subprocess
    try:
        prs = json.loads(subprocess.run(["gh", "api", "repos/lifeisgreathehe-cyber/kcosmetics-dashboard/pulls?state=open&per_page=100"],
                                        capture_output=True, text=True, timeout=60).stdout or "[]")
        out = set()
        for pr in prs:
            if not pr.get("head", {}).get("ref", "").startswith("claude/biz-"):
                continue
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00"))
            if age.total_seconds() > 12 * 3600:                         # 12시간 넘게 열린 PR은 멈춘 것으로 보고 다시 쓸 대상에 넣음
                continue
            fs = json.loads(subprocess.run(["gh", "api", f"repos/lifeisgreathehe-cyber/kcosmetics-dashboard/pulls/{pr['number']}/files?per_page=100"],
                                           capture_output=True, text=True, timeout=60).stdout or "[]")
            for f in fs:
                fn = f.get("filename", "")
                if fn.startswith("config/biz/") and fn.endswith(".json"):
                    out.add(Path(fn).stem)
        return out
    except Exception:
        return set()


def status():
    m, _ = all_codes()
    deep = sum(1 for code, inds in m.items() if any(is_deep(jload(CFG / i / f"{code}.json")) for i in inds))
    some = sum(1 for code, inds in m.items() if any((CFG / i / f"{code}.json").exists() for i in inds))
    print(f"회사(중복 제거) {len(m)}개: 깊이 기준 완료 {deep} · 예전 원고 {some - deep} · 없음 {len(m) - some} → 남은 {len(m) - deep}개사")


def queue(n):
    today = dt.date.today()
    m, names = all_codes()
    busy = open_pr_codes()
    mc = {}
    for ind, data in industries():
        for code, v in ((jload(data / "valuation.json", {}) or {}).get("companies") or {}).items():
            mc[code] = max(mc.get(code, 0), v.get("mcap") or 0)
    rows = []
    for code, inds in m.items():
        es = [jload(CFG / i / f"{code}.json") for i in inds]
        ok = False
        for e in es:
            if is_deep(e):
                try:
                    ok = (today - dt.date.fromisoformat(e.get("asof", "2000-01-01"))).days < STALE_DAYS
                except ValueError:
                    pass
        if ok or code in busy:
            continue
        rows.append((-mc.get(code, 0), code, inds, any(es)))
    rows.sort()
    for r in rows[:n]:
        has_dart = (ROOT / f"raw/causes/biz/{r[1]}.json").exists()
        print(f"{','.join(r[2])}\t{r[1]}\t{names.get(r[1], '')}\t시총{-r[0] // 100:,}억\t{'DART절 있음' if has_dart else 'DART절 없음'}\t{'예전 원고 심화' if r[3] else '새로 작성'}")
    print(f"# 남은 대상 {len(rows)}개사(중복 제거, 열린 PR {len(busy)}개사 제외). 업종이 여럿이면 첫 업종 폴더에 쓰고 build.py가 나머지에 복사")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", type=int, default=0)
    ap.add_argument("--status", action="store_true", help="완료·남은 회사 수(중복 제거)만 출력")
    a = ap.parse_args()
    if a.queue:
        queue(a.queue)
    elif a.status:
        status()
    else:
        build()
