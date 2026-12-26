"""해외 주식 대시보드 데이터 수집 (키 불필요: 야후 차트, stockanalysis.com, FRED, 실러 지수, 구글 뉴스 RSS).

사용:
  python scripts/global/fetch.py --part all          # 환율·지수·거시·주가·재무·뉴스
  python scripts/global/fetch.py --part prices       # 주가·환율만 (매일)
  python scripts/global/fetch.py --part fin --days 6 # 재무: 6일 넘은 회사만 다시 받음 (7일 순환)

결과: raw/global/fin/<id>.json, docs/global/data/{fx,indices,macro,news}.json, docs/global/data/px/<id>.json
그다음 scripts/global/build.py 가 화면용 companies.json 을 만든다.
로그에는 URL을 찍지 않는다(키는 안 쓰지만 공용 규칙: 엔드포인트 이름만).
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG = os.path.join(ROOT, 'config', 'global')
RAW = os.path.join(ROOT, 'raw', 'global')
OUT = os.path.join(ROOT, 'docs', 'global', 'data')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36',
      'Accept-Language': 'en-US,en;q=0.9'}
TODAY = dt.date.today()

# 거래 통화 → 원화 환율용 야후 티커
FX_TICKERS = {'USD': 'KRW=X', 'JPY': 'JPYKRW=X', 'CNY': 'CNYKRW=X', 'HKD': 'HKDKRW=X', 'EUR': 'EURKRW=X',
              'GBP': 'GBPKRW=X', 'CHF': 'CHFKRW=X', 'DKK': 'DKKKRW=X', 'SEK': 'SEKKRW=X', 'NOK': 'NOKKRW=X',
              'TWD': 'TWDKRW=X'}
SA_EXCH = {'T': 'tyo', 'HK': 'hkg', 'SS': 'sha', 'SZ': 'she', 'PA': 'epa', 'DE': 'etr', 'L': 'lon', 'SW': 'swx',
           'AS': 'ams', 'MI': 'bit', 'MC': 'bme', 'CO': 'cph', 'ST': 'sto', 'HE': 'hel', 'BR': 'ebr', 'OL': 'osl'}


def log(*a):
    print(*a, flush=True)


def get(url, name, tries=3, timeout=30, headers=None):
    """name = 로그용 엔드포인트 이름 (URL 자체는 찍지 않음)."""
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=timeout) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}'
            if e.code == 404:
                return None
            time.sleep(3 * (i + 1) * (4 if e.code == 429 else 1))
        except Exception as e:  # noqa
            last = type(e).__name__
            time.sleep(3 * (i + 1))
    log(f'  ! {name} 실패: {last}')
    return None


def jload(p, d=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)


def safe(i):
    return re.sub(r'[^A-Za-z0-9]+', '_', i)


# ---------------- 야후 차트 ----------------
def yahoo(sym, daily=True):
    q = urllib.parse.quote(sym)
    t = None
    for p1 in (-2208988800, 0, 946684800):  # 일부 종목(CSI 300 등)은 오래된 시작일을 주면 422 → 늦춰서 다시
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{q}?period1={p1}&period2={int(time.time()) + 86400}&interval={"1d" if daily else "1mo"}&events=div,split'
        t = get(url, f'yahoo:{sym}', tries=4)
        if t:
            break
    if not t:
        return None
    try:
        r = json.loads(t)['chart']['result'][0]
    except Exception:
        return None
    ts = r.get('timestamp') or []
    q0 = (r.get('indicators') or {}).get('quote', [{}])[0]
    cl = q0.get('close') or []
    adj = ((r.get('indicators') or {}).get('adjclose') or [{}])[0].get('adjclose') or cl
    gmt = r['meta'].get('gmtoffset', 0) or 0
    pts = []
    for t_, c, a in zip(ts, cl, adj):
        if c is None:
            continue
        d = dt.datetime.fromtimestamp(t_ + gmt, dt.timezone.utc).date()
        pts.append((d, float(c), float(a if a is not None else c)))
    return {'meta': r['meta'], 'pts': pts}


def monthly(pts, idx=1):
    m = {}
    for p in pts:
        m[p[0].strftime('%Y-%m')] = p[idx]
    return [[k, round(v, 6)] for k, v in sorted(m.items())]


def weekly(pts, years=6, idx=1):
    cut = TODAY - dt.timedelta(days=365 * years + 7)
    w = {}
    for p in pts:
        if p[0] < cut:
            continue
        y, wk, _ = p[0].isocalendar()
        w[(y, wk)] = (p[0].isoformat(), p[idx])
    return [[d, round(v, 6)] for d, v in sorted(w.values())]


# ---------------- 환율 ----------------
def part_fx():
    out = {'asof': TODAY.isoformat(), 'rates': {'KRW': 1.0}, 'hist': {}, 'src': '야후 파이낸스 환율(현재가), FRED EXKOUS(원/달러 월평균, 1981~)'}
    for ccy, t in FX_TICKERS.items():
        y = yahoo(t)
        if not y or not y['pts']:
            continue
        out['rates'][ccy] = y['meta'].get('regularMarketPrice') or y['pts'][-1][1]
        out['hist'][ccy] = monthly(y['pts'])
        time.sleep(0.4)
    # GBp(펜스) 가격용
    if 'GBP' in out['rates']:
        out['rates']['GBp'] = out['rates']['GBP'] / 100
    old = jload(os.path.join(OUT, 'fx.json'), {}) or {}
    for k, v in (old.get('rates') or {}).items():  # 실패한 통화는 직전 값 유지
        out['rates'].setdefault(k, v)
    jsave(os.path.join(OUT, 'fx.json'), out)
    log('fx', {k: round(v, 3) for k, v in out['rates'].items()})


# ---------------- 지수·거시 ----------------
def fred(sid):
    t = get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}', f'fred:{sid}', headers={'Accept': 'text/csv'})  # FRED는 브라우저 UA를 막음(기본 Python UA 사용)
    if not t or not t.startswith('observation_date') and not t.startswith('DATE'):
        return None
    m = {}
    for line in t.strip().split('\n')[1:]:
        d, _, v = line.partition(',')
        try:
            m[d[:7]] = float(v)  # 일별 자료는 그 달 마지막 값
        except ValueError:
            pass
    return [[k, v] for k, v in sorted(m.items())]


def shiller():
    t = get('https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv', 'shiller-sp500')
    if not t:
        return []
    rows = []
    for line in t.strip().split('\n')[1:]:
        c = line.split(',')
        try:
            rows.append([c[0][:7], float(c[1])])
        except Exception:
            pass
    return rows


def part_macro():
    cfg = jload(os.path.join(CFG, 'macro.json'))
    idx = jload(os.path.join(OUT, 'indices.json'), {}) or {}
    mac = jload(os.path.join(OUT, 'macro.json'), {}) or {}
    shl = None
    for reg, rc in cfg['regions'].items():
        for sym, name in rc['indices']:
            y = yahoo(sym)
            if not y or not y['pts']:
                continue
            m = monthly(y['pts'])
            src = '야후 파이낸스(일봉 → 월말 종가)'
            if sym == '^GSPC':
                shl = shl if shl is not None else shiller()
                first = m[0][0]
                pre = [r for r in shl if r[0] < first]
                if pre:
                    m = pre + m
                    src = f'{pre[0][0][:4]}~{first[:4]}: 실러(Robert Shiller) 월평균 복원 지수, 이후 야후 파이낸스 월말 종가'
            idx[sym] = {'name': name, 'region': reg, 'ccy': y['meta'].get('currency') or rc['ccy'], 'm': m,
                        'w': weekly(y['pts']), 'last': y['meta'].get('regularMarketPrice'), 'src': src}
            log('index', sym, m[0][0], '~', m[-1][0], len(m))
            time.sleep(0.4)
        for row in rc['macro']:
            sid = row[0]
            if sid in mac and mac[sid].get('fetched') == TODAY.isoformat():
                continue
            s = fred(sid)
            if not s:
                continue
            mac[sid] = {'name': row[1], 'kind': row[2], 'inv': bool(row[3]) if len(row) > 3 else False, 'm': s,
                        'fetched': TODAY.isoformat(), 'src': f'FRED {sid}'}
            log('macro', sid, s[0][0], '~', s[-1][0])
            time.sleep(0.3)
    for sid, name in cfg.get('krw', []):
        s = fred(sid)
        if s:
            mac[sid] = {'name': name, 'kind': 'level', 'inv': False, 'm': s, 'fetched': TODAY.isoformat(), 'src': f'FRED {sid}'}
    idx['_asof'] = TODAY.isoformat()
    jsave(os.path.join(OUT, 'indices.json'), idx)
    jsave(os.path.join(OUT, 'macro.json'), mac)


# ---------------- 회사 주가 ----------------
def companies():
    return jload(os.path.join(CFG, 'companies.json'))['companies']


def part_prices():
    quotes = jload(os.path.join(OUT, 'quotes.json'), {}) or {}
    for c in companies():
        y = yahoo(c['yahoo'])
        if not y or not y['pts']:
            log('  ! 주가 없음', c['id'])
            continue
        meta = y['meta']
        ccy = meta.get('currency') or ''
        div = 100.0 if ccy in ('GBp', 'GBX', 'ZAc', 'ILA') else 1.0
        pts = [(d, p / div, a / div) for d, p, a in y['pts']]
        px = meta.get('regularMarketPrice')
        px = px / div if px else pts[-1][1]
        ccy = {'GBp': 'GBP', 'GBX': 'GBP'}.get(ccy, ccy)
        prev = pts[-2][1] if len(pts) > 1 else None
        hi52 = max(p[1] for p in pts if p[0] >= TODAY - dt.timedelta(days=365))

        def ret(years):
            cut = TODAY - dt.timedelta(days=int(365.25 * years))
            old = [p for p in pts if p[0] <= cut]
            return round(pts[-1][2] / old[-1][2] - 1, 4) if old and old[-1][2] else None
        quotes[c['id']] = {'p': px, 'ccy': ccy, 'chg': round(px / prev - 1, 4) if prev else None,
                           'hi52': hi52, 'd': pts[-1][0].isoformat(), 'since': pts[0][0].isoformat(),
                           'r1': ret(1), 'r5': ret(5), 'r10': ret(10), 'r20': ret(20)}
        jsave(os.path.join(OUT, 'px', safe(c['id']) + '.json'),
              {'id': c['id'], 'ccy': ccy, 'm': monthly(pts), 'w': weekly(pts), 'ma': monthly(pts, 2)})
        time.sleep(0.35)
    ids = {c['id'] for c in jload(os.path.join(CFG, 'companies.json'))['companies']}
    quotes = {k: v for k, v in quotes.items() if k in ids}  # 목록에서 빠진 종목 정리
    quotes['_asof'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    jsave(os.path.join(OUT, 'quotes.json'), quotes)
    log('quotes', len(quotes) - 1)


# ---------------- stockanalysis 재무 ----------------
NUM = re.compile(r'^-?(\d+\.?\d*|\.\d+)(e-?\d+)?$')


def jsnum(x):
    x = x.strip()
    if x in ('null', 'void 0', ''):
        return None
    if x.startswith('"'):
        return x.strip('"')
    return float(x) if NUM.match(x) else None


def blocks(s, key):
    """'key:{ ... }' 객체 리터럴 본문들을 괄호 짝 맞춰 돌려준다."""
    out = []
    for m in re.finditer(re.escape(key) + r':\{', s):
        i = m.end() - 1
        depth = 0
        for j in range(i, min(len(s), i + 200000)):
            ch = s[j]
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    out.append((m.start(), s[i + 1:j]))
                    break
    return out


def arrays(body):
    return {k: [jsnum(x) for x in v.split(',')] if v.strip() else []
            for k, v in re.findall(r'([A-Za-z_][A-Za-z0-9_]*):\[([^\[\]]*)\]', body)}


def parse_fin(s):
    fys = list(re.finditer(r'datekey:\[([^\]]*)\],fiscalYear:\[([^\]]*)\],fiscalQuarter:\[([^\]]*)\]', s))
    fy = max(fys, key=lambda m: (m.group(1).count(','), m.start())) if fys else None
    cur = re.search(r'details:\{source:"[a-z]*",currency:"([A-Z]{3})"', s) or re.search(r'currency:"([A-Z]{3})"', s)
    if not fy:
        return None
    dk = [x.strip('"') for x in fy.group(1).split(',')]
    fq = [x.strip('"') for x in fy.group(3).split(',')]
    fyr = [x.strip('"') for x in fy.group(2).split(',')]
    n = len(dk)
    res = {}
    for _, body in blocks(s, 'data'):
        for k, v in arrays(body).items():
            if len(v) == n and all(x is None or isinstance(x, float) for x in v):
                res.setdefault(k, v)
    return {'date': dk, 'fy': fyr, 'fq': fq, 'ccy': cur.group(1) if cur else None, 'v': res}


def parse_stats(s):
    st = {}
    for k, title, val, hov in re.findall(r'\{id:"([A-Za-z0-9_]+)",title:"([^"]+)",value:"([^"]*)"(?:,hover:"([^"]*)")?', s):
        st[k] = {'t': title, 'v': val, 'n': numval(hov or val)}
    q = re.search(r'quote:\{e:[a-z]+,p:([-.\d]+)', s)
    nm = re.search(r'nameFull:"([^"]+)"', s)
    ctry = re.search(r',country:"([^"]+)"', s)
    desc = re.search(r'<meta name="description" content="([^"]+)"', s)
    return {'stats': st, 'price': float(q.group(1)) if q else None, 'nameFull': nm.group(1) if nm else None,
            'country': ctry.group(1) if ctry else None}


def numval(x):
    if x is None:
        return None
    x = x.replace(',', '').replace('$', '').replace('+', '').strip()
    mult = 1
    if x.endswith('%'):
        x, mult = x[:-1], 0.01
    elif x[-1:] in 'KMBT' and x[:-1].replace('.', '').replace('-', '').isdigit():
        mult = {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}[x[-1]]
        x = x[:-1]
    try:
        return float(x) * mult
    except ValueError:
        return None


def sa_base(c, paths):
    if c['id'] in paths:
        return paths[c['id']]
    y = c['yahoo']
    if '.' in y:
        sym, ex = y.rsplit('.', 1)
        return f"quote/{SA_EXCH[ex]}/{sym.replace('-', '.')}"
    return f"stocks/{y.lower().replace('-', '.')}"


def fetch_overview(base):
    """회사 소개 한 단락(stockanalysis 개요 페이지 meta description + About)."""
    s = get(f'https://stockanalysis.com/{base}/', f'sa-overview:{base}')
    if not s:
        return None
    m = re.search(r'description:"((?:[^"\\]|\\.){80,3000})"', s)
    if m:
        return m.group(1).encode().decode('unicode_escape', 'ignore') if '\\u' in m.group(1) else m.group(1)
    m = re.search(r'<meta name="description" content="([^"]+)"', s)
    return m.group(1) if m else None


def part_fin(days, limit, reverse=False):
    paths = jload(os.path.join(RAW, 'sa_paths.json'), {}) or {}
    done = 0
    for c in (companies()[::-1] if reverse else companies()):
        p = os.path.join(RAW, 'fin', safe(c['id']) + '.json')
        old = jload(p, {}) or {}
        if old.get('fetched') and (TODAY - dt.date.fromisoformat(old['fetched'])).days < days and old.get('annual'):
            continue
        if limit and done >= limit:
            break
        base = sa_base(c, paths)
        st = get(f'https://stockanalysis.com/{base}/statistics/', f'sa-stats:{base}')
        if not st:
            log('  ! stockanalysis 없음', c['id'], base)
            continue
        paths[c['id']] = base
        rec = {'id': c['id'], 'sa': base, 'fetched': TODAY.isoformat()}
        rec.update(parse_stats(st))
        time.sleep(1.2)
        a = get(f'https://stockanalysis.com/{base}/financials/', f'sa-annual:{base}')
        rec['annual'] = parse_fin(a) if a else None
        time.sleep(1.2)
        q = get(f'https://stockanalysis.com/{base}/financials/?p=quarterly', f'sa-quarterly:{base}')
        rec['quarterly'] = parse_fin(q) if q else None
        time.sleep(1.2)
        if not old.get('about') or (old.get('about_fetched') or '') < (TODAY - dt.timedelta(days=90)).isoformat():
            rec['about'] = fetch_overview(base)
            rec['about_fetched'] = TODAY.isoformat()
            time.sleep(1.2)
        else:
            rec['about'], rec['about_fetched'] = old.get('about'), old.get('about_fetched')
        if not rec['annual'] and old.get('annual'):
            rec['annual'] = old['annual']
        if not rec['quarterly'] and old.get('quarterly'):
            rec['quarterly'] = old['quarterly']
        jsave(p, rec)
        done += 1
        log('fin', c['id'], (rec['annual'] or {}).get('ccy'), len((rec['annual'] or {}).get('date', [])), len((rec['quarterly'] or {}).get('date', [])))
    jsave(os.path.join(RAW, 'sa_paths.json'), paths)
    log('fin 갱신', done)


# ---------------- 뉴스 ----------------
TAGS = [  # (단어들, 분류, 읽는 법)
    (['실적', '분기', '매출', 'earnings', 'revenue', 'quarter', 'profit'], '실적', '시장 예상과의 차이와 다음 분기 가이던스가 주가를 움직인다. 매출보다 이익률·가이던스 변화를 먼저 본다.'),
    (['가이던스', '전망', 'guidance', 'outlook', 'forecast'], '가이던스', '회사가 제시한 전망 상향은 이익 추정치 상향 → 적정가 상승, 하향은 반대. 정상화 이익 가정을 다시 확인.'),
    (['인수', '합병', 'M&A', 'acquire', 'acquisition', 'merger', 'deal'], '인수합병', '인수가격이 이익 대비 비싸면 희석·부채 부담, 싸거나 시너지가 크면 장기 이익 증가. 자금 조달 방식(현금·주식)을 확인.'),
    (['자사주', '배당', 'buyback', 'dividend', 'repurchase'], '주주환원', '자사주 매입·배당 증가는 주당가치 개선 신호. 이익 대비 지속 가능한 규모인지(배당성향·FCF) 확인.'),
    (['규제', '소송', '제재', '관세', 'tariff', 'lawsuit', 'antitrust', 'regulat', 'probe', 'fine'], '규제·소송', '일회성 벌금인지 사업 구조를 바꾸는 규제인지 구분. 후자면 정상화 이익 자체를 낮춰야 한다.'),
    (['AI', '인공지능', '데이터센터', 'data center', 'GPU'], 'AI·투자', 'AI 관련 수요는 매출 성장률 가정에 반영. 설비투자 증가가 FCF를 얼마나 깎는지도 같이 본다.'),
    (['신약', '임상', 'FDA', 'trial', 'approval'], '신약·승인', '승인·임상 성공은 해당 제품의 최대 매출 × 성공 확률만큼 가치 상승. 실패는 반대.'),
    (['목표주가', '투자의견', 'upgrade', 'downgrade', 'price target', 'rating'], '증권가 의견', '목표주가 변경은 근거(이익 추정 변경인지 배수 변경인지)를 확인. 단독으로는 약한 신호.'),
    (['CEO', '경영진', '사임', 'resign', 'appoint', 'steps down'], '경영진', '창업자·핵심 경영진 교체는 전략 변화 가능성. 후임의 과거 실적과 시장 반응을 확인.'),
]


def tag_news(title):
    tl = title.lower()
    for words, tag, how in TAGS:
        if any(w.lower() in tl for w in words):
            return tag, how
    return '일반', '사업·주가에 직접 영향이 큰 소식인지(이익·성장률·위험 중 무엇을 바꾸는지) 먼저 판단.'


def gnews(q, hl, gl, n=5):
    url = f'https://news.google.com/rss/search?q={urllib.parse.quote(q)}+when:30d&hl={hl}&gl={gl}&ceid={gl}:{hl.split("-")[0]}'
    t = get(url, 'google-news')
    if not t:
        return []
    out = []
    try:
        root = ET.fromstring(t)
    except ET.ParseError:
        return []
    for it in root.iter('item'):
        title = (it.findtext('title') or '').strip()
        src = it.find('source')
        try:
            d = dt.datetime.strptime(it.findtext('pubDate') or '', '%a, %d %b %Y %H:%M:%S %Z').date().isoformat()
        except ValueError:
            d = ''
        tag, how = tag_news(title)
        out.append({'t': title, 'u': it.findtext('link'), 'd': d, 's': src.text if src is not None else '', 'tag': tag, 'how': how})
        if len(out) >= n:
            break
    return out


def part_news():
    news = jload(os.path.join(OUT, 'news.json'), {}) or {}  # 일부만 받을 때도 나머지 회사 뉴스는 유지
    news['_asof'] = TODAY.isoformat()
    for c in companies():
        ko = gnews(f'"{c["name_ko"]}"', 'ko', 'KR', 4)
        en_name = c.get('name') or c['id']
        en = gnews(f'"{en_name}" stock', 'en-US', 'US', 4)
        news[c['id']] = sorted(ko + en, key=lambda x: x['d'], reverse=True)
        time.sleep(0.6)
    ids = {c['id'] for c in jload(os.path.join(CFG, 'companies.json'))['companies']}
    news = {k: v for k, v in news.items() if k in ids or k == '_asof'}
    jsave(os.path.join(OUT, 'news.json'), news)
    log('news', len(news) - 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--part', default='all')
    ap.add_argument('--days', type=int, default=6)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--only', default='', help='쉼표로 회사 id 제한(시험용)')
    ap.add_argument('--reverse', action='store_true', help='재무를 목록 끝에서부터(두 번째 수집기를 함께 돌릴 때)')
    a = ap.parse_args()
    if a.only:
        keep = set(a.only.split(','))
        _c = companies()
        companies = lambda: [c for c in _c if c['id'] in keep]  # noqa
    parts = ['fx', 'macro', 'prices', 'fin', 'news'] if a.part == 'all' else a.part.split(',')
    for p in parts:
        log('==', p)
        {'fx': part_fx, 'macro': part_macro, 'prices': part_prices,
         'fin': lambda: part_fin(a.days, a.limit, a.reverse), 'news': part_news}[p]()
