"""사업보고서 'II. 사업의 내용' 표 읽기 — 넥센타이어 AI 리포트(2026-11-29) 역엔지니어링 (채진 12/26 요청)

리포트가 각 연도 사업보고서에서 가져온 숫자를 모든 회사에 대해 같은 방식으로 뽑는다.
  · 공장(사업장)별 생산능력 · 생산실적 · 가동률            → 공장별 생산능력 누적 막대 + 가동률 선
  · 주요 제품 가격변동추이(매출평균가격, ASP)                → 판매가격(P) × 판매량(Q = 매출 ÷ ASP 역산)
  · 매출실적의 내수/수출·지역 구분                         → 지역별 매출 누적 막대 + 핵심 지역 비중 선
  · 연구개발비용과 매출 대비 비율
  · 주요 원재료 가격변동추이
한 해 보고서에는 보통 3개 연도(제N기·제N-1기·제N-2기)가 있어서, 여러 해 보고서를 합치면 10년이 된다.

입력: raw/report/<코드>.json 의 docs.business(PC/Actions가 받은 최근 사업보고서 본문, collect_dart.py)
      + raw/anat/<코드>.json (scripts/report/anatomy_fetch.py가 Actions에서 받은 과거 연도 본문을 이 파일의 parse()로 읽은 결과)
출력: docs/report/data/anat/<코드>.json
본문 텍스트는 collect_dart._xml_to_text 형식(셀 앞에 ' | ', 행 구분이 사라진 셀 나열)이라 '기간 머리글 수 k'로 행을 다시 묶는다."""
import json, re, sys, glob, os, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw/report"
HIST = ROOT / "raw/anat"
OUT = ROOT / "docs/report/data/anat"

NUM = re.compile(r"^[△\-\(]?\s*[\d,]+(\.\d+)?\s*\)?%?$")
PERIOD = re.compile(r"^(제\s*\d+\s*(\(당\)|\(전\))?\s*기|(19|20)\d\d\s*년?|FY\s*(19|20)\d\d|당\s*기(말)?$|전\s*기(말)?$|전\s*전\s*기(말)?$)")
UNIT = re.compile(r"\(?\s*단위\s*[:：]\s*([^)\n|]+)\)?")


def cells(seg):
    """' | '로 시작하는 셀과 그 밖의 문장을 순서대로 나열."""
    out = []
    for part in re.split(r"\s*\|\s*", seg):
        part = part.strip()
        if "\n" in part:   # 표 마지막 셀 뒤에 붙은 본문 문장을 떼어낸다
            a, b = part.split("\n", 1)
            if isnum(a.strip()) or re.fullmatch(r"[\d.]+\s*%", a.strip()):
                out.append(a.strip()); part = b
        s = re.sub(r"\s+", " ", part).strip()
        if re.fullmatch(r"(?:[가-힣]\s)+[가-힣]", s):   # '합 계', '유 지 류' → '합계', '유지류'
            s = s.replace(" ", "")
        if s:
            out.append(s)
    return out


def num(s):
    s = s.replace(",", "").replace(" ", "")
    neg = s.startswith("△") or s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("△-()%")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def isnum(s):
    return bool(NUM.match(s.strip())) or s.strip() in ("-", "–")


def period_year(h, fy, idx):
    """머리글 → 회계연도. '2025년' 은 그대로, '제68기' 는 순서(idx=0이 당기)로."""
    m = re.search(r"((19|20)\d\d)", h)
    if m:
        return int(m.group(1))
    return fy - idx


def find_sections(t, key, span=2600, notpre=None):
    """제목 키워드 뒤 span 글자. 같은 키워드가 여러 번 나오면 모두. 표 머리(단위)가 가까운 것부터."""
    res = []
    for m in re.finditer(key, t):
        if notpre and re.search(notpre, t[max(0, m.start() - 30): m.start()]):
            continue
        seg = t[m.start(): m.start() + span]
        nx = re.search(r"\n\s*(\d{1,2}\.|[가-하]\.|\(\d\)|\d\))\s*[가-힣]", seg[60:])   # 다음 제목에서 끊는다
        if nx:
            seg = seg[: 60 + nx.start()]
        u = seg.find("단위")
        if not (0 <= u < 500):
            pm = re.search(r"\|\s*(제\s*\d+\s*기|20\d\d\s*년)", seg[:450])
            if not pm:
                continue
            u = 600 + pm.start()
        res.append((u, m.start(), seg))
    res.sort()
    return [g for _, _, g in res]


