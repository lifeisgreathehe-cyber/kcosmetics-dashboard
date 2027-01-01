"""수주공시(단일판매ㆍ공급계약 체결·해지) 월별 금액 — 최근 3년(공시 목록은 2016년부터), 전 업종 대시보드 공용.

정보원: OpenDART (저장소 Secret DART_API_KEY). 2026-11-29 점검에서 GitHub Actions에서도 접속됨.
  1) 회사별 list.json (pblntf_ty=I 거래소공시, 2016년부터) — 처음 보는 회사 또는 30일 지난 회사만
  2) 전체 list.json 최근 N일 (매일 새 공시를 잡는 용도, 대시보드 종목만 골라냄)
  3) document.xml 원문 → 계약금액·최근매출액·매출액대비·계약상대·계약명·기간 추출
정정공시([기재정정] 등)는 '정정관련 공시서류제출일'로 원공시를 찾아 최종 금액으로 바꾸고, 달은 원공시 달에 둔다.
해지 공시는 해지금액을 해지 달에 음수로 따로 보여 준다.

결과: docs/<업종>/data/orders.json (화장품은 docs/data/orders.json)
캐시: raw/orders/items.json(공시별 추출값), raw/orders/text.jsonl.gz(원문 표 텍스트 — 파서를 고쳐도 다시 내려받지 않게),
      raw/orders/corp_codes.json, raw/orders/state.json

보안: 키는 URL에 넣되 URL을 절대 출력하지 않는다. 로그에는 엔드포인트 이름과 예외 종류만.
사용: python scripts/orders/collect.py [--days 10] [--max-docs 3000] [--codes 000720,010120] [--rescan] [--build-only]
"""
import argparse
import datetime as dt
import glob
import gzip
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw" / "orders"
API = "https://opendart.fss.or.kr/api"
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()
MONTHS_BACK = 36          # 화면에 보이는 달 수 (이번 달 포함)
RESCAN_DAYS = 30          # 회사별 목록을 다시 훑는 주기
HIST_FROM = "2016-01"     # 공시 목록(items)은 이때부터 모은다 — 연도별 실적 설명(이익 브리지)이 함께 씀. 월별 차트는 36개월

ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=10, help="전체 공시 목록을 며칠 전부터 볼지")
ap.add_argument("--max-docs", type=int, default=3000, help="이번 실행에서 새로 받을 원문 수 상한 (OpenDART 하루 2만 건 한도 보호)")
ap.add_argument("--max-scan", type=int, default=400, help="이번 실행에서 회사별 3년 목록을 훑을 회사 수 상한")
ap.add_argument("--codes", default="", help="쉼표로 구분한 종목코드만 (시험용)")
ap.add_argument("--rescan", action="store_true", help="모든 회사의 3년 목록을 다시 훑는다")
ap.add_argument("--build-only", action="store_true", help="내려받지 않고 캐시로 결과 파일만 다시 만든다")
A = ap.parse_args()


def log(*a):
    print(*a, flush=True)


def jload(p, d):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return d


def jsave(p, obj, indent=None):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=indent, separators=(",", ":") if indent is None else None), "utf-8")


KEY = (os.getenv("DART_API_KEY") or "").strip().split("=")[-1].strip()
CALLS = {"n": 0}
STOP = {"v": False}


