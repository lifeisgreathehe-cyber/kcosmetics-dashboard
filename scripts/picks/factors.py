"""종합 점수에 쓰는 팩터(추세·실적·수급·밸류)와 시점 기준(point-in-time) 실적 자르기.

build.py(오늘)와 backtest.py(과거 시점)가 같은 함수를 쓴다. t 이후 데이터는 보지 않는다.
"""
import datetime as dt

import numpy as np

from formulas import ma, ssum, disp, fin_flags, growth


def to_arrays(p, shares, mcap_now):
    """수집 JSON 한 종목 → numpy 배열 dict (금액 단위 백만원)."""
    S = {k: np.asarray(p[k], dtype=float) for k in ("o", "h", "l", "c", "v", "fq", "iq")}
    S["d"] = p["d"]
    c = S["c"]
    S["amt"] = c * S["v"] / 1e6
    S["fn"] = S["fq"] * c / 1e6
    S["inn"] = S["iq"] * c / 1e6
    S["sh"] = shares
    S["mcap_now"] = mcap_now
    S["flow_from"] = p.get("flow_from")
    return S


def at(S, t):
    """t 시점 시가총액(현재 주식수 × 그날 종가, 백만원)."""
    S["mcap"] = S["sh"] * S["c"][t] / 1e6 if S["sh"] else S["mcap_now"]
    return S


# ---------- 실적: 시점 기준 ----------
def _avail(key, annual=False):
    """YYYYMM 결산월 → 공시로 알 수 있게 되는 날(분기 45일, 연간·4분기 90일)."""
    y, m = int(key[:4]), int(key[4:6])
    end = dt.date(y, 12, 31) if m == 12 else dt.date(y, m + 1, 1) - dt.timedelta(days=1)
    lag = 90 if (annual or m == 12) else 45
    return end + dt.timedelta(days=lag)


def fin_asof(fin, date_str=None):
    """fin을 date 시점에 알 수 있던 값만 남겨 키움식 입력(eps_q, eps_y, roe_q)으로."""
    if not fin:
        return None
    d = dt.date.fromisoformat(date_str) if date_str else None
    qk, yk = fin.get("q_keys") or [], fin.get("y_keys") or []
    qi = [i for i, k in enumerate(qk) if k and (d is None or _avail(k) <= d)]
    yi = [i for i, k in enumerate(yk) if k and (d is None or _avail(k, True) <= d)]
    pick = lambda arr, idx: [arr[i] for i in idx if i < len(arr)]  # noqa: E731
    out = {
        "eps_q": pick(fin.get("eps_q") or [], qi),
        "op_q": pick(fin.get("op_q") or [], qi),
        "rev_q": pick(fin.get("rev_q") or [], qi),
        "eps_y": pick(fin.get("eps_y") or [], yi),
        "op_y": pick(fin.get("op_y") or [], yi),
        "roe_y": pick(fin.get("roe_y") or [], yi),
        "q_last": qk[qi[-1]] if qi else None,
    }
    out["roe_q"] = fin.get("roe_q") if (d is None and qi) else (out["roe_y"][-1] if out["roe_y"] else None)
    if d is None:  # 오늘 기준일 때만 컨센서스·현재 지표
        for k in ("per", "pbr", "eps", "cns_eps", "cns_per", "div_yield", "cns_y", "cns_op_y", "cns_q"):
            out[k] = fin.get(k)
    # 누적 EPS(올해 누적 vs 작년 같은 기간) — 분기 5개 이상일 때
    q = [x for x in out["eps_q"] if x is not None]
    if out["q_last"] and len(out["eps_q"]) >= 5:
        m = int(out["q_last"][4:6])
        n = {3: 1, 6: 2, 9: 3, 12: 4}.get(m, 0)
        e = out["eps_q"]
        if n and len(e) >= n + 4 and all(x is not None for x in e[-n - 4:]):
            out["eps_cum"] = (sum(e[-n:]), sum(e[-n - 4:-4]))
    if not q and not out["eps_y"]:
        return None
    return out


# ---------- 팩터 ----------
def safe(x):
    return None if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))) else float(x)


