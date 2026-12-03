"""적자·계산 보류 기업의 대체 적정가(rec["alt"]) — 회복 확률 가중 자산가치.

기본 모델(build_valuation의 dcf)은 '정상 순이익 E1 > 0'일 때만 계산돼요. 적자가 이어지거나 사람이 '계산 보류(skip)'를
걸어 둔 회사는 표의 적정주가·괴리율이 '–'로 비어 있었어요(2026-11-29 채진 요청). 이 모듈은 그런 회사에만 적정가를 내요.
dcf·marks·lens·checks 값은 건드리지 않아요(그 회사들은 원래 dcf가 없음).

왜 순이익이 아니라 '세후 영업이익 ÷ 자본비용(WACC)'인가
  적자 회사는 대개 차입이 많아요. 순이익(이자 차감 후)을 자기자본비용으로 할인하면 이자를 한 번 빼고,
  차입금을 또 빼게 돼요. 그래서 영업자산 전체의 가치(사업가치 = 세후 영업이익 ÷ WACC)를 먼저 구하고
  순차입금을 한 번만 빼요. 성장은 넣지 않아요(적자 회사에 성장 가정은 보수적으로 0).

두 갈래 가치
  V_fail(회복 실패 = 청산가치): 현금·단기금융상품 100%, 차입금 100% 상환, 나머지 순영업자산(자기자본 − 순현금)은
    h(기본 50%)만 회수한다고 봐요(채권·재고 70~80%, 유형자산 40~60% 회수의 대략적 평균). 0 미만이면 0(유한책임).
  V_rec(정상 수익력 회복): 지난 10년 중 영업 흑자였던 해의 영업이익률 중앙값('이 회사가 정상일 때 버는 이익률')
    × 지금 매출 × (1−세율 22%) ÷ WACC + 순현금. 회복까지 n년(사이클 위치: 바닥권 2·하강기 3·투자기 3·회복기 1·중립 1)이
    걸린다고 보고 그만큼 할인하고, 그동안 이어지는 적자(최근 4개 분기 순손실이 회복 시점까지 줄어드는 경로)를 빼요.
회복 확률 p
  지난 10년 중 영업 흑자였던 해의 비율(이 회사의 실제 기록)을 0.1~0.8로 묶어 써요. 업황·구조 판단으로 바꿔야 하면
  회사 설정 alt.p와 alt.p_note로 덮어써요.
시나리오
  비관 = V_fail, 기준 = p × V_rec + (1−p) × V_fail, 낙관 = max(V_rec, V_fail).
  아직 매출이 없는 신사업(유리기판·황화리튬 등)은 alt.options(rnpv.py의 pipeline과 같은 형식, 억원)로 위험조정 가치를
  각 시나리오에 더해요(비관·낙관은 rnpv의 SCEN 배수).

회사 설정(config/<업종>/valuation.json companies.<code>.alt, 금액은 억원):
  method: "merged"|"none"(계산하지 않고 note만), p, p_note, years, rd(차입금리), h, h_note, nav_adj(토지 재평가 차익 등), nav_note,
  liq_add(상장 자회사 지분 등 시가로 팔 수 있는 자산의 '시가 − 장부가 × h', 억원), liq_note,
  nopat_rec(회복 시 세후 영업이익), nopat_note, options[], note
"""
import datetime
import statistics as st

YEARS_BY_POS = {"바닥권": 2, "하강기": 3, "회복기": 1, "중립": 1, "투자기": 3, "확장": 1, "호황 정점권": 1, "상승기": 1}
TAX = 0.22
H_DEFAULT = 0.5
RD_DEFAULT = 5.0   # 차입금리(세전 %). 국내 BBB~A급 회사채·은행 차입 수준
H_SCEN = {"bear": -0.1, "base": 0.0, "bull": 0.2}  # 청산 회수율: 비관 40%·기준 50%·낙관 70%


