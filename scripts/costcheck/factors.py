"""스프레드 하나로 이익이 잘 설명되지 않을 때, 어떤 요인이 얼마나 영향을 주는지 분기 영업이익률로 분해한다.

채진 요청(11/30): 국도화학 이익과 에폭시 스프레드의 상관이 낮은 이유를 찾고, 요인별 영향 크기를 확인해 모든 회사에 같은 방법을 적용.

방법(회사 × 스프레드마다, 최근 최대 40개 분기):
  후보 요인
    S   그 분기 평균 스프레드(달러/톤)
    S1  직전 분기 스프레드 — 원료를 1~2개월 전에 사 두기 때문에(래깅) 이익에 늦게 반영되는 몫
    dP  제품 가격 전분기 대비 변화율(%) — 가격이 오르는 분기엔 싸게 사 둔 원료·재고로 이익이 커지고, 내리는 분기엔 반대(재고 효과)
    FX  원/달러 분기 평균 — 수출 비중이 높으면 원화 약세가 이익률을 올림
    + 스프레드 정의의 factors(예: 유니드 부산물 염산 가격)
  1~3개 요인의 모든 조합으로 최소제곱 회귀를 하고, 한 분기씩 빼고 맞혀 보는 교차검증(LOO) 오차가 가장 작은 조합을 고른다.
  요인을 하나 더 넣어도 LOO 오차가 3% 이상 줄지 않으면 적은 쪽을 쓴다. 스프레드 계수가 음수인 조합(경제적으로 말이 안 됨)은 뺀다.
  기여도: 고른 요인들의 설명력(R²)을 샤플리 값으로 나눈다(요인 순서에 상관없이 공정하게 나눈 몫).
  분기별 기여: 계수 × (그 분기 값 − 기간 평균) = 평균 이익률 대비 그 요인이 더하거나 뺀 %p.
  실적 미발표 분기는 요인 값이 모두 있으면 추정한다(관세청 확정치 기준; 화면의 선물 연장은 반영 안 함).
출력: build.py가 cost_check.json["factors"][업종][회사코드][스프레드 id]에 넣는다.
"""
import itertools, math, statistics

NQ = 40
NAMES = {"S": "같은 분기 스프레드", "S1": "직전 분기 스프레드(원료 시차)", "dP": "제품 가격 변화(재고 효과)", "FX": "원/달러 환율 1년 변화(원화 약세 +)"}
UNITS = {"S": "100달러/톤", "S1": "100달러/톤", "dP": "10%", "FX": "10%"}
SCALE = {"S": 100, "S1": 100, "dP": 10, "FX": 10}


def _prev(q, n=1):
    y, k = int(q[:4]), int(q[5:]) - n
    while k < 1:
        k += 4; y -= 1
    return f"{y}Q{k}"


def _solve(X, y):
    """최소제곱(정규방정식, 가우스 소거). X: 행 리스트(상수항 포함)."""
    p = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(p)] for i in range(p)]
    b = [sum(r[i] * t for r, t in zip(X, y)) for i in range(p)]
    for c in range(p):
        piv = max(range(c, p), key=lambda r: abs(A[r][c]))
        if abs(A[piv][c]) < 1e-12:
            return None
        A[c], A[piv] = A[piv], A[c]; b[c], b[piv] = b[piv], b[c]
        for r in range(p):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * x for a, x in zip(A[r], A[c])]; b[r] -= f * b[c]
    return [b[i] / A[i][i] for i in range(p)]


def _fit(rows, keys):
    X = [[1.0] + [r[k] for k in keys] for r in rows]; y = [r["y"] for r in rows]
    beta = _solve(X, y)
    if beta is None:
        return None
    my = sum(y) / len(y)
    sse = sum((t - sum(b * x for b, x in zip(beta, xr))) ** 2 for xr, t in zip(X, y))
    sst = sum((t - my) ** 2 for t in y) or 1e-9
    return beta, 1 - sse / sst


def _loo(rows, keys):
    err = []
    for i in range(len(rows)):
        tr = rows[:i] + rows[i + 1:]
        f = _fit(tr, keys)
        if f is None:
            return None
        b = f[0]
        err.append(rows[i]["y"] - (b[0] + sum(bb * rows[i][k] for bb, k in zip(b[1:], keys))))
    return math.sqrt(sum(e * e for e in err) / len(err))


def _r2(rows, keys):
    if not keys:
        return 0.0
    f = _fit(rows, keys)
    return f[1] if f else 0.0


def _shapley(rows, keys):
    n = len(keys); out = {}
    for k in keys:
        others = [x for x in keys if x != k]; v = 0.0
        for m in range(len(others) + 1):
            for sub in itertools.combinations(others, m):
                w = math.factorial(m) * math.factorial(n - m - 1) / math.factorial(n)
                v += w * (_r2(rows, list(sub) + [k]) - _r2(rows, list(sub)))
        out[k] = v
    return out


