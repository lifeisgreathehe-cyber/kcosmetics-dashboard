"""IR 일정 정보원 접속 점검(Actions 해외 IP 기준). raw/ir_probe/ 에 응답 앞부분을 저장."""
import os, sys, json, urllib.request, urllib.parse, ssl, time
K = os.environ.get("DART_API_KEY", "")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
T = [
 ("irgo_dp", "https://m.irgo.co.kr/json/datepicker_data.html", "action=getIRschedule&date=2026-11-20"),
 ("irgo_detail", "https://m.irgo.co.kr/IR%EC%9D%BC%EC%A0%95/40557/TCPI/x", None),
 ("irgo_ipo", "https://m.irgo.co.kr/IPO%EC%9D%BC%EC%A0%95", None),
 ("irgo_listingjs", "https://m.irgo.co.kr/js/listing.js", None),
 ("irgo_commonjs", "https://m.irgo.co.kr/js/common.js", None),
 ("kind_popup2", "https://kind.krx.co.kr/corpgeneral/irschedule.do?method=searchIRSchedulePopup&irSeq=47649", None),
 ("kind_cal11", "https://kind.krx.co.kr/corpgeneral/irschedule.do", "method=searchIRScheduleCalendar&selYear=2026&selMonth=11&gubun=iRScheduleCalendar"),
]
os.makedirs("raw/ir_probe", exist_ok=True)
summ = []
for name, url, post in T:
    t0 = time.time()
    try:
        h = dict(UA)
        if post: h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"; h["X-Requested-With"] = "XMLHttpRequest"; h["Referer"] = url.rsplit("/",2)[0] + "/"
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
json.dump(summ, open("raw/ir_probe/_summary3.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
