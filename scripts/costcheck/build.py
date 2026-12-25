"""원가·스프레드 지표가 실제 분기 이익률을 설명하는지 검증한다.

입력: docs/shared/cost_drivers.json(회사별 후보 지표), docs/<업종>/data/companies.json(분기 실적),
      화학은 docs/chem/data/valuechain.json의 스프레드(관세청 단가)와 docs/shared/commodities.json(국제가격).
출력: docs/shared/cost_check.json  — 회사·지표별 상관(수준·전년비)과 시차, 판정(확인/약함/반대), 가장 잘 맞는 지표.

판정 기준(전년 같은 분기 대비 변화끼리 비교 → 추세·계절성 제거):
  r_yoy = corr(이익률 전년비 변화(%p), 지표 전년비 변화율(%) 또는 스프레드 변화(달러)) , 지표를 0~3분기 앞당겨 가장 강한 시차
  원가 지표(sign -1): r_yoy ≤ -0.3 → 확인, ≥ +0.3 → 반대(원가가 오를 때 오히려 이익률이 좋아짐 = 판가 전가·재고 이익), 그 사이 약함
  스프레드·판가(sign +1): 부호 반대로 동일. sign 0: |r| ≥ 0.3이면 방향만 기록.
사용: python scripts/costcheck/build.py
"""
import json, math, pathlib, statistics, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import factors as FA  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
INDS = ["auto", "chem", "energy", "steel", "battery", "food", "logistics", "travel", "semi", "construction"]
NQ = 40  # 최근 10년


def J(p):
    p = DOCS / p
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def qof(ym):
    y, m = ym.split("-")[:2]
    return f"{y}Q{(int(m) - 1) // 3 + 1}"


def quarterly(months, vals):
    acc = {}
    for ym, v in zip(months, vals):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        acc.setdefault(qof(ym), []).append(v)
    return {q: sum(a) / len(a) for q, a in acc.items() if len(a) >= 2}


def shift(q, k):
    y, n = int(q[:4]), int(q[5:]) - k
    while n < 1:
        n += 4; y -= 1
    return f"{y}Q{n}"


def corr(a, b):
    n = len(a)
    if n < 8:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sa = sum((x - ma) ** 2 for x in a); sb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(sa * sb) if sa and sb else None


def margins(co):
    Q = co.get("quarterly") or {}
    gp = {q: r["gp"] / r["rev"] * 100 for q, r in Q.items() if r and r.get("rev") and r.get("gp") is not None and r["rev"] > 0}
    op = {q: r["op"] / r["rev"] * 100 for q, r in Q.items() if r and r.get("rev") and r.get("op") is not None and r["rev"] > 0}
    return gp, op


def winsor(d):
    """이익률 이상치(일회성 손익·매출 급감 분기)를 중앙값±4×MAD로 자른다."""
    if len(d) < 6:
        return d
    v = sorted(d.values()); md = statistics.median(v); mad = statistics.median([abs(x - md) for x in v]) or 1
    lo, hi = md - 4 * mad * 1.4826, md + 4 * mad * 1.4826
    return {q: min(max(x, lo), hi) for q, x in d.items()}


