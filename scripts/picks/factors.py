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
    # 실제 공시일(DART 접수일)이 있으면 그 날짜, 없으면 결산월+45/90일로 추정
    qd, yd = fin.get("q_dates"), fin.get("y_dates")
    okq = lambda i, k: _avail(k) <= d if not qd or not qd[i] else dt.date.fromisoformat(qd[i]) <= d  # noqa: E731
    oky = lambda i, k: _avail(k, True) <= d if not yd or not yd[i] else dt.date.fromisoformat(yd[i]) <= d  # noqa: E731
    qi = [i for i, k in enumerate(qk) if k and (d is None or okq(i, k))]
    yi = [i for i, k in enumerate(yk) if k and (d is None or oky(i, k))]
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
    eq = [x for x in pick(fin.get("eq_q") or [], qi) if x]
    out["eq_last"] = eq[-1] if eq else None   # 시점 기준 최근 자본총계(원) → PBR 계산용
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


def rsi(c, t, n=14):
    if t - n < 0:
        return None
    d = np.diff(c[t - n:t + 1])
    up, dn = d[d > 0].sum(), -d[d < 0].sum()
    return 100.0 if dn == 0 else float(100 - 100 / (1 + up / dn))


def trend_factors(S, t):
    """추세 '선별'(무엇을 살까)과 '타이밍'(지금 살까)을 나눠 계산."""
    c, h, v = S["c"], S["h"], S["v"]
    s250 = max(0, t - 249)
    hi = np.max(h[s250:t + 1])
    r = lambda n: c[t] / c[t - n] - 1 if t - n >= 0 and c[t - n] > 0 else None  # noqa: E731
    m20, m60, m120 = ma(c, 20, t), ma(c, 60, t), ma(c, 120, t)
    align = sum([c[t] > m20, m20 > m60, m60 > m120]) if not np.isnan(m120) else None
    # 최근 1개월을 뺀 모멘텀(단기 반전 효과 제거): 12-1, 6-1
    mom12_1 = (c[t - 21] / c[t - 250] - 1) if t - 250 >= 0 and c[t - 250] > 0 else None
    mom6_1 = (c[t - 21] / c[t - 126] - 1) if t - 126 >= 0 and c[t - 126] > 0 else None
    rets = np.diff(np.log(c[max(0, t - 250):t + 1]))
    vol = float(np.std(rets) * np.sqrt(250)) if len(rets) > 60 else None
    base = mom12_1 if mom12_1 is not None else mom6_1
    vadj = base / vol if (base is not None and vol) else None    # 변동성 조정 모멘텀(꾸준히 오른 종목 우대)
    # 거래량 절정: 최근 5일 중 하루라도 60일 평균의 4배 이상 + 그날 상승
    climax = False
    if t >= 65:
        av = np.mean(v[t - 64:t - 4]) or 0
        climax = bool(av and any(v[j] >= 4 * av and c[j] > c[j - 1] for j in range(t - 4, t + 1)))
    # 50일 상승일 거래량 / 하락일 거래량 (캔슬림 S: 매집 vs 분산)
    udvr = None
    if t >= 51:
        dc = np.diff(c[t - 50:t + 1])
        vv = v[t - 49:t + 1]
        up, dn = float(vv[dc > 0].sum()), float(vv[dc < 0].sum())
        udvr = up / dn if dn > 0 else None
    # IBD식 상대강도 원점수: 최근 3개월 2배 가중
    rs_raw = None
    if r(250) is not None and r(63) is not None:
        rs_raw = 0.4 * r(63) + 0.2 * (r(126) or 0) + 0.2 * (r(189) or 0) + 0.2 * r(250)
    return {
        "hi52": safe(c[t] / hi) if hi > 0 else None,      # 52주 고가 대비(George-Hwang)
        "udvr": safe(udvr), "rs_raw": safe(rs_raw), "above60": bool(not np.isnan(m60) and c[t] > m60),
        "r5": safe(r(5)), "r20": safe(r(20)), "r60": safe(r(60)), "r120": safe(r(120)),
        "mom12_1": safe(mom12_1), "mom6_1": safe(mom6_1), "vadj": safe(vadj), "vol": safe(vol),
        "align": align,                                  # 0~3 정배열 단계
        "disp20": safe(disp(S, t, 20)), "disp60": safe(disp(S, t, 60)),
        "rsi": safe(rsi(c, t)), "climax": climax,
        "ma20": safe(m20), "ma60": safe(m60),
    }


def timing(tf, close):
    """지금 사도 되는지(과열 여부)와 눌림 매수 구간. 제외하지 않고 표시만 한다.
    추격 주의: 20일선 +15% 초과 · RSI 75↑ · 1개월 +30%↑ · 거래량 절정 중 2개 이상(하나면 '다소 과열')
    눌림 매수: 정배열(2단계↑)인데 20일선 ±4% 이내·RSI 60 이하로 쉬어 가는 중"""
    if not tf or tf.get("disp20") is None:
        return {"state": "–", "why": [], "zone": None}
    why = []
    if tf["disp20"] > 115:
        why.append(f"20일선보다 {tf['disp20'] - 100:.0f}% 위")
    if (tf.get("rsi") or 0) >= 75:
        why.append(f"RSI {tf['rsi']:.0f}")
    if (tf.get("r20") or 0) >= 0.30:
        why.append(f"1개월 +{tf['r20'] * 100:.0f}%")
    if tf.get("climax"):
        why.append("최근 5일 거래량 폭증(평소 4배↑)")
    al = tf.get("align") or 0
    m20, m60 = tf.get("ma20"), tf.get("ma60")
    zone = None
    if m20 and m60:
        lo, hi_ = (min(m20, close), m20 * 1.03) if al >= 2 else (m60 * 0.98, m60 * 1.03)
        zone = [round(lo), round(min(hi_, close))] if lo < close else None
    if len(why) >= 2:
        st = "추격 주의"
    elif len(why) == 1:
        st = "다소 과열"
    elif al >= 2 and abs(tf["disp20"] - 100) <= 4 and (tf.get("rsi") or 50) <= 60:
        st = "눌림 매수"
    else:
        st = "보통"
    return {"state": st, "why": why, "zone": zone}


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
