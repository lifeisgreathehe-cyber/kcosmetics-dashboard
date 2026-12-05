"""상장사 전체 목록 + 업종 분류 (2026-12-05, 기계·로봇·AI 스레드)

목적: 산업별 대시보드가 상장사 중 어느 업종을 아직 안 다루는지 점검하고, 새 대시보드 후보 종목코드를 확인한다.
- 네이버 증권 시가총액 목록(KOSPI·KOSDAQ 전 종목): 코드·이름·시총
- 네이버 업종 분류(finance.naver.com 업종별 시세, 79개 업종): 업종명
- OpenDART corpCode + company.json: 표준산업분류 코드(induty_code)
GitHub Actions(해외 IP)에서 돌린다. DART 키는 환경변수 DART_API_KEY로만 받고, 키가 들어간 URL은 절대 출력하지 않는다.
출력: raw/universe/listing.json
"""
import io, json, os, re, sys, time, urllib.parse, urllib.request, zipfile, html
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "raw" / "universe" / "listing.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Referer": "https://m.stock.naver.com/"}


def log(*a):
    print("[listing]", *a, flush=True)


def get(url, params=None, raw=False, enc="utf-8", what="", tries=3):
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers=UA), timeout=40) as r:
                b = r.read()
            return b if raw else b.decode(enc, "replace")
        except Exception as e:  # noqa: BLE001
            log(f"실패 {what or url.split('?')[0].rsplit('/', 1)[-1]} ({i + 1}/{tries}) {type(e).__name__}")  # URL·키 출력 금지
            time.sleep(1.5 * (i + 1))
    return None


def naver_list():
    out = {}
    for m in ("KOSPI", "KOSDAQ"):
        page = 1
        while True:
            t = get(f"https://m.stock.naver.com/api/stocks/marketValue/{m}", {"page": page, "pageSize": 100}, what="naver list")
            j = json.loads(t) if t else {}
            st = j.get("stocks") or []
            for x in st:
                mv = str(x.get("marketValueRaw") or "").replace(",", "")
                out[x["itemCode"]] = {"code": x["itemCode"], "name": x["stockName"], "market": m,
                                      "type": x.get("stockEndType"),
                                      "mcap_eok": round(float(mv) / 1e8) if mv.replace(".", "").isdigit() else None}
            if not st or len(st) < 100:
                break
            page += 1
        log(m, "누적", len(out))
    return out


def naver_upjong():
    """finance.naver.com 업종별 시세 → {코드: 업종명}"""
    res = {}
    t = get("https://finance.naver.com/sise/sise_group.naver", {"type": "upjong"}, enc="euc-kr", what="upjong list")
    if not t:
        return res
    groups = re.findall(r'sise_group_detail\.naver\?type=upjong&no=(\d+)"[^>]*>([^<]+)</a>', t)
    log("업종 수", len(groups))
    for no, nm in groups:
        d = get("https://finance.naver.com/sise/sise_group_detail.naver", {"type": "upjong", "no": no}, enc="euc-kr", what="upjong detail")
        if not d:
            continue
        for code in re.findall(r'/item/main\.naver\?code=(\d{6})', d):
            res.setdefault(code, html.unescape(nm).strip())
        time.sleep(0.2)
    return res


def dart_ksic(codes):
    key = os.getenv("DART_API_KEY")
    if not key:
        log("DART 키 없음 — 표준산업분류 건너뜀")
        return {}
    body = get("https://opendart.fss.or.kr/api/corpCode.xml", {"crtfc_key": key}, raw=True, what="corpCode")
    if not body:
        return {}
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(body)).read("CORPCODE.xml"))
    cc = {(el.findtext("stock_code") or "").strip(): el.findtext("corp_code") for el in root.iter("list")}
    out, n = {}, 0
    for code in codes:
        corp = cc.get(code)
        if not corp:
            continue
        t = get("https://opendart.fss.or.kr/api/company.json", {"crtfc_key": key, "corp_code": corp}, what="company")
        n += 1
        try:
            j = json.loads(t or "{}")
        except json.JSONDecodeError:
            continue
        if j.get("status") == "000":
            out[code] = {"ksic": j.get("induty_code"), "corp_name": j.get("corp_name"), "est": j.get("est_dt"), "hm": j.get("hm_url")}
        elif j.get("status") == "020":
            log("DART 한도 초과 — 중단", n)
            break
        if n % 200 == 0:
            log("DART", n)
        time.sleep(0.08)
    return out


def main():
    L = naver_list()
    common = [c for c, x in L.items() if x["type"] == "stock" and c.endswith("0")]
    U = naver_upjong()
    K = dart_ksic(common) if "--no-dart" not in sys.argv else {}
    rows = []
    for c, x in sorted(L.items()):
        r = dict(x, upjong=U.get(c))
        r.update(K.get(c, {}))
        rows.append(r)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"asof": time.strftime("%Y-%m-%d"), "n": len(rows), "stocks": rows}, ensure_ascii=False, indent=0), "utf-8")
    log("저장", len(rows), "업종", sum(1 for r in rows if r.get("upjong")), "KSIC", sum(1 for r in rows if r.get("ksic")))


if __name__ == "__main__":
    main()