def test(margin, ind, is_spread):
    """margin: {q: %}, ind: {q: value}. 수준·전년비 상관을 시차 0~3분기로."""
    qs = sorted(margin)[-NQ:]
    out = []
    for L in range(4):
        a, b, c, d = [], [], [], []
        for q in qs:
            x = ind.get(shift(q, L))
            if x is not None:
                a.append(x); b.append(margin[q])
            q0, x0 = shift(q, 4), ind.get(shift(q, L + 4))
            if x is not None and x0 is not None and q0 in margin:
                if is_spread:
                    c.append(x - x0)
                elif x0 > 0:
                    c.append((x / x0 - 1) * 100)
                else:
                    continue
                d.append(margin[q] - margin[q0])
        agree = [1 if x * y > 0 else 0 for x, y in zip(c, d) if x and y]
        out.append({"L": L, "r_lvl": corr(a, b), "n_lvl": len(a), "r_yoy": corr(c, d), "n_yoy": len(c),
                    "hit": (sum(agree) / len(agree)) if len(agree) >= 8 else None,
                    "halves": [corr(c[:len(c) // 2], d[:len(d) // 2]) if len(c) >= 16 else None,
                               corr(c[len(c) // 2:], d[len(d) // 2:]) if len(c) >= 16 else None],
                    "slope": (lambda r: r and (statistics.pstdev(d) / statistics.pstdev(c) * r if len(c) > 2 and statistics.pstdev(c) else None))(corr(c, d))})
    return out


def judge(stats, sign):
    ok = [s for s in stats if s["r_yoy"] is not None]
    if not ok:
        return None
    if sign == 0:
        best = max(ok, key=lambda s: abs(s["r_yoy"]))
        v = "방향만" if abs(best["r_yoy"]) >= 0.3 else "약함"
        return dict(best, verdict=v)
    exp = max(ok, key=lambda s: sign * s["r_yoy"])       # 기대 방향으로 가장 강한 시차
    opp = min(ok, key=lambda s: sign * s["r_yoy"])       # 반대 방향으로 가장 강한 시차
    if sign * exp["r_yoy"] >= 0.3:
        return dict(exp, verdict="확인" if sign * exp["r_yoy"] < 0.5 else "강하게 확인")
    if sign * opp["r_yoy"] <= -0.3:
        return dict(opp, verdict="반대")
    return dict(exp, verdict="약함")


def r2(x):
    return None if x is None else round(x, 2)


def spread_series(vc, cu, sp, extra_prices, product=False):
    """index.html spreadSeries()와 같은 계산(관세청 단가×1000, 앞뒤 6개월 중앙값 0.5~2배 밖은 제외). 국제가격(extra)은 그대로."""
    months = cu["months"]

    def price(item, side):
        if item in extra_prices:
            ep = extra_prices[item]
            return [ep.get(m) for m in months]
        x = (cu.get("extra") or {}).get(item)
        if not x:
            return None
        a = x.get(side + "_price")
        if not a:
            return None
        out = []
        for i, v in enumerate(a):
            if v is None:
                out.append(None); continue
            w = sorted(t for t in a[max(0, i - 6): i + 7] if t is not None)
            md = w[len(w) // 2]
            out.append(v * 1000 if md and 0.5 < v / md < 2 else None)
        return out

    if product == "item":  # 단일 품목 가격(요인 분석의 추가 요인)
        p = price(sp["item"], sp["side"])
        return quarterly(months, p) if p else None
    parts = [(f, 1) for f in sp["formula"]] + [(f, -1) for f in sp["minus"]]
    if product:  # 제품 쪽만(가격 변화율 = 재고 효과 요인)
        parts = [(f, 1) for f in sp["formula"]]
    P = [price(f["item"], f["side"]) for f, _ in parts]
    if any(p is None for p in P):
        return None
    vals = []
    for j in range(len(months)):
        t = 0
        for (f, s), p in zip(parts, P):
            if p[j] is None:
                t = None; break
            t += s * f["w"] * p[j]
        vals.append(t)
    return quarterly(months, vals)


def load(files, path):
    if path not in files:
        files[path] = J(path)
    return files[path]


def dq(drivers, files, k):
    d = drivers.get(k)
    f = d and load(files, d["path"])
    if not f or d["series"] not in f.get("series", {}):
        return None
    return quarterly(f["months"], f["series"][d["series"]])


# 사업 설명에 나오는 원가 요인 → 지표 (설명이 데이터와 맞는지 확인하려고 설명에 나온 지표도 후보에 넣는다)
KW = [("대두유", "soyoil"), ("팜유", "palmoil"), ("어육", "surimi"), ("연육", "surimi"), ("어분", "fishmeal"), ("원당", "sugar"), ("설탕", "sugar"),
      ("옥수수", "corn"), ("소맥", "wheat"), ("밀가루", "wheat"), ("대두", "soy"), ("원두", "coffee"), ("커피", "coffee"), ("원유 가격(낙농", "milk"),
      ("돼지", "pork"), ("닭", "chicken"), ("쇠고기", "beef"), ("고철", "scrap"), ("철광석", "ore"), ("원료탄", "coal"), ("유연탄", "coal"),
      ("알루미늄", "al"), ("천연고무", "nr"), ("합성고무", "sr"), ("구리", "cu_metal"), ("전기동", "cu_metal"), ("니켈", "ni"), ("리튬", "li2co3"),
      ("아연", "zn_metal"), ("운임", "ocean"), ("유가", "brent"), ("환율", "fx"), ("원화 강세", "fx"), ("원화 약세", "fx"), ("프로판", "c3_mb")]


def claimed(co, dp, drivers):
    if not dp:
        return []
    ex = dp.get("explain") or {}
    txt = " ".join([s.get("p", "") for s in ex.get("sections", [])] + list((dp.get("diagnosis") or {}).get("cycle") or [])
                   + [dp.get("sourcing") or ""])
    out = []
    for w, k in KW:
        if w in txt and k in drivers and k not in out:
            out.append(k)
    return out


def main():
    cfg = J("shared/cost_drivers.json")
    drivers = cfg["drivers"]
    files = {}
    res = {"updated": None, "method": __doc__.strip().split("\n\n")[1], "industries": {}}
    import datetime as dt
    res["updated"] = dt.date.today().isoformat()
    for ind in INDS:
        icfg = cfg["industries"].get(ind)
        cos = J(f"{ind}/data/companies.json")
        if not cos:
            continue
        L = cos.get("companies", cos)
        out = {}
        dj = J(f"{ind}/data/deep.json") or {}
        deep = dj.get("companies", dj)
        # 화학: 스프레드 후보
        spreads = {}
        if ind == "chem":
            vc, cu = J("chem/data/valuechain.json"), J("chem/data/customs_exports.json")
            com = J("shared/commodities.json") or {}
            extra = {}
            for item, arr in (com.get("series") or {}).items():
                extra[item] = dict(zip(com["months"], arr))
            for sp in vc["spreads"]:
                q = spread_series(vc, cu, sp, extra)
                if q:
                    spreads[sp["id"]] = (sp, q)
            mk = J("travel/data/market.json") or {}
            fxq = quarterly(mk["months"], mk["series"]["원/달러"]) if mk.get("series", {}).get("원/달러") else {}
            fac = res.setdefault("factors", {}).setdefault(ind, {})
            for co in L:
                _, opm = margins(co)
                if len(opm) < 16:
                    continue
                for sid, (sp, q) in spreads.items():
                    if co["code"] not in (sp.get("companies") or []):
                        continue
                    P = spread_series(vc, cu, sp, extra, product=True) or {}
                    ex = {}
                    for lab, item, side in sp.get("factors") or []:
                        xq = spread_series(vc, cu, {"item": item, "side": side}, extra, product="item")
                        if xq:
                            ex[lab] = xq
                    a = FA.analyze(opm, q, P, fxq, ex)
                    if a:
                        fac.setdefault(co["code"], {})[sid] = a
        for co in L:
            code = co["code"]
            keys = []
            if icfg:
                keys = (icfg.get("codes") or {}).get(code)
                if keys is None:
                    keys = (icfg.get("groups") or {}).get(co.get("group"), [])
            cands = []
            keys = list(keys) + [k for k in claimed(co, deep.get(code), drivers) if k not in keys]
            for k in keys:
                d = drivers.get(k)
                if not d:
                    continue
                if d.get("ratio"):
                    qa, qb = dq(drivers, files, d["ratio"][0]), dq(drivers, files, d["ratio"][1])
                    if qa and qb:
                        cands.append((k, d["label"], d["sign"], {q: qa[q] / qb[q] * 100 for q in qa if qb.get(q)}, False, d.get("why", "")))
                    continue
                f = load(files, d["path"])
                if not f or d["series"] not in f.get("series", {}):
                    continue
                cands.append((k, d["label"], d["sign"], quarterly(f["months"], f["series"][d["series"]]), False, d.get("why", "")))
            for sid, (sp, q) in spreads.items():
                if code in (sp.get("companies") or []) or code in (sp.get("check") or []):
                    cands.append(("sp:" + sid, sp["name"], 1, q, True, sp.get("note", "")))
            if not cands:
                continue
            gp, op = margins(co)
            rows = []
            for mk, mg in (("gp", gp), ("op", op)):
                if len(mg) < 12:
                    continue
                mg = winsor(mg)
                for k, lab, sign, q, isp, why in cands:
                    st = test(mg, q, isp)
                    j = judge(st, sign)
                    if not j:
                        continue
                    l0 = st[0]["r_yoy"]
                    hit = j.get("hit")
                    if hit is not None and j["r_yoy"] is not None and j["r_yoy"] < 0:
                        hit = 1 - hit  # 음의 관계면 '반대 방향으로 움직인 비율'이 적중률
                    h1, h2 = j.get("halves") or [None, None]
                    stable = (h1 is not None and h2 is not None and h1 * j["r_yoy"] > 0 and h2 * j["r_yoy"] > 0
                              and min(abs(h1), abs(h2)) >= 0.25)
                    lead = (j["L"] >= 1 and j["verdict"] in ("확인", "강하게 확인", "방향만") and stable
                            and abs(j["r_yoy"]) >= (0.45 if sign else 0.5) and (hit or 0) >= 0.6 and j["n_yoy"] >= 16
                            and (l0 is None or abs(j["r_yoy"]) >= abs(l0) + 0.03))
                    rows.append({"key": k, "label": lab, "sign": sign, "margin": mk, "verdict": j["verdict"], "lag": j["L"],
                                 "hit": r2(hit), "lead": lead, "stable": stable, "halves": [r2(h1), r2(h2)], "why": why,
                                 "r_yoy": r2(j["r_yoy"]), "n": j["n_yoy"], "r_lvl": r2(j["r_lvl"]),
                                 "slope": r2(j["slope"]),
                                 "lags": [{"L": s["L"], "r_yoy": r2(s["r_yoy"]), "r_lvl": r2(s["r_lvl"])} for s in st]})
            if rows:
                # 영업이익률 기준(채진 11/30: 매출총이익률이 아니라 영업이익률과 비교). 영업이익이 없을 때만 매출총이익률.
                mk = "op" if any(r["margin"] == "op" for r in rows) else "gp"
                main_rows = [r for r in rows if r["margin"] == mk and r["r_yoy"] is not None]
                main_rows.sort(key=lambda r: -abs(r["r_yoy"]))
                best = next((r for r in main_rows if r["verdict"] != "반대"), None)
                out[code] = {"name": co["name"], "group": co.get("group"), "margin": mk,
                             "best": best and best["key"], "leads": [r["key"] for r in main_rows if r["lead"]],
                             "claimed": claimed(co, deep.get(code), drivers), "rows": rows}
        res["industries"][ind] = out
    (DOCS / "shared/cost_check.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return res


if __name__ == "__main__":
    r = main()
    for ind, d in r["industries"].items():
        print("==", ind, len(d))
