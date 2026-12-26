"""회사 '한 장 요약'·'어떤 회사인가' 화면용 DART 자료 수집 (한섬 AI 리포트 역엔지니어링, 2026-12-25 채진 요청 재실행).

모든 대시보드 회사(docs/*/data/valuation.json)에 공통. OpenDART 구조화 API만 쓴다(본문 파싱 없음).
  - company.json            : 설립일·대표이사·홈페이지·결산월
  - hyslrSttus.json         : 최대주주 및 특수관계인 지분(최근 사업보고서)
  - exctvSttus.json         : 임원 현황(등기임원·대표·최대주주와의 관계·주요 경력)
  - tesstkAcqsDspsSttus.json: 자기주식 취득·처분·소각 수량(최근 3개 사업연도)
  - fnlttSinglAcntAll.json  : 연결(없으면 별도) 현금흐름표 → 영업현금흐름·CAPEX(유형+무형)·자사주 매입·배당 지급·감가상각비 10년
  - list.json (거래소공시)  : '기업가치 제고 계획' 공시 목록(이행현황 포함) — 원문 링크
결과: raw/profile/<코드>.json  (scripts/profile/build.py가 config/profile 원고와 합쳐 docs/report/data/prof/<코드>.json 생성,
      scripts/report/build.py는 연간 실적에 비어 있는 capex·buyback·dep를 이 파일로 채운다)

보안: 키가 들어간 URL은 절대 출력하지 않는다(holdings.Dart.call은 예외 종류만 출력).
사용: python scripts/profile/collect.py [--budget 2500] [--max-age 30] [--codes 020000,...]
  budget = 이번 실행 DART 호출 상한(하루 한도 2만 건을 다른 작업과 나눠 씀).
"""
import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import holdings as H  # noqa: E402

ROOT = H.ROOT
OUT = ROOT / "raw" / "profile"
KST = H.KST
VER = 1

# 현금흐름표 계정: (XBRL id 목록, 이름 조각 목록) — 이름은 공백 제거 후 비교
CF_TOTAL = {
    "ocf": (["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동으로인한현금흐름", "영업활동으로인한순현금흐름"]),
    "capex": (["ifrs-full_PurchaseOfPropertyPlantAndEquipment"], ["유형자산의취득", "유형자산취득"]),
    "capex_intang": (["ifrs-full_PurchaseOfIntangibleAssets"], ["무형자산의취득", "무형자산취득"]),
    "inv_re": (["ifrs-full_PurchaseOfInvestmentProperty"], ["투자부동산의취득", "투자부동산취득"]),
    "buyback": (["ifrs-full_PaymentsToAcquireOrRedeemEntitysShares"], ["자기주식의취득", "자기주식취득", "자기주식의매입"]),
    "div_paid": (["ifrs-full_DividendsPaidClassifiedAsFinancingActivities", "ifrs-full_DividendsPaid"], ["배당금의지급", "배당금지급", "현금배당금의지급"]),
    "dep": ([], ["감가상각비"]),
    "amort": ([], ["무형자산상각비"]),
}
# 유형자산 합계 행이 없는 회사는 항목별 취득을 더한다
PPE_PARTS = ["토지의취득", "건물의취득", "구축물의취득", "기계장치의취득", "차량운반구의취득", "공구와기구의취득", "비품의취득",
             "집기비품의취득", "건설중인자산의취득", "기타유형자산의취득", "공기구비품의취득", "시설장치의취득", "선박의취득"]