def dart(endpoint, params, raw=False, tries=3):
    """OpenDART 호출. 실패해도 URL·키는 절대 찍지 않는다."""
    q = urllib.parse.urlencode(dict(params, crtfc_key=KEY))
    for i in range(tries):
        try:
            CALLS["n"] += 1
            req = urllib.request.Request(f"{API}/{endpoint}?{q}", headers={"User-Agent": "kdash-orders/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
            return b if raw else b.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            log(f"  {endpoint} 실패({i + 1}/{tries}) — {type(e).__name__}")
            time.sleep(2 * (i + 1))
    return None


# ---------------------------------------------------------------- 대시보드 종목
def universe():
    """{업종키: [회사...]}. 업종키 ''는 화장품(docs/data)."""
    out = {"": jload(ROOT / "config" / "companies.json", [])}
    for p in sorted(glob.glob(str(ROOT / "config" / "*" / "companies.json"))):
        ind = Path(p).parent.name
        if (ROOT / "docs" / ind).is_dir():
            cos = jload(p, [])
            # 1/1: 해외 주식(config/global)은 {"companies": [...]} 꼴이고 DART 공시가 없는 해외 종목이라
            # 그대로 넣으면 c["code"]에서 멈춰 12/2x부터 매일 실패했다 → 목록이 아니거나 6자리 국내 코드가 아니면 뺀다.
            if isinstance(cos, dict):
                cos = cos.get("companies") or []
            cos = [c for c in cos if isinstance(c, dict) and re.fullmatch(r"[0-9][0-9A-Z]{5}", str(c.get("code", "")))]
            if cos:
                out[ind] = cos
    return out


def data_dir(ind):
    return ROOT / "docs" / (ind or "") / "data" if ind else ROOT / "docs" / "data"


# ---------------------------------------------------------------- 공시 이름 판별
KIND_RE = re.compile(r"공급\s*계약\s*(체결|해지)")


def kind_of(nm):
    m = KIND_RE.search(nm or "")
    if not m:
        return None
    return "x" if m.group(1) == "해지" else "c"


def is_corr(nm):
    return bool(re.search(r"\[(기재|첨부)정정\]|\(정정\)", nm or ""))


# ---------------------------------------------------------------- 원문 → 표 텍스트
def doc_text(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    raw = z.read(max(z.namelist(), key=lambda nm: z.getinfo(nm).file_size))
    x = raw.decode("utf-8", "ignore")
    if "계약" not in x:
        x = raw.decode("euc-kr", "ignore")
    x = re.sub(r"(?is)<(script|style).*?</\1>", "", x)
    x = re.sub(r"(?i)</?TR[^>]*>", "\n", x)
    x = re.sub(r"(?i)<(TD|TH|TE|TU)[^>]*>", " | ", x)
    x = re.sub(r"(?i)<(P|BR|TITLE|SECTION-\d)[^>]*>", "\n", x)
    x = re.sub(r"<[^>]+>", "", x)
    x = html.unescape(x.replace("&cr;", "\n")).replace("\xa0", " ").replace("　", " ")
    x = re.sub(r"[ \t]+", " ", x)
    x = re.sub(r"\|\s*(\|\s*)+", "| ", x)          # 빈 칸 연속은 하나로
    x = re.sub(r"\n\s*\|?\s*\n", "\n", x)
    return re.sub(r"\n\s*\n+", "\n", x).strip()


# ---------------------------------------------------------------- 추출
NUM = r"(-?[\d,]{1,25}(?:\.\d+)?)"
DATE = r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})"
SEP = r"\s*(?:\(\s*원\s*\))?\s*:?\s*\|\s*"


def _num(s):
    try:
        v = float(str(s).replace(",", ""))
        return v
    except (TypeError, ValueError):
        return None


def _date(m):
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except Exception:  # noqa: BLE001
        return None


def _cell(t, label, start=0):
    """label 바로 다음 칸 글자 (빈칸·'-'면 None)."""
    m = re.compile(label + r"\s*:?\s*\|\s*([^|\n]*)").search(t, start)
    if not m:
        return None, -1
    v = m.group(1).strip(" -")
    return (v or None), m.end()


def body_part(t):
    """정정공시는 앞의 '정정사항(정정 전·후)' 표 뒤 본문을 쓴다. 본문 표가 여러 개면 마지막 것."""
    hits = [m.start() for m in re.finditer(r"(?:판매\s*[ㆍ·.]?\s*공급\s*계약\s*(?:구분|내용)|계약\s*내역)", t)]
    if not hits:
        return t
    # '1. 판매ㆍ공급계약 구분/내용'이 나오는 마지막 위치부터 (정정사항 표에도 같은 이름이 나오므로 마지막을 고름)
    firsts = [m.start() for m in re.finditer(r"(?:^|\n)\s*\|?\s*1\s*\.\s*판매\s*[ㆍ·.]?\s*공급\s*계약", t)]
    return t[firsts[-1]:] if firsts else t[hits[0]:]


def parse(t, kind):
    """원문 표 텍스트 → 추출값 dict. 금액 단위 원."""
    r = {}
    b = body_part(t)
    if kind == "x":
        m = re.search(r"해지\s*금액" + SEP + NUM, b) or re.search(r"해지\s*금액[^|\n]{0,15}\|\s*" + NUM, b)
        r["amt"] = _num(m.group(1)) if m else None
        m = re.search(r"해지\s*내역[^\n]*?계약\s*금액" + SEP + NUM, b) or re.search(r"(?:최초\s*)?계약\s*금액" + SEP + NUM, b)
        r["orig"] = _num(m.group(1)) if m else None
        pos = m.end() if m else 0
    else:
        m = (re.search(r"계약\s*금액\s*총액" + SEP + NUM, b) or re.search(r"(?<!조건부 )(?<!확정 )계약\s*금액" + SEP + NUM, b)
             or re.search(r"확정\s*계약\s*금액" + SEP + NUM, b) or re.search(r"계약\s*금액[^|\n]{0,20}\|\s*" + NUM, b))
        r["amt"] = _num(m.group(1)) if m else None
        pos = m.end() if m else 0
        mm = re.search(r"확정\s*계약\s*금액" + SEP + NUM, b)
        if mm:
            r["fixed"] = _num(mm.group(1))
        mm = re.search(r"조건부\s*계약\s*금액" + SEP + NUM, b)
        if mm:
            r["cond"] = _num(mm.group(1))
    m = re.compile(r"최근\s*매출액" + SEP + NUM).search(b, pos) or re.search(r"최근\s*매출액" + SEP + NUM, b)
    r["sales"] = _num(m.group(1)) if m else None
    m = re.search(r"매출액\s*대비\s*\(?\s*%?\s*\)?\s*:?\s*\|\s*" + NUM, b)
    r["pct"] = _num(m.group(1)) if m else None
    r["what"] = (_cell(b, r"체결\s*계약명")[0] or _cell(b, r"판매\s*[ㆍ·.]?\s*공급\s*계약\s*내용")[0]
                 or _cell(b, r"세부\s*내용")[0])
    r["type"] = _cell(b, r"판매\s*[ㆍ·.]?\s*공급\s*계약\s*구분")[0]
    r["cp"] = _cell(b, r"계약\s*상대방?(?:\s*명)?")[0]
    r["sub"] = _cell(b, r"자회사\s*(?:명|의\s*명칭)")[0]
    m = re.search(r"시작일\s*:?\s*\|\s*" + DATE, b)
    r["start"] = _date(m) if m else None
    m = re.search(r"종료일\s*:?\s*\|\s*" + DATE, b)
    r["end"] = _date(m) if m else None
    m = re.search(r"계약\s*\(\s*수주\s*\)\s*일자?\s*:?\s*\|\s*" + DATE, b) or re.search(r"계약\s*일자\s*:?\s*\|\s*" + DATE, b)
    r["cdate"] = _date(m) if m else None
    m = re.search(r"정정\s*관련\s*공시\s*서류\s*제출\s*일\s*:?\s*\|\s*" + DATE, t)
    r["orig_dt"] = _date(m) if m else None
    m = re.search(r"유보\s*기한\s*:?\s*\|\s*" + DATE, b)
    r["hold"] = _date(m) if m else None
    m = re.search(r"(USD|US\$|미화|EUR|유로|JPY|엔화|CNY|위안화?|GBP|AUD|CAD|SAR)\s*([\d,]{4,}(?:\.\d+)?)", b)
    r["fx"] = f"{m.group(1)} {m.group(2)}" if m else None
    for k in ("what", "type", "cp", "sub"):
        if r.get(k):
            r[k] = re.sub(r"\s+", " ", r[k]).strip(" -")[:80]
    return {k: v for k, v in r.items() if v not in (None, "")}


# ---------------------------------------------------------------- 캐시
TEXT_GZ = RAW / "text.jsonl.gz"


def load_texts():
    d = {}
    if TEXT_GZ.exists():
        with gzip.open(TEXT_GZ, "rt", encoding="utf-8") as f:
            for line in f:
                try:
                    o = json.loads(line)
                    d[o["rn"]] = o["t"]
                except Exception:  # noqa: BLE001
                    pass
    return d


def save_texts(d):
    RAW.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        for rn in sorted(d):
            g.write((json.dumps({"rn": rn, "t": d[rn]}, ensure_ascii=False) + "\n").encode("utf-8"))
    TEXT_GZ.write_bytes(buf.getvalue())


def table_only(t):
    """저장용: 표 줄만 남기고 줄 수를 줄인다 (원문 전체를 저장하지 않음)."""
    lines = [ln for ln in t.split("\n") if "|" in ln or re.search(r"정정|계약|해지|자회사", ln)]
    return "\n".join(lines)[:6000]


# ---------------------------------------------------------------- 수집
def corp_codes():
    p = RAW / "corp_codes.json"
    m = jload(p, {})
    if m and p.stat().st_mtime > time.time() - 7 * 86400:
        return m
    b = dart("corpCode.xml", {}, raw=True)
    if b and b[:2] == b"PK":
        import xml.etree.ElementTree as ET
        root = ET.fromstring(zipfile.ZipFile(io.BytesIO(b)).read(zipfile.ZipFile(io.BytesIO(b)).namelist()[0]))
        n = {}
        for el in root.iter("list"):
            sc = (el.findtext("stock_code") or "").strip()
            if sc:
                n[sc] = (el.findtext("corp_code") or "").strip()
        if n:
            jsave(p, n)
            return n
    log("  corpCode 갱신 실패 — 이전 캐시 사용")
    return m


def list_pages(params, max_pages=60):
    out, page = [], 1
    while page <= max_pages:
        txt = dart("list.json", dict(params, page_no=page, page_count=100))
        try:
            j = json.loads(txt or "{}")
        except json.JSONDecodeError:
            log("  list.json 응답 해석 실패")
            break
        st = j.get("status")
        if st == "013":       # 조회된 데이터 없음
            break
        if st != "000":
            log("  list.json 상태:", st, (j.get("message") or "")[:60])
            if st in ("020", "011", "012", "901"):   # 한도 초과·키 문제 → 중단
                STOP["v"] = True        # 한도 초과·키 문제 → 지금까지 받은 것만 저장하고 멈춤
            break
        out += j.get("list") or []
        if page >= int(j.get("total_page") or 1):
            break
        page += 1
        time.sleep(0.12)
    return out


def ym_add(y, m, k):
    t = y * 12 + (m - 1) + k
    return t // 12, t % 12 + 1


def window_months():
    y, m = TODAY.year, TODAY.month
    return [f"{yy:04d}-{mm:02d}" for yy, mm in (ym_add(y, m, -k) for k in range(MONTHS_BACK - 1, -1, -1))]


def collect(uni):
    items = jload(RAW / "items.json", {})
    state = jload(RAW / "state.json", {})
    texts = load_texts()
    codes_all = {}
    for ind, cos in uni.items():
        for c in cos:
            codes_all.setdefault(c["code"], c["name"])
    if A.codes:
        want = set(A.codes.split(","))
        codes_all = {k: v for k, v in codes_all.items() if k in want}
    if not KEY:
        log("DART_API_KEY 없음 — 수집 건너뛰고 캐시로만 만든다")
        return items, texts
    cc = corp_codes()
    log(f"대상 {len(codes_all)}개사, corp_code {sum(1 for k in codes_all if k in cc)}개 확인")
    first_month = HIST_FROM
    bgn3 = HIST_FROM.replace("-", "") + "01"
    tag = "|" + bgn3
    found = {}

    def take(r, code):
        nm = r.get("report_nm", "")
        k = kind_of(nm)
        if k:
            found[r["rcept_no"]] = {"code": code, "corp": r.get("corp_name", ""), "nm": re.sub(r"\s+", " ", nm).strip(),
                                    "dt": f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:8]}", "k": k}

    # 1) 회사별 3년 목록 (처음이거나 30일 지남)
    scanned = 0
    for code in sorted(codes_all, key=lambda c: state.get(c, "")):
        corp = cc.get(code)
        if not corp:
            continue
        last = state.get(code)
        if not A.rescan and last and last.endswith(tag) and last >= (TODAY - dt.timedelta(days=RESCAN_DAYS)).isoformat():
            continue
        if scanned >= A.max_scan or STOP["v"]:
            break
        for r in list_pages({"corp_code": corp, "bgn_de": bgn3, "end_de": TODAY.strftime("%Y%m%d"), "pblntf_ty": "I"}, max_pages=120):
            take(r, code)
        if STOP["v"]:
            break
        state[code] = TODAY.isoformat() + tag
        scanned += 1
        if scanned % 50 == 0:
            log(f"  회사별 목록 {scanned}개사 훑음 (수주 관련 공시 {len(found)}건)")
            jsave(RAW / "state.json", state, 0)
        time.sleep(0.1)
    log(f"회사별 3년 목록: {scanned}개사 훑음")
    # 2) 최근 N일 전체 목록 (3개월 넘으면 나눠서)
    end = TODAY
    lim = TODAY - dt.timedelta(days=A.days)
    while end > lim and not STOP["v"]:
        bgn = max(end - dt.timedelta(days=85), lim)
        for r in list_pages({"bgn_de": bgn.strftime("%Y%m%d"), "end_de": end.strftime("%Y%m%d"), "pblntf_ty": "I"}, max_pages=200):
            sc = (r.get("stock_code") or "").strip()
            if sc in codes_all:
                take(r, sc)
        end = bgn - dt.timedelta(days=1)
    log(f"수주 관련 공시 목록 {len(found)}건 (캐시 {len(items)}건)")
    for rn, o in found.items():
        if rn not in items:
            items[rn] = o
        else:
            items[rn].update({k: o[k] for k in ("code", "corp", "nm", "dt", "k")})
    # 3) 원문 받기 (최근 것부터)
    todo = [rn for rn in sorted(items, reverse=True) if rn not in texts and items[rn]["dt"][:7] >= first_month and not items[rn].get("nodoc")]
    log(f"새로 받을 원문 {len(todo)}건 (이번 실행 상한 {A.max_docs})")
    got = 0
    for rn in todo[:A.max_docs]:
        if STOP["v"]:
            break
        b = dart("document.xml", {"rcept_no": rn}, raw=True)
        if b and b[:1] == b"{" and b'"020"' in b[:200]:
            STOP["v"] = True
            log("  OpenDART 하루 한도 도달 — 남은 원문은 다음 실행에서")
            break
        if b and b[:2] == b"PK":
            try:
                texts[rn] = table_only(doc_text(b))
                got += 1
            except Exception as e:  # noqa: BLE001
                log(f"  원문 해제 실패 {rn} — {type(e).__name__}")
        else:
            items[rn]["nodoc_try"] = items[rn].get("nodoc_try", 0) + 1
            if items[rn]["nodoc_try"] >= 3:      # 세 번 실패하면 더 받지 않음
                items[rn]["nodoc"] = 1
        if got and got % 200 == 0:
            log(f"  원문 {got}건 받음")
            save_texts(texts)
            jsave(RAW / "items.json", items, 0)
        time.sleep(0.12)
    log(f"원문 {got}건 받음, OpenDART 호출 {CALLS['n']}회")
    jsave(RAW / "state.json", state, 0)
    save_texts(texts)
    return items, texts


