"""의류 기업별 분기 매출액·재고자산 장기 시계열 → docs/apparel/data/inventory.json

OpenDART 단일회사 전체 재무제표(fnlttSinglAcntAll)에서 분기마다
  · 재고자산(재무상태표, 분기말 잔액)
  · 매출액(손익계산서, 3개월. 4분기는 연간 − 3분기 누적)
를 같은 재무제표(연결 우선, 없으면 별도)에서 함께 뽑는다. OpenDART API는 2015년 사업연도부터 제공한다.
지난 연도는 raw/apparel/inventory_cache.json에 저장해 다시 받지 않는다(올해·작년만 매번 갱신).

사용: DART_API_KEY=... python scripts/apparel/inventory.py   (.github/workflows/apparel-signals.yml)
보안: 키가 들어간 URL·응답은 절대 출력하지 않는다(로그에는 회사·연도·상태코드만).
"""
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(ROOT, "docs", "apparel", "data", "inventory.json")
CACHE = os.path.join(ROOT, "raw", "apparel", "inventory_cache.json")
COS = os.path.join(ROOT, "config", "apparel", "companies.json")
DART = "https://opendart.fss.or.kr/api"
START = 2015
REPRT = [("11013", 1), ("11012", 2), ("11014", 3), ("11011", 4)]  # 1분기·반기·3분기·사업보고서
INV_IDS = ["ifrs-full_Inventories", "ifrs_Inventories"]
INV_NM = ["재고자산", "재고자산합계", "유동재고자산"]
REV_IDS = ["ifrs-full_Revenue", "ifrs_Revenue"]
REV_NM = ["매출액", "수익(매출액)", "영업수익", "매출", "매출수익"]
CALLS = {"n": 0, "stop": False}


def num(s):
    try:
        return int(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def get(path, params, raw=False):
    key = params.get("crtfc_key", "")
    url = f"{DART}/{path}?" + urllib.parse.urlencode(params)
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kcosmetics-dashboard/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
            return b if raw else b.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"DART {path} 실패({i + 1}/3): {str(e).replace(key, '***') if key else e}")
            time.sleep(2 * (i + 1))
    return None


