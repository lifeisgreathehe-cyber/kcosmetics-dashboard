"""금융 대시보드 첫 실적 시드 (2026-12-03, 한 번만 실행)

DART는 해외 IP를 막아 클라우드에서 못 받는다. 그래서 같은 사용자의 공개 저장소 '실적 랭킹'
(earnings-dashboard, data/co/<코드>.json — DART 연결재무 기준, 억원)에 있는 금융사의 연간·분기 실적과
연말 지배주주 자본을 우리 형식(백만원)으로 옮겨 둔다. 국내 PC에서 scripts\\dart_all.bat 을 돌리면 DART 원자료로 바뀐다.

은행·보험·증권은 '매출액' 줄이 없거나(영업수익·보험수익 구조) 의미가 달라서 rev가 비어 있을 수 있다.
그래서 매출이 없어도 순이익이 있는 분기는 남긴다(금융 적정가는 매출이 아니라 자본·ROE로 계산).

사용: python scripts/finance/seed_ed.py <earnings-dashboard co json 폴더>
"""
import json, os, sys, datetime
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
src = sys.argv[1]
cfg = json.load(open(os.path.join(ROOT, "config/finance/companies.json"), encoding="utf-8"))
m = lambda v: None if v is None else round(v * 100)  # 억원 → 백만원
out, snap = [], {}
for c in cfg:
    rec = {k: c[k] for k in ("code", "name", "group", "market")}
    p = os.path.join(src, c["code"] + ".json")
    d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) and open(p, encoding="utf-8").read(1) == "{" else None
    if d and d.get("annual"):
        A = {str(a["year"]): {"rev": m(a.get("sales")), "gp": m(a.get("gp")), "op": m(a.get("op")), "ni": m(a.get("ni_ctrl"))}
             for a in d["annual"] if a.get("ni_ctrl") is not None}
        Q = {q["q"]: {"rev": m(q.get("sales")), "gp": m(q.get("gp")), "op": m(q.get("op")), "ni": m(q.get("ni_ctrl"))}
             for q in d["quarters"] if q.get("ni_ctrl") is not None}
        eqh = {str(a["year"]): m(a["equity_ctrl"]) for a in d["annual"] if a.get("equity_ctrl")}
        mt = d.get("metrics") or {}
        eq = eqh[max(eqh)] if eqh else None
        rec.update(annual=dict(sorted(A.items())), quarterly=dict(sorted(Q.items())), eq_hist=eqh,
                   bs={"period": f"{max(eqh)}Q4", "equity": eq} if eq else {},
                   shares={"period": d.get("asof"), "common": round(d["mcap"] * 1e8 / d["px"])} if d.get("mcap") and d.get("px") else {},
                   source="earnings-dashboard")
    else:
        rec.update(annual={}, quarterly={}, source="pending")
        if d and d.get("mcap") and d.get("px"):
            rec["shares"] = {"period": d.get("asof"), "common": round(d["mcap"] * 1e8 / d["px"])}
    if d and d.get("px"):
        mt = d.get("metrics") or {}
        pbr = mt.get("pbr")
        e = rec.get("bs", {}).get("equity") or (round(d["mcap"] * 100 / pbr) if pbr and d.get("mcap") else None)
        snap[c["code"]] = {"price": d["px"], "price_date": d.get("asof"), "shares": rec.get("shares", {}).get("common"),
                           "equity": e, "net_cash": None, "dividend_yield": mt.get("div_yield")}
    out.append(rec)
json.dump({"updated": datetime.date.today().isoformat(), "companies": out},
          open(os.path.join(ROOT, "docs/finance/data/companies.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(snap, open(os.path.join(ROOT, "scripts/finance/snapshot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("seeded", sum(1 for r in out if r.get("annual")), "of", len(out), "snapshot", len(snap))
