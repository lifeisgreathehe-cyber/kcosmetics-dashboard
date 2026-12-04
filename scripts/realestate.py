"""보유 부동산 장부가와 시가 추정: 토지·건물(유형자산) + 투자부동산.

모든 대시보드 회사(docs/*/data/valuation.json)에 공통. 최근 사업보고서(연 1회, 주석이 가장 자세함) 본문의
연결재무제표 주석에서 읽는다.
  - 토지·건물 장부가: 유형자산 변동표의 '기말' 행(토지·건물·구축물 열).
  - 투자부동산 장부가·공정가치: 투자부동산 주석의 공정가치 공시 표(K-IFRS 1040은 원가모형이어도 공정가치를 주석에 공시).
  - 토지 공시지가: 주석에 공시지가를 밝힌 회사만. 시가 추정 = 공시지가 ÷ 65.5%(2026년 표준지 공시지가 현실화율,
    2020년 수준으로 동결). 토지를 재평가모형으로 회계처리하면 장부가가 곧 감정평가 시가.
  - 건물·구축물은 감가상각 뒤 장부가를 시가 대용으로 쓴다(건물값은 시간이 갈수록 줄어드는 게 보통이라).
결과: docs/*/data/realestate.json, 화면은 docs/shared/holdings.js(시가총액 타일 '순현금' 아래).
적정가에는 더하지 않는다(영업에 쓰는 부동산은 이익을 만드는 자산이라 이익가치에 이미 들어 있음). 투자부동산·유휴 토지의
'시가 − 장부가'는 숨은 자산가치의 단서로만 보여 준다.

보안: 키가 들어간 URL은 출력하지 않는다(holdings.Dart.call은 예외 종류만 출력).
사용: python scripts/realestate.py [--max-age 30] [--budget 900] [--codes ...] [--debug-first 30]
"""
import argparse
import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import holdings as H  # noqa: E402
import dilution as DL  # noqa: E402

ROOT = H.ROOT
RAW = ROOT / "raw" / "realestate"
KST = H.KST
CACHE_V = 1
REAL_RATIO = 0.655
UNIT = {"원": 1, "천원": 1e3, "백만원": 1e6, "억원": 1e8}


def annual_report(dart, corp, today):
    j = dart.call("list.json", {"corp_code": corp, "bgn_de": (today - dt.timedelta(days=500)).strftime("%Y%m%d"),
                                "end_de": today.strftime("%Y%m%d"), "pblntf_ty": "A", "page_count": 100})
    if not j:
        return None
    if j.get("status") in ("010", "011", "012", "020", "901"):
        dart.stop = f"DART 응답 {j.get('status')}"
        return None
    items = [i for i in (j.get("list") or []) if "사업보고서" in i.get("report_nm", "")]
    items.sort(key=lambda i: (i["rcept_dt"], i["rcept_no"]), reverse=True)
    return items[0] if items else {}


def unit_of(ctx, rows):
    m = re.findall(r"단위\s*[:：]?\s*(백만원|천원|억원|원)", ctx[-400:])
    if m:
        return UNIT[m[-1]]
    for r in rows[:2]:
        for c in r:
            m = re.search(r"단위\s*[:：]?\s*(백만원|천원|억원|원)", c)
            if m:
                return UNIT[m.group(1)]
    return None


def labels_of(rows, heads):
    nh = 0
    while nh < len(rows) and heads[nh]:
        nh += 1
    if nh == 0:
        nh = 1
    width = max(len(r) for r in rows)
    lab = [" ".join(dict.fromkeys(rows[i][c] for i in range(nh) if c < len(rows[i]))).replace(" ", "") for c in range(width)]
    return nh, lab


def first_col(lab, pat, avoid=None):
    for i, l in enumerate(lab):
        if re.search(pat, l) and not (avoid and re.search(avoid, l)):
            return i
    return None


def val(r, i):
    if i is None or i >= len(r):
        return None
    return DL.num(r[i])


def notes(x):
    return DL.only_notes(x)


