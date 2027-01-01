"""분기 실적 이상값 자동 보정 — update.py가 companies.json을 저장하기 직전에 부른다(모든 업종 공용).

1) 단위 오류: 한 분기만 천원·원 단위로 들어와 1,000배·1,000,000배 커진 경우(예: JW생명과학 2021Q2, 동성케미컬 2017Q2).
   그 해 연간 − 나머지 3개 분기 = 그 분기 값의 1/1,000(또는 1/1,000,000)이면 그 분기 전체를 나눠 바로잡는다.
2) Q4 계산 오류: Q4는 '연간 − 3분기 누적'으로 만든다. 연간을 다시 작성(중단영업 분류 등)하면 Q4 매출이 수억원으로
   찌그러진다(예: 일양약품 2023Q4, KT나스미디어 2024Q4). 1~3분기 매출이 고른데 Q4만 그 10% 미만이면
   Q4를 비워 둔다. 매출이 음수로 나온 Q4(1~3분기는 양수)도 같은 이유로 비운다(틀린 값으로 TTM·PER를 계산하지 않도록). 비운 내용은 rec["q_fixes"]에 남긴다.
0) 연간 단위 오류(1/2 추가): 어떤 해 연간만 천원·원 단위로 들어와 앞뒤 해의 1,000배·1,000,000배가 된 경우
   (네오크레마 2022, 대산F&B 2023, 소프트센 2022). 그 해 연간을 나누고, '연간−3분기 누적'으로 만든 Q4도 다시 계산한다.
   어느 해부터 끝까지 통째로 1/1,000이 된 경우(아남전자 2019~)는 최근 자기자본이 10억원도 안 될 때만
   최근 구간(연간·분기·재무상태표)을 1,000배 한다. 판단이 애매하면 고치지 않고 q_fixes에 '확인 필요'만 남긴다.
표준 라이브러리만 사용.
"""
import math
F = ("rev", "gp", "op", "ni")


def _fac(r):
    """r이 1,000·1,000,000 배(또는 그 역수)에 가까우면 그 배수(부호 포함 지수)를, 아니면 0."""
    if not r or r <= 0:
        return 0
    e = math.log10(r)
    for k in (3, 6, -3, -6):
        if abs(e - k) < 0.5:
            return k
    return 0


def _scale(d, fac):
    for f in F:
        if d.get(f) is not None:
            d[f] = round(d[f] * fac)


def annual_units(rec, fixes):
    A, Q = rec.get("annual") or {}, rec.get("quarterly") or {}
    ys = sorted(y for y in A if (A[y].get("rev") or 0) > 0)
    if len(ys) < 3:
        return
    rv = {y: A[y]["rev"] for y in ys}
    # 0-a) 한 해만 튀는 경우
    for i, y in enumerate(ys):
        nb = [rv[ys[j]] for j in (i - 1, i + 1) if 0 <= j < len(ys)]
        ks = {_fac(rv[y] / v) for v in nb}
        if len(ks) == 1 and (k := ks.pop()) > 0 and (len(nb) == 2 or i == len(ys) - 1 or i == 0):
            if len(nb) == 1:  # 양 끝 해는 그 옆 두 해가 서로 비슷할 때만
                j = 1 if i == 0 else len(ys) - 2
                jj = 2 if i == 0 else len(ys) - 3
                if _fac(rv[ys[j]] / rv[ys[jj]]) != 0:
                    continue
            _scale(A[y], 10 ** -k)
            rv[y] = A[y]["rev"]
            q = [Q.get(f"{y}Q{n}") for n in (1, 2, 3, 4)]
            if all(q) and q[3].get("rev") and _fac(q[3]["rev"] / max(1, q[0].get("rev") or 1)) == k:
                for f in F:
                    parts = [x.get(f) for x in q[:3]]
                    q[3][f] = A[y][f] - sum(parts) if A[y].get(f) is not None and None not in parts else None
            fixes.append(f"{y} 연간 단위 오류(×{10 ** k:,}) 보정")
    # 0-b) 어느 해부터 끝까지 1/1,000
    for i in range(1, len(ys)):
        k = _fac(rv[ys[i]] / rv[ys[i - 1]])
        if k != -3:
            continue
        tail = ys[i:]
        if any(_fac(rv[b] / rv[a]) for a, b in zip(tail, tail[1:])):
            break
        eq = (rec.get("bs") or {}).get("equity")
        if eq is not None and 0 < eq < 1000:
            for y in tail:
                _scale(A[y], 1000)
            for kq, d in Q.items():
                if kq[:4] >= tail[0]:
                    _scale(d, 1000)
            bs = rec["bs"]
            for f in ("equity", "cash", "st_fin", "debt"):
                if bs.get(f) is not None:
                    bs[f] = round(bs[f] * 1000)
            fixes.append(f"{tail[0]}~ 단위 오류(÷1,000으로 저장됨) ×1,000 보정")
        else:
            fixes.append(f"{tail[0]}~ 매출이 앞 해의 1/1,000 — 확인 필요")
        break


def sanitize(rec):
    A, Q = rec.get("annual") or {}, rec.get("quarterly") or {}
    fixes = []
    annual_units(rec, fixes)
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
