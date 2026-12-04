"""코스피를 이기는 방식 찾기 — 타임머신과 같은 '그날 정보만' 규칙으로 여러 선별·비중 방식을 실제 포트폴리오처럼 굴려 비교.

포트폴리오 규칙
- 4주마다(약 한 달) 그날 종가까지의 정보로 종목·비중을 정하고 다음 거래일 종가에 교체, 다음 교체일까지 그대로 보유
- 거래비용: 바뀐 비중 1당 0.25%(매도 세금·수수료 근사), 배당 제외(코스피 지수도 가격 지수)
- 교체 시작 주를 0~3주로 바꿔 4번 돌려 '운 좋은 날짜' 효과를 확인(대표값은 4번 평균)
- 학습 구간(2020-07~2023-12)과 확인 구간(2024-01~)을 나눠, 앞에서 좋아 보인 방식이 뒤에서도 이기는지 본다

사용: python scripts/picks/tm_lab.py --raw /tmp/tm_raw.json --dart /tmp/dart_hist.json
출력: docs/picks/data/tm_lab.json
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from factors import to_arrays, at, fin_asof, trend_factors, flow_factors, earn_factors, timing  # noqa: E402
from formulas import run_all  # noqa: E402
from build import score_all, gate, total_score, DEFAULT_W  # noqa: E402
from timemachine import dart_fin, mondays  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "picks" / "data" / "tm_lab.json"
COST = 0.0025
SPLIT = "2024-01-01"
TREND_W = {"trend": 0.45, "earn": 0.2, "flow": 0.2, "value": 0.15}

# 비교할 방식들. univ: 그날 시총 하한(억), top_cap: 그날 시총 상위 n개만, rank: total(종합)·trend(추세 축)
VARIANTS = [
    {"key": "base", "name": "지금 방식", "desc": "시총 1,000억↑ · 최종 추천 조건 통과 · 종합 점수 상위 30 · 같은 비중"},
    {"key": "nohot", "name": "지금 방식 + 과열 제외", "desc": "'추격 주의' 종목은 빼고 다음 순위로", "no_hot": True},
    {"key": "trendw", "name": "추세 비중↑", "desc": "가중치 추세 45·실적 20·수급 20·밸류 15 (백테스트에서 추세 축이 가장 강했음)", "W": TREND_W, "no_hot": True},
    {"key": "large", "name": "대형주(시총 1조↑)", "desc": "시총 1조 이상에서만 · 조건 통과 · 상위 20 · 같은 비중", "univ": 10000, "n": 20, "no_hot": True},
    {"key": "large_cap", "name": "대형주 + 시총 비중", "desc": "위와 같되 시총 제곱근 비중(한 종목 최대 15%)", "univ": 10000, "n": 20, "weight": "sqrtcap", "no_hot": True},
    {"key": "large_trend", "name": "대형주 + 추세 비중↑", "desc": "시총 1조↑ · 추세 45 가중 · 과열 제외 · 상위 20", "univ": 10000, "n": 20, "W": TREND_W, "no_hot": True},
    {"key": "leaders", "name": "시장 주도주", "desc": "그날 시총 상위 150개 중 추세 점수 상위 15(흑자·정배열 2단계↑·과열 제외) · 시총 제곱근 비중",
     "top_cap": 150, "n": 15, "rank": "trend", "gate": "light", "weight": "sqrtcap", "no_hot": True},
    {"key": "leaders_eq", "name": "시장 주도주(같은 비중)", "desc": "위와 같되 같은 비중", "top_cap": 150, "n": 15, "rank": "trend", "gate": "light", "no_hot": True},
    {"key": "leaders_mix", "name": "주도주 + 종합 점수", "desc": "시총 상위 150개 중 추세 45 가중 종합 점수 상위 15 · 조건 통과 · 시총 제곱근 비중",
     "top_cap": 150, "n": 15, "W": TREND_W, "weight": "sqrtcap", "no_hot": True},
    {"key": "core", "name": "코스피 절반 + 주도주 절반", "desc": "자금 50%는 코스피 지수, 50%는 '시장 주도주'", "of": "leaders", "core": 0.5},
    {"key": "leaders_regime", "name": "시장 주도주 + 하락장 절반 현금", "desc": "코스피가 200일 평균선 아래면 절반만 투자(나머지 현금)", "of": "leaders", "regime": 0.5},
    # 2차: 1차에서 과열 제외·잦은 교체가 오히려 손해 → 과열 허용, 교체 완충, 지수형 기울이기, 지수 타이밍
    {"key": "base_buf", "name": "지금 방식 + 교체 완충", "desc": "과열 허용 · 기존 보유 종목은 순위 60위 안이면 계속 보유(거래비용↓)", "buffer": 2},
    {"key": "leaders_hot", "name": "시장 주도주(과열 허용) + 완충", "desc": "시총 상위 150개 중 추세 상위 15 · 과열이어도 보유 · 30위 안이면 계속 보유 · 시총 제곱근 비중",
     "top_cap": 150, "n": 15, "rank": "trend", "gate": "light", "weight": "sqrtcap", "buffer": 2},
    {"key": "tilt", "name": "코스피 대형주 추세 기울이기", "desc": "시총 상위 50개를 시총 비중으로 담되 추세 점수로 0.5~1.5배 조절(한 종목 최대 30%)",
     "top_cap": 50, "n": 50, "rank": "cap", "gate": "none", "weight": "tilt"},
    {"key": "tilt_strong", "name": "대형주 추세 강하게 기울이기", "desc": "시총 상위 50개 · 추세 하위 절반은 빼고 남은 종목을 시총×추세 비중",
     "top_cap": 50, "n": 25, "rank": "trend", "gate": "none", "weight": "tilt", "buffer": 1.6},
    {"key": "index_timing", "name": "코스피 + 하락장 현금", "desc": "코스피 지수를 보유하되 200일 평균선 아래면 전부 현금(종목 선택 없음, 비교용)", "index_timing": True},
    {"key": "tilt_timing", "name": "추세 기울이기 + 하락장 현금", "desc": "'코스피 대형주 추세 기울이기'에 200일선 아래면 현금", "of": "tilt", "regime": 0.0},
]


def pick(rows, v, prev=()):
    """그날 후보(rows) → [(code, weight)]. prev: 지금 보유 종목(완충 규칙용)."""
    rs = rows
    if v.get("univ"):
        rs = [r for r in rs if r["mcap"] >= v["univ"] * 100]
    if v.get("top_cap"):
        rs = sorted(rs, key=lambda r: -r["mcap"])[:v["top_cap"]]
    if v.get("no_hot"):
        rs = [r for r in rs if r["tm"] != "추격 주의"]
    if v.get("gate") == "light":
        rs = [r for r in rs if r["eps_pos"] and (r["align"] or 0) >= 2]
    elif v.get("gate") != "none":
        rs = [r for r in rs if r["gate"]]
    if v.get("rank") == "cap":
        rs = sorted(rs, key=lambda r: -r["mcap"])
    elif v.get("rank") == "trend":
        rs = sorted([r for r in rs if r["sc"]["trend"] is not None], key=lambda r: -r["sc"]["trend"])
    else:
        W = v.get("W", DEFAULT_W)
        sc = [(total_score(r["sc"], W, r["cover"]), r) for r in rs]
        rs = [r for s, r in sorted([x for x in sc if x[0] is not None], key=lambda x: -x[0])]
    n = v.get("n", 30)
    if v.get("buffer") and prev:   # 기존 보유 종목은 순위 n×buffer 안이면 유지
        keep = [r for r in rs[:int(n * v["buffer"])] if r["code"] in prev]
        rest = [r for r in rs if r["code"] not in {k["code"] for k in keep}]
        rs = (keep + rest)[:n] if len(keep) < n else keep[:n]
    else:
        rs = rs[:n]
    if not rs:
        return []
    if v.get("weight") == "tilt":
        w = np.array([r["mcap"] * (0.5 + (r["sc"]["trend"] or 50) / 100) for r in rs])
        w = w / w.sum()
        for _ in range(8):
            w = np.minimum(w, 0.30)
            w = w / w.sum()
    elif v.get("weight") == "sqrtcap":
        w = np.sqrt([r["mcap"] for r in rs])
        w = w / w.sum()
        for _ in range(5):   # 한 종목 15% 상한
            w = np.minimum(w, 0.15)
            w = w / w.sum()
    else:
        w = np.ones(len(rs)) / len(rs)
    return [(r["code"], float(x)) for r, x in zip(rs, w)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--dart", required=True)
    ap.add_argument("--start", default="2020-07-01")
    a = ap.parse_args()
    t0 = time.time()
    raw = json.loads(Path(a.raw).read_text("utf-8"))
    DR = json.loads(Path(a.dart).read_text("utf-8")).get("rows", {})
    U = {u["code"]: u for u in raw["universe"]}
    SS = {}
    for code, p in raw["stocks"].items():
        u = U.get(code)
        if not u or not p.get("flow_from"):
            continue
        S = to_arrays(p, u["shares"], u["mcap"])
        S["idx"] = {d: i for i, d in enumerate(S["d"])}
        S["fin"] = dart_fin(DR.get(code), u["shares"])
        SS[code] = S
    kospi = {k: float(v) for k, v in (raw.get("index") or {}).get("KOSPI", {}).items() if v}
    kosdaq = {k: float(v) for k, v in (raw.get("index") or {}).get("KOSDAQ", {}).items() if v}
    dates = sorted({d for S in SS.values() for d in S["d"]})
    evals = mondays(dates, a.start)
    kd = sorted(kospi)
    print(f"[lab] 종목 {len(SS)} · 평가 주 {len(evals)} · 코스피 {len(kospi)}일", flush=True)

    # 1) 매주 후보 점수(한 번만 계산해 모든 방식이 공유)
    weeks = {}
    for n, gi in enumerate(evals):
        d = dates[gi]
        R = []
        for code, S in SS.items():
            t = S["idx"].get(d)
            if t is None or t < 250 or S["flow_from"] > S["d"][max(0, t - 60)]:
                continue
            at(S, t)
            if S["mcap"] < 100_000 or np.mean(S["amt"][t - 19:t + 1]) < 3_000:
                continue
            F = fin_asof(S["fin"], d) if S["fin"] else None
            ef = earn_factors(F, S["c"][t])
            if F:
                if F.get("eq_last"):
                    ef["pbr"] = S["mcap"] * 1e6 / F["eq_last"]
                e = [x for x in (F.get("eps_q") or [])[-4:] if x is not None]
                if len(e) == 4 and F.get("eq_last"):
                    ef["roe"] = sum(e) * S["sh"] / F["eq_last"] * 100
            R.append({"code": code, "mcap": S["mcap"], "close": float(S["c"][t]), "hits": run_all(S, t, F),
                      "tf": trend_factors(S, t), "ff": flow_factors(S, t), "ef": ef, "rev20": None})
        if len(R) < 100:
            continue
        score_all(R, {}, DEFAULT_W)
        cover = {k: sum(1 for r in R if r["sc"][k] is not None) / len(R) for k in DEFAULT_W}
        weeks[gi] = [{"code": r["code"], "mcap": r["mcap"], "sc": r["sc"], "cover": cover, "gate": gate(r),
                      "eps_pos": (r["ef"].get("eps_ttm") or 0) > 0, "align": r["tf"].get("align"),
                      "tm": timing(r["tf"], r["close"])["state"]} for r in R]
        if n % 40 == 0:
            print(f"  점수 {n}/{len(evals)} {d} 대상 {len(R)} {time.time() - t0:.0f}s", flush=True)

    def px(code, d):
        S = SS.get(code)
        i = S["idx"].get(d) if S else None
        return float(S["c"][i]) if i is not None else None

    def regime_ok(d):
        i = next((j for j in range(len(kd) - 1, -1, -1) if kd[j] <= d), None)
        if i is None or i < 200:
            return True
        return kospi[kd[i]] >= np.mean([kospi[x] for x in kd[i - 199:i + 1]])

    # 2) 포트폴리오 굴리기
    wk = sorted(weeks)

    def simulate(v, offset):
        base = next((x for x in VARIANTS if x["key"] == v.get("of")), v) if v.get("of") else v
        rebal = wk[offset::4]
        nav, navk, navq, out_d = [1.0], [1.0], [1.0], []
        hold = {}   # code -> 비중(교체 직후)
        turn = []
        names_last = []
        for j, gi in enumerate(rebal):
            if gi + 1 >= len(dates):
                break
            d0 = dates[gi + 1]
            d1 = dates[rebal[j + 1] + 1] if j + 1 < len(rebal) and rebal[j + 1] + 1 < len(dates) else dates[-1]
            if d1 <= d0:
                break
            ok = regime_ok(dates[gi])
            if v.get("index_timing"):
                new, frac, core = {}, 1.0, (1.0 if ok else 0.0)
            else:
                new = dict(pick(weeks[gi], base, set(hold)))
                frac = 1.0
                if v.get("regime") is not None and not ok:
                    frac = v["regime"]
                core = v.get("core", 0.0)
            new = {c: w * frac * (1 - core) for c, w in new.items()}
            tv = sum(abs(new.get(c, 0) - hold.get(c, 0)) for c in set(new) | set(hold))
            turn.append(tv)
            nav[-1] *= (1 - COST * tv)
            p0 = {c: px(c, d0) for c in new}
            k0, q0 = kospi.get(d0), kosdaq.get(d0)
            seg = [x for x in dates if d0 < x <= d1]
            prev = d0
            cash = 1 - sum(new.values()) - core
            start = nav[-1]
            last = {c: p0[c] for c in new}
            for x in seg:
                val = cash
                for c, w in new.items():
                    p = px(c, x) or last.get(c)
                    if p and p0.get(c):
                        last[c] = p
                        val += w * p / p0[c]
                    else:
                        val += w
                if core and k0 and kospi.get(x):
                    val += core * kospi[x] / k0
                elif core:
                    val += core
                nav.append(start * val)
                navk.append(navk[-1] * (kospi[x] / kospi[prev] if kospi.get(x) and kospi.get(prev) else 1.0))
                navq.append(navq[-1] * (kosdaq[x] / kosdaq[prev] if kosdaq.get(x) and kosdaq.get(prev) else 1.0))
                out_d.append(x)
                prev = x
            # 다음 교체 직전 비중(가격 변동 반영)
            tot = nav[-1] / start if start else 1
            hold = {c: (w * (last.get(c) or p0[c] or 1) / (p0[c] or 1)) / tot for c, w in new.items() if p0.get(c)}
            names_last = list(new)
        return out_d, np.array(nav[1:]), np.array(navk[1:]), np.array(navq[1:]), float(np.mean(turn)) if turn else None, names_last

    def stats(dd, nv, nk):
        if len(dd) < 20:
            return None
        yrs = (dt.date.fromisoformat(dd[-1]) - dt.date.fromisoformat(dd[0])).days / 365.25
        cagr = (nv[-1] / nv[0]) ** (1 / yrs) - 1 if yrs > 0 else None
        kc = (nk[-1] / nk[0]) ** (1 / yrs) - 1 if yrs > 0 else None
        mdd = float(np.min(nv / np.maximum.accumulate(nv) - 1))
        r = np.diff(np.log(nv))
        return {"cagr": round(cagr * 100, 1), "kospi_cagr": round(kc * 100, 1), "ex": round((cagr - kc) * 100, 1),
                "total": round((nv[-1] / nv[0] - 1) * 100, 1), "kospi_total": round((nk[-1] / nk[0] - 1) * 100, 1),
                "mdd": round(mdd * 100, 1), "vol": round(float(np.std(r) * np.sqrt(250)) * 100, 1)}

    def window(dd, nv, nk, lo, hi):
        ix = [i for i, x in enumerate(dd) if lo <= x < hi]
        if len(ix) < 20:
            return None
        i0 = max(ix[0] - 1, 0)
        return stats(dd[i0:ix[-1] + 1], nv[i0:ix[-1] + 1], nk[i0:ix[-1] + 1])

    res = []
    curve = {}
    for v in VARIANTS:
        runs = []
        for off in range(4):
            dd, nv, nk, nq, tv, last = simulate(v, off)
            if len(dd) < 100:
                continue
            full = stats(dd, nv, nk)
            yr = {}
            for y in sorted({x[:4] for x in dd}):
                s = window(dd, nv, nk, f"{y}-01-01", f"{int(y) + 1}-01-01")
                if s:
                    yr[y] = {"ret": s["total"], "kospi": s["kospi_total"]}
            runs.append({"off": off, "full": full, "train": window(dd, nv, nk, "2000-01-01", SPLIT),
                         "test": window(dd, nv, nk, SPLIT, "2100-01-01"), "years": yr, "turn": tv, "last": last})
            if off == 0:
                step = max(1, len(dd) // 160)
                curve[v["key"]] = [round((x - 1) * 100, 1) for x in nv[::step]]
                curve["_dates"] = dd[::step]
                curve["_kospi"] = [round((x - 1) * 100, 1) for x in nk[::step]]
                curve["_kosdaq"] = [round((x - 1) * 100, 1) for x in nq[::step]]
        if not runs:
            continue

        def avg(part, k):
            xs = [r[part][k] for r in runs if r.get(part) and r[part].get(k) is not None]
            return round(float(np.mean(xs)), 1) if xs else None

        def rng(part, k):
            xs = [r[part][k] for r in runs if r.get(part) and r[part].get(k) is not None]
            return [round(float(min(xs)), 1), round(float(max(xs)), 1)] if xs else None
        years = {}
        for y in sorted({y for r in runs for y in r["years"]}):
            xs = [r["years"][y] for r in runs if y in r["years"]]
            years[y] = {"ret": round(float(np.mean([x["ret"] for x in xs])), 1), "kospi": round(float(np.mean([x["kospi"] for x in xs])), 1)}
        o = {"key": v["key"], "name": v["name"], "desc": v["desc"],
             "full": {k: avg("full", k) for k in ("cagr", "kospi_cagr", "ex", "total", "kospi_total", "mdd", "vol")},
             "ex_range": rng("full", "ex"),
             "train": {k: avg("train", k) for k in ("cagr", "kospi_cagr", "ex", "mdd")},
             "test": {k: avg("test", k) for k in ("cagr", "kospi_cagr", "ex", "mdd")},
             "test_range": rng("test", "ex"),
             "years": years, "beat_years": sum(1 for y in years.values() if y["ret"] > y["kospi"]), "n_years": len(years),
             "turnover": round(float(np.mean([r["turn"] for r in runs if r["turn"] is not None])) * 100, 0),
             "last": [[c, (U.get(c) or {}).get("name")] for c in runs[0]["last"]]}
        res.append(o)
        print(f"  {v['name']}: 연 {o['full']['cagr']}% (코스피 {o['full']['kospi_cagr']}%) 초과 {o['full']['ex']}%p {o['ex_range']} · "
              f"학습 {o['train']['ex']} · 확인 {o['test']['ex']} {o['test_range']} · MDD {o['full']['mdd']}% · 이긴 해 {o['beat_years']}/{o['n_years']}", flush=True)
    lw = weeks[wk[-1]]
    diag = [[r["code"], (U.get(r["code"]) or {}).get("name"), round(r["mcap"] / 1e6, 1), r["sc"]["trend"], r["align"], r["eps_pos"], r["gate"], r["tm"]]
            for r in sorted(lw, key=lambda r: -r["mcap"])[:15]]
    print("  마지막 주 시총 상위:", diag[:8], flush=True)
    out = {"diag": diag, "updated": dt.date.today().isoformat(), "split": SPLIT, "cost": COST, "variants": res, "curve": curve,
           "rules": ["4주마다 그날 정보로 종목·비중을 정해 다음 거래일 종가에 교체", "바뀐 비중 1당 거래비용 0.25%", "배당 제외(코스피도 가격 지수)",
                     "교체 시작 주를 4가지로 바꿔 평균(괄호는 최저~최고)", "학습 2020-07~2023-12 / 확인 2024-01~"]}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=lambda o: o.item() if isinstance(o, np.generic) else str(o)), "utf-8")
    print(f"[lab] 저장 {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
