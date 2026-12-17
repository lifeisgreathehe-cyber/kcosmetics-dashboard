# 소프트웨어·보안 회사별 분석 원고 공통 도우미 (2026-12-05, 에너지 대시보드 common.py와 같은 형식)
# K(...) 한 번으로 심층 분석(deep.json)과 리뷰(reviews.json) 원고를 같이 만든다.
#  secs  = [(소제목, 본문), ...]  주요 서비스를 전문가 수준으로 설명 (업종 공통 해설 + 회사 고유 해설)
#  diag  = (판정, 톤 pos/neu/neg, 요약, [사이클 요인], [경쟁력 요인], [판단을 바꿀 신호])
#  news  = [(날짜, 제목, URL, 매체, 어떻게 읽어야 하나, 영향 +/-/0), ...]
#  fisher = FZ("16자리 점수", {문항번호: 근거})
#  moat = (넓음/좁음/없음, 0~5, [원천], 이유),  outlook = (긍정/중립/부정, 요약, [기회], [위험])
#  review = (톤 pos/neu/neg, 한 줄 제목, 평가 문단, [체크 포인트], 다음 실적 발표)
IMP = {"+": "pos", "-": "neg", "0": "neu"}


def K(title, secs, diag, news, products, competition, customers, sourcing, fisher, moat, outlook, review):
    v, tone, sm, cy, st, ck = diag
    g, sc, srcs, why = moat
    ov, osm, up, rk = outlook
    rows = [l.strip() for l in fisher.strip().split("\n")]
    assert len(rows) == 16, (title, len(rows))
    fs = [{"s": int(l[0]), "a": l[2:].strip()} for l in rows]
    rt, rtitle, rev, watch, nxt = review
    return dict(
        explain=dict(title=title, sections=[{"h": h, "p": p} for h, p in secs]),
        diagnosis=dict(verdict=v, tone=tone, summary=sm, cycle=cy, structural=st, check=ck),
        news=[dict(date=d, title=t, url=u, src=s, read=r, impact=IMP.get(i, "neu")) for d, t, u, s, r, i in news],
        news_raw=news,
        products=products, competition=competition, customers=customers, sourcing=sourcing,
        fisher=fs, fisher_score=sum(f["s"] for f in fs),
        moat=dict(grade=g, score=sc, sources=srcs, reason=why),
        outlook=dict(view=ov, summary=osm, upside=up, risks=rk),
        review=dict(tone=rt, title=rtitle, eval=rev, watch=watch, next=nxt))


# 피셔 16줄을 간단히: sc="2111..."(16자리 점수), why={질문번호(0~15): 근거}. 근거가 없으면 점수별 기본 문장을 쓴다.
_DEF = {
    0: ("시장이 정체되거나 줄고 있어요.", "시장 성장은 완만해요.", "앞으로 커질 시장을 가졌어요."),
    1: ("신제품 시도가 드물어요.", "신사업을 시도하지만 아직 규모가 작아요.", "신제품·신사업 의지가 뚜렷해요."),
    2: ("연구개발 성과가 잘 보이지 않아요.", "연구개발 규모는 작지만 꾸준해요.", "연구개발이 실제 제품으로 이어지고 있어요."),
    3: ("판매 조직이 평범한 수준이에요.", "주요 고객과의 관계는 안정적이에요.", "국내외 판매망이 강해요."),
    4: ("이익률이 낮거나 적자예요.", "업황에 따라 이익률 변동이 커요.", "이익률이 업계 평균보다 높아요."),
    5: ("이익률 개선 노력이 잘 보이지 않아요.", "원가 절감·제품 믹스 개선을 진행 중이에요.", "고부가 제품으로 이익률을 높이고 있어요."),
    6: ("노사 갈등 이력이 있어요.", "공개 정보가 적어 보수적으로 매겼어요.", "노사 관계가 원만해요."),
    7: ("경영진 내부 갈등 우려가 있어요.", "공개 정보가 적어 보수적으로 매겼어요.", "경영진 협력에 문제가 보이지 않아요."),
    8: ("오너 의존도가 높아요.", "공개 정보가 적어 보수적으로 매겼어요.", "전문경영 인력층이 두터워요."),
    9: ("원가·회계 관리에 의문이 있어요.", "특별한 문제는 보이지 않아요.", "원가 관리가 철저해요."),
    10: ("뚜렷한 차별점이 약해요.", "틈새 시장에서 일정한 우위가 있어요.", "업종 특유의 확실한 우위가 있어요."),
    11: ("단기 대응 위주예요.", "보수적으로 운영해요.", "장기 투자를 꾸준히 해요."),
    12: ("증자·전환사채 가능성이 있어요.", "투자 확대 시 차입이 늘 수 있어요.", "재무가 탄탄해 희석 위험이 낮아요."),
    13: ("나쁜 소식 공개가 늦은 편이에요.", "필요한 공시는 하지만 설명은 적어요.", "실적 설명이 솔직해요."),
    14: ("정직성에 의문을 남긴 사건이 있어요.", "특별한 의문은 없어요.", "정직성에 의문이 없어요."),
    15: ("주주환원이 인색해요.", "배당은 하지만 규모가 작아요.", "배당·자사주 등 환원이 적극적이에요."),
}