def period_table(seg, fy, want_amount=False, want_sub=None):
    """기간 열이 있는 표 → {'unit', 'years':[..], 'rows':[(path, [v..])]}. 첫 번째 표만."""
    cs = cells(seg)
    unit = ""
    um = UNIT.search(seg[:400])
    if um:
        unit = um.group(1).strip()
    # 기간 머리글 찾기: 연속된 PERIOD 셀
    i = 0
    hdr = None
    while i < len(cs):
        if PERIOD.match(cs[i]):
            j = i
            while j < len(cs) and PERIOD.match(cs[j]):
                j += 1
            if j - i >= 2:
                hdr = (i, j)
                break
            i = j
        i += 1
    if not hdr:
        return None
    ps = cs[hdr[0]:hdr[1]]
    k = len(ps)
    years = [period_year(p, fy, n) for n, p in enumerate(ps)]
    # 기간마다 하위 열(수량·금액, 금액·비중 …)이 있는 표: 첫 하위 열(수량/금액)만 쓴다
    i = hdr[1]
    while i < len(cs) and re.fullmatch(r"단\s*위|비\s*고|주요\s*매입처|구\s*분|당기|전기", cs[i]):
        i += 1
    sub = []
    while i < len(cs) and re.fullmatch(r"수\s*량|금\s*액|비\s*중(\(%\))?|비율|단가|매출액|금액\(.*\)|수량\(.*\)", cs[i]):
        sub.append(cs[i]); i += 1
    m = len(sub) // k if sub and len(sub) % k == 0 else 1
    pick = 0
    if m > 1 and want_amount and any(re.match(r"금\s*액", x) for x in sub[:m]):
        pick = next(n for n, x in enumerate(sub[:m]) if re.match(r"금\s*액", x))
    if m > 1 and want_sub and any(re.search(want_sub, x) for x in sub[:m]):
        pick = next(n for n, x in enumerate(sub[:m]) if re.search(want_sub, x))
    rows, group = [], []
    while i < len(cs):
        c = cs[i]
        if c.startswith("※") or c.startswith("주)") or c.startswith("(*") or re.match(r"^\(\d\)|^[가-하]\.\s|^\d\.\s|^\d\)", c) or PERIOD.match(c) or re.search(r"단\s*위\s*[:：]", c):
            break
        if isnum(c):
            run = []
            while i < len(cs) and isnum(cs[i]) and len(run) < k * m:
                run.append(cs[i]); i += 1
            if len(run) == k * m and group:
                rows.append((group[:], [num(x) for x in run[pick::m]]))
                group = []
            elif len(run) != k * m:
                group = []
            continue
        if len(c) > 60:   # 긴 문장 = 표 끝
            if rows:
                break
        group.append(c)
        i += 1
    if not rows:
        return None
    return {"unit": unit, "years": years, "rows": rows}


def parse_customers(t, fy):
    """주요 매출처(고객) 표 — 이엔에프 리포트 '고객 집중'(상위 고객 매출 비중). 비중 열이 있으면 비중, 없으면 금액."""
    for seg in find_sections(t, r"주요\s*(매출처|고객|거래처)", 2400):
        tb = period_table(seg, fy, want_sub=r"비\s*중|비율")
        if not tb or not tb["rows"]:
            continue
        hasr = bool(re.search(r"\|\s*비\s*중|\|\s*비율|\(%\)|단위\s*[:：]\s*%", seg[:900]))
        rows = []
        for path, vals in tb["rows"]:
            nm = path[-1] if path else ""
            if not nm or re.search(r"원재료|매입|구\s*분|품목", " ".join(path)):
                continue
            rows.append([" · ".join(path)[-40:], vals])
        if not rows:
            continue
        pctlike = all(all(v is None or 0 <= v <= 100 for v in r[1]) for r in rows)
        if not pctlike:
            continue   # 금액만 있는 표는 매출 대비 비중을 알 수 없어 쓰지 않는다
        CUST = r"[A-Z]사|㈜|\(주\)|주식회사|Inc|Corp|Ltd|LLC|GmbH|고객|삼성|현대|기아|LG|SK|엘지|Google|Apple|Meta|Amazon|Tesla|GM|Ford|BMW|Toyota|Intel|TSMC|한국전력|KPX|공사|롯데|CJ|쿠팡|이마트|포스코|정부|조달청"
        named = [r for r in rows if re.search(CUST, r[0].split(" · ")[-1]) and not re.search(r"합\s*계|총\s*계|소\s*계|^계$", r[0])]
        if not named or len(named) < len(rows) / 2:
            continue
        return {"unit": "%", "years": tb["years"], "rows": [[r[0].split(" · ")[-1][:30], r[1]] for r in named[:8]]}
    return None


