"""회사 프로필 화면 자료 합치기(네트워크 없음).

raw/profile/<코드>.json(scripts/profile/collect.py, OpenDART) + config/profile/<코드>.json(사람·Claude가 쓴 원고)
 → docs/report/data/prof/<코드>.json  (docs/shared/profile.js가 회사 화면에서 읽음)

원고(config/profile/<코드>.json) 키 — 모두 선택:
  onepage: {title, overview, outlook, opinion, asof}     한 장 요약의 개요·전망·투자의견(자동 문장보다 우선)
  history: [[연도(또는 'YYYY-MM'), 사건], ...]             연혁
  turns:   [{period, title, body}, ...]                    사업 중심 전환점
  founder: 문단, mgmt: 문단, governance: 문단               창업자·경영진·지배구조(뉴스 확인 후 출처와 함께)
  events:  [['YYYY-MM', 짧은 이름], ...]                    20년 주가 차트에 표시할 회사 사건
  mix:     {unit, src, cols:[이름...], years:{연도:[값...]}} 매출 구성 10년(사업보고서 '주요 제품 등의 현황')
  assets:  {invest_re_fv, invest_re_bv, year, src}          투자부동산 공정가치(주석) — 자동 수집이 못 찾을 때
  valueup: 문단                                             기업가치 제고 계획 이행 요약
  sources: [[이름, url], ...]
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RAW = ROOT / "raw" / "profile"
CFG = ROOT / "config" / "profile"
OUT = ROOT / "docs" / "report" / "data" / "prof"


def jl(p):
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    codes = {p.stem for p in RAW.glob("*.json")} | {p.stem for p in CFG.glob("*.json")}
    n = 0
    for code in sorted(codes):
        r = jl(RAW / f"{code}.json") or {}
        m = jl(CFG / f"{code}.json") or {}
        out = {k: r.get(k) for k in ("fetched", "company", "holders", "execs", "treasury", "valueup", "cf") if r.get(k)}
        if m:
            out["manual"] = m
        txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        p = OUT / f"{code}.json"
        if not p.exists() or p.read_text("utf-8") != txt:
            p.write_text(txt, "utf-8")
            n += 1
    print(f"[profile] {len(codes)}곳 중 {n}곳 갱신")


if __name__ == "__main__":
    main()
