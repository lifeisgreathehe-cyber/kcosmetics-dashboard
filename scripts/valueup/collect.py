#!/usr/bin/env python3
"""주가누르기 방지법(상증법 개정) 수혜 종목 대시보드 — 전 종목 원자료 수집.

두 단계로 나눠 돈다(GitHub Actions에서; 클라우드 세션에서는 네이버 모바일·OpenDART 접속이 막혀 있다).

1) --naver : 코스피·코스닥 전 종목(보통주) 네이버 금융
     목록   m.stock.naver.com/api/stocks/marketValue/{KOSPI|KOSDAQ} → 종목명·현재가·시가총액
     관리   m.stock.naver.com/api/stocks/management/{KOSPI|KOSDAQ} → 관리종목(경영난 예외 단서)
     지표   m.stock.naver.com/api/stock/{code}/integration → PER·PBR·배당수익률·업종 코드
     재무   m.stock.naver.com/api/stock/{code}/finance/{annual|quarter} → 연말·분기말 PBR(업종 상위 50% 판정),
            매출액·순이익·주당배당금·시가배당률·배당성향
   → raw/valueup/naver.json

2) --dart : OpenDART (키는 환경변수 DART_API_KEY, 키가 들어간 URL·값은 절대 출력하지 않는다)
     (실행 순서: B단계 먼저 예산 70%까지, 남은 예산으로 A단계)
     A단계(전 종목)   최근 정기보고서 연결 재무상태표(없으면 별도) → 현금·금융상품·차입금·자본
     B단계(후보만)    별도 재무상태표·최근 3개 사업연도 별도 순이익(상증법 순손익가치), 최대주주 현황,
                      임원 현황(출생연월 → 오너 나이), 주식 총수(자기주식), 2024.5 이후 거래소·주요사항 공시
                      (기업가치 제고 계획·자사주 취득/소각·배당 결정·교환사채·분할), 보유 부동산(사업보고서 주석)
     후보 = 연결 PBR 1.2배 미만 또는 PBR 모름 또는 현금성자산이 시총의 40% 이상. PBR 낮은 순서로 먼저.
   → raw/valueup/dart.json (회사별 캐시: A는 30일, B는 30일마다 새 보고서 확인)

사용: python scripts/valueup/collect.py --naver [--limit N]
      python scripts/valueup/collect.py --dart [--budget 8000] [--minutes 150] [--codes 000000,...]
표준 라이브러리만 사용.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "picks"))
import holdings as H  # noqa: E402
import dilution as DL  # noqa: E402
import realestate as RE  # noqa: E402
import fetch as NV  # noqa: E402  (scripts/picks/fetch.py: get·num·market_list·fin_table)

ROOT = H.ROOT
RAW = ROOT / "raw" / "valueup"
KST = H.KST
NOW = dt.datetime.now(KST)
TODAY = NOW.date()
DART_V = 1  # 캐시 형식 버전
WORKERS = 5   # DART 동시 요청 수(분당 호출이 몰리지 않게 작게)
STOP_STATUS = ("010", "011", "012", "020", "901")


def save(p, obj):
    """한 줄 JSON(저장소 크기 절약)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(obj, fp, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(p)


def log(*a):
    print(*a, flush=True)


# =============================== 네이버 ===============================
def naver_one(code):
    i = NV.get(f"https://m.stock.naver.com/api/stock/{code}/integration") or {}
    ti = {t.get("code"): t for t in i.get("totalInfos") or []}
    val = lambda k: NV.num((ti.get(k) or {}).get("value"))  # noqa: E731
    out = {"per": val("per"), "pbr": val("pbr"), "eps": val("eps"), "bps": val("bps"),
           "dy": val("dividendYieldRatio"), "dps": val("dividend"),
           "ind": i.get("industryCode"),
           "peers": [x.get("itemCode") for x in (i.get("industryCompareInfo") or [])][:8]}
    keep = ("매출액", "영업이익", "당기순이익", "지배주주순이익", "ROE", "부채비율", "EPS", "BPS", "PBR", "PER",
            "주당배당금", "시가배당률", "배당성향", "유보율")
    for kind in ("annual", "quarter"):
        cols = NV.fin_table(NV.get(f"https://m.stock.naver.com/api/stock/{code}/finance/{kind}"))
        out[kind] = [[k, {r: v[r] for r in keep if r in v}] for k, c, v in cols if not c]
    return code, out


def industry_names(codes):
    """네이버 업종 코드 → 이름. 업종 상세 API가 안 열리면 빈 이름(화면은 코드로 묶는다)."""
    out = {}
    for ic in sorted(c for c in codes if c):
        j = NV.get(f"https://m.stock.naver.com/api/stocks/industry/{ic}?page=1&pageSize=1") or {}
        g = j.get("groupInfo") or {}
        nm = g.get("name") or g.get("groupName") or ""
        out[str(ic)] = nm
        time.sleep(0.05)
    return out


def run_naver(limit=None):
    mgmt = set()
    for m in ("KOSPI", "KOSDAQ"):
        mgmt |= {x["itemCode"] for x in NV.market_list("management", m)}
    stocks = {}
    for m in ("KOSPI", "KOSDAQ"):
        for x in NV.market_list("marketValue", m):
            if x.get("stockEndType") != "stock":
                continue
            code, name = x["itemCode"], x["stockName"]
            price = NV.num(x.get("closePriceRaw") or x.get("closePrice"))
            mv = NV.num(x.get("marketValueRaw"))
            halted = ((x.get("tradeStopType") or {}).get("name") == "HALTED") or x.get("tradableStatus") == "halt"
            stocks[code] = {"name": name, "market": m, "price": price,
                            "mcap": round(mv / 1e8, 1) if mv else None,   # 억원(보통주)
                            "mgmt": code in mgmt, "halt": bool(halted)}
    log(f"[naver] 종목 {len(stocks)}곳 (관리 {len(mgmt)})")
    codes = sorted(stocks)
    if limit:
        codes = codes[:limit]
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for n, (code, d) in enumerate(ex.map(naver_one, codes), 1):
            stocks[code].update(d)
            if n % 300 == 0:
                log(f"  {n}/{len(codes)} ({time.time() - t0:.0f}s)")
    inds = industry_names({s.get("ind") for s in stocks.values()})
    first = next((stocks[c] for c in codes if stocks[c].get("annual")), None)
    out = {"asof": NOW.isoformat(timespec="minutes"), "industries": inds, "stocks": stocks,
           "debug": {"sample_annual_keys": [k for k, _ in (first or {}).get("annual", [])],
                     "sample_rows": sorted({r for _, v in (first or {}).get("annual", []) for r in v}),
                     "req": NV._stats}}
    save(RAW / "naver.json", out)
    log(f"[naver] 저장: {len(stocks)}곳, 업종 {len(inds)}개 (이름 있는 업종 {sum(1 for v in inds.values() if v)}), 요청 {NV._stats}")


# =============================== OpenDART ===============================
def periods(today):
    """제출 기한이 지난 정기보고서 (연도, 보고서코드), 최근 순."""
    due = {"11013": (5, 17), "11012": (8, 16), "11014": (11, 16)}
    out = []
    for yy in (today.year, today.year - 1, today.year - 2):
        if dt.date(yy + 1, 3, 31) <= today:
            out.append((yy, "11011", dt.date(yy + 1, 3, 31)))
        for rc, (m, d) in due.items():
            if dt.date(yy, m, d) <= today:
                out.append((yy, rc, dt.date(yy, m, d)))
    out.sort(key=lambda p: p[2], reverse=True)
    return [(y, r) for y, r, _ in out]


def fs_call(dart, corp, yy, rc, div):
    j = dart.call("fnlttSinglAcntAll.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": rc, "fs_div": div})
    time.sleep(0.12)
    if not j:
        return None
    if j.get("status") in STOP_STATUS:
        dart.stop = f"DART 응답 {j.get('status')}"
        return None
    return j.get("list") if j.get("status") == "000" else []


