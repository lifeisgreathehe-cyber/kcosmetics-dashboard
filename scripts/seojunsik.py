"""서준식식 채권형 주식 기대수익률(『채권쟁이 서준식의 다시 쓰는 주식 투자 교과서』) + 1~5년 성장률 근거.

2026-12-07 채진 요청: 책의 가치평가 공식과 5단계 계산법으로 '지금 주가에 녹아 있는 기대수익률'을 판단해 모든 업종 대시보드에 넣기.
2026-12-13 채진 요청: 내재가치 리포트의 '1~5년 이익 성장률' 비관·기준·낙관 수치를 왜 그렇게 정했는지 설명하기.

build_valuation.py가 회사별 계산을 끝낸 뒤 apply()를 부른다. 결과는 valuation.json을 키우지 않도록
<대시보드>/data/seojunsik.json에 따로 쓴다(docs/shared/seojunsik.js가 읽음). 적정가(dcf)는 바꾸지 않는다.

책의 방법(주식 = 10년 만기 채권):
 ① 현재 주가와 주당순자산(BPS)을 확인한다.
 ② 과거 ROE 추이로 앞으로 10년 평균 ROE를 추정한다.
 ③ 10년 뒤 BPS = 현재 BPS × (1 + ROE)^10   (이익을 모두 회사 안에서 같은 ROE로 굴린다고 보는 복리 원리금)
 ④ 기대수익률 = (10년 뒤 BPS ÷ 현재 주가)^(1/10) − 1   (10년 뒤 주가가 순자산과 같아진다고 가정, PBR 1배).
    책은 10년 뒤 BPS에 과거 평균 PBR을 곱해 보정하는 방법도 함께 제시한다.
 ⑤ 기대수익률이 목표(책 예시 15%)보다 높으면 매수, 시장 기대수익률(약 10%) 근처로 내려오면 매도.
    목표 수익률로 되돌린 '매수 가능 주가' = 10년 뒤 BPS ÷ (1.15)^10.
책의 체크리스트: 경기민감주가 아닐 것, 대규모 설비·연구개발 투자가 적을 것, 과거 ROE로 미래 ROE를 예측할 수 있을 것.
이 조건에서 벗어나는 회사(경기순환·적자·ROE 들쭉날쭉)는 계산은 보여 주되 '책의 방법이 잘 맞지 않음'으로 표시한다.

연도별 자기자본은 기업분석 리포트 수집본(DART 재무상태표, docs/report/data/c)에 4년 이상 있으면 그 값을 쓰고, 없으면 최근 자기자본에서 해마다 순이익을 빼고 그해 지급한 배당(전년도 결산 배당 총액,
dividends.json)을 더해 거꾸로 추정한다. 유상증자·자사주·평가손익은 반영되지 않아 '추정'으로 표시한다.
API 키를 쓰지 않으며 아무것도 출력하지 않는다(로그에 값이 남지 않음)."""
import json, os, statistics as st

TARGET = 15.0     # 책 예시 목표 수익률(%)
SELL = 10.0       # 시장 기대수익률 근처(%) — 이 아래로 내려오면 매도 검토
YEARS = 10


