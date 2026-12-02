"""타임머신: 과거 어느 날로 돌아가 '그날까지의 정보만으로' 최종 추천 30종목을 뽑고, 그 뒤 성과를 기록.

미래 참조 방지 규칙
- 가격·수급: 그날 종가까지만 사용
- 실적: DART 실제 공시일(접수번호 앞 8자리) 이후에만 사용 → 공시 전에 알 수 없던 실적은 안 씀
- 가중치: 백테스트로 배운 가중치는 미래 데이터로 학습한 것이라 쓰지 않고 기본 가중치(30/25/25/20) 고정
- 대상: 그날 시총 1,000억 이상(현재 주식수 × 그날 종가로 근사)·20일 평균 거래대금 30억 이상
- 매수 = 추천 다음 거래일 종가, 성과 = 1·3·6·12개월(21·63·126·250거래일) 뒤 종가
한계: 지금 상장된 종목만 대상(그 사이 상장폐지된 종목 제외 → 생존 편향, 실제보다 약간 좋게 나옴),
      컨센서스·우리 적정가는 과거 기록이 없어 빠짐(밸류는 이익수익률·ROE/PBR만).

사용: python scripts/picks/timemachine.py --raw /tmp/tm_raw.json --dart /tmp/dart_hist.json
출력: docs/picks/data/timemachine.json
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from formulas import run_all  # noqa: E402
from factors import to_arrays, at, fin_asof, trend_factors, flow_factors, earn_factors, timing, safe  # noqa: E402
from build import score_all, gate, canslim_prep, canslim, DEFAULT_W  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "picks" / "data" / "timemachine.json"
HOR = [(21, "1개월"), (63, "3개월"), (126, "6개월"), (250, "1년")]
MIN_MCAP = 100_000   # 백만원 = 1,000억
MIN_AMT = 3_000      # 백만원 = 30억


def qnext(ym):
    y, m = int(ym[:4]), int(ym[4:])
    return f"{y + 1}03" if m == 12 else f"{y}{m + 3:02d}"


def dart_fin(rows, shares):
    """DART 행 → fin_asof가 읽는 형태(분기 연속, 빠진 분기는 None)."""
    if not rows or not shares:
        return None
    q = {r[1]: r for r in rows if r[6] == 0}
    y = {r[1]: r for r in rows if r[6] == 1}
    out = {"q_keys": [], "q_dates": [], "eps_q": [], "op_q": [], "rev_q": [], "eq_q": [],
           "y_keys": [], "y_dates": [], "eps_y": [], "op_y": [], "roe_y": []}
    if q:
        k, last = min(q), max(q)
        while k <= last:
            r = q.get(k)
            out["q_keys"].append(k)
            out["q_dates"].append(r[0] if r else None)
            out["eps_q"].append(r[4] / shares if r and r[4] is not None else None)
            out["op_q"].append(r[3] if r else None)
            out["rev_q"].append(r[2] if r else None)
            out["eq_q"].append(r[5] if r else None)
            k = qnext(k)
    for k in sorted(y):
        r = y[k]
        out["y_keys"].append(k)
        out["y_dates"].append(r[0])
        out["eps_y"].append(r[4] / shares if r[4] is not None else None)
        out["op_y"].append(r[3])
        out["roe_y"].append(r[4] / r[5] * 100 if r[4] is not None and r[5] else None)
    return out


def mondays(dates, start):
    """매주 첫 거래일."""
    out, seen = [], set()
    for i, d in enumerate(dates):
        if d < start:
            continue
        wk = dt.date.fromisoformat(d).isocalendar()[:2]
        if wk not in seen:
            seen.add(wk)
            out.append(i)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--dart", required=True)
    ap.add_argument("--start", default="2020-07-01")
    ap.add_argument("--top", type=int, default=30)
    a = ap.parse_args()
    t0 = time.time()
    raw = json.loads(Path(a.raw).read_text("utf-8"))
    dart = json.loads(Path(a.dart).read_text("utf-8"))
    DR = dart.get("rows", {})
    U = {u["code"]: u for u in raw["universe"]}
    SS = {}
    for code, p in raw["stocks"].items():
        u = U.get(code)
        if not u or not p.get("flow_from"):
            continue
        S = to_arrays(p, u["shares"], u["mcap"])
        S["idx"] = {d: i for i, d in enumerate(S["d"])}
        S["fin"] = dart_fin(DR.get(code), u["shares"])
        SS[code] = (u, S)
    idx = {k: v for k, v in (raw.get("index") or {}).items() if v}
    dates = sorted({d for _, S in SS.values() for d in S["d"]})
    evals = mondays(dates, a.start)
    n_fin = sum(1 for _, S in SS.values() if S["fin"])
    print(f"[tm] 종목 {len(SS)} (DART 실적 {n_fin}) · 평가일 {len(evals)} ({dates[evals[0]]}~{dates[evals[-1]]})", flush=True)

    def fwd(S, t, h):
        if t + 1 + h < len(S["c"]) and S["c"][t + 1] > 0:
            return float(S["c"][t + 1 + h] / S["c"][t + 1] - 1)
        return None

    def idx_ret(sym, gi, h):
        ser = idx.get(sym) or {}
        if gi + 1 + h >= len(dates):
            return None
        a0, a1 = ser.get(dates[gi + 1]), ser.get(dates[gi + 1 + h])
        return float(a1 / a0 - 1) if a0 and a1 else None

    days = {}
    for n, gi in enumerate(evals):
        d = dates[gi]
        R = []
        for code, (u, S) in SS.items():
            t = S["idx"].get(d)
            if t is None or t < 250 or S["flow_from"] > S["d"][max(0, t - 60)]:
                continue
            at(S, t)
            if S["mcap"] < MIN_MCAP or np.mean(S["amt"][t - 19:t + 1]) < MIN_AMT:
                continue
            F = fin_asof(S["fin"], d) if S["fin"] else None
            ef = earn_factors(F, S["c"][t])
            if F:
                if F.get("eq_last"):
                    ef["pbr"] = S["mcap"] * 1e6 / F["eq_last"]
                e = [x for x in (F.get("eps_q") or [])[-4:] if x is not None]
                if len(e) == 4 and F.get("eq_last"):
                    ef["roe"] = sum(e) * S["sh"] / F["eq_last"] * 100   # TTM 순이익 / 자본
            R.append({"code": code, "close": float(S["c"][t]), "hits": run_all(S, t, F), "tf": trend_factors(S, t),
                      "ff": flow_factors(S, t), "ef": ef, "rev20": None, "_S": S, "_t": t})
        if len(R) < 100:
            continue
        br = canslim_prep(R)
        for r in R:
            r["cs_pass"], r["cs"] = canslim(r, br, need_m=False)
        score_all(R, {}, DEFAULT_W)
        R.sort(key=lambda r: -(r["sc"]["total"] or -999))
        best = [r for r in R if gate(r) and r["sc"]["total"] is not None][:a.top]
        cs = sorted([r for r in R if r["cs_pass"]], key=lambda r: -(r.get("rs") or 0))[:a.top]
        univ = {}
        for h, _ in HOR:
            v = [fwd(r["_S"], r["_t"], h) for r in R]
            v = [x for x in v if x is not None]
            univ[h] = float(np.mean(v)) if len(v) >= 50 else None

        def pack(rows):
            out = []
            for r in rows:
                u = U[r["code"]]
                out.append([r["code"], u["name"], u["market"], round(r["close"]), r["sc"]["total"],
                            [r["sc"][k] for k in ("trend", "earn", "flow", "value")],
                            timing(r["tf"], r["close"])["state"], len(r["hits"]),
                            [None if (x := fwd(r["_S"], r["_t"], h)) is None else round(x * 100, 1) for h, _ in HOR]])
            return out

        def avg(rows, h):
            v = [fwd(r["_S"], r["_t"], h) for r in rows]
            v = [x for x in v if x is not None]
            return round(float(np.mean(v)) * 100, 2) if v and len(v) >= max(3, len(rows) // 2) else None

        days[d] = {
            "n": len(R), "breadth": br,
            "best": pack(best), "canslim": pack(cs),
            "ret": {h: avg(best, h) for h, _ in HOR},
            "cs_ret": {h: avg(cs, h) for h, _ in HOR},
            "univ": {h: None if univ[h] is None else round(univ[h] * 100, 2) for h, _ in HOR},
            "kospi": {h: None if (x := idx_ret("KOSPI", gi, h)) is None else round(x * 100, 2) for h, _ in HOR},
            "kosdaq": {h: None if (x := idx_ret("KOSDAQ", gi, h)) is None else round(x * 100, 2) for h, _ in HOR},
        }
        if n % 20 == 0:
            print(f"  {n}/{len(evals)} {d} 대상 {len(R)} 추천 {len(best)} {time.time() - t0:.0f}s", flush=True)

    # 전체 요약: 기간별 평균 수익률, 코스피 대비 초과, 이긴 비율
    summ = {}
    for h, lab in HOR:
        rows = [(v["ret"][h], v["kospi"][h], v["univ"][h], v["cs_ret"][h]) for v in days.values() if v["ret"][h] is not None]
        if not rows:
            continue
        r_, k_, u_, c_ = (np.array([x[i] for x in rows if x[i] is not None], float) for i in range(4))
        ex = [x[0] - x[1] for x in rows if x[1] is not None]
        summ[h] = {"label": lab, "dates": len(rows), "avg": round(float(r_.mean()), 2), "median": round(float(np.median(r_)), 2),
                   "kospi": round(float(k_.mean()), 2) if len(k_) else None,
                   "univ": round(float(u_.mean()), 2) if len(u_) else None,
                   "canslim": round(float(c_.mean()), 2) if len(c_) else None,
                   "ex_kospi": round(float(np.mean(ex)), 2) if ex else None,
                   "win_kospi": round(100 * float(np.mean([x > 0 for x in ex])), 0) if ex else None,
                   "pos": round(100 * float(np.mean(r_ > 0)), 0)}
    # 연도별(1개월·3개월)
    by_year = {}
    for d, v in days.items():
        y = d[:4]
        for h in (21, 63, 250):
            if v["ret"][h] is not None:
                b = by_year.setdefault(y, {}).setdefault(h, [[], []])
                b[0].append(v["ret"][h])
                if v["kospi"][h] is not None:
                    b[1].append(v["kospi"][h])
    years = {y: {h: {"avg": round(float(np.mean(b[0])), 2), "kospi": round(float(np.mean(b[1])), 2) if b[1] else None, "n": len(b[0])}
                 for h, b in hs.items()} for y, hs in sorted(by_year.items())}
    out = {"updated": dt.date.today().isoformat(), "dart_updated": dart.get("updated"), "n_stocks": len(SS), "n_fin": n_fin,
           "horizons": [[h, lab] for h, lab in HOR], "weights": DEFAULT_W, "first": min(days) if days else None,
           "last": max(days) if days else None, "summary": summ, "years": years, "days": days,
           "rules": ["그날 종가까지의 가격·수급만 사용", "실적은 DART 실제 공시일 이후에만 사용",
                     "가중치는 기본값(추세 30·실적 25·수급 25·밸류 20) 고정 — 미래로 배운 가중치 안 씀",
                     "추천 다음 거래일 종가에 산다고 가정, 수수료·세금 미반영", "그날 시총 1,000억·거래대금 30억 이상"],
           "limits": ["지금 상장된 종목만 대상(상장폐지 종목 빠짐 → 실제보다 약간 좋게 나올 수 있음)",
                      "과거 컨센서스·우리 적정가는 기록이 없어 빠짐", "과거 시총은 현재 주식수 × 그날 종가로 근사"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"),
                              default=lambda o: o.item() if isinstance(o, np.generic) else str(o)), "utf-8")
    print(f"[tm] 저장 {len(days)}일 {time.time() - t0:.0f}s", flush=True)
    for h, s in summ.items():
        print(f"  {s['label']}: 평균 {s['avg']}% 코스피 {s['kospi']}% 초과 {s['ex_kospi']}%p 승률 {s['win_kospi']}%", flush=True)


if __name__ == "__main__":
    main()
