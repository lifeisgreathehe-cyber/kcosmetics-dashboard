"""실적이 오르내린 국면별 원인 분해(이익 브리지) — 모든 업종 대시보드 공용.

채진 요청(2026-11-29): "실적이 늘었다면 어떤 요인 때문이고, 줄었다면 어떤 요인 때문인지" 과거 국면마다 알면
앞으로 그 변수가 움직일 때 실적 변화를 해석할 수 있다. 사조대림을 시작으로 모든 회사에 적용.

무엇을 하나 (회사마다, 분기 실적 companies.json 의 quarterly 만 있으면 자동):
  1) 국면 나누기: 최근 4개 분기 합(TTM) 영업이익의 고점·저점(지그재그, 고점·저점 대비 10% 이상 또는
     매출의 0.5% 이상 되돌림)을 찾아 '증가 국면'·'감소 국면'으로 자른다. 마지막 국면은 진행 중일 수 있다.
  2) 이익 브리지(국면 시작 TTM → 끝 TTM, 합이 정확히 영업이익 변화와 같음):
       물량(매출 규모) 효과   = 매출 변화 × 시작 매출총이익률        (인수·연결 편입으로 늘어난 매출은 따로 떼어 'M&A'로)
       판가·원가·구성 효과    = 끝 매출 × 매출총이익률 변화          (원재료값·환율·판가 인상·제품 믹스)
       판관비 효과            = −판관비 변화                         (광고·인건비·물류비·인수 회사 판관비)
     매출총이익(gp)이 없는 회사(금융·일부 업종)는 영업이익률로 물량/이익률 두 갈래만 나눈다.
  3) 영업 밖(순이익) 요인: 순이익 − 영업이익×(1−세율 22%)이 크게 벗어난 분기를 일회성 후보로 표시(과징금·손상·지분법 등).
  4) 업황 vs 회사 고유: 같은 그룹(3개사 미만이면 업종 전체) 회사들의 같은 기간 TTM 영업이익 변화 중앙값·매출총이익률
     변화 중앙값과 비교해 '업황(사이클)과 같이 움직임' / '회사 고유 요인이 큼'을 판정.
  5) 지표 연결: 그 업종의 원재료·운임·환율 지표(shared/cost_drivers.json 의 지표 + 원/달러) 중 이 회사 매출총이익률과
     과거에 같이 움직인 지표를 상관계수로 골라(시차 0~3분기 중 가장 잘 맞는 것) 국면별 지표 변화와
     '지표 10% 변화 → 매출총이익률 몇 %p, 연 영업이익 몇 억' 민감도를 계산한다.
  6) 근거: 국면 기간의 회사 뉴스(news_hist.json)·증권사 리포트 제목(research_hist.json) 중 실적과 관련된 것.
  7) 확인된 원인(손으로 확인): scripts/bridge/notes_<업종>.py 의 NOTES[code] — 사업부별 숫자·인수·일회성을 출처와 함께
     적어 두면 겹치는 국면에 붙고, 자동 추정보다 앞에 보인다. M&A 매출을 알면 'ma' 로 넣어 브리지 숫자도 고친다.

출력: docs/<업종>/data/bridge/<code>.json (화장품은 docs/data/bridge/). 보여 주는 쪽은 docs/shared/bridge.js.
실행: python scripts/bridge/build.py [--industry food]   (update-turns.yml 매일 17:30 KST)
"""
import argparse, importlib.util, json, math, re, statistics as st
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"
KST = timezone(timedelta(hours=9))
TAX = 0.22


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def industries(sel=None):
    out = []
    if (DOCS / "data/companies.json").exists():
        out.append(("cosmetics", DOCS / "data"))
    for p in sorted(DOCS.glob("*/data/companies.json")):
        out.append((p.parent.parent.name, p.parent))
    if sel and sel != "all":
        out = [x for x in out if x[0] == sel]
    return out


# ---------------- 분기 유틸
def qprev(q, n=1):
    y, k = int(q[:4]), int(q[5])
    k -= n
    while k < 1:
        k += 4; y -= 1
    return f"{y}Q{k}"


def qnext(q):
    y, k = int(q[:4]), int(q[5]) + 1
    if k > 4:
        k = 1; y += 1
    return f"{y}Q{k}"


