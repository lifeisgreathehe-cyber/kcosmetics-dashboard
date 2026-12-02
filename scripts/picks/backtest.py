"""검색식 10종 vs 대안 전략 vs 4축 종합 점수 — 과거 3년 백테스트 → docs/picks/data/backtest.json

규칙(미래 참조 방지)
- 매주(5거래일마다) 그날 종가까지의 데이터로만 신호를 계산
- 실적은 공시 시점 이후에만 사용(분기말+45일, 4분기·연간 +90일). 컨센서스·우리 적정가는 과거 기록이 없어 백테스트에서 빠짐
- 매수 = 신호 다음 날 종가, 보유 5·20·60거래일, 같은 날 같은 조건(시총 1,000억↑·하루 거래대금 10억↑) 전체 종목 평균 대비 초과수익
- 한계: 지금 상장된 종목만 대상(상장폐지 종목 제외 → 생존 편향), 시총은 현재 주식수×그날 종가로 근사

가중치: 학습 구간(앞 60%)에서 4축 가중치 격자 탐색 → 상위 20종목 20일 초과수익 최대 조합을
       기본 가중치와 반반 섞어(과최적화 완화) 확인 구간(뒤 40%)에서 검증한 뒤 채택.
사용: python scripts/picks/backtest.py --raw /tmp/picks_long.json
"""
import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from formulas import FORMULAS, run_all  # noqa: E402
from factors import to_arrays, at, fin_asof, trend_factors, flow_factors, earn_factors, timing  # noqa: E402
from build import score_all, gate, total_score, canslim_prep, canslim, DEFAULT_W  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "picks" / "data" / "backtest.json"
H = (5, 20, 60, 120)
MIN_N = int(__import__("os").environ.get("BT_MIN_N", "50"))
AXES = ("trend", "earn", "flow", "value")


def spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = ~(np.isnan(x) | np.isnan(y))
    if m.sum() < min(20, MIN_N):
        return None
    rx, ry = x[m].argsort().argsort(), y[m].argsort().argsort()
    return float(np.corrcoef(rx, ry)[0, 1])