def amt(r, col="thstrm_amount"):
    return H.num(r.get(col))


CUR_FIN = re.compile(r"단기금융|단기투자|단기매매|당기손익|공정가치|상각후원가|기타유동금융자산|유동금융자산|단기예금|정기예금|금융기관예치금|만기보유")
NONCUR_FIN = re.compile(r"장기금융상품|장기예금|장기투자증권|매도가능|기타포괄손익|당기손익|공정가치|상각후원가|기타비유동금융자산|비유동금융자산|만기보유")
NOT_FIN = re.compile(r"관계|종속|공동|대여|채권|미수|보증금|선급|파생|리스|이연|재고|매출")
DEBT = re.compile(r"차입금|사채|유동성장기부채|단기부채")
NOT_DEBT = re.compile(r"리스|할인|상환할증|전환권|이연|충당|미지급|매입|파생")


def parse_bs(rows):
    """fnlttSinglAcntAll 재무상태표 행 → 원 단위 요약. 행 순서로 유동/비유동 구역을 가린다."""
    bs = [r for r in rows if r.get("sj_div") == "BS"]
    if not bs:
        return None
    o = {"cash": 0.0, "stfin": 0.0, "ltfin": 0.0, "debt": 0.0, "fin_rows": []}
    sect = None
    for r in bs:
        aid, nm = r.get("account_id", ""), re.sub(r"\s", "", r.get("account_nm", ""))
        v = amt(r)
        if aid == "ifrs-full_CurrentAssets" or nm == "유동자산":
            sect = "ca"; continue
        if aid == "ifrs-full_NoncurrentAssets" or nm == "비유동자산":
            sect = "nca"; continue
        if aid in ("ifrs-full_Assets",) or nm == "자산총계":
            o["assets"] = v; sect = None; continue
        if aid == "ifrs-full_CurrentLiabilities" or nm == "유동부채":
            sect = "cl"; continue
        if aid == "ifrs-full_NoncurrentLiabilities" or nm == "비유동부채":
            sect = "ncl"; continue
        if aid == "ifrs-full_Liabilities" or nm == "부채총계":
            o["liab"] = v; sect = "eq"; continue
        if aid == "ifrs-full_Equity" or nm in ("자본총계", "기말자본"):
            o.setdefault("equity", v); continue
        if aid == "ifrs-full_EquityAttributableToOwnersOfParent" or "지배기업" in nm and "소유주" in nm:
            o.setdefault("equity_parent", v); continue
        if aid == "ifrs-full_IssuedCapital" or nm == "자본금":
            o.setdefault("capital", v); continue
        if aid == "ifrs-full_InvestmentProperty" or nm == "투자부동산":
            o.setdefault("inv_prop", v); continue
        if aid == "ifrs-full_PropertyPlantAndEquipment" or nm == "유형자산":
            o.setdefault("ppe", v); continue
        if v is None:
            continue
        if aid == "ifrs-full_CashAndCashEquivalents" or nm in ("현금및현금성자산", "현금및현금등가물"):
            if sect in ("ca", None):
                o["cash"] += v
            continue
        if sect == "ca" and CUR_FIN.search(nm) and not NOT_FIN.search(nm):
            o["stfin"] += v; o["fin_rows"].append([nm, round(v / 1e8, 1)]); continue
        if sect == "nca" and NONCUR_FIN.search(nm) and not NOT_FIN.search(nm):
            o["ltfin"] += v; o["fin_rows"].append(["(비유동)" + nm, round(v / 1e8, 1)]); continue
        if sect in ("cl", "ncl") and DEBT.search(nm) and not NOT_DEBT.search(nm):
            o["debt"] += v; continue
    return o


