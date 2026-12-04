"""분기 실적 이상값 자동 보정 — update.py가 companies.json을 저장하기 직전에 부른다(모든 업종 공용).

1) 단위 오류: 한 분기만 천원·원 단위로 들어와 1,000배·1,000,000배 커진 경우(예: JW생명과학 2021Q2, 동성케미컬 2017Q2).
   그 해 연간 − 나머지 3개 분기 = 그 분기 값의 1/1,000(또는 1/1,000,000)이면 그 분기 전체를 나눠 바로잡는다.
2) Q4 계산 오류: Q4는 '연간 − 3분기 누적'으로 만든다. 연간을 다시 작성(중단영업 분류 등)하면 Q4 매출이 수억원으로
   찌그러진다(예: 일양약품 2023Q4, KT나스미디어 2024Q4). 1~3분기 매출이 고른데 Q4만 그 10% 미만이면
   Q4를 비워 둔다. 매출이 음수로 나온 Q4(1~3분기는 양수)도 같은 이유로 비운다(틀린 값으로 TTM·PER를 계산하지 않도록). 비운 내용은 rec["q_fixes"]에 남긴다.
표준 라이브러리만 사용.
"""
F = ("rev", "gp", "op", "ni")


def sanitize(rec):
    A, Q = rec.get("annual") or {}, rec.get("quarterly") or {}
    fixes = []
    for y, a in A.items():
        keys = [f"{y}Q{i}" for i in (1, 2, 3, 4)]
        if not all(k in Q and Q[k] for k in keys) or not a.get("rev"):
            continue
        # 1) 단위
        for k in keys:
            v = Q[k].get("rev")
            others = [Q[o].get("rev") for o in keys if o != k]
            if v is None or None in others:
                continue
            implied = a["rev"] - sum(others)
            if implied <= 0:
                continue
            for fac in (1_000, 1_000_000):
                if abs(v / implied / fac - 1) < 0.02:
                    Q[k] = {f: (round(Q[k][f] / fac) if Q[k].get(f) is not None else None) for f in F}
                    fixes.append(f"{k} 단위 오류(×{fac:,}) 보정")
                    break
        # 2) Q4 찌그러짐
        r = [Q[k].get("rev") for k in keys]
        if None in r[:3] or r[3] is None:
            continue
        lo, hi = min(r[:3]), max(r[:3])
        if (lo > 1000 and lo > 0.5 * hi and r[3] < 0.1 * lo) or (r[3] < 0 and lo > 0 and a["rev"] > 0):
            Q[keys[3]] = {f: None for f in F}
            fixes.append(f"{keys[3]} 비움(연간 재작성으로 '연간−3분기 누적' 계산이 어긋남)")
    if fixes:
        old = rec.get("q_fixes") or []
        rec["q_fixes"] = old + [x for x in fixes if x not in old]
    return fixes
