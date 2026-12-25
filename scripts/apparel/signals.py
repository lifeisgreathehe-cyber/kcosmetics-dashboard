"""의류 '사이클이 바뀌는 신호' 장기 시계열(최대 20년) → docs/apparel/data/signals.json

국내 지표(백화점 의복 판매액지수, 의복 제조업 출하·재고지수, 나프타·면화 수입 단가)는 update.py --industry apparel 의
KOSIS·관세청 수집 결과(retail_index.json, production_index.json, customs_exports.json)를 화면에서 그대로 쓴다.
여기서는 해외 지표와 날씨를 받는다(모두 API 키 불필요, GitHub Actions에서 실행).
  · 원/달러 환율(월평균)        FRED EXKOUS → 막히면 Yahoo Finance KRW=X 일별 종가의 월평균
  · 국제 면화 가격(¢/lb)        FRED PCOTTINDUSDM → 막히면 Yahoo CT=F(ICE 면화 선물 근월물) 월평균
  · 미국 의류점 재고/판매·재고액 미국 인구조사국 소매업 월간조사(MRTS) 시계열 CSV(계절조정)
  · 미국 실효 관세율(월)         재무부 월간재정보고서 관세 수입 ÷ 인구조사국 상품 수입액(FTD)
  · 서울 월평균 기온            기상청 ASOS 서울(108) 일자료(DATA_GO_KR_KEY에 해당 서비스 활용신청 필요) → 안 되면 Open-Meteo ERA5
FRED는 GitHub Actions에서 응답이 끊기는 일이 잦아 짧게 한 번만 시도한다.
사용: python scripts/apparel/signals.py   (.github/workflows/apparel-signals.yml 이 매일 실행)
"""
import csv
import datetime as dt
import io
import json
import os
import time
import urllib.parse
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(ROOT, "docs", "apparel", "data", "signals.json")
START = "2005-01-01"  # 2006년부터 20년 + 전년 대비 계산용 1년
TEMP_START = 2010  # 최근 5년 그래프 + 평년(직전 10년 평균) 계산용
CACHE = os.path.join(ROOT, "raw", "apparel", "seoul_temp_cache.json")
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
FRED_OK = [True]  # 한 번 막히면 이번 실행에서는 더 시도하지 않음
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}&cosd=" + START


