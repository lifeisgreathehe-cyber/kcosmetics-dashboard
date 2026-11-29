"""리포트식 점검(rec.lens) — 모든 업종 대시보드 공용.

이엔에프테크놀로지 AI 기업분석 리포트(2026-11-26, 작성자 Zurini)를 역엔지니어링해서 우리 대시보드에 없던
도구만 골라 넣었다(/mnt/project-files/report/이엔에프_리포트_역엔지니어링.md, docs/report/METHOD.md).

  er5    5년 기대수익률(비관·기본·낙관) = ((5년 뒤 이익 × 종료 PER + 5년 누적 배당) ÷ 시가총액)^(1/5) − 1
         · 리포트와 다른 점(우리 쪽이 나은 부분 유지): 5년 뒤 이익은 TTM이나 회사 추정이 아니라 우리 정상 이익(E1,
           사이클·일회성 보정)에서 시나리오 성장률로 키운 값이다. 비관 이익은 '기본 × 60%' 고정 비율 대신
           막스 점검의 불황 이익(과거 두 번째로 나쁜 순이익률 × 추세 매출)을 쓴다.
         · 종료 PER은 리포트처럼 회사의 과거 연말 PER(절사평균)을 기준으로 기본 85%, 비관 70%, 낙관 120%.
           비관은 이익을 이미 불황 수준으로 낮췄으므로 PER을 리포트(7/9 = 78%)보다 과하게 깎지 않는다.
  shocks 과거 이익률 충격 사례: 분기 매출총이익률(없으면 영업이익률)이 고점에서 4%p 이상 떨어진 구간,
         바닥, 원래 수준(고점 −1%p) 회복까지 걸린 분기 수 + 지금 진행 중인 하락
  bridge 연도별 영업이익 변화 = 물량 효과(매출 변화 × 전년 이익률) + 이익률 효과(올해 매출 × 이익률 변화)
  sens   다음 해 영업이익 민감도(매출 증가율 4단계 × 매출총이익률 ±1%p, 판관비는 고정비처럼 3%+성장 일부)
  peers  같은 그룹 동종 비교(시가총액·매출·영업이익률·순이익·ROE·PER) + ROE 대비 PER 할인 여부
  plan   투자 방법: 나눠 사기 시작할 가격(기본 기대수익률이 할인율 r 이상이 되는 가격), 비중 확대 가격(안전마진 매수가),
         비중 축소 가격(낙관 적정가 또는 낙관 종료 PER 도달)

적정주가(dcf)·막스 점검(marks)은 바꾸지 않는다. 보여 주는 쪽은 docs/shared/lens.js.
"""
import json, os, statistics as st

NC_YIELD = 0.02  # build_valuation.NC_YIELD와 같은 값(순현금 이자분을 정상 이익에서 뺀다)


def _yend_price(series, y):
    if not series:
        return None
    m = dict(zip(series.get("months") or [], series.get("close") or []))
    return m.get(f"{y}-12")


def _trim_mean(xs):
    xs = sorted(xs)
    if len(xs) >= 5:
        xs = xs[1:-1]
    return st.mean(xs) if xs else None