def winsor(d):
    if len(d) < 6:
        return d
    v = sorted(d.values()); md = statistics.median(v); mad = statistics.median([abs(x - md) for x in v]) or 1
    lo, hi = md - 4 * mad * 1.4826, md + 4 * mad * 1.4826
    return {q: min(max(x, lo), hi) for q, x in d.items()}


def analyze(op, S, P, FX, extra=None):
    """op: {분기: 영업이익률%}, S: 스프레드 분기 평균, P: 제품 가격 분기 평균, FX: 원/달러 분기 평균, extra: {라벨: {분기: 값}}."""
    extra = extra or {}
    op = winsor(op)
    allq = sorted(set(S) | set(op))

    def feats(q):
        p0, p1 = P.get(q), P.get(_prev(q))
        x0, x4 = FX.get(q), FX.get(_prev(q, 4))
        f = {"S": S.get(q), "S1": S.get(_prev(q)), "dP": (p0 / p1 - 1) * 100 if p0 and p1 else None,
             "FX": (x0 / x4 - 1) * 100 if x0 and x4 else None}  # 환율은 수준이 아니라 1년 전 대비 변화율(수준은 장기 추세와 섞여 가짜 관계가 생겨요)
        for i, (lab, d) in enumerate(extra.items()):
            f["X%d" % i] = d.get(q)
        return f

    rows = []
    for q in sorted(op)[-NQ:]:
        f = feats(q)
        if any(v is None for v in f.values()):
            continue
        rows.append(dict(f, q=q, y=op[q]))
    if len(rows) < 16:
        return None
    cand = ["S", "S1", "dP", "FX"] + ["X%d" % i for i in range(len(extra))]
    names = dict(NAMES, **{"X%d" % i: lab for i, lab in enumerate(extra)})
    ym = sum(r["y"] for r in rows) / len(rows)
    base = math.sqrt(sum((r["y"] - ym) ** 2 for r in rows) / len(rows))  # 평균만으로 맞힐 때 오차
    best = {}
    for n in (1, 2, 3):
        for keys in itertools.combinations(cand, n):
            f = _fit(rows, list(keys))
            if f is None:
                continue
            beta = f[0]
            if any(beta[1 + i] < 0 for i, k in enumerate(keys) if k in ("S", "S1")):
                continue  # 스프레드가 오를수록 이익률이 떨어지는 조합은 제외
            e = _loo(rows, list(keys))
            if e is None:
                continue
            if n not in best or e < best[n][0]:
                best[n] = (e, list(keys), beta, f[1])
    if not best:
        return None
    pick = None
    for n in (1, 2, 3):
        if n not in best:
            continue
        if pick is None or best[n][0] < pick[0] * 0.97:
            pick = best[n]
    e, keys, beta, r2 = pick
    r2_sp = max(_r2(rows, ["S"]), _r2(rows, ["S1"]))
    sh = _shapley(rows, keys)
    means = {k: sum(r[k] for r in rows) / len(rows) for k in keys}
    ybar = sum(r["y"] for r in rows) / len(rows)

    def contrib(f):
        return {k: round(beta[1 + i] * (f[k] - means[k]), 2) for i, k in enumerate(keys)}

    hist = []
    for r in rows:
        fit = beta[0] + sum(beta[1 + i] * r[k] for i, k in enumerate(keys))
        hist.append({"q": r["q"], "y": round(r["y"], 2), "fit": round(fit, 2), "c": contrib(r)})
    last = max(op)  # 마지막 실적 분기
    pred = []
    for q in allq:
        if q <= last:
            continue
        f = feats(q)
        if any(f[k] is None for k in keys):
            continue
        fit = beta[0] + sum(beta[1 + i] * f[k] for i, k in enumerate(keys))
        pred.append({"q": q, "fit": round(fit, 2), "c": contrib(f), "x": {k: round(f[k], 1) for k in keys}})
    sd = {k: statistics.pstdev([r[k] for r in rows]) for k in keys}
    factors = []
    for i, k in enumerate(keys):
        sc = SCALE.get(k)
        factors.append({"k": k, "name": names[k], "coef": round(beta[1 + i], 5),
                        "per": round(beta[1 + i] * sc, 2) if sc else None, "unit": UNITS.get(k),
                        "share": round(sh[k], 3), "sd_pp": round(abs(beta[1 + i]) * sd[k], 2),
                        "mean": round(means[k], 2), "now": round(rows[-1][k], 2)})
    factors.sort(key=lambda x: -x["share"])
    useful = e < base * 0.95  # 평균만 쓸 때보다 교차검증 오차가 5% 이상 줄어야 추정에 씀
    if not useful:
        pred = []
    return {"n": len(rows), "useful": useful, "r2": round(r2, 3), "r2_spread": round(r2_sp, 3), "loo": round(e, 2), "loo_base": round(base, 2),
            "keys": keys, "intercept": round(beta[0], 4), "ybar": round(ybar, 2), "factors": factors, "hist": hist, "pred": pred,
            "last": last, "tested": [names[k] for k in cand]}
