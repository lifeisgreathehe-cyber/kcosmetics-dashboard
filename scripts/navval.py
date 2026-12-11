"""지주회사 적정가: NAV × (1 − 정상 지주 할인율). build_valuation.py가 업종 설정에 "nav_mode": true일 때만 부른다.

- NAV·현재 할인율·월말 할인율 이력은 holdings.py(scripts/holdco/nav.py)가 docs/holdco/data/holdings.json에 넣어 둔다.
- 정상 할인율: 회사별 설정(nav_disc) → 최근 5년 월말 할인율 중앙값(15~70%로 제한) → 그룹 기본값 → 45%.
  비관 = 최근 5년 할인율 상위 25%(더 깊은 할인), 낙관 = 하위 25%. 이력이 없으면 정상 ±10%p.
- 연결 이익으로 계산한 기존 적정가(dcf)는 'scenarios_earn'으로 남겨 두고, 화면·기대수익률에는 NAV 값을 쓴다.
  (연결 이익 = 자회사 이익의 지배 지분 몫이라 '이익으로 본 지주 가치'의 참고 값이에요.)
"""
import json
import os


def _load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def apply(out, cfg, root, dd):
    H = (_load(os.path.join(root, *dd, "holdings.json")).get("companies")) or {}
    gdef = cfg.get("nav_default_disc") or {}
    cc = cfg.get("companies") or {}
    for code, rec in out["companies"].items():
        nv = (H.get(code) or {}).get("nav")
        if not nv or not nv.get("nav") or nv["nav"] <= 0 or not rec.get("shares") or not rec.get("mcap_eff"):
            continue
        a = cc.get(code) or {}
        h = nv.get("hist") or {}
        if a.get("nav_disc") is not None:
            base, src = float(a["nav_disc"]), a.get("nav_disc_note", "회사별 판단")
        elif h.get("median5") is not None:
            base, src = min(70.0, max(15.0, h["median5"])), f"최근 {h['n5']}개월 월말 할인율 중앙값"
        else:
            base, src = float(gdef.get(rec.get("group"), gdef.get("_", 45.0))), "그룹 기본값(이력 수집 전)"
        if h.get("p25") is not None and a.get("nav_disc") is None:
            bear, bull = max(base, min(80.0, h["p75"])), min(base, max(5.0, h["p25"]))
        else:
            bear, bull = base + 10, max(0.0, base - 10)
        navm = nv["nav"] * 100   # 억원 → 백만원
        sc = {}
        for k, d in (("bear", bear), ("base", base), ("bull", bull)):
            v = navm * (1 - d / 100)
            sc[k] = {"disc": round(d, 1), "value": round(v), "per_share": round(v * 1e6 / rec["shares"]),
                     "upside": round((v / rec["mcap_eff"] - 1) * 100, 1), "g": None}
        disc_now = round((1 - rec["mcap_eff"] / navm) * 100, 1)
        rec["navval"] = {"nav": round(navm), "nav_ps": round(navm * 1e6 / rec["shares"]), "disc_now": disc_now,
                         "disc_norm": round(base, 1), "disc_src": src, "scenarios": sc, "complete": nv.get("complete"),
                         "note": a.get("nav_note", "")}
        if rec.get("dcf"):
            rec["dcf"]["scenarios_earn"] = rec["dcf"]["scenarios"]
            rec["dcf"]["scenarios"] = sc
            rec["dcf"]["method"] = "NAV"