def _shocks(Q):
    ks = [k for k in sorted(Q) if (Q[k].get("rev") or 0) > 0]
    use_gp = sum(1 for k in ks if Q[k].get("gp") is not None) >= max(4, len(ks) - 1)
    f = "gp" if use_gp else "op"
    ser = [(k, Q[k][f] / Q[k]["rev"] * 100) for k in ks if Q[k].get(f) is not None]
    out, i = [], 0
    while i < len(ser) - 1:
        # 고점(직전 4개 분기 최고)에서 4%p 이상 떨어지는 구간 찾기
        # 기준 수준 = 그 분기까지 4개 분기 중앙값(한 분기 튀는 값에 끌려가지 않게)
        k0 = ser[i][0]
        m0 = min(ser[i][1], st.median([v for _, v in ser[max(0, i - 3):i + 1]]))
        j, tr, trk = i + 1, m0, None
        while j < len(ser) and ser[j][1] < m0 - 1:
            if ser[j][1] < tr:
                tr, trk = ser[j][1], ser[j][0]
            j += 1
        if trk and m0 - tr >= 4 and (j - i) >= 2:
            rec = ser[j][0] if j < len(ser) else None
            out.append({"start": k0, "start_m": round(m0, 1), "trough": trk, "trough_m": round(tr, 1),
                        "drop": round(m0 - tr, 1), "recovered": rec, "quarters": (j - i) if rec else None,
                        "ongoing": rec is None, "path": [[k, round(v, 1)] for k, v in ser[i:min(j + 1, len(ser))]]})
            i = j
        else:
            i += 1
    # 겹치는 작은 구간은 가장 큰 하락만 남긴다
    done = [s for s in out if not s["ongoing"]]
    q_med = st.median([s["quarters"] for s in done]) if done else None
    last = ser[-1] if ser else None
    peak4 = max(v for _, v in ser[-5:-1]) if len(ser) >= 5 else None
    now = None
    if last and peak4 is not None and peak4 - last[1] >= 2:
        now = {"q": last[0], "m": round(last[1], 1), "peak": round(peak4, 1), "gap": round(peak4 - last[1], 1)}
    return {"basis": "매출총이익률" if use_gp else "영업이익률", "list": out[-4:], "q_median": q_med, "now": now}


def _bridge(A, ys):
    rows = []
    for a, b in zip(ys[-6:], ys[-5:]):
        pa, pb = A[a], A[b]
        if not pa.get("rev") or not pb.get("rev") or pa.get("op") is None or pb.get("op") is None:
            continue
        ma, mb = pa["op"] / pa["rev"], pb["op"] / pb["rev"]
        vol = (pb["rev"] - pa["rev"]) * ma
        mar = pb["rev"] * (mb - ma)
        d = pb["op"] - pa["op"]
        main = "물량(매출)" if abs(vol) >= abs(mar) else "이익률"
        rows.append({"y": b, "d_op": round(d), "vol": round(vol), "margin": round(mar), "rev_g": round((pb["rev"] / pa["rev"] - 1) * 100, 1),
                     "opm": round(mb * 100, 1), "opm_prev": round(ma * 100, 1), "main": main})
    return rows


def _sens(A, ys, t, rec):
    if not ys:
        return None
    a = A[ys[-1]]
    base_rev = (t or {}).get("rev") or a.get("rev")
    if not base_rev:
        return None
    g0 = ((rec.get("hist") or {}).get("trend_g") or 5) / 100
    g0 = max(-0.05, min(0.2, g0))
    gs = [g0 - 0.10, g0 - 0.05, g0, g0 + 0.05]
    if a.get("gp") is not None and a.get("rev"):
        gm = st.mean([A[y]["gp"] / A[y]["rev"] for y in ys[-3:] if A[y].get("gp") is not None])
        sga = a["gp"] - a["op"]
        sga1 = sga * (base_rev / a["rev"]) * (1 + max(0.02, 0.6 * g0 + 0.03)) if sga > 0 else 0
        ms = [gm - 0.01, gm, gm + 0.01]
        grid = [[round(base_rev * (1 + g) * m - sga1) for m in ms] for g in gs]
        return {"kind": "gpm", "gs": [round(g * 100, 1) for g in gs], "ms": [round(m * 100, 1) for m in ms], "grid": grid,
                "base_rev": round(base_rev), "sga": round(sga1)}
    om = st.mean([A[y]["op"] / A[y]["rev"] for y in ys[-3:] if A[y].get("op") is not None and A[y].get("rev")])
    ms = [om - 0.01, om, om + 0.01]
    grid = [[round(base_rev * (1 + g) * m) for m in ms] for g in gs]
    return {"kind": "opm", "gs": [round(g * 100, 1) for g in gs], "ms": [round(m * 100, 1) for m in ms], "grid": grid, "base_rev": round(base_rev)}