# ---------------------------------------------------------------- 정리 (정정 연결·월별 합계)
def eok(v):
    return None if v is None else round(v / 1e8, 1)


def resolve(items, texts):
    """원문을 (다시) 해석하고 정정공시를 원공시에 붙인다. 반환: 코드별 [유효 공시] 와 [연결 못한 정정]."""
    for rn, o in items.items():
        t = texts.get(rn)
        o["p"] = parse(t, o["k"]) if t else {}
    by = {}
    for rn in sorted(items):
        o = dict(items[rn], rn=rn)
        by.setdefault(o["code"], []).append(o)
    out = {}
    first = HIST_FROM
    for code, lst in by.items():
        byrn = {o["rn"]: o for o in lst}

        def score(o, c):
            p, q = o["p"], c["p"]
            return sum(2 if k == "cdate" else 1 for k in ("cdate", "cp", "what", "amt", "start") if p.get(k) and p.get(k) == q.get(k))

        def target(c):
            """정정공시가 가리키는 바로 앞 공시(원공시 또는 앞선 정정). 정정관련 공시서류제출일로 찾는다."""
            od = c["p"].get("orig_dt")
            if not od:
                return None
            cand = [o for o in lst if o["k"] == c["k"] and o["dt"] == od and o["rn"] < c["rn"]]
            if len(cand) > 1:
                sc = sorted(((score(o, c), o["rn"]) for o in cand), reverse=True)
                if sc[0][0] == sc[1][0]:
                    # 점수가 같아도 같은 원공시로 이어지면 괜찮다
                    roots = {root(byrn[r]) for s_, r in sc if s_ == sc[0][0]}
                    return byrn[sc[0][1]] if len(roots) == 1 and None not in roots else None
                cand = [byrn[sc[0][1]]]
            return cand[0] if cand else None

        memo = {}

        def root(o, depth=0):
            if not is_corr(o["nm"]):
                return o["rn"]
            if o["rn"] in memo:
                return memo[o["rn"]]
            memo[o["rn"]] = None
            t = target(o) if depth < 12 else None
            memo[o["rn"]] = root(t, depth + 1) if t else None
            return memo[o["rn"]]

        origs = {o["rn"]: o for o in lst if not is_corr(o["nm"])}
        unl = []
        for c in lst:
            if not is_corr(c["nm"]):
                continue
            r = root(c)
            cd = c["p"].get("cdate")
            if not r and cd and cd[:7] < first:
                continue          # 3년 전에 맺은 계약의 정정(환율·기간 변경 등) → 뺀다
            if not r and cd:      # 사슬이 끊겼으면 계약일자·상대방이 같은 원공시를 찾는다
                cand = [o for o in origs.values() if o["k"] == c["k"] and o["p"].get("cdate") == cd
                        and (not c["p"].get("cp") or o["p"].get("cp") == c["p"].get("cp"))]
                r = cand[0]["rn"] if len(cand) == 1 else None
            if r:
                origs[r].setdefault("corrs", []).append(c)
            elif (c["p"].get("orig_dt") or "9999")[:7] >= first and c["dt"][:7] >= first:
                c["unlinked"] = True     # 원공시가 화면 기간 안인데 못 찾음 → 목록에만 표시
                unl.append(c)
            # 원공시가 3년 전이면 조용히 뺀다
        eff = []
        for o in origs.values():
            e = dict(o)
            if o.get("corrs"):
                last = max(o["corrs"], key=lambda c: c["rn"])
                cur = dict(o["p"])
                for c in sorted(o["corrs"], key=lambda c: c["rn"]):   # 정정마다 바뀐 값을 차례로 덮어쓴다
                    cur.update({k: v for k, v in c["p"].items() if k != "orig_dt"})
                if cur.get("amt") != o["p"].get("amt"):
                    e["amt0"] = o["p"].get("amt")
                e["p"] = cur
                e["last_rn"] = last["rn"]
            eff.append(e)
        out[code] = (eff, unl)
    return out


