"""전 종목(코스피·코스닥) 일봉·외국인/기관 순매수·실적·컨센서스 수집 — 네이버 금융(토큰 불필요).

GitHub Actions(해외 IP)에서도 열리는 주소만 쓴다(2026-11-29 점검: KRX 정보데이터시스템·KIND는 막힘).
  목록   m.stock.naver.com/api/stocks/marketValue/{KOSPI|KOSDAQ}  (stockEndType=stock만)
  관리   m.stock.naver.com/api/stocks/management/{KOSPI|KOSDAQ}
  일봉   fchart.stock.naver.com/siseJson.nhn (수정주가 OHLCV)
  수급   m.stock.naver.com/api/stock/{code}/trend?pageSize=60&bizdate=…  (외국인·기관 순매수 수량)
  실적   m.stock.naver.com/api/stock/{code}/finance/{quarter|annual}  (EPS·ROE·영업이익 + 컨센서스)
  지표   m.stock.naver.com/api/stock/{code}/integration  (PER·PBR·추정 EPS·업종 코드)

사용: python scripts/picks/fetch.py --out /tmp/picks_raw.json [--days 400] [--flow-days 180] [--limit N] [--min-mcap 1000]
출력(JSON): {"asof", "universe":[...], "excluded":{...}, "stocks":{code:{d,o,h,l,c,v,fq,iq,fin,ind}}}
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
import threading
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Referer": "https://m.stock.naver.com/"}
KST = dt.timezone(dt.timedelta(hours=9))
_lock = threading.Lock()
_stats = {"req": 0, "fail": 0}


def get(url, as_json=True, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                b = r.read()
            with _lock:
                _stats["req"] += 1
            s = b.decode("utf-8", "replace")
            return json.loads(s) if as_json else s
        except Exception:  # noqa: BLE001
            time.sleep(0.8 * (i + 1))
    with _lock:
        _stats["fail"] += 1
    return None


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").replace("+", "").replace("%", "").replace("배", "").replace("원", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


# ---------- 종목 목록 ----------
def market_list(kind, market):
    out, page = [], 1
    while True:
        j = get(f"https://m.stock.naver.com/api/stocks/{kind}/{market}?page={page}&pageSize=100")
        if not j or not j.get("stocks"):
            break
        out += j["stocks"]
        if len(out) >= (j.get("totalCount") or 0) or len(j["stocks"]) < 100:
            break
        page += 1
    return out


def universe(min_mcap_eok):
    mgmt = set()
    for m in ("KOSPI", "KOSDAQ"):
        mgmt |= {x["itemCode"] for x in market_list("management", m)}
    U, ex = [], {"관리종목": 0, "우선주": 0, "ETF·ETN": 0, "스팩": 0, "거래정지": 0, "리츠·인프라": 0, "시총미달": 0}
    for m in ("KOSPI", "KOSDAQ"):
        for x in market_list("marketValue", m):
            code, name = x["itemCode"], x["stockName"]
            if x.get("stockEndType") != "stock":
                ex["ETF·ETN"] += 1
                continue
            if code in mgmt:
                ex["관리종목"] += 1
                continue
            if not code.endswith("0") or re.search(r"\d?우[A-C]?$|\(전환\)$", name):
                ex["우선주"] += 1
                continue
            if "스팩" in name or re.search(r"기업인수목적", name):
                ex["스팩"] += 1
                continue
            if ((x.get("tradeStopType") or {}).get("name") == "HALTED") or x.get("tradableStatus") == "halt":
                ex["거래정지"] += 1
                continue
            if re.search(r"리츠|REIT|인프라|선박투자|맥쿼리", name):
                ex["리츠·인프라"] += 1
                continue
            close = num(x.get("closePriceRaw") or x.get("closePrice"))
            mv = num(x.get("marketValueRaw"))  # 원
            if not close or not mv:
                continue
            mcap_eok = mv / 1e8
            if mcap_eok < min_mcap_eok:
                ex["시총미달"] += 1
                continue
            U.append({"code": code, "name": name, "market": m, "close": close,
                      "mcap": round(mv / 1e6), "shares": round(mv / close)})
    return U, ex


# ---------- 종목별 ----------
def ohlcv(code, start):
    end = dt.datetime.now(KST).strftime("%Y%m%d")
    s = get(f"https://fchart.stock.naver.com/siseJson.nhn?symbol={code}&requestType=1&startTime={start}&endTime={end}&timeframe=day", as_json=False)
    if not s:
        return None
    rows = re.findall(r'\["(\d{8})",\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)', s)
    if not rows:
        return None
    d = [f"{r[0][:4]}-{r[0][4:6]}-{r[0][6:]}" for r in rows]
    cols = list(zip(*[[float(v) for v in r[1:]] for r in rows]))
    return {"d": d, "o": cols[0], "h": cols[1], "l": cols[2], "c": cols[3], "v": cols[4]}


def index_series(sym, days):
    """코스피·코스닥 종가 {date: close}. 네이버가 안 되면 야후(^KS11·^KQ11)."""
    p = ohlcv(sym, (dt.datetime.now(KST) - dt.timedelta(days=days)).strftime("%Y%m%d"))
    if p and len(p["d"]) > 5:
        return dict(zip(p["d"], p["c"]))
    y = {"KOSPI": "%5EKS11", "KOSDAQ": "%5EKQ11"}[sym]
    now = int(time.time())
    j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{y}?period1={now - days * 86400}&period2={now}&interval=1d")
    try:
        r = j["chart"]["result"][0]
        cl = r["indicators"]["quote"][0]["close"]
        return {dt.datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d"): c for ts, c in zip(r["timestamp"], cl) if c}
    except Exception:  # noqa: BLE001
        return {}


def flows(code, days):
    """외국인·기관 순매수 수량 {date: (fq, iq)} 최근 days 거래일."""
    out, biz = {}, None
    for _ in range(days // 60 + 2):
        url = f"https://m.stock.naver.com/api/stock/{code}/trend?pageSize=60" + (f"&bizdate={biz}" if biz else "")
        j = get(url)
        if not j:
            break
        for r in j:
            b = r.get("bizdate")
            if b:
                out[f"{b[:4]}-{b[4:6]}-{b[6:]}"] = (num(r.get("foreignerPureBuyQuant")) or 0.0, num(r.get("organPureBuyQuant")) or 0.0)
        if len(j) < 60 or len(out) >= days:
            break
        oldest = min(r["bizdate"] for r in j if r.get("bizdate"))
        if biz == oldest:
            break
        biz = oldest
    return out


def fin_table(j):
    """네이버 재무 JSON → [(key, is_cns, {row: value})] 오래된 것부터."""
    fi = (j or {}).get("financeInfo") or {}
    cols = []
    for t in fi.get("trTitleList") or []:
        key = t.get("key")
        vals = {}
        for r in fi.get("rowList") or []:
            v = num(((r.get("columns") or {}).get(key) or {}).get("value"))
            if v is not None:
                vals[r.get("title", "")] = v
        cols.append((key, t.get("isConsensus") == "Y", vals))
    return cols


def fundamentals(code):
    q = fin_table(get(f"https://m.stock.naver.com/api/stock/{code}/finance/quarter"))
    aj = get(f"https://m.stock.naver.com/api/stock/{code}/finance/annual") or {}
    a = fin_table(aj)
    i = get(f"https://m.stock.naver.com/api/stock/{code}/integration") or {}
    ti = {t.get("code"): t for t in i.get("totalInfos") or []}
    pick = lambda cols, row: [(k, v.get(row)) for k, c, v in cols if not c]  # noqa: E731
    cns = lambda cols, row: [(k, v.get(row)) for k, c, v in cols if c]  # noqa: E731
    f = {
        "q_keys": [k for k, c, _ in q if not c],
        "eps_q": [v for _, v in pick(q, "EPS")],
        "op_q": [v for _, v in pick(q, "영업이익")],
        "rev_q": [v for _, v in pick(q, "매출액")],
        "roe_q": next((v for _, v in reversed(pick(q, "ROE")) if v is not None), None),
        "y_keys": [k for k, c, _ in a if not c],
        "eps_y": [v for _, v in pick(a, "EPS")],
        "op_y": [v for _, v in pick(a, "영업이익")],
        "roe_y": [v for _, v in pick(a, "ROE")],
        "cns_y": [(k, v) for k, v in cns(a, "EPS")],
        "cns_op_y": [(k, v) for k, v in cns(a, "영업이익")],
        "cns_q": [(k, v) for k, v in cns(q, "영업이익")],
        "per": num((ti.get("per") or {}).get("value")),
        "pbr": num((ti.get("pbr") or {}).get("value")),
        "eps": num((ti.get("eps") or {}).get("value")),
        "cns_eps": num((ti.get("cnsEps") or {}).get("value")),
        "cns_per": num((ti.get("cnsPer") or {}).get("value")),
        "div_yield": num((ti.get("dividendYieldRatio") or {}).get("value")),
        "ind_code": i.get("industryCode"),
        "peers": [x.get("itemCode") for x in (i.get("industryCompareInfo") or [])][:6],
        "summary": None,
    }
    cs = aj.get("corporationSummary") or {}
    f["summary"] = " ".join(v for k, v in sorted(cs.items()) if isinstance(v, str) and v)[:400] or None
    return f


def one(u, start, flow_days, with_fin):
    code = u["code"]
    p = ohlcv(code, start)
    if not p or len(p["d"]) < 30:
        return code, None
    fl = flows(code, flow_days)
    p["fq"] = [fl.get(d, (0.0, 0.0))[0] for d in p["d"]]
    p["iq"] = [fl.get(d, (0.0, 0.0))[1] for d in p["d"]]
    p["flow_from"] = min(fl) if fl else None
    if with_fin:
        p["fin"] = fundamentals(code)
    return code, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", type=int, default=420, help="일봉 달력일 수")
    ap.add_argument("--flow-days", type=int, default=180, help="수급 거래일 수")
    ap.add_argument("--min-mcap", type=float, default=1000, help="억원")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-fin", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--index-days", type=int, default=40, help="코스피·코스닥 지수 달력일 수")
    a = ap.parse_args()
    t0 = time.time()
    U, ex = universe(a.min_mcap)
    U.sort(key=lambda x: -x["mcap"])
    if a.limit:
        U = U[: a.limit]
    print(f"[picks] 대상 {len(U)}종목, 제외 {ex}", flush=True)
    start = (dt.datetime.now(KST) - dt.timedelta(days=a.days)).strftime("%Y%m%d")
    stocks = {}
    with cf.ThreadPoolExecutor(a.workers) as ex_:
        futs = [ex_.submit(one, u, start, a.flow_days, not a.no_fin) for u in U]
        for n, f in enumerate(cf.as_completed(futs)):
            code, p = f.result()
            if p:
                stocks[code] = p
            if n % 200 == 0:
                print(f"  {n}/{len(U)} {time.time()-t0:.0f}s 요청 {_stats}", flush=True)
    # 벤치마크 지수(코스피·코스닥)와, 지난 추천 종목 중 오늘 대상에서 빠진 종목의 종가(추천 성과 추적용)
    index = {}
    for sym in ("KOSPI", "KOSDAQ"):
        index[sym] = index_series(sym, a.index_days)
        print(f"  지수 {sym} {len(index[sym])}일", flush=True)
    extra = {}
    try:
        H = json.loads((Path(__file__).resolve().parents[2] / "raw" / "picks" / "history.json").read_text("utf-8"))
        want = {row[0] for d in H.get("days", {}).values() for row in d.get("best", [])} - set(stocks)
        for code in sorted(want):
            p = ohlcv(code, (dt.datetime.now(KST) - dt.timedelta(days=10)).strftime("%Y%m%d"))
            if p:
                extra[code] = p["c"][-1]
    except Exception as e:  # noqa: BLE001
        print("추천 이력 종가 수집 실패:", e)
    out = {"asof": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "universe": U, "excluded": ex, "stocks": stocks,
           "index": index, "extra_close": extra}
    with open(a.out, "w", encoding="utf-8") as fp:
        json.dump(out, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"[picks] 수집 {len(stocks)}/{len(U)} {time.time()-t0:.0f}s {_stats}", flush=True)
    if len(stocks) < len(U) * 0.8:
        sys.exit("수집 실패가 많아요(네이버 응답 확인 필요)")


if __name__ == "__main__":
    main()
