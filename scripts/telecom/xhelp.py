# 통신 대시보드 회사 등록 도우미(2026-12-10). deep_a·deep_b가 X(...)로 회사 하나씩 등록한다.
from common import small, NAME
from sector import SECS
import json as _j, os as _o
GRP = {c["code"]: c["group"] for c in _j.load(open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "../../config/telecom/companies.json"), encoding="utf-8"))}
LOSS = "적자이거나 이익이 너무 작아 '정상 이익'을 아직 잡을 수 없어요. 흑자가 2개 분기 이상 이어지면 적정가를 계산해요(그전에는 아래 '대체 적정가'의 자산가치·회복 확률로 봐요)."
NXT = "2027년 2~3월 4분기·연간 실적"


def X(code, what, v, sm, cy, st, ck, news, comp, cust, src, e1, fz, moat, view, up, rk,
      tone="neu", rt=None, rev=None, watch=None, cyc="중립", g=(-2, 3, 6), r=11.0, c=0.6, why=None, note=None, nxt=NXT, skip=None):
    """회사 하나 등록: 업종 공통 해설(SECS) + 회사 해설(what) + 진단·뉴스·피셔·해자·전망·리뷰·적정가 가정.
    e1=None이면 적정가 계산을 건너뛰고(공용 altval 대체 적정가), 숫자면 지배주주 정상 순이익(억원)."""
    skip = skip or (LOSS if e1 is None else None)
    rt = rt or (v.split("—", 1)[1].strip() if "—" in v else v)
    small(code, f"{NAME[code]} 사업 해설", SECS[GRP[code]], what, v, sm, cy, st, ck, news, comp, cust, src, e1 or 0, fz, why or {}, moat,
          view, up, rk, rt, rev or sm, watch or ck, cyc=cyc, g=g, r=r, c=c, tone=tone, vtone=tone, skip=skip, nxt=nxt, note=note)
