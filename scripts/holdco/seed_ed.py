"""지주회사 대시보드 첫 실적·시세 시드 (2026-12-10, 한 번만 실행; 인터넷 seed_ed.py와 같은 방식)

- 다른 업종 대시보드에도 있는 지주회사(cross)는 그 대시보드의 DART 실적을 그대로 가져온다(분석 일관성).
- 나머지는 '실적 랭킹'(earnings-dashboard, data/co/<코드>.json — DART 연결재무, 억원) → 백만원.
- 시세: 원래 대시보드 quotes.json, 없으면 실적 랭킹의 11/27 종가. 머지 후 update-quotes가 덮어써요.
국내 PC에서 scripts\\dart_all.bat(holdco 포함)을 돌리면 모두 DART 원자료로 바뀐다.
사용: python scripts/holdco/seed_ed.py <earnings-dashboard data/co 폴더>
"""
import json, os, sys, datetime
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
src = sys.argv[1]
cfg = json.load(open(os.path.join(ROOT, "config/holdco/companies.json"), encoding="utf-8"))
dd = lambda ind: os.path.join(ROOT, "docs/data" if ind == "cosmetics" else f"docs/{ind}/data")
srcrec, srcq = {}, {}
for ind in sorted({c["cross"] for c in cfg if c.get("cross")}):
    for c in json.load(open(os.path.join(dd(ind), "companies.json"), encoding="utf-8"))["companies"]:
        srcrec.setdefault(c["code"], c)
    qp = os.path.join(dd(ind), "quotes.json")
    if os.path.exists(qp):
        for k, v in (json.load(open(qp, encoding="utf-8")).get("quotes") or {}).items():
            srcq.setdefault(k, v)
m = lambda v: None if v is None else round(v * 100)  # 억원 → 백만원
out, quotes, snap = [], {}, {}
for c in cfg:
    rec = {k: c[k] for k in ("code", "name", "group", "market", "cross") if k in c}
    p = os.path.join(src, c["code"] + ".json")
    d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) and open(p, encoding="utf-8").read(1) == "{" else None
    b = srcrec.get(c["code"]) if c.get("cross") else None
    if b and b.get("annual"):
        rec.update({k: b[k] for k in ("annual", "quarterly", "bs", "shares", "source", "eq_hist", "q_fixes") if k in b})
    elif d and d.get("annual"):
        A = {str(a["year"]): {"rev": m(a["sales"]), "gp": m(a.get("gp")), "op": m(a["op"]), "ni": m(a["ni_ctrl"])}
             for a in d["annual"] if a.get("sales") is not None}
        Q = {q["q"]: {"rev": m(q["sales"]), "gp": m(q.get("gp")), "op": m(q["op"]), "ni": m(q["ni_ctrl"])}
             for q in d["quarters"] if q.get("sales") is not None}
        mt = d.get("metrics") or {}
        eq = next((a.get("equity_ctrl") for a in reversed(d["annual"]) if a.get("equity_ctrl")), None)
        nc = mt.get("net_cash")
        rec.update(annual=dict(sorted(A.items())), quarterly=dict(sorted(Q.items())),
                   eq_hist={str(a["year"]): m(a["equity_ctrl"]) for a in d["annual"] if a.get("equity_ctrl")},
                   bs={"period": mt.get("last_q") or "", "equity": m(eq), "cash": m(max(nc or 0, 0)), "st_fin": 0, "debt": m(max(-(nc or 0), 0))} if eq else {},
                   shares={"period": d.get("asof"), "common": round(d["mcap"] * 1e8 / d["px"])} if d.get("mcap") and d.get("px") else {},
                   source="earnings-dashboard")
    else:
        rec.update(annual={}, quarterly={}, source="pending")
        if d and d.get("mcap") and d.get("px"):   # 실적은 없어도 주식 수(시총÷주가)는 있어야 NAV 할인율을 계산
            rec["shares"] = {"period": d.get("asof"), "common": round(d["mcap"] * 1e8 / d["px"])}
    q = srcq.get(c["code"])
    if q and q.get("price"):
        quotes[c["code"]] = q
    elif d and d.get("px"):
        quotes[c["code"]] = {"nm": c["name"], "price": d["px"], "chg_pct": None, "time": d.get("asof")}
    if d and d.get("mcap") and (d.get("metrics") or {}).get("pbr"):
        mt = d["metrics"]
        snap[c["code"]] = {"equity": round(d["mcap"] * 100 / mt["pbr"]) if mt["pbr"] > 0 else None,
                           "net_cash": m(mt.get("net_cash")), "dividend_yield": mt.get("div_yield"), "ni_ttm": m(mt.get("ni_ttm"))}
    out.append(rec)
json.dump({"updated": datetime.date.today().isoformat(), "companies": out},
          open(os.path.join(ROOT, "docs/holdco/data/companies.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"source": "시드(원래 대시보드 시세·실적 랭킹 11/27 종가)", "fetched": datetime.date.today().isoformat(), "quotes": quotes},
          open(os.path.join(ROOT, "docs/holdco/data/quotes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(snap, open(os.path.join(ROOT, "scripts/holdco/snapshot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("seeded", sum(1 for r in out if r.get("annual")), "of", len(out), "quotes", len(quotes),
      "pending:", [r["name"] for r in out if not r.get("annual")])
