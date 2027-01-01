#!/usr/bin/env python3
"""ETF 대시보드 수집 (GitHub Actions에서 실행 — 클라우드 세션에선 네이버·야후가 막혀 있음).

키를 쓰지 않는다(네이버·야후·stockanalysis 공개 페이지만). 로그에도 URL을 길게 찍지 않는다.

1) 국내 상장 ETF 전체 목록        finance.naver.com/api/sise/etfItemList.nhn       → raw/etf/list.json
2) ETF별 분석(기간 수익률·보수·기초지수·상장일·자산/국가/업종 비중·상위 10종목·자금 유입)
                                   m.stock.naver.com/api/stock/<코드>/etfAnalysis      → raw/etf/analysis.json
3) 상세 대상(순자산 상위)의 상장일부터 일봉 + 전체 구성종목(CU)
                                   api.finance.naver.com/siseJson.naver · navercomp.wisereport.co.kr
                                                                                       → docs/etf/data/d/<코드>.json
   (매일 전부 다시 쓰면 저장소가 커지므로 detail_refresh_days 일마다 순환 갱신; 화면은 오늘 가격을 목록에서 이어 붙임)
4) 국내 구성종목의 가격·기간 수익률(상승 이유 분해용)  m.stock.naver.com/api/stock/<코드>/integration → raw/etf/stocks.json
5) 관련 지표(환율·원자재·해외 지수) 주봉       query1.finance.yahoo.com              → docs/etf/data/indicators.json
6) 미국 상장 ETF: 야후 주봉·일봉 + stockanalysis 상위 보유 종목              → docs/etf/data/us.json, d/us_<티커>.json

받기에 실패한 항목은 이전 파일을 그대로 둔다. 표준 라이브러리만 사용.
사용: python scripts/etf/fetch.py [--only list,detail,stocks,ind,us] [--max N]
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CFG = json.loads((ROOT / "config" / "etf" / "config.json").read_text("utf-8"))
RAW = ROOT / "raw" / "etf"
OUT = ROOT / "docs" / "etf" / "data"
DET = OUT / "d"
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def log(*a):
    print("[etf]", *a, flush=True)


def get(url, params=None, ref=None, timeout=30, tries=3):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    h = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
    if ref:
        h["Referer"] = ref
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                b = r.read()
                ct = (r.headers.get("content-type") or "").lower()
                return b.decode("euc-kr" if "euc-kr" in ct else "utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            last = e
            if "404" in str(e):
                break
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{type(last).__name__}: {str(last)[:80]}")


def jget(url, **kw):
    return json.loads(get(url, **kw))


def load(p, default):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return default


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), "utf-8")


def now_str():
    return dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")


def pmap(fn, items, workers=4):
    out = {}
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn, it): it for it in items}
        for f in cf.as_completed(futs):
            try:
                out[futs[f]] = f.result()
            except Exception as e:  # noqa: BLE001
                out[futs[f]] = None
                log("실패", futs[f], str(e)[:80])
    return out


# ---------------------------------------------------------------- 1) 목록
def fetch_list():
    j = jget("https://finance.naver.com/api/sise/etfItemList.nhn",
             params={"etfType": 0, "targetColumn": "market_sum", "sortOrder": "desc"},
             ref="https://finance.naver.com/sise/etf.naver")
    L = j["result"]["etfItemList"]
    rows = [{"code": x["itemcode"], "name": x["itemname"], "tab": x.get("etfTabCode"), "price": x.get("nowVal"),
             "chg": x.get("changeRate"), "nav": x.get("nav"), "r3m": x.get("threeMonthEarnRate"),
             "vol": x.get("quant"), "amt": x.get("amonut"), "mcap": x.get("marketSum")} for x in L]
    save(RAW / "list.json", {"updated": now_str(), "rows": rows})
    log("목록", len(rows), "개")
    return rows


# ---------------------------------------------------------------- 2) 분석
PERIODS = {"D1": "d1", "W1": "w1", "M1": "m1", "M3": "m3", "M6": "m6", "YTD": "ytd", "Y1": "y1", "Y3": "y3", "Y5": "y5"}


def eok(v):
    """'1조 7,050억' / '-449억' → 억 단위 숫자."""
    if v is None:
        return None
    t = str(v).replace(",", "").replace(" ", "")
    neg = t.startswith("-")
    t = t.lstrip("+-")
    x = 0.0
    m = re.search(r"([\d.]+)조", t)
    if m:
        x += float(m.group(1)) * 10000
    m = re.search(r"([\d.]+)억", t)
    if m:
        x += float(m.group(1))
    if not re.search(r"[조억]", t):
        try:
            x = float(t) / 1e8
        except ValueError:
            return None
    return round(-x if neg else x)


def one_analysis(code):
    """저장소 용량을 줄이려고 화면·분석에 쓰는 값만 짧은 키로 남긴다."""
    j = jget(f"https://m.stock.naver.com/api/stock/{code}/etfAnalysis", ref="https://m.stock.naver.com/")
    fl = j.get("cumulativeNetInflowList") or {}
    pl = lambda k: [[x.get("detailTypeCode"), x.get("weight")] for x in (j.get(k) or []) if x.get("weight")]  # noqa: E731
    return {"sum": re.sub(r"<br\s*/?>", " ", j.get("etfSummary") or "")[:400], "listed": j.get("listedDate"),
            "issuer": j.get("issuerName"), "base": j.get("etfBaseIndex"), "fee": j.get("totalFee"),
            "te": j.get("chaseErrorRate"), "dev": j.get("deviationRate"),
            "ret": {PERIODS[x["periodTypeCode"]]: x.get("value") for x in j.get("returnPerformanceList") or []
                    if x.get("periodTypeCode") in PERIODS},
            "flow": {k: eok(fl.get(f"cumulativeNetInflow{k[1]}{k[0]}")) for k in ("m1", "m3", "m6", "y1")},
            "asset": pl("assetPortfolioList"), "country": pl("countryPortfolioList"), "sector": pl("sectorPortfolioList"),
            "div": (j.get("dividend") or {}).get("dividendYieldTtm")}


def fetch_analysis(rows):
    old = load(RAW / "analysis.json", {"items": {}})
    res = pmap(one_analysis, [r["code"] for r in rows], workers=5)
    ok = 0
    for c, v in res.items():
        if v:
            v["_at"] = TODAY.isoformat()
            old["items"][c] = v
            ok += 1
    old["items"] = {c: v for c, v in old["items"].items() if c in {r["code"] for r in rows}}
    old["updated"] = now_str()
    save(RAW / "analysis.json", old)
    log("분석", ok, "/", len(rows))


# ---------------------------------------------------------------- 3) 상세(일봉·구성종목)
def thin_hist(pts):
    """[(yyyymmdd, close)] → 최근 2년은 일봉, 그 이전은 주봉(그 주 마지막 거래일)."""
    if not pts:
        return []
    cut = (TODAY - dt.timedelta(days=730)).strftime("%Y%m%d")
    out, last_wk = [], None
    old = [p for p in pts if p[0] < cut]
    for i, p in enumerate(old):
        d = dt.date(int(p[0][:4]), int(p[0][4:6]), int(p[0][6:]))
        wk = d.isocalendar()[:2]
        nxt = old[i + 1] if i + 1 < len(old) else None
        nwk = dt.date(int(nxt[0][:4]), int(nxt[0][4:6]), int(nxt[0][6:])).isocalendar()[:2] if nxt else None
        if wk != nwk:
            out.append(p)
        last_wk = wk
    out += [p for p in pts if p[0] >= cut]
    return out


def naver_daily(code, start="19900101"):
    txt = get("https://api.finance.naver.com/siseJson.naver",
              params={"symbol": code, "requestType": "1", "startTime": start,
                      "endTime": TODAY.strftime("%Y%m%d"), "timeframe": "day"},
              ref="https://finance.naver.com/")
    pts = []
    for m in re.finditer(r'\["(\d{8})",\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)', txt):
        c = float(m.group(5))
        if c > 0:
            pts.append((m.group(1), c))
    return pts


def wise_cu(code):
    t = get("https://navercomp.wisereport.co.kr/v2/ETF/index.aspx", params={"cmp_cd": code},
            ref="https://finance.naver.com/")
    m = re.search(r"var CU_data = (\{.*?\});\s*\n", t) or re.search(r"var CU_data = (\{.*?\});", t)
    if not m:
        return None, None
    g = json.loads(m.group(1)).get("grid_data") or []
    rows, date = [], None
    for x in g:
        date = date or x.get("TRD_DT")
        rows.append([x.get("STK_NM_KOR"), x.get("AGMT_STK_CNT"), x.get("ETF_WEIGHT")])
    return rows, date


def one_detail(code):
    pts = naver_daily(code)
    cu, cud = None, None
    try:
        cu, cud = wise_cu(code)
    except Exception as e:  # noqa: BLE001
        log("구성종목 실패", code, str(e)[:60])
    old = load(DET / f"{code}.json", {})
    hist = thin_hist(pts) if pts else old.get("h")
    return {"code": code, "at": TODAY.isoformat(), "h": hist, "cu": cu if cu else old.get("cu"),
            "cu_date": cud or old.get("cu_date")}


def pick_detail(rows):
    th, mx = CFG["detail_min_mcap_eok"], CFG["detail_max"]
    pick = [r["code"] for r in rows if (r.get("mcap") or 0) >= th][:mx]
    return pick


def fetch_detail(rows, limit=None):
    pick = pick_detail(rows)
    stale = []
    for c in pick:
        d = load(DET / f"{c}.json", None)
        age = 999 if not d else (TODAY - dt.date.fromisoformat(d.get("at", "2000-01-01"))).days
        if age >= CFG["detail_refresh_days"]:
            stale.append((age, c))
    stale.sort(reverse=True)
    # 하루에 전체의 1/detail_refresh_days 정도만(처음엔 전부) — 저장소 용량 관리
    per_day = max(60, len(pick) // max(1, CFG["detail_refresh_days"] - 1))
    never = [c for a, c in stale if a == 999]
    todo = never + [c for a, c in stale if a != 999][:max(0, per_day - len(never))]
    if limit:
        todo = todo[:limit]
    log("상세 대상", len(pick), "· 오늘 갱신", len(todo))
    res = pmap(one_detail, todo, workers=3)
    n = 0
    for c, v in res.items():
        if v and v.get("h"):
            save(DET / f"{c}.json", v)
            n += 1
    # 상세 대상에서 빠진(순자산 감소) 파일은 지운다
    keep = set(pick) | {f"us_{u['sym']}" for u in CFG["us"]}
    for p in DET.glob("*.json"):
        if p.stem not in keep:
            p.unlink()
    log("상세 저장", n)


# ---------------------------------------------------------------- 4) 국내 구성종목 시세·수익률
def krx_names():
    """네이버 시가총액 목록으로 종목명→코드 (구성종목 이름을 코드로 바꾸는 데 씀)."""
    out = {}
    for mk in ("KOSPI", "KOSDAQ"):
        page = 1
        while page < 60:
            j = jget(f"https://m.stock.naver.com/api/stocks/marketValue/{mk}", params={"page": page, "pageSize": 100})
            st = j.get("stocks") or []
            for x in st:
                if x.get("stockEndType") == "stock":
                    out[x["stockName"]] = x["itemCode"]
            if len(st) < 100:
                break
            page += 1
    return out


def one_stock(code):
    """구성종목 1년 남짓 일봉 → 현재가·1/3/6/12개월 수익률 (네이버 종목 API엔 기간 수익률이 ETF만 있음)."""
    pts = naver_daily(code, start=(TODAY - dt.timedelta(days=400)).strftime("%Y%m%d"))
    if not pts:
        return None
    return {"p": pts[-1][1], "d": pts[-1][0], "m1": ret_from(pts, 30), "m3": ret_from(pts, 91),
            "m6": ret_from(pts, 182), "y1": ret_from(pts, 365)}


def fetch_stocks():
    names = {}
    try:
        names = krx_names()
        log("종목명", len(names))
    except Exception as e:  # noqa: BLE001
        log("종목명 목록 실패", str(e)[:60])
    old = load(RAW / "stocks.json", {"names": {}, "q": {}})
    if names:
        old["names"] = names
    names = old["names"]
    need = set()
    for p in DET.glob("*.json"):
        if p.stem.startswith("us_"):
            continue
        d = load(p, {})
        for row in (d.get("cu") or [])[:15]:
            if row and row[0] in names:
                need.add(names[row[0]])
    res = pmap(one_stock, sorted(need), workers=5)
    q = {c: v for c, v in res.items() if v}
    old["q"] = {**{c: v for c, v in old.get("q", {}).items() if c in need}, **q}
    old["updated"] = now_str()
    save(RAW / "stocks.json", old)
    log("구성종목 시세", len(q), "/", len(need))


# ---------------------------------------------------------------- 4b) ETF 종목 뉴스(네이버 종목뉴스, ETF 코드)
def one_news(code):
    d = jget(f"https://m.stock.naver.com/api/news/stock/{code}", params={"pageSize": 10, "page": 1})
    groups = d if isinstance(d, list) else (d or {}).get("items") or []
    out = []
    for g in groups:
        for it in (g.get("items") if isinstance(g, dict) and "items" in g else [g]):
            if not isinstance(it, dict) or not it.get("title"):
                continue
            ts = str(it.get("datetime") or "")
            oid, aid = it.get("officeId"), it.get("articleId")
            title = re.sub(r"<[^>]+>", "", it.get("titleFull") or it["title"])
            for a, b in (("&quot;", '"'), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#39;", "'")):
                title = title.replace(a, b)
            out.append({"date": f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if len(ts) >= 8 else "", "title": title.strip(),
                        "office": it.get("officeName") or "",
                        "url": f"https://n.news.naver.com/mnews/article/{oid}/{aid}" if oid and aid else "",
                        "summary": re.sub(r"<[^>]+>", "", it.get("body") or "")[:140].strip()})
    return out[:10]


def fetch_news(rows):
    pick = pick_detail(rows)
    res = pmap(one_news, pick, workers=5)
    old = load(RAW / "news.json", {"items": {}})
    for c, v in res.items():
        if v is not None:
            old["items"][c] = v
    old["items"] = {c: v for c, v in old["items"].items() if c in set(pick)}
    old["updated"] = now_str()
    save(RAW / "news.json", old)
    log("ETF 뉴스", sum(1 for v in res.values() if v), "/", len(pick))


# ---------------------------------------------------------------- 5) 지표
def yahoo(sym, rng="max", itv="1wk"):
    # range=max 는 야후가 간격을 3개월로 바꿔 버려서, 기간을 날짜로 준다
    if rng == "max":
        prm = {"period1": 946684800, "period2": int(time.time()), "interval": itv}
    else:
        prm = {"range": rng, "interval": itv}
    j = jget(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}",
             params={**prm, "includeAdjustedClose": "true"})
    r = j["chart"]["result"][0]
    ts = r.get("timestamp") or []
    q = r["indicators"]
    cl = (q.get("adjclose") or [{}])[0].get("adjclose") or q["quote"][0].get("close") or []
    out = []
    for t, c in zip(ts, cl):
        if c is None:
            continue
        out.append((dt.datetime.fromtimestamp(t, KST).strftime("%Y%m%d"), round(float(c), 4)))
    # 같은 날짜 중복 제거(마지막 값)
    dd = {}
    for d, c in out:
        dd[d] = c
    return sorted(dd.items())


def fetch_indicators():
    old = load(OUT / "indicators.json", {"series": {}})
    syms = list(CFG["indicators"])
    res = pmap(lambda s: yahoo(s, "max", "1wk"), syms, workers=4)
    ok = 0
    for s, v in res.items():
        if v and len(v) > 10:
            v = [p for p in v if p[0] >= "20000101"]
            old["series"][s] = {"name": CFG["indicators"][s], "t": [p[0] for p in v], "c": [p[1] for p in v]}
            ok += 1
    old["updated"] = now_str()
    save(OUT / "indicators.json", old)
    log("지표", ok, "/", len(syms))


# ---------------------------------------------------------------- 6) 미국 ETF
def sa_holdings(sym):
    t = get(f"https://stockanalysis.com/etf/{sym.lower()}/holdings/")
    out = []
    for m in re.finditer(r'\{no:(\d+),s:"([^"]*)",n:"([^"]*)",(?:as:"[^"]*",)?holdingWeight:([\d.]+)', t):
        out.append([m.group(3), m.group(2).lstrip("$").split("/")[-1], float(m.group(4))])
    meta = {}
    for k in ("expenseRatio", "aum", "holdings", "inceptionDate"):
        m = re.search(k + r':"?([^",}]*)', t)
        if m:
            meta[k] = m.group(1)
    return out[:50], meta


def ret_from(pts, days):
    if not pts:
        return None
    last_d = dt.date(int(pts[-1][0][:4]), int(pts[-1][0][4:6]), int(pts[-1][0][6:]))
    tgt = (last_d - dt.timedelta(days=days)).strftime("%Y%m%d")
    base = None
    for d, c in pts:
        if d <= tgt:
            base = c
        else:
            break
    if not base:
        return None
    return round((pts[-1][1] / base - 1) * 100, 2)


def one_us(u):
    sym = u["sym"]
    wk = yahoo(sym, "max", "1wk")
    dy = yahoo(sym, "2y", "1d")
    cut = (TODAY - dt.timedelta(days=730)).strftime("%Y%m%d")
    hist = [p for p in wk if p[0] < cut] + dy
    hold, meta = [], {}
    try:
        hold, meta = sa_holdings(sym)
    except Exception as e:  # noqa: BLE001
        log("보유종목 실패", sym, str(e)[:60])
    old = load(DET / f"us_{sym}.json", {})
    det = {"code": f"us_{sym}", "at": TODAY.isoformat(), "h": hist, "hold": hold or old.get("hold"), "meta": meta or old.get("meta")}
    save(DET / f"us_{sym}.json", det)
    ytd_base = None
    for d, c in dy:
        if d < f"{TODAY.year}0101":
            ytd_base = c
    row = {"code": f"us_{sym}", "sym": sym, "name": u["name"], "cat": u["cat"], "price": dy[-1][1] if dy else None,
           "first": hist[0][0] if hist else None,
           "ret": {"w1": ret_from(dy, 7), "m1": ret_from(dy, 30), "m3": ret_from(dy, 91), "m6": ret_from(dy, 182),
                   "y1": ret_from(dy, 365), "y3": ret_from(wk, 365 * 3), "y5": ret_from(wk, 365 * 5),
                   "ytd": round((dy[-1][1] / ytd_base - 1) * 100, 2) if ytd_base and dy else None},
           "meta": meta or old.get("meta")}
    return row


def fetch_us():
    old = load(OUT / "us.json", {"rows": []})
    res = pmap(lambda sym: one_us(next(u for u in CFG["us"] if u["sym"] == sym)), [u["sym"] for u in CFG["us"]], workers=3)
    rows = {r["code"]: r for r in old.get("rows", [])}
    for u, v in res.items():
        if v:
            rows[v["code"]] = v
    save(OUT / "us.json", {"updated": now_str(), "rows": list(rows.values())})
    log("미국 ETF", sum(1 for v in res.values() if v), "/", len(CFG["us"]))


def main():
    only = None
    lim = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    if "--max" in sys.argv:
        lim = int(sys.argv[sys.argv.index("--max") + 1])
    want = lambda k: only is None or k in only  # noqa: E731
    rows = load(RAW / "list.json", {}).get("rows") or []
    if want("list"):
        try:
            rows = fetch_list()
            fetch_analysis(rows)
        except Exception as e:  # noqa: BLE001
            log("목록·분석 실패", str(e)[:80])
    if want("detail") and rows:
        try:
            fetch_detail(rows, lim)
        except Exception as e:  # noqa: BLE001
            log("상세 실패", str(e)[:80])
    if want("news") and rows:
        try:
            fetch_news(rows)
        except Exception as e:  # noqa: BLE001
            log("뉴스 실패", str(e)[:80])
    for k, fn in (("stocks", fetch_stocks), ("ind", fetch_indicators), ("us", fetch_us)):
        if want(k):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                log(k, "실패", str(e)[:80])


if __name__ == "__main__":
    main()
