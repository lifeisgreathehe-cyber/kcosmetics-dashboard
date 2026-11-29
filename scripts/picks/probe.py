"""데이터 소스 점검(Actions에서 실행) — 어떤 사이트가 해외 IP에서 열리는지 확인용."""
import json, urllib.request, urllib.parse, time

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"

def get(url, data=None, ref="https://finance.naver.com/", enc=None):
    t = time.time()
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                     headers={"User-Agent": UA, "Referer": ref})
        with urllib.request.urlopen(req, timeout=20) as r:
            b = r.read()
        s = b.decode(enc or "utf-8", "replace")
        print(f"OK {r.status} {len(b)}B {time.time()-t:.2f}s {url[:90]}\n   {s[:600]!r}\n", flush=True)
        return s
    except Exception as e:
        print(f"FAIL {url[:90]} {e}\n", flush=True)

get("https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=5")
get("https://m.stock.naver.com/api/stocks/marketValue/KOSDAQ?page=1&pageSize=5")
get("https://m.stock.naver.com/api/stock/005930/trend?pageSize=5")
get("https://m.stock.naver.com/api/stock/005930/trend?pageSize=60&bizdate=20250102")
get("https://m.stock.naver.com/api/stock/005930/basic")
get("https://m.stock.naver.com/api/stock/005930/finance/quarter")
get("https://finance.naver.com/item/frgn.naver?code=005930&page=1", enc="euc-kr")
get("https://finance.naver.com/sise/management.naver", enc="euc-kr")
get("https://finance.naver.com/sise/trading_halt.naver", enc="euc-kr")
get("https://finance.naver.com/sise/sise_market_sum.naver?sosok=0&page=1", enc="euc-kr")
get("https://fchart.stock.naver.com/sise.nhn?symbol=005930&timeframe=day&count=5&requestType=0", enc="euc-kr")
get("https://fchart.stock.naver.com/siseJson.nhn?symbol=005930&requestType=1&startTime=20200101&endTime=20200110&timeframe=day")
KRX = "http://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
REF = "http://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201"
get(KRX, {"bld": "dbms/MDC/STAT/standard/MDCSTAT01501", "mktId": "STK", "trdDd": "20251126"}, ref=REF)
get(KRX, {"bld": "dbms/MDC/STAT/standard/MDCSTAT02401", "mktId": "STK", "invstTpCd": "9000", "strtDd": "20251126", "endDd": "20251126"}, ref=REF)
get("https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13", enc="euc-kr")
get("https://comp.fnguide.com/SVO2/ASP/SVD_Main.asp?pGB=1&gicode=A005930")
get("https://comp.fnguide.com/SVO2/json/data/01_06/01_A005930_A_D.json")
get("https://query1.finance.yahoo.com/v8/finance/chart/005930.KS?interval=1d&range=5d")
get("https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo?numOfRows=1&resultType=json")