def parse_share(t, fy):
    """시장점유율 표(넥센 리포트 '경쟁 구도' 쪽): 기간 열 + % 값. 표가 설명 앞이나 뒤에 있어 앞뒤로 본다."""
    out, seen = [], set()
    for m in re.finditer(r"점유율", t):
        a = max(0, m.start() - 700)
        win = t[a: m.start() + 1000]
        if len(re.findall(r"\|\s*[\d.]+\s*%", win)) < 2:
            continue
        for hm in re.finditer(r"\|\s*(제\s*\d+\s*(\(당\)|\(전\))?\s*기|(19|20)\d\d\s*년?|당\s*기)\s*\n?\s*\|", win):
            st = a + hm.start()
            if st in seen:
                continue
            prev = re.split(r"\s*\|\s*", t[max(0, st - 40): st].strip())[-1].strip()
            if PERIOD.match(prev):   # 머리글 중간
                continue
            # 머리글 바로 앞의 '구분/제품' 셀부터
            pre = t.rfind("\n", max(0, st - 120), st)
            seg = t[(pre if pre > 0 else st): st + 1200]
            tb = period_table(seg, fy)
            seen.add(st)
            if not tb:
                continue
            rows = [(p, v) for p, v in tb["rows"] if not re.search(r"연구개발|영업이익률|가동률|성장률|증가율|비용", " ".join(p)) and all(x is None or 0 <= x <= 100 for x in v) and any(x for x in v)]
            pct = re.findall(r"\|\s*[\d.]+\s*%", seg[:900])
            if len(rows) < 1 or len(pct) < len(tb["years"]):
                continue
            note = re.search(r"※\s*([^\n|]{5,160})", t[st: st + 700])
            ctx = re.sub(r"\s+", " ", t[max(0, st - 160): st]).strip()
            ctx = re.split(r"[.)\]]\s|\|", ctx)[-1][-60:].strip()
            key = json.dumps(rows[:3])
            if key in seen:
                break
            seen.add(key)
            out.append({"years": tb["years"], "rows": [[" · ".join(p)[:40], v] for p, v in rows[:12]],
                        "note": note.group(1).strip() if note else "", "ctx": ctx})
            break
        if len(out) >= 4:
            break
    return out or None


TOTAL = re.compile(r"^(합\s*계|총\s*계|계|소\s*계|합계|Total)$|계$")


def label(path, prefer=r"공장|사업장|사업소|공 장|라인|Plant|plant|FAB|팹|센터|법인"):
    for p in path:
        if re.search(prefer, p):
            return p
    return path[0]


