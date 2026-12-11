"""지주회사 NAV(순자산가치)와 지주 할인율 — holdings.py가 지주회사 대시보드(docs/holdco)에서만 부른다.

NAV = 상장 지분 시가(전부) + 비상장 지분 추정가치(전부) + 자체 사업·브랜드 수익 가치 − 별도 순차입금
- 상장·비상장 지분: holdings.py evaluate()와 같은 규칙(상장=주식 수×현재가, 비상장=흑자면 지분율×순이익×8배·아니면 장부가).
- 자체 사업·브랜드(상표권) 수익: 별도 손익계산서 영업이익 − 배당금수익(자회사 배당은 지분 가치와 겹쳐서 뺀다)
  → 세후(×0.78) × 8배. 지주 본사 비용이 로열티·임대료보다 크면 음수(본사 비용의 현재가치)로 NAV를 줄인다.
  배당금수익 줄을 별도 손익에서 못 찾으면 겹칠 위험 때문에 0으로 둔다.
- 별도 순차입금: 별도 재무상태표 차입금·사채·리스부채 − 현금·단기금융상품. 연결이 아니라 '지주회사 자신의 빚'이다.
할인율 = 1 − 시가총액(자기주식 제외) ÷ NAV. 과거 할인율은 월말 주가로 다시 계산한다(지분 수·비상장·순차입금은 지금 값 고정 → 근사).
보안: DART 키가 들어간 URL은 출력하지 않는다.
"""
import datetime as dt
import re
import statistics

OWN_PER, AFTER_TAX = 8.0, 0.78
IS_DIV = re.compile(r"배당(금)?수익")
IS_ROY = re.compile(r"상표권|브랜드|로열티|로얄티")
DEBT = re.compile(r"(차입금|사채|리스부채)")
DEBT_X = re.compile(r"할인|할증|이자|미지급|상환할증|전환권|신주인수권|조정")
STFIN = re.compile(r"단기금융상품|단기금융자산|단기투자자산|단기예금")


def _n(s):
    try:
        return float(str(s).replace(",", "")) if s not in (None, "", "-") else None
    except ValueError:
        return None


def fetch_ofs(dart, corp, today):
    """별도 재무제표: 최근 보고서의 재무상태표 + 최근 사업보고서의 손익. 원 단위 그대로 저장."""
    out = {}
    cands = []
    for yy in (today.year, today.year - 1):
        for rc, (m, d) in (("11014", (11, 20)), ("11012", (8, 20)), ("11013", (5, 20)), ("11011", (3, 31))):
            if dt.date(yy + 1 if rc == "11011" else yy, m, d) <= today:
                cands.append((yy, rc))
    cands.sort(key=lambda x: (x[0], {"11013": 1, "11012": 2, "11014": 3, "11011": 4}[x[1]]), reverse=True)
    for yy, rc in cands:
        j = dart.call("fnlttSinglAcntAll.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": rc, "fs_div": "OFS"})
        if j is None or dart.stop:
            return None
        if j.get("status") == "000" and j.get("list"):
            rows = j["list"]
            if "bs" not in out:
                out["bs"] = {"year": yy, "reprt": rc, "rows": [[r.get("sj_div"), r.get("account_id"), r.get("account_nm"), r.get("thstrm_amount")]
                                                                for r in rows if r.get("sj_div") == "BS"]}
            if rc == "11011":
                out["is"] = {"year": yy, "rows": [[r.get("sj_div"), r.get("account_id"), r.get("account_nm"), r.get("thstrm_amount")]
                                                  for r in rows if r.get("sj_div") in ("IS", "CIS")]}
                break
        elif j.get("status") in ("010", "011", "012", "020", "901"):
            dart.stop = f"DART 응답 {j.get('status')}"
            return None
    return out


def summarize(ofs):
    """별도 재무에서 NAV에 필요한 숫자(억원)."""
    if not ofs:
        return None
    E = lambda w: None if w is None else round(w / 1e8, 1)   # noqa: E731
    s = {}
    bs = (ofs.get("bs") or {}).get("rows") or []
    if bs:
        cash = sum(_n(v) or 0 for _, aid, nm, v in bs if aid == "ifrs-full_CashAndCashEquivalents" or str(nm).strip() == "현금및현금성자산")
        stf = sum(_n(v) or 0 for _, aid, nm, v in bs if STFIN.search(str(nm)))
        debt = sum(_n(v) or 0 for _, aid, nm, v in bs if DEBT.search(str(nm)) and not DEBT_X.search(str(nm)) and "합계" not in str(nm))
        eq = next((_n(v) for _, aid, nm, v in bs if aid == "ifrs-full_Equity" or str(nm).strip() in ("자본총계", "자본 총계")), None)
        s.update(bs_period=f"{ofs['bs']['year']} {{'11013':'1분기','11012':'반기','11014':'3분기','11011':'사업'}}[{ofs['bs']['reprt']!r}]",
                 cash=E(cash), st_fin=E(stf), debt=E(debt), net_debt=E(debt - cash - stf), equity_ofs=E(eq))
        s["bs_period"] = f"{ofs['bs']['year']}년 " + {"11013": "1분기", "11012": "반기", "11014": "3분기", "11011": "사업"}[ofs["bs"]["reprt"]] + "보고서"
    rows = (ofs.get("is") or {}).get("rows") or []
    if rows:
        op = next((_n(v) for _, aid, nm, v in rows if aid == "dart_OperatingIncomeLoss" or str(nm).strip() in ("영업이익", "영업이익(손실)")), None)
        rev = next((_n(v) for _, aid, nm, v in rows if aid == "ifrs-full_Revenue" or re.fullmatch(r"(영업수익|매출액|수익\(매출액\))", str(nm).strip())), None)
        div = sum(_n(v) or 0 for _, aid, nm, v in rows if IS_DIV.search(str(nm)))
        roy = sum(_n(v) or 0 for _, aid, nm, v in rows if IS_ROY.search(str(nm)))
        s.update(is_year=ofs["is"]["year"], rev=E(rev), op=E(op), div_inc=E(div) if div else None, royalty=E(roy) if roy else None)
    return s


