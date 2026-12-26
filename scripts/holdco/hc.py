# 지주회사 회사별 분석 원고 도우미 (2026-12-11). 인터넷·에너지 common.py와 같은 출력 형식(deep.json·reviews.json).
# H(...) 하나로 심층 분석·리뷰·적정가 가정을 같이 등록한다. 지주회사는 '무엇을 얼마나 가졌나(NAV)'와
# '왜 그만큼 할인받나'가 핵심이라 소제목을 그 순서로 짠다.
import json as _json, os as _os
import importlib.util as _iu
_sp = _iu.spec_from_file_location("_inet_common", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "internet", "common.py"))
_m = _iu.module_from_spec(_sp); _sp.loader.exec_module(_m)
K, FZ, IMP = _m.K, _m.FZ, _m.IMP   # 같은 원고 형식 재사용(인터넷 대시보드 common.py)
from sector import BASICS, GROUP_SECS  # noqa: E402

NAME = {c["code"]: c["name"] for c in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../config/holdco/companies.json"), encoding="utf-8"))}
GROUP = {c["code"]: c["group"] for c in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../config/holdco/companies.json"), encoding="utf-8"))}
D, V, IR = {}, {}, {}
NXT = "4분기·연간 실적은 2027년 2~3월 발표, 사업보고서(지분·별도 재무 갱신)는 3월 말이에요."


def H(code, title, what, subs, disc, cy, st, ck, news, comp, fz, why, moat, view, up, rk, rtitle, reval,
      tone="neu", vtone="neu", verdict=None, e1=None, nav_disc=None, nav_note="", skip=None, g=(-2, 2, 4), r=10.5, c=0.5, cyc="중립"):
    """what: 무엇으로 이뤄졌나(사업·자회사 설명), subs: 지배구조·핵심 자회사, disc: 할인 원인과 줄이는 조건.
    cy/st/ck: [사이클 요인] [구조 요인] [판단을 바꿀 신호]. moat=(등급, 점수, [원천], 이유), view=(긍정/중립/부정, 요약)."""
    nm = NAME[code]
    secs = BASICS + GROUP_SECS.get(GROUP[code], []) + [
        (f"{nm}은(는) 무엇으로 이뤄졌나요?", what),
        ("지배구조와 핵심 자회사", subs),
        ("왜 할인받나, 무엇이 할인을 줄이나", disc)]
    D[code] = K(title, secs, (verdict or view[0], tone, disc.split(". ")[0] + ".", cy, st, ck), news,
                what.split(". ")[0] + ".", comp, "지주회사의 '고객'은 자회사(배당·브랜드 사용료·임대료)예요.",
                "현금 원천: 자회사 배당·상표권 사용료·임대료·자체 사업 이익.", FZ(fz, why), moat,
                (view[0], view[1], up, rk), (vtone, rtitle, reval, ck[:4], NXT))
    val = {"cyc_pos": cyc, "g": {"bear": g[0], "base": g[1], "bull": g[2]}, "r": r, "c": c, "nc_adj": False,
           "note": "연결 이익 기준 참고 적정가: 지배주주 순이익을 정상 이익으로, 배당으로만 현금이 올라오는 지주 구조라 현금 전환율 c를 낮췄어요. 주 적정가는 NAV × (1 − 정상 할인율)이에요."}
    if e1 is not None:
        val["E1"] = e1
    if skip:
        val = {"skip": skip, "cyc_pos": cyc}
    if nav_disc is not None:
        val["nav_disc"] = nav_disc
        val["nav_disc_note"] = nav_note or "회사별 판단"
    if nav_note:
        val["nav_note"] = nav_note
    V[code] = val


def S(code, title, what, subs, disc, view="중립", vsum=None, up=None, rk=None, fz="1111110111111101", why=None,
      moat=("좁음", 2), msrc=None, cy=None, st=None, tone="neu", **kw):
    """중소형 지주를 짧게: 구성(what)·지배구조(subs)·할인 원인(disc)만 쓰고 나머지는 기본 문장."""
    H(code, title, what, subs, disc, cy or ["핵심 자회사 업황"], st or ["지배구조·주주환원"],
      ["핵심 자회사 실적·주가", "배당·자사주 공시", "별도 순차입금", "지배구조 변경 공시"], [],
      "같은 그룹 규모의 중소형 지주", fz, why or {}, (moat[0], moat[1], msrc or ["핵심 자회사 사업"], "경쟁력은 주로 핵심 자회사에 있어요."),
      (view, vsum or "NAV는 핵심 자회사 주가에 연동되고, 할인율은 주주환원 실행에 따라 움직여요."), up or ["자회사 실적 개선", "주주환원 확대"], rk or ["자회사 부진", "유동성 낮음"],
      title.split(",")[0][:28], "지금 할인율이 최근 5년 평균보다 깊은지(NAV 블록)를 먼저 보세요. 숫자는 매일 자동 갱신돼요.", tone=tone, vtone=tone, **kw)