def parse_annual(x, debug=False):
    x = notes(x)
    out = {}
    text = DL.clean(x)
    if re.search(r"토지[^。.]{0,80}재평가모형|재평가모형[^。.]{0,80}토지", text):
        out["land_reval"] = True
    for ctx, tb in DL.tables(x):
        rows, heads = DL.grid(tb)
        if len(rows) < 2:
            continue
        nh, lab = labels_of(rows, heads)
        u = unit_of(ctx, rows)
        L = " ".join(lab)
        body = rows[nh:]
        # 1) 유형자산 변동표: 열에 토지·건물, '기말' 행
        if "land" not in out and "토지" in lab and re.search(r"유형자산", ctx[-400:] + L):
            ci_l = lab.index("토지")
            ci_b = first_col(lab, r"^건물")
            ci_s = first_col(lab, r"^구축물")
            for r in body:
                if re.match(r"\s*기\s*말", r[0] if r else ""):
                    lv, bv, sv = val(r, ci_l), val(r, ci_b), val(r, ci_s)
                    if lv is not None and u:
                        out["land"] = lv * u
                        out["bldg"] = ((bv or 0) + (sv or 0)) * u
                        if debug:
                            print(f"    [유형자산] 토지 {lv} 건물 {bv} 구축물 {sv} 단위 {u:g}", flush=True)
                    break
        # 2) 투자부동산 공정가치
        if "inv_fv" not in out and re.search("투자부동산", ctx[-400:] + L) and re.search("공정가치", L + " " + " ".join(r[0] for r in body if r)):
            cb, cf = first_col(lab, r"장부"), first_col(lab, r"공정가치")
            got = None
            if cb is not None and cf is not None:   # 열 = 장부금액·공정가치, 행 = 토지·건물·합계
                tot = next((r for r in body if re.fullmatch(r"(합\s*계|계|총\s*계|투자부동산)", (r[0] or "").strip())), None)
                if tot:
                    got = (val(tot, cb), val(tot, cf))
                else:
                    bs = [val(r, cb) for r in body]
                    fs = [val(r, cf) for r in body]
                    got = (sum(v for v in bs if v), sum(v for v in fs if v))
            else:                                    # 행 = 장부금액·공정가치, 마지막 숫자 열 = 합계
                rb = next((r for r in body if "장부" in (r[0] or "")), None)
                rf = next((r for r in body if "공정가치" in (r[0] or "")), None)
                if rb and rf:
                    nb = [DL.num(c) for c in rb[1:]]
                    nf = [DL.num(c) for c in rf[1:]]
                    nb = [v for v in nb if v is not None]
                    nf = [v for v in nf if v is not None]
                    if nb and nf:
                        got = (nb[-1], nf[-1]) if ("합계" in L or "계" in lab[-1:]) else (sum(nb), sum(nf))
            if got and got[1] and u:
                out["inv_book"], out["inv_fv"] = (got[0] or 0) * u, got[1] * u
                if debug:
                    print(f"    [투자부동산] 장부 {got[0]} 공정가치 {got[1]} 단위 {u:g} 머리글={lab[:6]}", flush=True)
        # 3) 공시지가 표
        if "land_official" not in out and "공시지가" in L:
            cg = first_col(lab, "공시지가")
            cb = first_col(lab, "장부")
            tot = next((r for r in body if re.fullmatch(r"(합\s*계|계|총\s*계)", (r[0] or "").strip())), None)
            g = val(tot, cg) if tot else sum(v for v in (val(r, cg) for r in body) if v)
            b = (val(tot, cb) if tot else sum(v for v in (val(r, cb) for r in body) if v)) if cb is not None else None
            if g and u:
                out["land_official"] = g * u
                if b:
                    out["land_official_book"] = b * u
                if debug:
                    print(f"    [공시지가] {g} (장부 {b}) 단위 {u:g}", flush=True)
    if "land_official" not in out:   # 문장: '토지의 공시지가는 123,456백만원'
        m = re.search(r"공시지가[^0-9]{0,40}?([\d,]{3,})\s*(백만원|천원|억원|원)", text)
        if m:
            v = DL.num(m.group(1))
            if v:
                out["land_official"] = v * UNIT[m.group(2)]
                if debug:
                    print(f"    [공시지가 문장] {m.group(0)[:80]}", flush=True)
    return out