def parse_capacity(t, fy):
    out = {}
    for key, nm in (("생산능력", "capacity"), ("생산실적", "production")):
        best = None
        cands, seen = [], set()
        for seg in find_sections(t, key)[:8]:
            tb = period_table(seg, fy)
            if not tb:
                continue
            sig = json.dumps(tb["rows"], ensure_ascii=False)
            if sig in seen or (nm == "production" and out.get("capacity") and tb["rows"] == out["capacity"].get("_rows")):
                continue
            seen.add(sig)
            pl = sum(1 for pth, _ in tb["rows"] if any(re.search(r"공장|사업장|사업소|라인|FAB|팹|Plant", x) for x in pth))
            money = 1 if re.search(r"백만원|천원|억원", tb["unit"]) and not re.search(r"[개대톤ton]", tb["unit"]) else 0
            big = max((abs(v or 0) for _, vs in tb["rows"] for v in vs), default=0)
            cands.append(((pl, -money, len(tb["rows"]), big), tb))
        if cands:
            best = max(cands, key=lambda x: x[0])[1]
        if not best:
            continue
        plants, total, ctx = {}, None, None
        PL = r"공장|사업장|사업소|공 장|라인|Plant|plant|FAB|팹|센터"
        for path, vals in best["rows"]:
            path = [p for p in path if not re.fullmatch(r"[A-Za-z㎏㎡/,\s]+|[가-힣]{0,2}\s*,\s*[가-힣]+|천\s*\w+,\s*\w+|ton.*|kg.*|KL.*|톤.*,.*", p)] or path
            hit = next((p for p in path if re.search(PL, p)), None)
            if hit:
                ctx = hit
            lb = hit or ctx or label(path)
            if TOTAL.search(path[-1]) or TOTAL.search(lb):
                if total is None and not re.search(r"\(주\)|㈜", " ".join(path)):
                    total = vals
                continue
            nm2 = lb
            if nm2 in plants:  # 같은 공장 여러 품목 → 합산
                plants[nm2] = [(a or 0) + (b or 0) for a, b in zip(plants[nm2], vals)]
            else:
                plants[nm2] = vals
        out[nm] = {"unit": best["unit"], "years": best["years"], "plants": plants, "total": total, "_rows": best["rows"]}
    # 가동률: '평균가동률' 표의 % 값 (당기만)
    util = {}
    for seg in find_sections(t, r"가동률", 2200):
        if "평균가동률" not in seg and "가동률" not in seg[:40]:
            continue
        cs = cells(seg)
        grp = []
        for c in cs:
            if re.match(r"^[\d.]+\s*%$", c):
                if grp:
                    util[label(grp)] = float(c.rstrip("% "))
                grp = []
            elif isnum(c):
                continue
            elif len(c) < 40:
                grp = [c] if not grp or isnum(grp[-1]) else grp + [c]
                grp = grp[-2:]
            if c.startswith("※") and util:
                break
        if util:
            break
    if util:
        tot = next((v for k, v in util.items() if TOTAL.search(k)), None)
        out["util"] = {"fy": fy, "plants": {k: v for k, v in util.items() if not TOTAL.search(k)}, "total": tot}
    return out


def parse_asp(t, fy):
    for seg in find_sections(t, r"가격변동\s*추이|가격\s*변동\s*추이", 1800, notpre=r"원\s*재료|원료|매입"):
        tb = period_table(seg, fy)
        if not tb:
            continue
        basis = "매출평균가격" if re.search(r"매출평균|평균판매|매출액\s*÷|매출수량", seg) else ""
        items = {}
        for path, vals in tb["rows"]:
            nm = " ".join(p for p in path if not re.search(r"사업부문|부문$|\(주\)|㈜|주식회사", p)) or path[-1]
            items[nm[:40]] = vals
        return {"unit": tb["unit"], "years": tb["years"], "items": items, "basis": basis}
    return None


REG = r"내수|국내|한국|수출|해외|미주|미국|북미|유럽|중국|일본|아시아|동남아|중동|중남미|남미|아프리카|오세아니아|기타지역|CIS|러시아|인도|베트남|홍콩|대만"


def parse_sales(t, fy):
    for seg in find_sections(t, r"매출\s*실적", 3600):
        tb = period_table(seg, fy)
        if not tb:
            continue
        reg, tot = {}, None
        for path, vals in tb["rows"]:
            last = path[-1]
            if TOTAL.search(last):
                if len(path) == 1:
                    tot = vals
                continue
            m = re.fullmatch(r"\s*(" + REG + r")\s*(\(.*\))?\s*", last)
            if m:
                k = m.group(1)
                k = {"국내": "내수", "한국": "내수", "해외": "수출"}.get(k, k) if k in ("국내", "한국", "해외") else k
                reg[k] = [(a or 0) + (b or 0) for a, b in zip(reg.get(k, [0] * len(vals)), vals)]
        if len(reg) >= 2:
            return {"unit": tb["unit"], "years": tb["years"], "regions": reg, "total": tot}
    return None


def parse_rnd(t, fy):
    for seg in find_sections(t, r"연구개발\s*비용", 2200):
        tb = period_table(seg, fy)
        if not tb:
            continue
        cost = ratio = None
        for path, vals in tb["rows"]:
            j = " ".join(path)
            if cost is None and re.search(r"연구개발비용\s*(계|합계|총계)|^합\s*계|연구개발비\s*계", j):
                cost = vals
            if ratio is None and re.search(r"비율|매출액", j):
                ratio = vals
        if cost is None and tb["rows"]:
            cost = tb["rows"][0][1]
        if cost:
            return {"unit": tb["unit"], "years": tb["years"], "cost": cost, "ratio": ratio}
    return None


