"""20년 주가(2006년~) 주봉 수정종가 — 회사 화면 '주가의 흐름(로그 눈금)' 차트용 (한섬 AI 리포트의 20년 로그 주가 그래프 방식).

출처: 야후 파이낸스 주봉(range=max, interval=1wk, 수정종가). 실패하면 네이버 금융 주봉(fchart, 약 20년치).
결과: docs/report/data/px/<코드>.json = {"src", "updated", "s": 첫 주(월요일) 날짜, "c": [주별 종가(원), 빈 주는 null]}
     7일 간격 격자라 날짜를 따로 적지 않아 파일이 작다(20년 ≈ 6KB).
대상: 모든 대시보드 회사(docs/*/data/valuation.json). 파일이 --max-age일보다 오래된 회사만 다시 받는다.
네트워크: Actions에서만(야후·네이버 차트 호스트). 키 없음.
사용: python scripts/profile/longpx.py [--max 400] [--max-age 14] [--codes 020000]
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import holdings as H  # noqa: E402

ROOT = H.ROOT
OUT = ROOT / "docs" / "report" / "data" / "px"
KST = H.KST
START = dt.date(2006, 1, 2)   # 월요일
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.naver.com/"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
        return r.read()


def yahoo(code, market):
    sfx = [".KQ", ".KS"] if market == "KOSDAQ" else [".KS", ".KQ"]
    for s in sfx:
        try:
            j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{code}{s}?range=max&interval=1wk&events=split"))
            res = j["chart"]["result"][0]
            ts = res.get("timestamp") or []
            ind = res["indicators"]
            cl = (ind.get("adjclose") or [{}])[0].get("adjclose") or ind["quote"][0]["close"]
            rows = [(dt.datetime.fromtimestamp(t, KST).date(), c) for t, c in zip(ts, cl) if c]
            if len(rows) > 50:
                return rows, "야후 파이낸스 주봉(수정종가)"
        except Exception as e:  # noqa: BLE001
            print(f"  야후 {code}{s} 실패: {type(e).__name__}", flush=True)
    return [], None


def naver(code):
    try:
        txt = get(f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=week&count=1100&requestType=0").decode("euc-kr", "ignore")
        rows = []
        for m in re.finditer(r'data="([^"]+)"', txt):
            f = m.group(1).split("|")
            rows.append((dt.date(int(f[0][:4]), int(f[0][4:6]), int(f[0][6:8])), float(f[4])))
        return rows, "네이버 금융 주봉(수정주가)"
    except Exception as e:  # noqa: BLE001
        print(f"  네이버 {code} 실패: {type(e).__name__}", flush=True)
        return [], None


def grid(rows):
    """날짜별 종가 → 2006-01-02부터 7일 격자(그 주의 마지막 값)."""
    rows = [(d, c) for d, c in rows if d >= START]
    if not rows:
        return None, []
    out = {}
    for d, c in sorted(rows):
        out[(d - START).days // 7] = c
    n0, n1 = min(out), max(out)
    s = START + dt.timedelta(days=7 * n0)
    return s.isoformat(), [round(out[i]) if i in out else None for i in range(n0, n1 + 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=400, help="이번 실행에서 받을 최대 회사 수")
    ap.add_argument("--max-age", type=float, default=14)
    ap.add_argument("--codes", default="")
    a = ap.parse_args()
    today = dt.datetime.now(KST).date()
    mk, mcap = {}, {}
    for _, cos in H.dashboards():
        for c, v in cos.items():
            mcap[c] = max(mcap.get(c, 0), v.get("mcap_eff") or v.get("mcap") or 0)
    for p in (ROOT / "docs").glob("**/data/companies.json"):
        try:
            cc = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        cc = cc.get("companies", cc) if isinstance(cc, dict) else cc
        for c in (cc if isinstance(cc, list) else cc.values()):
            if isinstance(c, dict) and c.get("code"):
                mk[c["code"]] = c.get("market") or mk.get(c["code"])

    def age(c):
        p = OUT / f"{c}.json"
        if not p.exists():
            return 1e9
        try:
            return (today - dt.date.fromisoformat(json.loads(p.read_text("utf-8")).get("updated", "2000-01-01"))).days
        except Exception:  # noqa: BLE001
            return 1e9

    force = [c.strip() for c in a.codes.split(",") if c.strip()]
    due = force or sorted([c for c in mcap if age(c) >= a.max_age], key=lambda c: (age(c) < 1e9, -mcap[c]))
    print(f"[longpx] 대상 {len(due)}곳, 이번 실행 최대 {a.max}곳", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for code in due[: a.max]:
        rows, src = yahoo(code, mk.get(code))
        if not rows or rows[0][0] > dt.date(2007, 1, 1):
            r2, s2 = naver(code)
            if r2 and (not rows or r2[0][0] < rows[0][0]):
                rows, src = r2, s2
        s, c = grid(rows)
        if not s:
            continue
        (OUT / f"{code}.json").write_text(json.dumps({"src": src, "updated": today.isoformat(), "s": s, "c": c}, separators=(",", ":")), "utf-8")
        n += 1
        time.sleep(0.25)
    print(f"[longpx] {n}곳 저장", flush=True)


if __name__ == "__main__":
    main()