def summarize(p, equity_won):
    """원 단위 원자료 → 억원 요약 + 시가 추정."""
    E = lambda w: None if w is None else round(w / 1e8, 1)   # noqa: E731
    lim = (equity_won or 0) * 20
    for k in ("land", "bldg", "inv_book", "inv_fv", "land_official", "land_official_book"):
        if p.get(k) is not None and (p[k] < 0 or (lim and p[k] > lim)):
            p = {**p, k: None}
    land, bldg = p.get("land"), p.get("bldg")
    ib, ifv = p.get("inv_book"), p.get("inv_fv")
    lo = p.get("land_official")
    if ib and ifv and not (0.05 <= ib / ifv <= 20):     # 장부가·공정가치 쌍이 말이 안 되면 표를 잘못 읽은 것
        ib = ifv = None
    partial = False
    if lo and land and not p.get("land_official_book") and lo / REAL_RATIO < 0.8 * land:
        partial, lo = True, None                          # 일부 필지의 공시지가만 밝힌 경우: 전체 토지 시가로 쓰지 않음
    if land is None and ib is None:
        return None
    land_mkt, land_how = None, "시가 공시 없음(장부가)"
    if p.get("land_reval") and land:
        land_mkt, land_how = land, "재평가모형(장부가 = 감정평가 시가)"
    elif lo:
        cover = p.get("land_official_book")
        land_mkt = lo / REAL_RATIO
        land_how = f"공시지가 {E(lo):,.0f}억 ÷ 현실화율 {REAL_RATIO*100:.1f}%"
        if cover and land and cover < land * 0.9:     # 공시지가가 일부 토지만 덮으면 나머지는 장부가
            land_mkt += land - cover
            land_how += f"(공시지가 공개분 장부 {E(cover):,.0f}억, 나머지는 장부가)"
    elif partial:
        land_how = "일부 필지 공시지가만 공시(전체 시가 추정 불가, 장부가)"
    book = (land or 0) + (bldg or 0) + (ib or 0)
    mkt = (land_mkt if land_mkt is not None else (land or 0)) + (bldg or 0) + (ifv if ifv is not None else (ib or 0))
    return {"land": E(land), "bldg": E(bldg), "inv_book": E(ib), "inv_fv": E(ifv), "land_official": E(lo),
            "land_mkt": E(land_mkt), "land_how": land_how, "land_reval": bool(p.get("land_reval")),
            "book": E(book), "mkt": E(mkt), "gain": E(mkt - book),
            "has_mkt": bool(land_mkt is not None and lo or p.get("land_reval") or ifv is not None)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=float, default=30, help="일. 새 사업보고서가 나왔는지 확인하는 주기")
    ap.add_argument("--budget", type=int, default=900)
    ap.add_argument("--minutes", type=float, default=40)
    ap.add_argument("--codes", default="")
    ap.add_argument("--debug-first", type=int, default=30)
    a = ap.parse_args()
    now = dt.datetime.now(KST)
    today = now.date()
    boards = H.dashboards()
    codes = sorted({c for _, cos in boards for c in cos})
    cache = H.jload(RAW / "cache.json", {}) or {}
    key = os.environ.get("DART_API_KEY", "")
    force = {c.strip() for c in a.codes.split(",") if c.strip()}
    if key:
        dart = H.Dart(key)

        def age(c):
            e = cache.get(c) or {}
            if not e.get("checked") or e.get("v") != CACHE_V:
                return 9e9
            return (now - dt.datetime.fromisoformat(e["checked"])).total_seconds() / 86400
        due = [c for c in codes if c in force or age(c) >= a.max_age]
        due.sort(key=lambda c: (c not in force, -age(c)))
        due = due[: max(a.budget, len(force))]
        cm = H.corp_codes(dart, due)
        print(f"[realestate] 회사 {len(codes)}곳 중 확인 대상 {len(due)}곳", flush=True)
        t0 = time.time()
        for i, c in enumerate(due):
            if c not in cm:
                continue
            if time.time() - t0 > a.minutes * 60:
                print("[realestate] 시간 예산 초과, 다음 실행에서 이어서", flush=True)
                break
            rep = annual_report(dart, cm[c], today)
            if dart.stop:
                print(f"[realestate] 중단: {dart.stop}", flush=True)
                break
            if rep is None:
                continue
            e = cache.get(c) or {}
            if rep and (rep["rcept_no"] != e.get("rcept_no") or e.get("v") != CACHE_V or c in force):
                x = DL.doc_xml(dart, rep["rcept_no"])
                if x is None:
                    continue
                dbg = c in force or i < a.debug_first
                if dbg:
                    print(f"  {c} {rep['report_nm'].strip()}", flush=True)
                e = {"rcept_no": rep["rcept_no"], "report": rep["report_nm"].strip(), "raw": parse_annual(x, dbg)}
                time.sleep(0.3)
            elif not rep:
                e = {"rcept_no": None, "report": "", "raw": {}}
            e["checked"] = now.isoformat(timespec="seconds")
            e["v"] = CACHE_V
            cache[c] = e
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{len(due)} (호출 {dart.calls})", flush=True)
                H.jsave(RAW / "cache.json", cache)
        H.jsave(RAW / "cache.json", cache)
        print(f"[realestate] DART 호출 {dart.calls}회", flush=True)
    else:
        print("[realestate] DART_API_KEY 없음 → 캐시로만 출력", flush=True)

    stamp = now.strftime("%Y-%m-%d %H:%M")
    for d, cos in boards:
        out = {"updated": stamp, "real_ratio": REAL_RATIO, "companies": {}}
        for c, v in cos.items():
            e = cache.get(c)
            if not e or not e.get("checked"):
                continue
            s = summarize(e.get("raw") or {}, (v.get("equity") or 0) * 1e6)
            rec = {"report": e.get("report", ""), "checked": e["checked"][:10]}
            if s:
                rec.update(s)
            else:
                rec["none"] = True
            out["companies"][c] = rec
        H.jsave(d / "realestate.json", out)
        n = sum(1 for r in out["companies"].values() if not r.get("none"))
        print(f"  {d.relative_to(ROOT)}/realestate.json: {len(out['companies'])}곳 (부동산 읽힘 {n})", flush=True)


if __name__ == "__main__":
    main()
