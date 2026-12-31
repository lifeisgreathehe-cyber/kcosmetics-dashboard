#!/usr/bin/env python3
"""주가누르기 방지법 수혜 종목 대시보드 데이터 만들기 → docs/valueup/data/{valueup,detail}.json

입력: raw/valueup/naver.json·dart.json(collect.py), raw/realestate/cache.json(기존 대시보드 회사 부동산),
      docs/*/data/holdings.json(상장 지분 시가), config/valueup/kang_group3.json(사용자 제공 엑셀), raw/universe/listing.json(설립일)
방법론(화면 '방법론' 탭과 같은 내용):
  1) 법 적용 가능성: PBR 0.8배 미만(별도 자본 기준, 없으면 연결) AND 예외 아님
     예외 = ① 업종 PBR 상위 50%(최근 6개 반기 중 3회 이상, 네이버 연말·분기말 PBR로 근사)
            ② 경영난(자본잠식·관리종목·거래정지) ③ 기업가치 제고 계획 공시·이행(2024.5 이후 공시가 있으면 '가능')
  2) 오너 상속 임박도: 최대주주 측 개인 중 지분 1% 이상인 사람의 최고 나이(임원 현황 출생연월)
  3) 세 부담 배수: 보충적 평가액 ÷ 현재가. 보충적 평가 = max(순손익가치×3/5 + 순자산가치×2/5, 순자산가치×80%)
     순손익가치 = 최근 3개 사업연도 별도 순이익 가중평균(3:2:1) ÷ 주식 수 ÷ 10%, 순자산가치 = 별도 자본 ÷ 주식 수
  4) 실질 가치: (순현금 + 부동산 예상 시가 + 상장 지분 시가) ÷ 시가총액
  5) 주주환원 여력·실행, 6) 자본시장 대전환위원회 의제(자사주·지주사·중복상장)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import holdings as H  # noqa: E402
import realestate as RE  # noqa: E402

ROOT = H.ROOT
RAW = ROOT / "raw" / "valueup"
OUT = ROOT / "docs" / "valueup" / "data"
KST = H.KST
NOW = dt.datetime.now(KST)
YEAR = NOW.year

CORP = re.compile(r"\(주\)|㈜|주식회사|재단|법인|홀딩스|지주|Holdings|HOLDINGS|투자|조합|펀드|자산운용|은행|증권|보험|공사|기금|Ltd|LTD|Inc|INC|"
                  r"Co\.|CO\.|Corp|CORP|LLC|PTE|Limited|LIMITED|협회|학교|학원|장학|문화|복지|사단|국민연금|우리사주|자사주|자기주식|"
                  r"[A-Za-z]{3,}|\d|산업|건설|전자|화학|제약|물산|상사|개발|기업|그룹|파트너스|캐피탈|인베스트|에셋|글로벌|코리아|인터내셔널|"
                  r"엔터|테크|시스템|바이오|ENG|E&C|&")


def f(x, nd=1):
    return None if x is None else round(x, nd)


def eok(w):
    return None if w is None else w / 1e8


def pct(s):
    v = H.num(s)
    return v


def is_person(nm):
    nm = nm.strip()
    return bool(nm) and not CORP.search(nm) and 2 <= len(re.sub(r"\s|\(.*?\)", "", nm)) <= 5


def birth(s):
    m = re.search(r"(19\d{2}|20\d{2})\D{0,3}(\d{1,2})?", s or "")
    if not m:
        return None
    y = int(m.group(1))
    mo = int(m.group(2)) if m.group(2) else 6
    a = YEAR - y - (1 if (NOW.month < mo) else 0)
    return a if 15 <= a <= 105 else None


def common(knd):
    k = (knd or "").replace(" ", "")
    return not ("우선" in k or "종류" in k or "상환" in k)


def owners(rl):
    """최대주주 현황 + 임원 현황 → 최대주주·개인 오너·나이."""
    if not rl or not rl.get("hyslr"):
        return None
    ages = {}
    for e in rl.get("exctv") or []:
        a = birth(e.get("birth_ym"))
        if a:
            ages.setdefault(e["nm"].strip(), (a, e.get("ofcps", ""), e.get("mxmm_shrholdr_relate", "")))
    rows, total = [], None
    for r in rl["hyslr"]:
        if not common(r.get("stock_knd")):
            continue
        nm = r["nm"].strip()
        q = pct(r.get("trmend_posesn_stock_qota_rt"))
        if re.fullmatch(r"(합\s*)?계|합\s*계|소\s*계", nm):
            total = q if total is None else max(total, q or 0)
            continue
        if not nm or q is None:
            continue
        # 같은 사람이 여러 행(보통주 종류별)이면 합친다
        hit = next((x for x in rows if x["nm"] == nm), None)
        if hit:
            hit["pct"] = round(hit["pct"] + q, 2)
            continue
        a = ages.get(nm)
        rows.append({"nm": nm, "rel": r.get("relate", ""), "pct": q, "person": is_person(nm),
                     "age": a[0] if a else None, "pos": a[1] if a else ""})
    if not rows:
        return None
    rows.sort(key=lambda x: -x["pct"])
    if total is None or total <= 0:
        total = round(sum(x["pct"] for x in rows), 2)
    top = next((x for x in rows if "본인" in x["rel"]), rows[0])
    persons = [x for x in rows if x["person"]]
    key = persons[0] if persons else None
    sig = [x for x in persons if x["pct"] >= 1 and x["age"]]
    oldest = max(sig, key=lambda x: x["age"]) if sig else (key if key and key.get("age") else None)
    return {"top": top["nm"], "top_person": top["person"], "group_pct": f(total, 2),
            "key": key["nm"] if key else None, "key_age": key.get("age") if key else None, "key_pct": key["pct"] if key else None,
            "key_pos": key.get("pos") if key else "",
            "old": oldest["nm"] if oldest else None, "old_age": oldest["age"] if oldest else None,
            "old_pct": oldest["pct"] if oldest else None,
            "rows": rows[:14], "period": rl.get("period")}


def treasury(rl, shares_fallback):
    issued = tre = None
    for r in (rl or {}).get("stock") or []:
        se = (r.get("se") or "").replace(" ", "")
        if "보통" in se or (se in ("합계",) and issued is None):
            i, t = H.num(r.get("istc_totqy")), H.num(r.get("tesstk_co"))
            if i:
                issued, tre = i, t or 0
                if "보통" in se:
                    break
    if not issued:
        return shares_fallback, None
    return issued - (tre or 0), round((tre or 0) / issued * 100, 2)


def half_key(k):
    m = re.match(r"(\d{4})\D?(\d{2})", str(k))
    return f"{m.group(1)}{m.group(2)}" if m and m.group(2) in ("06", "12") else None


def land_uplift(est):
    """공시지가 공시가 없는 토지의 예상 시가 배수(가정): IFRS 전환(2011) 때 간주원가로 다시 잰 토지가 많아
    장부가 ≈ 2010년 무렵 시가로 보고, 그 뒤 전국 지가 상승(약 +40%)을 반영. 2011년 이후 설립은 +15%."""
    try:
        y = int(str(est)[:4])
    except Exception:  # noqa: BLE001
        return 1.25
    return 1.4 if y < 2011 else 1.15


def main():
    nv = H.jload(RAW / "naver.json", {}) or {}
    stocks = nv.get("stocks") or {}
    dart = H.jload(RAW / "dart.json", {}) or {}
    re_shared = H.jload(ROOT / "raw" / "realestate" / "cache.json", {}) or {}
    kang = (H.jload(ROOT / "config" / "valueup" / "kang_group3.json", {}) or {})
    kang_c = kang.get("companies") or {}
    listing = {s["code"]: s for s in (H.jload(ROOT / "raw" / "universe" / "listing.json", {}) or {}).get("stocks", [])}
    inds = nv.get("industries") or {}

    # 대시보드 소속(링크)·상장 지분 시가
    board_of, listed_val = {}, {}
    for d, cos in H.dashboards():
        rel = str(d.relative_to(ROOT / "docs")).replace("\\", "/")
        sub = rel[:-len("data")].rstrip("/")
        for c in cos:
            board_of.setdefault(c, sub)
        hj = H.jload(d / "holdings.json", {}) or {}
        for c, h in (hj.get("companies") or {}).items():
            v = sum((x.get("value") or 0) for x in h.get("listed") or [])
            v += sum((x.get("value") or 0) for x in h.get("listed_rest") or []) if isinstance(h.get("listed_rest"), list) else (h.get("listed_rest_value") or 0)
            if v:
                listed_val[c] = max(listed_val.get(c, 0), v)

    # 업종 PBR 분포(현재 + 반기말)
    by_ind = {}
    for c, s in stocks.items():
        by_ind.setdefault(s.get("ind") or "?", []).append(c)
    med_now, med_half = {}, {}
    for ic, cs in by_ind.items():
        vals = [stocks[c]["pbr"] for c in cs if (stocks[c].get("pbr") or 0) > 0]
        med_now[ic] = statistics.median(vals) if len(vals) >= 3 else None
        hv = {}
        for c in cs:
            for kind in ("annual", "quarter"):
                for k, row in stocks[c].get(kind) or []:
                    hk = half_key(k)
                    if hk and (row.get("PBR") or 0) > 0:
                        hv.setdefault(hk, {})[c] = row["PBR"]
        med_half[ic] = {hk: (statistics.median(v.values()), v) for hk, v in hv.items() if len(v) >= 3}
    all_half = sorted({hk for m in med_half.values() for hk in m}, reverse=True)[:6]

    rows, detail = [], {}
    for c, s in stocks.items():
        name = s.get("name", "")
        if re.search(r"스팩|기업인수목적", name):
            continue
        mc = s.get("mcap")
        price = s.get("price")
        e = dart.get(c) or {}
        a, ofs, fy = e.get("a") or {}, e.get("ofs") or {}, e.get("ofs_fy") or {}
        if (not a or a.get("none")) and ofs:
            a = {**ofs, "div": "OFS"}   # A단계 전이면 별도 재무상태표로 대신
        ow = owners(e.get("owners"))
        shares_fb = (mc * 1e8 / price) if mc and price else None
        shares, tre_pct = treasury(e.get("owners"), shares_fb)
        reit = bool(re.search(r"리츠|REIT|인프라|선박투자|맥쿼리", name))
        fin_co = (s.get("ind") and inds.get(str(s.get("ind")), "") in ("은행", "증권", "손해보험", "생명보험", "기타금융", "창업투자")) or \
            bool(re.search(r"금융지주|은행|증권|보험|캐피탈|카드|창투|인베스트먼트", name))

        # --- 현금·부채 (억원)
        cash = st = lt = debt = None
        if a and not a.get("none"):
            cash, st, lt, debt = eok(a.get("cash")), eok(a.get("stfin")), eok(a.get("ltfin")), eok(a.get("debt"))
        cash_n = (cash or 0) + (st or 0) if cash is not None else None
        cash_basis = (a or {}).get("div") or ""
        # 보험·증권 등 금융 자회사를 연결한 회사(예: 한화, 연결 부채/자산 0.83)는 연결 현금이 고객 돈까지 포함해 부풀려진다 → 별도 기준으로
        lev = (a.get("liab") or 0) / a["assets"] if a and a.get("assets") else 0
        if ofs and cash_n is not None and mc and cash_n > 2 * mc and lev > 0.75:   # 부채비율이 금융사 수준일 때만
            oc = eok(ofs.get("cash") or 0) + eok(ofs.get("stfin") or 0)
            if oc < cash_n / 3:
                cash, st, lt, debt = eok(ofs.get("cash")), eok(ofs.get("stfin")), eok(ofs.get("ltfin")), eok(ofs.get("debt"))
                cash_n = (cash or 0) + (st or 0)
                cash_basis = "OFS*"
        cash_w = cash_n + (lt or 0) if cash_n is not None else None
        netcash = cash_n - (debt or 0) if cash_n is not None else None
        eq_parent = eok(a.get("equity_parent") or a.get("equity")) if a else None
        eq_ofs = eok(ofs.get("equity")) if ofs else None
        cap_ofs = eok(ofs.get("capital")) if ofs else None

        # --- 부동산 (억원)
        rr = (re_shared.get(c) or {}).get("raw") if c in re_shared else (e.get("re") or {}).get("raw")
        rs = RE.summarize(rr or {}, (eq_ofs or eq_parent or 0) * 1e8) if rr else None
        re_book = re_real = None
        re_how = ""
        if rs:
            re_book = rs.get("book")
            if rs.get("has_mkt"):
                re_real, re_how = rs.get("mkt"), rs.get("land_how") or "공시 시가"
            else:
                up = land_uplift((listing.get(c) or {}).get("est"))
                re_real = (rs.get("land") or 0) * up + (rs.get("bldg") or 0) + (rs.get("inv_fv") or rs.get("inv_book") or 0)
                re_how = f"추정: 토지 장부가×{up:.2f}(공시지가 미공시, 가정) + 건물 장부가 + 투자부동산"
        elif a and a.get("inv_prop"):
            re_book = eok(a.get("inv_prop"))
            re_real = re_book
            re_how = "투자부동산 장부가만(토지·건물 주석 미수집)"
        lv = listed_val.get(c)

        # --- PBR
        pbr = s.get("pbr")
        pbr_ofs = mc / eq_ofs if mc and eq_ofs and eq_ofs > 0 else None
        pbr_con = mc / eq_parent if mc and eq_parent and eq_parent > 0 else None
        pbr_law = pbr_ofs if pbr_ofs is not None else (pbr if pbr is not None else pbr_con)

        # --- 업종 상위 50% (현재·반기말)
        ic = s.get("ind") or "?"
        mn = med_now.get(ic)
        top_now = (pbr is not None and mn is not None and pbr >= mn)
        hits = avail = 0
        for hk in all_half:
            m = (med_half.get(ic) or {}).get(hk)
            if not m or c not in m[1]:
                continue
            avail += 1
            hits += m[1][c] >= m[0]
        ex_ind = hits >= 3 if avail >= 3 else top_now

        # --- 경영난
        capital_loss = None
        if eq_ofs is not None and cap_ofs:
            capital_loss = "완전잠식" if eq_ofs <= 0 else ("부분잠식" if eq_ofs < cap_ofs else None)
        elif eq_parent is not None and eq_parent <= 0:
            capital_loss = "완전잠식"
        ex_distress = bool(capital_loss or s.get("mgmt") or s.get("halt"))

        # --- 공시(밸류업·주주환원)
        disc = e.get("disc") or []
        vu = [d for d in disc if re.search(r"기업가치\s*제고", d[1])]
        burn = [d for d in disc if re.search(r"소각", d[1]) and d[0] >= "20250101"]
        buy = [d for d in disc if re.search(r"자기주식\s*취득|자기주식취득|신탁계약\s*체결", d[1]) and "해지" not in d[1] and d[0] >= "20250101"]
        sell = [d for d in disc if re.search(r"자기주식\s*처분|자기주식처분", d[1]) and d[0] >= "20250101"]
        eb = [d for d in disc if "교환사채" in d[1] and d[0] >= "20250101"]
        split = [d for d in disc if re.search(r"분할", d[1]) and "주식분할" not in d[1] and d[0] >= "20250101"]
        kg = kang_c.get(c)
        ex_vu = bool(vu) or bool(kg and kg.get("vu_date"))

        # --- 배당 (네이버 연간 표)
        ann = s.get("annual") or []
        dps_hist = [[k[:4], r.get("주당배당금")] for k, r in ann if r.get("주당배당금") is not None][-4:]
        payout = next((r.get("배당성향") for k, r in reversed(ann) if r.get("배당성향") is not None), None)
        rev = next((r.get("매출액") for k, r in reversed(ann) if r.get("매출액") is not None), None)
        dps = s.get("dps") or (dps_hist[-1][1] if dps_hist else None)
        dy = s.get("dy")
        if dy is None and dps and price:
            dy = dps / price * 100
        div_up = len(dps_hist) >= 2 and (dps_hist[-1][1] or 0) > (dps_hist[-2][1] or 0)

        # --- 세 부담 배수(보충적 평가 ÷ 현재가)
        tax_mult = navps = earnps = suppl = None
        if shares and price:
            eqv = eq_ofs if eq_ofs is not None else eq_parent
            if eqv is not None:
                navps = eqv * 1e8 / shares
                n0, n1, n2 = fy.get("ni0"), fy.get("ni1"), fy.get("ni2")
                if n0 is not None:
                    w = (3 * n0 + 2 * (n1 if n1 is not None else n0) + (n2 if n2 is not None else (n1 if n1 is not None else n0))) / 6
                    earnps = max(w / shares / 0.10, 0)
                elif s.get("eps") is not None:
                    earnps = max(s["eps"] / 0.10, 0)
                if earnps is not None and navps > 0:
                    suppl = max(earnps * 0.6 + navps * 0.4, navps * 0.8)
                    tax_mult = suppl / price
        law_pbr = pbr_law is not None and 0 < pbr_law < 0.8
        target = law_pbr and not ex_ind and not ex_distress and not reit and not fin_co
        # 금융사는 업종 특성상 PBR이 낮고(규제자본) 오너 개인 상속 이슈가 적어 별도 표시만

        # --- 실질 가치
        real_v = None
        if mc:
            parts = [netcash, re_real, lv]
            if any(p is not None for p in parts):
                real_v = sum(p or 0 for p in parts)
        ratio = lambda v: (v / mc * 100) if (v is not None and mc) else None  # noqa: E731

        # --- 점수
        sc = {}
        age = (ow or {}).get("old_age") or (ow or {}).get("key_age")
        sc["age"] = 25 if (age or 0) >= 80 else 21 if (age or 0) >= 75 else 17 if (age or 0) >= 70 else 11 if (age or 0) >= 65 else 6 if (age or 0) >= 60 else (3 if ow and ow.get("key") and not age else 0)
        sc["tax"] = round(max(0, min(1, ((tax_mult or 1) - 1) / 2)) * 20, 1)
        rv = ratio(real_v)
        sc["real"] = round(max(0, min(1, (rv or 0) / 100)) * 25, 1)
        gp = (ow or {}).get("group_pct") or 0
        sc["stake"] = 10 if gp >= 50 else 8 if gp >= 40 else 6 if gp >= 30 else 3 if gp >= 20 else 0
        cm_ = ratio(cash_n) or 0
        sc["return"] = round(min(1, max(cm_, 0) / 50) * 6 + (4 if payout is not None and payout < 20 else 2 if payout is not None and payout < 40 else 0), 1)
        holdco = bool(re.search(r"홀딩스|지주|Holdings", name)) or board_of.get(c) == "holdco"
        dup = lv is not None and mc and lv >= 0.3 * mc
        sc["policy"] = (6 if (tre_pct or 0) >= 10 else 4 if (tre_pct or 0) >= 5 else 0) + (2 if holdco else 0) + (2 if dup else 0)
        raw_score = sum(sc.values())
        # 가업상속공제(상장 중소·중견: 매출 5천억 미만, 공제 한도 최대 600억)로 세금이 대부분 해결될 수 있으면 유인 약함
        biz_relief = bool(rev is not None and rev < 5000 and mc and gp and mc * gp / 100 * (tax_mult or 1) < 600)
        score = raw_score - (5 if biz_relief else 0) - (5 if ex_vu else 0)
        if not target:
            score *= 0.5
        score = round(max(score, 0), 1)

        flags = []
        if capital_loss:
            flags.append(capital_loss)
        if s.get("mgmt"):
            flags.append("관리종목")
        if s.get("halt"):
            flags.append("거래정지")
        if sell:
            flags.append("자사주 처분")
        if eb:
            flags.append("교환사채")
        if split:
            flags.append("분할 공시")
        if reit:
            flags.append("리츠·인프라")
        if fin_co:
            flags.append("금융사")
        if biz_relief:
            flags.append("가업상속공제 가능")

        row = {
            "c": c, "n": name, "m": s.get("market", "")[:2].replace("KO", "K") if False else ("P" if s.get("market") == "KOSPI" else "D"),
            "ind": inds.get(str(ic), "") or str(ic), "b": board_of.get(c),
            "px": price, "mc": f(mc, 0), "pbr": f(pbr, 2), "pbro": f(pbr_ofs, 2), "per": f(s.get("per"), 1),
            "dy": f(dy, 2), "dps": dps, "po": f(payout, 1), "dh": dps_hist, "dup": div_up,
            "cash": f(cash_n, 0), "cashw": f(cash_w, 0), "debt": f(debt, 0), "nc": f(netcash, 0),
            "cmc": f(ratio(cash_n), 1), "cwmc": f(ratio(cash_w), 1), "ncmc": f(ratio(netcash), 1),
            "reb": f(re_book, 0), "rer": f(re_real, 0), "remc": f(ratio(re_real), 1),
            "crmc": f(ratio((cash_n or 0) + (re_real or 0)) if (cash_n is not None or re_real is not None) else None, 1),
            "lv": f(lv, 0), "rv": f(rv, 1),
            "own": (ow or {}).get("top"), "ownp": (ow or {}).get("top_person"), "gp": (ow or {}).get("group_pct"),
            "key": (ow or {}).get("key"), "kage": (ow or {}).get("key_age"), "kpct": (ow or {}).get("key_pct"),
            "old": (ow or {}).get("old"), "oage": (ow or {}).get("old_age"),
            "tre": tre_pct, "tm": f(tax_mult, 2),
            "exi": ex_ind, "exih": f"{hits}/{avail}" if avail else None, "imed": f(mn, 2),
            "exd": ex_distress, "exv": ex_vu, "vud": (vu[-1][0] if vu else (kg or {}).get("vu_date")),
            "burn": len(burn), "buy": len(buy),
            "tgt": target, "lawp": law_pbr, "sc": score, "scp": sc, "fl": flags,
            "kang": bool(kg), "kact": (kg or {}).get("acts") or [], "kj": (kg or {}).get("judge"),
            "rev": f(rev, 0), "dart": bool(e.get("b_at")),
        }
        rows.append(row)
        detail[c] = {
            "owners": (ow or {}).get("rows"), "oper": (ow or {}).get("period"),
            "fin_rows": (ofs if cash_basis == "OFS*" else (a or {})).get("fin_rows"), "a_period": (a or {}).get("period"), "a_div": cash_basis,
            "eq_parent": f(eq_parent, 0), "eq_ofs": f(eq_ofs, 0), "cap_ofs": f(cap_ofs, 0),
            "navps": f(navps, 0), "earnps": f(earnps, 0), "suppl": f(suppl, 0), "fy": fy.get("fy"),
            "ni": [f(eok(fy.get(k)), 0) for k in ("ni0", "ni1", "ni2")] if fy else None,
            "re": rs, "re_how": re_how,
            "disc": disc[:25], "kang": kg,
            "pbr_hist": [[k, r.get("PBR")] for k, r in (s.get("annual") or []) + (s.get("quarter") or []) if r.get("PBR") is not None],
        }

    rows.sort(key=lambda r: -r["sc"])
    meta = {"asof": NOW.strftime("%Y-%m-%d %H:%M"), "naver_asof": nv.get("asof"), "n": len(rows),
            "n_dart": sum(1 for r in rows if r["dart"]), "n_cash": sum(1 for r in rows if r["cash"] is not None),
            "halves": all_half, "kang_meta": kang.get("meta")}
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "valueup.json", "w", encoding="utf-8") as fp:
        json.dump({"meta": meta, "rows": rows}, fp, ensure_ascii=False, separators=(",", ":"))
    with open(OUT / "detail.json", "w", encoding="utf-8") as fp:
        json.dump(detail, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"[valueup] {len(rows)}곳 (DART 심층 {meta['n_dart']}곳, 현금 {meta['n_cash']}곳, 법 적용 후보 {sum(1 for r in rows if r['tgt'])}곳)")


if __name__ == "__main__":
    main()