def tstat(v):
    v = np.asarray([x for x in v if x is not None and not np.isnan(x)], float)
    if len(v) < 3 or v.std() == 0:
        return None
    return float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--step", type=int, default=5)
    a = ap.parse_args()
    t0 = time.time()
    raw = json.loads(Path(a.raw).read_text("utf-8"))
    U = {u["code"]: u for u in raw["universe"]}
    SS = {}
    for code, p in raw["stocks"].items():
        u = U.get(code)
        if u and p.get("flow_from"):
            S = to_arrays(p, u["shares"], u["mcap"])
            S["idx"] = {d: i for i, d in enumerate(S["d"])}
            S["fin"] = p.get("fin")
            SS[code] = (u, S)
    dates = sorted({d for _, S in SS.values() for d in S["d"]})
    flow_start = sorted(S["flow_from"] for _, S in SS.values())[len(SS) // 2]  # 절반 이상 종목의 수급이 시작된 날
    di0 = max(260, next(i for i, d in enumerate(dates) if d >= flow_start) + 125)
    evals = list(range(di0, len(dates) - 2, a.step))
    print(f"[bt] 종목 {len(SS)} · 거래일 {len(dates)} · 평가일 {len(evals)} ({dates[evals[0]]}~{dates[evals[-1]]})", flush=True)

    rows = []   # 날짜별 레코드 리스트
    for n, gi in enumerate(evals):
        d = dates[gi]
        R = []
        for code, (u, S) in SS.items():
            t = S["idx"].get(d)
            if t is None or t < 260 or t + 2 >= len(S["c"]):
                continue
            at(S, t)
            if S["mcap"] < 100_000 or np.mean(S["amt"][t - 19:t + 1]) < 1_000:
                continue
            F = fin_asof(S["fin"], d)
            fw = {}
            for h in H:
                if t + 1 + h < len(S["c"]):
                    fw[h] = S["c"][t + 1 + h] / S["c"][t + 1] - 1
            R.append({"code": code, "close": float(S["c"][t]), "hits": run_all(S, t, F), "tf": trend_factors(S, t), "ff": flow_factors(S, t),
                      "ef": earn_factors(F, S["c"][t]), "rev20": None, "fw": fw})
        if len(R) < MIN_N:
            continue
        br = canslim_prep(R)
        for r in R:
            r["cs_pass"], _ = canslim(r, br, need_m=False)
            r["cs_m"] = r["cs_pass"] and br >= 50
        score_all(R, {}, DEFAULT_W)
        cov_ = {k: sum(1 for r in R if r["sc"][k] is not None) / len(R) for k in AXES}
        tcut = np.nanpercentile([r["sc"]["trend"] for r in R if r["sc"]["trend"] is not None] or [0], 70)
        for r in R:
            r["_cov"] = cov_
            r["_strong"] = r["sc"]["trend"] is not None and r["sc"]["trend"] >= tcut
            r["_timing"] = timing(r["tf"], r["close"])["state"]
        for h in H:
            v = [r["fw"][h] for r in R if h in r["fw"]]
            mk = float(np.mean(v)) if len(v) >= MIN_N else None
            for r in R:
                r.setdefault("ex", {})[h] = (r["fw"][h] - mk) if (mk is not None and h in r["fw"]) else None
        rows.append((d, R))
        if n % 20 == 0:
            print(f"  {n}/{len(evals)} {d} 종목 {len(R)} {time.time() - t0:.0f}s", flush=True)

    cut = int(len(rows) * 0.6)
    train, test = rows[:cut], rows[cut:]

    def port(rs, pick, h=20, k=None):
        """날짜별 선택 종목 평균 초과수익 → (전체 평균, 날짜별 리스트, 신호 수)."""
        per, cnt = [], 0
        for d, R in rs:
            sel = [r for r in R if pick(r)]
            if k:
                sel = sorted(sel, key=lambda r: -(r["sc"]["total"] or -999))[:k]
            v = [r["ex"][h] for r in sel if r["ex"].get(h) is not None]
            cnt += len(v)
            per.append(float(np.mean(v)) if v else None)
        vv = [x for x in per if x is not None]
        return (float(np.mean(vv)) if vv else None), per, cnt

    def summary(pick, k=None):
        o = {}
        for h in H:
            m, per, cnt = port(rows, pick, h, k)
            vv = [x for x in per if x is not None]
            o[f"ex{h}"] = None if m is None else round(m * 100, 2)
            o[f"t{h}"] = None if tstat(vv) is None else round(tstat(vv), 2)
            o[f"win{h}"] = None if not vv else round(100 * np.mean([x > 0 for x in vv]), 0)
            if h == 20:
                o["n"] = cnt
                o["dates"] = len(vv)
                mt, _, _ = port(test, pick, h, k)
                o["ex20_test"] = None if mt is None else round(mt * 100, 2)
        # 종목 단위 승률(20일 초과수익 > 0)
        allv = [r["ex"][20] for _, R in rows for r in R if pick(r) and r["ex"].get(20) is not None]
        o["hit20"] = round(100 * np.mean([x > 0 for x in allv]), 0) if allv else None
        return o

    res_f = []
    for key, name, _, desc in FORMULAS:
        s = summary(lambda r, key=key: key in r["hits"])
        s.update({"key": key, "name": name})
        res_f.append(s)
    any_hit = summary(lambda r: bool(r["hits"]))
    any_hit.update({"key": "any", "name": "검색식 10종 중 하나 이상"})
    multi = summary(lambda r: len(r["hits"]) >= 2)
    multi.update({"key": "multi", "name": "검색식 2개 이상 동시 해당"})
    cs1 = summary(lambda r: r["cs_pass"])
    cs1.update({"key": "canslim", "name": "CAN SLIM (C·A·N·S·L·I, 시장 방향 무시)"})
    cs2 = summary(lambda r: r["cs_m"])
    cs2.update({"key": "canslim_m", "name": "CAN SLIM + M(시장 상승장일 때만)"})

    # 축별 예측력(IC)
    ic = {}
    for ax in AXES + ("total",):
        v = []
        for _, R in rows:
            x = [r["sc"][ax] if r["sc"][ax] is not None else np.nan for r in R]
            y = [r["ex"][20] if r["ex"].get(20) is not None else np.nan for r in R]
            c = spearman(x, y)
            if c is not None:
                v.append(c)
        ic[ax] = {"ic": round(float(np.mean(v)), 3) if v else None, "t": None if tstat(v) is None else round(tstat(v), 2),
                  "pos": round(100 * np.mean([x > 0 for x in v]), 0) if v else None}

    # 가중치 격자 탐색(합 1, 0.1 단위)
    def total_with(r, W):
        return total_score(r["sc"], W, r["_cov"])

    def topk_ex(rs, W, k=20, gated=False, h=20):
        per = []
        for _, R in rs:
            cand = [(total_with(r, W), r) for r in R if (not gated or gate(r))]
            cand = sorted([c for c in cand if c[0] is not None], key=lambda c: -c[0])[:k]
            v = [r["ex"][h] for _, r in cand if r["ex"].get(h) is not None]
            if v:
                per.append(float(np.mean(v)))
        return (float(np.mean(per)) if per else None), per

    grid = []
    for w in itertools.product(range(11), repeat=4):
        if sum(w) != 10:
            continue
        W = {k: w[i] / 10 for i, k in enumerate(AXES)}
        m, _ = topk_ex(train, W)
        if m is not None:
            grid.append((m, W))
    grid.sort(key=lambda g: -g[0])
    best_train = grid[0][1] if grid else DEFAULT_W
    chosen = {k: round(0.5 * best_train[k] + 0.5 * DEFAULT_W[k], 2) for k in AXES}
    s_ = sum(chosen.values())
    chosen = {k: round(v / s_, 2) for k, v in chosen.items()}

    def strat(W, gated, label):
        o = {"name": label, "weights": W, "gated": gated}
        for nm, rs in (("all", rows), ("train", train), ("test", test)):
            m, per = topk_ex(rs, W, gated=gated)
            o[f"ex20_{nm}"] = None if m is None else round(m * 100, 2)
            if nm == "all":
                o["t20"] = None if tstat(per) is None else round(tstat(per), 2)
                o["win20"] = round(100 * np.mean([x > 0 for x in per]), 0) if per else None
        m60, _ = topk_ex(rows, W, gated=gated, h=60)
        o["ex60_all"] = None if m60 is None else round(m60 * 100, 2)
        return o

    comps = [strat(DEFAULT_W, False, "종합 점수 상위 20 (기본 가중치)"),
             strat(best_train, False, "종합 점수 상위 20 (학습 구간 최적 가중치)"),
             strat(chosen, False, "종합 점수 상위 20 (채택: 최적·기본 반반)"),
             strat(chosen, True, "최종 추천 조건 통과 + 종합 점수 상위 20 (채택 가중치)")]
    for ax in AXES:
        comps.append(strat({k: (1.0 if k == ax else 0.0) for k in AXES}, False, f"{ {'trend': '추세', 'earn': '실적', 'flow': '수급', 'value': '밸류'}[ax]} 한 축만 상위 20"))

    # 누적 곡선(겹치지 않게 20거래일마다 = 평가일 4개마다)
    jump = max(1, 20 // a.step)
    curve = {"dates": [], "final": [], "any": [], "market": []}
    acc = {"final": 1.0, "any": 1.0, "market": 1.0}
    for i in range(0, len(rows), jump):
        d, R = rows[i]
        mk = [r["fw"][20] for r in R if 20 in r["fw"]]
        if not mk:
            continue
        mkt = float(np.mean(mk))
        cand = sorted([(total_with(r, chosen), r) for r in R if gate(r)], key=lambda c: -(c[0] or -999))[:20]
        fin = [r["fw"][20] for _, r in cand if 20 in r["fw"]]
        anyv = [r["fw"][20] for r in R if r["hits"] and 20 in r["fw"]]
        acc["final"] *= 1 + (float(np.mean(fin)) if fin else mkt)
        acc["any"] *= 1 + (float(np.mean(anyv)) if anyv else mkt)
        acc["market"] *= 1 + mkt
        curve["dates"].append(d)
        for k in acc:
            curve[k].append(round((acc[k] - 1) * 100, 1))


    # ---------- 추세 연구: 많이 오른 종목, 더 갈까 쉬어 갈까 ----------
    def bucket_ex(pick):
        o = {}
        for h in (20, 60, 120):
            per = []
            n = 0
            for _, R in rows:
                v = [r["ex"][h] for r in R if pick(r) and r["ex"].get(h) is not None]
                n += len(v)
                if v:
                    per.append(float(np.mean(v)))
            o[f"ex{h}"] = round(float(np.mean(per)) * 100, 2) if per else None
            o[f"t{h}"] = None if tstat(per) is None else round(tstat(per), 2)
            if h == 20:
                o["n"] = n
        return o

    def quint(key, label, f=lambda r, k: r["tf"].get(k)):
        out = []
        for q in range(5):
            def pick(r, q=q):
                return r.get("_q_" + key) == q
            out.append(bucket_ex(pick))
        return {"key": key, "label": label, "q": out}

    for _, R in rows:   # 날짜별 5분위 배정
        for key in ("mom12_1", "mom6_1", "vadj", "hi52", "r20", "disp20", "rsi"):
            vals = [(r["tf"].get(key), r) for r in R if r["tf"].get(key) is not None]
            if len(vals) < 25:
                continue
            vals.sort(key=lambda x: x[0])
            for i, (_, r) in enumerate(vals):
                r["_q_" + key] = min(4, i * 5 // len(vals))
    trend_study = {
        "quintiles": [quint("mom12_1", "12-1개월 모멘텀"), quint("mom6_1", "6-1개월 모멘텀"), quint("vadj", "변동성 조정 모멘텀"),
                      quint("hi52", "52주 고가 근접도"), quint("r20", "최근 1개월 수익률"), quint("disp20", "20일선 이격도"), quint("rsi", "RSI(14)")],
        "timing": [dict(bucket_ex(lambda r, s_=s_: r["_strong"] and r["_timing"] == s_), state=s_) for s_ in ("눌림 매수", "보통", "다소 과열", "추격 주의")],
        "timing_all": [dict(bucket_ex(lambda r, s_=s_: r["_timing"] == s_), state=s_) for s_ in ("눌림 매수", "보통", "다소 과열", "추격 주의")],
        "earn_support": [
            dict(bucket_ex(lambda r: r["_strong"] and r["sc"]["earn"] is not None and r["sc"]["earn"] >= 50), label="강한 추세 + 실적 뒷받침(실적 점수 50↑)"),
            dict(bucket_ex(lambda r: r["_strong"] and r["sc"]["earn"] is not None and r["sc"]["earn"] < 50), label="강한 추세 + 실적 약함(50 미만)"),
            dict(bucket_ex(lambda r: r["_strong"] and r["sc"]["earn"] is None), label="강한 추세 + 실적 자료 없음"),
        ],
    }
    out = {
        "trend_study": trend_study,
        "built": raw.get("asof"), "period": [rows[0][0], rows[-1][0]] if rows else None,
        "split": rows[cut][0] if rows and cut < len(rows) else None, "n_dates": len(rows),
        "n_stocks": len(SS), "weights": chosen, "weights_train_best": best_train, "weights_default": DEFAULT_W,
        "formulas": res_f, "any": any_hit, "multi": multi, "alt": [cs1, cs2], "ic": ic, "strategies": comps, "curve": curve,
        "grid_top": [{"ex20_train": round(m * 100, 2), "w": W} for m, W in grid[:8]],
        "fin_coverage": round(100 * np.mean([r["sc"]["earn"] is not None for _, R in rows for r in R]), 0) if rows else None,
        "earn_from": next((d for d, R in rows if R and R[0]["_cov"]["earn"] >= 0.5), None),
        "notes": ["매수 = 신호 다음 날 종가, 초과수익 = 같은 날 조건을 맞춘 전체 종목 평균 대비",
                  "지금 상장된 종목만 대상이라 상장폐지 종목이 빠져 있음(생존 편향: 모든 전략에 비슷하게 유리하게 작용 → 전략 간 비교가 의미)",
                  "실적은 공시 시점 이후만 사용. 과거 컨센서스·우리 적정가는 기록이 없어 백테스트 밸류 축은 PER·ROE/PBR만 사용",
                  "거래 비용·세금(왕복 약 0.25~0.3%) 미반영 — 매주 전부 바꾸는 전략일수록 실제 수익이 더 줄어듦"],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if isinstance(o, np.generic) else str(o)), "utf-8")
    print(f"[bt] 완료 {time.time() - t0:.0f}s · 채택 가중치 {chosen} · 학습 최적 {best_train}")
    for s in comps[:4]:
        print("  ", s)
    print("   any", any_hit)


if __name__ == "__main__":
    main()
