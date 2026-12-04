"""리뷰 문장에 나온 원인(해상운임·환율·유가·원재료 등)에 실제 숫자와 영업이익 영향 추정을 붙인다 (모든 대시보드 공용).

python scripts/reviews/evidence.py --industry all      # 저장된 지표·실적으로만 (네트워크 불필요)

채진 요청(2026-12-03): '해상운임 급등'이라고 쓰면 뒤 ( )에 운임이 얼마에서 얼마로 올랐는지, '환율 하락'이면 얼마나
움직였는지 넣고, 그 변화가 실제로 이익을 얼마나 움직였을지 추정 계산까지 보여 줄 것. 모든 회사, 앞으로 자동으로 쓰는 리뷰도.

하는 일 (reviews.json 의 평가·실적 동향·최신 판단을 고친다, 몇 번을 돌려도 결과가 같다)
 1. 문장에서 원인 단어를 찾아(아래 FACTORS) 바로 뒤에 <span class="ev">(지표 분기 평균 전년 → 이번, 변화율 · 직전 분기 대비)</span>를 넣는다.
    숫자는 대시보드가 이미 모으는 월별 지표(docs/shared/cost_drivers.json 의 경로, 한국은행·관세청·FRED·Yahoo)에서 분기 평균으로 계산.
    '원재료·원가 부담'처럼 품목이 없는 말은 그 회사 이익률을 가장 잘 설명한 원가 지표(cost_check.json)로 바꿔 보여 준다.
    문장의 방향(상승·하락)과 실제 숫자가 반대면 그렇다고 적는다.
 2. 평가 끝에 '수치로 본 영향(추정)'을 붙인다:
    영향(억원) = 기울기 × 지표 전년비 변화(%) × 이번 분기 매출
    기울기 = 이 회사 최근 10년 분기 영업이익률의 전년 대비 변화(%p)를 지표의 전년 대비 변화율(%)로 회귀한 값(시차 0~2분기 중 가장 잘 맞는 것).
    회사 자료로 관계가 약하면(|상관|<0.3) 같은 그룹 → 같은 업종 회사들을 묶은 회귀로 대신하고, 그것도 약하면 '추정 안 함'이라고 쓴다.
    원인이 2개 이상이면 함께 넣은 다중 회귀 합계도 보여 주고, 실제 영업이익 변화와 비교한다.
 3. 붙인 문장은 표시(class="ev")로 감싸 다음 실행 때 지우고 다시 계산한다. refresh.py 가 원고를 되돌릴 때 쓰는 _auto 도 같이 맞춘다.
"""
import glob, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DOCS = os.path.join(ROOT, "docs")
NQ = 40

