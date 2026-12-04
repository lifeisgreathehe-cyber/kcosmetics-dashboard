"""금융업(은행·보험·증권·카드·캐피탈) 적정가: P/B-ROE·초과이익(잔여이익) 방식.

build_valuation.py 가 업종 설정에 "fin_mode": true 가 있을 때만 부른다(다른 업종 계산은 그대로).

왜 따로 하나요?
- 금융사는 '돈 자체'가 원재료라 매출·영업이익률·순현금이 의미가 없어요. 예금·보험부채·고객 예탁금은 빚이 아니라 영업 재료예요.
- 그래서 가치는 '자기자본(장부가치) × 그 자본으로 버는 정상 ROE'로 봐요.
  잔여이익 모형: 가치 = 자기자본 + Σ (ROE − 자기자본비용) × 그 해 자본 ÷ (1 + 자기자본비용)^t
  ROE가 일정하면 적정 PBR = (ROE − g) ÷ (r − g) 로 줄어들어요(g = 장부가치 성장률).
- 같은 결과를 공용 주주현금흐름 함수(equity_value)로 계산해요: 이익 = ROE × 자본, 현금 전환율 c = 1 − g ÷ ROE
  (이익 중 g 만큼 자본을 키우는 데 남기고 나머지는 배당·자사주로 돌려줄 수 있다는 뜻). 이 c를 쓰면 두 모형이 수학적으로 같아요.
  그래서 하워드 막스 점검·5년 기대수익률 등 공용 모듈이 이 값을 그대로 이어받아요.
- 정상 ROE는 한 해 이익이 아니라 '대손비용·투자손익·증시 거래대금이 평균적인 해'의 ROE예요(사람이 회사별로 정함, 없으면 자동).
  자동: 최근 연간 ROE들과 최근 4개 분기 ROE의 중앙값(2~25% 사이로 제한).
"""
import statistics as st


def roe_hist(co):
    """연간 지배주주 ROE(%) = 순이익 ÷ (기초·기말 평균 자본). eq_hist(연말 자본)가 있을 때만."""
    A, E = co.get("annual") or {}, co.get("eq_hist") or {}
    out = {}
    for y in sorted(A):
        ni, e1, e0 = (A[y] or {}).get("ni"), E.get(y), E.get(str(int(y) - 1))
        base = (e0 + e1) / 2 if e0 and e1 else e1
        if ni is not None and base and base > 0:
            out[y] = round(ni / base * 100, 1)
    return out


def _sc(v, base, bear_gap, bull_gap):
    if isinstance(v, dict):
        return {k: float(v[k]) for k in ("bear", "base", "bull")}
    b = float(v if v is not None else base)
    return {"bear": round(b - bear_gap(b), 1), "base": round(b, 1), "bull": round(b + bull_gap(b), 1)}


def g_cap(g, roe):
    """장부가치는 이익을 남겨야만 자라요: 성장률은 ROE의 70%(최소 30% 환원)를 넘을 수 없고, ROE가 0 이하면 성장도 0."""
    return round(min(g, 0.7 * roe), 2) if roe > 0 else 0.0


def prepare(a, co, rec, equity):
    """정상 ROE로 E1(억원)·현금 전환율 c를 정해 a를 바꾸고, 금융 지표(rec['fin'])를 만든다."""
    rh = roe_hist(co)
    t = rec.get("ttm") or {}
    roe_ttm = round(t["ni"] / equity * 100, 1) if t.get("ni") is not None and equity else None
    pool = list(rh.values()) + ([roe_ttm] if roe_ttm is not None else [])
    auto = round(min(25.0, max(2.0, st.median(pool))), 1) if pool else None
    if a.get("roe") is None and auto is None:
        return a, None
    roe = _sc(a.get("roe"), auto, lambda b: max(1.5, 0.25 * b), lambda b: max(1.0, 0.15 * b))
    g = {k: g_cap(v, roe[k]) for k, v in a["g"].items()}
    a = dict(a, g=g)
    E1 = round(equity * roe["base"] / 100 / 100)  # 백만원 → 억원
    c = round(min(0.95, max(0.1, 1 - g["base"] / roe["base"])) if roe["base"] > 0 else 0.1, 3)
    a = dict(a, E1=E1, c=c, nc_adj=False)
    if not a.get("note"):
        a["note"] = f"정상 ROE {roe['base']}% × 지배주주 자본 {equity / 100:,.0f}억원 = 정상 이익 {E1:,}억원"
    fin = {"roe": roe, "roe_auto": auto, "roe_hist": rh, "roe_ttm": roe_ttm, "equity": equity,
           "src": "사람이 정한 정상 ROE" if a.get("roe") is not None else "자동(연간·최근 4개 분기 ROE 중앙값)"}
    return a, fin


def scenarios(fin, a, gT, shares, mcap_eff, equity_value, xv_by=None):
    """시나리오별로 ROE와 성장률을 함께 바꿔 잔여이익(=ROE 일관 주주현금흐름) 가치를 계산한다."""
    eq, r = fin["equity"], a["r"]
    sc = {}
    for k in ("bear", "base", "bull"):
        roe, g = fin["roe"][k], g_cap(a["g"][k], fin["roe"][k])
        E = eq * roe / 100
        c = min(0.95, max(0.1, 1 - g / roe)) if roe > 0 else 0.1
        cT = min(0.95, max(c, 1 - gT / roe)) if roe > gT else c
        v = max(equity_value(E, g, r, c, gT, cT) + (a.get("plus") or 0) * 100 + (xv_by or {}).get(k, 0), 0)
        sc[k] = {"g": g, "roe": roe, "value": round(v), "per_share": round(v * 1e6 / shares),
                 "upside": round((v / mcap_eff - 1) * 100, 1), "pbr_fair": round(v / eq, 2)}
    rb, pbr_now = fin["roe"]["base"], mcap_eff / eq
    fin.update(r=r, pbr_now=round(pbr_now, 2),
               pbr_justified=round((rb - gT) / (r - gT), 2) if r > gT else None,  # 영구 성장 gT만 가정한 장기 적정 PBR
               roe_implied=round(gT + pbr_now * (r - gT), 1),  # 지금 PBR이 정당화되려면 필요한 장기 ROE
               plus=a.get("plus"), plus_note=a.get("plus_note"))
    return sc
