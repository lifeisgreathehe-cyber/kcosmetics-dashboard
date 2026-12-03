"""같은 업종 이익률 차이 비교 (모든 대시보드 공용)

같은 그룹(업종) 안에서 최근 분기 영업이익률이 크게 벌어진 회사 쌍을 자동으로 찾고,
차이를 숫자로 나눠(매출총이익률 차이 vs 판관비율 차이, 1년 전 대비 누가 움직였나,
구조적 격차인지 이번 분기만의 격차인지, 영업외 손익) 설명한다. 분기보고서(DART 원문
'사업의 내용')에서 가동률·내수/수출 비중·회사가 직접 쓴 가격·원가 변동 원인을 뽑아
붙이고, 두 회사를 함께 다룬 기사를 모은다. 사람이 쓴 정밀 비교(config/peergap/cases.json)가
있으면 그 쌍에 덧붙인다.

출력: docs/shared/peergap/<업종>.json  (docs/shared/peergap.js 가 업종 화면·회사 상세에 표시)
사용: python scripts/peergap.py            (네트워크 불필요, 저장소 데이터만 사용)
"""
import json, os, re, statistics, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDS = ['cosmetics', 'semi', 'chem', 'battery', 'apparel', 'food', 'logistics', 'auto',
        'travel', 'steel', 'construction', 'bio', 'energy']
CFG = os.path.join(ROOT, 'config', 'peergap')
HOLD = re.compile(r'홀딩스|지주|한진칼|Holdings')