# ---------------------------------------------------------------- 원인 단어 → 지표
DIR_UP = r"(?:\s*(?:가격|값|단가|비용))?(?:\s*(?:급등|상승|인상|강세|부담|오름|급증|증가|하락|급락|약세|안정|정상화|둔화|효과|변동|반락|하향))?"
FACTORS = [  # (id, 정규식, 지표 키, 짧은 이름) — 위에 있을수록 먼저(더 구체적인 말)
    ("air", r"항공\s*(?:화물\s*)?운임" + DIR_UP, "air", "항공화물 운임지수(생산자물가)"),
    ("ocean", r"(?:(?:해상|컨테이너|해운|물류)\s*)?운임" + DIR_UP + r"|SCFI|물류비" + DIR_UP + r"|운반비" + DIR_UP, "ocean", "외항화물 운임지수(생산자물가, 2020=100)"),
    ("jpy", r"엔화(?:\s*(?:약세|강세|하락|상승))?|엔저", "jpy", "원/100엔"),
    ("cny", r"위안화(?:\s*(?:약세|강세|하락|상승))?", "cny", "원/위안"),
    ("fx", r"(?:원[/·]달러\s*)?환율" + DIR_UP + r"|원화\s*(?:강세|약세)|달러\s*(?:강세|약세)|고환율|환차(?:익|손)", "fx", "원/달러(월말)"),
    ("brent", r"(?:국제\s*)?유가(?!증권)" + DIR_UP, "brent", "브렌트유(달러/배럴)"),
    ("semix", r"(?:메모리|D램|DRAM|낸드|NAND)\s*(?:가격|판가)" + DIR_UP, "semix", "반도체 수출물가지수"),
    ("soyoil", r"대두유" + DIR_UP, "soyoil", None), ("palmoil", r"팜유" + DIR_UP, "palmoil", None),
    ("sugar", r"(?:원당|설탕)" + DIR_UP, "sugar", None), ("wheat", r"(?:소맥|밀가루|국제\s*밀)" + DIR_UP, "wheat", None),
    ("corn", r"옥수수" + DIR_UP, "corn", None), ("coffee", r"(?:원두|커피\s*원두)" + DIR_UP, "coffee", None),
    ("scrap", r"고철" + DIR_UP, "scrap", None), ("ore", r"철광석" + DIR_UP, "ore", None),
    ("coal", r"(?:원료탄|유연탄|석탄)" + DIR_UP, "coal", None), ("hrc", r"열연(?:강판)?" + DIR_UP, "hrc", None),
    ("plate", r"후판" + DIR_UP, "plate", None), ("rebar", r"철근(?:\s*가격)" + DIR_UP, "rebar", None),
    ("al", r"알루미늄" + DIR_UP, "al_metal", None), ("cu", r"(?:구리|전기동|동\s*가격)" + DIR_UP, "cu_metal", None),
    ("ni", r"니켈" + DIR_UP, "ni", None), ("li", r"(?:탄산)?리튬" + DIR_UP, "li2co3", None),
    ("zn", r"아연" + DIR_UP, "zn_metal", None), ("nr", r"천연고무" + DIR_UP, "nr", None), ("sr", r"합성고무" + DIR_UP, "sr", None),
    ("cement", r"시멘트\s*(?:가격|단가)" + DIR_UP, "cement", None), ("c3", r"프로판" + DIR_UP, "c3_mb", None),
    ("raw", r"원재료" + DIR_UP + r"|원자재" + DIR_UP + r"|원가\s*(?:부담|상승|하락|급등)|원료\s*(?:가격|값|비용)" + DIR_UP, "@cost", None),
]
EXTRA = {  # cost_drivers.json 에 없는 지표
    "jpy": {"path": "travel/data/market.json", "series": "원/100엔", "label": "원/100엔 환율(월말)", "sign": 0},
    "cny": {"path": "travel/data/market.json", "series": "원/위안", "label": "원/위안 환율(월말)", "sign": 0},
}
UNIT = {"fx": "원", "jpy": "원", "cny": "원", "brent": "달러"}
FX_LIKE = {"fx", "jpy", "cny"}
# 환율·운임은 그 분기 비용·매출에 바로(늦어도 1분기) 반영 → 시차 0~1분기만. 원재료는 재고를 거쳐 0~2분기.
maxlag = lambda k: 1 if k in FX_LIKE | {"ocean", "air", "road"} else 2


