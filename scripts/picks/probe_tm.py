"""타임머신용 과거 데이터 점검(Actions): 수급 2020년, OpenDART 다중회사 재무, KIND 상장폐지 목록, 폐지 종목 일봉."""
import json, os, re, urllib.request, urllib.parse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def get(url, data=None, ref="https://m.stock.naver.com/", enc="utf-8", n=500):
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                     headers={"User-Agent": UA, "Referer": ref})
        with urllib.request.urlopen(req, timeout=30) as r:
            s = r.read().decode(enc, "replace")
        print("OK", url[:100].replace(os.environ.get("DART_API_KEY", "@@"), "KEY"), len(s), "\n  ", s[:n].replace("\n", " "), flush=True)
        return s
    except Exception as e:
        print("FAIL", url[:100].replace(os.environ.get("DART_API_KEY", "@@"), "KEY"), e, flush=True)


get("https://m.stock.naver.com/api/stock/005930/trend?pageSize=60&bizdate=20200605", n=300)
get("https://m.stock.naver.com/api/stock/035720/trend?pageSize=60&bizdate=20190110", n=300)
k = os.environ.get("DART_API_KEY", "")
if k:
    get(f"https://opendart.fss.or.kr/api/fnlttMultiAcnt.json?crtfc_key={k}&corp_code=00126380,00164779&bsns_year=2020&reprt_code=11013", n=900)
    get(f"https://opendart.fss.or.kr/api/list.json?crtfc_key={k}&corp_code=00126380&bgn_de=20200101&end_de=20201231&pblntf_ty=A&page_count=5", n=900)
else:
    print("DART_API_KEY 없음")
for u, d in [("https://kind.krx.co.kr/investwarn/delcompany.do", {"method": "searchDelCompanySub", "currentPageSize": "20", "pageIndex": "1", "marketType": "", "fromDate": "2020-01-01", "toDate": "2026-11-29"}),
             ("https://kind.krx.co.kr/investwarn/delcompany.do?method=searchDelCompanyMain", None),
             ("https://kind.krx.co.kr/corpgeneral/corpList.do", {"method": "download", "searchType": "13"})]:
    s = get(u, data=d, ref="https://kind.krx.co.kr/investwarn/delcompany.do?method=searchDelCompanyMain", enc="utf-8", n=300)
    if s:
        codes = re.findall(r"\b(\d{6})\b", s)
        print("   codes", codes[:20])
for code in ("003620", "036630", "000040", "065950", "079980"):
    get(f"https://fchart.stock.naver.com/siseJson.nhn?symbol={code}&requestType=1&startTime=20200101&endTime=20261128&timeframe=day", n=160)