def _load(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return d


def _yend_price(series, y):
    if not series:
        return None
    m = dict(zip(series.get("months") or [], series.get("close") or []))
    return m.get(f"{y}-12")


def _trim_mean(xs):
    xs = sorted(xs)
    if len(xs) >= 5:
        xs = xs[1:-1]
    return sum(xs) / len(xs) if xs else None


def equity_actual(root, code):
    """기업분석 리포트 수집본(docs/report/data/c/<코드>.json, DART 재무상태표)의 연말 지배주주 자기자본(백만원)."""
    d = _load(os.path.join(root, "docs", "report", "data", "c", f"{code}.json"), {}) or {}
    out = {}
    for y, a in (d.get("annual") or {}).items():
        e = a.get("equity_parent")
        if e is None and a.get("equity_total") is not None:
            e = a["equity_total"] - (a.get("minority") or 0)
        if e and e > 0:
            out[int(y)] = e
    return out


def equity_history(co, divs):
    """연말 지배주주 자기자본(백만원)을 최근 값에서 거꾸로 추정. {연도: 자기자본}."""
    bs = co.get("bs") or {}
    E = bs.get("equity")
    per = str(bs.get("period") or "")
    if not E or E <= 0 or len(per) < 4:
        return {}
    A = co.get("annual") or {}
    Q = co.get("quarterly") or {}
    dy = ((divs or {}).get("years") or {})
    paid = lambda fy: (dy.get(str(fy)) or {}).get("total") or 0  # FY 결산 배당은 다음 해에 지급
    y0 = int(per[:4])
    out = {}
    if "Q" in per and not per.endswith("Q4"):
        # 올해 분기 순이익을 빼고 올해 지급한 배당(작년 결산)을 더해 작년 말 자기자본
        qn = int(per[-1])
        ni = sum((Q.get(f"{y0}Q{i}") or {}).get("ni") or 0 for i in range(1, qn + 1))
        E = E - ni + paid(y0 - 1)
        y = y0 - 1
    else:
        y = y0
    out[y] = E
    while True:
        a = A.get(str(y))
        if not a or a.get("ni") is None:
            break
        prev = E - a["ni"] + paid(y - 1)
        if prev <= 0 or prev > E * 4 or prev < E / 4:
            break  # 증자·대규모 자사주 같은 자본거래가 섞여 추정이 무너지면 멈춤
        y -= 1
        E = prev
        out[y] = E
        if len(out) > 11:
            break
    return out


def roe_history(co, eq):
    A = co.get("annual") or {}
    r = {}
    for y in sorted(eq):
        a = A.get(str(y))
        if a and a.get("ni") is not None and (y - 1) in eq:
            avg = (eq[y] + eq[y - 1]) / 2
            if avg > 0:
                r[y] = a["ni"] / avg * 100
    return r


def sjs_one(rec, co, divs, series, cfg_c, root=None, code=None):
    price, mcap = rec.get("price"), rec.get("mcap_eff") or rec.get("mcap")
    equity = rec.get("equity")
    if not price or not mcap or not equity or equity <= 0:
        return None
    pbr = mcap / equity
    bps = price / pbr
    if pbr > 30 or pbr < 0.05:
        # 외화 공시(달러 자본)·자본잠식 직전처럼 자기자본 단위나 크기가 시세와 맞지 않으면 책 방법이 의미가 없어요
        return {"bps": round(bps), "pbr": round(pbr, 2), "skip": f"PBR이 {pbr:.1f}배로 계산 범위를 벗어나(자기자본 단위 확인 필요) 계산하지 않았어요"}
    eq = equity_actual(root, code) if root and code else {}
    est = len(eq) < 4
    if est:
        eq = equity_history(co, divs)
    rh = roe_history(co, eq)
    ys = sorted(rh)[-10:]
    if len(ys) < 3:
        return {"bps": round(bps), "pbr": round(pbr, 2), "skip": "연도별 ROE를 3년 이상 구할 수 없어 계산하지 않았어요"}
    last3 = [rh[y] for y in ys[-3:]]
    roe_w = (last3[2] * 3 + last3[1] * 2 + last3[0]) / 6  # 최근 3년 가중평균(3:2:1)
    d = rec.get("dcf") or {}
    roe_n = d.get("roe_norm")  # 정상 이익 ÷ 현재 자기자본(사이클 보정 ROE)
    if roe_n is not None and not (-50 < roe_n <= 60):
        roe_n = None  # 단위 오류 등으로 비정상인 값은 쓰지 않아요
    c = d.get("c")

    def er(roe, pbr_end=1.0):
        if roe is None or roe <= -100:
            return None
        b10 = bps * (1 + roe / 100) ** YEARS
        if b10 <= 0:
            return None
        return {"roe": round(roe, 1), "bps10": round(b10), "mult": round((1 + roe / 100) ** YEARS, 2),
                "er": round(((b10 * pbr_end / price) ** (1 / YEARS) - 1) * 100, 1),
                "buy15": round(b10 * pbr_end / (1 + TARGET / 100) ** YEARS),
                "buy12": round(b10 * pbr_end / 1.12 ** YEARS)}

    # 과거 연말 PBR(추정 자기자본 기준) — 책의 'PBR 보정'
    hp = []
    sh = rec.get("shares")
    for y in ys:
        p = _yend_price(series, y)
        if p and sh and eq.get(y):
            v = p * sh / 1e6 / eq[y]
            if 0.1 < v < 20:
                hp.append((y, round(v, 2)))
    pbr_hist = _trim_mean([v for _, v in hp]) if len(hp) >= 4 else None

    book = er(roe_w)
    norm = er(roe_n) if roe_n is not None and abs((roe_n or 0) - roe_w) >= 1 else None
    # 주가가 15%를 주려면 필요한 10년 평균 ROE (PBR 1배 가정)
    need15 = ((pbr * (1 + TARGET / 100) ** YEARS) ** (1 / YEARS) - 1) * 100
    need10 = ((pbr * (1 + SELL / 100) ** YEARS) ** (1 / YEARS) - 1) * 100
    # 책의 체크리스트
    vals = [rh[y] for y in ys]
    sd = st.pstdev(vals) if len(vals) >= 3 else None
    neg = sum(1 for v in vals if v < 0)
    stable = sd is not None and sd <= 5 and neg == 0
    cyc = bool(cfg_c.get("cyc_pos") or cfg_c.get("ni_path") or (rec.get("cycle") or {}).get("phase") not in (None, "", "중립"))
    capex_ok = c is not None and c >= 0.6
    checks = [
        {"k": "경기민감주가 아님", "ok": (not cyc) and (sd is not None and sd <= 7),
         "why": (f"사이클 위치를 따로 판단하는 회사예요" if cyc else "") + (f"{'· ' if cyc else ''}ROE 표준편차 {sd:.1f}%p" if sd is not None else "")},
        {"k": "설비·연구개발 투자 부담이 작음", "ok": capex_ok,
         "why": f"이익 중 주주에게 남는 현금 비율(현금전환율) {round(c*100)}%" + (" — 60% 이상이면 재투자 부담이 작은 편" if c is not None else "") if c is not None else "현금전환율 가정 없음"},
        {"k": "과거 ROE로 미래 ROE 예측 가능", "ok": stable,
         "why": f"최근 {len(vals)}년 ROE {min(vals):.1f}~{max(vals):.1f}%" + (f", 적자 {neg}해" if neg else "")},
        {"k": "ROE가 목표 수익률 이상", "ok": roe_w >= TARGET,
         "why": f"추정 ROE {roe_w:.1f}% (책: ROE가 높아야 장부가치가 빨리 불어나요)"},
    ]
    fit = sum(1 for x in checks if x["ok"])
    main = book
    use_norm = (not stable) and norm is not None
    if use_norm:
        main = norm  # ROE가 들쭉날쭉하면 최근 3년 평균보다 정상 이익 기준 ROE가 미래를 더 잘 나타냄
    adj = er(roe_n if use_norm else roe_w, min(pbr_hist, 3.0)) if pbr_hist and main else None  # 책의 PBR 보정(10년 뒤 과거 평균 PBR)
    e = main["er"] if main else None
    if main and main["roe"] <= 0:
        e = None  # 책: 적자 회사는 장부가치가 줄어들어 채권형 주식이 아니에요 — 기대수익률을 내지 않아요
    verdict = "계산 안 함(추정 ROE 0% 이하, 책의 채권형 주식이 아님)" if e is None else ("매수 구간(목표 15% 이상)" if e >= TARGET else
                                      "보유 구간(10~15%)" if e >= SELL else "매도 검토 구간(시장 기대수익률 10% 미만)")
    if verdict and fit <= 1:
        verdict += " · 책 조건 미충족, 참고용"
    return {"price": price, "bps": round(bps), "pbr": round(pbr, 2), "roe_hist": {str(y): round(rh[y], 1) for y in ys},
            "roe_w": round(roe_w, 1), "roe_norm": roe_n, "book": book, "norm": norm, "adj": adj,
            "pbr_hist": round(pbr_hist, 2) if pbr_hist else None, "pbr_hist_y": hp,
            "need15": round(need15, 1), "need10": round(need10, 1), "checks": checks, "fit": fit,
            "main": "norm" if use_norm else "book", "er": e, "verdict": verdict,
            "eq_est": est, "target": TARGET, "sell": SELL}


def _cagr(a, b, n):
    if a and b and a > 0 and b > 0 and n > 0:
        return ((b / a) ** (1 / n) - 1) * 100
    return None


def g_why(rec, co, cfg, code):
    """1~5년 이익 성장률(비관·기준·낙관)이 어디서 왔고, 과거 실적·재투자 여력과 비교해 어떤 수준인지."""
    d = rec.get("dcf") or {}
    sc = d.get("scenarios") or {}
    if not sc or "base" not in sc or sc["base"].get("g") is None:
        return None
    g = {k: sc[k]["g"] for k in ("bear", "base", "bull") if k in sc}
    cc = (cfg.get("companies") or {}).get(code) or {}
    dft = (cfg.get("default") or {}).get("g") or {}
    src = "company" if cc.get("g") else ("auto" if rec.get("auto") else "default")
    A = co.get("annual") or {}
    ys = [y for y in sorted(A) if (A[y].get("rev") or 0) > 0]
    rv = {y: A[y]["rev"] for y in ys}
    f = {}
    if len(ys) >= 6:
        f["rev5"] = _cagr(rv[ys[-6]], rv[ys[-1]], 5)
    if len(ys) >= 10:
        f["rev10"] = _cagr(rv[ys[-10]], rv[ys[-1]], 9)
    # 5년 구간별 매출 연평균 중 가장 나빴던·좋았던 구간
    win = [(ys[i], ys[i + 5], _cagr(rv[ys[i]], rv[ys[i + 5]], 5)) for i in range(len(ys) - 5)]
    win = [w for w in win if w[2] is not None]
    if win:
        lo, hi = min(win, key=lambda w: w[2]), max(win, key=lambda w: w[2])
        f["worst5"] = {"from": lo[0], "to": lo[1], "g": round(lo[2], 1)}
        f["best5"] = {"from": hi[0], "to": hi[1], "g": round(hi[2], 1)}
    # 이익(3년 평균 순이익) 증가율: 앞 3년 평균 → 최근 3년 평균
    ni = [A[y].get("ni") for y in ys]
    if len(ni) >= 8 and all(x is not None for x in ni[-8:]):
        a0, a1 = sum(ni[-8:-5]) / 3, sum(ni[-3:]) / 3
        f["ni5"] = _cagr(a0, a1, 5)
    roe_n, c = d.get("roe_norm"), d.get("c")
    if roe_n is not None and c is not None and roe_n > 0:
        f["sgr"] = roe_n * (1 - c)  # 재투자로 낼 수 있는 성장률 = 정상 ROE × 재투자 비율(1 − 현금전환율)
    f["implied"] = d.get("implied_g")
    f = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in f.items() if v is not None}
    pf = lambda v: f"{v:+.1f}%" if isinstance(v, (int, float)) else "–"
    hist = f.get("rev10", f.get("rev5"))
    hist_l = "10년" if "rev10" in f else "5년"
    # 시나리오별 설명
    why = {}
    gb, gm, gu = g.get("bear"), g.get("base"), g.get("bull")
    w = []
    if gb is not None:
        if gb <= 0:
            w.append(f"정상 이익이 5년 동안 {'늘지 않는' if gb == 0 else f'해마다 {abs(gb)}%씩 줄어드는'} 경우예요")
        else:
            w.append(f"정상 이익이 해마다 {gb}%만 느는 경우예요")
        if "worst5" in f:
            wv = f["worst5"]
            w.append(f"과거 가장 나빴던 5년({wv['from']}→{wv['to']}) 매출 연평균이 {pf(wv['g'])}였어요"
                     + (" — 비관 가정이 그보다 덜 나빠서, 그때만큼 다시 나빠지면 비관 적정가보다 더 내려갈 수 있어요" if wv["g"] < gb - 1 else
                        " — 비관 가정은 과거 최악 구간보다도 낮게 잡은 보수적인 바닥이에요" if wv["g"] > gb + 1 else
                        " — 비관 가정은 실제로 겪은 최악 구간과 비슷한 수준이에요"))
        why["bear"] = ". ".join(w) + "."
    w = []
    if gm is not None:
        if hist is not None:
            rel = "비슷해요" if abs(hist - gm) <= 2 else ("보다 낮게 잡았어요" if gm < hist else "보다 높게 잡았어요")
            w.append(f"지난 {hist_l} 매출 연평균 {pf(hist)}" + (f"와 {rel}" if rel == "비슷해요" else f"{rel}"))
        if "sgr" in f:
            w.append(f"정상 ROE {roe_n:.1f}% × 재투자 비율 {round((1 - c) * 100)}%로 낼 수 있는 성장률은 약 {f['sgr']:.1f}%예요"
                     + (" — 기준 가정은 이 범위 안이에요" if gm <= f["sgr"] + 1.5 else " — 기준 가정이 이보다 높아 재투자 이상으로 이익률이 오르거나 외부 성장이 필요해요"))
        if f.get("implied") is not None:
            w.append(f"현재 주가에 반영된 성장률(역DCF)은 {f['implied']:.1f}%예요")
        why["base"] = ". ".join(w) + "." if w else ""
    w = []
    if gu is not None:
        if "best5" in f:
            bv = f["best5"]
            w.append(f"과거 가장 좋았던 5년({bv['from']}→{bv['to']}) 매출 연평균 {pf(bv['g'])}" +
                     (" — 낙관 가정은 그보다 낮아 실제로 있었던 일의 범위 안이에요" if gu <= bv["g"] else " — 낙관 가정은 그보다도 높아 새 성장 동력이 실제로 커져야 가능해요"))
        if gm is not None:
            w.append(f"기준보다 {round(gu - gm, 1)}%p 높게 둬 새 제품·고객이 예상보다 잘 될 때를 담았어요")
        why["bull"] = ". ".join(w) + "."
    srctxt = {"company": "이 회사에 맞춰 따로 정한 값이에요",
              "default": f"업종 공통 기본값(비관 {dft.get('bear')}%·기준 {dft.get('base')}%·낙관 {dft.get('bull')}%)을 그대로 쓰고 있어요. 회사별 근거로 다시 정할 후보예요",
              "auto": "실적 이력으로 자동 계산한 회사라 업종 공통 기본값을 썼어요"}[src]
    meaning = ("이 성장률은 지금 이익이 아니라 '정상 이익'(" + (f"{round(d['E1']/100):,}억원" if d.get("E1") else "") +
               ")이 1~5년차에 해마다 늘어나는 속도예요. 6~10년차에는 영구성장률로 서서히 내려가요"
               + (". 호황·불황 구간의 초과(부족) 이익은 '시나리오별 이익 경로'로 따로 더해요" if (d.get("cycle") or {}).get("ni_paths") else "") + ".")
    return {"g": g, "src": src, "src_text": srctxt, "note": cc.get("g_note"), "facts": f, "why": why, "meaning": meaning}


