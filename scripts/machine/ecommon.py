# 기계·로봇·AI 원고 작성 도우미(전기전자 ecommon.py와 같은 형식): E(...) 한 번에 한 회사. 최근 분기 숫자는 docs/machine/data/companies.json에서 자동으로 넣어요.
import json, os
from common import small, NAME
from sector import SECS
HERE = os.path.dirname(os.path.abspath(__file__))
_C = {c["code"]: c for c in json.load(open(os.path.join(HERE, "../../docs/machine/data/companies.json"), encoding="utf-8"))["companies"]}
GRP = {k: v.get("group") for k, v in _C.items()}
LOSS = "적자가 이어져 '정상 이익'을 아직 잡을 수 없어요. 흑자 전환이 2개 분기 이상 확인되면 적정가를 계산해요(그 전에는 회복 확률을 가중한 자산가치로 봐요)."


def eok(v):
    return "–" if v is None else f"{v / 100:,.0f}"


def qline(code):
    """최근 분기 매출·영업이익과 전년 같은 분기 대비 변화(DART·실적 랭킹 시드)."""
    Q = (_C.get(code) or {}).get("quarterly") or {}
    ks = sorted(k for k, v in Q.items() if v.get("rev"))
    if not ks:
        return "최근 분기 실적은 DART 수집 후 채워져요."
    k = ks[-1]; q = Q[k]; p = Q.get(f"{int(k[:4]) - 1}{k[4:]}") or {}
    s = f"{k[:4]}년 {k[-1]}분기 매출 {eok(q['rev'])}억원"
    if p.get("rev"):
        s += f"(전년 같은 분기 대비 {(q['rev'] / p['rev'] - 1) * 100:+.0f}%)"
    if q.get("op") is not None:
        s += f", 영업이익 {eok(q['op'])}억원" + (f"(1년 전 {eok(p['op'])}억원)" if p.get("op") is not None else "")
    return s + "이에요."


def E(code, what, v, cy, st, ck, comp, cust, src, fz, moat, view, up, rk, tone="neu", rt=None, rev=None, watch=None,
      sm=None, e1=None, cyc="중립", g=(-2, 3, 7), r=11.0, c=0.6, why=None, note=None, news=(), nxt="", ir=None, extra=None):
    """e1: 숫자(억원, 정상 지배순이익) / None(DART 10년 실적의 사이클 평균 이익 자동) / "loss"(적자 → 대체 적정가)."""
    q = qline(code)
    sm = (sm + " " if sm else "") + q
    rev = rev or (q + " " + v.split("—")[-1].strip() + ".")
    rt = rt or v
    watch = watch or ck
    if e1 == "loss":
        val = {"skip": LOSS, "cyc_pos": cyc}
    else:
        val = {"cyc_pos": cyc, "cycle_note": cy[0] if cy else "", "E1": e1, "g": {"bear": g[0], "base": g[1], "bull": g[2]}, "r": r, "c": c,
               "note": note or ("정상 이익은 DART 10년 실적에서 최고·최저 해를 뺀 평균 순이익률 × 추세 매출(사이클 평균)로 자동 계산해요." if e1 is None else f"정상 이익 {e1:,}억원(사이클 평균 기준 가정).")}
    small(code, f"{NAME[code]} 사업 해설", SECS[GRP[code]], what, v, sm, cy, st, ck, [n for n in news if n], comp, cust, src, 0, fz, why or {}, moat,
          view, up, rk, rt, rev, watch, tone=tone, vtone=tone, nxt=nxt or "다음 분기 실적 발표", ir=ir)
    if val.get("E1", 0) is None:
        val.pop("E1")
    if extra and "skip" not in val:
        val.update(extra)
    from common import V
    V[code] = val


_N = json.load(open(os.path.join(HERE, "../../docs/machine/data/news.json"), encoding="utf-8")).get("companies", {})


def NW(code, read, imp="0", i=0, kw=None):
    """자동 수집 뉴스(docs/machine/data/news.json) i번째(또는 제목에 kw가 든 첫 기사)에 '이렇게 보세요' 해석을 붙인다."""
    L = _N.get(code) or []
    if kw:
        L = [n for n in L if kw in n["title"]] or L
    if len(L) <= i:
        return None
    n = L[i]
    return (n["date"], n["title"], n["url"], n.get("office", ""), read, imp)
