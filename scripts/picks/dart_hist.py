"""OpenDART 다중회사 주요계정 → 분기별 매출·영업이익·순이익·자본 + 실제 공시일(접수번호 앞 8자리).

타임머신(과거 날짜 추천)에서 '그날까지 공시된 실적만' 쓰기 위한 자료. GitHub Actions에서 실행(키: DART_API_KEY).
주의: 키가 들어간 URL은 절대 출력하지 않는다.

출력: {"updated", "rows": {종목코드: [[공시일, "YYYYMM", 매출, 영업이익, 순이익, 자본총계, 연간여부(0/1)], ...]}} (원 단위)
분기 손익은 3개월치(4분기 = 사업보고서 연간 − 1~3분기 합).
사용: python scripts/picks/dart_hist.py --codes-from /tmp/hist.json.gz --out /tmp/dart_hist.json --from-year 2019
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile

API = "https://opendart.fss.or.kr/api/"
REPORTS = [("11013", 3), ("11012", 6), ("11014", 9), ("11011", 12)]


def call(name, params, raw=False, timeout=40):
    key = os.environ.get("DART_API_KEY", "")
    url = API + name + "?" + urllib.parse.urlencode({"crtfc_key": key, **params})
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
                b = r.read()
            return b if raw else json.loads(b.decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"  {name} 재시도 {i + 1}: {type(e).__name__}", flush=True)   # URL(키 포함)은 출력하지 않음
            time.sleep(2 + 3 * i)
    return None


def corp_map():
    b = call("corpCode.xml", {}, raw=True)
    if not b:
        sys.exit("corpCode 실패(키 확인)")
    x = zipfile.ZipFile(io.BytesIO(b)).read("CORPCODE.xml").decode("utf-8")
    m = {}
    for blk in re.findall(r"<list>(.*?)</list>", x, re.S):
        sc = re.search(r"<stock_code>\s*(\d{6})\s*</stock_code>", blk)
        cc = re.search(r"<corp_code>(\d+)</corp_code>", blk)
        if sc and cc:
            m[sc.group(1)] = cc.group(1)
    return m


def amt(s):
    try:
        return float(str(s).replace(",", ""))
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes-from", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--from-year", type=int, default=2019)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=100)
    ap.add_argument("--budget", type=float, default=85, help="분. 넘으면 모은 만큼만 저장")
    a = ap.parse_args()
    if not os.environ.get("DART_API_KEY"):
        sys.exit("DART_API_KEY 없음")
    op = gzip.open if a.codes_from.endswith(".gz") else open
    with op(a.codes_from, "rt", encoding="utf-8") as fp:
        codes = sorted(json.load(fp)["stocks"])
    cm = corp_map()
    corps = [(c, cm[c]) for c in codes if c in cm]
    print(f"[dart] 종목 {len(codes)} 중 DART 고유번호 {len(corps)}", flush=True)
    rev = {cc: c for c, cc in corps}
    raw = {}   # code -> {(year, month): {...}}
    import datetime as dt
    this_year = dt.date.today().year
    jobs = [(y, rc, mon, [cc for _, cc in corps[i:i + a.batch]])
            for y in range(a.from_year, this_year + 1) for rc, mon in REPORTS for i in range(0, len(corps), a.batch)]
    print(f"[dart] 호출 예정 {len(jobs)}건 (동시 {a.workers})", flush=True)
    t0 = time.time()
    stat = {}

    def fetch(job):
        y, rc, mon, batch = job
        t = time.time()
        if t - t0 > a.budget * 60:   # 시간 예산 초과 → 남은 호출은 건너뛰고 모은 만큼 저장
            return job, None, 0.0
        j = call("fnlttMultiAcnt.json", {"corp_code": ",".join(batch), "bsns_year": str(y), "reprt_code": rc})
        return job, j, time.time() - t

    import concurrent.futures as cf
    n = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for job, j, sec in ex.map(fetch, jobs):
            y, rc, mon, _ = job
            n += 1
            st = (j or {}).get("status", "실패")
            stat[st] = stat.get(st, 0) + 1
            if n <= 3 or n % 50 == 0:
                print(f"  {n}/{len(jobs)} {y}-{mon:02d} 상태 {st} {sec:.1f}초 · 누적 {time.time() - t0:.0f}초 · {stat}", flush=True)
            if st == "020":
                sys.exit("DART 하루 호출 한도 초과")
            if st != "000":
                continue
            for it in j.get("list", []):
                code = rev.get(it.get("corp_code"))
                if not code:
                    continue
                rec = raw.setdefault(code, {}).setdefault((y, mon), {"fs": None})
                fs = it.get("fs_div")
                if rec["fs"] == "CFS" and fs != "CFS":
                    continue
                if rec["fs"] != fs and fs == "CFS":   # 연결 우선: 별도로 채운 값은 버림
                    rec.clear()
                    rec["fs"] = "CFS"
                rec["fs"] = rec["fs"] or fs
                rec["date"] = (it.get("rcept_no") or "")[:8]
                nm = re.sub(r"\s", "", it.get("account_nm", ""))
                v = amt(it.get("thstrm_amount"))
                if nm in ("매출액", "매출", "수익(매출액)", "영업수익", "매출액(수익)") and "rev" not in rec:
                    rec["rev"] = v
                elif re.fullmatch(r"영업이익(\(손실\))?", nm) and "op" not in rec:
                    rec["op"] = v
                elif re.fullmatch(r"(당기|분기|반기)?순이익(\(손실\))?", nm) and "ni" not in rec:
                    rec["ni"] = v
                elif nm == "자본총계" and "eq" not in rec:
                    rec["eq"] = v
    print(f"[dart] 수집 끝 {time.time() - t0:.0f}초 · 회사 {len(raw)} · {stat}", flush=True)
    rows = {}
    for code, per in raw.items():
        out = []
        for y in sorted({k[0] for k in per}):
            q = {m: per.get((y, m)) for m in (3, 6, 9, 12)}
            for m in (3, 6, 9, 12):
                r = q[m]
                if not r or not r.get("date"):
                    continue
                d = f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}"
                vals = [r.get("rev"), r.get("op"), r.get("ni")]
                if m == 12:   # 연간 행 + 4분기 행(연간 − 1~3분기)
                    out.append([d, f"{y}12", *vals, r.get("eq"), 1])
                    prev = [q.get(mm) for mm in (3, 6, 9)]
                    if all(prev):
                        q4 = [None if vals[k] is None or any(p.get(["rev", "op", "ni"][k]) is None for p in prev)
                              else vals[k] - sum(p[["rev", "op", "ni"][k]] for p in prev) for k in range(3)]
                        out.append([d, f"{y}12", *q4, r.get("eq"), 0])
                else:
                    out.append([d, f"{y}{m:02d}", *vals, r.get("eq"), 0])
        rows[code] = out
    with open(a.out, "w", encoding="utf-8") as fp:
        json.dump({"updated": dt.date.today().isoformat(), "rows": rows}, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"[dart] 저장 {len(rows)}개사 · 호출 {n}", flush=True)


if __name__ == "__main__":
    main()
