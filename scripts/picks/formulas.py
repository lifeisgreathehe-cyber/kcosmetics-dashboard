"""키움식 조건검색식 10종(이종환 검색식)을 일봉·수급·실적 배열로 옮긴 것.

입력 S(한 종목): numpy 배열(과거→최근, 같은 길이)
  o,h,l,c,v      일봉 시가·고가·저가·종가·거래량
  amt            거래대금(백만원) — 네이버 일봉엔 거래대금이 없어 종가×거래량으로 근사
  fn, inn        외국인·기관 순매수 금액(백만원) — 순매수 수량×종가
  fq, iq         외국인·기관 순매수 수량(주)
  sh             상장주식수(현재값, 스칼라)
  fin            실적 dict(없으면 None): eps_q=[최근 분기 EPS…, 오래된 것부터], eps_y=[연간 EPS…], roe_q=최근 분기 ROE(연환산 %)
t = 판정 기준 봉 인덱스(오늘 = len-1). 백테스트는 과거 t로 같은 함수를 부른다(미래 데이터는 쓰지 않음).

키움 표현 해석
- "N봉이내 … 1회 이상" = 최근 N개 봉(오늘 포함) 중 하루라도 조건 충족
- "이평 상승추세유지 k회" = 이평이 k봉 연속 직전 봉보다 높음 (보합 허용이면 ≥)
- "이평이격도 a%~b% 1회이상"(기간 없음) = 오늘 종가/이평
- "신고가에 30%이내 근접" = 오늘 고가 ≥ 최근 250봉 최고가 × 0.7
- "k일전 기준 N일 누적" = t-k 봉에서 끝나는 N개 봉 합계
- 주봉 = 일봉을 주 단위로 묶은 것(이번 주는 진행 중인 주)
"""
import numpy as np


# ---------- 기본 도구 ----------
def ma(x, n, t):
    if t - n + 1 < 0:
        return np.nan
    return float(np.mean(x[t - n + 1:t + 1]))