def apply(cos, out, cfg, core_ttm, root):
    import sys, os
    sys.path.insert(0, os.path.join(root, "scripts"))
    import rnpv
    dft = cfg.get("default") or {}
    ccfg = cfg.get("companies") or {}
    by = {c["code"]: c for c in cos.get("companies", [])}
    # 같은 회사가 여러 대시보드에 있으면(예: 대성산업 = 화학·에너지) 어느 업종 설정에 적은 alt 판단이든 함께 써요
    import glob, json
    shared = {}
    for f in sorted(glob.glob(os.path.join(root, "config", "*", "valuation.json"))) + [os.path.join(root, "config", "valuation.json")]:
        try:
            for k, v in ((json.load(open(f, encoding="utf-8")) or {}).get("companies") or {}).items():
                if (v or {}).get("alt") and k not in shared:
                    shared[k] = v
        except (OSError, ValueError):
            pass
    for code, rec in out["companies"].items():
        if rec.get("dcf") or ((rec.get("rnpv") or {}).get("mode") == "pure"):
            continue
        a = ccfg.get(code) or {}
        if not a.get("alt") and code in shared:
            a = dict(a, alt=shared[code]["alt"], cyc_pos=a.get("cyc_pos") or shared[code].get("cyc_pos"))
        ac = a.get("alt") or {}
        co = by.get(code) or {}
        if ac.get("method") in ("merged", "none"):
            rec["alt"] = {"method": ac["method"], "note": ac.get("note", "")}
            continue
        price, shares, mcap = rec.get("price"), rec.get("shares"), rec.get("mcap_eff") or rec.get("mcap")
        equity = rec.get("equity")
        stale = False
        try:
            stale = (datetime.date.today() - datetime.date.fromisoformat(str(rec.get("price_date") or "")[:10])).days > 45
        except ValueError:
            pass
        why = ("시세나 주식수가 없어 계산할 수 없어요(상장폐지·합병 여부 확인 필요)." if not (price and shares and mcap) else
               f"마지막 시세가 {str(rec.get('price_date'))[:10]}로 오래돼(거래정지·상장폐지) 괴리율이 의미 없어 계산하지 않았어요." if stale else
               "자기자본 자료가 없어 계산할 수 없어요." if equity is None else
               "자본잠식(자기자본 0 이하)이라 청산해도 주주 몫이 남지 않고, 정상 이익도 확인되지 않아 적정가를 0 이상으로 낼 근거가 없어요." if equity <= 0 else
               f"시가총액({mcap / 100:,.0f}억원)이 장부 자기자본의 {mcap / equity * 100:.0f}%밖에 안 돼요. 정리매매·거래정지·감자 같은 특수 상황일 가능성이 커서 "
               "장부가 기준 적정가는 의미가 없어 계산하지 않았어요." if mcap < 0.05 * equity else None)
        if why:
            rec["alt"] = {"method": "none", "note": (ac.get("note") + " " if ac.get("note") else "") + why}
            continue
        nc = rec.get("net_cash") or 0
        pos = a.get("cyc_pos") or (rec.get("cycle") or {}).get("position") or "중립"
        r = ac.get("r") or a.get("r") or dft.get("r", 10.5)
        h = ac.get("h", H_DEFAULT)
        nav = equity + (ac.get("nav_adj") or 0) * 100
        noa = nav - nc  # 순영업자산(백만원)
        liq = max(0.0, nc + noa * h) if equity > 0 or nav > 0 else 0.0

        A = co.get("annual") or {}
        ys = [y for y in sorted(A) if (A[y].get("rev") or 0) > 0 and A[y].get("op") is not None][-10:]
        opm = {y: A[y]["op"] / A[y]["rev"] for y in ys}
        prof = [m for m in opm.values() if m > 0]
        t = rec.get("ttm") or {}
        revs = [A[y]["rev"] for y in ys[-2:]] + ([t["rev"]] if t.get("rev") else [])
        rev_base = st.median(revs) if revs else 0
        if ac.get("nopat_rec") is not None:
            nopat = ac["nopat_rec"] * 100
            m_rec = None
        else:
            m_rec = st.median(prof) if prof else 0.0
            nopat = m_rec * rev_base * (1 - TAX)
        p_emp = len(prof) / len(ys) if ys else 0.0
        p = ac.get("p", min(0.8, max(0.1, p_emp)) if prof or ac.get("nopat_rec") else 0.0)
        n = ac.get("years") or YEARS_BY_POS.get(pos, 2)
        ct = core_ttm(co, t) if t else None
        start = (ct or t).get("ni", 0) if t else 0
        rd = ac.get("rd") or cfg.get("alt_rd") or RD_DEFAULT
        start_raw = start
        if t and t.get("op") is not None:
            # 영업손실 + 이자보다 순손실이 훨씬 크면 손상차손 같은 일회성이 섞인 것 → 세후 영업손익 − 세후 이자로 바꿔요
            op_based = t["op"] * (1 - TAX) - max(0, -nc) * rd / 100 * (1 - TAX)
            if start < op_based - 0.005 * (t.get("rev") or 0) and start < 0:
                start = op_based
        loss_pv, path = 0.0, []
        for i in range(1, n + 1):
            ni = start * (1 - i / (n + 1))  # 적자가 회복 시점까지 줄어든다(흑자면 0으로 보수적으로 둠)
            path.append(round(ni))
            loss_pv += min(ni, 0) / (1 + r / 100) ** i
        # 회복 뒤 정상 순이익 = 세후 영업이익 − 순차입 이자(세후). 순현금이면 현금은 액면으로 따로 더해요(기본 모델과 같은 방식).
        int_cost = max(0, -nc) * rd / 100 * (1 - TAX)
        ni_rec = nopat - int_cost
        v_rec_n = (ni_rec / (r / 100) if ni_rec > 0 else 0.0) + max(nc, 0)
        v_rec = max(0.0, v_rec_n / (1 + r / 100) ** n + loss_pv)
        v_fail = liq
        # 상장 자회사 지분처럼 시장에서 바로 팔 수 있는 자산: 장부가에 회수율을 곱하는 대신 시가로 (liq_add = 시가 − 장부가 × h, 억원)
        la = (ac.get("liq_add") or 0) * 100
        v_fail += la
        liq_k = {k: max(0.0, nc + noa * min(1.0, max(0.0, h + dh)) + la) for k, dh in H_SCEN.items()}

        # 신사업 옵션(위험조정 현재가치, 억원 → 백만원)
        opts, opt_v = [], {"bear": 0.0, "base": 0.0, "bull": 0.0}
        if ac.get("options"):
            rr = (ac.get("r_opt") or 12) / 100
            for o in ac["options"]:
                vv = {k: rnpv.asset_value(o, rr, *m[:2]) * 100 * o.get("stake", 1.0) for k, m in rnpv.SCEN.items()}
                for k in opt_v:
                    opt_v[k] += vv[k]
                opts.append(dict(o, value=round(vv["base"])))
        # 회복 실패 = 지금처럼 이익을 못 내는 상태. 지배주주가 실제로 청산하는 일은 드물어 청산가치를 '하한'이 아니라 한 갈래로만 써요.
        base = p * v_rec + (1 - p) * v_fail
        vals = {"bear": min(liq_k["bear"], base) + opt_v["bear"], "base": base + opt_v["base"],
                "bull": max(v_rec, liq_k["bull"]) + opt_v["bull"]}
        res = {"method": "prob", "p": round(p, 2), "p_emp": round(p_emp, 2), "prof_years": len(prof), "n_years": len(ys),
               "years": n, "position": pos, "rd": rd, "r": r, "h": h,
               "liq_by": {k: round(v) for k, v in liq_k.items()}, "int_cost": round(int_cost), "ni_rec": round(ni_rec),
               "equity": equity, "nav": round(nav), "noa": round(noa), "net_cash": nc,
               "rev_base": round(rev_base), "m_rec": round(m_rec * 100, 2) if m_rec is not None else None,
               "nopat_rec": round(nopat), "v_rec": round(v_rec), "v_fail": round(v_fail),
               "start_ni": round(start), "start_raw": round(start_raw), "loss_path": path, "loss_pv": round(loss_pv),
               "opm": {y: round(m * 100, 1) for y, m in opm.items()},
               "note": ac.get("note") or a.get("skip") or "", "scenarios": {}}
        if la:
            res["liq_add"] = round(la)
        for k in ("p_note", "nav_note", "nopat_note", "h_note", "liq_note"):
            if ac.get(k):
                res[k] = ac[k]
        if not ys and not ac.get("p_note") and not ac.get("nopat_rec"):  # 연간 실적이 아직 없음(DART 수집 전 시드 회사)
            res["p_note"] = ("아직 연간 실적이 수집되지 않아 흑자였던 해의 비율로 회복 확률을 잡을 수 없어서, 회복 확률을 0으로 두고 "
                             "청산가치만 계산했어요. DART 수집(scripts\\dart_all.bat)으로 실적이 들어오면 자동으로 다시 계산돼요.")
        if str(rec.get("equity_source") or "").startswith("스냅샷") and not ac.get("h_note"):
            res["h_note"] = ("자기자본은 DART 재무상태표가 들어오기 전까지 시가총액÷PBR로 임시 추정한 값이라 오차가 커요. "
                             "채권·재고는 70~80%, 공장·설비는 40~60% 정도만 회수되는 게 보통이라 평균 50%로 뒀어요.")
        if ac.get("nav_adj"):
            res["nav_adj"] = ac["nav_adj"] * 100
        if opts:
            res["options"] = opts
            res["opt_value"] = {k: round(v) for k, v in opt_v.items()}
        for k, v in vals.items():
            res["scenarios"][k] = {"value": round(v), "per_share": round(v * 1e6 / shares), "upside": round((v / mcap - 1) * 100, 1)}
        res["pbr_fair"] = round(vals["base"] / equity, 2) if equity > 0 else None
        # 주가를 정당화하려면 회복(n년) 뒤 정상 순이익이 얼마여야 하나: (시총 − 옵션 − 회복 기간 손실 현재가치 − 순현금) × (1+r)^n × r
        need = (mcap - opt_v["base"] - loss_pv - max(nc, 0)) * (1 + r / 100) ** n * r / 100
        res["ni_required"] = round(need)
        if rev_base > 0:
            res["margin_required"] = round(need / rev_base * 100, 1)
        up = res["scenarios"]["base"]["upside"]
        if up >= 150 and v_fail > v_rec:
            res["check"] = ("청산가치가 시가총액보다 훨씬 커요. 장부상 자산이 실제로 그 값에 팔릴 수 있는지(담보·소송·회생 절차·"
                            "거래정지 여부)를 먼저 확인해야 하는 값이에요.")
        elif up >= 150:
            res["check"] = "회복 시 가치가 시가총액보다 훨씬 커요. 과거 이익률로 돌아갈 수 있는지(구조적 경쟁력 약화 여부)를 확인해야 해요."
        # 시장이 매긴 회복 확률: 시가총액 = p* × V_rec + (1−p*) × V_fail (+옵션) 을 푼 값
        if v_rec > v_fail:
            res["p_implied"] = round((mcap - opt_v["base"] - v_fail) / (v_rec - v_fail), 2)
        rec["alt"] = res
