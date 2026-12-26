#!/usr/bin/env python3
"""회사 한 곳의 '사실 묶음'을 한 파일로 모은다 — 사업 구조 원고(config/biz) 작성 속도를 높이기 위한 사전 작업.

2026-12-25 채진 요청(케이엔제이 수준 깊이를 전 종목에): 원고를 쓰는 Claude가 매번 여러 파일을 뒤지지 않도록
저장소에 이미 있는 숫자를 한 번에 정리한다. 여기 나오는 숫자는 모두 공시·수집 데이터라 그대로 인용할 수 있다.
  - 연간·분기 실적(매출·매출총이익·영업이익·순이익, 이익률), 장기 연평균 성장률, 최근 4분기
  - 시세·시가총액·최근 4분기 PER, 희석 주식(CB 등)·보유 지분
  - 최신 사업보고서 절: 사업의 개요(부문별 매출·이익 비율), 주요 제품(품목별 매출·비중), 원재료·생산능력·가동률, 매출(내수·수출)
  - 대시보드 뉴스·IR 요약, 증권사 리포트 목록(제목·요지·PDF), 기존 biz 원고
실행: python scripts/biz/facts.py <업종> <코드> [> /tmp/facts_<코드>.md]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def jl(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def data_dir(ind):
    return ROOT / "docs" / ("data" if ind == "cosmetics" else f"{ind}/data")


def pct(a, b):
    return f"{a / b * 100:.1f}%" if a is not None and b else "-"


def eok(v):
    return f"{v / 100:,.0f}" if isinstance(v, (int, float)) else "-"   # 백만원 → 억원


def main(ind, code):
    D = data_dir(ind)
    cos = {c["code"]: c for c in (jl(D / "companies.json", {}) or {}).get("companies") or []}
    c = cos.get(code)
    if not c:
        print(f"{ind}/{code} 없음")
        return
    out = [f"# {c.get('name')} ({code}) · {ind} · 그룹 {c.get('group', '-')}", ""]
    A = c.get("annual") or {}
    if A:
        out += ["## 연간 실적(억원, 연결·DART)", "| 연도 | 매출 | 매출총이익률 | 영업이익 | 영업이익률 | 순이익 |", "|---|---|---|---|---|---|"]
        for y, v in sorted(A.items()):
            out.append(f"| {y} | {eok(v.get('rev'))} | {pct(v.get('gp'), v.get('rev'))} | {eok(v.get('op'))} | {pct(v.get('op'), v.get('rev'))} | {eok(v.get('ni'))} |")
        ys = [y for y, v in sorted(A.items()) if (v.get("rev") or 0) > 0]
        if len(ys) >= 2:
            a, b = A[ys[0]]["rev"], A[ys[-1]]["rev"]
            n = int(ys[-1]) - int(ys[0])
            out.append(f"\n매출 연평균 성장률 {ys[0]}→{ys[-1]}: {((b / a) ** (1 / n) - 1) * 100:.1f}% ({n}년 {b / a:.1f}배). 주의: 사업 중단·인수·회계 변경이 섞였는지 사업보고서로 확인.")
    Q = c.get("quarterly") or {}
    if Q:
        out += ["", "## 최근 8분기(억원)", "| 분기 | 매출 | 영업이익 | 영업이익률 | 순이익 |", "|---|---|---|---|---|"]
        for q, v in sorted(Q.items())[-8:]:
            out.append(f"| {q} | {eok(v.get('rev'))} | {eok(v.get('op'))} | {pct(v.get('op'), v.get('rev'))} | {eok(v.get('ni'))} |")
    V = ((jl(D / "valuation.json", {}) or {}).get("companies") or {}).get(code) or {}
    if V:
        t = V.get("ttm") or {}
        per = (V["mcap"] / t["ni"]) if V.get("mcap") and t.get("ni", 0) > 0 else None
        out += ["", f"## 시세: {V.get('price')}원 ({V.get('price_date')}), 시가총액 {eok(V.get('mcap'))}억원, 최근 4분기({t.get('period')}) 매출 {eok(t.get('rev'))}·영업이익 {eok(t.get('op'))}·순이익 {eok(t.get('ni'))}억원" + (f", PER {per:.1f}배" if per else "")]
    dil = ((jl(D / "dilution.json", {}) or {}).get("companies") or {}).get(code)
    if dil and dil.get("items"):
        out += ["", "## 희석 주식: " + "; ".join(f"{i.get('name')} {i.get('shares', 0):,.0f}주 @ {i.get('price')}" for i in dil["items"])]
    B = jl(ROOT / f"raw/causes/biz/{code}.json", {}) or {}
    if B:
        fy = max(B)
        b = B[fy]
        out += ["", f"## 최신 사업보고서({fy}) {b.get('u', '')}"]
        for k, n, lim in (("overview", "사업의 개요(부문별 매출·이익 비율 표 포함)", 6000), ("products", "주요 제품·서비스(품목별 매출·비중)", 3000),
                          ("materials", "원재료·생산능력·가동률·설비", 3500), ("sales", "매출 실적(내수·수출)·판매 전략", 4000)):
            if b.get(k):
                out += [f"### {n}", b[k][:lim].strip()]
        if len(B) > 1:
            out.append(f"(과거 보고서 연도: {', '.join(sorted(B)[:-1])} — raw/causes/biz/{code}.json 에서 사업 변화 비교 가능)")
    dp = ((jl(D / "deep.json", {}) or {}).get("companies") or {}).get(code) or {}
    if dp:
        out += ["", "## 대시보드 기존 분석(검증 필요)"]
        for k in ("products", "competition", "customers", "sourcing"):
            if dp.get(k):
                out.append(f"- {k}: {dp[k]}")
        ir = dp.get("ir") or {}
        if ir.get("summary"):
            out.append(f"- IR 요약: {ir['summary']}")
        for l in ir.get("latest") or []:
            out.append(f"  - IR 원문 {l.get('date')} {l.get('title')} {l.get('url')}")
        for n in (dp.get("news") or [])[:10]:
            out.append(f"- 뉴스 {n.get('date')} {n.get('src', '')} {n.get('title')} {n.get('url')}")
    R = jl(ROOT / f"docs/report/data/research/{code}.json", {}) or {}
    if R.get("items"):
        out += ["", "## 증권사 리포트 목록(본문 복사 금지, 요약·링크만)"]
        for r in R["items"][:15]:
            out.append(f"- {r.get('d')} {r.get('b')} 「{r.get('t')}」 {r.get('op', '')} 목표가 {r.get('tp', '')} — {r.get('lead', '')} {r.get('pdf', '')}")
    # 다른 예약 원고 작업이 이미 조사한 내용(12/26: 같은 회사를 따로 조사하지 않게 함께 씀)
    drv = jl(ROOT / f"config/drivers/{ind}/{code}.json")
    if drv:
        out += ["", "## 이익 동인 해설(config/drivers, 이미 조사됨)", f"- thesis: {drv.get('thesis', '')}", f"- now: {drv.get('now', '')}"]
        for ph in drv.get("phases") or []:
            out.append(f"- {ph.get('from')}~{ph.get('to')} {ph.get('title')}: {' → '.join(ph.get('chain') or [])} | 지속성: {ph.get('persist', '')}")
        for s_ in (drv.get("src") or [])[:8]:
            out.append(f"  - 출처 {s_.get('t')} {s_.get('u', '')}")
    yc = (jl(ROOT / f"config/year_causes/{ind}.json", {}) or {}).get(code)
    if yc:
        out += ["", "## 연도별 실적 급변 원인(config/year_causes, 이미 조사됨)"]
        for y, v in sorted((yc.items() if isinstance(yc, dict) else [])):
            if isinstance(v, dict):
                out.append(f"- {y}: {v.get('why', '')} {' / '.join(str(f) for f in (v.get('facts') or [])[:3])}")
    rep = jl(ROOT / f"config/report/{code}.json")
    if rep:
        out += ["", "## 기업분석 리포트 원고(config/report, 이미 조사됨)", json.dumps({k: rep.get(k) for k in ("founding", "subs", "consensus", "summary", "biz", "moat") if rep.get(k)}, ensure_ascii=False)[:3000]]
    dr = ((jl(D / "dart_reasons.json", {}) or {}).get("companies") or {}).get(code) or {}
    if dr.get("reasons"):
        out += ["", "## 회사가 DART에 쓴 실적 변동 사유"]
        for y, v in sorted(dr["reasons"].items())[-5:]:
            for z in v:
                out.append(f"- {y}: {z.get('why', '')} {z.get('u', '')}")
    dft = jl(ROOT / f"raw/biz_drafts/{code}.json")
    if dft:
        out += ["", "## 병합 안 된 예전 초안(raw/biz_drafts, 조사·출처를 초안으로 활용하고 깊이 기준으로 다시 씀)", json.dumps(dft, ensure_ascii=False)[:5000]]
    old = jl(ROOT / f"config/biz/{ind}/{code}.json")
    if old:
        out += ["", f"## 기존 biz 원고(asof {old.get('asof')}) — 깊이 기준(README) 미달 항목을 채워 다시 쓴다", json.dumps(old, ensure_ascii=False)[:4000]]
    print("\n".join(out))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
