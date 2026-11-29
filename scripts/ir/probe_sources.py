"""IR 일정 정보원 접속 점검(Actions 해외 IP 기준). raw/ir_probe/ 에 응답 앞부분을 저장."""
import os, sys, json, urllib.request, urllib.parse, ssl, time
K = os.environ.get("DART_API_KEY", "")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
T = [
 ("opendart_list", f"https://opendart.fss.or.kr/api/list.json?crtfc_key={K}&bgn_de=20261120&end_de=20261129&pblntf_ty=I&page_count=100", None),
 ("dart_main", "https://dart.fss.or.kr/dsab007/main.do", None),
 ("dart_today", "https://dart.fss.or.kr/dsac001/mainAll.do", None),
 ("dart_search", "https://dart.fss.or.kr/dsab007/detailSearch.ax", "currentPage=1&maxResults=100&maxLinks=10&sort=date&series=desc&reportName=%EA%B8%B0%EC%97%85%EC%84%A4%EB%AA%85%ED%9A%8C&startDate=20261101&endDate=20261129"),
 ("dart_viewer", "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261008900338", None),
 ("kind_main", "https://kind.krx.co.kr/main.do", None),
 ("kind_irsched", "https://kind.krx.co.kr/corpgeneral/irschedule.do?method=searchIRScheduleMain", None),
 ("kind_today", "https://kind.krx.co.kr/disclosure/todaydisclosure.do?method=searchTodayDisclosureMain", None),
 ("irgo_home", "https://m.irgo.co.kr/%ED%99%88", None),
 ("irgo_www", "https://www.irgo.co.kr/", None),
 ("kirs_home", "https://www.kirs.or.kr/", None),
 ("kirs_news", "https://www.kirs.or.kr/public/news.html", None),
 ("tg_kirs", "https://t.me/s/kirsofficial", None),
 ("tg_darthacking", "https://t.me/s/darthacking", None),
 ("tg_darthacking_q", "https://t.me/s/darthacking?q=%EA%B8%B0%EC%97%85%EC%84%A4%EB%AA%85%ED%9A%8C", None),
 ("tg_finter", "https://t.me/s/finter_gpt", None),
 ("naver_disc_api", "https://m.stock.naver.com/api/stock/002350/disclosure?page=1&pageSize=20", None),
 ("naver_notice", "https://finance.naver.com/item/news_notice.naver?code=002350&page=1", None),
 ("krx_www", "https://www.krx.co.kr/main/main.jsp", None),
 ("krx_open", "https://open.krx.co.kr/", None),
 ("k38", "https://www.38.co.kr/", None),
 ("bullstory", "https://bullstory.io/earnings/432470", None),
 ("knx", "https://www.knx.co.kr/", None),
 ("kosdaqca", "https://www.kosdaqca.or.kr/", None),
]
os.makedirs("raw/ir_probe", exist_ok=True)
summ = []
for name, url, post in T:
    t0 = time.time()
    try:
        h = dict(UA)
        if post: h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"; h["X-Requested-With"] = "XMLHttpRequest"
        r = urllib.request.urlopen(urllib.request.Request(url, data=post.encode() if post else None, headers=h), timeout=30)
        b = r.read(); st = r.status
    except Exception as e:
        b = str(e).encode(); st = getattr(e, "code", "ERR")
    try: s = b.decode("utf-8")
    except UnicodeDecodeError: s = b.decode("euc-kr", "replace")
    s = s.replace(K, "KEY") if K else s
    open(f"raw/ir_probe/{name}.txt", "w", encoding="utf-8").write(s[:400000])
    summ.append({"name": name, "status": st, "len": len(b), "sec": round(time.time()-t0, 1),
                 "has_ir": s.count("기업설명회"), "head": s[:200]})
    print(name, st, len(b), s.count("기업설명회"))
json.dump(summ, open("raw/ir_probe/_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
