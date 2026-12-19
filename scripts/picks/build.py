"""오늘의 종목 추천 — 수집 JSON → docs/picks/data/picks.json

1) 이종환 검색식 10종 각각의 오늘 해당 종목
2) 검증된 대안 전략(52주 신고가+이익 개선, 수급 강도, 퀄리티·밸류)
3) 추세·실적·수급·밸류 4축 종합 점수(가중치는 backtest.json의 검증 결과, 없으면 기본값)로 최종 추천
4) 이미 분석한 업종 대시보드 기업은 우리 적정가·5년 기대수익률·피셔 점수를 밸류 축에 반영
5) 지난 추천의 실제 성과(raw/picks/history.json에 매일 기록)

사용: python scripts/picks/build.py --raw /tmp/picks_raw.json
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from formulas import FORMULAS, run_all  # noqa: E402
from factors import to_arrays, at, fin_asof, trend_factors, flow_factors, earn_factors, pct_rank, clip, timing  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "picks" / "data"
HIST = ROOT / "raw" / "picks" / "history.json"
CNS = ROOT / "raw" / "picks" / "consensus.json"
IND_NAMES = {"cosmetics": "화장품", "semi": "반도체", "chem": "화학·정유", "battery": "2차전지", "food": "음식료",
             "apparel": "의류", "logistics": "물류·운송", "auto": "자동차", "steel": "철강", "travel": "여행",
             "bio": "바이오·제약", "construction": "건설", "ship": "조선", "energy": "에너지", "internet": "인터넷·게임", "finance": "금융"}
sys.path.insert(0, str(ROOT / "scripts")); import industries as _IR  # 업종 등록부(config/industries.json)
IND_NAMES.update({k: v for k, v in _IR.short_names().items() if k not in IND_NAMES})
DEFAULT_W = {"trend": 0.30, "earn": 0.25, "flow": 0.25, "value": 0.20}


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return default


def covered():
    """업종 대시보드에서 분석 중인 기업의 적정가·기대수익률·피셔 점수."""
    out = {}
    dirs = [("cosmetics", ROOT / "docs" / "data", "../")] + \
           [(d.parent.parent.name, d.parent, f"../{d.parent.parent.name}/") for d in sorted((ROOT / "docs").glob("*/data/valuation.json"))]
    for ind, d, url in dirs:
        if ind in ("picks", "report", "backtest"):
            continue
        val = (jload(d / "valuation.json", {}) or {}).get("companies", {})
        deep = (jload(d / "deep.json", {}) or {}).get("companies", {})
        for code, v in val.items():
            if not isinstance(v, dict):
                continue
            dcf = v.get("dcf") or {}
            base = ((dcf.get("scenarios") or {}).get("base") or {})
            mk = v.get("marks") or {}
            er = (((v.get("lens") or {}).get("er5") or {}).get("sc") or {}).get("base") or {}
            dp = deep.get(code) or {}
            fs = dp.get("fisher_score")
            out[code] = {
                "ind": ind, "ind_name": IND_NAMES.get(ind, ind), "url": url, "group": v.get("group"),
                "fair": base.get("per_share"), "fair_up": base.get("upside"),
                "marks_up": mk.get("weighted_upside"), "buy_ps": mk.get("buy_ps"), "max_loss": mk.get("max_loss"),
                "er5": er.get("ret"), "quant_up": (v.get("quant") or {}).get("upside"),
                "fisher": fs, "fisher_max": len(dp.get("fisher") or []) * 2 if fs is not None else None,
            }
    return out


def qlabel(k):
    if not k:
        return ""
    y, m = k[2:4], int(k[4:6])
    return f"{(m - 1) // 3 + 1}Q{y}"


def eok(x):
    """백만원 → '1,234억'."""
    if x is None:
        return "-"
    v = x / 100
    return f"{v:+,.0f}억" if abs(v) < 10000 else f"{v / 10000:+,.1f}조"


def pc(x, d=0):
    return "-" if x is None else (f"{x:+.{d}f}%" if x < 900 else "흑자전환")


def explain(r, cov):
    tf, ff, ef = r["tf"], r["ff"], r["ef"]
    w = {}
    al = {3: "완전 정배열(주가>20>60>120일선)", 2: "정배열 진행 중", 1: "역배열에서 반등 시도", 0: "역배열"}.get(tf.get("align"), "")
    mm = tf.get("mom12_1") if tf.get("mom12_1") is not None else tf.get("mom6_1")
    w["trend"] = (f"52주 고가의 {tf['hi52'] * 100:.0f}% 위치 · 최근 1개월 제외 {'12' if tf.get('mom12_1') is not None else '6'}개월 {pc(mm and mm * 100)}"
                  f" · 1개월 {pc(tf.get('r20') and tf['r20'] * 100)} · {al}") if tf.get("hi52") else ""
    if r.get("no_earn_support"):
        w["trend"] += " · 실적 뒷받침이 약한 상승이라 감점"
    e = []
    if ef.get("op_q_yoy") is not None:
        e.append(f"{qlabel(r['q_last'])} 영업이익 전년비 {pc(ef['op_q_yoy'])}")
    if ef.get("eps_q_yoy") is not None:
        e.append(f"EPS 전년비 {pc(ef['eps_q_yoy'])}")
    if ef.get("eps_fwd_growth") is not None:
        e.append(f"컨센서스 연간 EPS(최근 4분기 대비) {pc(ef['eps_fwd_growth'])}")
    if r.get("rev20") is not None:
        e.append(f"최근 20일 컨센서스 EPS {pc(r['rev20'], 1)} 수정")
    w["earn"] = " · ".join(e) or "실적 자료 없음"
    w["flow"] = (f"20일 외국인 {eok(ff['f20'])}·기관 {eok(ff['i20'])} (시총의 {ff['flow20_pct']:+.2f}%), "
                 f"20일 중 {ff['both_days20']}일 동시 순매수") if ff.get("flow20_pct") is not None else ""
    v = []
    if ef.get("ey_fwd"):
        v.append(f"추정 PER {100 / ef['ey_fwd']:.1f}배" if ef["ey_fwd"] > 0 else "추정 적자")
    elif ef.get("ey_ttm"):
        v.append(f"PER {100 / ef['ey_ttm']:.1f}배" if ef["ey_ttm"] > 0 else "적자")
    if ef.get("pbr"):
        v.append(f"PBR {ef['pbr']:.2f}배")
    if ef.get("roe") is not None:
        v.append(f"ROE {ef['roe']:.1f}%")
    if cov:
        if cov.get("fair_up") is not None:
            v.append(f"{cov['ind_name']} 대시보드 적정가 대비 {cov['fair_up']:+.0f}%")
        if cov.get("er5") is not None:
            v.append(f"5년 기대수익률 연 {cov['er5']:.1f}%")
    w["value"] = " · ".join(v)
    risk = []
    if tf.get("disp60") and tf["disp60"] > 140:
        risk.append(f"60일선보다 {tf['disp60'] - 100:.0f}% 위 — 단기 과열, 눌림 때 분할 매수")
    if tf.get("disp20") and tf["disp20"] > 120:
        risk.append("20일선 이격 20%↑")
    if ef.get("eps_ttm") is not None and ef["eps_ttm"] <= 0:
        risk.append("최근 4분기 적자 — 밸류 판단 어려움")
    if ff.get("f20") is not None and ff["f20"] < 0 and ff["i20"] < 0:
        risk.append("외국인·기관 모두 20일 순매도")
    if cov and cov.get("max_loss") and cov["max_loss"] > 40:
        risk.append(f"하방 스트레스 시 최대 −{cov['max_loss']:.0f}%")
    if ef.get("op_q_yoy") is not None and ef["op_q_yoy"] < 0:
        risk.append("최근 분기 영업이익 감소")
    w["risk"] = " · ".join(risk)
    return w


def score_all(R, cov, W):
    """4축 점수(0~100). 모두 같은 날 전 종목 안에서의 백분위."""
    g = lambda key, src: [r[src].get(key) for r in R]  # noqa: E731
    p_hi = pct_rank(g("hi52", "tf"))
    p_mom = pct_rank([r["tf"]["mom12_1"] if r["tf"].get("mom12_1") is not None else r["tf"].get("mom6_1") for r in R])
    p_vadj = pct_rank(g("vadj", "tf"))
    p_e_op = pct_rank([clip(r["ef"].get("op_q_yoy"), -100, 300) for r in R])
    p_e_eps = pct_rank([clip(r["ef"].get("eps_q_yoy"), -100, 300) for r in R])
    p_e_fwd = pct_rank([clip(r["ef"].get("eps_fwd_growth"), -100, 300) for r in R])
    p_e_rev = pct_rank([r.get("rev20") for r in R])
    p_e_y = pct_rank([clip(r["ef"].get("op_y_yoy", r["ef"].get("eps_y_yoy")), -100, 300) for r in R])
    p_f20 = pct_rank(g("flow20_pct", "ff"))
    p_f60 = pct_rank(g("flow60_pct", "ff"))
    p_both = pct_rank(g("both_days20", "ff"))
    p_ey = pct_rank([r["ef"].get("ey_fwd", r["ef"].get("ey_ttm")) for r in R])
    p_rp = pct_rank([(r["ef"]["roe"] / r["ef"]["pbr"]) if r["ef"].get("roe") is not None and r["ef"].get("pbr") else None for r in R])
    p_cov = pct_rank([(cov.get(r["code"]) or {}).get("fair_up") for r in R])

    def mean(*xs, wts=None):
        pairs = [(x, (wts[i] if wts else 1)) for i, x in enumerate(xs) if x is not None]
        return sum(x * w for x, w in pairs) / sum(w for _, w in pairs) if pairs else None

    # 그날 절반 이상 종목에 값이 있는 축만 '빠짐 감점' 대상(과거 시점에 자료 자체가 없는 축은 감점하지 않음)
    for i, r in enumerate(R):
        al = r["tf"].get("align")
        hits = min(len(r["hits"]), 3) / 3 * 100
        r["sc"] = {
            "trend": mean(p_hi[i], p_mom[i], p_vadj[i], al / 3 * 100 if al is not None else None, hits, wts=[0.3, 0.15, 0.2, 0.15, 0.2]),
            "earn": mean(p_e_op[i], p_e_eps[i], p_e_fwd[i], p_e_rev[i], p_e_y[i], wts=[0.25, 0.15, 0.25, 0.15, 0.2]),
            "flow": mean(p_f20[i], p_f60[i], p_both[i], wts=[0.5, 0.3, 0.2]),
            "value": mean(p_ey[i], p_rp[i], p_cov[i], wts=[0.4, 0.3, 0.6 if p_cov[i] is not None else 0]),
        }
        sc = r["sc"]
        # 적자 기업은 밸류 점수를 낮게, 과열은 추세 점수 감점
        if r["ef"].get("eps_ttm") is not None and r["ef"]["eps_ttm"] <= 0 and sc["value"] is not None:
            sc["value"] = min(sc["value"], 20)
        d60 = r["tf"].get("disp60")
        if d60 and d60 > 150 and sc["trend"] is not None:
            sc["trend"] -= min(30, (d60 - 150) / 2)
        # 실적이 뒷받침하지 않는 강한 상승은 감점(테마성 급등이 꺼질 위험)
        r["no_earn_support"] = bool(sc["trend"] is not None and sc["trend"] >= 70 and sc["earn"] is not None and sc["earn"] < 40)
        if r["no_earn_support"]:
            sc["trend"] -= 10
    cover = {k: sum(1 for r in R if r["sc"][k] is not None) / max(len(R), 1) for k in W}
    for r in R:
        sc = r["sc"]
        sc["total"] = total_score(sc, W, cover)
        for k in list(sc):
            if sc[k] is not None:
                sc[k] = round(sc[k], 1)


def total_score(sc, W, cover):
    """가중 평균. 그날 대부분 종목에 있는 축(커버 50%↑)이 이 종목에 없으면 축당 8점 감점."""
    parts = [(sc[k], W[k]) for k in W if sc.get(k) is not None and W[k] > 0]
    if not parts or sum(w for _, w in parts) == 0:
        return None
    miss = sum(1 for k in W if sc.get(k) is None and W[k] > 0 and cover.get(k, 0) >= 0.5)
    return round(sum(x * w for x, w in parts) / sum(w for _, w in parts) - 8 * miss, 1)


def canslim_prep(R):
    """상대강도 순위(RS 0~99)와 시장 방향(M: 60일선 위 종목 비율)."""
    rs = pct_rank([r["tf"].get("rs_raw") for r in R])
    for r, x in zip(R, rs):
        r["rs"] = None if x is None else round(x * 0.99)
    br = [r["tf"].get("above60") for r in R]
    return round(100 * sum(br) / max(len(br), 1), 1)


def canslim(r, breadth, need_m=True):
    """윌리엄 오닐 CAN SLIM을 쓸 수 있는 자료로 옮긴 것. 통과 항목 목록을 돌려준다."""
    tf, ff, ef = r["tf"], r["ff"], r["ef"]
    y = ef.get("eps_y_yoy") if ef.get("eps_y_yoy") is not None else ef.get("op_y_yoy")
    q = next((ef.get(k) for k in ("eps_q_yoy", "op_q_yoy") if ef.get(k) is not None), None)
    if q is None:   # 과거 시점(백테스트)엔 분기 전년비 자료가 없어 전분기비, 그것도 없으면 연간으로 대체
        q = ef.get("eps_q_qoq") if ef.get("eps_q_qoq") is not None else y
    ok = {
        "C": q is not None and q >= 25,                                          # 최근 분기 EPS 전년비 25%↑
        "A": (y is not None and y >= 20) and (ef.get("roe") or 0) >= 15,         # 연간 EPS 20%↑ + ROE 15%↑
        "N": (tf.get("hi52") or 0) >= 0.85,                                      # 52주 신고가 15% 이내
        "S": (tf.get("udvr") or 0) >= 1.1,                                       # 상승일 거래량 > 하락일
        "L": (r.get("rs") or 0) >= 80,                                           # 상대강도 상위 20%
        "I": (ff.get("flow60_pct") or 0) > 0,                                    # 60일 외국인+기관 순매수
        "M": breadth >= 50,                                                      # 60일선 위 종목 50%↑
    }
    keys = "CANSLI" + ("M" if need_m else "")
    return all(ok[k] for k in keys), ok


def core_portfolio(R, index, top=50, cap=0.30):
    """코스피 이기기 포트폴리오(타임머신 실험 1등 방식): 시총 상위 50개를 시총 × (0.5 + 추세점수/100) 비중으로,
    한 종목 최대 30%. 코스피가 200일 평균선 아래면 전부 현금. 한 달에 한 번 맞추는 것을 전제로 함."""
    k = index.get("KOSPI") or {}
    ds = sorted(k)
    ma200 = float(np.mean([k[d] for d in ds[-200:]])) if len(ds) >= 200 else None
    last = k[ds[-1]] if ds else None
    ok = None if ma200 is None else bool(last >= ma200)
    rs = sorted([r for r in R if r["sc"].get("trend") is not None], key=lambda r: -r["mcap"])[:top]
    w = np.array([r["mcap"] * (0.5 + r["sc"]["trend"] / 100) for r in rs], dtype=float)
    cw = np.array([r["mcap"] for r in rs], dtype=float)
    w, cw = w / w.sum(), cw / cw.sum()
    for _ in range(8):
        w = np.minimum(w, cap)
        w = w / w.sum()
    hold = sorted([[r["code"], r["name"], round(float(x) * 100, 2), round(float(c) * 100, 2), round(r["sc"]["trend"], 1)]
                   for r, x, c in zip(rs, w, cw)], key=lambda x: -x[2])
    return {"regime_ok": ok, "kospi": last, "kospi_date": ds[-1] if ds else None, "ma200": None if ma200 is None else round(ma200, 2),
            "gap": None if ma200 is None else round((last / ma200 - 1) * 100, 2), "holdings": hold}


def gate(r):
    """최종 추천 조건: 트렌드에 맞고(정배열 2단계 이상) · 실적 개선 · 수급 유입 · 흑자."""
    tf, ff, ef = r["tf"], r["ff"], r["ef"]
    q = [ef.get(k) for k in ("op_q_yoy", "eps_q_yoy") if ef.get(k) is not None]
    if q:   # 분기 실적이 있으면 분기 기준, 없으면(과거 시점) 연간 기준
        improving = any(x > 0 for x in q) or (ef.get("eps_fwd_growth") or 0) > 10
    else:
        improving = (ef.get("op_y_yoy") or ef.get("eps_y_yoy") or -1) > 0 or (ef.get("eps_fwd_growth") or 0) > 10
    return ((tf.get("align") or 0) >= 2 and improving and (ff.get("flow20_pct") or 0) > 0
            and (ef.get("eps_ttm") or 0) > 0 and (tf.get("disp60") or 999) <= 150 and (ff.get("amt20") or 0) >= 3000)


def consensus_revision(raw_stocks, today):
    """매일 추정 EPS를 기록해 두고 20거래일 전 대비 변화율(이익 수정)을 계산."""
    H = jload(CNS, {"series": {}})
    ser = H.setdefault("series", {})
    for code, p in raw_stocks.items():
        ce = (p.get("fin") or {}).get("cns_eps")
        if ce is None:
            continue
        s = ser.setdefault(code, [])
        if not s or s[-1][1] != ce:
            if s and s[-1][0] == today:
                s[-1] = [today, ce]
            else:
                s.append([today, ce])
        del s[:-60]
    H["updated"] = today
    CNS.parent.mkdir(parents=True, exist_ok=True)
    CNS.write_text(json.dumps(H, ensure_ascii=False, separators=(",", ":")), "utf-8")
    start = (dt.date.fromisoformat(today) - dt.timedelta(days=28)).isoformat()
    rev = {}
    first = min((s[0][0] for s in ser.values() if s), default=today)
    if first > start:  # 기록이 4주 미만이면 아직 계산하지 않음
        return rev, first
    for code, s in ser.items():
        old = [v for d, v in s if d <= start]
        if old and old[-1] and s[-1][1] is not None and old[-1] > 0:
            rev[code] = (s[-1][1] / old[-1] - 1) * 100
    return rev, first


MILESTONES = [(21, "1개월"), (63, "3개월"), (126, "6개월"), (250, "1년")]


def track(history, closes, today, best, hits_by, names, markets, index):
    """날짜별 최종 추천(최대 30종목)을 영구 보관하고 1·3·6·12개월 뒤 성과를 고정 기록.
    추천일 종가 기준(실제로는 다음 날 사게 되므로 약간 차이), 같은 시장 지수(코스피·코스닥) 대비 초과수익."""
    history = history or {"days": {}}
    days = history.setdefault("days", {})
    idx_today = {m: (index.get(m) or {}).get(today) for m in ("KOSPI", "KOSDAQ")}
    days[today] = {"best": [[c, closes.get(c), names.get(c), markets.get(c)] for c in best[:30]],
                   "idx": idx_today,
                   "formula": {k: [[c, closes.get(c)] for c in v[:30]] for k, v in hits_by.items()},
                   "ms": (days.get(today) or {}).get("ms", {})}
    # 거래일 달력: 기록된 추천일 + 지수 날짜
    cal = sorted(set(days) | {d for m in index.values() for d in m})
    pos = {d: i for i, d in enumerate(cal)}
    for d, x in days.items():
        # 예전 형식 기록([코드, 종가]만) 보완: 그날 지수·종목명·시장
        if not x.get("idx") and any((index.get(m) or {}).get(d) for m in ("KOSPI", "KOSDAQ")):
            x["idx"] = {m: (index.get(m) or {}).get(d) for m in ("KOSPI", "KOSDAQ")}
        x["best"] = [r if len(r) >= 4 else [r[0], r[1], names.get(r[0]), markets.get(r[0])] for r in x.get("best", [])]
        # 검색식 목록은 260일만 보관(용량), 최종 추천은 영구 보관
        if d < sorted(days)[max(0, len(days) - 260)]:
            x.pop("formula", None)
        elapsed = len([c for c in cal if d < c <= today])
        ms = x.setdefault("ms", {})
        for h, _ in MILESTONES:
            if str(h) not in ms and elapsed >= h:
                ms[str(h)] = {"date": today, "px": {c: closes.get(c) for c, *_ in x["best"]}, "idx": idx_today}
        x["elapsed"] = elapsed

    def stats(x, px, idx):
        rows, rs, ex = [], [], []
        for c, p0, *meta in x["best"]:
            p1 = px.get(c)
            mk = (meta[1] if len(meta) > 1 else None) or markets.get(c) or "KOSPI"
            i0, i1 = (x.get("idx") or {}).get(mk), (idx or {}).get(mk)
            r = (p1 / p0 - 1) * 100 if p0 and p1 else None
            b = (i1 / i0 - 1) * 100 if i0 and i1 else None
            rows.append([c, (meta[0] if meta else None) or names.get(c), None if r is None else round(r, 2), None if (r is None or b is None) else round(r - b, 2)])
            if r is not None:
                rs.append(r)
                if b is not None:
                    ex.append(r - b)
        return {"n": len(rs), "ret": round(float(np.mean(rs)), 2) if rs else None,
                "ex": round(float(np.mean(ex)), 2) if ex else None,
                "hit": round(100 * float(np.mean([e > 0 for e in ex])), 0) if ex else None,
                "win": round(100 * float(np.mean([r > 0 for r in rs])), 0) if rs else None}, rows

    cohorts = []
    for d in sorted(days, reverse=True):
        x = days[d]
        if not x.get("best"):
            continue
        now, rows = stats(x, closes, idx_today)
        co = {"date": d, "n": len(x["best"]), "elapsed": x.get("elapsed", 0), "now": now if d != today else None, "ms": {}, "stocks": rows if d != today else
              [[c, (m[0] if m else None) or names.get(c), None, None] for c, p0, *m in x["best"]]}
        for h, _ in MILESTONES:
            m = x["ms"].get(str(h))
            if m:
                co["ms"][str(h)], _r = stats(x, m["px"], m["idx"])
                co["ms"][str(h)]["date"] = m["date"]
        cohorts.append(co)
    summ = {}
    for h, lab in [(0, "현재까지")] + MILESTONES:
        xs = [c["now"] if h == 0 else c["ms"].get(str(h)) for c in cohorts]
        xs = [v for v in xs if v and v.get("ret") is not None]
        summ[str(h)] = {"label": lab, "cohorts": len(xs),
                        "ret": round(float(np.mean([v["ret"] for v in xs])), 2) if xs else None,
                        "ex": round(float(np.mean([v["ex"] for v in xs if v["ex"] is not None])), 2) if any(v["ex"] is not None for v in xs) else None,
                        "hit": round(float(np.mean([v["hit"] for v in xs if v["hit"] is not None])), 0) if any(v["hit"] is not None for v in xs) else None,
                        "beat": round(100 * float(np.mean([v["ex"] > 0 for v in xs if v["ex"] is not None])), 0) if any(v["ex"] is not None for v in xs) else None}
    perf = [{"date": c["date"], "n": c["now"]["n"], "best": c["now"]["ret"], "formula_avg": None} for c in cohorts if c["now"]]
    return history, perf, {"updated": today, "milestones": [[h, l] for h, l in MILESTONES], "summary": summ, "cohorts": cohorts}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    a = ap.parse_args()
    raw = json.loads(Path(a.raw).read_text("utf-8"))
    U = {u["code"]: u for u in raw["universe"]}
    cov = covered()
    bt = jload(OUT / "backtest.json", {}) or {}
    W = bt.get("weights") or DEFAULT_W
    W_src = "백테스트 검증 가중치" if bt.get("weights") else "기본 가중치(백테스트 전)"
    asof = raw["asof"]
    R = []
    last_date = None
    for code, p in raw["stocks"].items():
        u = U.get(code)
        if not u:
            continue
        S = to_arrays(p, u["shares"], u["mcap"])
        t = len(S["c"]) - 1
        at(S, t)
        F = fin_asof(p.get("fin"), None)
        hits = run_all(S, t, F)
        last_date = max(last_date or "", S["d"][t])
        R.append({"code": code, "name": u["name"], "market": u["market"], "mcap": u["mcap"], "close": S["c"][t],
                  "date": S["d"][t], "chg": round((S["c"][t] / S["c"][t - 1] - 1) * 100, 2) if t else None,
                  "hits": hits, "tf": trend_factors(S, t), "ff": flow_factors(S, t), "ef": earn_factors(F, S["c"][t]),
                  "q_last": (F or {}).get("q_last"), "fin": p.get("fin") or {},
                  "spark": [round(x) for x in S["c"][-120:][::3]]})
    today = (last_date or asof[:10])
    rev, cns_from = consensus_revision(raw["stocks"], today)
    for r in R:
        r["rev20"] = rev.get(r["code"])
    breadth = canslim_prep(R)
    for r in R:
        r["cs_pass"], r["cs"] = canslim(r, breadth, need_m=False)
    score_all(R, cov, W)
    R.sort(key=lambda r: -(r["sc"]["total"] or -999))
    best = [r["code"] for r in R if gate(r) and r["sc"]["total"] is not None][:30]
    hits_by = {k: [r["code"] for r in sorted([r for r in R if k in r["hits"]], key=lambda r: -(r["sc"]["total"] or 0))] for k, *_ in FORMULAS}

    def top(fn, key, n=20):
        return [r["code"] for r in sorted([r for r in R if fn(r)], key=key)[:n]]

    strategies = [
        {"key": "canslim", "name": "CAN SLIM (윌리엄 오닐)",
         "desc": f"C 최근 분기 EPS 전년비 25%↑ · A 연간 EPS 20%↑+ROE 15%↑ · N 52주 고가 15% 이내 · S 50일 상승일 거래량이 하락일보다 많음 · L 상대강도 상위 20% · I 60일 외국인+기관 순매수 · M 시장 방향(지금 60일선 위 종목 {breadth}% → {'상승장, 매수 가능' if breadth >= 50 else '약세장 — 오닐은 신규 매수 보류를 권함'}). 종목 조건 6개를 모두 통과한 종목을 상대강도 순으로 보여 줍니다.",
         "codes": top(lambda r: r["cs_pass"], lambda r: -(r.get("rs") or 0))},
        {"key": "hi52_earn", "name": "52주 신고가 근접 + 이익 개선",
         "desc": "52주 고가의 90% 이상에 있으면서 최근 분기 영업이익이 전년보다 늘고 컨센서스도 증가를 보는 종목. 52주 신고가 효과(George·Hwang 2004)와 실적 발표 후 추세(PEAD)를 합친 전략으로 한국 시장에서도 효과가 확인된 편입니다.",
         "codes": top(lambda r: (r["tf"].get("hi52") or 0) >= 0.9 and (r["ef"].get("op_q_yoy") or -1) > 0 and (r["ef"].get("eps_fwd_growth") or 0) > 0,
                      lambda r: -(r["sc"]["earn"] or 0))},
        {"key": "flow_strength", "name": "외국인·기관 수급 강도",
         "desc": "20일 외국인+기관 순매수를 시가총액으로 나눈 비율 상위. 금액 기준(검색식)과 달리 회사 크기를 맞춰 중소형주의 의미 있는 매집도 잡습니다. 한국 시장에서 외국인·기관 순매수는 1~3개월 수익률에 양(+)의 예측력이 보고돼 왔습니다.",
         "codes": top(lambda r: (r["ff"].get("flow20_pct") or 0) > 0 and (r["ff"].get("amt20") or 0) >= 3000 and (r["tf"].get("align") or 0) >= 1,
                      lambda r: -(r["ff"].get("flow20_pct") or 0))},
        {"key": "quality_value", "name": "퀄리티·밸류 (마법공식형)",
         "desc": "이익수익률(1/PER)과 ROE를 함께 높게 보는 그린블라트식 순위. 추세가 꺾이지 않은(정배열 1단계 이상) 종목으로 좁혀 '싸지만 계속 빠지는' 함정을 줄였습니다.",
         "codes": top(lambda r: (r["ef"].get("roe") or 0) >= 8 and (r["ef"].get("ey_fwd") or r["ef"].get("ey_ttm") or 0) > 0 and (r["tf"].get("align") or 0) >= 1,
                      lambda r: -(r["sc"]["value"] or 0))},
        {"key": "revision", "name": "컨센서스 상향",
         "desc": "증권사 추정 EPS가 최근 4주간 올라간 종목(이익 수정 모멘텀). 기록을 매일 쌓아 4주가 지나면 자동으로 켜집니다." + ("" if rev else f" (기록 시작 {cns_from}, 아직 4주 미만)"),
         "codes": top(lambda r: (r.get("rev20") or 0) > 2, lambda r: -(r.get("rev20") or 0))},
    ]
    keep = set(best) | {c for v in hits_by.values() for c in v} | {c for s in strategies for c in s["codes"]} | {r["code"] for r in R[:150]}
    stocks = {}
    for r in R:
        if r["code"] not in keep:
            continue
        cv = cov.get(r["code"])
        f = r["fin"]
        stocks[r["code"]] = {
            "name": r["name"], "market": r["market"], "mcap": r["mcap"], "close": r["close"], "chg": r["chg"],
            "hits": r["hits"], "sc": r["sc"], "gate": r["code"] in best,
            "tf": r["tf"], "ff": r["ff"], "ef": r["ef"], "q": qlabel(r["q_last"]), "rev20": r.get("rev20"),
            "cs": r.get("cs"), "rs": r.get("rs"),
            "why": explain(r, cv), "cov": cv, "timing": timing(r["tf"], r["close"]), "no_earn": r.get("no_earn_support"), "summary": f.get("summary"), "spark": r["spark"],
            "op_q": list(zip([qlabel(k) for k in f.get("q_keys") or []], f.get("op_q") or [])),
        }
    closes = {r["code"]: r["close"] for r in R}
    names = {r["code"]: r["name"] for r in R}
    markets = {r["code"]: r["market"] for r in R}
    for d in (jload(HIST, {}) or {}).get("days", {}).values():   # 대상에서 빠진 과거 추천 종목
        for row in d.get("best", []):
            if len(row) > 3:
                names.setdefault(row[0], row[2])
                markets.setdefault(row[0], row[3])
    closes.update({c: v for c, v in (raw.get("extra_close") or {}).items() if c not in closes})
    history, perf, tracker = track(jload(HIST), closes, today, best, hits_by, names, markets, raw.get("index") or {})
    (OUT / "track.json").parent.mkdir(parents=True, exist_ok=True)
    (OUT / "track.json").write_text(json.dumps(tracker, ensure_ascii=False, separators=(",", ":")), "utf-8")
    HIST.write_text(json.dumps(history, ensure_ascii=False, separators=(",", ":")), "utf-8")
    core = core_portfolio(R, raw.get("index") or {})
    out = {
        "core": core,
        "asof": asof, "date": today, "n_universe": len(R), "excluded": raw.get("excluded"),
        "weights": W, "weights_src": W_src, "best": best, "breadth": breadth,
        "formulas": [{"key": k, "name": n, "desc": d, "codes": hits_by[k]} for k, n, _, d in FORMULAS],
        "strategies": strategies, "stocks": stocks, "perf": perf,
        "notes": {"amt": "거래대금 = 종가×거래량(네이버 일봉에 거래대금이 없어 근사)",
                  "flow": "외국인·기관 순매수 금액 = 순매수 수량×그날 종가(네이버 투자자별 매매동향)",
                  "fin": "실적·컨센서스: 네이버 금융(FnGuide 제공) 분기·연간 재무",
                  "excl": "검색 제외: 관리종목·우선주·ETF·ETN·스팩·거래정지·리츠, 시가총액 1,000억 미만(검색식 최소 기준)"},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "picks.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if isinstance(o, np.generic) else str(o)), "utf-8")
    print(f"[picks] {today} 대상 {len(R)} · 최종 추천 {len(best)} · 검색식 해당 " +
          ", ".join(f"{k}={len(v)}" for k, v in hits_by.items()))


if __name__ == "__main__":
    main()