def build(uni, items, texts):
    months = window_months()
    mi = {m: i for i, m in enumerate(months)}
    res = resolve(items, texts)
    stats = {"items": 0, "parsed": 0, "unparsed": [], "unlinked": 0}
    for ind, cos in uni.items():
        dd = data_dir(ind)
        if not dd.is_dir():
            continue
        cos_out = {}
        for c in cos:
            eff, unl = res.get(c["code"], ([], []))
            eff = [e for e in eff if e["dt"][:7] >= HIST_FROM]
            unl = [u for u in unl if u["dt"][:7] >= HIST_FROM]
            if not eff and not unl:
                continue
            m = [0.0] * len(months)
            x = [0.0] * len(months)
            n = [0] * len(months)
            its = []
            for e in sorted(eff, key=lambda e: e["rn"], reverse=True):
                p = e["p"]
                i = mi.get(e["dt"][:7])
                a = p.get("amt")
                if i is not None and a is not None and a > 0:
                    (x if e["k"] == "x" else m)[i] += a
                if i is not None and e["k"] == "c":
                    n[i] += 1
                stats["items"] += 1
                if a is not None:
                    stats["parsed"] += 1
                elif e["rn"] in texts and len(stats["unparsed"]) < 40:
                    stats["unparsed"].append(e["rn"])
                it = {"d": e["dt"], "rn": e.get("last_rn") or e["rn"], "k": e["k"], "a": eok(a),
                      "t": re.sub(r"^\s*(\[[^\]]+\])+", "", e["nm"]).strip()}
                if e.get("amt0") is not None and e.get("amt0") != a:
                    it["a0"] = eok(e["amt0"])
                if e.get("corrs"):
                    it["nc"] = len(e["corrs"])
                for k_src, k_dst in (("what", "w"), ("cp", "cp"), ("start", "s"), ("end", "e"), ("pct", "pct"), ("sub", "sub"), ("type", "ty"), ("fx", "fx"), ("hold", "hold")):
                    if p.get(k_src) not in (None, ""):
                        it[k_dst] = p[k_src]
                if p.get("sales"):
                    it["sl"] = eok(p["sales"])
                if "자회사" in e["nm"]:
                    it["subco"] = 1
                if e["rn"] not in texts:
                    it["pending"] = 1
                its.append(it)
            w0 = months[0]
            for u in unl:
                # 금액이 없거나, 3년 전에 맺은 계약의 정정이면 화면에서 뺀다(그 원공시는 아직 못 받았을 수 있음)
                if u["p"].get("amt") is None or (u["p"].get("cdate") or "9999") < w0 or (u["p"].get("orig_dt") or "9999") < w0:
                    continue
                stats["unlinked"] += 1
                its.append({"d": u["dt"], "rn": u["rn"], "k": u["k"], "a": eok(u["p"].get("amt")), "t": re.sub(r"^\s*(\[[^\]]+\])+", "", u["nm"]).strip(),
                            "unlinked": 1, **({"cp": u["p"]["cp"]} if u["p"].get("cp") else {})})
            its.sort(key=lambda i: (i["d"], i["rn"]), reverse=True)
            cos_out[c["code"]] = {"name": c["name"], "m": [eok(v) for v in m], "x": [eok(v) for v in x], "n": n, "items": its}
        out = {"updated": TODAY.isoformat(), "months": months, "items_from": HIST_FROM,
               "src": "OpenDART 거래소공시 ‘단일판매ㆍ공급계약체결/해지’ (자율공시·자회사 공시 포함, 정정공시는 최종 금액으로 원공시 달에 반영)",
               "unit": "억원", "cos": cos_out}
        jsave(dd / "orders.json", out)
        log(f"저장: {dd.relative_to(ROOT)}/orders.json — 수주공시 있는 회사 {len(cos_out)}개")
    log(f"유효 공시 {stats['items']}건, 금액 추출 {stats['parsed']}건, 연결 못한 정정 {stats['unlinked']}건")
    if stats["unparsed"]:
        log("금액 못 읽은 공시(일부):", ", ".join(stats["unparsed"][:15]))
    jsave(RAW / "parse_report.json", {"date": TODAY.isoformat(), **stats}, 1)


def main():
    uni = universe()
    if A.build_only:
        items, texts = jload(RAW / "items.json", {}), load_texts()
    else:
        items, texts = collect(uni)
    # 캐시는 화면 기간 + 3개월만 유지
    keep_from = HIST_FROM
    items = {rn: o for rn, o in items.items() if o["dt"][:7] >= keep_from}
    texts = {rn: t for rn, t in texts.items() if rn in items}
    clean = {rn: {k: v for k, v in o.items() if k != "p"} for rn, o in items.items()}
    jsave(RAW / "items.json", clean, 0)
    save_texts(texts)
    build(uni, items, texts)


if __name__ == "__main__":
    sys.exit(main())