def FZ(sc, why=None):
    why = why or {}
    assert len(sc) == 16, sc
    return "\n".join(f"{c} {why.get(i, _DEF[i][int(c)])}" for i, c in enumerate(sc))


# 소프트웨어 대시보드: 회사 하나를 한 번에 등록 (심층·리뷰 원고 + 적정가 가정 + IR 분석)
D, V, IR = {}, {}, {}


def C(code, title, secs, diag, news, products, comp, cust, src, fz, why, moat, outlook, review, val, ir=None):
    """secs: 업종 공통 해설 + 회사 고유 해설 [(소제목, 본문)]
    val: config/software/valuation.json의 회사 가정 {cyc_pos, cycle_note, E1(억원), g{bear,base,bull}, r, c, note, nc_adj...}
    ir: dict(docs=[(날짜, 이름, URL)], strategy=[(항목, 회사 주장, 높음/보통/낮음, 근거)], changes=[...],
             cross=[(상대, 상대 발표, 부합/부분 부합/상충/확인 불가, 해석)], verdict=문단)"""
    D[code] = K(title, secs, diag, news, products, comp, cust, src, FZ(fz, why), moat, outlook, review)
    V[code] = val
    if ir:
        IR[code] = ir


import json as _json, os as _os
NAME = {c["code"]: c["name"] for c in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../config/software/companies.json"), encoding="utf-8"))}


def small(code, title, secs, what, verdict, sm, cy, st, ck, news, comp, cust, src, e1, fz, why, moat, view, up, rk, rtitle, reval, watch, cyc="중립", g=(-2, 4, 8), r=11.5, c=0.6, tone="neu", vtone="neu", skip=None, nxt="", note=None, ir=None):
    """중소형사를 한 번에: 해설(업종 공통 + 회사), 진단, 뉴스, 피셔, 해자, 전망, 리뷰, 적정가 가정."""
    val = {"cyc_pos": cyc, "cycle_note": cy[0] if cy else "", "E1": e1, "g": {"bear": g[0], "base": g[1], "bull": g[2]}, "r": r, "c": c,
           "note": note or f"정상 이익 {e1}억원: 최근 4개 분기 이익과 과거 실적·회사 규모로 잡은 가정이에요(국내 PC에서 DART 10년 실적 수집 후 재확인)."}
    if skip:
        val = {"skip": skip, "cyc_pos": cyc}
    C(code, title, secs + [(f"{NAME[code]}은(는) 무엇을 하나요?", what)],
      (verdict, tone, sm, cy, st, ck), news, what.split(". ")[0] + ".", comp, cust, src, fz, why, moat,
      (view[0], view[1], up, rk), (vtone, rtitle, reval, watch, nxt), val, ir)


# ───────── 소프트웨어 대시보드 회사 등록 단축형 (deep_*.py에서 씀) ─────────
GRP = {c["code"]: c["group"] for c in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../config/software/companies.json"), encoding="utf-8"))}
LOSS = "적자가 이어지거나 흑자 폭이 너무 작아 '정상 이익'을 아직 잡을 수 없어요. 흑자가 2개 분기 이상 안정되면 적정가를 계산해요(그 전까지는 회복 확률 가중 자산가치로 대체 적정가를 보여줘요)."


def X(code, what, v, sm, cy, st, ck, news, comp, cust, src, e1, fz, moat, view, up, rk, tone, rt, rev, watch,
      cyc="중립", g=(-2, 4, 8), r=11.0, c=0.65, why=None, note=None, nxt="", ir=None):
    """회사 하나 등록: 업종 공통 해설(SECS) + 회사 해설(what) + 진단·뉴스·피셔·해자·전망·리뷰·적정가 가정."""
    from sector import SECS
    skip = LOSS if e1 is None else None
    small(code, f"{NAME[code]} 사업 해설", SECS[GRP[code]], what, v, sm, cy, st, ck, news, comp, cust, src, e1 or 0, fz, why or {}, moat,
          view, up, rk, rt, rev, watch, cyc=cyc, g=g, r=r, c=c, tone=tone, vtone=tone, skip=skip, nxt=nxt, note=note, ir=ir)


# 중소형사 단축형: 회사 고유 해설(what)·판정·요약·정상 이익만 쓰면 나머지는 그룹 공통 판단으로 채운다.
_GC = {  # 그룹별 (사이클 요인, 경쟁력 요인, 판단 신호, 경쟁사, 고객, 조달)
    "IT서비스·SI·클라우드": (["공공·그룹사 IT 예산", "4분기 매출 집중"], ["대형 사업 수주 여부", "장비 유통 마진이 얇음"], ["수주잔고", "영업이익률", "공공 발주"], "삼성SDS·LG CNS·중견 SI", "공공기관·대기업·금융", "개발 인력·네트워크 장비(시스코·HPE 등)"),
    "사이버보안": (["공공·금융 정보보호 예산(+22.5%)", "해킹 사고 → 1~2년 시차로 예산 증가"], ["보안 인증(CC) 보유 제품", "유지보수 매출 누적"], ["4분기 매출", "제로트러스트·N2SF 발주", "구독 전환"], "안랩·지니언스·외산 보안", "공공·금융·기업", "개발 인력"),
    "물리보안·영상·생체인증": (["해외 보안 설비투자", "환율"], ["비중국산 대체 수요"], ["해외 매출", "환율"], "한화비전·하이크비전·HID", "보안 유통·설치업체", "이미지센서·반도체"),
    "기업용 SW(오피스·ERP·업무)": (["공공 SW·SaaS 예산", "기업 IT 투자"], ["국내 업무 특화 제품", "생성형 AI 대체 위협"], ["반복 매출 비중", "클라우드 전환", "인건비"], "글로벌 SaaS·국내 동종사", "공공·금융·기업", "개발 인력"),
    "데이터·DB·IT운영 SW": (["금융·공공 IT 예산"], ["틈새 기술 보유", "회사 규모가 작아 프로젝트 의존"], ["대형 프로젝트 수주", "유지보수 매출"], "외산 DB·BI 도구, 국내 동종사", "금융·공공·통신", "개발 인력"),
    "AI 소프트웨어(기타)": (["정부 AI 과제 예산"], ["기술은 있으나 반복 매출이 작음"], ["매출 성장", "현금 소진 속도", "흑자 전환 시점"], "국내외 AI 기업", "공공·기업", "GPU·인력"),
    "산업·임베디드·모빌리티 SW": (["제조업·자동차 연구개발 투자", "공공 교통 예산"], ["SDV·국방 SW는 구조적 성장"], ["수주", "고객 투자 계획"], "해외 산업 SW·국내 동종사", "제조사·자동차·공공", "개발 인력"),
    "핀테크·금융 SW": (["온라인 소비·금리", "금융권 IT 투자"], ["규제 인허가·금융 레퍼런스"], ["거래액", "금융 IT 수주"], "핀테크·금융 IT 동종사", "금융기관·가맹점", "은행·카드 망"),
    "헬스케어 IT": (["병원 IT 투자(의정 갈등 이후 재개)"], ["병원 전산은 교체가 드물어 고객이 오래 남음"], ["병원 수주", "실손 청구 전산화"], "국내 의료 IT 동종사", "병원·의원·약국", "개발 인력"),
    "교육·HR·플랫폼·BPO": (["교육 정책·고용 시장", "소비 경기"], ["플랫폼 이용자·거래액"], ["거래액·이용자 수", "흑자 유지"], "온라인 플랫폼 동종사", "학교·기업·소비자", "콘텐츠·인력"),
    "디지털자산·기타": (["코인 가격·자산 가치"], ["본업이 바뀌는 중이라 경쟁력 판단 어려움"], ["보유 자산 가치", "증자·전환사채 공시", "최대주주 변경"], "-", "-", "-"),
}


def Y(code, what, v, sm, e1, tone="neu", fz="1111110111111111", moat=("없음", 1), up=None, rk=None, cyc="중립", g=(-2, 3, 7), r=11.5, c=0.65, note=None, news=None, ck=None):
    cy, st, ck0, comp, cust, src = _GC[GRP[code]]
    view = {"pos": "긍정", "neg": "부정"}.get(tone, "중립")
    X(code, what, v, sm, cy, st, ck or ck0, news or [], comp, cust, src, e1, fz, (moat[0], moat[1], [], ""),
      (view, sm), up or [], rk or [], tone, v.split("—")[-1].strip(), sm, ck or ck0, cyc=cyc, g=g, r=r, c=c, note=note)