def parse_is(rows):
    """손익(누적) — 당기순이익(지배)·매출. 3분기 보고서는 누적(thstrm_add_amount)이 있으면 그것."""
    out = {}
    for r in rows:
        if r.get("sj_div") not in ("IS", "CIS"):
            continue
        aid, nm = r.get("account_id", ""), re.sub(r"\s", "", r.get("account_nm", ""))
        for col, key in (("thstrm", 0), ("frmtrm", 1), ("bfefrmtrm", 2)):
            v = H.num(r.get(col + "_add_amount")) if r.get(col + "_add_amount") not in (None, "") else H.num(r.get(col + "_amount"))
            if v is None:
                continue
            if aid == "ifrs-full_Revenue" or nm in ("매출액", "수익(매출액)", "영업수익", "매출"):
                out.setdefault(f"rev{key}", v)
            elif aid == "ifrs-full_ProfitLossAttributableToOwnersOfParent" or ("지배기업" in nm and "소유주" in nm and "순" in nm):
                out.setdefault(f"nip{key}", v)
            elif aid == "ifrs-full_ProfitLoss" or nm in ("당기순이익", "당기순이익(손실)", "당기순손익", "분기순이익", "반기순이익", "분기순이익(손실)", "반기순이익(손실)"):
                out.setdefault(f"ni{key}", v)
    return out