def corp_codes(key):
    """DART corpCode.xml(zip). 실패하면(오류 응답·일시 차단) 수주공시 수집기가 저장해 둔 raw/orders/corp_codes.json을 쓴다."""
    b = get("corpCode.xml", {"crtfc_key": key}, raw=True)
    if b and b[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(b))
        root = ET.fromstring(z.read(z.namelist()[0]))
        m = {(el.findtext("stock_code") or "").strip(): el.findtext("corp_code") for el in root.iter("list")
             if (el.findtext("stock_code") or "").strip()}
        if m:
            return m
    print("corpCode 응답이 zip이 아님:", (b or b"")[:120].decode("utf-8", "replace").replace(key, "***"))
    p = os.path.join(ROOT, "raw", "orders", "corp_codes.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def pick(rows, ids, names):
    h = next((r for r in rows if r.get("account_id") in ids), None)
    if not h:
        h = next((r for r in rows if r.get("account_nm", "").replace(" ", "") in names), None)
    return h


def report(key, corp, year, reprt):
    """→ {"fs":, "inv":, "rev":(3개월 또는 연간), "rev_cum":누적} 또는 None(보고서 없음)"""
    for fs in ("CFS", "OFS"):
        if CALLS["stop"]:
            return None
        CALLS["n"] += 1
        txt = get("fnlttSinglAcntAll.json", {"crtfc_key": key, "corp_code": corp, "bsns_year": year, "reprt_code": reprt, "fs_div": fs})
        time.sleep(0.15)
        if not txt:
            continue
        try:
            j = json.loads(txt)
        except ValueError:
            continue
        st = j.get("status")
        if st == "020":
            print("DART 하루 호출 한도 초과 — 여기서 멈추고 다음 실행에 이어받아요")
            CALLS["stop"] = True
            return None
        if st != "000":
            continue
        rows = j.get("list", [])
        bs = [r for r in rows if r.get("sj_div") == "BS"]
        isr = [r for r in rows if r.get("sj_div") in ("IS", "CIS")]
        hi, hr = pick(bs, INV_IDS, INV_NM), pick(isr, REV_IDS, REV_NM)
        if not hi and not hr:
            continue
        a = num(hr.get("thstrm_amount")) if hr else None
        c = num(hr.get("thstrm_add_amount")) if hr else None
        return {"fs": fs, "inv": num(hi.get("thstrm_amount")) if hi else None, "rev": a, "rev_cum": c if c is not None else a, "add": c is not None}
    return None


def main():
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        print("DART_API_KEY 없음 — 건너뜀")
        return
    cos = json.load(open(COS, encoding="utf-8"))
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    codes = corp_codes(key)
    if not codes:
        print("DART corpCode 조회 실패 — 건너뜀")
        return
    today = dt.date.today()
    for co in cos:
        corp = codes.get(co["code"])
        if not corp:
            print("corp_code 없음:", co["code"], co["name"])
            continue
        cc = cache.setdefault(co["code"], {})
        for y in range(START, today.year + 1):
            ys = str(y)
            if ys in cc and y < today.year - 1 and len(cc[ys]) == 4:
                continue
            got = dict(cc.get(ys, {}))
            for rc, q in REPRT:
                if str(q) in got and y < today.year - 1:
                    continue
                r = report(key, corp, ys, rc)
                if CALLS["stop"]:
                    break
                got[str(q)] = r or {"none": True}  # 없는 보고서(상장 전 등)도 표시해 지난 해는 다시 묻지 않음
            cc[ys] = got
            if CALLS["stop"]:
                break
        n = sum(1 for v in cc.values() for r in v.values() if r.get("fs"))
        print(f"{co['name']}: 보고서 {n}개")
        if CALLS["stop"]:
            break
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    out = {}
    for co in cos:
        cc = cache.get(co["code"], {})
        qs, rev, inv, fsl = [], [], [], []
        for ys in sorted(cc):
            d = cc[ys]
            for q in (1, 2, 3, 4):
                r = d.get(str(q))
                if not r or not r.get("fs"):
                    continue
                v = r.get("rev")
                rp = d.get(str(q - 1)) if q > 1 else None
                if q in (2, 3) and r.get("add") is False and v is not None:  # 3개월 값 없이 누적만 공시한 경우
                    v = v - rp["rev_cum"] if rp and rp.get("fs") == r.get("fs") and rp.get("rev_cum") is not None else None
                if q == 4:  # 사업보고서의 매출은 연간 → 4분기 = 연간 − 3분기 누적(같은 재무제표일 때만)
                    r3 = d.get("3")
                    if v is not None and r3 and r3.get("fs") == r.get("fs") and r3.get("rev_cum") is not None:
                        v = v - r3["rev_cum"]
                    else:
                        v = None
                qs.append(f"{ys}Q{q}")
                rev.append(round(v / 1e8, 1) if v is not None else None)  # 억원
                inv.append(round(r["inv"] / 1e8, 1) if r.get("inv") is not None else None)
                fsl.append(r.get("fs"))
        if qs:
            cfs = sum(1 for f in fsl if f == "CFS")
            out[co["code"]] = {"name": co["name"], "quarters": qs, "rev": rev, "inv": inv,
                               "basis": "연결" if cfs >= len(fsl) / 2 else "별도"}
    json.dump({"updated": today.isoformat(), "unit": "억원", "start": f"{START}Q1",
               "source": "OpenDART 단일회사 전체 재무제표(재고자산: 분기말 잔액, 매출액: 분기 3개월, 4분기는 연간−3분기 누적)",
               "companies": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"inventory: {len(out)}개사, DART 호출 {CALLS['n']}회")


if __name__ == "__main__":
    sys.exit(main())