def trend_factors(S, t):
    c, h = S["c"], S["h"]
    s250 = max(0, t - 249)
    hi = np.max(h[s250:t + 1])
    r = lambda n: c[t] / c[t - n] - 1 if t - n >= 0 and c[t - n] > 0 else None  # noqa: E731
    m20, m60, m120 = ma(c, 20, t), ma(c, 60, t), ma(c, 120, t)
    align = sum([c[t] > m20, m20 > m60, m60 > m120]) if not np.isnan(m120) else None
    mom12_1 = (c[t - 21] / c[t - 250] - 1) if t - 250 >= 0 and c[t - 250] > 0 else None
    rets = np.diff(np.log(c[max(0, t - 120):t + 1]))
    return {
        "hi52": safe(c[t] / hi) if hi > 0 else None,      # 52주 고가 대비(George-Hwang)
        "r20": safe(r(20)), "r60": safe(r(60)), "r120": safe(r(120)),
        "mom12_1": safe(mom12_1),
        "align": align,                                  # 0~3 정배열 단계
        "disp20": safe(disp(S, t, 20)), "disp60": safe(disp(S, t, 60)),
        "vol120": safe(np.std(rets) * np.sqrt(250)) if len(rets) > 20 else None,
    }


def flow_factors(S, t):
    mc = S["mcap"] or np.nan
    f20, i20 = ssum(S["fn"], t, 20), ssum(S["inn"], t, 20)
    f60, i60 = ssum(S["fn"], t, 60), ssum(S["inn"], t, 60)
    f5, i5 = ssum(S["fn"], t, 5), ssum(S["inn"], t, 5)
    s = max(0, t - 19)
    both = int(np.sum((S["fn"][s:t + 1] > 0) & (S["inn"][s:t + 1] > 0)))
    return {
        "f20": safe(f20), "i20": safe(i20), "f60": safe(f60), "i60": safe(i60), "f5": safe(f5), "i5": safe(i5),
        "flow20_pct": safe((f20 + i20) / mc * 100) if mc else None,   # 20일 외국인+기관 순매수 / 시총(%)
        "flow60_pct": safe((f60 + i60) / mc * 100) if mc else None,
        "both_days20": both,                                           # 20일 중 쌍끌이 매수일
        "amt20": safe(np.mean(S["amt"][max(0, t - 19):t + 1])),
    }


def earn_factors(F, price):
    """F = fin_asof 결과."""
    if not F:
        return {}
    k = fin_flags(F)
    op = [x for x in (F.get("op_q") or [])]
    out = {"eps_q_yoy": k.get("q_yoy"), "eps_q_qoq": k.get("q_qoq"), "eps_y_yoy": k.get("y_yoy"),
           "eps_cum_yoy": k.get("cum_yoy"), "roe": safe(F.get("roe_q"))}
    if len(op) >= 5 and op[-1] is not None and op[-5] is not None:
        out["op_q_yoy"] = growth(op[-1], op[-5])
    if len(op) >= 2 and op[-1] is not None and op[-2] is not None:
        out["op_q_qoq"] = growth(op[-1], op[-2])
    oy = F.get("op_y") or []
    if len(oy) >= 2 and oy[-1] is not None and oy[-2] is not None:
        out["op_y_yoy"] = growth(oy[-1], oy[-2])   # 최근 결산 연도 영업이익 전년비
    # 최근 4분기 EPS 합(TTM)
    e = [x for x in (F.get("eps_q") or [])[-4:] if x is not None]
    ttm = sum(e) if len(e) == 4 else (F.get("eps_y") or [None])[-1]
    out["eps_ttm"] = ttm
    if ttm and price:
        out["ey_ttm"] = ttm / price * 100            # 이익수익률(%) = 1/PER
    cns = F.get("cns_eps")
    if cns and price:
        out["ey_fwd"] = cns / price * 100
        if ttm and ttm > 0:
            out["eps_fwd_growth"] = (cns / ttm - 1) * 100   # 컨센서스가 보는 이익 증가율
    if F.get("pbr"):
        out["pbr"] = F["pbr"]
    if F.get("div_yield") is not None:
        out["div"] = F["div_yield"]
    for kk, v in list(out.items()):
        if isinstance(v, float) and v >= 999:
            out[kk] = 999.0
    return out


def pct_rank(vals):
    """None 제외 백분위(0~100)."""
    idx = [i for i, v in enumerate(vals) if v is not None]
    out = [None] * len(vals)
    if not idx:
        return out
    arr = np.array([vals[i] for i in idx], dtype=float)
    order = arr.argsort().argsort()
    n = len(arr)
    for j, i in enumerate(idx):
        out[i] = 100.0 * order[j] / max(n - 1, 1)
    return out


def clip(v, lo, hi):
    return None if v is None else max(lo, min(hi, v))