def latest_fs(dart, corp, div):
    for yy, rc in periods(TODAY)[:4]:
        rows = fs_call(dart, corp, yy, rc, div)
        if rows is None:
            return None, None, None
        if rows:
            return yy, rc, rows
    return None, None, []


def annual_ofs(dart, corp):
    for yy in (TODAY.year - 1, TODAY.year - 2):
        if dt.date(yy + 1, 3, 31) > TODAY:
            continue
        rows = fs_call(dart, corp, yy, "11011", "OFS")
        if rows is None:
            return None
        if rows:
            return {"fy": yy, **parse_is(rows)}
    return {}


def api_list(dart, name, corp, yy, rc):
    j = dart.call(name, {"corp_code": corp, "bsns_year": str(yy), "reprt_code": rc})
    time.sleep(0.12)
    if not j:
        return None
    if j.get("status") in STOP_STATUS:
        dart.stop = f"DART 응답 {j.get('status')}"
        return None
    return j.get("list") or []


def report_lists(dart, corp):
    """최대주주 현황·임원 현황·주식 총수 — 같은 최근 정기보고서에서."""
    for yy, rc in periods(TODAY)[:3]:
        hy = api_list(dart, "hyslrSttus.json", corp, yy, rc)
        if hy is None:
            return None
        if not hy:
            continue
        ex = api_list(dart, "exctvSttus.json", corp, yy, rc) or []
        st = api_list(dart, "stockTotqySttus.json", corp, yy, rc) or []
        hy_k = ("nm", "relate", "stock_knd", "trmend_posesn_stock_co", "trmend_posesn_stock_qota_rt", "rm")
        ex_k = ("nm", "sexdstn", "birth_ym", "ofcps", "rgist_exctv_at", "fte_at", "chrg_job", "mxmm_shrholdr_relate")
        st_k = ("se", "istc_totqy", "tesstk_co", "distb_stock_co")
        return {"period": f"{yy}/{rc}",
                "hyslr": [{k: (r.get(k) or "").strip() for k in hy_k} for r in hy],
                "exctv": [{k: (r.get(k) or "").strip() for k in ex_k} for r in ex],
                "stock": [{k: (r.get(k) or "").strip() for k in st_k} for r in st]}
    return {}


DISC = re.compile(r"기업가치\s*제고|주식소각|자기주식|자사주|현금ㆍ현물배당|현금·현물배당|현금배당|특별배당|교환사채|분할|합병|공개매수|주주환원|최대주주변경|최대주주 변경")


