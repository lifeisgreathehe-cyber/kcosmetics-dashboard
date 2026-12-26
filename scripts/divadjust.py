"""주식수 기준이 바뀐 회사(액면분할·병합·무상증자)의 과거 주당배당금을 '지금 주식 1주' 기준으로 맞춘다.

왜 필요한가: OpenDART '배당에 관한 사항'의 주당배당금은 그 해 주식 기준 금액이다. 미원화학은 2026-02-05 1,000원→100원
(10:1) 주식분할을 결정해 2025년 주당 4,500원이 지금 주식으로는 450원인데, 그대로 현재가 12,800원으로 나누면 배당수익률이
35%로 나왔다(12/26 채진 지적).

판단 방법 (사업연도마다, 공시 숫자만으로):
  1) 주가 배율  f_px = (주당배당금 ÷ 공시 배당수익률 = 그해 실제 주가) ÷ (그해 12월 말 수정주가)
     수정주가는 분할·병합·무상증자만큼 과거 주가를 고쳐 둔 값이라, 둘의 비율이 바로 그 뒤 주식수 변경 배율이다.
     현금 유상증자는 주가 배율을 거의 바꾸지 않는다 → 보정하지 않는다.
  2) 주식수 배율 f_sh = 지금 유통 보통주 ÷ (그해 배당금 총액 ÷ 주당배당금)
     유상증자·자사주 소각에도 움직이므로 단독으로는 쓰지 않고, 1)을 확인하는 데만 쓴다.
  채택: f_px가 1.45배 이상(또는 0.69배 이하)이고 f_sh와 25% 안에서 맞을 때. 그보다 작은 변경(무상증자 0.1주 배정 등)은
        연말 주가와 공시 평균주가 차이·유상증자·자사주 소각과 구분되지 않아 보정하지 않는다. 2·2.5·5·10배처럼 흔한 배율에 6% 안이면 그 배율로 맞춘다.
  공시 배당수익률이 0.1%처럼 거칠게 적힌 해는 그 자릿수 오차만큼 기준을 넓힌다. 이어진 연도들은 한 사건 사이라
  배율이 같아야 하므로 중앙값으로 묶고, 판단을 못 한 해는 앞뒤 해 배율로 채운다. 더 오래된 해가 '변화 없음'인데
  뒤의 한 해만 튀는 값은 공시 오기로 보고 보정하지 않는다.
결과: years[y]["dps"]는 보정값, "dps_raw"는 공시 원래 금액, "adj"는 나눈 배율. 배당금 총액·배당성향·공시 배당수익률은
      주식수와 무관하므로 그대로 둔다.
표준 라이브러리만 사용.
"""
import math

NICE = [100, 50, 25, 20, 10, 5, 4, 3, 2.5, 2, 1.5]
NICE = NICE + [1 / x for x in NICE]


def _snap(f, err=0.0, f_sh=None):
    """흔한 배율(2·5·10배 등)에 가까우면 그 배율. 공시 배당수익률이 0.1%처럼 거칠게 적혀 주가 배율 오차(err)가 크면
    주식수 배율도 40% 안에서 같은 배율을 가리킬 때 그 배율로 맞춘다(남양유업 10:1 분할 전 연도들)."""
    for n in NICE:
        if abs(math.log(f / n)) < 0.06 + err and (err < 0.02 or (f_sh and abs(math.log(f_sh / n)) < math.log(1.4))):
            return round(n, 6)
    return round(f, 3)


def _err(yl):
    """공시 배당수익률을 적은 자릿수에서 오는 상대 오차(반올림 반 칸 ÷ 값)."""
    t = repr(float(yl))
    dec = len(t.split(".")[1].rstrip("0")) if "." in t else 0
    return 0.5 * 10 ** -dec / yl if yl else 1.0


def _dec_close(px, y):
    if not px or not px.get("months"):
        return None
    m, c = px["months"], px["close"]
    key = f"{y}-12"
    if key in m:
        v = c[m.index(key)]
        return v if v and v > 0 else None
    return None