def ma_series(x, n):
    """전체 이동평균 배열(앞부분 nan)."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        cs = np.cumsum(np.insert(x.astype(float), 0, 0.0))
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def ma_up(x, n, t, k, flat_ok=False):
    """n이평이 k봉 연속 상승(또는 상승+보합)."""
    if t - n - k + 1 < 0:
        return False
    vals = [ma(x, n, t - i) for i in range(k + 1)]  # 오늘, 1봉전, …
    for i in range(k):
        if flat_ok:
            if vals[i] < vals[i + 1]:
                return False
        elif not vals[i] > vals[i + 1]:
            return False
    return True


def ssum(x, t, n, lag=0):
    e = t - lag
    s = e - n + 1
    if s < 0:
        return np.nan
    return float(np.nansum(x[s:e + 1]))


def any_in(cond_fn, t, n):
    return any(cond_fn(t - i) for i in range(n) if t - i >= 1)


def chg(S, i):
    c = S["c"]
    return c[i] / c[i - 1] - 1 if i >= 1 and c[i - 1] > 0 else 0.0


def volr(S, i):
    v = S["v"]
    return v[i] / v[i - 1] if i >= 1 and v[i - 1] > 0 else 0.0


def avg_amt(S, t, n, today=True):
    e = t if today else t - 1
    if e - n + 1 < 0:
        return np.nan
    return float(np.mean(S["amt"][e - n + 1:e + 1]))


def disp(S, t, n):
    m = ma(S["c"], n, t)
    return S["c"][t] / m * 100 if m and m > 0 else np.nan


def near_high(S, t, n=250, pct=30):
    s = max(0, t - n + 1)
    hh = np.max(S["h"][s:t + 1])
    return S["h"][t] >= hh * (1 - pct / 100)


def new_high_within(S, t, look, within):
    """within봉 이내에 look봉 신고가(그 봉 고가가 자신 포함 look봉 최고가)."""
    h = S["h"]
    for i in range(within):
        j = t - i
        if j - look + 1 < 0:
            continue
        if h[j] >= np.max(h[j - look + 1:j + 1]):
            return True
    return False


def golden(S, t, n, within=5):
    c = S["c"]
    for i in range(within):
        j = t - i
        if j - n < 0:
            continue
        m1, m0 = ma(c, n, j), ma(c, n, j - 1)
        if c[j - 1] <= m0 and c[j] > m1:
            return True
    return False


def net_ratio(S, key, t, n, lag=1):
    """상장주식수 대비 순매수 수량(%)."""
    sh = S.get("sh") or 0
    if not sh:
        return np.nan
    return ssum(S[key], t, n, lag) / sh * 100


def pos_days(S, key, t, n, lag=1):
    e = t - lag
    s = e - n + 1
    if s < 0:
        return 0
    return int(np.sum(S[key][s:e + 1] > 0))


# ---------- 주봉 ----------
def weekly(S):
    """일봉 → 주봉 종가 배열과 일봉 인덱스→주봉 인덱스 매핑."""
    if "_wk" in S:
        return S["_wk"]
    d = S["d"]
    wid = np.array([np.datetime64(x, "D").astype("datetime64[W]").astype(int) if isinstance(x, str) else x for x in d])
    S["_wid"] = wid
    S["_wk"] = True
    return True


def wk_close_upto(S, t):
    """t일까지의 주봉 종가 배열(이번 주는 t일 종가로 마감한 것으로 본다)."""
    weekly(S)
    wid = S["_wid"][:t + 1]
    c = S["c"][:t + 1]
    last = np.r_[wid[1:] != wid[:-1], True]
    return c[last]


def wk_disp(S, t, n):
    w = wk_close_upto(S, t)
    if len(w) < n:
        return np.nan
    return w[-1] / np.mean(w[-n:]) * 100


def wk_ma_up(S, t, n, k):
    w = wk_close_upto(S, t)
    return ma_up(w, n, len(w) - 1, k)


def wk_align(S, t, a, b, cc):
    """주봉 a이평 < b이평 < cc이평 (예: 60<20<5)."""
    w = wk_close_upto(S, t)
    i = len(w) - 1
    x, y, z = ma(w, a, i), ma(w, b, i), ma(w, cc, i)
    return bool(x < y < z) if not np.isnan(x) else False


# ---------- 실적 ----------
def growth(cur, base):
    if cur is None or base is None:
        return None
    if base <= 0:
        return 999.0 if cur > 0 else None  # 흑자전환은 증가로 본다(적자 지속은 판단 불가)
    return (cur / base - 1) * 100


def fin_flags(fin):
    """키움 EPS증가율·ROE 조건에 쓰는 값."""
    if not fin:
        return {}
    q = fin.get("eps_q") or []
    y = fin.get("eps_y") or []
    out = {}
    if len(q) >= 5:
        out["q_yoy"] = growth(q[-1], q[-5])
    if len(q) >= 2:
        out["q_qoq"] = growth(q[-1], q[-2])
    if len(y) >= 2:
        out["y_yoy"] = growth(y[-1], y[-2])
    cum = fin.get("eps_cum")  # (올해 누적, 작년 같은 기간 누적)
    if cum:
        out["cum_yoy"] = growth(cum[0], cum[1])
    out["roe_q"] = fin.get("roe_q")
    return out


def ge(x, th):
    return x is not None and not (isinstance(x, float) and np.isnan(x)) and x >= th


# ---------- 검색식 ----------
def f_supply_leader(S, t, F):
    """10봉내 수급 주도주"""
    A = S["mcap"] >= 100_000
    B = any_in(lambda i: chg(S, i) >= 0.10, t, 10)
    C = any_in(lambda i: S["amt"][i] >= 70_000, t, 10)
    D = any_in(lambda i: volr(S, i) >= 3.0, t, 10)
    H = any_in(lambda i: chg(S, i) >= 0.04, t, 10)
    I = any_in(lambda i: S["amt"][i] >= 200_000, t, 10)
    J = any_in(lambda i: volr(S, i) >= 1.05, t, 10)
    E = 99 <= disp(S, t, 60) <= 160
    Fi = ssum(S["inn"], t, 10, 0) >= 10_000
    G = ssum(S["fn"], t, 10, 0) >= 20_000
    K = ma_up(S["c"], 20, t, 2)
    L = 100 <= wk_disp(S, t, 60) <= 155
    return A and ((B and C and D) or (H and I and J)) and E and (Fi or G) and K and L


def f_golden(S, t, F):
    """골든크로스"""
    A = S["mcap"] >= 300_000
    B = avg_amt(S, t, 10, True) >= 20_000
    X = golden(S, t, 20) or golden(S, t, 60) or golden(S, t, 120)
    M = ma_up(S["c"], 60, t, 2)
    return A and B and X and M


def f_goldilocks(S, t, F):
    """골디락스 수급주"""
    A = S["mcap"] >= 200_000
    B = any_in(lambda i: S["amt"][i] >= 15_000, t, 30)
    C = 90 <= disp(S, t, 60) <= 115
    D = pos_days(S, "fq", t, 40) >= 15
    E = pos_days(S, "iq", t, 40) >= 15
    Fo = ssum(S["fn"], t, 20, 1) >= 20_000
    G = ssum(S["inn"], t, 20, 1) >= 10_000
    H = near_high(S, t, 250, 30)
    I = ma_up(S["c"], 60, t, 5, flat_ok=True)
    J = ge(F.get("q_yoy"), 10)
    K = ge(F.get("q_qoq"), 10)
    L = ge(F.get("roe_q"), 2)
    M = abs(disp(S, t, 10) - 100) <= 3
    N = abs(disp(S, t, 20) - 100) <= 3
    O = abs(disp(S, t, 60) - 100) <= 3
    P = wk_ma_up(S, t, 20, 2)
    Q = abs(wk_disp(S, t, 20) - 100) <= 15
    return A and B and C and (D or E) and (Fo or G) and H and I and ((J or K) and L) and ((M and N) or O) and P and Q


def f_bull_trend(S, t, F):
    """대세 상승 종목"""
    c = S["c"]
    A = S["mcap"] >= 300_000
    B = ma(c, 60, t) < ma(c, 20, t) < c[t]
    C = avg_amt(S, t, 10, False) >= 50_000
    D = ssum(S["fn"], t, 20, 1) >= 10_000
    E = ssum(S["inn"], t, 20, 1) >= 10_000
    I = any_in(lambda i: S["amt"][i] >= 100_000, t, 10)
    Fm = ma_up(c, 60, t, 3)
    H = 100 <= disp(S, t, 60) <= 150
    J = 100 <= wk_disp(S, t, 60) <= 150
    return A and B and C and (D or E or I) and Fm and H and J


def f_leader_pullback(S, t, F):
    """대장주 눌림목"""
    c = S["c"]
    A = S["mcap"] >= 300_000
    B = avg_amt(S, t, 10, False) >= 30_000
    C = near_high(S, t, 250, 30)
    W = any_in(lambda i: S["amt"][i] >= 300_000, t, 60)
    D = ma(c, 120, t) < ma(c, 60, t) < ma(c, 20, t)
    K = ma_up(c, 60, t, 5)
    MNO = any(95 <= disp(S, t, n) <= 120 for n in (10, 20, 60))
    E = ssum(S["inn"], t, 20, 1) >= 10_000
    Fr = 0.05 <= net_ratio(S, "iq", t, 20) <= 100
    G = ssum(S["fn"], t, 20, 1) >= 10_000
    H = 0.05 <= net_ratio(S, "fq", t, 20) <= 100
    Sx = ssum(S["fn"], t, 60, 1) >= 10_000
    U = 0.2 <= net_ratio(S, "fq", t, 60) <= 99
    T = ssum(S["inn"], t, 60, 1) >= 10_000
    V = 0.2 <= net_ratio(S, "iq", t, 60) <= 99
    X = wk_ma_up(S, t, 20, 2)
    Y = 100 <= wk_disp(S, t, 60) <= 155
    flow = (E and Fr) or (G and H) or (Sx and U) or (T and V)
    return A and B and C and W and D and K and MNO and flow and X and Y


def f_double_buy(S, t, F):
    """메이저 쌍끌이"""
    A = S["mcap"] >= 200_000
    H = ma_up(S["c"], 60, t, 2)
    pair = any(t - k >= 0 and S["fn"][t - k] >= 20_000 and S["inn"][t - k] >= 20_000 for k in range(1, 10))
    return A and H and pair


def f_mid_supply(S, t, F):
    """메이저 중장기 수급주"""
    A = S["mcap"] >= 100_000
    B = any_in(lambda i: chg(S, i) >= 0.05, t, 10)
    C = any_in(lambda i: S["amt"][i] >= 100_000, t, 10)
    D = any_in(lambda i: volr(S, i) >= 3.0, t, 10)
    E = any_in(lambda i: S["amt"][i] >= 1_000_000, t, 10)
    Fv = any_in(lambda i: volr(S, i) >= 1.10, t, 10)
    G = 99 <= disp(S, t, 60) <= 130
    flow = False
    for n in (40, 60, 120):
        if (ssum(S["inn"], t, n, 1) >= 10_000 and 0.5 <= net_ratio(S, "iq", t, n) <= 99) or \
           (ssum(S["fn"], t, n, 1) >= 10_000 and 0.5 <= net_ratio(S, "fq", t, n) <= 99):
            flow = True
            break
    L = ma_up(S["c"], 60, t, 2)
    return A and B and ((C and D) or (E and Fv)) and G and flow and L


def f_new_high(S, t, F):
    """신고가"""
    A = S["mcap"] >= 300_000
    X = any(new_high_within(S, t, n, 3) for n in (20, 40, 60, 120))
    Fa = avg_amt(S, t, 40, False) >= 20_000
    return A and X and Fa


def f_market_leader(S, t, F):
    """시장 주도주"""
    A = S["mcap"] >= 200_000
    B = avg_amt(S, t, 10, False) >= 30_000
    Fw = wk_align(S, t, 60, 20, 5)
    D = ma_up(S["c"], 20, t, 2)
    E = any_in(lambda i: chg(S, i) >= 0.05, t, 20)
    H = wk_ma_up(S, t, 60, 2)
    I = new_high_within(S, t, 250, 20)
    return A and B and Fw and D and E and H and I


def f_earnings_rally(S, t, F):
    """실적주 폭풍 랠리"""
    c = S["c"]
    A = S["mcap"] >= 300_000
    B = ma(c, 100, t) < ma(c, 60, t) < ma(c, 20, t)
    Fa = avg_amt(S, t, 10, False) >= 50_000
    G = ssum(S["fn"], t, 10, 1) >= 20_000
    H = ssum(S["inn"], t, 10, 1) >= 20_000
    I = any_in(lambda i: S["amt"][i] >= 100_000, t, 10)
    sh = S.get("sh") or 0
    O = bool(sh) and any_in(lambda i: S["v"][i] / sh * 100 >= 2, t, 10)
    eps = any(ge(F.get(k), 5) for k in ("y_yoy", "cum_yoy", "q_yoy", "q_qoq"))
    N = ma_up(c, 60, t, 3)
    return A and B and Fa and (G or H or (I and O)) and eps and N


FORMULAS = [
    ("supply_leader", "10봉내 수급 주도주", f_supply_leader, "거래량 동반 장대양봉 + 기관·외국인 10일 순매수"),
    ("golden", "골든크로스", f_golden, "5봉 내 20·60·120일선 돌파 + 60일선 상승"),
    ("goldilocks", "골디락스 수급주", f_goldilocks, "60일선 근처 눌림 + 메이저 꾸준한 매수 + EPS 증가"),
    ("bull_trend", "대세 상승", f_bull_trend, "정배열 상승추세 + 메이저 20일 순매수"),
    ("leader_pullback", "대장주 눌림목", f_leader_pullback, "정배열 대장주가 눌릴 때 메이저 매집"),
    ("double_buy", "메이저 쌍끌이", f_double_buy, "9일 내 기관·외국인이 같은 날 각 200억 이상 매수"),
    ("mid_supply", "메이저 중장기 수급주", f_mid_supply, "40~120일 매집 + 최근 거래량 동반 5% 상승"),
    ("new_high", "신고가", f_new_high, "3봉 내 20~120일 신고가 + 거래대금 200억"),
    ("market_leader", "시장 주도주", f_market_leader, "주봉 정배열 + 20봉 내 52주 신고가"),
    ("earnings_rally", "실적주 폭풍 랠리", f_earnings_rally, "정배열 + 대규모 거래 + EPS 5% 이상 증가"),
]

NEED_FIN = {"goldilocks", "earnings_rally"}


def run_all(S, t, fin=None):
    F = fin_flags(fin)
    hits = []
    for key, _, fn, _ in FORMULAS:
        if key in NEED_FIN and not F:
            continue
        try:
            if fn(S, t, F):
                hits.append(key)
        except (IndexError, ValueError, ZeroDivisionError, TypeError):
            pass
    return hits