def parse_rawprice(t, fy):
    for seg in find_sections(t, r"원\s*재료[^\n]{0,12}가격\s*변동\s*추이|원재료\s*가격\s*변동", 1800):
        tb = period_table(seg, fy)
        if not tb:
            continue
        items = {}
        for path, vals in tb["rows"]:
            items[" ".join(path)[:40]] = vals
        return {"unit": tb["unit"], "years": tb["years"], "items": items}
    return None


SGA_ITEMS = r"급여|퇴직|복리후생|운반비|운송|지급수수료|광고|판매촉진|판촉|감가상각|무형자산상각|경상연구|연구개발|임차료|여비|통신|세금과공과|대손|수출|보관|포장|수수료|용역|교육|접대|소모품|차량|보험|견본"


def parse_sga(t, fy):
    """연결재무제표 주석의 판매비와관리비 내역(당기·전기) → 큰 항목과 급변 항목."""
    best = None
    for seg in find_sections(t, r"판매비\s*와\s*관리비|판매비\s*및\s*관리비|판매관리비", 3000)[:12]:
        tb = period_table(seg, fy)
        if not tb or len(tb["rows"]) < 4:
            continue
        hits = sum(1 for p, _ in tb["rows"] if re.search(SGA_ITEMS, " ".join(p)))
        if hits < 3:
            continue
        if not best or hits > best[0]:
            best = (hits, tb)
    if not best:
        return None
    tb = best[1]
    items, tot = {}, None
    for p, v in tb["rows"]:
        nm = re.sub(r"\s+", "", p[-1])
        if TOTAL.search(nm) or re.search(r"^합계|^계$", nm):
            tot = v
            continue
        if nm not in items:
            items[nm[:20]] = v
    return {"unit": tb["unit"], "years": tb["years"], "items": items, "total": tot}


def parse_region_note(t, fy):
    """주석 부문정보의 지역별 매출(당기·전기)."""
    for seg in find_sections(t, r"지역별\s*(정보|매출|수익)|지역에\s*대한\s*정보|지리적\s*정보", 2600)[:10]:
        tb = period_table(seg, fy)
        if not tb:
            continue
        reg = {}
        for p, v in tb["rows"]:
            last = re.sub(r"\s+", "", p[-1])
            if TOTAL.search(last) or re.search(r"조정|제거|내부", last):
                continue
            if re.search(REG + r"|미주|구주|기타|아메리카|유럽|Asia|America|Europe", last) and len(last) <= 14:
                reg[last] = v
        if len(reg) >= 2:
            return {"unit": tb["unit"], "years": tb["years"], "regions": reg}
    return None


def parse_custnote(t, fy):
    """주석 '주요 고객에 대한 정보'(매출의 10% 이상 외부 고객) — 금액. 화면에서 그해 매출로 나눠 비중을 낸다."""
    for seg in find_sections(t, r"주요\s*(외부\s*)?고객에\s*대한\s*정보|매출액의\s*10\s*%\s*이상", 2000)[:6]:
        tb = period_table(seg, fy)
        if not tb:
            continue
        cu = {}
        for p, v in tb["rows"]:
            last = re.sub(r"\s+", " ", p[-1]).strip()
            if TOTAL.search(last.replace(" ", "")) or len(last) > 24:
                continue
            if re.search(r"고객|[A-Z]\s*사|㈜|Inc|Corp|Ltd", last):
                cu[last] = v
        if cu:
            return {"unit": tb["unit"], "years": tb["years"], "items": cu}
    return None


