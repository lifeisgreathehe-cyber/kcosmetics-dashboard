"""해외 주식 대시보드 화면용 데이터 만들기 (fetch.py 다음에 실행, 인터넷 안 씀).

- docs/global/data/companies.json: 회사 표·회사 화면 (현지 통화 + 원화 환산, 간이 적정가)
- docs/global/data/leadlag.json: 국가별 거시지표가 주가지수를 선행/동행/후행하는지 판정

적정가(간이): 정상화 순이익률(최근 5개 연도 + 최근 4분기 순이익률의 중앙값, 구조적 성장주는 최근값과 평균)
  × 최근 4분기 매출 ÷ 주식수 = 정상화 EPS,  × 2단계 정당 PER(1~5년 성장률 g, 6~10년 g→영구성장률로 감속,
  배당성향 = 1 − g/ROE, 할인율 r: 미국·유럽 8.5%, 일본 7.5%, 중국 10%).
TTM 순이익만으로 적정가를 내지 않는다(채진 기준: 사이클 위치 반영한 정상화 이익).
"""
import json, math, os, statistics as stt, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG = os.path.join(ROOT, 'config', 'global')
RAW = os.path.join(ROOT, 'raw', 'global')
OUT = os.path.join(ROOT, 'docs', 'global', 'data')
R = {'US': 0.085, 'EU': 0.085, 'JP': 0.075, 'CN': 0.10}
GT = {'US': 0.025, 'EU': 0.02, 'JP': 0.015, 'CN': 0.03}


