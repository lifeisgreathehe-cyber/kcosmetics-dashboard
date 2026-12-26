#!/usr/bin/env python3
"""분기 현금흐름(영업현금흐름·CAPEX·감가상각비) — 모든 업종 대시보드의 분기 실적표·분기 추이 차트용 (2026-12-25, 채진 11/23 요청).

정보원: OpenDART 단일회사 전체 재무제표(fnlttSinglAcntAll). 현금흐름표는 분기·반기·3분기 보고서에 '올해 누적'으로 적히므로
        분기 값 = 이번 누적 − 직전 누적 (1분기는 누적 그대로, 4분기 = 사업보고서 연간 − 3분기 누적). 연결 우선, 없으면 별도.
계정:   scripts/report/collect_dart.py 의 CF 표(영업활동현금흐름·유형자산의 취득)와 '감가상각'·'무형자산상각' 행.
        감가상각비는 현금흐름표 본문에 따로 적은 회사만 잡힌다(주석에만 있는 회사는 비어 있음).
회사:   config/companies.json(화장품) + config/<업종>/companies.json 전부 → 새 업종 자동 포함.
출력:   docs/data/qcf.json(화장품), docs/<업종>/data/qcf.json  {"updated", "companies": {코드: {"2026Q3": {ocf, capex, dep}}}} 단위 백만원
캐시:   raw/qcf/store.json — 회사·보고서별 누적값과 '자료 없음' 기록(최근 1년 보고서는 7일 뒤 재시도).
순서:   최신 분기부터 모든 회사를 채운 뒤 과거로(하루 호출 한도 안에서 최근 4분기 합이 먼저 완성되게).
키:     환경변수 DART_API_KEY. 키가 들어간 URL·값은 절대 출력하지 않는다(엔드포인트 이름과 회사 코드만 로그).
사용:   python scripts/qcf.py [--industry all|semi|...] [--code 005930] [--years 4] [--max-calls 6000]
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "report"))
import collect_dart as cd  # noqa: E402  (get·num·companies·corp_codes·CF·pick·_n 재사용)

STORE = ROOT / "raw" / "qcf" / "store.json"
ARGV = sys.argv[1:]
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()
REPRT = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}   # 1분기·반기·3분기·사업보고서
DUE = {1: (5, 20), 2: (8, 20), 3: (11, 20), 4: (4, 5)}                          # 이 날짜 뒤면 보고서가 나왔다고 봄(4분기는 다음 해)


def arg(name, default=None):
    return ARGV[ARGV.index(name) + 1] if name in ARGV and ARGV.index(name) + 1 < len(ARGV) else default


def log(*a):
    print("[qcf]", *a, flush=True)


def quarters(years):
    """보고서가 나왔을 분기들, 최신부터."""
    out = []
    for y in range(TODAY.year, TODAY.year - years - 1, -1):
        for q in (4, 3, 2, 1):
            m, d = DUE[q]
            due = dt.date(y + 1 if q == 4 else y, m, d)
            if due <= TODAY:
                out.append((y, q))
    return out


def ytd(rows):
    """현금흐름표 행 → {ocf, capex, dep} (백만원, 올해 누적)."""
    cf = [r for r in rows if r.get("sj_div") == "CF"]
    out = {}
    for f in ("ocf", "capex"):
        v = cd.pick(cf, cd.CF[f], "thstrm_amount")
        if v is not None:
            out[f] = abs(v) if f == "capex" else v
    def is_dep(nm):
        nm = cd._n(nm)
        return ("감가상각" in nm or "상각비" in nm) and "누계" not in nm and "환입" not in nm
    dep = [cd.num(r.get("thstrm_amount")) for r in cf if is_dep(r.get("account_nm"))]
    dep = [x for x in dep if x is not None]
    if dep:
        out["dep"] = sum(abs(x) for x in dep)
    return {k: round(v / 1_000_000) for k, v in out.items()}


def fetch(key, corp, y, q):
    """(fs, 누적값) 또는 (None, None). 데이터 없음은 ('none', None)."""
    for fs in ("CFS", "OFS"):
        j = cd.get("fnlttSinglAcntAll.json", {"crtfc_key": key, "corp_code": corp, "bsns_year": y,
                                               "reprt_code": REPRT[q], "fs_div": fs})
        time.sleep(0.12)
        if j is None:
            return None, None
        if j.get("status") == "000" and j.get("list"):
            v = ytd(j["list"])
            if v:
                return fs, v
    return "none", None


def build_outputs(store, cos):
    by_ind = {}
    for c in cos:
        by_ind.setdefault(c["industry"], []).append(c["code"])
    # 다른 업종에도 같은 회사가 있으면 같은 값을 넣는다
    for p in sorted((ROOT / "config").glob("*/companies.json")):
        try:
            for c in json.loads(p.read_text("utf-8")):
                if c.get("code") and c["code"] not in by_ind.get(p.parent.name, []):
                    by_ind.setdefault(p.parent.name, []).append(c["code"])
        except Exception:  # noqa: BLE001
            pass
    for ind, codes in by_ind.items():
        res = {}
        for code in codes:
            Y = (store.get(code) or {}).get("ytd") or {}
            o = {}
            for k in sorted(Y):
                y, q = int(k[:4]), int(k[5])
                cur = Y[k]
                if q == 1:
                    prev = {}
                else:
                    prev = Y.get(f"{y}Q{q - 1}")
                    if prev is None or prev.get("fs") != cur.get("fs"):
                        continue
                r = {}
                for f in ("ocf", "capex", "dep"):
                    a, b = cur.get(f), (prev.get(f) if q > 1 else 0)
                    if a is not None and b is not None:
                        r[f] = a - b
                if r:
                    o[k] = r
            if o:
                res[code] = o
        out = ROOT / "docs" / ("data" if ind == "cosmetics" else f"{ind}/data") / "qcf.json"
        if not out.parent.exists():
            continue
        out.write_text(json.dumps({"updated": TODAY.isoformat(), "unit": "백만원",
                                   "source": "OpenDART 단일회사 전체 재무제표(현금흐름표, 누적값 차이)",
                                   "companies": res}, ensure_ascii=False, separators=(",", ":")), "utf-8")
        log(f"{ind}: {len(res)}개사 → {out.relative_to(ROOT)}")


def main():
    key = os.environ.get("DART_API_KEY", "").strip()
    store = json.loads(STORE.read_text("utf-8")) if STORE.exists() else {}
    cos = cd.companies()
    if not key:
        log("DART_API_KEY 없음 — 저장된 값이 있으면 출력만 다시 만들어요")
        if store:
            build_outputs(store, cos)
        return 0
    cc = cd.corp_codes(key)
    if not cc:
        log("회사 고유번호 목록을 받지 못했어요")
        return 1
    years = int(arg("--years", "4"))
    maxc = int(arg("--max-calls", "6000"))
    start = cd.CALLS
    done = 0
    try:
        for (y, q) in quarters(years):
            k = f"{y}Q{q}"
            recent = (TODAY - dt.date(y, min(12, q * 3), 28)).days < 400
            for c in cos:
                code = c["code"]
                corp = cc.get(code)
                if not corp:
                    continue
                s = store.setdefault(code, {"ytd": {}, "none": {}})
                if k in s["ytd"]:
                    continue
                t = s["none"].get(k)
                if t and (not recent or (TODAY - dt.date.fromisoformat(t)).days < 7):
                    continue
                if cd.CALLS - start >= maxc:
                    raise StopIteration
                fs, v = fetch(key, corp, y, q)
                if fs is None:
                    continue
                if v is None:
                    s["none"][k] = TODAY.isoformat()
                else:
                    s["ytd"][k] = {**v, "fs": fs}
                    s["none"].pop(k, None)
                    done += 1
                if done and done % 200 == 0:
                    STORE.parent.mkdir(parents=True, exist_ok=True)
                    STORE.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")), "utf-8")
                    log(f"{k} 진행: 새 보고서 {done}건, 호출 {cd.CALLS - start}")
    except StopIteration:
        log(f"호출 한도 {maxc}회에 도달해 오늘은 여기까지(다음 실행에서 이어감)")
    except cd.LimitExceeded:
        log("OpenDART 일일 한도 초과 — 다음 실행에서 이어감")
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")), "utf-8")
    log(f"새 보고서 {done}건 · 호출 {cd.CALLS - start}회")
    build_outputs(store, cos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