# ---------------------------------------------------------------- 열 머리글 표(주석): 종속기업 요약재무·특수관계자 거래·차입금 만기
def col_table(seg, need, maxrows=40):
    """열 머리글이 항목명인 표 → {'unit', 'cols':[..], 'rows':[(label, [v..])]}.
    머리글 = need(정규식)에 맞는 셀이 들어 있는 연속된 글자 셀 묶음. 행 = 글자 셀(이름) 뒤에 열 수만큼 숫자."""
    cs = cells(seg)
    unit = ""
    um = UNIT.search(seg[:600])
    if um:
        unit = um.group(1).strip()
    i = 0
    while i < len(cs):
        if re.search(need, cs[i]) and not isnum(cs[i]) and len(cs[i]) <= 30:
            a = i
            while a > 0 and not isnum(cs[a - 1]) and len(cs[a - 1]) <= 30 and not re.search(r"단\s*위", cs[a - 1]) and i - a < 3:
                a -= 1
            b = i
            while b + 1 < len(cs) and not isnum(cs[b + 1]) and len(cs[b + 1]) <= 30:
                b += 1
            hdr = cs[a: b + 1]
            break
        i += 1
    else:
        return None
    # 첫 머리글이 이름 열(회사명·구분·특수관계자)이면 숫자 열은 나머지
    n = 0
    while b + 1 + n < len(cs) and isnum(cs[b + 1 + n]):
        n += 1
    LBL = r"회사|법인|구\s*분|특수관계|기업명|종속|관계|명\s*칭|차입처|종류|과\s*목|내\s*역|소재지|업종"
    off = 0
    while off < min(2, len(hdr)) and re.search(LBL, hdr[off]) and not re.search(need, hdr[off]):
        off += 1
    if n < 2 or n > 12 or len(hdr) < off + n:
        return None
    cols, first = hdr[off: off + n], hdr[off + n:]   # 머리글 뒤에 붙은 글자 셀 = 첫 행 이름
    k = n
    rows, name, j = [], list(first), b + 1
    while j < len(cs) and len(rows) < maxrows:
        c = cs[j]
        if c.startswith("※") or c.startswith("(*") or re.match(r"^\(\d+\)\s*[가-힣]|^\d{1,2}\.\s*[가-힣]|^[가-하]\.\s", c) or len(c) > 80:
            if rows:
                break
        if isnum(c):
            run = []
            while j < len(cs) and isnum(cs[j]) and len(run) < k:
                run.append(cs[j]); j += 1
            if len(run) == k and name:
                rows.append((" ".join(name[-2:]).strip(), [num(x) for x in run]))
            name = []
            continue
        if re.search(need, c) and rows:   # 다음 표 머리글
            break
        name.append(c)
        j += 1
    if not rows:
        return None
    return {"unit": unit, "cols": cols, "rows": rows}


def parse_subs(t, fy):
    """주석 '종속기업 요약재무정보' — 법인별 매출·당기순손익(이엔에프 리포트 8쪽 해외 법인 손익)."""
    for seg in find_sections(t, r"종속기업[^\n|]{0,12}요약\s*재무\s*정보|종속기업의\s*요약\s*재무", 6000)[:4]:
        tb = col_table(seg, r"매출|수익|당기순|순손익|순이익", 60)
        if not tb:
            continue
        ci = {n: i for i, n in enumerate(tb["cols"])}
        def col(rx):
            return next((i for n, i in ci.items() if re.search(rx, n.replace(" ", ""))), None)
        ir, ini, ia = col(r"^매출|영업수익|^수익"), col(r"당기순|순손익|순이익"), col(r"^자산")
        if ir is None and ini is None:
            continue
        out = {}
        for nm, v in tb["rows"]:
            nm = re.sub(r"\(\*\d*\)|\(주\d*\)", "", nm).strip()
            if not nm or TOTAL.search(nm.replace(" ", "")) or len(nm) > 50:
                continue
            out[nm[:40]] = {"rev": v[ir] if ir is not None else None, "ni": v[ini] if ini is not None else None, "assets": v[ia] if ia is not None else None}
        if out:
            return {"unit": tb["unit"], "fy": fy, "items": out}
    return None


def parse_related(t, fy):
    """주석 '특수관계자와의 거래' — 상대방별 매출(판매)·매입(구입). 당기 표 하나(첫 표)."""
    for seg in find_sections(t, r"특수관계자와의\s*(주요\s*)?거래|특수관계자\s*거래\s*내역", 5000)[:4]:
        tb = col_table(seg, r"매출|매입|판매|구매|구입", 40)
        if not tb:
            continue
        ci = list(enumerate(tb["cols"]))
        sale = [i for i, n in ci if re.search(r"매출|판매|수익", n)]
        buy = [i for i, n in ci if re.search(r"매입|구매|구입|원재료|상품", n)]
        if not sale and not buy:
            continue
        out = {}
        for nm, v in tb["rows"]:
            nm = re.sub(r"\(\*\d*\)", "", nm).strip()
            if not nm or TOTAL.search(nm.replace(" ", "")) or len(nm) > 50:
                continue
            out[nm[:40]] = {"sale": sum(v[i] or 0 for i in sale) if sale else None, "buy": sum(v[i] or 0 for i in buy) if buy else None}
        if out:
            return {"unit": tb["unit"], "fy": fy, "items": out}
    return None