def fred(ids):
    """후보 ID를 차례로 받아 가장 최근 값까지 있는 시계열을 고른다. 반환: (id, [(YYYY-MM-DD, 값)])"""
    best = (None, [])
    for sid in ids:
        if not FRED_OK[0]:
            break
        rows = []
        try:
            req = urllib.request.Request(FRED.format(sid), headers={"User-Agent": "Mozilla/5.0 (compatible; kcosmetics-dashboard)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                txt = r.read().decode("utf-8", "ignore")
            rd = csv.reader(io.StringIO(txt))
            next(rd, None)
            for d, v in rd:
                try:
                    rows.append((d, float(v)))
                except ValueError:
                    pass  # '.' = 결측
        except Exception as e:  # noqa: BLE001
            print("FRED 실패(이번 실행은 FRED 건너뜀):", sid, e)
            FRED_OK[0] = False
        if rows and (not best[1] or rows[-1][0] > best[1][-1][0]):
            best = (sid, rows)
    return best


def yahoo_monthly(sym):
    """Yahoo 일별 종가 → 월평균 [(YYYY-MM, 값)]"""
    p1 = int(dt.datetime(2005, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    txt = get(f"{YAHOO}{sym}?period1={p1}&period2={int(time.time())}&interval=1d", ua="Mozilla/5.0 (compatible; kcosmetics-dashboard)")
    try:
        r = json.loads(txt)["chart"]["result"][0]
    except Exception:  # noqa: BLE001
        print("Yahoo 응답 이상:", sym, (txt or "")[:150])
        return []
    mon = {}
    for ts, v in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if v:
            mon.setdefault(dt.datetime.utcfromtimestamp(ts).strftime("%Y-%m"), []).append(v)
    return [(m, sum(v) / len(v)) for m, v in sorted(mon.items())]


CURRENT = "https://www.census.gov/econ/currentdata/export/csv"
FISCAL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/mts/mts_table_4"
MON = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def census_current(program, cat, dtype, adjusted=True):
    """인구조사국 'Business and Industry' 시계열 CSV(키 불필요) → [(YYYY-MM, 값)]"""
    q = urllib.parse.urlencode({"programCode": program, "timeSlotType": 12, "startYear": 2005, "endYear": dt.date.today().year,
                                "categories[]": cat, "dataType": dtype, "geoLevel": "US", "adjusted": int(adjusted),
                                "notAdjusted": int(not adjusted), "errorData": 0})
    txt = get(CURRENT + "?" + q, tries=2, ua="Mozilla/5.0 (compatible; kcosmetics-dashboard)")
    out, on = [], False
    for row in csv.reader(io.StringIO(txt or "")):
        if not row:
            continue
        if row[0].strip() == "Period":
            on = True
            continue
        if on and len(row) >= 2 and "-" in row[0]:
            mo, yr = row[0].split("-")[:2]
            try:
                out.append((f"{int(yr)}-{MON[mo[:3]]:02d}", float(row[1].replace(",", ""))))
            except (KeyError, ValueError):
                pass
    if not out:
        print("Census CSV 비었음:", program, cat, dtype, (txt or "")[:150].replace("\n", " "))
    return out


def us_retail(dtype):
    """소매업 월간조사(MRTS) 의류점 계절조정 시계열(NAICS 448, 2022 개편 후 458). dtype: IR(재고/판매), IM(재고액)"""
    best = (None, [])
    for c in ("448", "4481", "458", "4581"):
        rows = census_current("MRTS", c, dtype)
        print("MRTS", dtype, c, len(rows), rows[-1] if rows else "")
        if rows and (not best[1] or rows[-1][0] > best[1][-1][0] or len(rows) > len(best[1]) + 24):
            best = (c, rows)
        time.sleep(1)
    return best


def us_tariff():
    """월별 실효 관세율 = 재무부 월간재정보고서 관세 수입(Customs Duties) ÷ 인구조사국 상품 수입액(통관 기준, 원계열)"""
    duty = {}
    page = 1
    while page < 20:
        q = urllib.parse.urlencode({"filter": "classification_desc:eq:Customs Duties", "fields": "record_date,current_month_gross_rcpt_amt",
                                    "page[size]": 500, "page[number]": page, "sort": "record_date"}, safe=":[]")
        txt = get(FISCAL + "?" + q, tries=2)
        try:
            j = json.loads(txt)
        except Exception:  # noqa: BLE001
            print("재무부 응답 이상:", (txt or "")[:150]); break
        for r in j.get("data", []):
            try:
                duty[r["record_date"][:7]] = float(r["current_month_gross_rcpt_amt"])
            except (TypeError, ValueError):
                pass
        if page >= int(j.get("meta", {}).get("total-pages", 1)):
            break
        page += 1
    imp = {}
    for cat in ("BOPG", "BOPGS"):
        rows = census_current("FTD", cat, "IMP", adjusted=False)
        print("FTD", cat, len(rows), rows[-1] if rows else "")
        if rows:
            imp = dict(rows)
            break
    print("관세 수입", len(duty), "개월, 수입액", len(imp), "개월")
    # 단위: 관세는 달러, 수입액은 백만 달러
    ms = sorted(m for m in duty if imp.get(m))
    return ms, [round(duty[m] / (imp[m] * 1e6) * 100, 2) for m in ms]


def get(url, tries=3, ua="kcosmetics-dashboard/1.0"):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            print("GET 실패:", url.split("?")[0], e)
            time.sleep(3 * (i + 1))
    return None


def kma_year(key, y, end):
    """기상청 ASOS 서울(108) 일자료 1년치 → {YYYY-MM-DD: 평균기온}"""
    s, e = f"{y}0101", min(f"{y}1231", end)
    q = urllib.parse.urlencode({"serviceKey": urllib.parse.unquote(key), "pageNo": 1, "numOfRows": 400, "dataType": "JSON",
                                "dataCd": "ASOS", "dateCd": "DAY", "startDt": s, "endDt": e, "stnIds": "108"}, safe="+")
    txt = get("http://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList?" + q, tries=1)
    try:
        items = json.loads(txt)["response"]["body"]["items"]["item"]
    except Exception:  # noqa: BLE001
        print("기상청 응답 이상:", y, (txt or "")[:200].replace(key, "***"))
        return {}
    return {it["tm"]: float(it["avgTa"]) for it in items if it.get("avgTa") not in (None, "")}


def meteo(y, end):
    e = min(f"{y}-12-31", f"{end[:4]}-{end[4:6]}-{end[6:]}")
    txt = get(f"https://archive-api.open-meteo.com/v1/archive?latitude=37.5714&longitude=126.9658&start_date={y}-01-01&end_date={e}"
              "&daily=temperature_2m_mean&timezone=Asia%2FSeoul")
    try:
        d = json.loads(txt)["daily"]
        return {t: v for t, v in zip(d["time"], d["temperature_2m_mean"]) if v is not None}
    except Exception:  # noqa: BLE001
        return {}


def seoul_temp():
    """연도별 {월: 평균기온}. 지난 연도는 캐시, 올해·작년은 매번 새로 받음."""
    key = os.environ.get("DATA_GO_KR_KEY", "")
    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}
    today = dt.date.today()
    end = (today - dt.timedelta(days=1)).strftime("%Y%m%d")
    srcs = set()
    kma_ok = bool(key) and len(kma_year(key, today.year - 1, end)) > 300  # 기상청 서비스 활용신청이 안 된 키면 403
    print("기상청 ASOS 사용 가능:", kma_ok)
    for y in range(TEMP_START, today.year + 1):
        ys = str(y)
        if ys in cache and y < today.year - 1 and cache[ys].get("n", 0) >= 360 and (cache[ys].get("src") == "kma" or not kma_ok):
            srcs.add(cache[ys].get("src", "kma"))
            continue
        daily, src = (kma_year(key, y, end), "kma") if kma_ok else ({}, "kma")
        if len(daily) < 20:
            daily, src = meteo(y, end), "era5"
        if not daily:
            continue
        mon = {}
        for d, v in daily.items():
            mon.setdefault(d[:7], []).append(v)
        cache[ys] = {"src": src, "n": len(daily), "m": {m: round(sum(v) / len(v), 2) for m, v in mon.items()}}
        srcs.add(src)
        time.sleep(0.5)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    months = sorted(m for c in cache.values() for m in c["m"])
    if not months:
        return None
    vals = {m: v for c in cache.values() for m, v in c["m"].items()}
    era = srcs == {"era5"}
    return dict(title="서울 월평균 기온", unit="℃",
                source=("Open-Meteo 재분석(ERA5) 서울 격자 일평균 기온의 월평균" if era else
                        "기상청 종관기상관측(ASOS) 서울(108) 일평균 기온의 월평균" + (" (일부 연도는 ERA5 재분석으로 보완)" if "era5" in srcs else "")),
                url="https://open-meteo.com/en/docs/historical-weather-api" if era else "https://www.data.go.kr/data/15059093/openapi.do",
                months=months, values=[vals[m] for m in months])


KCACHE = os.path.join(ROOT, "raw", "apparel", "kr_temp_cache.json")
# 전국 평균 기온: 기상청 전국 평균(주요 관측소 평균)과 같은 방식으로, 전국에 고르게 퍼진 18개 도시 일평균 기온을 단순 평균
KR_CITIES = [("서울", 37.57, 126.97), ("인천", 37.46, 126.71), ("수원", 37.26, 127.03), ("춘천", 37.88, 127.73),
             ("강릉", 37.75, 128.89), ("청주", 36.64, 127.49), ("대전", 36.35, 127.38), ("안동", 36.57, 128.73),
             ("전주", 35.82, 127.15), ("대구", 35.87, 128.60), ("포항", 36.02, 129.34), ("광주", 35.16, 126.85),
             ("목포", 34.81, 126.39), ("울산", 35.54, 129.31), ("부산", 35.18, 129.08), ("창원", 35.23, 128.68),
             ("여수", 34.74, 127.74), ("제주", 33.51, 126.53)]


def kr_temp():
    """전국 18개 도시 평균 월평균 기온(완결된 달만). 지난 연도는 캐시."""
    import calendar
    cache = {}
    if os.path.exists(KCACHE):
        try:
            cache = json.load(open(KCACHE, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}
    today = dt.date.today()
    lat = ",".join(str(c[1]) for c in KR_CITIES)
    lon = ",".join(str(c[2]) for c in KR_CITIES)
    for y in range(TEMP_START, today.year + 1):
        ys = str(y)
        if ys in cache and y < today.year - 1 and len(cache[ys]) == 12:
            continue
        e = min(dt.date(y, 12, 31), today - dt.timedelta(days=1))
        txt = get(f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}&start_date={y}-01-01&end_date={e.isoformat()}"
                  "&daily=temperature_2m_mean&timezone=Asia%2FSeoul")
        try:
            js = json.loads(txt)
            js = js if isinstance(js, list) else [js]
        except Exception:  # noqa: BLE001
            print("Open-Meteo 응답 이상:", y, (txt or "")[:150])
            continue
        day = {}
        for loc in js:
            d = loc.get("daily") or {}
            for tday, v in zip(d.get("time", []), d.get("temperature_2m_mean", [])):
                if v is not None:
                    day.setdefault(tday, []).append(v)
        mon = {}
        for tday, vs in day.items():
            if len(vs) >= len(KR_CITIES) - 2:  # 거의 모든 도시 값이 있는 날만
                mon.setdefault(tday[:7], []).append(sum(vs) / len(vs))
        # 완결된 달만(달의 모든 날이 있어야 함) — 진행 중인 달을 넣으면 전년 대비가 크게 왜곡됨
        cache[ys] = {m: round(sum(v) / len(v), 2) for m, v in mon.items()
                     if len(v) >= calendar.monthrange(int(m[:4]), int(m[5:]))[1]}
        time.sleep(1)
    os.makedirs(os.path.dirname(KCACHE), exist_ok=True)
    json.dump(cache, open(KCACHE, "w", encoding="utf-8"), ensure_ascii=False)
    vals = {m: v for c in cache.values() for m, v in c.items()}
    months = sorted(vals)
    if not months:
        return None
    return dict(title="전국 평균 기온(월평균)", unit="℃",
                source=f"Open-Meteo 재분석(ERA5) 전국 {len(KR_CITIES)}개 도시({'·'.join(c[0] for c in KR_CITIES)}) 일평균 기온의 평균, 완결된 달만",
                url="https://open-meteo.com/en/docs/historical-weather-api", months=months, values=[vals[m] for m in months])


def monthly(rows):
    return {"months": [d[:7] for d, _ in rows], "values": [round(v, 4) for _, v in rows]}


def main():
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8")).get("series", {})
        except Exception:  # noqa: BLE001
            old = {}
    S = {}

    def keep(key, val):
        if val:
            S[key] = val
        elif key in old:
            S[key] = old[key]  # 이번에 못 받으면 지난 값 유지

    # 환율·면화: FRED 우선, 막히면 Yahoo
    for key, fid, ysym, title, unit, fsrc, ysrc, yurl in [
        ("usdkrw", "EXKOUS", "KRW=X", "원/달러 환율(월평균)", "원", "FRED·미국 연준(H.10) 원/달러 월평균",
         "Yahoo Finance 원/달러(KRW=X) 일별 종가의 월평균", "https://finance.yahoo.com/quote/KRW%3DX/"),
        ("cotton", "PCOTTINDUSDM", "CT=F", "국제 면화 가격", "센트/파운드", "FRED·IMF 1차 상품가격(Cotlook A 지수)",
         "ICE 면화 선물 근월물(CT=F, Yahoo Finance) 일별 종가의 월평균", "https://finance.yahoo.com/quote/CT%3DF/"),
    ]:
        sid, rows = fred([fid])
        if rows:
            keep(key, dict(title=title, unit=unit, source=fsrc, id=sid, url=f"https://fred.stlouisfed.org/series/{sid}", **monthly(rows)))
            continue
        rows = yahoo_monthly(ysym)
        keep(key, dict(title=title, unit=unit, source=ysrc, id=ysym, url=yurl,
                       months=[m for m, _ in rows], values=[round(v, 2) for _, v in rows]) if rows else None)
    # 미국 의류점 재고/판매·재고액
    for key, dt_, title, unit in [("us_cloth_isr", "IR", "미국 의류점 재고/판매 비율", "개월"), ("us_cloth_inv", "IM", "미국 의류점 재고액", "백만 달러")]:
        try:
            cat, rows = us_retail(dt_)
        except Exception as e:  # noqa: BLE001
            print("MRTS 실패:", e); cat, rows = None, []
        keep(key, dict(title=title, unit=unit, source=f"미국 인구조사국 소매업 월간조사(MRTS, NAICS {cat} 의류점, 계절조정)", id=cat,
                       url="https://www.census.gov/econ/currentdata/", months=[m for m, _ in rows], values=[round(v, 2) for _, v in rows]) if rows else None)
    # 미국 실효 관세율(월)
    try:
        ms, tot = us_tariff()
    except Exception as e:  # noqa: BLE001
        print("관세율 실패:", e); ms = []
    keep("us_tariff", dict(title="미국 실효 관세율(관세 수입 ÷ 상품 수입액)", unit="%",
                           source="미국 재무부 월간재정보고서(관세 수입) ÷ 인구조사국 상품 수입액, 월",
                           url="https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/",
                           months=ms, values=tot) if ms else None)
    try:
        kt = kr_temp()
    except Exception as e:  # noqa: BLE001
        print("전국 기온 실패:", e)
        kt = None
    if kt:
        S["kr_temp"] = kt
    elif "kr_temp" in old:
        S["kr_temp"] = old["kr_temp"]
    try:
        tp = seoul_temp()
    except Exception as e:  # noqa: BLE001
        print("서울 기온 실패:", e)
        tp = None
    if tp:
        S["seoul_temp"] = tp
    elif "seoul_temp" in old:
        S["seoul_temp"] = old["seoul_temp"]
    out = {"updated": dt.date.today().isoformat(), "start": START[:7],
           "note": "국내 지표는 KOSIS·관세청 수집분(retail_index·production_index·customs_exports)을 함께 써요.", "series": S}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("signals:", {k: (v.get("id"), (v.get("months") or v.get("quarters"))[-1]) for k, v in S.items()})


if __name__ == "__main__":
    main()