def apply(cos, out, cfg, root, dd):
    by = {c["code"]: c for c in cos.get("companies", [])}
    shp = os.path.join(root, *dd, "stock_hist.json")
    sh = json.load(open(shp, encoding="utf-8")).get("series", {}) if os.path.exists(shp) else {}
    recs = out["companies"]
    # 업종 그룹별 PER 중앙값(과거 PER 자료가 부족한 회사의 기본값)
    grp_per = {}
    for code, rec in recs.items():
        if rec.get("per") and 2 < rec["per"] < 60:
            grp_per.setdefault(rec.get("group"), []).append(rec["per"])
    grp_per = {g: st.median(v) for g, v in grp_per.items() if v}
    for code, rec in recs.items():
        try:
            _one(code, rec, by.get(code) or {}, sh.get(code), recs, grp_per)
        except Exception as e:  # noqa: BLE001  한 회사 오류가 전체를 막지 않게
            print("lens 실패", code, e)


def _one(code, rec, co, series, recs, grp_per):
    d = rec.get("dcf") or {}
    mk = rec.get("marks") or {}
    price, shares = rec.get("price"), rec.get("shares")
    mcap = rec.get("mcap_eff") or rec.get("mcap")
    A = co.get("annual") or {}
    ys = [y for y in sorted(A) if (A[y].get("rev") or 0) > 0 and A[y].get("ni") is not None][-10:]
    L = {}
    # ---------- 과거 연말 PER ----------
    hp = []
    if shares:
        for y in ys:
            p = _yend_price(series, y)
            ni = A[y]["ni"]
            if p and ni and ni > 0:
                per = p * shares / 1e6 / ni
                if 2 < per < 60:
                    hp.append((y, round(per, 1)))
    tm = _trim_mean([p for _, p in hp]) if len(hp) >= 4 else None
    per_src = "과거 연말 PER" if tm else "동종 그룹 현재 PER 중앙값"
    if not tm:
        tm = grp_per.get(rec.get("group")) or 10
    # ---------- 5년 기대수익률 (적정가 모델과 하나로 통일, 2026-11-29) ----------
    # 예전 방식(리포트 그대로): 5년 뒤 이익 × (과거 PER × 85%) + 5년 배당. 적정가(DCF)와 가정이 세 군데서 달라
    # 같은 회사인데 '괴리율'과 '기대수익률'이 서로 다른 말을 했다. 두 쪽을 비교해 더 합리적인 쪽만 골랐다.
    #  ① 5년간 현금: 배당만(리포트) → 주주 몫 현금 전부(이익 × 현금전환율 c, 적정가 모델과 같음).
    #     배당하지 않고 남긴 현금도 빚을 갚거나 쌓여 주주 것이 된다. 배당만 세면 배당성향 낮은 회사가 이유 없이 불리하다.
    #  ② 5년 뒤 팔 가격: 과거 PER × 85%(리포트) → 5년 뒤 시점의 적정가(같은 이익 경로·할인율·전환율로 계산).
    #     과거 PER은 '그해 보고 이익' 기준이라 이익이 일시적으로 꺼진 해에 PER이 튀는데(CJ제일제당 2024년 26.6배),
    #     그 배수를 정상 이익에 곱하면 기준이 섞인다. 85%라는 할인도 근거가 없다.
    #     단, 시장 현실은 리포트 쪽이 옳다 → 적정가가 가정하는 PER이 과거 시장 PER(절사평균)보다 높으면 과거 평균으로 낮춘다.
    #     '시장이 예전에 준 적 없는 배수로 팔 수 있다'고 기대하지 않는다.
    #  ③ 비관: 적정가 모델의 비관(성장 0%)에는 불황이 없다 → 리포트 쪽 생각(비관엔 불황)을 살려,
    #     5년 안에 불황 경로가 없으면 '팔 때 막 불황이 시작돼 3년 간다'(막스 점검과 같은 불황 이익)로 5년 뒤 가치를 깎는다.
    # 이 셋을 빼면 기대수익률 = (1 + 할인율) × (적정가 ÷ 주가)^(1/5) − 1 이 정확히 성립해서, 괴리율과 같은 말을 한다.
    E1 = d.get("E1")
    S = d.get("scenarios") or {}
    if E1 and E1 > 0 and mcap and price and S and shares:
        r = d.get("r") or 10
        rr, c = r / 100, d.get("c") or 0.7
        nc_add = d.get("net_cash_added") or 0
        E_op = E1 - nc_add * NC_YIELD
        dps = ((rec.get("metrics") or {}).get("dps") or 0)
        div0 = dps * shares / 1e6
        ttm_ni = (rec.get("ttm") or {}).get("ni")
        pay = min(1, div0 / ttm_ni) if ttm_ni and ttm_ni > 0 else min(1, div0 / E1)
        pipe = bool(rec.get("rnpv"))  # 신약 파이프라인 가치(rNPV)가 적정가에 들어 있으면 이익 × PER로 나타낼 수 없어요
        cap_per = tm if per_src == "과거 연말 PER" and not pipe else None  # 동종 그룹 PER은 상한으로 쓰기엔 근거가 약해요
        stress = mk.get("stress") or {}
        E_tr = stress.get("E")
        sc = {}
        for k in ("bear", "base", "bull"):
            s = S.get(k) or {}
            g = (s.get("g") or 0) / 100
            V0 = s.get("value") or 0
            path = ((d.get("cycle") or {}).get("ni_paths") or {}).get(k) or []
            cf, exc = [], 0.0
            for t in range(1, 6):
                ex = (path[t - 1] - E1) if t <= len(path) else 0
                exc += ex * c
                cf.append((E_op * (1 + g) ** (t - 1) + ex) * c)
            fv = sum(x * (1 + rr) ** (5 - t) for t, x in enumerate(cf, 1))  # 받은 현금은 할인율로 다시 굴린다
            ET = E1 * (1 + g) ** 4                                         # 5년 뒤 정상 이익
            V5 = max(V0 * (1 + rr) ** 5 - fv, 0)                            # 5년 뒤 시점의 적정가(같은 모델)
            per_fv = (V5 - nc_add) / ET if ET > 0 and not pipe else None
            capped, how = False, ""
            if cap_per and per_fv and per_fv > cap_per:
                V5, capped = ET * cap_per + nc_add, True
            dip = any(x < E1 * 0.9 for x in path[:5])
            st_cut = 0
            if k == "bear" and not dip and E_tr is not None and E_tr < ET:
                gap_y = (ET - max(E_tr, 0)) * c + max(-E_tr, 0)
                st_cut = sum(gap_y / (1 + rr) ** t for t in range(1, 4))
                V5 = max(V5 - st_cut, 0)
                how = "불황 " + (stress.get("how") or "")
            tot = V5 + fv
            ret = (tot / mcap) ** 0.2 - 1 if tot > 0 else -1
            ret_fv = (1 + rr) * (max(V0, 1) / mcap) ** 0.2 - 1                # 적정가 괴리율만으로 본 값(상한·불황 전)
            # 참고: 예전 리포트식(과거 PER × 85%, 배당만) — 무엇이 달라졌는지 보여 주기용
            pb_old = max(5, min(25, round(tm * 0.85 * 2) / 2))
            pk_old = {"bear": max(4, round(pb_old * 0.7 * 2) / 2), "base": pb_old, "bull": min(30, round(pb_old * 1.2 * 2) / 2)}[k]
            cum_old = sum(pay * (E1 + (ET - E1) * (t - 1) / 4) for t in range(1, 6))
            if div0 and k != "bear":
                cum_old = max(cum_old, div0 * 5)
            v_old = ET * pk_old + exc + nc_add + cum_old
            sc[k] = {"E_T": round(ET), "E1": E1, "g": round(g * 100, 1), "V0": round(V0), "up": s.get("upside"),
                     "per": round((V5 - nc_add) / ET, 1) if ET > 0 and not pipe else None, "pipeline": pipe, "per_fv": round(per_fv, 1) if per_fv else None,
                     "capped": capped, "stress": st_cut > 0, "stress_cut": round(st_cut), "how": how,
                     "excess": round(exc), "nc": round(nc_add), "value": round(V5), "cash": round(sum(cf)), "cash_fv": round(fv),
                     "div": round(cum_old), "value_ps": round(V5 * 1e6 / shares), "cash_ps": round(fv * 1e6 / shares),
                     "div_ps": round(cum_old * 1e6 / shares),
                     "ret": round(ret * 100, 1), "ret_fv": round(ret_fv * 100, 1),
                     "ret_old": round(((v_old / mcap) ** 0.2 - 1) * 100, 1) if v_old > 0 else -100.0}
        w = mk.get("weights") or {"bear": 0.25, "base": 0.5, "bull": 0.25}
        wret = sum(w.get(k, 0) * sc[k]["ret"] for k in sc)
        base, bull = sc["base"], sc["bull"]
        # 나눠 사기 시작 = 기본 시나리오로 할인율만큼 버는 가격(상한이 없으면 기준 적정가와 같다)
        p_r = (base["value"] + base["cash_fv"]) / (1 + rr) ** 5 * 1e6 / shares
        # 비중 축소 = 낙관 시나리오로도 할인율밖에 못 버는 가격
        cut = (bull["value"] + bull["cash_fv"]) / (1 + rr) ** 5 * 1e6 / shares
        if cut < p_r * 1.1:
            cut = p_r * 1.3
        L["er5"] = {"years": 5, "method": "unified-2026-11-29", "per_hist": hp, "per_mean": round(tm, 1), "per_src": per_src,
                    "cap_per": round(cap_per, 1) if cap_per else None, "c": c, "payout": round(pay * 100, 1),
                    "sc": sc, "weighted": round(wret, 1), "weights": w, "r": r}
        L["plan"] = {"start_ps": round(p_r), "add_ps": mk.get("buy_ps"), "trim_ps": round(cut), "price": price,
                     "zone": ("매수 구간(안전마진 확보)" if mk.get("buy_ps") and price <= mk["buy_ps"] else
                              "나눠 사기 구간" if price <= p_r else
                              "비중 축소 구간" if price >= cut else "보유·관찰 구간")}
    # ---------- 이익률 충격 사례 ----------
    Q = co.get("quarterly") or {}
    if len(Q) >= 6:
        L["shocks"] = _shocks(Q)
    # ---------- 영업이익 변화 분해 ----------
    if len(ys) >= 3:
        L["bridge"] = _bridge(A, ys)
    # ---------- 민감도 ----------
    s = _sens(A, ys, rec.get("ttm"), rec)
    if s:
        L["sens"] = s
    # ---------- 동종 비교 ----------
    grp = rec.get("group")
    peers = []
    for c2, r2 in recs.items():
        if r2.get("group") != grp or not r2.get("mcap"):
            continue
        t2 = r2.get("ttm") or {}
        peers.append({"code": c2, "name": r2.get("name"), "self": c2 == code, "mcap": r2.get("mcap"),
                      "rev": t2.get("rev"), "opm": round(t2["op"] / t2["rev"] * 100, 1) if t2.get("rev") and t2.get("op") is not None else None,
                      "ni": t2.get("ni"), "roe": r2.get("roe"), "per": r2.get("per"), "pbr": r2.get("pbr")})
    if len(peers) >= 3:
        peers.sort(key=lambda x: -(x["mcap"] or 0))
        me = next((p for p in peers if p["self"]), None)
        if not me:
            peers = []
    if len(peers) >= 3:
        top = [p for p in peers if not p["self"]][:6]
        roes = [p["roe"] for p in peers if p["roe"] is not None]
        pers = [p["per"] for p in peers if p["per"] and p["per"] > 0]
        mr, mp = (st.median(roes) if roes else None), (st.median(pers) if pers else None)
        om = [p["opm"] for p in peers if p["opm"] is not None]
        mo = st.median(om) if om else None
        L["peers"] = {"group": grp, "n": len(peers), "rows": sorted(top + [me], key=lambda x: -(x["mcap"] or 0)),
                      "med_roe": round(mr, 1) if mr is not None else None, "med_per": round(mp, 1) if mp else None,
                      "med_opm": round(mo, 1) if mo is not None else None}
    if L:
        rec["lens"] = L
