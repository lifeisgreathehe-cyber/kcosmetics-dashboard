"""IR 일정 정보원 접속 점검(Actions 해외 IP 기준). raw/ir_probe/ 에 응답 앞부분을 저장."""
import os, sys, json, urllib.request, urllib.parse, ssl, time
K = os.environ.get("DART_API_KEY", "")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
T = [
 ("kind_cal", "https://kind.krx.co.kr/corpgeneral/irschedule.do", "method=searchIRScheduleCalendar&selYear=2026&selMonth=12&gubun=iRScheduleCalendar"),
 ("kind_list", "https://kind.krx.co.kr/corpgeneral/irschedule.do", "method=searchIRScheduleSub&forward=irschedule_sub&gubun=iRSchedule&currentPageSize=100&pageIndex=1&searchFromDate=2026-11-01&searchToDate=2026-12-31&orderMode=1&orderStat=A"),
 ("kind_listmain", "https://kind.krx.co.kr/corpgeneral/irschedule.do?method=searchIRScheduleMain&gubun=iRSchedule", None),
 ("kind_popup", "https://kind.krx.co.kr/corpgeneral/irschedule.do?method=searchIRSchedulePopup&irSeq=1", None),
 ("irgo_sched", "https://m.irgo.co.kr/IR%EC%9D%BC%EC%A0%95", None),
 ("dart_doc", f"https://opendart.fss.or.kr/api/document.xml?crtfc_key={K}&rcept_no=20261126800161", None),
 ("dart_viewer2", "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261126800161", None),
 ("k38http", "http://www.38.co.kr/html/fund/index.htm?o=k", None),
 ("kirs_http", "http://www.kirs.or.kr/", None),
 ("tg_kirs_before", "https://t.me/s/kirsofficial?before=400", None),
 ("tg_finter_q", "https://t.me/s/finter_gpt?q=%EA%B8%B0%EC%97%85%EC%84%A4%EB%AA%85%ED%9A%8C", None),
 ("krx_ir", "https://www.krx.co.kr/contents/MKD/99/MKD99000001.jsp", None),
 ("naver_api_disc_detail", "https://m.stock.naver.com/api/stock/161890/disclosure?page=1&pageSize=50", None),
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
    open(f"raw/ir_probe/{name}." + ("zip" if b[:2]==b"PK" else "txt"), "wb" if b[:2]==b"PK" else "w", **({} if b[:2]==b"PK" else {"encoding":"utf-8"})).write(b if b[:2]==b"PK" else s[:400000])
    summ.append({"name": name, "status": st, "len": len(b), "sec": round(time.time()-t0, 1),
                 "has_ir": s.count("기업설명회"), "head": s[:200]})
    print(name, st, len(b), s.count("기업설명회"))
json.dump(summ, open("raw/ir_probe/_summary2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