def build(rec, ofs_sum, mcap_eff_eok, extra=None):
    """rec: holdings.py evaluate() 결과(억원). mcap_eff_eok: 자기주식 제외 시가총액(억원). extra: 설정 보정값."""
    extra = extra or {}
    listed = rec.get("listed_total") or 0
    unl = rec.get("unlisted_all_total") if rec.get("unlisted_all_total") is not None else (rec.get("unlisted_total") or 0)
    parts = [{"k": "listed", "h": "상장 지분 시가", "v": round(listed, 1), "n": rec.get("listed_count")},
             {"k": "unlisted", "h": "비상장 지분 추정가치", "v": round(unl, 1), "n": rec.get("unlisted_all_count")}]
    notes = []
    o = ofs_sum or {}
    own = None
    if o.get("op") is not None and o.get("div_inc") is not None:
        base = o["op"] - o["div_inc"]
        own = round(base * AFTER_TAX * OWN_PER, 1)
        parts.append({"k": "own", "h": "자체 사업·브랜드 수익 − 본사 비용(세후×8배)", "v": own,
                      "how": f"{o['is_year']}년 별도 영업이익 {o['op']:,.0f}억 − 배당금수익 {o['div_inc']:,.0f}억 = {base:,.0f}억"
                             + (f" (상표권 수익 {o['royalty']:,.0f}억 포함)" if o.get("royalty") else "")})
    elif o.get("op") is not None:
        notes.append("별도 손익에서 배당금수익 줄을 찾지 못해 자체 사업 가치는 넣지 않았어요(지분 가치와 겹칠 수 있어서).")
    if extra.get("other"):
        parts.append({"k": "other", "h": extra.get("other_h", "기타 조정"), "v": extra["other"], "how": extra.get("other_note", "")})
    nd = o.get("net_debt")
    if nd is not None:
        parts.append({"k": "netdebt", "h": "별도 순차입금(빼기)" if nd > 0 else "별도 순현금(더하기)", "v": round(-nd, 1),
                      "how": f"{o.get('bs_period','')} 차입금·사채·리스 {o.get('debt') or 0:,.0f}억 − 현금·단기금융 {(o.get('cash') or 0) + (o.get('st_fin') or 0):,.0f}억"})
    else:
        notes.append("별도 순차입금 수집 전이라 NAV에서 빼지 않았어요(다음 갱신 때 들어가요).")
    nav = round(sum(p["v"] for p in parts), 1)
    out = {"nav": nav, "parts": parts, "notes": notes, "ofs": o or None,
           "listed_share": round(listed / nav * 100, 1) if nav > 0 else None, "complete": nd is not None}
    if mcap_eff_eok and nav > 0:
        out["mcap_eff"] = round(mcap_eff_eok, 1)
        out["discount"] = round((1 - mcap_eff_eok / nav) * 100, 1)
    return out


def history(navrec, listed_all, hist, code, price_now, years=10):
    """월말 할인율 이력. listed_all: [[코드, 주식 수, 현재가]], hist: stock_hist.json series."""
    if not navrec or not navrec.get("mcap_eff") or not price_now or not hist.get(code):
        return None
    me = hist[code]
    hp = dict(zip(me["months"], me["close"]))
    fixed = navrec["nav"] - sum((q or 0) * (p or 0) / 1e8 for _, q, p in listed_all)
    have = [(c, q) for c, q, p in listed_all if c in hist and q]
    cover = sum(q * p for c, q, p in listed_all if c in hist and q and p) / max(1, sum((q or 0) * (p or 0) for _, q, p in listed_all))
    if listed_all and cover < 0.8:
        return {"skip": f"상장 지분 시가의 {cover * 100:.0f}%만 월봉이 있어 이력을 만들지 않았어요."}
    subs = {c: dict(zip(hist[c]["months"], hist[c]["close"])) for c, _ in have}
    months = sorted(hp)[-years * 12:]
    out = []
    for m in months:
        if not hp.get(m):
            continue
        lv, ok = 0.0, True
        for c, q in have:
            p = subs[c].get(m)
            if p is None:
                ok = False
                break
            lv += q * p / 1e8
        nav = fixed + lv
        if not ok or nav <= 0:
            continue
        mc = navrec["mcap_eff"] * hp[m] / price_now
        out.append([m, round((1 - mc / nav) * 100, 1)])
    if len(out) < 12:
        return None
    last5 = [d for _, d in out[-60:]]
    q = statistics.quantiles(last5, n=4) if len(last5) >= 4 else [last5[0]] * 3
    return {"series": out, "median5": round(statistics.median(last5), 1), "p25": round(q[0], 1), "p75": round(q[2], 1),
            "min5": min(last5), "max5": max(last5), "n5": len(last5),
            "note": "지분 수·비상장 가치·순차입금은 지금 값으로 고정하고 월말 주가만 바꿔 계산한 근사치예요(과거 지분 변동·분할·합병은 반영 못 해요)."}
