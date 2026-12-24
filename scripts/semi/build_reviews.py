"""반도체 회사별 리뷰(reviews_src.py) + 분기 실적 추세(companies.json) → docs/semi/data/reviews.json"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from reviews_src import R, NEXT
from new_src import NEW

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

# 신규 상장사: 첫 사업보고서가 나오기 전까지 DART에는 연간 실적이 없어서, 증권신고서 연간 숫자(백만원)를 함께 보여 준다.
SEED_ANNUAL = {
    "0155E0": {"2023": {"rev": 11400}, "2024": {"rev": 16200, "op": -300, "ni": -100}, "2025": {"rev": 14100, "op": -2400, "ni": -8000}},
    "0162D0": {"2023": {"rev": 50500, "op": 900}, "2024": {"rev": 59500, "op": 1100}, "2025": {"rev": 92300, "op": 7800, "ni": 3400}},
    "345290": {"2023": {"rev": 26135, "op": -6314}, "2024": {"rev": 37059, "op": -4735}, "2025": {"rev": 51609, "op": 4476}},
}


def clean(Q):
    """비어 있는 항목(None)은 0으로 두고, 매출이 없는 분기는 뺀다."""
    return {k: {f: (v.get(f) or 0) for f in ("rev", "op", "ni")} for k, v in Q.items() if v.get("rev")}


def eok(v):
    v = round(v / 100)
    return f"{v/10000:,.1f}조" if abs(v) >= 10000 else f"{v:,}억"


def trend(co):
    Q = clean(co["quarterly"])
    ks = sorted(Q)[-4:]
    out, gs = [], []
    for k in ks:
        prev = f"{int(k[:4])-1}{k[4:]}"
        p = Q.get(prev, {}).get("rev")
        gs.append(f"{(Q[k]['rev']/p-1)*100:+.0f}%" if p else "-")
    out.append(f"매출 성장률(전년 같은 분기 대비)이 {' → '.join(gs)}였고, {ks[-1]} 매출은 {eok(Q[ks[-1]]['rev'])}원이었어요.")
    om = [Q[k]["op"] / Q[k]["rev"] * 100 for k in ks if Q[k]["rev"]]
    out.append(f"영업이익률은 {ks[0]} {om[0]:.1f}%에서 {ks[-1]} {om[-1]:.1f}%로 {'올랐어요' if om[-1] > om[0] + 0.5 else '내려왔어요' if om[-1] < om[0] - 0.5 else '비슷했어요'}.")
    ni = sum(Q[k]["ni"] for k in ks)
    out.append(f"최근 4개 분기 순이익 합계는 {eok(ni)}원이에요." if ni > 0 else f"최근 4개 분기 순이익 합계는 {eok(-ni)}원 적자예요.")
    return out


def annual_trend(co):
    """분기 실적이 4개 미만인 신규 상장사: 연간 실적으로 추세를 보여 준다."""
    A = {k: v for k, v in sorted(co["annual"].items()) if v.get("rev")}
    ks = list(A)[-3:]
    revs = " → ".join("%s년 %s" % (k, eok(A[k]["rev"])) for k in ks)
    out = [f"상장 직후라 DART 분기 실적이 4개가 안 돼요. 증권신고서 기준 연간 매출은 {revs}원이에요."]
    out.append("영업이익률은 " + ", ".join(f"{k}년 {(A[k].get('op') or 0)/A[k]['rev']*100:.1f}%" for k in ks) + "예요.")
    Q = clean(co.get("quarterly") or {})
    for k in sorted(Q):
        q = Q[k]
        out.append(f"상장 후 첫 분기보고서({k})는 매출 {eok(q['rev'])}원, 영업이익 {eok(q['op'])}원(이익률 {q['op']/q['rev']*100:.1f}%), 순이익 {eok(q['ni'])}원이에요.")
    return out


def auto(co):
    """해석 원고가 아직 없는 회사: 숫자만으로 만든 자동 리뷰."""
    Q = clean(co["quarterly"])
    ks = sorted(Q)[-4:]
    last = Q[ks[-1]]
    prev = Q.get(f"{int(ks[-1][:4])-1}{ks[-1][4:]}", {})
    g = (last["rev"] / prev["rev"] - 1) * 100 if prev.get("rev") else 0
    om = last["op"] / last["rev"] * 100 if last["rev"] else 0
    om0 = Q[ks[0]]["op"] / Q[ks[0]]["rev"] * 100 if Q[ks[0]]["rev"] else 0
    tone = "pos" if g > 5 and om >= om0 else "neg" if g < -5 and om < om0 or last["op"] < 0 else "neu"
    title = f"{ks[-1]} 매출 {g:+.0f}%, 영업이익률 {om:.1f}%" if last["rev"] else "실적 확인 중"
    return dict(tone=tone, title=title, auto=True,
                eval="아직 회사별 해석을 쓰지 않았어요. DART 실적 숫자만 자동으로 정리했어요.",
                watch=[], news=[], next=NEXT, mix_title="", mix=[],
                points=["사업보고서 핵심 내용은 다음 업데이트 때 정리할게요. 위 원문 링크에서 바로 볼 수 있어요."])


from news_src import N as NEWS, SECTOR


def sector_for(group, code):
    out = []
    for d, t, u, src, by, default in SECTOR:
        rd = by.get(group) or default
        if not rd or any(u == x[2] for x in (NEWS.get(code) or {}).get("items", [])):
            continue
        out.append({"date": d, "title": t, "url": u, "src": src, "read": rd[0], "impact": rd[1]})
    return out


def main():
    cos = {c["code"]: c for c in json.load(open(os.path.join(ROOT, "docs/semi/data/companies.json")))["companies"]}
    out = {"updated": "2026-12-12",
           "period": "DART 확정 실적(2026년 3분기까지, 일부 회사는 2분기) + 2026-12-12까지 나온 3분기 잠정실적과 뉴스",
           "disclaimer": "공시 수치와 언론 보도를 바탕으로 정리한 참고용 해석이며 투자 권유가 아닙니다.",
           "companies": {}}
    for code, co in cos.items():
        if code in SEED_ANNUAL and not co.get("annual"):
            co = dict(co, annual=SEED_ANNUAL[code])
        short = len(clean(co.get("quarterly") or {})) < 4
        if short and not (code in NEW and co.get("annual")):  # 신규 상장사는 연간 실적만으로도 보여 준다
            continue
        r = R.get(code) or (dict(NEW[code]["review"], next=NEXT) if code in NEW else auto(co))
        nw = NEWS.get(code) or {}
        dp = os.path.join(ROOT, f"raw/semi/dart_docs/{code}.json")
        docs = json.load(open(dp)) if os.path.exists(dp) else {}
        reps = docs.get("reports") or []
        rep = next((x for x in reps if "반기" in x["report_nm"]), None) or (reps[0] if reps else {})
        out["companies"][code] = {
            "tone": nw.get("tone", r["tone"]), "title": nw.get("title", r["title"]),
            "trend": (annual_trend(co) if short else trend(co)) + r.get("extra", []),
            "eval": r["eval"], "watch": r["watch"],
            "news": [{"date": x[0], "title": x[1], "url": x[2], "src": x[3], "read": x[4], "impact": x[5]}
                     for x in sorted(nw.get("items", []), key=lambda x: x[0], reverse=True)]
                    or [{"date": d, "title": t, "url": u} for d, t, u in r.get("news", [])],
            "sector_news": sector_for(co.get("group"), code),
            "news_asof": nw.get("asof"), "take": nw.get("take"), "latest": nw.get("latest"),
            "next": r["next"],
            "biz": {"report": rep.get("report_nm", ""), "url": rep.get("url", ""),
                    "mix_title": r.get("mix_title", ""),
                    "mix": [{"label": l, "pct": p} for l, p in r.get("mix", [])],
                    "points": r["points"]},
        }
    with open(os.path.join(ROOT, "docs/semi/data/reviews.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("reviews.json", len(out["companies"]))


if __name__ == "__main__":
    main()
