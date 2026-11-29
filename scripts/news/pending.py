"""Claude가 매일 해석을 써야 할 기사·회사 목록을 뽑는다 (매일 뉴스 해석 작업용).

python3 scripts/news/pending.py --industry apparel,auto,bio --max 40 --rotate 7

1) 우선: 자동 분류만 붙어 있는 최근 기사 중 숫자를 바꿀 수 있는 종류(실적·수주·증자·주주환원·법적·인허가·인수합병·증설·증권사 의견)
2) 순환: 최근 7일 안에 Claude가 확인하지 않은 회사(config/news_reads/<업종>.json 의 checked 날짜가 가장 오래된 순),
   전체 회사를 --rotate 일에 한 번씩 확인하도록 하루 몫(회사 수 ÷ rotate)을 고른다.
출력: 업종·코드·회사명·기사(날짜|분류|제목|URL)·이전 해석 날짜
"""
import json, os, re, sys
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import freshness as F  # noqa: E402

E = F.E
IMPORTANT = re.compile(r"^\[자동 분류\] (계약금액|수주|주식 수가|주주환원|증권사|실적 기사|법적|인허가|지배구조|생산능력)")


def main():
    a = sys.argv[1:]
    inds = (a[a.index("--industry") + 1] if "--industry" in a else "all")
    inds = F.industries() if inds == "all" else inds.split(",")
    mx = int(a[a.index("--max") + 1]) if "--max" in a else 40
    rot = int(a[a.index("--rotate") + 1]) if "--rotate" in a else 7
    today = F.TODAY
    pri, rota = [], []
    for ind in inds:
        dd = E.data_dir(ind)
        rv = E.load(os.path.join(dd, "reviews.json"), {}) or {}
        cos = {c["code"]: c for c in (E.load(os.path.join(dd, "companies.json"), {}) or {}).get("companies", [])}
        ov = (E.load(os.path.join(F.ROOT, "config", "news_reads", f"{ind}.json"), {}) or {}).get("companies", {})
        allc = list((rv.get("companies") or {}).items())
        for code, r in allc:
            items = [n for n in r.get("news") or [] if n.get("auto") and IMPORTANT.search(n.get("read") or "")]
            if items:
                pri.append((max(n["date"] for n in items), ind, code, cos.get(code, {}).get("name", code), items, ov.get(code, {}).get("checked")))
        quota = max(1, -(-len(allc) // rot))
        olds = sorted(allc, key=lambda kv: (ov.get(kv[0], {}).get("checked") or "0000"))
        for code, r in olds[:quota]:
            ck = ov.get(code, {}).get("checked")
            if ck and (today - dt.date.fromisoformat(ck)).days < rot:
                continue
            items = [n for n in r.get("news") or [] if n.get("auto")]
            rota.append((ind, code, cos.get(code, {}).get("name", code), items, ck))
    pri.sort(key=lambda x: x[0], reverse=True)
    print(f"# 우선 해석 대상 (숫자를 바꿀 수 있는 새 기사) {len(pri)}개사 중 최대 {mx}")
    for d, ind, code, nm, items, ck in pri[:mx]:
        print(f"\n## {ind} {code} {nm} (마지막 확인 {ck or '없음'})")
        for n in items:
            print(f"- {n['date']} | {n['read'][7:20]} | {n['title']} | {n.get('url', '')}")
    print(f"\n# 순환 점검 대상 ({rot}일에 한 번 모든 회사) {len(rota)}개사")
    for ind, code, nm, items, ck in rota:
        t = " / ".join(n["title"][:40] for n in items[:3]) or "새 기사 없음"
        print(f"- {ind} {code} {nm} (마지막 확인 {ck or '없음'}): {t}")


if __name__ == "__main__":
    main()