def disclosures(dart, corp):
    """2024-05-01 이후 거래소공시(I)·주요사항보고(B) 중 주주환원·지배구조 관련 제목만."""
    out = []
    end = TODAY
    for ty, pages in (("B", 2), ("I", 2)):
        bgn = dt.date(2024, 5, 1)
        # list.json은 corp_code가 있으면 기간 제한이 없다
        for p in range(1, pages + 1):
            j = dart.call("list.json", {"corp_code": corp, "bgn_de": bgn.strftime("%Y%m%d"), "end_de": end.strftime("%Y%m%d"),
                                        "pblntf_ty": ty, "page_no": p, "page_count": 100})
            time.sleep(0.12)
            if not j:
                break
            if j.get("status") in STOP_STATUS:
                dart.stop = f"DART 응답 {j.get('status')}"
                return None
            for it in j.get("list") or []:
                nm = re.sub(r"\s+", " ", it.get("report_nm", "")).strip()
                if DISC.search(nm):
                    out.append([it.get("rcept_dt"), nm, it.get("rcept_no")])
            if p >= int(j.get("total_page") or 1):
                break
    out.sort(reverse=True)
    return out


def realestate(dart, corp, re_shared):
    rep = RE.annual_report(dart, corp, TODAY)
    if rep is None:
        return None
    if not rep:
        return {"rcept_no": None, "raw": {}}
    x = DL.doc_xml(dart, rep["rcept_no"])
    if x is None:
        return None
    return {"rcept_no": rep["rcept_no"], "report": rep["report_nm"].strip(), "raw": RE.parse_annual(x, False)}


def age_days(ts):
    if not ts:
        return 9e9
    try:
        return (NOW - dt.datetime.fromisoformat(ts)).total_seconds() / 86400
    except Exception:  # noqa: BLE001
        return 9e9