def debtmat_ok(dm):
    bk = [c for c in dm.get("cols", []) if not re.fullmatch(r"(합\s*계|총\s*계|계|장부\s*금액|계약상\s*현금흐름)", c.strip())]
    return bool(bk) and not any("구간" in c or not re.search(r"년|개월|이내|이하|초과|미만", c) for c in bk)


def parse_debtmat(t, fy):
    """주석 차입금(사채 포함) 만기 — '1년 이내 · 1~2년 · 2~5년 · 5년 초과' 같은 열."""
    for seg in find_sections(t, r"(차입금|사채|금융부채)[^\n|]{0,20}(상환\s*계획|만기\s*(분석|구조)?|상환\s*일정)|유동성\s*위험", 4000)[:6]:
        tb = col_table(seg, r"1년\s*(이내|미만|이하)|1년\s*~|3개월|6개월", 20)
        if not tb:
            continue
        bk = [c for c in tb["cols"] if not re.fullmatch(r"(합\s*계|총\s*계|계|장부\s*금액|계약상\s*현금흐름)", c.strip())]
        if not bk or any("구간" in c or not re.search(r"년|개월|이내|이하|초과|미만", c) for c in bk):
            continue   # 머리글이 만기 구간이 아니면(표가 섞여 읽힘) 버린다
        rows = [(nm, v) for nm, v in tb["rows"] if re.search(r"차입|사채|합\s*계|총\s*계|리스", nm)]
        if rows:
            return {"unit": tb["unit"], "fy": fy, "cols": tb["cols"], "rows": rows[:8]}
    return None


def parse_notes(t, fy):
    r = {}
    for k, f in (("sga", parse_sga), ("region", parse_region_note), ("custnote", parse_custnote), ("subs", parse_subs), ("related", parse_related), ("debtmat", parse_debtmat)):
        try:
            v = f(t, fy)
        except Exception:  # noqa: BLE001
            v = None
        if v:
            r[k] = v
    return r


def parse(text, fy):
    """사업의 내용 본문 하나 → 표 묶음."""
    t = text or ""
    r = {"fy": fy}
    r.update(parse_capacity(t, fy))
    for k in ("capacity", "production"):
        if k in r:
            r[k].pop("_rows", None)
    for k, f in (("asp", parse_asp), ("sales", parse_sales), ("rnd", parse_rnd), ("rawprice", parse_rawprice)):
        try:
            v = f(t, fy)
        except Exception:  # noqa: BLE001
            v = None
        if v:
            r[k] = v
    try:
        cu = parse_customers(t, fy)
    except Exception:  # noqa: BLE001
        cu = None
    if cu:
        r["customers"] = cu
    try:
        sh = parse_share(t, fy)
    except Exception:  # noqa: BLE001
        sh = None
    if sh:
        r["share"] = sh
    return r


# ---------------------------------------------------------------- 여러 해 합치기
def series(objs, key, sub):
    """[{years, sub:{name:[v..]}}] (최근 보고서가 앞) → {name:{year:v}} — 같은 해는 최근 보고서 값을 쓴다(재작성 반영)."""
    out = {}
    for o in objs:
        b = o.get(key)
        if not b or not b.get(sub):
            continue
        for nm, vals in b[sub].items():
            for y, v in zip(b["years"], vals):
                if v is None:
                    continue
                out.setdefault(nm, {}).setdefault(str(y), v)
    return out


