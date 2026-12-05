"""임시: Actions에서 ETF 데이터 출처 접속 확인 (키 사용 안 함)."""
import re, urllib.request, urllib.parse, sys
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
def get(url, data=None, ref=None):
    h = {"User-Agent": UA}
    if ref: h["Referer"] = ref
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=30)
        b = r.read(); ct = r.headers.get("content-type", "")
        enc = "euc-kr" if "euc-kr" in ct.lower() else "utf-8"
        return r.status, b.decode(enc, "ignore")
    except Exception as e:
        return "ERR", str(e)[:200]
def show(name, url, data=None, ref=None, grep=None, n=700):
    s, t = get(url, data, ref)
    print(f"\n===== {name} status={s} len={len(t)}")
    print(t[:n].replace("\n", " "))
    if grep:
        for g in grep:
            for m in list(re.finditer(g, t))[:3]:
                print(f"--[{g}]@{m.start()}:", t[max(0, m.start()-200):m.start()+900].replace("\n", " "))
show("naver etf list", "https://finance.naver.com/api/sise/etfItemList.nhn?etfType=0&targetColumn=market_sum&sortOrder=desc", n=1500)
show("naver main", "https://finance.naver.com/item/main.naver?code=069500", grep=["구성종목", "기초지수", "총보수"], n=200)
show("naver main 2", "https://finance.naver.com/item/main.naver?code=360750", grep=["구성종목"], n=100)
show("m integration", "https://m.stock.naver.com/api/stock/069500/integration", n=3000)
for p in ["etfAnalysis", "etf/analysis", "etfComponent", "etfPortfolio"]:
    show("m "+p, f"https://m.stock.naver.com/api/stock/069500/{p}", n=800)
show("m etf basic", "https://m.stock.naver.com/api/etf/069500/basic", n=800)
show("wisereport", "https://navercomp.wisereport.co.kr/v2/ETF/index.aspx?cmp_cd=069500", grep=["구성", "\\.aspx", "ajax", "url:"], n=300)
show("siseJson day", "https://api.finance.naver.com/siseJson.naver?symbol=360750&requestType=1&startTime=20000101&endTime=20261231&timeframe=day", ref="https://finance.naver.com/", n=300)
show("yahoo", "https://query1.finance.yahoo.com/v8/finance/chart/360750.KS?range=max&interval=1wk", n=300)
d = urllib.parse.urlencode({"bld": "dbms/MDC/STAT/standard/MDCSTAT05001", "locale": "ko_KR", "trdDd": "20261204", "isuCd": "KR7069500007", "share": "1", "money": "1"}).encode()
show("krx pdf", "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd", data=d, ref="https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd", n=800)
show("stockanalysis", "https://stockanalysis.com/etf/spy/holdings/", grep=["NVDA"], n=200)
show("yahoo qs", "https://query2.finance.yahoo.com/v10/finance/quoteSummary/SPY?modules=topHoldings", n=500)
show("naver news search", "https://search.naver.com/search.naver?where=news&query=%EB%B0%98%EB%8F%84%EC%B2%B4+ETF", n=200)
