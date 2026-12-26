#!/usr/bin/env python3
"""모든 업종 대시보드의 회사별 배당 — 최근 10개 사업연도 주당배당금(보통주)·배당수익률·배당성향.

정보원: OpenDART '배당에 관한 사항'(alotMatter, 사업보고서 reprt_code=11011).
  보고서 한 건에 당기·전기·전전기 3년치가 있으므로 최신 사업연도(FY)·FY-3·FY-6·FY-9 보고서 4건으로 10년을 채운다.
  배당수익률은 회사가 공시한 '현금배당수익률(보통주)'(기준일 전 일정 기간 평균주가 기준)이고,
  현재가 기준 배당수익률은 화면(docs/shared/dividend.js)에서 최신 주당배당금 ÷ 실시간 주가로 따로 계산한다.

회사 목록: config/companies.json(화장품) + config/<업종>/companies.json 전부 → 새 업종도 자동 포함.
출력:   docs/data/dividends.json(화장품), docs/<업종>/data/dividends.json
캐시:   raw/dividends/store.json — 회사별 마지막 조회일. 7일이 지난 회사만 다시 받는다(매일 실행 시 하루 ~1/7).
키:     환경변수 DART_API_KEY. 키가 들어간 URL·값은 절대 출력하지 않는다(엔드포인트 이름만 로그).
사용:   python scripts/dividends.py [--industry all|semi|...] [--code 005930,000660] [--force] [--max 400]
표준 라이브러리만 사용. OpenDART 는 GitHub Actions(해외 IP)에서도 접속된다(11/29 확인).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "raw" / "dividends" / "store.json"
DART = "https://opendart.fss.or.kr/api"
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
TODAY = NOW.date()
STALE_DAYS = 7
ARGV = sys.argv[1:]
KINDS, BADVAL, INCONS = set(), set(), set()  # 점검용 로그(공시 원문 표기만, 키 없음)


def arg(name, default=None):
    return ARGV[ARGV.index(name) + 1] if name in ARGV and ARGV.index(name) + 1 < len(ARGV) else default


def log(*a):
    print("[dividends]", *a, flush=True)


class LimitExceeded(Exception):
    pass


def get(path, params, raw=False):
    """키는 params 로만 넘기고, 실패해도 엔드포인트 이름과 예외 종류만 출력한다."""
    q = urllib.parse.urlencode(params)
    for i in range(3):
        try:
            req = urllib.request.Request(f"{DART}/{path}?{q}", headers={"User-Agent": "kdash-dividends/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
            if raw:
                return body
            j = json.loads(body.decode("utf-8", errors="replace"))
            if j.get("status") == "020":
                raise LimitExceeded("요청 한도 초과")
            return j
        except LimitExceeded:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"  {path} 실패 {i + 1}/3: {type(e).__name__}")
            time.sleep(2 * (i + 1))
    return None


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if s in ("", "-", "−", "–"):
        return 0  # 보고서에 행은 있는데 '-' → 그 해 배당 없음
    m = re.match(r"^\(?(-?\d+(?:\.\d+)?)", s)  # '700원', '700(주1)' 같은 표기도 숫자만
    if not m:
        return None
    t = m.group(1)
    return float(t) if "." in t else int(t)


def _n(s):
    return (s or "").replace(" ", "")


# ------------------------------------------------------------------ 회사 목록
def industries():
    out = [("cosmetics", ROOT / "config" / "companies.json", ROOT / "docs" / "data")]
    for p in sorted((ROOT / "config").glob("*/companies.json")):
        ind = p.parent.name
        if (ROOT / "docs" / ind).is_dir():
            out.append((ind, p, ROOT / "docs" / ind / "data"))
    want = arg("--industry", "all")
    return [x for x in out if want in ("all", x[0])]


def load_companies(path):
    try:
        return [c for c in json.loads(path.read_text("utf-8")) if c.get("code") and not c.get("foreign")]
    except Exception as e:  # noqa: BLE001
        log("목록 읽기 실패", path.name, type(e).__name__)
        return []


def corp_codes(key):
    body = get("corpCode.xml", {"crtfc_key": key}, raw=True)
    if not body or body[:2] != b"PK":
        return {}
    z = zipfile.ZipFile(io.BytesIO(body))
    root = ET.fromstring(z.read(z.namelist()[0]))
    return {(el.findtext("stock_code") or "").strip(): el.findtext("corp_code")
            for el in root.iter("list") if (el.findtext("stock_code") or "").strip()}


# ------------------------------------------------------------------ 배당
def alot(key, corp, year):
    """사업보고서 1건 → {연도: {dps, yield, payout, total}}. 보고서가 없으면 None."""
    j = get("alotMatter.json", {"crtfc_key": key, "corp_code": corp, "bsns_year": year, "reprt_code": "11011"})
    time.sleep(0.15)
    if not j or j.get("status") != "000" or not j.get("list"):
        return None
    out, stlm = {}, None
    # 종류 칸 해석 (12/3 실제 표기 점검 결과 반영)
    #  - 보통주 행 우선순위: '보통…'·'의결권 있는…'(2) > 종류 표시가 없거나 '-' 등(1)
    #  - 우선주·종류주·상환전환주·기타주식·'의결권 없는 주식'은 주당배당금·수익률에서 뺀다
    #  - '기말배당금'·'중간, 분기배당금'처럼 시기별로 나눠 적은 회사는 둘을 더해 연간 합계로 본다
    rank, parts, pref_paid = {}, {}, set()
    for r in j["list"]:
        se, kind = _n(r.get("se")), _n(r.get("stock_knd"))
        fld = ("dps" if "주당현금배당금" in se else
               "yield" if "현금배당수익률" in se else
               "payout" if "현금배당성향" in se else
               "total" if "현금배당금총액" in se else None)
        stlm = stlm or (r.get("stlm_dt") or "").strip() or None
        if not fld:
            continue
        per_share = fld in ("dps", "yield")
        part = per_share and any(w in kind for w in ("기말", "중간", "분기"))
        excluded = per_share and not part and (any(w in kind for w in ("우선", "종류", "기타", "상환", "없는")) or kind == "우")
        if excluded:
            if fld == "dps":  # 우선주·상환전환주에만 준 해는 보통주 0이 맞다(총액>0 검사에서 빼려고 기록)
                for col, yy in (("thstrm", year), ("frmtrm", year - 1), ("lwfr", year - 2)):
                    if (num(r.get(col)) or 0) > 0:
                        pref_paid.add(str(yy))
            continue
        pr = 2 if (kind.startswith("보통") or kind.startswith("의결권있") or kind.startswith("의결권이있")) else 1
        if per_share and pr == 1 and not part and kind not in ("", "-"):
            KINDS.add(r.get("stock_knd") or "")
        for col, yy in (("thstrm", year), ("frmtrm", year - 1), ("lwfr", year - 2)):
            if col not in r:
                continue
            v = num(r.get(col))
            if v is None:
                BADVAL.add(f"{se}={r.get(col)}")
                continue
            if part:
                parts[(yy, fld)] = parts.get((yy, fld), 0) + v
                continue
            d = out.setdefault(str(yy), {})
            if fld not in d or pr > rank.get((yy, fld), 0):
                d[fld] = v
                rank[(yy, fld)] = pr
    for (yy, fld), v in parts.items():
        d = out.setdefault(str(yy), {})
        if fld not in d or (not d[fld] and v):  # 보통주 행이 '-'(0)인데 시기별 행에 금액이 있으면 그 합계
            d[fld] = round(v, 2) if isinstance(v, float) else v
    # 배당금 총액은 있는데 주당배당금이 0이면 표기가 어긋난 것 → 0(무배당)으로 두지 않고 비워 두고 원문 표기를 로그로 남긴다
    for yy, d in out.items():
        if d.get("dps") == 0 and (d.get("total") or 0) > 0 and yy not in pref_paid:
            d["dps"] = None
            INCONS.add(f"{corp}/{year}:" + "|".join(f"{_n(r.get('se'))}[{r.get('stock_knd')}]={r.get('thstrm')}" for r in j["list"] if "주당" in _n(r.get("se")))[:300])
    return {"years": out, "stlm": stlm}


def fetch_company(key, corp, n_years=10):
    """최신 사업연도를 찾아(작년 → 재작년) 3년 간격 보고서 4건(FY, FY-3, FY-6, FY-9)으로 10개년.
    보고서 한 건에 당기·전기·전전기가 있으므로 4건이면 FY-11~FY까지 받고 최근 10년만 남긴다(12/4 채진 요청: 5년 → 10년)."""
    latest, rep = None, None
    for y in (TODAY.year - 1, TODAY.year - 2):
        rep = alot(key, corp, y)
        if rep:
            latest = y
            break
    if not rep:
        return None
    years = dict(rep["years"])
    for back in range(3, n_years, 3):
        old = alot(key, corp, latest - back)
        if not old:
            continue
        for yy, d in old["years"].items():
            for k, v in d.items():
                years.setdefault(yy, {}).setdefault(k, v)  # 최신 보고서 값(재작성 포함) 우선
    keep = [str(y) for y in range(latest - n_years + 1, latest + 1)]
    return {"fy": latest, "stlm": rep["stlm"], "years": {y: years[y] for y in keep if y in years}}


def main():
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        log("DART_API_KEY 없음 — 기존 캐시로 출력만 다시 만든다")
    store = json.loads(STORE.read_text("utf-8")) if STORE.exists() else {}
    inds = industries()
    only = set((arg("--code") or "").split(",")) - {""}
    force = "--force" in ARGV
    budget = int(arg("--max", "0") or 0)  # 0이면 제한 없음

    todo, seen = [], set()
    for _, path, _ in inds:
        for c in load_companies(path):
            if only and c["code"] not in only:
                continue
            s = store.get(c["code"]) or {}
            age = (TODAY - dt.date.fromisoformat(s["fetched"])).days if s.get("fetched") else 999
            if force or age >= STALE_DAYS or (s.get("years") and s.get("span") != 10):
                if c["code"] not in seen:
                    seen.add(c["code"])
                    todo.append(c)
    todo.sort(key=lambda c: (store.get(c["code"]) or {}).get("fetched") or "")  # 오래된 것부터
    if budget:
        todo = todo[:budget]

    done = fail = 0
    if key and todo:
        cc = corp_codes(key)
        log(f"고유번호 {len(cc)}개, 조회 대상 {len(todo)}개사")
        for i, c in enumerate(todo):
            corp = cc.get(c["code"])
            if not corp:
                fail += 1
                continue
            try:
                r = fetch_company(key, corp)
            except LimitExceeded:
                log("DART 일일 한도 — 여기까지 저장")
                break
            if r:
                store[c["code"]] = {"name": c.get("name"), "fetched": TODAY.isoformat(), "span": 10, **r}
                done += 1
            else:
                # 보고서가 없는 회사(신규 상장 등)도 다시 매일 두드리지 않도록 조회일만 남긴다
                store.setdefault(c["code"], {"name": c.get("name")})["fetched"] = TODAY.isoformat()
                fail += 1
            if (i + 1) % 50 == 0:
                log(f"  {i + 1}/{len(todo)}")
        STORE.parent.mkdir(parents=True, exist_ok=True)
        STORE.write_text(json.dumps(store, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
    log(f"받음 {done}, 보고서 없음/실패 {fail}")
    if KINDS:
        log("보통주로 본 종류 표기:", sorted(KINDS)[:20])
    if BADVAL:
        log("숫자로 못 읽은 값:", sorted(BADVAL)[:20])
    for x in sorted(INCONS)[:30]:
        log("총액>0인데 주당 0:", x)

    # 주식수 변경(분할·병합·무상증자) 보정: 과거 주당배당금을 지금 주식 1주 기준으로(scripts/divadjust.py).
    # 원본 store는 공시 그대로 두고, 화면용 출력과 raw/dividends/adjust.json(리포트 빌드가 씀)에만 반영한다.
    import copy
    import divadjust
    adj_all, warns = {}, []
    # 수정주가·주식수·현재가는 모든 업종에서 모아 쓴다(한 회사가 여러 업종에 있어도 같은 보정이 나오게).
    px, val = {}, {}
    for d in sorted((ROOT / "docs").glob("**/data")):
        try:
            for k, v in (json.loads((d / "stock_hist.json").read_text("utf-8")).get("series") or {}).items():
                if v and v.get("months") and len(v["months"]) > len((px.get(k) or {}).get("months") or []):
                    px[k] = v
        except Exception:  # noqa: BLE001
            pass
        try:
            for k, v in (json.loads((d / "valuation.json").read_text("utf-8")).get("companies") or {}).items():
                if isinstance(v, dict) and v.get("price") and (v.get("shares") or v.get("shares_check")):
                    val.setdefault(k, v)
        except Exception:  # noqa: BLE001
            pass
    for ind, path, outdir in inds:
        cos = {}
        for c in load_companies(path):
            s = store.get(c["code"])
            if s and s.get("years"):
                row = {k: copy.deepcopy(s.get(k)) for k in ("fy", "stlm", "fetched", "years")}
                v = val.get(c["code"]) or {}
                sh = (v.get("shares_check") or {}).get("dart_common") or v.get("shares")
                fac = {}
                if px.get(c["code"]) and sh:
                    fac, _ = divadjust.factors(row["years"], px[c["code"]], sh)
                divadjust.apply(row["years"], fac)
                if fac:
                    row["adj_note"] = divadjust.describe(fac)
                    adj_all[c["code"]] = fac
                w = divadjust.warn_yield(row["years"], v.get("price"))
                if w:
                    row["warn"] = w
                    warns.append((c["code"], c.get("name"), w))
                cos[c["code"]] = row
        if not outdir.is_dir():
            continue
        out = {"updated": NOW.strftime("%Y-%m-%d %H:%M"),
               "source": "OpenDART 사업보고서 '배당에 관한 사항'(보통주 주당 현금배당금·현금배당수익률·현금배당성향)",
               "companies": cos}
        (outdir / "dividends.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
        log(f"{ind}: {len(cos)}개사 → {(outdir / 'dividends.json').relative_to(ROOT)}")
    (ROOT / "raw" / "dividends" / "adjust.json").write_text(
        json.dumps(dict(sorted(adj_all.items())), ensure_ascii=False, indent=0), "utf-8")
    log(f"주식수 변경 보정 {len(adj_all)}개사 → raw/dividends/adjust.json")
    for code, name, w in warns:
        log("배당수익률 점검:", code, name, w)


if __name__ == "__main__":
    main()