def factors(years, px, cur_shares):
    """years: {연도: {dps, yield, total}} → {연도: 배율} (배율 1은 빼고), 근거 {연도: (f_px, f_sh)}"""
    est, why = {}, {}
    ys = sorted(years)
    for y in ys:
        d = years[y] or {}
        dps, yl, tot = d.get("dps"), d.get("yield"), d.get("total")
        if not dps or dps <= 0:
            continue
        f_sh = cur_shares / (tot * 1e6 / dps) if cur_shares and tot and tot > 0 else None
        pa = _dec_close(px, y)
        f_px = (dps / yl * 100) / pa if yl and yl > 0 and pa else None
        why[y] = (round(f_px, 3) if f_px else None, round(f_sh, 3) if f_sh else None)
        if f_px:
            lf = abs(math.log(f_px))
            err = _err(yl)
            gap = abs(math.log(f_px / f_sh)) if f_sh else None
            if lf >= math.log(1.45) and gap is not None and gap < math.log(1.25) + err:
                est[y] = _snap(f_px, err, f_sh)   # 분할·병합·큰 무상증자: 두 배율이 25%(+공시 자릿수 오차) 안에서 맞으면
            elif lf < math.log(1.45):
                est[y] = 1.0                  # 1.45배 미만은 보정 안 함: 연말 주가와 공시 평균주가 차이·유상증자·자사주 소각과
                                              # 구분이 안 된다(12/26 점검: 1.1~1.3배 후보 대부분이 LG생활건강·SK하이닉스처럼 실제 변경 없음)
    # 같은 사건 사이의 연도들은 배율이 같아야 한다: 이어진 연도끼리 35% 안이면 한 묶음으로 보고 중앙값을 쓴다.
    # 묶음이 2년 이상이면 흔한 배율에 20% 안일 때 그 배율로 맞춘다(연말 주가·자사주로 해마다 흔들리는 값 정리).
    ys_e = [y for y in ys if y in est]
    groups, cur = [], []
    for y in ys_e:
        if cur and est[y] != 1.0 and est[cur[-1]] != 1.0 and abs(math.log(est[y] / sorted(est[z] for z in cur)[len(cur) // 2])) < math.log(1.35):
            cur.append(y)
        else:
            if cur:
                groups.append(cur)
            cur = [y]
    if cur:
        groups.append(cur)
    for g in groups:
        if len(g) < 2 or est[g[0]] == 1.0:
            continue
        vals = sorted(est[y] for y in g)
        med = vals[len(vals) // 2] if len(vals) % 2 else math.sqrt(vals[len(vals) // 2 - 1] * vals[len(vals) // 2])
        n = min(NICE, key=lambda x: abs(math.log(med / x)))
        f = round(n, 6) if abs(math.log(med / n)) < math.log(1.2) else round(med, 3)
        for y in g:
            est[y] = f
    # 판단을 못 한 해(공시 배당수익률이 없거나 두 배율이 어긋남): 앞뒤 해 배율이 같으면(사이에 낀 해) 그 배율,
    # 가장 오래된 쪽 끝이면 다음 해 배율과 대략 맞을 때 그 배율을 쓴다.
    for i, y in enumerate(ys):
        if y in est or y not in why:
            continue
        prv = next((est[z] for z in reversed(ys[:i]) if z in est), None)
        nxt = next((est[z] for z in ys[i + 1:] if z in est), None)
        fp, fs = why[y]
        near = prv or nxt
        if near and near != 1.0 and fp and abs(math.log(fp / near)) < math.log(1.1):
            est[y] = near         # 주가 배율이 이웃 해 배율과 10% 안(주식수 배율이 자사주 소각 등으로 어긋난 해)
        elif nxt and nxt != 1.0 and prv == nxt:
            est[y] = nxt          # 같은 배율 두 해 사이에 낀 해
        elif nxt and nxt != 1.0 and prv is None and (
                (fp and abs(math.log(fp / nxt)) < math.log(1.5)) or (fs and abs(math.log(fs / nxt)) < math.log(1.6))):
            est[y] = nxt          # 가장 오래된 쪽 끝: 주가 배율 50% 또는 주식수 배율 60% 안
    # 시간 순서 점검: 오래된 해의 배율은 그 뒤 모든 사건을 담는다. 더 오래된 해가 '변화 없음(1)'으로 측정됐는데
    # 그 뒤 해 하나만 배율이 있거나 흔치 않은 배율이면(블루콤 2021년 36배처럼 공시 오기) 보정하지 않는다.
    # 두 해 넘게 같은 배율이 이어지면 실제 사건으로 본다(앞선 해의 '1'이 오히려 공시 반올림 탓일 수 있음).
    for i, y in enumerate(ys):
        f = est.get(y, 1.0)
        if f == 1.0 or not any(est.get(z) == 1.0 for z in ys[:i]):
            continue
        same = sum(1 for z in ys if est.get(z) == f)
        if same < 2 or f not in [round(n, 6) for n in NICE]:
            est[y] = 1.0
    return {y: f for y, f in est.items() if f != 1.0}, why


def apply(years, fac):
    """years를 제자리에서 고친다. 이미 보정한 값이면 dps_raw 기준으로 다시 계산."""
    for y, d in years.items():
        if not isinstance(d, dict):
            continue
        raw = d.get("dps_raw", d.get("dps"))
        f = fac.get(y)
        if f and raw is not None:
            d["dps_raw"], d["adj"] = raw, f
            v = raw / f
            d["dps"] = int(round(v)) if abs(v - round(v)) < 1e-6 else round(v, 2)
        elif "dps_raw" in d:
            d["dps"] = d.pop("dps_raw")
            d.pop("adj", None)
    return years


def describe(fac):
    """화면에 남길 한 줄 설명."""
    if not fac:
        return None
    by = {}
    for y, f in sorted(fac.items()):
        by.setdefault(f, []).append(y)
    parts = []
    for f, ys in by.items():
        r = f"{f:.3g}분의 1" if f >= 1 else f"{1 / f:.3g}배"
        parts.append(f"{ys[0]}~{ys[-1]}년 금액을 {r}로" if len(ys) > 1 else f"{ys[0]}년 금액을 {r}로")
    return "주식수 변경(분할·병합·무상증자) 보정: " + ", ".join(parts) + " 고쳐 지금 주식 1주 기준으로 표시"


def warn_yield(years, price):
    """최근 해 주당배당금 ÷ 현재가가 비정상이면 이유 문자열. 화면은 이 경우 현재가 기준 수익률을 숨기고 경고를 띄운다.
    기준: 15% 초과, 또는 공시 배당수익률의 3배를 넘고 8% 초과(주식수 변경을 못 잡았거나 일회성 특별배당일 가능성)."""
    if not years or not price or price <= 0:
        return None
    y = max(years)
    d = years[y] or {}
    dps, yl = d.get("dps"), d.get("yield")
    if not dps:
        return None
    cur = dps / price * 100
    if cur > 15 or (cur > 8 and yl and cur > 3 * yl):
        return (f"{y}년 주당배당금 {dps:,g}원 ÷ 현재가 {price:,.0f}원 = {cur:.1f}%로 이례적으로 높음"
                + (f"(공시 배당수익률 {yl:g}%)" if yl else "") + ". 특별배당·주가 급락·주식수 변경 여부 확인 필요")
    return None


def extend(fac, years):
    """adjust.json 배율(최근 10년)을 더 오래된 해까지 넓힌다: 가장 오래된 보정 해보다 앞선 해는 그 배율을 그대로 쓴다
    (그 뒤 사건을 모두 담으므로). 리포트 데이터(raw/report, 2014년부터)용."""
    if not fac:
        return {}
    out = dict(fac)
    first = min(fac)
    for y in years:
        if y < first:
            out[y] = fac[first]
    return out


def load_adjust(root):
    """raw/dividends/adjust.json → {코드: {연도: 배율}} (없으면 빈 dict)."""
    import json
    try:
        return json.loads((root / "raw" / "dividends" / "adjust.json").read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}