def apply(cos, out, cfg, root, dd):
    by = {c["code"]: c for c in cos.get("companies", [])}
    divs = (_load(os.path.join(root, *dd, "dividends.json"), {}) or {}).get("companies", {})
    sh = (_load(os.path.join(root, *dd, "stock_hist.json"), {}) or {}).get("series", {})
    res = {}
    for code, rec in out["companies"].items():
        co = by.get(code) or {}
        item = {}
        try:
            s = sjs_one(rec, co, divs.get(code), sh.get(code), (cfg.get("companies") or {}).get(code) or {}, root, code)
            if s:
                item["sjs"] = s
        except Exception:  # noqa: BLE001  한 회사 오류가 전체를 막지 않게
            pass
        try:
            gw = g_why(rec, co, cfg, code)
            if gw:
                item["g_why"] = gw
        except Exception:  # noqa: BLE001
            pass
        if item:
            res[code] = item
    with open(os.path.join(root, *dd, "seojunsik.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": out.get("updated"), "method": "서준식 채권형 주식 5단계(목표 15%, 10년)", "companies": res},
                  f, ensure_ascii=False, separators=(",", ":"))


INDS = ["cosmetics", "semi", "chem", "battery", "food", "apparel", "logistics", "auto", "steel", "travel", "bio", "construction",
        "ship", "energy", "internet", "finance", "retail", "electronics", "machine", "telecom", "defense", "holdco", "software", "paper"]


def run(industry):
    """valuation.json을 다시 계산하지 않고 seojunsik.json만 만든다: python scripts/seojunsik.py [--industry semi | --all]"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dd = ("docs", "data") if industry == "cosmetics" else ("docs", industry, "data")
    cd = ("config",) if industry == "cosmetics" else ("config", industry)
    out = _load(os.path.join(root, *dd, "valuation.json"))
    cos = _load(os.path.join(root, *dd, "companies.json"))
    if not out or not cos:
        return 0
    apply(cos, out, _load(os.path.join(root, *cd, "valuation.json"), {}) or {}, root, dd)
    return len(out.get("companies", {}))


if __name__ == "__main__":
    import sys
    if "--all" in sys.argv:
        for ind in INDS:
            print(ind, run(ind))
    else:
        print(run(sys.argv[sys.argv.index("--industry") + 1] if "--industry" in sys.argv else "cosmetics"))