def qrange(a, b):
    out, q = [], a
    while q <= b:
        out.append(q); q = qnext(q)
    return out


def ttm(Q):
    """{q: {rev,gp,op,ni,sga}} 4개 분기 연속일 때만."""
    out = {}
    for q in sorted(Q):
        w = [q, qprev(q), qprev(q, 2), qprev(q, 3)]
        if not all(k in Q for k in w):
            continue
        row = {}
        for m in ("rev", "gp", "op", "ni"):
            v = [Q[k].get(m) for k in w]
            row[m] = sum(v) if all(x is not None for x in v) else None
        if row["rev"] and row["op"] is not None:
            row["sga"] = row["gp"] - row["op"] if row["gp"] is not None else None
            out[q] = row
    return out


def eok(v):
    return None if v is None else round(v / 100)


# ---------------- 1) 국면
def phases(T):
    ks = sorted(T)
    if len(ks) < 6:
        return []
    v = [T[k]["op"] for k in ks]
    rev = [T[k]["rev"] for k in ks]

    def thr(i):
        return max(0.10 * abs(v[i]), 0.005 * rev[i], 1.0)

    piv = [0]
    d = 0          # +1 오르는 중, -1 내리는 중
    ext = 0
    for i in range(1, len(v)):
        if d >= 0:
            if v[i] >= v[ext]:
                ext = i
                if d == 0 and v[i] - v[0] >= thr(0):
                    d = 1
            elif v[ext] - v[i] >= thr(ext):
                if d == 0:
                    d = 1  # 처음은 시작점→고점 증가 국면
                if ext != piv[-1]:
                    piv.append(ext)
                d, ext = -1, i
        if d == -1:
            if v[i] <= v[ext]:
                ext = i
            elif v[i] - v[ext] >= thr(ext):
                if ext != piv[-1]:
                    piv.append(ext)
                d, ext = 1, i
        if d == 0 and v[0] - v[i] >= thr(0):
            d, ext = -1, i
    if ext != piv[-1]:
        piv.append(ext)
    if piv[-1] != len(v) - 1:
        piv.append(len(v) - 1)
    out = []
    for a, b in zip(piv, piv[1:]):
        if b - a < 1:
            continue
        ch = v[b] - v[a]
        big = abs(ch) >= max(0.12 * max(abs(v[a]), abs(v[b])), 0.006 * rev[b])
        out.append({"q0": ks[a], "q1": ks[b], "t": "up" if ch > 0 else "down" if ch < 0 else "flat",
                    "small": not big, "open": b == len(v) - 1})
    # 작은 국면은 이웃과 합치지 않고 '작은 변동'으로만 표시
    return out


# ---------------- 2) M&A(연결 편입) 계단 찾기
def steps(Q, peer_rev_g):
    """분기 매출이 직전 분기보다 25% 넘게 뛰고 그 뒤 2개 분기도 유지된 지점. 업종 같은 분기 성장률을 빼고 본다."""
    ks = sorted(k for k in Q if Q[k].get("rev"))
    out = []
    for i in range(1, len(ks) - 1):
        a, b = ks[i - 1], ks[i]
        if qnext(a) != b:
            continue
        r0, r1 = Q[a]["rev"], Q[b]["rev"]
        if r0 <= 0:
            continue
        g = r1 / r0 - 1 - (peer_rev_g.get(b) or 0)
        if g < 0.25:
            continue
        after = [Q[k]["rev"] for k in ks[i + 1:i + 3]]
        if after and min(after) < r1 * 0.85:
            continue  # 한 분기 튀고 되돌아오면 계절성·일회성
        out.append({"q": b, "add": (r1 - r0 * (1 + (peer_rev_g.get(b) or 0)))})
    return out


def ma_rev_in_ttm(st_list, q):
    """TTM(q) 안에 들어간 편입 매출 = 분기 계단 크기 × 편입 뒤 분기 수(최대 4)."""
    w = (q, qprev(q), qprev(q, 2), qprev(q, 3))
    return sum(x["add"] * sum(1 for k in w if k >= x["q"]) for x in st_list)