def jload(p, default=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def ddir(ind):
    return os.path.join(ROOT, 'docs', 'data') if ind == 'cosmetics' else os.path.join(ROOT, 'docs', ind, 'data')


def qshift(q, k):
    y, n = int(q[:4]), int(q[5]) - k
    while n < 1:
        n += 4
        y -= 1
    while n > 4:
        n -= 4
        y += 1
    return f'{y}Q{n}'


def ratios(v):
    """분기 1개 → 이익률(%) 묶음. 매출이 없거나 0이면 None."""
    if not v or not v.get('rev'):
        return None
    r = v['rev']
    out = {'rev': r}
    for k, nm in (('gp', 'gpm'), ('op', 'opm'), ('ni', 'npm')):
        out[nm] = None if v.get(k) is None else v[k] / r * 100
    out['sga'] = (out['gpm'] - out['opm']) if out['gpm'] is not None and out['opm'] is not None else None
    return out


# ---------- DART 분기보고서 원문에서 뽑는 근거
def dart_facts(ind, code):
    base = os.path.join(ROOT, 'raw', 'dart_docs' if ind == 'cosmetics' else os.path.join(ind, 'dart_docs'), code + '.json')
    d = jload(base)
    if not d or not d.get('reports'):
        return None
    reps = d['reports']
    rep = next((r for r in reps if '분기' in r.get('report_nm', '') or '반기' in r.get('report_nm', '')), reps[-1])
    t = re.sub(r'\n \| ', ' | ', rep.get('business', '') or '')
    f = {'report': rep.get('report_nm'), 'url': rep.get('url')}
    # 평균 가동률: '가동률' 표 안의 퍼센트. 합계 행이 있으면 그것, 없으면 평균
    m = re.search(r'평균\s*가동률', t) or re.search(r'가동률', t)
    if m:
        seg = t[m.start():m.start() + 1500]
        seg = seg.split('\n', 3)
        seg = '\n'.join(seg[:3])
        tot = re.search(r'합\s*계[^%\n]{0,80}?\|\s*([\d.]+)\s*%', seg)
        vals = [float(x) for x in re.findall(r'\|\s*([\d.]{2,5})\s*%', seg) if 20 <= float(x) <= 130]
        if not tot:
            tot = re.search(r'합\s*계(?:\s*\|\s*[\d,]+){2}\s*\|\s*([\d.]+)(?!\d)', seg)
        if tot and 20 <= float(tot.group(1)) <= 130:
            f['util'] = float(tot.group(1))
        else:
            if not vals:   # '가동가능시간 | 실제가동시간 | 가동률' 처럼 % 기호 없이 적은 표
                vals = [float(x) for x in re.findall(r'\|\s*[\d,]{3,}\s*\|\s*[\d,]{3,}\s*\|\s*([\d]{2,3}(?:\.\d+)?)(?![\d,])', seg) if 20 <= float(x) <= 130]
            if vals:
                f['util'] = round(sum(vals) / len(vals), 1)
    # 회사가 직접 쓴 가격·원재료 변동 원인
    def cause(label):
        for mm in re.finditer(label, t):
            s = t[mm.end():mm.end() + 400]
            s = re.sub(r'^[\s:\-)(\d.]*', '', s)
            s = s.split('\n')[0].split('|')[0].strip()
            s = re.sub(r'[^.]*(?:아래와 같|다음과 같)[^.]*\.?', '', s).strip()
            if len(s) >= 12:
                s = re.split(r'(?<=[다요])\.\s?', s)
                s = '. '.join(x for x in s[:2] if x).strip()
                return (s if s.endswith('.') else s + '.')[:220]
        return None
    pc = cause(r'주요\s*가격\s*변동\s*원인(?:으로는)?|가격변동\s*원인')
    pc = tidy(pc) if pc else None
    if pc:
        f['price_cause'] = pc
    # 원재료 쪽 원인은 '원재료' 표 뒤의 두 번째 '가격변동원인'
    rm = re.search(r'원재료\s*등의\s*가격\s*변동\s*추이', t)
    if rm:
        sub = t[rm.end():rm.end() + 3000]
        mm = re.search(r'가격\s*변동\s*원인', sub)
        if mm:
            s = sub[mm.end():mm.end() + 400]
            s = re.sub(r'^[\s:\-)(\d.]*', '', s).split('\n')[0].split('|')[0].strip()
            s = re.sub(r'[^.]*(?:아래와 같|다음과 같)[^.]*\.?', '', s).strip()
            if len(s) >= 12:
                s = tidy(s[:220])
                if s and s != f.get('price_cause'):
                    f['cost_cause'] = s
    rd = re.search(r'연구개발비\s*/\s*매출액\s*비율[^|]*\|\s*([\d.]+)\s*%', t)
    if rd:
        f['rnd'] = float(rd.group(1))
    return f


def tidy(s):
    s = re.split(r'\d\.\s*(?:생산|원재료|매출|주요|판매)', s)[0]
    s = re.sub(r'^(?:[☞\-\s]|은\s|는\s|으로는\s|년\s*대비\)\s*-?)+', '', s).strip()
    if len(s) < 12 or s.endswith('내역.') or s.endswith('내역'):
        return None
    return s if s.endswith('.') else s + '.'


def short_names(c):
    nm = re.sub(r'\(주\)|주식회사|㈜', '', c.get('name', '')).strip()
    keys = {nm}
    for k in c.get('news_kw') or []:
        keys.add(k)
    for suf in ('앤테크놀로지', '홀딩스', '인터내셔널', '코퍼레이션'):
        if nm.endswith(suf) and len(nm) > len(suf) + 1:
            keys.add(nm[:-len(suf)])
    return [k for k in keys if len(k) >= 2]


def joint_news(ind, a, b):
    """두 회사 이름이 함께 나오는 기사(뉴스 목록 + 리뷰 뉴스)."""
    out, seen = [], set()
    news = jload(os.path.join(ddir(ind), 'news.json'), {}) or {}
    rev = jload(os.path.join(ddir(ind), 'reviews.json'), {}) or {}
    ka, kb = short_names(a), short_names(b)
    pools = []
    for code in (a['code'], b['code']):
        pools += (news.get('companies') or {}).get(code, []) or []
        r = (rev.get('companies') or {}).get(code) or {}
        pools += r.get('news') or []
    for n in pools:
        txt = (n.get('title', '') + ' ' + n.get('summary', '') + ' ' + n.get('read', ''))
        if any(k in txt for k in ka) and any(k in txt for k in kb):
            u = n.get('url')
            if not u or u in seen:
                continue
            seen.add(u)
            out.append({'date': n.get('date', ''), 'title': n.get('title', ''), 'url': u,
                        'src': n.get('src') or n.get('office') or '', 'read': (n.get('read') or '') if not n.get('auto') else ''})
    out.sort(key=lambda x: x['date'], reverse=True)
    return out[:6]


def _jong(w):
    c = w[-1] if w else ''
    if '가' <= c <= '힣':
        return (ord(c) - 0xAC00) % 28 != 0
    return False


def J(w, a, b):
    """받침 있으면 a(이/은), 없으면 b(가/는)"""
    return w + (a if _jong(w) else b)


def f1(x):
    return f'{x:.1f}'


def analyze_pair(ind, a, b, Q, T):
    """a가 이익률이 높은 쪽."""
    qa, qb = a['quarterly'], b['quarterly']
    ra, rb = ratios(qa.get(Q)), ratios(qb.get(Q))
    Qy = qshift(Q, 4)
    pa, pb = ratios(qa.get(Qy)), ratios(qb.get(Qy))
    gap = ra['opm'] - rb['opm']
    out = {'a': a['code'], 'b': b['code'], 'an': a['name'], 'bn': b['name'], 'q': Q, 'gap': round(gap, 1),
           'm': {}, 'hist': [], 'text': [], 'tags': []}
    for k, r, p in (('a', ra, pa), ('b', rb, pb)):
        out['m'][k] = {x: (None if r.get(x) is None else round(r[x], 1)) for x in ('gpm', 'opm', 'npm', 'sga')}
        out['m'][k]['rev'] = r['rev']
        out['m'][k]['rev_yoy'] = round((r['rev'] / p['rev'] - 1) * 100, 1) if p and p.get('rev') else None
        out['m'][k]['opm_y'] = round(p['opm'], 1) if p and p.get('opm') is not None else None
        out['m'][k]['gpm_y'] = round(p['gpm'], 1) if p and p.get('gpm') is not None else None
    # 1) 매출총이익률 vs 판관비율
    A, B = out['m']['a'], out['m']['b']
    if A['gpm'] is not None and B['gpm'] is not None:
        g_gap = A['gpm'] - B['gpm']
        s_gap = B['sga'] - A['sga']
        out['split'] = {'gpm': round(g_gap, 1), 'sga': round(s_gap, 1)}
        if abs(g_gap) >= abs(s_gap):
            lead = (f"차이 {f1(gap)}%p 중 {f1(g_gap)}%p가 매출총이익률(원가) 차이, {f1(s_gap)}%p가 판관비율 차이예요. "
                    f"주로 '같은 매출에서 원가가 얼마나 드느냐'가 갈랐어요. 제품 단가·제품 구성, 공장 위치와 가동률, 원재료 조달·판가 전가 속도를 비교해야 해요.")
            out['tags'].append('원가·믹스')
        else:
            lead = (f"차이 {f1(gap)}%p 중 {f1(s_gap)}%p가 판관비율(매출 대비 판매·관리비) 차이, {f1(g_gap)}%p가 매출총이익률 차이예요. "
                    f"주로 판매·관리비 부담이 갈랐어요. 운반비·광고·수수료·인건비 같은 비용 구조나 매출 규모(고정비 분산) 차이를 봐야 해요.")
            out['tags'].append('판관비·규모')
        out['text'].append(lead)
    # 2) 1년 전과 비교: 누가 움직였나
    if A['opm_y'] is not None and B['opm_y'] is not None:
        gy = A['opm_y'] - B['opm_y']
        da, db = A['opm'] - A['opm_y'], B['opm'] - B['opm_y']
        out['gap_y'] = round(gy, 1)
        mover = a['name'] if abs(da) > abs(db) else b['name']
        out['text'].append(
            f"1년 전({Qy}) 격차는 {f1(gy)}%p였어요. 그사이 {a['name']} 이익률은 {da:+.1f}%p, {J(b['name'],'은','는')} {db:+.1f}%p 움직여 "
            f"격차가 {'벌어졌어요' if gap - gy > 1 else ('좁혀졌어요' if gap - gy < -1 else '비슷하게 유지됐어요')}. "
            + (f"변화는 주로 {mover} 쪽에서 나왔어요." if abs(abs(da) - abs(db)) > 1 else "두 회사 모두 비슷하게 움직였어요."))
    # 3) 최근 12개 분기 격차 이력
    hist = []
    for k in range(11, -1, -1):
        q = qshift(Q, k)
        x, y = ratios(qa.get(q)), ratios(qb.get(q))
        if x and y and x['opm'] is not None and y['opm'] is not None:
            hist.append({'q': q, 'a': round(x['opm'], 1), 'b': round(y['opm'], 1)})
    out['hist'] = hist
    if len(hist) >= 6:
        gs = [h['a'] - h['b'] for h in hist[:-1]]
        avg = statistics.mean(gs)
        sd = statistics.pstdev(gs) or 1
        wins = sum(1 for g in gs if g > 0)
        out['avg_gap'] = round(avg, 1)
        if wins >= len(gs) - 1 and avg >= T * 0.6:
            kind = 'structural'
            msg = (f"직전 {len(gs)}개 분기 중 {wins}개 분기에서 {J(a['name'],'이','가')} 앞섰고 평균 격차가 {f1(avg)}%p예요. "
                   f"이번만의 일이 아니라 구조적 격차(제품·고객·공장·규모 차이)일 가능성이 커요.")
            if gap - avg >= max(3, 1.5 * sd):
                msg += f" 다만 이번 분기 격차({f1(gap)}%p)는 평소보다 {f1(gap - avg)}%p 더 벌어져 이번 분기 요인(원가 급등·일회성)도 겹쳤어요."
                kind = 'structural+'
        elif gap - avg >= max(3, 1.5 * sd):
            kind = 'temporary'
            msg = (f"평소(직전 {len(gs)}개 분기 평균) 격차는 {f1(avg)}%p인데 이번 분기 {f1(gap)}%p로 크게 벌어졌어요. "
                   f"구조보다 이번 분기 요인(원가 급등, 일회성 비용, 수주·출하 시점)일 가능성이 커요.")
        else:
            kind = 'mixed'
            msg = (f"직전 {len(gs)}개 분기 중 {wins}개 분기에서 {J(a['name'],'이','가')} 앞섰어요(평균 격차 {f1(avg)}%p). "
                   f"순위가 바뀌기도 해서 사업 구성·사이클 국면 차이로 보는 게 맞아요.")
        out['kind'] = kind
        out['text'].append(msg)
    # 4) 매출 증감(물량·가격)
    if A['rev_yoy'] is not None and B['rev_yoy'] is not None:
        out['text'].append(f"매출은 1년 전보다 {a['name']} {A['rev_yoy']:+.1f}%, {b['name']} {B['rev_yoy']:+.1f}%예요. "
                           f"매출 규모는 {J(a['name'],'이','가')} {b['name']}의 {ra['rev'] / rb['rev']:.1f}배예요"
                           + (" — 규모가 크면 연구개발·광고·물류 같은 고정비를 더 많은 매출에 나눠 낼 수 있어요." if ra['rev'] / rb['rev'] >= 2 else "."))
    # 5) 영업외 손익
    for k, c in (('a', a), ('b', b)):
        M = out['m'][k]
        if M['npm'] is not None and M['opm'] is not None and M['npm'] - M['opm'] <= -4:
            out['text'].append(f"{J(c['name'],'은','는')} 순이익률({f1(M['npm'])}%)이 영업이익률({f1(M['opm'])}%)보다 {f1(M['opm'] - M['npm'])}%p 낮아요. "
                               f"환율 환산·이자·자산 손상 같은 영업 밖 손실이 컸다는 뜻이라, 반복되는 비용인지 일회성인지 따로 봐야 해요.")
            if '영업외 손실' not in out['tags']:
                out['tags'].append('영업외 손실')
    # 6) 분기보고서 근거
    fa, fb = dart_facts(ind, a['code']), dart_facts(ind, b['code'])
    out['dart'] = {'a': fa, 'b': fb}
    if fa and fb and fa.get('util') and fb.get('util'):
        du = fa['util'] - fb['util']
        out['text'].append(f"분기보고서 공장 가동률은 {a['name']} {f1(fa['util'])}%, {b['name']} {f1(fb['util'])}%예요. "
                           + ("가동률 차이가 커서 고정비(감가상각·인건비)를 덜 나눠 내는 쪽의 원가가 높아졌을 수 있어요." if abs(du) >= 10
                              else "가동률은 비슷해 공장을 덜 돌려서 생긴 격차는 아니에요."))
    out['news'] = joint_news(ind, a, b)
    return out


def pick_pairs(ind, cos, Q, cfg):
    T = cfg.get('threshold', 8)
    excl = set((cfg.get('exclude') or {}).get(ind, []))
    exg = set(cfg.get('exclude_groups') or [])
    keep = set(cfg.get('keep') or [])
    by = {}
    for c in cos:
        r = ratios((c.get('quarterly') or {}).get(Q))
        if not r or r['opm'] is None or c['code'] in excl or c.get('group') in exg:
            continue
        # 최근 4개 분기 매출 합계가 너무 작으면(200억 미만) 비교에서 뺀다
        ttm = sum(((c['quarterly'].get(qshift(Q, k)) or {}).get('rev') or 0) for k in range(4))
        # 지주회사(배당·지분법이 영업수익)는 이익률 비교가 무의미해 뺀다
        if HOLD.search(c.get('name', '')) and c['code'] not in keep:
            continue
        if ttm < cfg.get('min_ttm_rev', 50000) or not (-40 <= r['opm'] <= 70):
            continue
        by.setdefault(c.get('group') or '기타', []).append((c, r, ttm))
    pairs = []
    for g, lst in by.items():
        if len(lst) < 2:
            continue
        lst.sort(key=lambda x: -x[1]['opm'])
        cand = []
        hi, lo = lst[0], lst[-1]
        cand.append((hi, lo))
        big = max(lst, key=lambda x: x[2])
        far = max((x for x in lst if x is not big), key=lambda x: abs(x[1]['opm'] - big[1]['opm']))
        cand.append((big, far) if big[1]['opm'] >= far[1]['opm'] else (far, big))
        # 매출 규모가 비슷한(0.33~3배) 회사끼리 가장 크게 벌어진 쌍 — 같은 체급 비교
        best = None
        for i, x in enumerate(lst):
            for y in lst[i + 1:]:
                if 1 / 3 <= x[2] / y[2] <= 3:
                    d = x[1]['opm'] - y[1]['opm']
                    if best is None or d > best[0]:
                        best = (d, x, y)
        if best:
            cand.append((best[1], best[2]))
        seen = set()
        cand = cand[:1] + cand[2:] + cand[1:2]   # 최고-최저, 같은 체급, 최대 매출사 순
        n = 0
        for x, y in cand:
            if n >= cfg.get('per_group', 2):
                break
            key = (x[0]['code'], y[0]['code'])
            if key in seen or x is y:
                continue
            seen.add(key)
            if x[1]['opm'] - y[1]['opm'] >= T:
                pairs.append((g, x[0], y[0]))
                n += 1
    return pairs, T


def main():
    cfg = jload(os.path.join(CFG, 'settings.json'), {}) or {}
    cases = jload(os.path.join(CFG, 'cases.json'), {}) or {}
    res = {'updated': datetime.date.today().isoformat(), 'threshold': cfg.get('threshold', 8),
           'note': '같은 그룹 안에서 최근 분기 영업이익률이 크게 벌어진 회사 쌍. 자동 분해 + 분기보고서 근거 + 함께 다룬 기사, 정밀 비교가 있는 쌍은 사람이 쓴 원인 분석 포함.',
           'industries': {}}
    for ind in INDS:
        d = jload(os.path.join(ddir(ind), 'companies.json'))
        if not d:
            continue
        cos = d['companies'] if isinstance(d, dict) else d
        lastq = {}
        for c in cos:
            qs = sorted(k for k, v in (c.get('quarterly') or {}).items() if v and v.get('rev'))
            if qs:
                lastq[qs[-1]] = lastq.get(qs[-1], 0) + 1
        if not lastq:
            continue
        Q = max(lastq, key=lambda k: (lastq[k], k))
        pairs, T = pick_pairs(ind, cos, Q, cfg)
        C = {c['code']: c for c in cos}
        out = []
        keys = set()
        # 사람이 쓴 정밀 비교 쌍은 격차와 무관하게 먼저 넣는다
        for ck, case in cases.items():
            if ck.startswith('_'):
                continue
            ci, ca, cb = ck.split(':')
            if ci != ind or ca not in C or cb not in C:
                continue
            g = C[ca].get('group', '')
            pairs.insert(0, (g, C[ca], C[cb]))
        for g, a, b in pairs:
            k = (a['code'], b['code'])
            if k in keys or (k[1], k[0]) in keys:
                continue
            ra, rb = ratios(a['quarterly'].get(Q)), ratios(b['quarterly'].get(Q))
            if not ra or not rb:
                continue
            if ra['opm'] < rb['opm']:
                a, b = b, a
            keys.add(k)
            p = analyze_pair(ind, a, b, Q, T)
            p['group'] = g
            case = cases.get(f"{ind}:{a['code']}:{b['code']}") or cases.get(f"{ind}:{b['code']}:{a['code']}")
            if case:
                p['case'] = case
            notes = [n for n in ((cfg.get('notes') or {}).get(x['code']) for x in (a, b)) if n]
            if notes:
                p['notes'] = notes
            out.append(p)
        out.sort(key=lambda p: (0 if p.get('case') else 1, -p['gap']))
        res['industries'][ind] = {'q': Q, 'n': len(out)}
        od = os.path.join(ROOT, 'docs', 'shared', 'peergap')
        os.makedirs(od, exist_ok=True)
        with open(os.path.join(od, ind + '.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': res['updated'], 'q': Q, 'threshold': res['threshold'], 'pairs': out}, f, ensure_ascii=False, separators=(',', ':'))
        print(ind, Q, len(out), 'pairs')
    with open(os.path.join(ROOT, 'docs', 'shared', 'peergap', 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
