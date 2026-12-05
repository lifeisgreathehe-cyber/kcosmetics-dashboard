"""임시: Actions에서 ETF 데이터 출처 응답 전문 확인 (키 사용 안 함)."""
import urllib.request
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
def get(url, ref=None):
    h = {"User-Agent": UA}
    if ref: h["Referer"] = ref
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30)
        b = r.read(); ct = r.headers.get("content-type", "")
        return r.status, b.decode("euc-kr" if "euc-kr" in ct.lower() else "utf-8", "ignore")
    except Exception as e:
        return "ERR", str(e)[:200]
for name, url in [("etfAnalysis", "https://m.stock.naver.com/api/stock/360750/etfAnalysis"),
                  ("wise", "https://navercomp.wisereport.co.kr/v2/ETF/index.aspx?cmp_cd=360750"),
                  ("sa", "https://stockanalysis.com/etf/spy/holdings/")]:
    s, t = get(url)
    print(f"#####BEGIN {name} {s} {len(t)}")
    print(t[:120000])
    print(f"#####END {name}")