# ---------------- 5) 지표
def q_avg(months, vals):
    acc = {}
    for ym, x in zip(months, vals):
        if x is None or (isinstance(x, float) and math.isnan(x)):
            continue
        y, m = ym.split("-")[:2]
        q = f"{y}Q{(int(m) - 1) // 3 + 1}"
        acc.setdefault(q, []).append(x)
    return {q: sum(a) / len(a) for q, a in acc.items() if len(a) >= 2}


def corr(xs, ys):
    n = len(xs)
    if n < 10:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if not sx or not sy:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def slope(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    d = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / d if d else None


class Drivers:
    def __init__(self, ind):
        cfg = jload(DOCS / "shared/cost_drivers.json", {}) or {}
        self.meta = cfg.get("drivers", {})
        indcfg = (cfg.get("industries") or {}).get(ind) or {}
        self.codes = indcfg.get("codes") or {}
        self.groups = indcfg.get("groups") or {}
        keys = set()
        for v in list(self.groups.values()) + list(self.codes.values()):
            keys.update(v or [])
        # 업종 폴더에 있는 지표는 모두 후보(상관으로 고름)
        for k, d in self.meta.items():
            if d.get("path", "").startswith(ind + "/") and "원/달러" not in d.get("label", ""):
                keys.add(k)
        keys = {k for k in keys if "원/달러" not in (self.meta.get(k) or {}).get("label", "")}
        keys.add("usd")
        self.cand = sorted(keys)
        self.q = {}
        for k in self.cand:
            if k == "usd":
                m = ((jload(DOCS / "shared/macro.json", {}) or {}).get("series") or {}).get("USDKRW", {}).get("data") or {}
                self.q[k] = q_avg(list(m.keys()), list(m.values()))
                continue
            d = self.meta.get(k) or {}
            f = jload(DOCS / d.get("path", "_"), None)
            if not f or d.get("series") not in (f.get("series") or {}):
                continue
            self.q[k] = q_avg(f["months"], f["series"][d["series"]])

    def label(self, k):
        if k == "usd":
            return "원/달러 환율"
        return (self.meta.get(k) or {}).get("label", k)

    def why(self, k):
        if k == "usd":
            return "수입 원재료 값을 원화로 바꾸는 환율이에요. 오르면(원화 약세) 수입 원가가 늘고, 수출 회사는 원화 매출이 늘어요."
        return (self.meta.get(k) or {}).get("why", "")

    def mapped(self, code, group):
        if code in self.codes:
            return list(self.codes[code] or [])
        return list(self.groups.get(group) or [])

    def link(self, k, gpm_q):
        """지표 YoY(%) 와 회사 분기 이익률 YoY(%p) 상관, 시차 0~3분기 중 최선."""
        dq = self.q.get(k)
        if not dq:
            return None
        best = None
        for lag in range(0, 4):
            xs, ys = [], []
            for q, g in gpm_q.items():
                p = qprev(q, 4)
                if p not in gpm_q:
                    continue
                a, b = qprev(q, lag), qprev(p, lag)
                if a in dq and b in dq and dq[b]:
                    xs.append((dq[a] / dq[b] - 1) * 100)
                    ys.append(g - gpm_q[p])
            c = corr(xs, ys)
            if c is None:
                continue
            if best is None or abs(c) > abs(best["r"]):
                best = {"k": k, "lag": lag, "r": round(c, 2), "n": len(xs), "beta": slope(xs, ys)}
        return best

    def change(self, k, q0, q1, lag):
        """국면(TTM q0→q1)과 맞춘 지표 4분기 평균 변화율(시차 반영)."""
        dq = self.q.get(k) or {}

        def avg4(q):
            w = [qprev(q, lag + i) for i in range(4)]
            v = [dq[x] for x in w if x in dq]
            return sum(v) / len(v) if len(v) >= 3 else None
        a, b = avg4(q0), avg4(q1)
        if a is None or b is None or not a:
            return None
        return round((b / a - 1) * 100, 1)


# ---------------- 6) 근거 기사
KEYW = re.compile(r"실적|영업익|영업이익|순익|적자|흑자|매출|인수|합병|편입|M&A|가격|인상|인하|원가|원재료|과징금|담합|손상|환율|수출|증설|공장|점유율|판매|수주|감익|증익|서프라이즈|쇼크|부진|호조|최대")


def evidence(items, q0, q1, limit=6):
    """국면 기간(시작 분기 첫 달 ~ 끝 분기 다음 달)의 실적 관련 제목."""
    y0, k0 = int(q0[:4]), int(q0[5])
    y1, k1 = int(q1[:4]), int(q1[5])
    d0 = f"{y0}-{(k0 - 1) * 3 + 1:02d}-01"
    m1 = k1 * 3 + 2
    yy = y1 + (m1 - 1) // 12
    d1 = f"{yy}-{(m1 - 1) % 12 + 1:02d}-31"
    out = []
    for x in items or []:
        d = (x.get("date") or "")[:10]
        if d0 <= d <= d1 and KEYW.search(x.get("title") or ""):
            out.append({"d": d, "t": x.get("title"), "o": x.get("office") or x.get("broker") or "", "u": x.get("url") or ""})
    out.sort(key=lambda z: z["d"], reverse=True)
    seen, res = set(), []
    for x in out:
        key = re.sub(r"\W", "", x["t"])[:14]
        if key in seen:
            continue
        seen.add(key); res.append(x)
        if len(res) >= limit:
            break
    return res


# ---------------- 7) 손으로 확인한 원인
def load_notes(ind):
    p = ROOT / "scripts/bridge" / f"notes_{ind}.py"
    if not p.exists():
        return {}
    spec = importlib.util.spec_from_file_location(f"bridge_notes_{ind}", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return getattr(m, "NOTES", {}) or {}


# ---------------- 8) 애널리스트식 해설(손으로 작성): config/drivers/<업종>/<code>.json
def load_stories(ind):
    """회사별 이익 동인 해설. 형식은 config/drivers/README.md."""
    d = ROOT / "config/drivers" / ind
    out = {}
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            try:
                out[f.stem] = json.loads(f.read_text("utf-8"))
            except Exception as e:  # noqa: BLE001
                print("해설 읽기 실패:", f, e)
    return out


def load_prices(data):
    """월말 수정주가 → {code: {YYYY-MM: 종가}}"""
    try:
        s = json.loads((data / "stock_hist.json").read_text("utf-8"))["series"]
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for code, v in s.items():
        ms, ps = v.get("months") or [], v.get("close") or v.get("prices") or v.get("data") or []
        if isinstance(ps, dict):
            out[code] = ps
        else:
            out[code] = {m: x for m, x in zip(ms, ps) if x}
    return out


def q_price(px, q):
    """분기 말 월 종가(없으면 그 분기 마지막 값)"""
    if not px:
        return None
    y, n = q[:4], int(q[-1])
    for m in (3 * n, 3 * n - 1, 3 * n - 2):
        v = px.get(f"{y}-{m:02d}")
        if v:
            return v
    return None


def overlap(a0, a1, b0, b1):
    lo, hi = max(a0, b0), min(a1, b1)
    if lo > hi:
        return 0
    return len(qrange(lo, hi))


# ---------------- 본체
def fmt_eok(v):
    if v is None:
        return "–"
    a = abs(v)
    s = f"{a / 10000:,.1f}조" if a >= 10000 else f"{a:,.0f}억"
    return ("-" if v < 0 else "+") + s


def build_industry(ind, data):
    cos = (jload(data / "companies.json", {}) or {}).get("companies") or []
    news = ((jload(data / "news_hist.json", {}) or {}).get("companies")) or {}
    rsch = ((jload(data / "research_hist.json", {}) or {}).get("companies")) or {}
    notes = load_notes(ind)
    stories = load_stories(ind)
    prices = load_prices(data)
    drv = Drivers(ind)

    T_all, Q_all = {}, {}
    for c in cos:
        Q = c.get("quarterly") or {}
        if len(Q) >= 8:
            Q_all[c["code"]] = Q
            T_all[c["code"]] = ttm(Q)

    # 업종 분기 매출 성장률 중앙값(M&A 계단 판정용)
    peer_g = {}
    allq = sorted({q for Q in Q_all.values() for q in Q})
    for q in allq:
        p = qprev(q)
        g = [Q[q]["rev"] / Q[p]["rev"] - 1 for Q in Q_all.values() if q in Q and p in Q and Q[q].get("rev") and Q[p].get("rev")]
        if len(g) >= 3:
            peer_g[q] = st.median(g)

    def peer_stats(codes, q0, q1):
        opg, gpm, opm = [], [], []
        for k in codes:
            T = T_all.get(k) or {}
            a, b = T.get(q0), T.get(q1)
            if not a or not b:
                continue
            if a["op"] and a["op"] > 0:
                opg.append((b["op"] / a["op"] - 1) * 100)
            if a["gp"] is not None and b["gp"] is not None and a["rev"] and b["rev"]:
                gpm.append((b["gp"] / b["rev"] - a["gp"] / a["rev"]) * 100)
            if a["rev"] and b["rev"]:
                opm.append((b["op"] / b["rev"] - a["op"] / a["rev"]) * 100)
        return (round(st.median(opg), 1) if len(opg) >= 3 else None,
                round(st.median(gpm), 2) if len(gpm) >= 3 else None, len(opm),
                round(st.median(opm), 2) if len(opm) >= 3 else None)

    groups = {}
    for c in cos:
        groups.setdefault(c.get("group") or "", []).append(c["code"])

    out = {}
    for c in cos:
        code = c["code"]
        T = T_all.get(code)
        if not T or len(T) < 6:
            continue
        Q = Q_all[code]
        note = notes.get(code) or {}
        peers = [k for k in groups.get(c.get("group") or "", []) if k != code]
        if len(peers) < 3:
            peers = [k for k in T_all if k != code]
        use_gp = all(T[q]["gp"] is not None for q in T)
        # M&A: 손으로 적은 것 우선, 없으면 자동 계단
        ma = note.get("ma")
        if ma:
            stp = [{"q": x["q"], "add": x["qrev"] * 100, "name": x.get("name", ""), "gpm": x.get("gpm"), "opm": x.get("opm"),
                    "manual": True} for x in ma]
        else:
            stp = []
        # 자동으로 찾은 매출 계단(인수 의심)은 숫자에 넣지 않고 '확인 필요' 표시만 한다.
        # 이익률이 같이 뛴 계단은 업황(가격) 급등이라 뺀다.
        hint = []
        for x in steps(Q, peer_g):
            q, p_ = x["q"], qprev(x["q"])
            r1, r0 = Q[q], Q.get(p_) or {}
            f = "gp" if use_gp else "op"
            if r0.get(f) is not None and r1.get(f) is not None and r0.get("rev") and abs(r1[f] / r1["rev"] - r0[f] / r0["rev"]) * 100 > 3:
                continue
            if any(m["q"] in (q, qnext(q), p_) for m in stp):
                continue
            hint.append({"q": q, "qrev": eok(x["add"])})
        # 분기 이익률(지표 연결용)
        base_f = "gp" if use_gp else "op"
        gpm_q = {q: Q[q][base_f] / Q[q]["rev"] * 100 for q in Q if Q[q].get("rev") and Q[q].get(base_f) is not None}
        links = [x for x in (drv.link(k, gpm_q) for k in drv.cand) if x]
        mapped = set(note.get("drivers") or drv.mapped(code, c.get("group"))) | {"usd"}
        # 쓸 지표: 이 회사(그룹)에 연결된 지표는 |r|≥0.3, 그 밖의 업종 지표는 우연한 상관을 피하려고 |r|≥0.5 일 때만
        def ok(x):
            return x["n"] >= 12 and abs(x["r"]) >= (0.3 if x["k"] in mapped else 0.5)
        good = sorted([x for x in links if ok(x)], key=lambda x: (x["k"] not in mapped, -abs(x["r"])))[:3]
        ref = [x for x in sorted(links, key=lambda x: -abs(x["r"])) if x["k"] in mapped and x not in good][:2]
        use_links = good + ref
        last_q = max(T)
        rev_now = T[last_q]["rev"]
        sens = []
        for x in use_links:
            b = x["beta"] or 0
            sens.append({"k": x["k"], "label": drv.label(x["k"]), "why": drv.why(x["k"]), "lag": x["lag"], "r": x["r"], "n": x["n"],
                         "pp10": round(b * 10, 2), "op10": eok(b * 10 / 100 * rev_now), "strong": x in good,
                         "now": drv.change(x["k"], qprev(last_q, 4), last_q, 0)})

        ph_out = []
        for ph in phases(T):
            q0, q1 = ph["q0"], ph["q1"]
            a, b = T[q0], T[q1]
            d_op = b["op"] - a["op"]
            d_rev = b["rev"] - a["rev"]
            ma_rev = ma_rev_in_ttm(stp, q1) - ma_rev_in_ttm(stp, q0)
            org_rev = d_rev - ma_rev
            br = {}
            if use_gp:
                gm0, gm1 = a["gp"] / a["rev"], b["gp"] / b["rev"]
                om0 = a["op"] / a["rev"]
                br["vol"] = org_rev * gm0
                br["margin"] = b["rev"] * (gm1 - gm0)
                br["sga"] = -(b["sga"] - a["sga"])
                m0, m1 = gm0 * 100, gm1 * 100
            else:
                gm0 = om0 = a["op"] / a["rev"]
                br["vol"] = org_rev * om0
                br["margin"] = b["rev"] * ((b["op"] / b["rev"]) - om0)
                m0, m1 = om0 * 100, b["op"] / b["rev"] * 100
            # 인수 회사 몫 = 편입 매출 × 그 회사 영업이익률(손으로 적은 값, 없으면 이 회사 시작 영업이익률).
            # 인수 회사의 매출총이익·판관비는 본업 이익률·판관비 효과에서 빼서 '본업' 숫자만 남긴다(합은 그대로 ΔOP).
            br["ma"] = 0.0
            for x in stp:
                w1 = sum(1 for k in (q1, qprev(q1), qprev(q1, 2), qprev(q1, 3)) if k >= x["q"])
                w0 = sum(1 for k in (q0, qprev(q0), qprev(q0, 2), qprev(q0, 3)) if k >= x["q"])
                r_ = x["add"] * (w1 - w0)
                if not r_:
                    continue
                opm_x = x["opm"] / 100 if x.get("opm") is not None else om0
                gpm_x = x["gpm"] / 100 if x.get("gpm") is not None else gm0
                br["ma"] += r_ * opm_x
                if use_gp:
                    br["margin"] -= r_ * (gpm_x - gm0)
                    br["sga"] += r_ * (gpm_x - opm_x)
                else:
                    br["margin"] -= r_ * (opm_x - om0)
            br = {k: eok(v) for k, v in br.items()}
            # 영업 밖: 순이익 − 영업이익×(1−세율)
            oneoff = []
            for q in qrange(qnext(qprev(q0, 3)), q1):
                r = Q.get(q) or {}
                if r.get("ni") is None or r.get("op") is None or not r.get("rev"):
                    continue
                gap = r["ni"] - r["op"] * (1 - TAX)
                if abs(gap) >= max(0.6 * abs(r["op"]), 0.015 * r["rev"]):
                    oneoff.append({"q": q, "gap": eok(gap), "op": eok(r["op"]), "ni": eok(r["ni"])})
            ni_gap = None
            if a["ni"] is not None and b["ni"] is not None:
                ni_gap = eok((b["ni"] - a["ni"]) - d_op * (1 - TAX))
            pop, pgm, pn, popm = peer_stats(peers, q0, q1)
            dopm = (b["op"] / b["rev"] - a["op"] / a["rev"]) * 100
            myg = (b["op"] / a["op"] - 1) * 100 if a["op"] > 0 else None
            # 판정
            parts = {k: abs(v or 0) for k, v in br.items()}
            tot = sum(parts.values()) or 1
            lead = max(parts, key=parts.get)
            if parts.get("ma", 0) / tot >= 0.35:
                verdict = "인수·연결 편입 영향이 커요"
            elif popm is None:
                verdict = "비교할 동종 회사가 부족해요"
            elif abs(popm) < 0.3 and abs(dopm) >= 1:
                verdict = "업종 이익률은 거의 그대로였는데 이 회사만 크게 움직여 회사 고유 요인이 컸어요"
            elif abs(dopm) < 0.3:
                verdict = "이익률은 거의 그대로이고 매출 규모 변화가 이익을 움직였어요"
            elif (dopm > 0) == (popm > 0) and abs(dopm - popm) <= max(1.0, abs(popm)):
                verdict = "업황(사이클)과 같이 움직였어요"
            elif (dopm > 0) == (popm > 0):
                verdict = "업황 방향은 같지만 회사 고유 요인이 더 컸어요"
            else:
                verdict = "업황과 반대로 움직여 회사 고유 요인이 컸어요"
            dl = []
            for x in use_links:
                ch = drv.change(x["k"], q0, q1, x["lag"])
                if ch is None:
                    continue
                imp = (x["beta"] or 0) * ch
                dl.append({"k": x["k"], "label": drv.label(x["k"]), "chg": ch, "lag": x["lag"], "r": x["r"],
                           "pp": round(imp, 2), "strong": x in good})
            # 손으로 확인한 원인
            ver = []
            for n in note.get("phases") or []:
                if overlap(n["from"], n["to"], qnext(q0), q1) > 0:
                    ver.append(n)
            ph_out.append({
                "q0": q0, "q1": q1, "t": ph["t"], "small": ph["small"], "open": ph["open"],
                "op0": eok(a["op"]), "op1": eok(b["op"]), "rev0": eok(a["rev"]), "rev1": eok(b["rev"]),
                "m0": round(m0, 2), "m1": round(m1, 2), "mk": "gp" if use_gp else "op",
                "sga0": eok(a["sga"]) if use_gp else None, "sga1": eok(b["sga"]) if use_gp else None,
                "ni0": eok(a["ni"]), "ni1": eok(b["ni"]),
                "bridge": br, "lead": lead, "ma_rev": eok(ma_rev),
                "peer": {"op": pop, "gpm": pgm, "opm": popm, "n": pn, "me": round(myg, 1) if myg is not None else None, "me_opm": round(dopm, 2)},
                "verdict": verdict, "drivers": dl, "oneoff": oneoff, "ni_gap": ni_gap,
                "ev": evidence((news.get(code) or []) + (rsch.get(code) or []), q0, q1),
                "step_hint": [h for h in hint if q0 < h["q"] <= q1],
                "ma_names": [x.get("name", "") for x in stp if qprev(q0, 3) < x["q"] <= q1],
                "ver": ver,
                "px0": q_price(prices.get(code), q0), "px1": q_price(prices.get(code), q1),
                "story": [n for n in (stories.get(code) or {}).get("phases") or []
                          if overlap(n["from"], n["to"], qnext(q0), q1) > 0],
            })
        if not ph_out:
            continue
        # 회사 요약: 국면 전체에서 각 요인의 몫(절대값 합)
        agg = {}
        for p in ph_out:
            if p["small"]:
                continue
            for k, v in p["bridge"].items():
                agg[k] = agg.get(k, 0) + abs(v or 0)
        rec = {"phases": ph_out, "sens": sens, "steps": [{"q": x["q"], "qrev": eok(x["add"]), "name": x.get("name", ""),
                                                         "manual": bool(x.get("manual"))} for x in stp],
               "agg": agg, "mk": "gp" if use_gp else "op", "last": last_q,
               "ttm": [[q, eok(T[q]["op"]), round((T[q]["gp"] if use_gp else T[q]["op"]) / T[q]["rev"] * 100, 2),
                        round(T[q]["sga"] / T[q]["rev"] * 100, 2) if use_gp else None] for q in sorted(T)][-40:]}
        for k in ("summary", "segments", "watch", "src"):
            if note.get(k):
                rec[k] = note[k]
        sty = stories.get(code)
        if sty:
            rec["story"] = {k: sty[k] for k in ("thesis", "engine", "now", "src", "asof", "basis", "extra") if sty.get(k)}
        out[code] = rec
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--industry", default="all")
    a = ap.parse_args()
    now = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    for ind, data in industries(a.industry):
        res = build_industry(ind, data)
        d = data / "bridge"
        d.mkdir(exist_ok=True)
        keep = set()
        for code, rec in res.items():
            rec["updated"] = now
            (d / f"{code}.json").write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            keep.add(f"{code}.json")
        for f in d.glob("*.json"):
            if f.name not in keep:
                f.unlink()
        old = data / "bridge.json"
        if old.exists():
            old.unlink()
        n_ver = sum(1 for r in res.values() for p in r["phases"] if p["ver"])
        print(f"{ind}: {len(res)}개사, 국면 {sum(len(r['phases']) for r in res.values())}개 (확인 원인 붙은 국면 {n_ver})")


if __name__ == "__main__":
    main()
