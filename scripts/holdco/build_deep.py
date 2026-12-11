"""지주회사 원고(scripts/holdco/deep_*.py의 H) + 다른 대시보드에 이미 있는 지주회사의 원고 → deep.json·reviews.json·config/holdco/valuation.json

- 새로 맡은 회사: deep_*.py 원고.
- cross(다른 업종 대시보드에도 있는 회사): 그 대시보드의 deep.json·reviews.json·회사 가정을 그대로 가져와(분석 일관성)
  지주회사 공통 해설(NAV·할인)만 앞에 붙인다. 원래 대시보드 원고를 고치면 다음 실행 때 여기도 바뀐다.
- 업종 공통 뉴스(sector.NS)는 모든 회사 뉴스에 붙는다.
실행: python scripts/holdco/build_deep.py
"""
import copy, datetime, glob, importlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "deep"))
from build import FISHER  # noqa: E402
import hc  # noqa: E402
from sector import BASICS, GROUP_SECS, NS  # noqa: E402

dd = lambda ind: os.path.join(ROOT, "docs/data" if ind == "cosmetics" else f"docs/{ind}/data")
cd = lambda ind: os.path.join(ROOT, "config" if ind == "cosmetics" else f"config/{ind}")
J = lambda p, d=None: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def trend(co):
    Q = {k: v for k, v in (co.get("quarterly") or {}).items() if v.get("rev")}
    if len(Q) < 4:
        return ["DART 분기 실적 수집 전이에요. 수집되면 최근 4개 분기 매출·이익 흐름이 자동으로 채워져요."]
    ks = sorted(Q)[-4:]
    e = lambda v: f"{v/1e6:,.1f}조" if abs(v) >= 1e6 else f"{v/100:,.0f}억"
    ni = sum((Q[k].get("ni") or 0) for k in ks)
    return [f"{ks[-1]} 연결 매출 {e(Q[ks[-1]]['rev'])}원, 영업이익 {e(Q[ks[-1]].get('op') or 0)}원이에요.",
            f"최근 4개 분기 지배주주 순이익 합계는 {e(ni)}원이에요(지주회사는 자회사 이익의 지배 지분 몫이에요)."]


def main():
    for f in sorted(glob.glob(os.path.join(HERE, "deep_*.py"))):
        importlib.import_module(os.path.basename(f)[:-3])
    D, V = hc.D, hc.V
    cfg = J(os.path.join(ROOT, "config/holdco/companies.json"))
    cos = {c["code"]: c for c in J(os.path.join(ROOT, "docs/holdco/data/companies.json"))["companies"]}
    deep, rev = {}, {}
    src_deep, src_rev, src_val = {}, {}, {}
    for c in cfg:
        ind = c.get("cross")
        if not ind or c["code"] in D:
            continue
        if ind not in src_deep:
            src_deep[ind] = (J(os.path.join(dd(ind), "deep.json"), {}) or {}).get("companies", {})
            src_rev[ind] = (J(os.path.join(dd(ind), "reviews.json"), {}) or {}).get("companies", {})
            src_val[ind] = (J(os.path.join(cd(ind), "valuation.json"), {}) or {}).get("companies", {})
        x = copy.deepcopy(src_deep[ind].get(c["code"]))
        if x:
            ex = x.setdefault("explain", {"title": c["name"], "sections": []})
            ex["sections"] = [{"h": h, "p": p} for h, p in BASICS + GROUP_SECS.get(c["group"], [])] + ex.get("sections", [])
            x["cross_from"] = ind
            deep[c["code"]] = x
        r = copy.deepcopy(src_rev[ind].get(c["code"]))
        if r:
            rev[c["code"]] = r
        v = src_val[ind].get(c["code"])
        if v:
            V[c["code"]] = dict(v, nc_adj=False)
    sec_news = [dict(date=d, title=t, url=u, src=s, read=rd, impact=hc.IMP.get(i, "neu")) for d, t, u, s, rd, i in NS]
    for code, x in D.items():
        y = copy.deepcopy(x)
        y.pop("news_raw", None)
        r = y.pop("review")
        deep[code] = y
        rev[code] = {"tone": r["tone"], "title": r["title"], "trend": trend(cos.get(code, {})), "eval": r["eval"],
                     "watch": r["watch"], "news": list(y["news"]), "next": r["next"]}
    for code in deep:
        ts = {n["title"] for n in deep[code].get("news") or []}
        deep[code]["news"] = sorted((deep[code].get("news") or []) + [n for n in sec_news if n["title"] not in ts], key=lambda n: n["date"], reverse=True)[:10]
    head = J(os.path.join(HERE, "valuation_head.json"))
    snaps = J(os.path.join(HERE, "snapshot.json"), {}) or {}
    for c, s in snaps.items():
        if c in cos and not cos[c].get("bs"):
            V[c] = dict(V.get(c) or {}, snapshot={k: x for k, x in s.items() if k in ("equity", "net_cash", "dividend_yield") and x is not None})
    dft = head["default"]
    for c in cos:   # 정상 이익(E1)이 없는 가정은 최근 4개 분기 지배순이익으로 채우고, 적자면 연결 이익 적정가만 보류(NAV는 계산)
        v = V.get(c)
        if v is None or v.get("skip") or v.get("E1") is not None:
            continue
        Q = cos[c].get("quarterly") or {}
        ks = sorted(k for k in Q if Q[k].get("ni") is not None)[-4:]
        ni = sum(Q[k]["ni"] for k in ks) if len(ks) == 4 else None
        if ni and ni > 0:
            V[c] = dict(dft, **{k: x for k, x in v.items() if k in ("snapshot", "nav_disc", "nav_disc_note", "nav_note", "cyc_pos", "cycle_note")}, E1=round(ni / 100))
        else:
            V[c] = {"skip": "연결 이익 적자·자료 부족(연결 이익 기준 참고 적정가 보류, NAV 적정가는 계산)",
                    **{k: x for k, x in v.items() if k in ("snapshot", "nav_disc", "nav_disc_note", "nav_note", "cyc_pos")}}
    head["companies"] = {c: V[c] for c in cos if c in V}
    json.dump(head, open(os.path.join(ROOT, "config/holdco/valuation.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    today = datetime.date.today().isoformat()
    json.dump({"updated": today, "news_asof": today, "source": "DART 사업·분기보고서(타법인 출자현황·별도 재무), 그룹 IR·지배구조 보고서, 2026년 기사",
               "fisher_questions": FISHER,
               "fisher_note": "필립 피셔 15가지 질문 + 자본 배분(주주환원)을 16번째로 더했어요. 지주회사는 자회사 경쟁력과 지주의 자본 배분(소각·배당·계열사 지원)을 함께 봤어요.",
               "disclaimer": "공시와 언론 보도를 바탕으로 한 정성 평가이며 투자 권유가 아니에요.",
               "companies": {c: deep[c] for c in cos if c in deep}},
              open(os.path.join(ROOT, "docs/holdco/data/deep.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"updated": today, "news_asof": today, "period": "2026년 3분기 실적과 지배구조·주주환원 공시",
               "disclaimer": "공시와 언론 보도를 바탕으로 정리한 참고용 해석이며 투자 권유가 아닙니다.",
               "companies": {c: rev[c] for c in cos if c in rev}},
              open(os.path.join(ROOT, "docs/holdco/data/reviews.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("deep", len(deep), "reviews", len(rev), "missing", [cos[c]["name"] for c in cos if c not in deep])


if __name__ == "__main__":
    main()
