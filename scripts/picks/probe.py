"""데이터 소스 점검(Actions에서 실행) — 어떤 사이트가 해외 IP에서 열리는지 확인용."""
import json, urllib.request, urllib.parse, time, re

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"

def get(url, data=None, ref="https://m.stock.naver.com/", enc=None, n=600, full=False):
    t = time.time()
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                     headers={"User-Agent": UA, "Referer": ref})
        with urllib.request.urlopen(req, timeout=20) as r:
            b = r.read()
        s = b.decode(enc or "utf-8", "replace")
        print(f"OK {r.status} {len(b)}B {time.time()-t:.2f}s {url[:110]}\n   {s if full else s[:n]}\n", flush=True)
        return s
    except Exception as e:
        print(f"FAIL {url[:110]} {e}\n", flush=True)

s = get("https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=100", n=200)
j = json.loads(s); print("totalCount", j.get("totalCount"), "keys", list(j)); print(json.dumps(j["stocks"][0], ensure_ascii=False))
print(sorted({x.get("stockEndType") for x in j["stocks"]}))
s = get("https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=1000", n=100)
if s: print("n", len(json.loads(s)["stocks"]))
get("https://m.stock.naver.com/api/stock/005930/basic", full=True)
get("https://m.stock.naver.com/api/stock/005930/integration", n=6000)
get("https://m.stock.naver.com/api/stock/005930/finance/annual", n=4000)
s = get("https://m.stock.naver.com/api/stock/005930/trend?pageSize=200&bizdate=20250102", n=100)
if s: print("trend n", len(json.loads(s)))
s = get("https://m.stock.naver.com/api/stock/000250/trend?pageSize=100", n=100)
if s: print("trend kosdaq n", len(json.loads(s)))
s = get("https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13", enc="euc-kr", n=10)
if s:
    rows = re.findall(r"<tr>(.*?)</tr>", s, re.S)
    print(len(rows)); print(rows[1][:800])
# 관리종목·거래정지 (KIND)
for u in ["https://kind.krx.co.kr/investwarn/adminissue.do?method=searchAdminIssueSub&currentPageSize=500&pageIndex=1&marketType=",
          "https://kind.krx.co.kr/investwarn/tradinghaltissue.do?method=searchTradingHaltIssueSub&currentPageSize=500&pageIndex=1",
          "https://kind.krx.co.kr/investwarn/undisclosure.do?method=searchUnfaithfulDisclosureSub&currentPageSize=500&pageIndex=1"]:
    get(u, data={"x": "1"}, ref="https://kind.krx.co.kr/", n=1500)
get("https://m.stock.naver.com/api/stocks/management/KOSPI?page=1&pageSize=5", n=1500)
get("https://m.stock.naver.com/api/stocks/tradeStop/KOSPI?page=1&pageSize=5", n=1500)
s = get("https://fchart.stock.naver.com/siseJson.nhn?symbol=005930&requestType=1&startTime=20221101&endTime=20261128&timeframe=day", n=100)
if s: print("rows", s.count("\n["))