def run_dart(budget, minutes, force_codes, max_age):
    key = os.environ.get("DART_API_KEY", "")
    if not key:
        log("[dart] DART_API_KEY 없음 → 건너뜀")
        return
    nv = H.jload(RAW / "naver.json", {}) or {}
    stocks = nv.get("stocks") or {}
    if not stocks:
        log("[dart] naver.json 없음 → 먼저 --naver")
        return
    store = H.jload(RAW / "dart.json", {}) or {}
    re_shared = H.jload(ROOT / "raw" / "realestate" / "cache.json", {}) or {}
    dart = H.Dart(key)
    cm = H.corp_codes(dart, sorted(stocks))
    log(f"[dart] 종목 {len(stocks)}곳, DART 고유번호 {sum(1 for c in stocks if c in cm)}곳")

    def cash_ratio(c):
        e = (store.get(c) or {}).get("a") or {}
        mc = stocks[c].get("mcap") or 0
        return ((e.get("cash") or 0) + (e.get("stfin") or 0)) / 1e8 / mc if mc else 0

    def is_cand(c):
        s = stocks[c]
        p = s.get("pbr")
        return p is None or p < 1.2 or cash_ratio(c) >= 0.4

    def prio(c):
        p = stocks[c].get("pbr")
        return p if p is not None and p > 0 else 0.5

    t0 = time.time()
    done_a = done_b = 0
    # B단계(후보: 오너·나이·공시·부동산)를 먼저 — PBR 낮은 순. 남은 몫(30%+)으로 A단계(전 종목 재무상태표)
    todo_b = [c for c in stocks if c in cm and is_cand(c) and
              (c in force_codes or age_days((store.get(c) or {}).get("b_at")) >= max_age)]
    todo_b.sort(key=lambda c: (c not in force_codes, prio(c)))
    log(f"[dart] B단계 대상 {len(todo_b)}곳 (후보 {sum(1 for c in stocks if c in cm and is_cand(c))}곳)")
    def b_one(c):
        if dart.calls >= budget * 0.7 or time.time() - t0 > minutes * 60 * 0.7 or dart.stop:
            return False
        corp = cm[c]
        e = dict(store.get(c) or {})
        yy, rc, rows = latest_fs(dart, corp, "OFS")
        if rows is None:
            return False
        if rows:
            b = parse_bs(rows) or {}
            b.update({"period": f"{yy}/{rc}", **parse_is(rows)})
            e["ofs"] = b
        fy = annual_ofs(dart, corp)
        if fy is None:
            return False
        e["ofs_fy"] = fy
        rl = report_lists(dart, corp)
        if rl is None:
            return False
        e["owners"] = rl
        ds = disclosures(dart, corp)
        if ds is None:
            return False
        e["disc"] = ds[:60]
        if c not in re_shared or not (re_shared.get(c) or {}).get("checked"):
            old = e.get("re") or {}
            if age_days(old.get("checked")) >= 90:
                r = realestate(dart, corp, re_shared)
                if r is not None:
                    r["checked"] = NOW.isoformat(timespec="seconds")
                    e["re"] = r
        e["b_at"] = NOW.isoformat(timespec="seconds")
        store[c] = e
        return True

    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for ok in ex.map(b_one, todo_b):
            if ok:
                done_b += 1
                if done_b % 50 == 0:
                    log(f"  B {done_b}/{len(todo_b)} (호출 {dart.calls}, {time.time() - t0:.0f}s)")
                    save(RAW / "dart.json", dict(store))
    if done_b < len(todo_b):
        log("[dart] B단계 몫(70%) 소진 또는 중단, 다음 실행에서 이어서")
    save(RAW / "dart.json", dict(store))
    # A단계: 재무상태표가 없거나 오래된 회사 전부(시가총액 작은 회사도) → B단계: 후보만, PBR 낮은 순
    todo_a = [c for c in stocks if c in cm and (c in force_codes or age_days((store.get(c) or {}).get("a_at")) >= max_age
                                                  or (store.get(c) or {}).get("v") != DART_V)]
    todo_a.sort(key=lambda c: (c not in force_codes, prio(c)))
    log(f"[dart] A단계 대상 {len(todo_a)}곳")
    def a_one(c):
        if dart.calls >= budget or time.time() - t0 > minutes * 60 or dart.stop:
            return False
        yy, rc, rows = latest_fs(dart, cm[c], "CFS")
        if rows is None:
            return False
        div = "CFS"
        if not rows:
            yy, rc, rows = latest_fs(dart, cm[c], "OFS")
            div = "OFS"
            if rows is None:
                return False
        e = dict(store.get(c) or {})
        e["v"] = DART_V
        e["a_at"] = NOW.isoformat(timespec="seconds")
        if rows:
            b = parse_bs(rows) or {}
            b.update({"period": f"{yy}/{rc}", "div": div, **parse_is(rows)})
            e["a"] = b
        else:
            e["a"] = {"none": True}
        store[c] = e
        return True

    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for ok in ex.map(a_one, todo_a):
            if ok:
                done_a += 1
                if done_a % 200 == 0:
                    log(f"  A {done_a}/{len(todo_a)} (호출 {dart.calls}, {time.time() - t0:.0f}s)")
                    save(RAW / "dart.json", dict(store))
    save(RAW / "dart.json", dict(store))

    save(RAW / "dart.json", dict(store))
    if dart.stop:
        log(f"[dart] 중단: {dart.stop}")
    log(f"[dart] A {done_a}곳 · B {done_b}곳 · 호출 {dart.calls}회 · {time.time() - t0:.0f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--naver", action="store_true")
    ap.add_argument("--dart", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--budget", type=int, default=8000)
    ap.add_argument("--minutes", type=float, default=150)
    ap.add_argument("--max-age", type=float, default=30)
    ap.add_argument("--codes", default="")
    a = ap.parse_args()
    if a.naver:
        run_naver(a.limit)
    if a.dart:
        run_dart(a.budget, a.minutes, {c.strip() for c in a.codes.split(",") if c.strip()}, a.max_age)


if __name__ == "__main__":
    main()