def jl(p, d=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


def safe(i):
    import re
    return re.sub(r'[^A-Za-z0-9]+', '_', i)


def S(rec, k):
    return ((rec.get('stats') or {}).get(k) or {}).get('n')


def series(fin, key):
    """최신→과거 순서인 stockanalysis 배열을 과거→최신으로."""
    if not fin:
        return []
    v = (fin.get('v') or {}).get(key) or []
    return list(reversed(v))


def fair_per(g, roe, r, gt):
    roe = min(max(roe or 0.12, 0.08), 0.40)
    pv, eps = 0.0, 1.0
    for t in range(1, 11):
        gg = g if t <= 5 else g + (gt - g) * (t - 5) / 5
        eps *= 1 + gg
        pay = min(max(1 - gg / roe, 0.10), 0.95)
        pv += eps * pay / (1 + r) ** t
    payT = min(max(1 - gt / roe, 0.10), 0.95)
    pv += eps * (1 + gt) * payT / (r - gt) / (1 + r) ** 10
    return pv


def cagr(a, b, n):
    if not a or not b or a <= 0 or b <= 0 or n <= 0:
        return None
    return (b / a) ** (1 / n) - 1


def build_company(c, rec, q, fx):
    reg = c['region']
    ann, qtr = rec.get('annual') or {}, rec.get('quarterly') or {}
    fccy = ann.get('ccy') or qtr.get('ccy')
    tccy = (q or {}).get('ccy') or fccy
    price = (q or {}).get('p') or rec.get('price')
    mcap = S(rec, 'marketcap')
    shares = S(rec, 'sharesout') or S(rec, 'sharesOutClass') or (mcap / price if mcap and price else None)
    rev_t, ni_t = S(rec, 'revenue'), S(rec, 'netinc')  # 최근 4분기, 거래 통화 기준
    out = {k: c.get(k) for k in ('id', 'name_ko', 'name', 'region', 'sector')}
    out.update({'name': c.get('name') or rec.get('nameFull') or c['id'], 'nameFull': rec.get('nameFull'),
                'ccy': tccy, 'fccy': fccy, 'price': price, 'mcap': mcap,
                'pe': S(rec, 'pe'), 'pef': S(rec, 'peForward'), 'pb': S(rec, 'pb'), 'ps': S(rec, 'ps'),
                'roe': S(rec, 'roe'), 'roic': S(rec, 'roic'), 'opm': S(rec, 'operatingMargin'), 'npm': S(rec, 'profitMargin'),
                'gpm': S(rec, 'grossMargin'), 'rev_t': rev_t, 'op_t': S(rec, 'opinc'), 'ni_t': ni_t, 'fcf_t': S(rec, 'fcf'),
                'netcash': S(rec, 'netcash'), 'equity': S(rec, 'equity'), 'dy': S(rec, 'dividendYield'),
                'payout': S(rec, 'payoutRatio'), 'beta': S(rec, 'beta'), 'target': S(rec, 'priceTarget'),
                'consensus': ((rec.get('stats') or {}).get('analystRatings') or {}).get('v'), 'analysts': S(rec, 'analystCount'),
                'rev3y': S(rec, 'revenue3y'), 'eps3y': S(rec, 'eps3y'), 'fscore': S(rec, 'fScore'), 'zscore': S(rec, 'zScore'),
                'employees': S(rec, 'employees'), 'earningsdate': ((rec.get('stats') or {}).get('earningsdate') or {}).get('v'),
                'about': rec.get('about'), 'sa': rec.get('sa'), 'fetched': rec.get('fetched'), 'country': rec.get('country')})
    if q:
        out.update({k: q.get(k) for k in ('chg', 'r1', 'r5', 'r10', 'r20', 'hi52', 'd', 'since')})
    fxt, fxf = fx.get(tccy), fx.get(fccy)
    out['fx'], out['ffx'] = fxt, fxf
    out['mcap_krw'] = mcap * fxt if mcap and fxt else None
    out['price_krw'] = price * fxt if price and fxt else None
    # 연간·분기 재무(보고 통화)
    keys = [('revenue', 'rev'), ('gp', 'gp'), ('opinc', 'op'), ('netinccmn', 'ni'), ('epsdil', 'eps'), ('fcf', 'fcf'),
            ('ncfo', 'cfo'), ('capex', 'capex'), ('dps', 'dps'), ('netcash', 'netcash'), ('debt', 'debt')]

    def pack(fin, quarterly):
        if not fin:
            return None
        d = {'fy': list(reversed(fin.get('fy') or [])), 'date': list(reversed(fin.get('date') or []))}
        if quarterly:
            d['fq'] = list(reversed(fin.get('fq') or []))
        for k, s in keys:
            v = series(fin, k)
            if v:
                d[s] = v
        seg = {k: series(fin, k) for k in (fin.get('v') or {}) if k.endswith('_revenue') and k != 'revenue_total'}
        if seg:
            d['seg'] = seg
        return d
    A, Q = pack(ann, False), pack(qtr, True)
    out['annual'], out['quarterly'] = A, Q
    # 최근 4분기 매출 증가율(보고 통화)
    rv = (Q or {}).get('rev') or []
    if len(rv) >= 8 and all(x is not None for x in rv[-8:]) and sum(rv[-8:-4]) > 0:
        out['rev_yoy'] = sum(rv[-4:]) / sum(rv[-8:-4]) - 1
    # ---------- 간이 적정가 ----------
    note = []
    arev, ani = (A or {}).get('rev') or [], (A or {}).get('ni') or []
    margins = [n / r for r, n in zip(arev, ani) if r and n is not None and r > 0]
    m_ttm = ni_t / rev_t if rev_t and ni_t is not None and rev_t > 0 else None
    fair = None
    if margins and rev_t and shares and price:
        pool = margins[-5:] + ([m_ttm] if m_ttm is not None else [])
        m_med = stt.median(pool)
        g_hist = cagr(arev[0], arev[-1], len(arev) - 1) if len(arev) >= 3 else None
        structural = (len(margins) >= 3 and all(b >= a for a, b in zip(margins[-3:], margins[-2:])) and (g_hist or 0) > 0.15
                      and all(b > a for a, b in zip(arev, arev[1:])))  # 매출이 한 해도 줄지 않아야(메모리 반도체 같은 경기순환주 제외)
        m_norm = (m_med + m_ttm) / 2 if structural and m_ttm is not None else m_med
        if structural:
            note.append('매출이 해마다 늘고(연평균 15% 이상) 이익률도 계속 올라 구조적 성장으로 보고, 정상화 이익률을 중앙값과 최근값의 평균으로 잡음')
        g_parts = [x for x in (g_hist, out['rev3y']) if x is not None]
        g = sum(g_parts) / len(g_parts) if g_parts else 0.03
        g = min(max(g, 0.0), 0.12)
        roe = out['roe']
        if roe is None and out['equity'] and ni_t:
            roe = ni_t / out['equity']
        r = R[reg]
        per = fair_per(g, roe, r, GT[reg])
        eps_n = m_norm * rev_t / shares
        out['val'] = {'m_med': m_med, 'm_ttm': m_ttm, 'm_norm': m_norm, 'g': g, 'g_hist': g_hist, 'roe': roe, 'r': r,
                      'gt': GT[reg], 'per': per, 'eps_n': eps_n, 'structural': structural}
        if eps_n > 0:
            fair = eps_n * per
            out['fair'] = fair
            out['gap'] = fair / price - 1
            out['er5'] = (1 + max(out['gap'], -0.9)) ** (1 / 5) * (1 + r) - 1
            out['fair_krw'] = fair * fxt if fxt else None
        else:
            note.append('정상화 순이익이 적자라 적정가 계산 보류')
        # 사이클 위치 vs 경쟁력 판단
        ry = out.get('rev_yoy')
        if m_ttm is not None and m_med > 0:
            if m_ttm < 0.7 * m_med and (ry is None or ry < 0):
                ph = '매출과 이익률이 함께 내려옴: 업황 둔화(사이클 저점 쪽) 가능성. 정상화 이익이 지금보다 높게 잡혀 적정가가 최근 실적 기준보다 높음.'
            elif m_ttm < 0.7 * m_med:
                ph = '매출은 느는데 이익률은 5년 중앙값보다 크게 낮음: 가격 경쟁·원가 상승 등 경쟁력 약화 가능성을 점검할 때.'
            elif m_ttm > 1.3 * m_med and not structural:
                ph = '이익률이 5년 중앙값보다 크게 높음: 호황 국면일 수 있어 정상화 이익을 최근보다 낮춰 잡음.'
            elif m_ttm > 1.3 * m_med:
                ph = '이익률이 빠르게 오르는 구조적 성장 국면: 최근 이익률 일부만 반영.'
            else:
                ph = '이익률이 5년 중앙값 근처: 정상 국면으로 판단.'
            out['phase'] = ph
        if out['target'] and price:
            out['tgap'] = out['target'] / price - 1
    out['vnote'] = note
    return out


# ---------- 선행·동행 판정 ----------
def mdict(m):
    return {k: v for k, v in m if v is not None}


def ym_add(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + k
    return f'{y + m // 12:04d}-{m % 12 + 1:02d}'


def transform(d, kind):
    out = {}
    for k, v in d.items():
        p = d.get(ym_add(k, -12))
        if p is None:
            continue
        if kind == 'level':
            if v > 0 and p > 0:
                out[k] = math.log(v / p)
        else:
            out[k] = v - p
    return out


def corr(xs, ys):
    n = len(xs)
    if n < 36:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if not sx or not sy:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sx / sy


def leadlag(idx_m, mac_m, kind, start='2000-01'):
    a = transform(mdict(idx_m), 'level')
    b = transform(mdict(mac_m), kind)
    res = []
    for k in range(-12, 13):
        xs, ys = [], []
        for t, v in b.items():
            if t < start:
                continue
            u = a.get(ym_add(t, k))
            if u is not None:
                xs.append(v)
                ys.append(u)
        c = corr(xs, ys)
        if c is not None:
            res.append((k, c, len(xs)))
    if not res:
        return None
    k, c, n = max(res, key=lambda x: abs(x[1]))
    c0 = next((x[1] for x in res if x[0] == 0), None)
    if abs(c) < 0.2:
        verdict = '관계 약함'
    elif k >= 2:
        verdict = f'선행 {k}개월'
    elif k <= -2:
        verdict = f'후행 {-k}개월'
    else:
        verdict = '동행'
    return {'lag': k, 'r': round(c, 3), 'r0': round(c0, 3) if c0 is not None else None, 'n': n, 'verdict': verdict,
            'curve': [[x[0], round(x[1], 3)] for x in res]}


def main():
    cfg = jl(os.path.join(CFG, 'companies.json'))['companies']
    fx = (jl(os.path.join(OUT, 'fx.json'), {}) or {}).get('rates', {})
    quotes = jl(os.path.join(OUT, 'quotes.json'), {}) or {}
    rows = []
    for c in cfg:
        rec = jl(os.path.join(RAW, 'fin', safe(c['id']) + '.json'), {}) or {}
        rows.append(build_company(c, rec, quotes.get(c['id']), fx))
    with open(os.path.join(OUT, 'companies.json'), 'w', encoding='utf-8') as f:
        json.dump({'asof': dt.date.today().isoformat(), 'quotes_asof': quotes.get('_asof'), 'fx': fx, 'rows': rows},
                  f, ensure_ascii=False, separators=(',', ':'))
    print('companies', len(rows), 'with fair', sum(1 for r in rows if r.get('fair')))

    mcfg = jl(os.path.join(CFG, 'macro.json'))
    with open(os.path.join(OUT, 'macro_cfg.json'), 'w', encoding='utf-8') as f:  # 화면이 읽는 지표 목록
        json.dump(mcfg, f, ensure_ascii=False, separators=(',', ':'))
    idx = jl(os.path.join(OUT, 'indices.json'), {}) or {}
    mac = jl(os.path.join(OUT, 'macro.json'), {}) or {}
    ll = {'asof': dt.date.today().isoformat(),
          'method': '2000년 이후 월별 자료. 지수는 12개월 로그 수익률, 수준 지표는 12개월 로그 변화율, 금리·비율 지표는 12개월 변화폭으로 바꾼 뒤 지표를 −12~+12개월 밀어 가며 상관계수를 구해 절댓값이 가장 큰 시차를 고름. 시차 ≥ 2개월이면 선행, −1~+1이면 동행, ≤ −2이면 후행, |상관| < 0.2면 관계 약함.',
          'regions': {}}
    stale_cut = (dt.date.today() - dt.timedelta(days=300)).strftime('%Y-%m')
    for reg, rc in mcfg['regions'].items():
        main_ix = idx.get(rc['main'])
        items = []
        for row in rc['macro']:
            sid = row[0]
            s = mac.get(sid)
            if not s or not main_ix:
                continue
            r = leadlag(main_ix['m'], s['m'], s['kind']) or {}
            last = s['m'][-1][0] if s['m'] else None
            r.update({'id': sid, 'name': s['name'], 'kind': s['kind'], 'inv': s.get('inv'), 'last': last,
                      'stale': bool(last and last < stale_cut)})
            items.append(r)
        ll['regions'][reg] = {'main': rc['main'], 'items': items}
    with open(os.path.join(OUT, 'leadlag.json'), 'w', encoding='utf-8') as f:
        json.dump(ll, f, ensure_ascii=False, separators=(',', ':'))
    print('leadlag', {k: len(v['items']) for k, v in ll['regions'].items()})


if __name__ == '__main__':
    main()