def merge(parsed):
    ps = sorted(parsed, key=lambda p: -p["fy"])
    res = {}
    for key, sub in (("capacity", "plants"), ("production", "plants"), ("asp", "items"), ("sales", "regions"), ("rawprice", "items"), ("sga", "items"), ("region", "regions"), ("custnote", "items")):
        s = series(ps, key, sub)
        if s:
            unit = next(p[key]["unit"] for p in ps if p.get(key))
            res[key] = {"unit": unit, "series": s}
            if key in ("capacity", "production", "sales"):
                tot = {}
                for p in ps:
                    b = p.get(key)
                    if b and b.get("total"):
                        for y, v in zip(b["years"], b["total"]):
                            if v is not None:
                                tot.setdefault(str(y), v)
                if tot:
                    res[key]["total"] = tot
    ut = {}
    for p in ps:
        u = p.get("util")
        if u:
            ut[str(u["fy"])] = {"plants": u["plants"], "total": u["total"]}
    if ut:
        res["util"] = ut
    rd = {}
    for p in ps:
        b = p.get("rnd")
        if not b:
            continue
        for i, y in enumerate(b["years"]):
            c = b["cost"][i] if i < len(b["cost"]) else None
            r = b["ratio"][i] if b.get("ratio") and i < len(b["ratio"]) else None
            if c is not None:
                rd.setdefault(str(y), {"cost": c, "ratio": r})
    for k in ("related", "debtmat"):   # 최신 보고서 것만(만기표는 머리글이 만기 구간인 것만)
        q = next((p[k] for p in ps if p.get(k) and (k != "debtmat" or debtmat_ok(p[k]))), None)
        if q:
            res[k] = q
    sb = [p["subs"] for p in ps if p.get("subs")]
    if sb:
        hist = {}
        for q in sb:
            for nm, v in q["items"].items():
                hist.setdefault(nm, {}).setdefault(str(q["fy"]), {"rev": v.get("rev"), "ni": v.get("ni")})
        res["subs"] = {"unit": sb[0]["unit"], "fy": sb[0]["fy"], "items": sb[0]["items"], "hist": hist,
                       "units": {str(q["fy"]): q["unit"] for q in sb}}
    cu = next((p for p in ps if p.get("customers")), None)
    if cu:
        res["customers"] = dict(cu["customers"], fy=cu["fy"])
    sh = next((p["share"] for p in ps if p.get("share")), None)
    if sh:
        res["share"] = {"fy": next(p["fy"] for p in ps if p.get("share")), "tables": sh}
    if rd:
        res["rnd"] = {"unit": next(p["rnd"]["unit"] for p in ps if p.get("rnd")), "years": rd}
    return res


def build_one(code):
    parsed, srcs = [], []
    hp = HIST / f"{code}.json"
    if hp.exists():
        h = json.load(open(hp, encoding="utf-8"))
        for fy, p in (h.get("years") or {}).items():
            parsed.append(p)
            if p.get("src"):
                srcs.append(p["src"])
    rp = RAW / f"{code}.json"
    if rp.exists():
        d = json.load(open(rp, encoding="utf-8"))
        docs = d.get("docs") or {}
        fy = int(d.get("docs_fy") or 0)
        if docs.get("business") and fy and not any(p["fy"] == fy for p in parsed):
            p = parse(docs["business"], fy)
            p["src"] = {"nm": docs.get("report_nm", ""), "url": docs.get("url", ""), "fy": fy}
            parsed.append(p)
            srcs.append(p["src"])
    if not parsed:
        return None
    m = merge(parsed)
    if hp.exists() and h.get("api"):
        m["api"] = h["api"]   # OpenDART 타법인출자현황·사채/CP 미상환 잔액(anatomy_fetch.py)
    if not m:
        return None
    m["code"] = code
    m["src"] = sorted({json.dumps(s, ensure_ascii=False) for s in srcs if s}, reverse=True)
    m["src"] = [json.loads(s) for s in m["src"]]
    m["built"] = dt.date.today().isoformat()
    return m


def main(codes=None):
    OUT.mkdir(parents=True, exist_ok=True)
    if codes is None and __name__ == "__main__":
        codes = [a for a in sys.argv[1:] if re.fullmatch(r"[0-9A-Z]{6}", a)]
    codes = codes or sorted({Path(p).stem for p in glob.glob(str(RAW / "*.json"))} | {Path(p).stem for p in glob.glob(str(HIST / "*.json"))})
    n = 0
    for c in codes:
        try:
            m = build_one(c)
        except Exception as e:  # noqa: BLE001
            print("실패", c, e)
            continue
        if m:
            json.dump(m, open(OUT / f"{c}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            n += 1
    print(f"[anatomy] {n}개사 → {OUT}")


if __name__ == "__main__":
    main()
