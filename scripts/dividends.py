#!/usr/bin/env python3
"""모든 업종 대시보드의 회사별 배당 — 최근 10개 사업연도 주당배당금(보통주)·배당수익률·배당성향.

정보원: OpenDART '배당에 관한 사항'(alotMatter, 사업보고서 reprt_code=11011).
  보고서 한 건에 당기·전기·전전기 3년치가 있으므로 최신 사업연도(FY)·FY-3·FY-6·FY-9 보고서 4건으로 10년을 채운다
  (상장 전이라 옛 보고서가 없으면 있는 만큼만).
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
SPAN = 10  # 보여 줄 사업연도 수. 저장본의 span 이 이보다 작으면 다시 받는다.
ARGV = sys.argv[1:]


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
    if s in ("", "-"):
        return 0  # 보고서에 행은 있는데 '-' → 그 해 배당 없음
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return None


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
    for r in j["list"]:
        se, kind = _n(r.get("se")), _n(r.get("stock_knd"))
        common = not kind or kind.startswith("보통")
        fld = ("dps" if "주당현금배당금" in se and common else
               "yield" if "현금배당수익률" in se and common else
               "payout" if "현금배당성향" in se else
               "total" if "현금배당금총액" in se else None)
        stlm = stlm or (r.get("stlm_dt") or "").strip() or None
        if not fld:
            continue
        for col, yy in (("thstrm", year), ("frmtrm", year - 1), ("lwfr", year - 2)):
            if col not in r:
                continue
            v = num(r.get(col))
            if v is not None:
                out.setdefault(str(yy), {}).setdefault(fld, v)
    return {"years": out, "stlm": stlm}


def fetch_company(key, corp):
    """최신 사업연도를 찾아(작년 → 재작년) 그 보고서부터 3년 간격으로 거슬러 올라가 10개년."""
    latest, rep = None, None
    for y in (TODAY.year - 1, TODAY.year - 2):
        rep = alot(key, corp, y)
        if rep:
            latest = y
            break
    if not rep:
        return None
    years = dict(rep["years"])
    for back in range(3, SPAN, 3):  # FY-3, FY-6, FY-9
        old = alot(key, corp, latest - back)
        if not old:
            break  # 그 전 보고서가 없으면(상장 전 등) 더 오래된 것도 없다
        for yy, d in old["years"].items():
            for k, v in d.items():
                years.setdefault(yy, {}).setdefault(k, v)  # 최신 보고서 값(재작성 포함) 우선
    keep = [str(y) for y in range(latest - SPAN + 1, latest + 1)]
    return {"fy": latest, "span": SPAN, "stlm": rep["stlm"], "years": {y: years[y] for y in keep if y in years}}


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
            short = s.get("years") is not None and (s.get("span") or 5) < SPAN  # 5년치로 받은 회사 → 10년치로 다시
            if force or short or age >= STALE_DAYS:
                if c["code"] not in seen:
                    seen.add(c["code"])
                    todo.append(c)
    todo.sort(key=lambda c: ((store.get(c["code"]) or {}).get("span") or 0, (store.get(c["code"]) or {}).get("fetched") or ""))  # 오래된 것부터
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
                store[c["code"]] = {"name": c.get("name"), "fetched": TODAY.isoformat(), **r}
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

    for ind, path, outdir in inds:
        cos = {}
        for c in load_companies(path):
            s = store.get(c["code"])
            if s and s.get("years"):
                cos[c["code"]] = {k: s.get(k) for k in ("fy", "span", "stlm", "fetched", "years")}
        if not outdir.is_dir():
            continue
        out = {"updated": NOW.strftime("%Y-%m-%d %H:%M"),
               "source": "OpenDART 사업보고서 '배당에 관한 사항'(보통주 주당 현금배당금·현금배당수익률·현금배당성향)",
               "companies": cos}
        (outdir / "dividends.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
        log(f"{ind}: {len(cos)}개사 → {(outdir / 'dividends.json').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