class Dart(H.Dart):
    """holdings.Dart + 긴 제한 시간(해외 IP에서 DART가 느릴 때) + 연속 실패 시 중단(12/26 첫 실행에서 30분 동안 재시도만 함)."""
    def __init__(self, key):
        super().__init__(key)
        self.fails = 0

    def call(self, name, params, raw=False):
        import json as _j
        import time as _t
        import urllib.parse as _p
        import urllib.request as _r
        if self.stop:
            return None
        url = H.API + name + "?" + _p.urlencode({"crtfc_key": self.key, **params})
        for i in range(2):
            try:
                with _r.urlopen(_r.Request(url, headers={"User-Agent": "kdash-profile/1.0"}), timeout=90) as r:
                    b = r.read()
                self.calls += 1
                self.fails = 0
                return b if raw else _j.loads(b.decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                print(f"  {name} 재시도 {i + 1}: {type(e).__name__}", flush=True)   # URL(키 포함)은 출력하지 않음
                _t.sleep(3 + 5 * i)
        self.fails += 1
        if self.fails >= 4:
            self.stop = "DART 연속 응답 없음 — 다음 실행에 이어서"
        return None


def cached_corp_codes(need):
    """저장소에 있는 고유번호 캐시들을 먼저 쓰고, 빠진 회사만 DART corpCode.xml로 받는다."""
    cm = {}
    for p in (ROOT / "raw").glob("*/corp_codes.json"):
        d = H.jload(p, {}) or {}
        if isinstance(d, dict):
            cm.update({k: v for k, v in d.items() if isinstance(v, str) and len(k) == 6})
    return cm


def ns(s):
    return "".join(str(s or "").split())


def amt(s):
    s = str(s or "").replace(",", "").strip()
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def cf_year(dart, corp, year):
    """한 해 사업보고서 현금흐름표 → {당기연도: {...}, 전기연도: {...}} (백만원)."""
    for fs in ("CFS", "OFS"):
        j = dart.call("fnlttSinglAcntAll.json", {"corp_code": corp, "bsns_year": str(year), "reprt_code": "11011", "fs_div": fs})
        if not j:
            return None
        st = j.get("status")
        if st in ("010", "011", "012", "020", "901"):
            dart.stop = f"DART 응답 {st}"
            return None
        rows = [r for r in (j.get("list") or []) if r.get("sj_div") == "CF"]
        if not rows:
            continue
        out = {str(year): {"_fs": fs}, str(year - 1): {"_fs": fs}}
        for col, y in (("thstrm_amount", year), ("frmtrm_amount", year - 1)):
            rec = out[str(y)]
            for f, (ids, nms) in CF_TOTAL.items():
                hit = [r for r in rows if r.get("account_id") in ids]
                if not hit:
                    hit = [r for r in rows if any(ns(r.get("account_nm")) == n or ns(r.get("account_nm")).startswith(n) for n in nms)]
                if f in ("dep", "amort"):   # 조정 항목 중 첫 줄만(사용권자산 감가상각 등 중복 방지)
                    hit = hit[:1]
                vals = [amt(r.get(col)) for r in hit]
                vals = [v for v in vals if v is not None]
                if vals:
                    v = vals[0] if f in ("ocf",) else sum(abs(x) for x in vals)
                    rec[f] = round(v / 1e6)
            if "capex" not in rec:
                parts = [amt(r.get(col)) for r in rows if any(ns(r.get("account_nm")).startswith(p) for p in PPE_PARTS)]
                parts = [abs(v) for v in parts if v is not None]
                if parts:
                    rec["capex"] = round(sum(parts) / 1e6)
                    rec["_capex_parts"] = True
        return out
    return {}


def latest_annual_year(today):
    # 사업보고서는 3월 말까지 제출 → 4월부터 직전 연도
    return today.year - 1 if today.month >= 4 else today.year - 2


def first_list(j):
    return (j or {}).get("list") or []


def collect_one(dart, corp, code, prev, today, cf_years_have):
    y = latest_annual_year(today)
    rec = {"v": VER, "code": code, "fetched": today.isoformat()}
    j = dart.call("company.json", {"corp_code": corp})
    if j and j.get("status") == "000":
        rec["company"] = {k: j.get(k) for k in ("corp_name", "ceo_nm", "est_dt", "hm_url", "ir_url", "acc_mt", "induty_code", "adres")}
    # 최대주주·임원: 최근 사업보고서, 없으면 그 전 해
    for yy in (y, y - 1):
        j = dart.call("hyslrSttus.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": "11011"})
        L = first_list(j)
        if L:
            rec["holders"] = {"year": yy, "list": [{"nm": r.get("nm"), "rel": r.get("relate"), "kind": r.get("stock_knd"),
                                                    "pct": amt(r.get("trmend_posesn_stock_qota_rt")), "qty": amt(r.get("trmend_posesn_stock_co"))}
                                                   for r in L]}
            break
    for yy in (y, y - 1):
        j = dart.call("exctvSttus.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": "11011"})
        L = first_list(j)
        if L:
            keep = []
            for r in L:
                reg = (r.get("rgist_exctv_at") or "")
                pos = r.get("ofcps") or ""
                if ("미등기" not in reg and reg.strip() not in ("", "-")) or "대표" in pos:   # 사내·사외·기타비상무이사 + 대표
                    keep.append({k: r.get(k) for k in ("nm", "sexdstn", "birth_ym", "ofcps", "rgist_exctv_at", "fte_at", "chrg_job",
                                                       "main_career", "mxmm_shrholdr_relate", "hffc_pd", "tenure_end_on")})
            rec["execs"] = {"year": yy, "list": keep[:15], "n_all": len(L)}
            break
    # 자기주식(최근 3개 연도)
    ts = []
    for yy in (y, y - 1, y - 2):
        j = dart.call("tesstkAcqsDspsSttus.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": "11011"})
        L = first_list(j)
        tot = [r for r in L if ns(r.get("acqs_mth1")) in ("총계", "합계") or ns(r.get("acqs_mth2")) in ("총계", "합계")]
        com = [r for r in tot if "보통" in (r.get("stock_knd") or "")] or tot
        if com:
            r = com[0]
            ts.append({"year": yy, "begin": amt(r.get("bsis_qy")), "acq": amt(r.get("change_qy_acqs")), "disp": amt(r.get("change_qy_dsps")),
                       "burn": amt(r.get("change_qy_incnr")), "end": amt(r.get("trmend_qy"))})
    if ts:
        rec["treasury"] = ts
    # 기업가치 제고 계획 공시(2024-05~)
    vu, page = [], 1
    while page <= 4:
        j = dart.call("list.json", {"corp_code": corp, "bgn_de": "20240501", "end_de": today.strftime("%Y%m%d"),
                                    "pblntf_ty": "I", "page_no": page, "page_count": 100})
        L = first_list(j)
        for r in L:
            nm = r.get("report_nm") or ""
            if "기업가치" in nm and "제고" in nm:
                vu.append({"date": r.get("rcept_dt"), "title": " ".join(nm.split()), "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={r.get('rcept_no')}"})
        if not j or page >= int(j.get("total_page") or 1):
            break
        page += 1
    rec["valueup"] = sorted(vu, key=lambda x: x["date"] or "", reverse=True)
    # 현금흐름 10년(당기·전기 두 해씩 → 2년 간격 호출). 이미 있는 해는 다시 부르지 않는다(최근 해는 항상 갱신)
    cf = dict((prev or {}).get("cf") or {})
    for yy in range(y, y - 11, -2):
        if str(yy) in cf and str(yy - 1) in cf and yy != y:
            continue
        if str(yy) in cf_years_have and str(yy - 1) in cf_years_have and yy != y:
            continue
        r = cf_year(dart, corp, yy)
        if r is None:
            break
        for k, v in r.items():
            if len(v) > 1:
                cf.setdefault(k, {}).update(v)
        if dart.stop:
            break
    if cf:
        rec["cf"] = dict(sorted(cf.items()))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=2500, help="이번 실행 DART 호출 상한")
    ap.add_argument("--max-age", type=float, default=30, help="일. 이보다 오래된 회사만 다시 조회")
    ap.add_argument("--codes", default="")
    a = ap.parse_args()
    today = dt.datetime.now(KST).date()
    boards = H.dashboards()
    mcap = {}
    for _, cos in boards:
        for c, v in cos.items():
            mcap[c] = max(mcap.get(c, 0), v.get("mcap_eff") or v.get("mcap") or 0)
    force = [c.strip() for c in a.codes.split(",") if c.strip()]
    key = os.environ.get("DART_API_KEY", "")
    if not key:
        print("[profile] DART_API_KEY 없음 → 건너뜀", flush=True)
        return

    def age(c):
        p = H.jload(OUT / f"{c}.json", {}) or {}
        f = p.get("fetched")
        if not f or p.get("v") != VER:
            return 1e9
        return (today - dt.date.fromisoformat(f)).days

    due = force or [c for c in sorted(mcap, key=lambda c: -mcap[c]) if age(c) >= a.max_age]
    due.sort(key=lambda c: (age(c) < 1e9, -mcap.get(c, 0)))   # 한 번도 안 받은 회사 먼저, 그다음 시총순
    print(f"[profile] 회사 {len(mcap)}곳 중 조회 대상 {len(due)}곳, 호출 상한 {a.budget}", flush=True)
    dart = Dart(key)
    cm = cached_corp_codes(due)
    miss = [c for c in due[:600] if c not in cm]
    if miss:
        cm.update(H.corp_codes(dart, miss) or {})
        dart.stop, dart.fails = None, 0   # corpCode 실패는 캐시로 계속
    print(f"[profile] 고유번호 {sum(1 for c in due if c in cm)}/{len(due)}곳 확보", flush=True)
    n = 0
    for code in due:
        if dart.calls >= a.budget or dart.stop:
            break
        corp = cm.get(code)
        if not corp:
            continue
        prev = H.jload(OUT / f"{code}.json", {}) or {}
        rep = H.jload(ROOT / "docs" / "report" / "data" / "c" / f"{code}.json", {}) or {}
        have = {y for y, d in (rep.get("annual") or {}).items() if d.get("capex") is not None and d.get("ocf") is not None}
        try:
            rec = collect_one(dart, corp, code, prev, today, have)
        except Exception as e:  # noqa: BLE001
            print(f"  {code} 실패: {type(e).__name__}", flush=True)
            continue
        H.jsave(OUT / f"{code}.json", rec)
        n += 1
        if n % 25 == 0:
            print(f"  {n}곳 완료, DART 호출 {dart.calls}", flush=True)
    print(f"[profile] {n}곳 저장, DART 호출 {dart.calls}{' · 중단: ' + dart.stop if dart.stop else ''}", flush=True)


if __name__ == "__main__":
    main()
