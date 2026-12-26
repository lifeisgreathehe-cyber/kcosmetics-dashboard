#!/usr/bin/env python3
"""ETF 대시보드 분석 (네트워크 없음). fetch.py 결과 + 산업 대시보드 데이터 → docs/etf/data/etfs.json, why.json

- etfs.json : 국내 ETF 전체 표(분류·기간 수익률·순자산·보수·자금 유입 등) + 미국 ETF 표
- why.json  : 상세 대상 ETF별 '왜 오르나/내리나' 분석
    1) 구성종목 기여도: 국내 구성종목의 비중 × 6개월 수익률 → 상위 기여 종목
    2) 환율 효과: 환헤지 안 한 해외 ETF는 같은 기간 환율 변화만큼 원화 수익률이 달라짐
    3) 관련 지표 변화: 원자재·해외 지수·금리 (config/etf/config.json rules)
    4) 연결 산업 대시보드의 산업동향(선행·동행 지표 좋아짐/나빠짐 판정, trends.json)
    5) 구성종목 최근 뉴스(산업 대시보드 news.json) + ETF 자체 뉴스
    6) 자금 유입(최근 1·3·6개월 순유입)
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CFG = json.loads((ROOT / "config" / "etf" / "config.json").read_text("utf-8"))
RAW = ROOT / "raw" / "etf"
OUT = ROOT / "docs" / "etf" / "data"
DET = OUT / "d"
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()

IND_TITLE = {"cosmetics": "화장품", "semi": "반도체", "chem": "화학·정유", "battery": "2차전지", "food": "음식료",
             "apparel": "의류", "logistics": "물류·운송", "auto": "자동차", "steel": "철강", "travel": "여행",
             "bio": "바이오·제약", "construction": "건설·건자재", "ship": "조선", "energy": "에너지·전력",
             "internet": "인터넷·게임·엔터", "finance": "금융"}
# 업종 등록부(config/industries.json)에 새 대시보드가 생기면 자동으로 연결
try:
    for _e in json.loads((ROOT / "config" / "industries.json").read_text("utf-8")).get("industries", []):
        if _e.get("key") and not _e["key"].startswith("_"):
            IND_TITLE.setdefault(_e["key"], _e.get("name", _e["key"]))
except Exception:  # noqa: BLE001
    pass
SECTOR_KO = {"IT": "IT", "FINANCIALS": "금융", "HEALTHCARE": "헬스케어", "CONSUMER_DISCRETIONARY": "경기소비재",
             "COMMUNICATION": "커뮤니케이션", "INDUSTRIALS": "산업재", "CONSUMER_STAPLES": "필수소비재", "ENERGY": "에너지",
             "UTILITIES": "유틸리티", "REAL_ESTATE": "부동산", "MATERIALS": "소재", "UNCLASSIFIED": "기타"}
ASSET_KO = {"EQUITY": "주식", "BOND": "채권", "CASH": "현금", "DERIVATIVES": "파생", "OTHERS": "기타", "COMMODITY": "원자재"}
COUNTRY_KO = {"KR": "한국", "US": "미국", "JP": "일본", "CN": "중국", "HK": "홍콩", "TW": "대만", "IN": "인도", "VN": "베트남",
              "DE": "독일", "FR": "프랑스", "GB": "영국", "NL": "네덜란드", "CH": "스위스", "MISC": "기타"}
PERIODS = {"D1": "d1", "W1": "w1", "M1": "m1", "M3": "m3", "M6": "m6", "YTD": "ytd", "Y1": "y1", "Y3": "y3", "Y5": "y5"}


def load(p, default):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return default


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), "utf-8")


def data_dir(ind):
    return ROOT / "docs" / "data" if ind == "cosmetics" else ROOT / "docs" / ind / "data"


def eok(s):
    """'1조 7,050억' / '-449억' → 억 단위 숫자."""
    if s is None:
        return None
    t = str(s).replace(",", "").replace(" ", "")
    neg = t.startswith("-")
    t = t.lstrip("+-")
    v = 0.0
    m = re.search(r"([\d.]+)조", t)
    if m:
        v += float(m.group(1)) * 10000
    m = re.search(r"([\d.]+)억", t)
    if m:
        v += float(m.group(1))
    if not re.search(r"[조억]", t):
        try:
            v = float(t) / 1e8
        except ValueError:
            return None
    return round(-v if neg else v)


def classify(name, tab, base):
    t = f"{name} {base or ''}"
    lev = bool(re.search(r"레버리지|인버스|2X|곱버스|\(합성 H\)?.*인버스", name))
    if re.search(r"달러선물|미국달러|엔선물|엔화|위안|유로선물|\b달러\b", name) and not re.search(r"채|국채|회사채", name):
        cat = "통화"
    elif lev or str(tab) == "3":
        cat = "레버리지·인버스"
    else:
        cat = CFG["tabs"].get(str(tab), "기타")
        if str(tab) == "4":
            cat = "해외 주식"
        if str(tab) in ("1", "2") and re.search(r"미국|중국|일본|인도|베트남|유럽|글로벌|차이나|대만|선진국|신흥국", t):
            cat = "해외 주식"
    return cat, lev


def rules_for(name, base):
    t = f" {name} {base or ''} "
    ind, inds = [], []
    for r in CFG["rules"]:
        if any(k in t for k in r["kw"]) and not any(n in t for n in r.get("not", [])):
            for s in r.get("ind", []):
                if s not in ind:
                    ind.append(s)
            if r.get("industry") and r["industry"] not in inds:
                inds.append(r["industry"])
    return ind, inds


def ind_change(ser, days):
    t, c = ser["t"], ser["c"]
    if not t:
        return None
    last = dt.date(int(t[-1][:4]), int(t[-1][4:6]), int(t[-1][6:]))
    tgt = (last - dt.timedelta(days=days)).strftime("%Y%m%d")
    base = None
    for d, v in zip(t, c):
        if d <= tgt:
            base = v
        else:
            break
    if not base:
        return None
    return round((c[-1] / base - 1) * 100, 2)


def company_maps():
    """산업 대시보드 회사 → 업종, 뉴스."""
    code2ind, news = {}, {}
    for ind in IND_TITLE:
        d = data_dir(ind)
        comp = load(d / "companies.json", {}).get("companies", [])
        for c in comp:
            code2ind.setdefault(c["code"], ind)
        nj = load(d / "news.json", {}).get("companies", {})
        for code, items in nj.items():
            if items and code not in news:
                news[code] = items
    return code2ind, news


def trends_brief(ind):
    tj = load(data_dir(ind) / "trends.json", None)
    if not tj:
        return None
    sm = tj.get("summary") or {}
    ser = []
    for s in tj.get("series", [])[:40]:
        now = s.get("now") or {}
        rel = s.get("rel") or {}
        if not now:
            continue
        ser.append({"id": s.get("id"), "name": s.get("name"), "state": now.get("state"), "m": now.get("m"),
                    "tf": now.get("tf"), "tf_label": s.get("tf_label"), "rel": rel.get("label"), "cls": rel.get("cls"),
                    "sig": rel.get("sig")})
    return {"ind": ind, "title": IND_TITLE.get(ind, ind), "verdict": sm.get("verdict"), "tone": sm.get("tone"),
            "lead": sm.get("lead"), "coin": sm.get("coin"), "series": ser[:12],
            "link": ("../" if ind == "cosmetics" else f"../{ind}/") + "#trends"}


def fmt(v, d=1):
    return "—" if v is None else f"{v:+.{d}f}%"


def main():
    lst = load(RAW / "list.json", {}).get("rows") or []
    ana = load(RAW / "analysis.json", {}).get("items") or {}
    stocks = load(RAW / "stocks.json", {"names": {}, "q": {}})
    names, sq = stocks.get("names", {}), stocks.get("q", {})
    etfnews = load(RAW / "news.json", {}).get("items") or {}
    indic = load(OUT / "indicators.json", {}).get("series") or {}
    code2ind, cnews = company_maps()
    tcache = {}

    ichg = {s: {"name": v["name"], "w1": ind_change(v, 7), "m1": ind_change(v, 30), "m3": ind_change(v, 91),
                "m6": ind_change(v, 182), "y1": ind_change(v, 365), "last": v["c"][-1] if v["c"] else None,
                "date": v["t"][-1] if v["t"] else None} for s, v in indic.items()}

    rows, why = [], {}
    for r in lst:
        code = r["code"]
        a = ana.get(code, {})
        base = a.get("base")
        cat, lev = classify(r["name"], r.get("tab"), base)
        ret = dict(a.get("ret") or {})
        if "m3" not in ret and r.get("r3m") is not None:
            ret["m3"] = round(r["r3m"], 2)
        flow = a.get("flow") or {}
        ind, inds = rules_for(r["name"], base)
        hedge = "(H)" in r["name"]
        det = (DET / f"{code}.json").exists()
        row = {"code": code, "name": r["name"], "cat": cat, "lev": lev, "issuer": (a.get("issuer") or "").replace("(ETF)", ""),
               "base": base, "fee": a.get("fee"), "listed": a.get("listed"), "mcap": r.get("mcap"),
               "price": r.get("price"), "chg": r.get("chg"), "nav": r.get("nav"), "amt": r.get("amt"), "ret": ret,
               "flow": {k: flow.get(k) for k in ("m1", "m3", "m6", "y1")},
               "div": a.get("div"), "hedge": hedge, "detail": det,
               "ind": ind, "inds": inds}

        if det:
            d = load(DET / f"{code}.json", {})
            cu = d.get("cu") or []
            # 국내 구성종목 비중: 공시 비중 → 없으면 주식수×현재가
            dom = []
            for nm, cnt, w in cu:
                c = names.get(nm)
                if not c:
                    continue
                q = sq.get(c) or {}
                val = (cnt or 0) * (q.get("p") or 0)
                dom.append({"name": nm, "code": c, "w": w, "val": val, "q": q})
            tot = sum(x["val"] for x in dom)
            # 비중이 공시되지 않으면 주식 수×현재가로 나누되, 국내 주식이 차지하는 몫(국가 비중의 한국)만큼으로 줄인다
            kr = next((w for k, w in a.get("country") or [] if k == "KR"), None)
            if kr is None:
                kr = 100.0 if cat in ("국내 시장지수", "국내 업종·테마") else 0.0
            for x in dom:
                if x["w"] is None and tot:
                    x["w"] = round(x["val"] / tot * kr, 2)
            dom = [x for x in dom if x["w"]]
            dom.sort(key=lambda x: -(x["w"] or 0))
            # 업종 자동 연결(구성종목 비중 20% 이상인 산업 대시보드)
            iw = {}
            for x in dom:
                i = code2ind.get(x["code"])
                if i:
                    iw[i] = iw.get(i, 0) + (x["w"] or 0)
            for i, w in sorted(iw.items(), key=lambda z: -z[1]):
                if w >= 20 and i not in inds:
                    inds.append(i)
            row["inds"] = inds
            contrib = []
            for x in dom[:15]:
                r6 = x["q"].get("m6")
                contrib.append({"name": x["name"], "code": x["code"], "ind": code2ind.get(x["code"]), "w": x["w"],
                                "m1": x["q"].get("m1"), "m3": x["q"].get("m3"), "m6": r6,
                                "c6": round((x["w"] or 0) * r6 / 100, 2) if r6 is not None and x["w"] else None})
            contrib_sorted = sorted([c for c in contrib if c["c6"] is not None], key=lambda c: -abs(c["c6"]))
            # 환율 효과
            fx = None
            if cat in ("해외 주식", "원자재", "채권", "통화") or any(s.endswith("KRW=X") or s == "KRW=X" for s in ind):
                fxs = next((s for s in ind if s.endswith("KRW=X")), "KRW=X" if cat in ("해외 주식", "원자재") else None)
                if fxs and fxs in ichg and not hedge:
                    fx = {"sym": fxs, "name": ichg[fxs]["name"], "m6": ichg[fxs]["m6"], "m1": ichg[fxs]["m1"]}
                    if ret.get("m6") is not None and fx["m6"] is not None:
                        fx["local_m6"] = round(((1 + ret["m6"] / 100) / (1 + fx["m6"] / 100) - 1) * 100, 2)
                elif hedge:
                    fx = {"hedged": True}
            indl = [{"sym": s, **{k: ichg[s][k] for k in ("name", "m1", "m3", "m6", "y1")}} for s in ind if s in ichg]
            trend = []
            for i in inds[:3]:
                if i not in tcache:
                    tcache[i] = trends_brief(i)
                if tcache[i]:
                    trend.append(tcache[i])
            # 뉴스: 구성종목(상위 10) 최근 14일 + ETF 자체
            cutoff = (TODAY - dt.timedelta(days=14)).isoformat()
            nl = []
            for x in dom[:10]:
                for it in (cnews.get(x["code"]) or [])[:4]:
                    if it.get("date", "") >= cutoff:
                        nl.append({**{k: it.get(k) for k in ("date", "title", "url", "office")}, "co": x["name"],
                                   "summary": (it.get("summary") or "")[:90]})
            for it in etfnews.get(code) or []:
                if it.get("date", "") >= cutoff:
                    nl.append({**{k: it.get(k) for k in ("date", "title", "url", "office")}, "co": "ETF",
                               "summary": (it.get("summary") or "")[:90]})
            seen, news = set(), []
            for it in sorted(nl, key=lambda z: z.get("date", ""), reverse=True):
                if it["title"] in seen:
                    continue
                seen.add(it["title"])
                news.append(it)
            news = news[:8]
            # 문장 요약
            m6 = ret.get("m6")
            dirw = "올랐" if (m6 or 0) >= 0 else "내렸"
            text = []
            if m6 is not None:
                text.append(f"최근 6개월 {fmt(m6)} {dirw}어요" + (f" (1개월 {fmt(ret.get('m1'))}, 3개월 {fmt(ret.get('m3'))})." if ret.get("m1") is not None else "."))
            if contrib_sorted and sum(x["w"] or 0 for x in dom) >= 30:
                tops = contrib_sorted[:3]
                s = ", ".join(f"{c['name']}(6개월 {fmt(c['m6'],0)}, 비중 {c['w']:.0f}% → 기여 {c['c6']:+.1f}%p)" for c in tops)
                share = sum(c["c6"] for c in tops)
                text.append(f"가장 크게 움직인 구성종목은 {s}" + (f"로, {len(tops)}종목이 합쳐 약 {share:+.1f}%p를 설명해요." if len(tops) > 1 else "이에요."))
            if fx and fx.get("hedged"):
                text.append("환헤지(H) 상품이라 환율 변화는 수익률에 거의 영향을 주지 않아요.")
            elif fx and fx.get("m6") is not None:
                fm = fx["m6"]
                s = (f"같은 기간 {fx['name']}이 {fmt(fm)} 움직였어요(" + ("외화 강세·원화 약세 → 원화 환산 수익률에 플러스" if fm > 0 else "원화 강세·외화 약세 → 원화 환산 수익률에 마이너스") + ")")
                if fx.get("local_m6") is not None:
                    s += f". 환헤지를 하지 않은 상품이라, 환율 효과를 빼면 기초자산 자체는 약 {fmt(fx['local_m6'])}예요"
                text.append(s + ".")
            ind_s = [f"{x['name']} {fmt(x['m6'])}" for x in indl if x.get("m6") is not None and not x["sym"].endswith("KRW=X")]
            if ind_s:
                text.append("관련 지표의 6개월 변화: " + ", ".join(ind_s[:4]) + ".")
            for tb in trend[:2]:
                coin, lead = tb.get("coin") or {}, tb.get("lead") or {}
                up = (lead.get("up") or []) + (coin.get("up") or [])
                dn = (lead.get("down") or []) + (coin.get("down") or [])
                s = f"{tb['title']} 산업동향: 좋아지는 지표 {len(up)}개, 나빠지는 지표 {len(dn)}개"
                if lead.get("up"):
                    s += f" (주가에 앞서는 지표 중 좋아짐: {', '.join(lead['up'][:3])})"
                elif up:
                    s += f" (좋아짐: {', '.join(up[:3])})"
                text.append(s + ".")
            f6 = row["flow"].get("m6")
            if f6:
                text.append(f"최근 6개월 투자자 순유입 {f6:+,}억 원" + (" — 돈이 몰리며 가격을 받치고 있어요." if f6 > 0 else " — 자금이 빠져나가고 있어요."))
            portf = {"asset": [[ASSET_KO.get(k, k), w] for k, w in a.get("asset") or []],
                     "country": [[COUNTRY_KO.get(k, k), w] for k, w in a.get("country") or []],
                     "sector": [[SECTOR_KO.get(k, k), w] for k, w in a.get("sector") or []]}
            proxy = None
            for pxy in CFG.get("us_proxy", []):
                if any(k in f"{base or ''} {r['name']}" for k in pxy["kw"]):
                    proxy = pxy["sym"]
                    break
            why[code] = {"text": text, "contrib": contrib, "fx": fx, "ind": indl, "trend": [t["ind"] for t in trend],
                         "news": news, "portf": portf, "summary": a.get("sum"), "proxy": proxy,
                         "track_err": a.get("te"), "dev": a.get("dev"),
                         "dom_cov": round(sum(x["w"] or 0 for x in dom), 1) if dom else None}
            row["why"] = text[1] if len(text) > 1 else None
        rows.append(row)

    # 미국 ETF
    us = load(OUT / "us.json", {}).get("rows") or []
    for u in us:
        cfgu = next((x for x in CFG["us"] if x["sym"] == u["sym"]), {})
        u["ind"] = cfgu.get("ind", [])
        u["inds"] = [cfgu["industry"]] if cfgu.get("industry") else []
        indl = [{"sym": s, **{k: ichg[s][k] for k in ("name", "m1", "m3", "m6", "y1")}} for s in u["ind"] if s in ichg]
        trend = []
        for i in u["inds"]:
            if i not in tcache:
                tcache[i] = trends_brief(i)
            if tcache[i]:
                trend.append(tcache[i])
        text = []
        m6 = (u.get("ret") or {}).get("m6")
        if m6 is not None:
            text.append(f"최근 6개월 {fmt(m6)} (달러 기준). 원화로 투자하면 원/달러 환율 변화({fmt((ichg.get('KRW=X') or {}).get('m6'))})가 더해져요.")
        ind_s = [f"{x['name']} {fmt(x['m6'])}" for x in indl if x.get("m6") is not None]
        if ind_s:
            text.append("관련 지표의 6개월 변화: " + ", ".join(ind_s) + ".")
        for tb in trend:
            coin, lead = tb.get("coin") or {}, tb.get("lead") or {}
            up = (lead.get("up") or []) + (coin.get("up") or [])
            dn = (lead.get("down") or []) + (coin.get("down") or [])
            text.append(f"{tb['title']} 산업동향(한국): 좋아지는 지표 {len(up)}개, 나빠지는 지표 {len(dn)}개.")
        why[u["code"]] = {"text": text, "ind": indl, "trend": [t["ind"] for t in trend], "fx": {"sym": "KRW=X", **(ichg.get("KRW=X") or {})}}

    trends = {i: v for i, v in tcache.items() if v}
    meta = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
            "src_list": load(RAW / "list.json", {}).get("updated"), "src_ind": load(OUT / "indicators.json", {}).get("updated")}
    save(OUT / "etfs.json", {**meta, "rows": rows, "us": us, "ichg": ichg, "tabs": CFG["tabs"]})
    WD = OUT / "w"
    WD.mkdir(parents=True, exist_ok=True)
    for code, v in why.items():
        save(WD / f"{code}.json", v)
    for p in WD.glob("*.json"):
        if p.stem not in why:
            p.unlink()
    save(OUT / "trends.json", {**meta, "trends": trends})
    print(f"[etf-build] 국내 {len(rows)} · 미국 {len(us)} · 분석 {len(why)} · 산업 연결 {len(trends)}")


if __name__ == "__main__":
    main()