def J(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def qof(ym):
    y, m = ym.split("-")[:2]
    return f"{y}Q{(int(m) - 1) // 3 + 1}"


def shift(q, k):
    y, n = int(q[:4]), int(q[5:]) - k
    while n < 1:
        n += 4; y -= 1
    while n > 4:
        n -= 4; y += 1
    return f"{y}Q{n}"


def quarterly(months, vals):
    acc = {}
    for ym, v in zip(months, vals):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        acc.setdefault(qof(ym), []).append(v)
    return {q: sum(a) / len(a) for q, a in acc.items() if len(a) >= 2}


class Drivers:
    def __init__(self):
        cfg = J(os.path.join(DOCS, "shared", "cost_drivers.json"), {}) or {}
        self.d = dict(cfg.get("drivers") or {}, **EXTRA)
        self.files, self.cache = {}, {}
        cc = J(os.path.join(DOCS, "shared", "cost_check.json"), {}) or {}
        self.cc = cc.get("industries") or {}
        self.cfg_ind = cfg.get("industries") or {}

    def q(self, k):
        if k in self.cache:
            return self.cache[k]
        d = self.d.get(k)
        out = None
        if d and d.get("ratio"):
            a, b = self.q(d["ratio"][0]), self.q(d["ratio"][1])
            out = {q: a[q] / b[q] * 100 for q in a if b and b.get(q)} if a and b else None
        elif d:
            p = d["path"]
            if p not in self.files:
                self.files[p] = J(os.path.join(DOCS, p))
            f = self.files[p]
            if f and d["series"] in (f.get("series") or {}):
                out = quarterly(f["months"], f["series"][d["series"]])
        self.cache[k] = out
        return out

    def label(self, k, short=None):
        return short or (self.d.get(k) or {}).get("label") or k

    def cost_key(self, ind, code, group):
        """'원재료' 같은 일반 표현 → 그 회사 이익률을 가장 잘 설명한 원가 지표."""
        c = (self.cc.get(ind) or {}).get(code) or {}
        rows = [r for r in c.get("rows") or [] if r.get("margin") == "op" and r.get("r_yoy") is not None
                and r["key"] not in ("fx", "ocean", "air", "road") and not r["key"].startswith("sp:")
                and (self.d.get(r["key"]) or {}).get("sign", 0) <= 0]
        if rows:
            return max(rows, key=lambda r: abs(r["r_yoy"]))["key"]
        ic = self.cfg_ind.get(ind) or {}
        keys = (ic.get("codes") or {}).get(code) or (ic.get("groups") or {}).get(group) or []
        keys = [k for k in keys if k not in ("fx", "ocean", "air", "road") and (self.d.get(k) or {}).get("sign", 0) <= 0]
        return keys[0] if keys else None


# ---------------------------------------------------------------- 회귀
def winsor(d):
    if len(d) < 6:
        return d
    v = sorted(d.values()); md = v[len(v) // 2]
    mad = sorted(abs(x - md) for x in v)[len(v) // 2] or 1
    lo, hi = md - 4 * mad * 1.4826, md + 4 * mad * 1.4826
    return {q: min(max(x, lo), hi) for q, x in d.items()}


def op_margin(co):
    Q = co.get("quarterly") or {}
    m = {q: r["op"] / r["rev"] * 100 for q, r in Q.items() if r and r.get("rev") and r.get("op") is not None and r["rev"] > 0}
    return winsor(m)


def yoy_pct(ind, q):
    a, b = ind.get(q), ind.get(shift(q, 4))
    return (a / b - 1) * 100 if a is not None and b else None


def pairs(margin, ind, L, upto=None):
    c, d, qs = [], [], []
    for q in sorted(margin)[-NQ:]:
        if upto and q > upto:
            continue
        x = yoy_pct(ind, shift(q, L))
        q0 = shift(q, 4)
        if x is not None and q0 in margin:
            c.append(x); d.append(margin[q] - margin[q0]); qs.append(q)
    return c, d, qs


def ols(c, d):
    n = len(c)
    if n < 8:
        return None
    mc, md = sum(c) / n, sum(d) / n
    sc = sum((x - mc) ** 2 for x in c); sd = sum((y - md) ** 2 for y in d)
    if not sc or not sd:
        return None
    cov = sum((x - mc) * (y - md) for x, y in zip(c, d))
    return {"slope": cov / sc, "r": cov / math.sqrt(sc * sd), "n": n}


def fit(margins, ind, upto, maxlag=2):
    """margins: [{q:%}] 여러 회사면 묶어서. 시차 0~maxlag 분기 중 |상관| 최대."""
    best = None
    for L in range(maxlag + 1):
        C, D = [], []
        for m in margins:
            c, d, _ = pairs(m, ind, L, upto)
            C += c; D += d
        f = ols(C, D)
        if f and (best is None or abs(f["r"]) > abs(best["r"])):
            best = dict(f, L=L)
    return best


def multi(margin, inds, Ls, upto):
    """여러 지표를 함께 넣은 회귀(절편 포함) → 계수 목록."""
    try:
        import numpy as np
    except Exception:
        return None
    rows, ys = [], []
    for q in sorted(margin)[-NQ:]:
        if q > upto or shift(q, 4) not in margin:
            continue
        xs = [yoy_pct(i, shift(q, L)) for i, L in zip(inds, Ls)]
        if any(x is None for x in xs):
            continue
        rows.append([1.0] + xs); ys.append(margin[q] - margin[shift(q, 4)])
    if len(rows) < max(12, 4 * len(inds)):
        return None
    X, y = np.array(rows), np.array(ys)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ b
    ss = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(((y - pred) ** 2).sum()) / ss if ss else None
    return {"b": [float(x) for x in b[1:]], "n": len(rows), "r2": r2}


# ---------------------------------------------------------------- 표기
def num(v, k):
    a = abs(v)
    s = f"{v:,.0f}" if a >= 1000 else f"{v:,.1f}" if a >= 10 else f"{v:,.2f}"
    return s + UNIT.get(k, "")


def eok(v, sign=True):  # 백만원 → 억원/조원
    v = v / 100
    sg = "+" if sign else ""
    if abs(v) >= 10000:
        return f"{v / 10000:{sg},.1f}조원"
    return f"{v:{sg},.0f}억원" if abs(v) >= 10 else f"{v:{sg},.1f}억원"


def expected_dir(phrase, fid):
    p = phrase.replace(" ", "")
    if fid in FX_LIKE:
        if re.search(r"원화강세|달러약세|엔화약세|엔저|위안화약세", p):
            return -1
        if re.search(r"원화약세|달러강세|고환율|엔화강세|위안화강세", p):
            return 1
    if re.search(r"급등|상승|인상|강세|오름|급증|증가|부담", p):
        return 1
    if re.search(r"급락|하락|약세|안정|정상화|둔화|반락|하향", p):
        return -1
    return 0


EV_SPAN = re.compile(r"\s?<span class=\"ev\">[^<]*</span>")
EV_BLOCK = re.compile(r"<br><span class=\"ev ev-impact\">.*?</span><!--/ev-->", re.S)


def strip(t):
    if not isinstance(t, str):
        return t
    return EV_SPAN.sub("", EV_BLOCK.sub("", t))


# ---------------------------------------------------------------- 회사 하나
class Ctx:
    def __init__(self, ind, drv):
        self.ind, self.drv = ind, drv
        dd = os.path.join(DOCS, "data") if ind == "cosmetics" else os.path.join(DOCS, ind, "data")
        cj = J(os.path.join(dd, "companies.json"), {}) or {}
        self.cos = {c["code"]: c for c in (cj.get("companies") or [])}
        self.m = {code: op_margin(c) for code, c in self.cos.items()}

    def peer_fit(self, code, ind_q, upto, maxlag=2):
        g = (self.cos.get(code) or {}).get("group")
        same = [self.m[c] for c, co in self.cos.items() if co.get("group") == g and len(self.m[c]) >= 12]
        if len(same) >= 3:
            f = fit(same, ind_q, upto, maxlag)
            if f and abs(f["r"]) >= 0.3 and f["n"] >= 30:
                return dict(f, src=f"같은 그룹({g}) {len(same)}개사 묶음")
        allm = [m for m in self.m.values() if len(m) >= 12]
        if len(allm) >= 5:
            f = fit(allm, ind_q, upto, maxlag)
            if f and abs(f["r"]) >= 0.3 and f["n"] >= 60:
                return dict(f, src=f"같은 대시보드 {len(allm)}개사 묶음")
        return None


def find_mentions(text, ind, code, group, drv, taken_f):
    """문장에서 원인 단어 위치 → [(start, end, fid, key, short, phrase)]"""
    if not isinstance(text, str) or not text:
        return []
    plain_end = text.find("<br><span class=\"sub\">이전")  # '이전 분석' 앞까지만 (이전 글은 그 시점 숫자라)
    lim = plain_end if plain_end > 0 else len(text)
    spans, out = [], []
    for fid, pat, key, short in FACTORS:
        if fid in taken_f:
            continue
        for m in re.finditer(pat, text[:lim]):
            s, e = m.span()
            if any(not (e <= a or s >= b) for a, b in spans):
                continue
            if text[:s].count("<") > text[:s].count(">"):  # 태그 안
                continue
            tag = re.match(r"\((?:사이클·외부|회사 고유)\)", text[e:])
            if tag:  # 자동 원고의 '환율(사이클·외부)' 꼬리표 뒤에 붙인다
                e += tag.end()
            elif text[e:e + 1] in ("(", "（") or text[e:e + 2] == " (":
                continue  # 이미 괄호 설명이 붙어 있음
            k = drv.cost_key(ind, code, group) if key == "@cost" else key
            if k == "ocean" and "항공" in (group or ""):
                k, short = "air", "항공화물 운임지수(생산자물가)"
            if not k or not drv.q(k):
                break
            spans.append((s, e)); out.append((s, e, fid, k, short, m.group(0)))
            taken_f.add(fid)
            break
    return sorted(out)


def factor_note(q, iq, k, short, phrase, fid, drv):
    """'(외항화물 운임지수 분기 평균 2025Q3 88.4 → 2026Q3 132.7, +50% · 직전 분기 대비 +12%)'"""
    qq = q if q in iq else max(x for x in iq if x <= q) if any(x <= q for x in iq) else None
    if not qq or shift(qq, 4) not in iq:
        return None, None
    a, b = iq[shift(qq, 4)], iq[qq]
    y = (b / a - 1) * 100 if a else None
    pq = iq.get(shift(qq, 1))
    qo = (b / pq - 1) * 100 if pq else None
    name = drv.label(k, short)
    s = f"{name} 분기 평균 {shift(qq, 4)} {num(a, k)} → {qq} {num(b, k)}, {y:+.1f}%"
    if qo is not None:
        s += f" · 직전 분기 {num(pq, k)} 대비 {qo:+.1f}%"
    if qq != q:
        s += f" · {q} 자료가 아직 없어 {qq} 기준"
    ed = expected_dir(phrase, fid)
    if ed and y is not None and qo is not None and ed * y < 0 and ed * qo < 0:
        s += " · 표현과 달리 실제로는 " + ("올랐어요" if y > 0 else "내렸어요")
    elif ed and y is not None and qo is not None and ed * y < 0 <= ed * qo:
        s += " · 전년 대비로는 반대 방향, 직전 분기 대비로만 맞는 표현"
    if k == "ocean":
        ec = None
        tr = J(os.path.join(DOCS, "logistics", "data", "trends.json"), {}) or {}
        for sr in tr.get("series") or []:
            if sr.get("id") == "ec":
                ec = quarterly(sr["months"], sr["raw"])
        if ec and qq in ec and shift(qq, 4) in ec:
            e0, e1 = ec[shift(qq, 4)], ec[qq]
            s += f"; 상하이 컨테이너운임 선물(SCFIS 유럽항로) {e0:,.0f} → {e1:,.0f}p, {(e1 / e0 - 1) * 100:+.0f}%"
    return s, qq


def impact_block(ctx, code, q, facts):
    """facts: [(fid, k, name, phrase)] → 평가 끝에 붙일 영향 추정 문단"""
    co = ctx.cos.get(code) or {}
    Q = co.get("quarterly") or {}
    cur, prv = Q.get(q) or {}, Q.get(shift(q, 4)) or {}
    rev = cur.get("rev")
    if not rev or rev <= 0 or cur.get("op") is None:
        return None
    m = ctx.m.get(code) or {}
    lines, used = [], []
    for fid, k, name, phrase in facts:
        iq = ctx.drv.q(k)
        ml = maxlag(k)
        f = fit([m], iq, q, ml) if len(m) >= 12 else None
        src = "이 회사"
        if not f or abs(f["r"]) < 0.3 or f["n"] < 12:
            pf = ctx.peer_fit(code, iq, q, ml)
            if pf:
                f, src = pf, pf["src"]
            else:
                if f and f["n"] < 12:
                    lines.append(f"{phrase.strip()}: 겹치는 자료가 {f['n']}개 분기뿐이라 금액으로 추정하지 않았어요.")
                elif f:
                    # 관계가 약해도 숫자는 보여 주되 참고용으로 (같은 분기 기준 기울기)
                    f0 = fit([m], iq, q, 0)
                    x0 = yoy_pct(iq, q)
                    if f0 and x0 is not None:
                        i0 = f0["slope"] * x0 / 100 * rev
                        lines.append(f"{phrase.strip()}: 이번 분기 지표 전년 대비 {x0:+.1f}%에 같은 분기 기준 회귀(영업이익률 {f0['slope']:+.3f}%p/1%)를 적용하면 "
                                     f"영업이익을 약 {eok(abs(i0), False)} {'늘렸을' if i0 > 0 else '줄였을'} 것으로 나오지만, 상관 {f0['r']:+.2f}(기준 ±0.3 미만, 같은 그룹·업종 묶음도 약함)이라 참고용이에요.")
                    else:
                        lines.append(f"{phrase.strip()}: 과거 이익률과의 관계가 뚜렷하지 않아(상관 {f['r']:+.2f}) 금액으로 추정하지 않았어요.")
                else:
                    lines.append(f"{phrase.strip()}: 분기 실적 자료가 부족해 금액으로 추정하지 않았어요.")
                continue
        x = yoy_pct(iq, shift(q, f["L"]))
        if x is None:
            continue
        dm = f["slope"] * x
        imp = dm / 100 * rev
        what = phrase.strip() + (f"[{ctx.drv.label(k)} 기준]" if fid == "raw" else "")
        when = f"{f['L']}분기 전({shift(q, f['L'])}) " if f["L"] else ""
        eff = "늘렸을" if imp > 0 else "줄였을"
        ln = (f"{what}: {when}지표 전년 대비 {x:+.1f}% → 이 관계로 보면 영업이익을 약 {eok(abs(imp), False)} {eff} 것으로 추정"
              f" <span class=\"sub\">[{src} 최근 {f['n']}개 분기 회귀: 지표 1% 오를 때 영업이익률 {f['slope']:+.3f}%p, 상관 {f['r']:+.2f}"
              + (f", {f['L']}분기 늦게 반영" if f["L"] else "") + "]</span>")
        ed = expected_dir(phrase, fid)
        if ed and x * ed < 0:
            ln += (f". ※ '{phrase.strip()}'라는 표현과 달리 이익에 반영되는 시점의 지표는 전년보다 {'올랐어요' if x > 0 else '내렸어요'}"
                   + (", 과거 자료로는 이 지표가 오를 때 이익률이 내려가는 회사예요" if f["slope"] < 0 and x > 0 else
                      ", 과거 자료로는 이 지표가 오를 때 이익률도 오르는 회사예요" if f["slope"] > 0 and x < 0 else ""))
        act0 = (cur["op"] - prv["op"]) if prv.get("op") is not None else None
        if act0 is not None and abs(imp) > max(1.5 * abs(act0), 0.05 * rev):
            ln += " (과거 평균 관계를 그대로 적용한 값이라 실제 변화보다 커요, 판가 전가·헤지로 상쇄됐을 가능성)"
        lines.append(ln)
        used.append((k, f["L"], imp, iq))
    if not lines:
        return None
    act = (cur["op"] - prv["op"]) if prv.get("op") is not None else None
    head = (f"{q} 영업이익은 {eok(cur['op'], False)}으로 1년 전({eok(prv['op'], False)})보다 {eok(act)} 변했어요. "
            if act is not None else f"{q} 영업이익 {eok(cur['op'], False)} 기준이에요. ")
    tail = ""
    if len(used) >= 2 and len(m) >= 12:
        mr = multi(m, [u[3] for u in used], [u[1] for u in used], q)
        if mr and mr["r2"] is not None and mr["r2"] >= 0.15:
            tot = sum(b * yoy_pct(u[3], shift(q, u[1])) for b, u in zip(mr["b"], used)) / 100 * rev
            tail = (f" 두 요인 이상을 함께 넣은 회귀(최근 {mr['n']}개 분기, 설명력 R² {mr['r2']:.2f})로는 합계 약 {eok(tot)}"
                    + (f"으로, 실제 변화 {eok(act)} 중 이만큼이 지표로 설명돼요." if act is not None else "예요."))
    elif len(used) == 1 and act is not None and abs(act) > 0:
        u = used[0][2]
        tail = (f" 실제 변화 {eok(act)} 가운데 이 지표 몫은 약 {eok(u)}이고, 나머지 {eok(act - u)}은 물량·제품 구성·일회성 비용 등 다른 요인이에요."
                if u * act > 0 and abs(u) <= abs(act) else
                f" 실제 변화는 {eok(act)}이라, 이 지표 몫({eok(u)}) 말고도 물량·제품 구성·판가·일회성 요인이 크게 작용했어요.")
    body = " ".join(f"{'①②③④⑤⑥'[i] if i < 6 else '·'} {l}." if not l.endswith("요.") else f"{'①②③④⑤⑥'[i] if i < 6 else '·'} {l}" for i, l in enumerate(lines))
    return (f"<br><span class=\"ev ev-impact\"><b>수치로 본 영향(추정)</b> {head}{body}{tail}"
            f" <span class=\"sub\">계산: 영향 = 기울기 × 지표 전년비 변화 × 이번 분기 매출({eok(rev, False)}). "
            f"지표끼리 같이 움직이면 하나씩 더한 값은 겹쳐 커질 수 있어요.</span></span><!--/ev-->")


def annotate(text, q, ctx, code, taken, facts):
    t = strip(text)
    if not isinstance(t, str) or not t:
        return t
    co = ctx.cos.get(code) or {}
    ms = find_mentions(t, ctx.ind, code, co.get("group"), ctx.drv, taken)
    for s, e, fid, k, short, phrase in reversed(ms):
        note, qq = factor_note(q, ctx.drv.q(k), k, short, phrase, fid, ctx.drv)
        if not note:
            continue
        t = t[:e] + f" <span class=\"ev\">({note})</span>" + t[e:]
        facts.insert(0, (fid, k, ctx.drv.label(k, short), phrase))
    return t


def apply_company(ctx, code, r):
    q = r.get("basis") or ""
    Q = (ctx.cos.get(code) or {}).get("quarterly") or {}
    if not re.fullmatch(r"20\d\dQ[1-4]", q):
        q = max(Q) if Q else None
    if not q:
        return 0
    before = {f: r.get(f) for f in ("eval", "trend", "take")}
    taken, facts = set(), []
    ev = annotate(r.get("eval"), q, ctx, code, taken, facts)
    tr = r.get("trend")
    if isinstance(tr, list):
        tr = [annotate(x, q, ctx, code, taken, facts) for x in tr]
    tk = annotate(r.get("take"), q, ctx, code, taken, facts)
    seen, uniq = set(), []
    for f in facts:
        if f[1] not in seen:
            seen.add(f[1]); uniq.append(f)
    if isinstance(ev, str) and ev and uniq:
        blk = impact_block(ctx, code, q, uniq)
        if blk:
            pos = ev.find("<br><span class=\"sub\">이전")
            ev = ev[:pos] + blk + ev[pos:] if pos > 0 else ev + blk
    new = {"eval": ev, "trend": tr, "take": tk}
    a = r.get("_auto")
    for f, v in new.items():
        if f not in r:
            continue
        if isinstance(a, dict) and f in a and a.get(f) == before[f]:
            a[f] = v  # refresh.py 가 '이전 자동 원고'로 알아보게
        r[f] = v
    return int(bool(uniq))


def run(ind, drv=None):
    drv = drv or Drivers()
    dd = os.path.join(DOCS, "data") if ind == "cosmetics" else os.path.join(DOCS, ind, "data")
    rp = os.path.join(dd, "reviews.json")
    rv = J(rp)
    if not rv or not isinstance(rv.get("companies"), dict):
        return
    ctx = Ctx(ind, drv)
    n = sum(apply_company(ctx, code, r) for code, r in rv["companies"].items())
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(rv, f, ensure_ascii=False, indent=1)
    print(f"[{ind}] 원인 수치 근거: {n}개사")


def industries():
    out = ["cosmetics"]
    for d in sorted(glob.glob(os.path.join(DOCS, "*", "data", "reviews.json"))):
        out.append(d.split(os.sep)[-3])
    return out


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    ind = argv[argv.index("--industry") + 1] if "--industry" in argv else "all"
    drv = Drivers()
    for i in (industries() if ind == "all" else [ind]):
        try:
            run(i, drv)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print(f"[{i}] 원인 수치 근거 실패: {e}")


if __name__ == "__main__":
    main()
