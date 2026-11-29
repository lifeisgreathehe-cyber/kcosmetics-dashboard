#!/usr/bin/env python3
"""IR 일정 수집기: 여러 정보원을 합쳐 중복을 지운 기업설명회 일정을 만든다 (표준 라이브러리만 사용).

정보원 (모두 토큰 없이 GitHub Actions에서 돈다. DART는 저장소 Secret DART_API_KEY가 있으면 함께 쓴다)
  dart   OpenDART 공시목록(거래소공시) 중 '기업설명회(IR)개최' + 공시 본문(일시·장소·방법·대상·목적·후원기관)
  kind   한국거래소 KIND 'IR일정' (거래소·협회 주관 합동 IR, 공시 없이 등록되는 일정 포함)
  irgo   IRGO(한국IR협의회 IR 플랫폼) 'IR일정'
  tg:*   텔레그램 공개 채널 웹 미리보기(t.me/s/…): 공시 요약 채널, 한국IR협의회 채널(IPO IR 등)

같은 회사·같은 날 일정은 하나로 합치고(시각이 다르면 따로), 일정마다 어느 정보원에서 왔는지 src에 남긴다.
누적 저장: raw/ir_schedule/store.json (지난 일정도 150일 보관), 화면용: docs/ir/data/ir_events.json

  python scripts/ir/schedule.py                 # 최근 공시 14일 + 각 정보원
  python scripts/ir/schedule.py --days 90       # 처음 한 번: 석 달 치 되채우기
  python scripts/ir/schedule.py --only dart     # 일부 정보원만 (쉼표 구분)
"""
import argparse
import datetime as dt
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

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # 윈도 cmd(cp949)에서도 깨지지 않게
except Exception:  # noqa: BLE001
    pass
ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw" / "ir_schedule"
OUT = ROOT / "docs" / "ir" / "data" / "ir_events.json"
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
TODAY = NOW.date()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}

ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=14, help="DART 공시 목록을 며칠 전부터 볼지")
ap.add_argument("--only", default="", help="쉼표 구분 정보원 (dart,kind,irgo,tg)")
ap.add_argument("--tg-pages", type=int, default=6, help="텔레그램 채널마다 뒤로 넘길 페이지 수(페이지당 20개 글)")
ap.add_argument("--irgo-days", type=int, default=75, help="IRGO 일정을 오늘부터 며칠 뒤까지 볼지")
ap.add_argument("--kind-months", type=int, default=5, help="KIND 달력을 지난달부터 몇 달 볼지")
A = ap.parse_args()
ONLY = set(filter(None, A.only.split(",")))
want = lambda s: not ONLY or s in ONLY


def log(*a):
    print(*a, flush=True)


import http.cookiejar
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def redact(s):
    """로그에 API 키가 남지 않게 가린다 (URL·예외문 모두)."""
    return re.sub(r"(crtfc_key|serviceKey|apiKey|api_key|key|token)=[^&\s]+", r"\1=***", str(s), flags=re.I)


def get(url, data=None, headers=None, raw=False, timeout=40, tries=3):
    p = urllib.parse.urlsplit(url)   # 한글 경로·쿼리는 퍼센트 인코딩
    url = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(p.path, safe="/%"), query=urllib.parse.quote(p.query, safe="=&%+:/?")))
    h = dict(UA, **(headers or {}))
    if data is not None and not isinstance(data, bytes):
        data = urllib.parse.urlencode(data).encode()
        h.setdefault("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8")
    for i in range(tries):
        try:
            with OPENER.open(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
                b = r.read()
            if raw:
                return b
            for enc in ("utf-8", "euc-kr", "cp949"):
                try:
                    return b.decode(enc)
                except UnicodeDecodeError:
                    pass
            return b.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            log(f"  GET 실패({i + 1}/{tries}) {redact(urllib.parse.unquote(url))[:90]} — {redact(e)}")
            if getattr(e, "code", 0) in (403, 404, 410):
                break
            time.sleep(2 * (i + 1))
    return None


def strip(s):
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", s or "")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", s).strip()


def jload(p, d):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return d


# ---------------------------------------------------------------- 회사 이름·코드·업종
INDUSTRY_NAMES = {"": "화장품", "semi": "반도체", "chem": "화학·정유", "battery": "2차전지", "food": "음식료", "apparel": "의류",
                  "logistics": "물류·운송", "auto": "자동차", "steel": "철강", "bio": "바이오·제약", "construction": "건설·건자재",
                  "ship": "조선", "energy": "에너지·전력", "travel": "여행"}
COVER = {}   # 종목코드 → 업종 키 ('' = 화장품)
NAME2CODE = {}
for p in [ROOT / "config" / "companies.json"] + sorted((ROOT / "config").glob("*/companies.json")):
    ind = "" if p.parent.name == "config" else p.parent.name
    if ind and not (ROOT / "docs" / ind / "index.html").exists():
        continue
    try:
        L = json.loads(p.read_text("utf-8"))
        L = L if isinstance(L, list) else L.get("companies", [])
    except Exception:  # noqa: BLE001
        continue
    for c in L:
        if c.get("code") and c["code"] not in COVER:
            COVER[c["code"]] = ind
        if c.get("code") and c.get("name"):
            NAME2CODE.setdefault(c["name"], c["code"])
CORPS = jload(RAW / "corp_names.json", {})   # 상장사 이름→코드 (DART corpCode, 수집 때 갱신)
NAME2CODE.update({k: v for k, v in CORPS.items() if k not in NAME2CODE})


def nkey(name):
    return re.sub(r"\(주\)|㈜|주식회사|\s|[·.,]", "", name or "").upper()


NK2CODE = {nkey(k): v for k, v in NAME2CODE.items()}


def code_of(name):
    return NK2CODE.get(nkey(name), "")


# ---------------------------------------------------------------- 분류
ONLINE_KW = ["컨퍼런스콜", "컨퍼런스 콜", "conference call", "온라인", "화상", "웹캐스팅", "웹캐스트", "webcast", "비대면", "전화회의", "전화 회의",
             "생중계", "유튜브", "youtube", "zoom", "줌", "webex", "teams", "라이브", "실시간 중계", "con-call", "콘퍼런스콜"]
ONSITE_KW = ["대면", "방문", "회의실", "본사", "호텔", "여의도", "강남", "광화문", "홍콩", "싱가포르", "뉴욕", "런던", "도쿄", "센터", "타워", "빌딩",
             "증권 본사", "교육원", "컨벤션", "그랜드", "콘래드", "페어몬트", "1:1", "one-on-one", "1on1", "그룹미팅", "group meeting", "현장"]
KIND_RULES = [("CORP_DAY", ["corporate day", "corp day", "corp. day", "콥데이", "코퍼레이트 데이", "코퍼레이트데이", "corporate-day"]),
              ("CONFERENCE", ["conference", "컨퍼런스", "콘퍼런스", "포럼", "forum", "summit", "서밋", "investor day", "인베스터 데이"]),
              ("JOINT", ["합동", "공동ir", "공동 ir", "합동ir", "joint ir", "코넥스 ir", "협회"]),
              ("NDR", ["ndr", "non-deal", "논딜", "로드쇼", "roadshow", "road show"]),
              ("EARNINGS", ["실적발표", "실적 발표", "실적설명", "경영실적", "earnings", "분기 실적", "결산 실적"])]


def classify(e):
    txt = " ".join(str(e.get(k) or "") for k in ("how", "venue", "purpose", "title", "content")).lower()
    on = any(k.lower() in txt for k in ONLINE_KW)
    v = (e.get("venue") or "").strip()
    site = bool(v) and not re.fullmatch(r"(온라인|비대면|컨퍼런스콜|전화|화상|해당\s*없음|-|미정)[^가-힣]*", v)
    site = site or any(k.lower() in txt for k in ONSITE_KW)
    if on and site:
        ch = "HYBRID"
    elif on:
        ch = "ONLINE"
    elif site:
        ch = "ONSITE"
    elif e.get("hosts"):
        ch = "HOSTED"
    else:
        ch = "UNKNOWN"
    kind = "SINGLE"
    hosttxt = " ".join(e.get("hosts") or []).lower()
    for k, kws in KIND_RULES:
        if any(w in txt or w in hosttxt for w in kws):
            kind = k
            break
    return ch, kind


def norm_time(s):
    m = re.search(r"(오전|오후|AM|PM|am|pm)?\s*(\d{1,2})\s*[:시]\s*(\d{2})?", s or "")
    if not m:
        return ""
    h, mi = int(m[2]), int(m[3] or 0)
    if m[1] in ("오후", "PM", "pm") and h < 12:
        h += 12
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else ""


def norm_date(s, base=None):
    s = s or ""
    m = re.search(r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})", s)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            return ""
    m = re.search(r"(\d{1,2})\s*[월/.]\s*(\d{1,2})\s*일?", s)
    if m and base:
        y = base.year
        try:
            d = dt.date(y, int(m[1]), int(m[2]))
        except ValueError:
            return ""
        if (d - base).days < -200:
            d = d.replace(year=y + 1)
        return d.isoformat()
    return ""


def split_hosts(s):
    s = re.sub(r"\s+", " ", s or "").strip(" -")
    if not s or re.fullmatch(r"(-|해당\s*(사항)?\s*없음|없음|N/?A|미정|당사|자체)", s, re.I):
        return ["자사"] if s in ("당사", "자체") else []
    parts = re.split(r"\s*(?:,|/|·|、|및|\n| 그리고 |;)\s*", s)
    out = []
    for p in parts:
        p = re.sub(r"\s*(주최|주관|후원|공동주최)\s*$", "", p.strip(" -()")).strip()
        p = re.sub(r"^\(?주\)?\s*", "", p) if p.startswith("(주)") else p
        if p and len(p) <= 40 and p not in out:
            out.append(p)
    return out


# ---------------------------------------------------------------- DART
def dart_text(xml_bytes):
    z = zipfile.ZipFile(io.BytesIO(xml_bytes))
    raw = z.read(max(z.namelist(), key=lambda nm: z.getinfo(nm).file_size))
    x = raw.decode("utf-8", "ignore")
    if "설명회" not in x and "일시" not in x:
        x = raw.decode("euc-kr", "ignore")
    x = re.sub(r"(?is)<(script|style).*?</\1>", "", x)
    x = re.sub(r"(?i)</?TR[^>]*>", "\n", x)
    x = re.sub(r"(?i)<(TD|TH|TE|TU)[^>]*>", " | ", x)
    x = re.sub(r"(?i)<(P|BR|TITLE|SECTION-\d)[^>]*>", "\n", x)
    x = re.sub(r"<[^>]+>", "", x)
    x = html.unescape(x.replace("&cr;", "\n")).replace("\xa0", " ")
    x = re.sub(r"[ \t]+", " ", x)
    return re.sub(r"\n\s*\n+", "\n", x).strip()


# 거래소 '기업설명회(IR)개최(안내공시)' 서식: 1.일시 및 장소(일시·장소) 2.참가 대상자 3.개최목적 4.개최방법 5.후원기관 6.주요 설명회내용 7.결정일자 8.IR 자료 9.기타
LABELS = [("date", r"(?:일\s*시|일\s*자|개최\s*일시?|개최\s*일자|시작\s*일시?|시작\s*일자)"), ("time", r"(?:시\s*각|시\s*간|개최\s*시각|시작\s*시각|시작\s*시간)"),
          ("end", r"(?:종료\s*일시?|종료\s*시각|종료\s*시간|종료\s*일자)"), ("venue", r"(?:장\s*소|개최\s*장소)"),
          ("target", r"(?:참가\s*대상자?|참석\s*대상자?|대\s*상자?)"), ("purpose", r"(?:개최\s*목적|목\s*적)"),
          ("how", r"(?:개최\s*방법|방\s*법|진행\s*방법)"), ("host", r"(?:후원\s*기관|주최\s*기관|주관\s*기관|주관사|주\s*최|주\s*관|후\s*원)"),
          ("content", r"(?:주요\s*설명회\s*내용|설명회\s*내용|주요\s*내용)"), ("_stop", r"(?:결정\s*일자|IR\s*자료|게재\s*일시|관련\s*웹\s*페이지|기타\s*투자.*|※.*|일시\s*및\s*장소|비\s*고)")]
LAB_RE = [(k, re.compile(r"^(?:\d{1,2}\s*[.)]\s*)?(?:[-○·]\s*)?" + p + r"\s*(?:\(.{0,12}\))?\s*:?$")) for k, p in LABELS]


def parse_dart(t):
    """표 칸을 순서대로 읽어 '항목 이름 칸' 다음에 오는 칸들을 그 항목 값으로 모은다."""
    toks = [c.strip() for r in t.split("\n") for c in r.split("|")]
    toks = [c for c in toks if c]
    got, cur = {}, None
    for tk in toks:
        hit = next((k for k, rx in LAB_RE if rx.match(tk)), None)
        if hit is None and re.match(r"^\d{1,2}\s*[.)]\s*\S", tk) and len(tk) < 40:
            hit = "_stop"
        if hit:
            cur = None if hit == "_stop" or hit in got else hit
            if cur:
                got[cur] = ""
            continue
        if cur and len(got[cur]) < 400:
            got[cur] = (got[cur] + " " + tk).strip()
    dtxt = " ".join(x for x in (got.get("date", ""), got.get("time", "")) if x)
    if got.get("end"):
        dtxt += " ~ " + got["end"]
    return got, dtxt


def dart_event(r, body):
    got, dtxt = parse_dart(body)
    base = dt.date(int(r["rcept_dt"][:4]), int(r["rcept_dt"][4:6]), int(r["rcept_dt"][6:8]))
    date = norm_date(dtxt, base) or norm_date(body[:600], base)
    times = re.findall(r"(?:오전|오후|AM|PM)?\s*(?<![\d-])\d{1,2}\s*(?::\d{2}|시\s*(?:\d{1,2}\s*분)?)", re.sub(r"20\d{2}\s*[-./년]\s*\d{1,2}\s*[-./월]\s*\d{1,2}\s*일?", " ", dtxt))
    start = norm_time(times[0]) if times else ""
    end = norm_time(times[1]) if len(times) > 1 else ""
    if start and end and end < start and int(end[:2]) < 12:
        end = f"{int(end[:2]) + 12:02d}{end[2:]}"
    hosts = split_hosts(got.get("host", ""))
    e = {"corp": r["corp_name"], "code": r.get("stock_code") or "", "date": date, "start": start, "end": end,
         "venue": got.get("venue", "")[:160], "how": got.get("how", "")[:200], "target": got.get("target", "")[:160],
         "purpose": (got.get("purpose") or got.get("content") or "")[:300], "hosts": hosts,
         "title": r["report_nm"].strip(), "disc": base.isoformat(), "rcept_no": r["rcept_no"],
         "src": [{"s": "dart", "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={r['rcept_no']}"}]}
    e["content"] = got.get("content", "")[:300]
    return e


def src_dart():
    key = (os.getenv("DART_API_KEY") or "").strip().split("=")[-1].strip()
    if not key:
        return None, "DART_API_KEY 없음"
    cache = jload(RAW / "dart_cache.json", {})
    api = "https://opendart.fss.or.kr/api"
    if not CORPS or (RAW / "corp_names.json").stat().st_mtime < time.time() - 7 * 86400:
        b = get(f"{api}/corpCode.xml?crtfc_key={key}", raw=True, timeout=90)
        if b and b[:2] == b"PK":
            import xml.etree.ElementTree as ET
            z = zipfile.ZipFile(io.BytesIO(b))
            root = ET.fromstring(z.read(z.namelist()[0]))
            m = {}
            for el in root.iter("list"):
                sc = (el.findtext("stock_code") or "").strip()
                if sc:
                    m[(el.findtext("corp_name") or "").strip()] = sc
            if m:
                RAW.mkdir(parents=True, exist_ok=True)
                (RAW / "corp_names.json").write_text(json.dumps(m, ensure_ascii=False), "utf-8")
                CORPS.update(m)
                NK2CODE.update({nkey(k): v for k, v in m.items() if nkey(k) not in NK2CODE})
    out = []
    end = TODAY
    while (TODAY - end).days < A.days:
        bgn = max(end - dt.timedelta(days=80), TODAY - dt.timedelta(days=A.days))
        page = 1
        while True:
            txt = get(f"{api}/list.json?" + urllib.parse.urlencode({"crtfc_key": key, "bgn_de": bgn.strftime("%Y%m%d"), "end_de": end.strftime("%Y%m%d"),
                                                                    "pblntf_ty": "I", "page_no": page, "page_count": 100}))
            try:
                j = json.loads(txt or "{}")
            except json.JSONDecodeError:
                break
            if j.get("status") not in ("000",):
                log("  DART 목록:", j.get("status"), j.get("message"))
                break
            for r in j.get("list") or []:
                if "기업설명회" in r.get("report_nm", "") or re.search(r"\bIR\b.*개최", r.get("report_nm", "")):
                    out.append(r)
            if page >= int(j.get("total_page") or 1):
                break
            page += 1
            time.sleep(0.15)
        end = bgn - dt.timedelta(days=1)
    log(f"  DART 기업설명회 공시 {len(out)}건")
    evs, newn = [], 0
    for r in out:
        rn = r["rcept_no"]
        if rn not in cache:
            b = get(f"{api}/document.xml?crtfc_key={key}&rcept_no={rn}", raw=True)
            cache[rn] = dart_text(b)[:4000] if b and b[:2] == b"PK" else ""
            newn += 1
            time.sleep(0.12)
        if not cache[rn]:
            continue
        e = dart_event(r, cache[rn])
        if e["date"]:
            evs.append(e)
    # 정정공시: 같은 회사의 원공시(같은 날짜 또는 같은 접수 흐름)를 대체
    evs.sort(key=lambda e: e["rcept_no"])
    keep = {}
    for e in evs:
        k = (e["code"] or e["corp"], e["date"], e["start"])
        if "정정" in e["title"]:
            for kk in [kk for kk in keep if kk[0] == k[0] and keep[kk]["disc"] <= e["disc"] and keep[kk]["title"].replace("[기재정정]", "") == e["title"].replace("[기재정정]", "").replace("(정정)", "")]:
                pass
        keep[k] = e
    keep_keys = set(r["rcept_no"] for r in out)
    cache = {k: v for k, v in cache.items() if k in keep_keys or k >= (TODAY - dt.timedelta(days=200)).strftime("%Y%m%d")}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "dart_cache.json").write_text(json.dumps(cache, ensure_ascii=False), "utf-8")
    log(f"  DART 일정 {len(keep)}건 (본문 새로 받음 {newn})")
    return list(keep.values()), f"공시 {len(out)}건"


# ---------------------------------------------------------------- 텔레그램 (t.me/s 웹 미리보기)
TG = [("darthacking", "AWAKE 실시간 공시", "공시 요약 채널: 기업설명회 공시의 개최일자·시각·목적"),
      ("finter_gpt", "머니터링 국내공시요약", "공시 요약 채널: 기업설명회 공시의 일시·장소·대상"),
      ("kirsofficial", "한국IR협의회", "한국IR협의회 공식 채널: IPO IR·합동 IR·중계 링크")]


def tg_posts(ch, pages, q=None):
    posts, before = [], None
    for _ in range(pages):
        u = f"https://t.me/s/{ch}" + (f"?q={urllib.parse.quote(q)}" if q else "") + (("&" if q else "?") + f"before={before}" if before else "")
        s = get(u)
        if not s:
            break
        ids = []
        for m in re.finditer(r'data-post="[^/]+/(\d+)"(.*?)(?=data-post="|\Z)', s, re.S):
            pid, blk = int(m[1]), m[2]
            t = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', blk, re.S)
            d = re.search(r'datetime="([^"]+)"', blk)
            if t:
                posts.append({"id": pid, "text": strip(t.group(1)), "dt": d.group(1) if d else "", "url": f"https://t.me/{ch}/{pid}"})
            ids.append(pid)
        if not ids:
            break
        nb = min(ids)
        if before and nb >= before:
            break
        before = nb
        time.sleep(0.6)
    return posts


def tg_event_from_disc(p):
    t = p["text"]
    if "기업설명회" not in t:
        return None
    corp = re.search(r"기업명\s*:\s*([^(/\n]+?)\s*(?:\(|/|\n|A\d{5}|$)", t)
    code = re.search(r"\bA([0-9][0-9A-Z]{5})\b", t)
    rcp = re.search(r"rcpNo=(\d{14})", t)
    base = dt.date.fromisoformat(p["dt"][:10]) if p["dt"] else TODAY
    dtxt = re.search(r"개최(?:일자|일시)\s*:\s*([^\n]+?)(?:개최시각|$|\n| - )", t)
    date = norm_date(dtxt.group(1) if dtxt else t, base)
    tm = re.search(r"개최시각\s*:\s*(\d{1,2}:\d{2})", t)
    if not tm:
        ln = re.search(r"일시[^:\n]{0,8}:\s*([^\n]+)", t)
        if ln:
            rest = re.sub(r"20\d{2}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일|20\d{2}[-.]\d{1,2}[-.]\d{1,2}", " ", ln.group(1))
            tm = re.search(r"((?:오전|오후)?\s*\d{1,2}\s*(?::\d{2}|시(?:\s*\d{1,2}\s*분)?))", rest)
    if not corp or not date:
        return None
    name = corp.group(1).strip()
    venue = re.search(r"(?<!및 )장소\s*:\s*([^\n]+?)(?:\s+-\s|\n|$)", t) or re.search(r"일시 및 장소\s*:\s*[^\n]*?(?:\d+\s*시(?:\s*\d+\s*분)?|\d{1,2}:\d{2})\s*(?:에|부터)?\s*([^\n]+?)(?:에서|으로|로)\s", t)
    tgt = re.search(r"(?:대상자?|참가대상)\s*:\s*([^\n]+?)(?:\s+-\s|\n|$)", t)
    how = re.search(r"개최방법\s*:\s*([^\n]+?)(?:\s+-\s|\n|$)", t)
    pur = re.search(r"(?:\*IR 목적|실시목적|개최목적)\s*:?\s*([^\n*]+?)(?:\s+\*|\s+-\s|\n|$)", t)
    e = {"corp": name, "code": code.group(1) if code else code_of(name), "date": date,
         "start": norm_time(tm.group(1)) if tm else "", "end": "", "venue": venue.group(1).strip()[:160] if venue else "",
         "target": tgt.group(1).strip()[:160] if tgt else "", "how": how.group(1).strip()[:200] if how else "",
         "purpose": pur.group(1).strip()[:300] if pur else "", "hosts": [], "title": "기업설명회(IR)개최",
         "disc": base.isoformat(), "rcept_no": rcp.group(1) if rcp else "", "src": [{"s": "", "url": p["url"]}]}
    return e


def tg_event_kirs(p):
    """한국IR협의회 채널: '[IPO IR] 11월 12일(목) 17:00 / ⭐️회사⭐️' 같은 안내."""
    t = p["text"]
    if not re.search(r"IR|설명회", t):
        return None
    base = dt.date.fromisoformat(p["dt"][:10]) if p["dt"] else TODAY
    m = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일[^0-9\n]{0,6}(\d{1,2}:\d{2})?", t)
    if not m:
        return None
    date = norm_date(f"{m[1]}월 {m[2]}일", base)
    names = re.findall(r"[⭐★✨]️?\s*([^⭐★✨\n/]{2,30}?)\s*[⭐★✨]", t)
    tag = re.search(r"\[([^\]]{2,20})\]", t)
    kind = "IPO IR" if "IPO" in t.upper() else (tag.group(1) if tag else "IR")
    link = re.search(r"https?://(?:youtube\.com|youtu\.be|www\.youtube\.com)[^\s]+", t)
    out = []
    for nm in names or []:
        nm = nm.strip()
        out.append({"corp": nm, "code": code_of(nm), "date": date, "start": m[3] or "", "end": "", "venue": "",
                    "how": ("유튜브 중계 " + link.group(0)) if link else "", "target": "", "purpose": kind,
                    "hosts": ["한국IR협의회"], "title": kind, "disc": base.isoformat(), "rcept_no": "",
                    "src": [{"s": "tg:kirsofficial", "url": p["url"]}]})
    return out


def src_tg():
    res = {}
    since = TODAY - dt.timedelta(days=A.days + 3)
    for ch, name, _ in TG:
        evs = []
        if ch == "kirsofficial":
            for p in tg_posts(ch, A.tg_pages):
                for e in tg_event_kirs(p) or []:
                    if e["date"]:
                        evs.append(e)
        else:
            for p in tg_posts(ch, A.tg_pages, q="기업설명회"):
                if p["dt"] and p["dt"][:10] < since.isoformat():
                    continue
                e = tg_event_from_disc(p)
                if e:
                    e["src"][0]["s"] = "tg:" + ch
                    evs.append(e)
        res["tg:" + ch] = evs
        log(f"  텔레그램 {ch}: {len(evs)}건")
    return res


# ---------------------------------------------------------------- KIND IR일정 (달력 → 상세 팝업)
KIND = "https://kind.krx.co.kr/corpgeneral/irschedule.do"


def kv_pairs(txt, keys):
    toks = [t.strip() for t in re.split(r"\s*\|\s*", txt) if t.strip()]
    out = {}
    for i, t in enumerate(toks[:-1]):
        if t in keys and t not in out:
            v = toks[i + 1]
            out[t] = "" if v in keys else v
    return out


def src_kind():
    cache = jload(RAW / "kind_cache.json", {})
    months = []
    d = TODAY.replace(day=1) - dt.timedelta(days=1)
    d = d.replace(day=1)
    for _ in range(A.kind_months):          # 지난달부터 (기본 5 = 석 달 뒤까지)
        months.append((d.year, d.month))
        d = (d + dt.timedelta(days=32)).replace(day=1)
    evs, seqs, newn = [], 0, 0
    get(KIND + "?method=searchIRScheduleMain&gubun=iRScheduleCalendar", tries=1)   # 쿠키 받기
    for y, m in months:
        s = get(KIND, {"method": "searchIRScheduleCalendar", "selYear": y, "selMonth": f"{m:02d}", "gubun": "iRScheduleCalendar"},
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": KIND + "?method=searchIRScheduleMain&gubun=iRScheduleCalendar"})
        if s is None:
            if not evs:
                return None, "접속 실패"
            continue
        for td in re.findall(r"<td[^>]*>(.*?)</td>", s, re.S):
            if "fnPopupIRInfoDetail" not in td:
                continue
            day = re.sub(r"<ul>.*?</ul>", "", td, flags=re.S)
            dm = re.search(r"\b(\d{1,2})\b", strip(day))
            if not dm:
                continue
            date = dt.date(y, m, int(dm.group(1))).isoformat()
            for seq, mk, name in re.findall(r"fnPopupIRInfoDetail\('(\d+)'\).*?alt=\"([^\"]*)\"\s*/?>\s*([^<]+?)\s*</a>", td, re.S):
                seqs += 1
                if not cache.get(seq):
                    p = get(f"{KIND}?method=searchIRSchedulePopup&irSeq={seq}")
                    cache[seq] = kv_pairs(strip(re.sub(r"<[^>]+>", " | ", p or "")), {"회사명", "시장구분", "URL", "장소", "일자", "시작시간", "제목", "내용"}) if p else {}
                    newn += 1
                    time.sleep(0.25)
                c = cache.get(seq) or {}
                nm = c.get("회사명") or html.unescape(name).strip()
                tm = c.get("시작시간", "")
                evs.append({"corp": nm, "code": code_of(nm), "date": norm_date(c.get("일자", "")) or date,
                            "start": tm if re.fullmatch(r"\d{2}:\d{2}", tm or "") else "", "end": "",
                            "venue": c.get("장소", "")[:160], "how": "", "target": "", "purpose": (c.get("제목", "") + (" — " + c["내용"] if c.get("내용") else ""))[:300],
                            "hosts": [], "title": c.get("제목", ""), "disc": "", "market": mk,
                            "src": [{"s": "kind", "url": f"{KIND}?method=searchIRSchedulePopup&irSeq={seq}"}]})
        time.sleep(0.4)
    keep = {k: v for k, v in cache.items() if int(k) > max([int(x) for x in cache] or [0]) - 6000}
    (RAW / "kind_cache.json").write_text(json.dumps(keep, ensure_ascii=False), "utf-8")
    log(f"  KIND 일정 {len(evs)}건 (상세 새로 받음 {newn})")
    return evs, f"{len(months)}개월 달력 {seqs}건"


# ---------------------------------------------------------------- IRGO IR일정 (날짜별 목록 → 상세)
IRGO = "https://m.irgo.co.kr"
HOST_RX = re.compile(r"((?:[A-Za-z가-힣&.]+\s?)?(?:증권|투자증권|금융투자|Securities|Morgan|JP모건|모건스탠리|골드만삭스|노무라|Nomura|UBS|CLSA|Citi|씨티|HSBC|BofA|Macquarie|맥쿼리|Daiwa|다이와|Jefferies|CS|BNP|Raymond James|한국IR협의회|한국거래소|KRX|코스닥협회|코넥스협회))", re.I)


BROKERS = [("NH투자증권", r"NH\s*(?:투자)?|농협"), ("KB증권", r"KB"), ("iM증권", r"iM\s*증권|\biM\b|하이투자"), ("DB증권", r"DB\s*(?:금융)?(?:투자)?증권|DB\s"),
           ("IBK투자증권", r"IBK"), ("BNK투자증권", r"BNK"), ("SK증권", r"SK증권"), ("LS증권", r"LS증권|이베스트"), ("유진투자증권", r"유진"),
           ("신한투자증권", r"신한"), ("삼성증권", r"삼성증권"), ("한화투자증권", r"한화투자|한화증권"), ("키움증권", r"키움"), ("대신증권", r"대신"),
           ("하나증권", r"하나증권|하나금융투자"), ("미래에셋증권", r"미래에셋"), ("한국투자증권", r"한국투자증권|(?<!신)한투(?!자)"), ("교보증권", r"교보"),
           ("메리츠증권", r"메리츠"), ("유안타증권", r"유안타"), ("현대차증권", r"현대차증권"), ("다올투자증권", r"다올"), ("상상인증권", r"상상인"),
           ("신영증권", r"신영증권"), ("흥국증권", r"흥국"), ("DS투자증권", r"DS투자"), ("부국증권", r"부국"), ("한양증권", r"한양증권"),
           ("케이프투자증권", r"케이프"), ("JP Morgan", r"J\.?P\.?\s?Morgan|JP모건|제이피모간"), ("Morgan Stanley", r"Morgan Stanley|모건스탠리"),
           ("Goldman Sachs", r"Goldman|골드만"), ("Nomura", r"Nomura|노무라"), ("UBS", r"UBS"), ("CLSA", r"CLSA"), ("Citi", r"Citi|씨티"),
           ("HSBC", r"HSBC"), ("BofA", r"BofA|Bank of America|메릴린치"), ("Macquarie", r"Macquarie|맥쿼리"), ("Daiwa", r"Daiwa|다이와"),
           ("Jefferies", r"Jefferies|제프리스"), ("Raymond James", r"Raymond James"), ("BNP Paribas", r"BNP"), ("CICC", r"CICC"),
           ("한국IR협의회", r"한국IR협의회|IR협의회"), ("한국거래소", r"한국거래소|KRX"), ("코스닥협회", r"코스닥협회"), ("코넥스협회", r"코넥스협회")]
BROKER_RX = [(n, re.compile(p)) for n, p in BROKERS]


def find_hosts(txt):
    return [n for n, rx in BROKER_RX if rx.search(txt or "")][:3]


def src_irgo():
    cache = jload(RAW / "irgo_cache.json", {})
    evs, newn, fails = [], 0, 0
    for k in range(-7, A.irgo_days):
        d = (TODAY + dt.timedelta(days=k)).isoformat()
        s = get(f"{IRGO}/json/datepicker_data.html", {"action": "getIRschedule", "date": d},
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": IRGO + "/IR%EC%9D%BC%EC%A0%95"}, tries=2)
        try:
            h = html.unescape(json.loads(s)["htmlData"]) if s else ""
        except Exception:  # noqa: BLE001
            h = ""
        if not s:
            fails += 1
            if fails > 5 and not evs:
                return None, "접속 실패"
            continue
        cur = d
        for m in re.finditer(r'card-title[^>]*>([^<]+)<|data-href="([^"]+)"[^>]*>.*?txt-name[^>]*>([^<]*)</span>.*?txt-title[^>]*>([^<]*)</span>', h, re.S):
            if m.group(1):
                cur = norm_date(m.group(1)) or cur
                continue
            url, name, title = m.group(2), html.unescape(m.group(3)).strip(), html.unescape(m.group(4)).strip()
            iid = re.search(r"/(\d+)/", url)
            iid = iid.group(1) if iid else url
            if cur != d:
                continue
            if not cache.get(iid):
                p = get(url, tries=2)
                t = ""
                if p:
                    i = p.find('id="content"')
                    t = strip(re.sub(r"<[^>]+>", " | ", p[i:] if i > 0 else p))
                    t = re.sub(r"(\s*\|\s*)+", " | ", t)
                cache[iid] = t[:1500]
                newn += 1
                time.sleep(0.25)
            t = cache.get(iid, "")
            g = lambda rx: (re.search(rx, t) or [None, ""])[1].strip(" |")
            venue, tgt = g(r"장소\s*:\s*([^|]+)"), g(r"대상\s*:\s*([^|]+)")
            cont = g(r"내용\s*:\s*\|?\s*([^|]+)")
            rng = g(r"일정\s*\|\s*([^|]+)")
            tm = re.search(r"(\d{1,2}:\d{2})", rng)
            purpose = re.sub(r"^" + re.escape(name) + r"\s*,\s*", "", title)
            hosts = find_hosts(purpose)
            evs.append({"corp": name, "code": code_of(name), "date": d, "start": tm.group(1) if tm else "", "end": "",
                        "venue": venue[:160], "how": "", "target": tgt[:160], "purpose": (purpose + (" — " + cont if cont and cont not in purpose else ""))[:300],
                        "hosts": hosts, "title": purpose, "disc": "", "range": rng if "~" in rng else "",
                        "src": [{"s": "irgo", "url": url}]})
        time.sleep(0.3)
    cut = sorted(cache, key=lambda x: int(x) if x.isdigit() else 0)[-4000:]
    (RAW / "irgo_cache.json").write_text(json.dumps({k: cache[k] for k in cut}, ensure_ascii=False), "utf-8")
    log(f"  IRGO 일정 {len(evs)}건 (상세 새로 받음 {newn})")
    return evs, f"{len(evs)}건"


# ---------------------------------------------------------------- 합치기
def same(a, b):
    if (a.get("rcept_no") and a.get("rcept_no") == b.get("rcept_no")):
        return True
    ka = a.get("code") or nkey(a["corp"])
    kb = b.get("code") or nkey(b["corp"])
    if ka != kb or a["date"] != b["date"]:
        return False
    sa, sb = a.get("start") or "", b.get("start") or ""
    if not sa or not sb or sa == sb:
        return True
    # 같은 날 같은 회사라도 주최가 다르면(콥데이 여러 개) 다른 일정
    return False


PRI = {"dart": 0, "kind": 1, "irgo": 2}


def merge(evs):
    out = []
    for e in sorted(evs, key=lambda x: PRI.get(x["src"][0]["s"], 5)):
        hit = next((o for o in out if same(o, e)), None)
        if not hit:
            out.append(dict(e, src=list(e["src"])))
            continue
        for k, v in e.items():
            if k == "src":
                for s in v:
                    if not any(x["s"] == s["s"] for x in hit["src"]):
                        hit["src"].append(s)
            elif k == "hosts":
                for h in v:
                    if h not in hit["hosts"]:
                        hit["hosts"].append(h)
            elif v and not hit.get(k):
                hit[k] = v
    return out


def canon_hosts(hs, txt=""):
    out = []
    for h in hs or []:
        if re.fullmatch(r"(당사|자사|회사|본사|자체|당사\s*주최|당사\s*자체|.*\(당사\))", h.strip()):
            h = "자사"
        f = find_hosts(h)
        for x in (f or [re.sub(r"\(주\)|주식회사|\s+외(\s*\d+\s*개?사)?$", "", h).strip()]):
            if x and x not in out:
                out.append(x)
    if not out and txt:
        out = find_hosts(txt)
    return out


def finish(e):
    if not e.get("code"):
        e["code"] = code_of(e["corp"])
    e["hosts"] = canon_hosts(e.get("hosts"), " ".join(str(e.get(k) or "") for k in ("purpose", "title")))
    if not e.get("range"):
        e.pop("range", None)
    if e.get("range"):
        e["how"] = (e.get("how") or "") + (" · " if e.get("how") else "") + "기간 " + e.pop("range")
    if e.get("hosts") == [] and e.get("title", "").startswith("기업설명회") and any(x["s"] == "dart" for x in e["src"]):
        pass
    e["ch"], e["kind"] = classify(e)
    if e["code"] in COVER:
        e["ind"] = COVER[e["code"]]
    e["id"] = (e.get("code") or nkey(e["corp"])) + "_" + e["date"].replace("-", "") + "_" + (e.get("start") or "").replace(":", "")
    for k in ("content", "rcept_no"):
        e.pop(k, None) if not e.get(k) else None
    return e


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    store = jload(RAW / "store.json", {"events": [], "sources": {}})
    meta = store.get("sources", {})
    fresh = []

    def run(sid, name, url, note, fn):
        if not want(sid.split(":")[0]):
            return
        log(f"[{sid}] {name}")
        try:
            r = fn()
        except Exception as ex:  # noqa: BLE001
            log("  실패:", redact(ex))
            r = (None, f"오류: {redact(ex)}")
        if isinstance(r, dict):
            return r
        evs, msg = r
        ok = evs is not None
        meta[sid] = {"id": sid, "name": name, "url": url, "note": note, "ok": ok, "msg": msg,
                     "fetched": NOW.strftime("%Y-%m-%d %H:%M") if ok else meta.get(sid, {}).get("fetched", ""),
                     "count_new": len(evs or [])}
        if ok:
            for e in evs:
                fresh.append(e)

    run("dart", "DART 기업설명회 공시", "https://dart.fss.or.kr/", "OpenDART 거래소공시 중 '기업설명회(IR)개최' 본문: 일시·장소·방법·대상·목적·후원기관", src_dart)
    run("kind", "KIND IR일정", "https://kind.krx.co.kr/corpgeneral/irschedule.do?method=searchIRScheduleMain&gubun=iRScheduleCalendar",
        "한국거래소 KIND에 등록된 IR 일정(합동 IR·거래소 주관 포함)", src_kind)
    run("irgo", "IRGO IR일정", "https://m.irgo.co.kr/IR%EC%9D%BC%EC%A0%95", "한국IR협의회 IR 플랫폼의 일정(IPO IR·온라인 IR 포함)", src_irgo)
    if want("tg"):
        log("[tg] 텔레그램")
        try:
            tg = src_tg()
        except Exception as ex:  # noqa: BLE001
            log("  실패:", redact(ex))
            tg = {}
        for ch, name, note in TG:
            sid = "tg:" + ch
            evs = tg.get(sid)
            meta[sid] = {"id": sid, "name": f"텔레그램 {name}", "short": f"TG {name.split()[0]}", "url": f"https://t.me/s/{ch}", "note": note,
                         "ok": evs is not None, "fetched": NOW.strftime("%Y-%m-%d %H:%M") if evs is not None else meta.get(sid, {}).get("fetched", ""),
                         "count_new": len(evs or [])}
            fresh += evs or []

    # 누적: 이번에 다시 본 정보원의 '앞으로의' 일정은 새 값으로 교체, 지난 일정과 못 본 정보원 몫은 보관
    # 정보원마다 '이번에 다시 훑은 범위' 안의 앞으로 일정만 교체한다(짧게 도는 시간별 갱신이 범위 밖 일정을 지우지 않도록).
    seen_src = {sid for sid, m in meta.items() if m.get("ok") and m.get("fetched") == NOW.strftime("%Y-%m-%d %H:%M")}
    t0 = TODAY.isoformat()
    disc_from = (TODAY - dt.timedelta(days=max(A.days - 1, 0))).isoformat()
    kend = TODAY.replace(day=1) - dt.timedelta(days=1)
    for _ in range(A.kind_months):
        kend = (kend.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    kind_end = (kend - dt.timedelta(days=1)).isoformat()
    irgo_end = (TODAY + dt.timedelta(days=A.irgo_days - 1)).isoformat()

    def covered(sid, e):
        if sid not in seen_src or e["date"] < t0:
            return False
        if sid == "kind":
            return e["date"] <= kind_end
        if sid == "irgo":
            return e["date"] <= irgo_end
        return bool(e.get("disc")) and e["disc"] >= disc_from      # dart·텔레그램: 다시 본 공시일 범위
    old = []
    for e in store.get("events", []):
        srcs = [s for s in e.get("src", []) if not covered(s["s"], e)]
        if srcs and e["date"] >= (TODAY - dt.timedelta(days=150)).isoformat():
            old.append(dict(e, src=srcs))
    events = [finish(e) for e in merge(fresh + old)]
    events = [e for e in events if e["date"] and "2020" < e["date"] < (TODAY + dt.timedelta(days=400)).isoformat()]
    events.sort(key=lambda e: (e["date"], e.get("start") or "99", e["corp"]))
    # 정보원별 현재 보유 건수
    for sid, m in meta.items():
        m["count"] = sum(1 for e in events if any(s["s"] == sid for s in e["src"]))
    short = {"dart": "DART", "kind": "KIND", "irgo": "IRGO"}
    for sid, m in meta.items():
        m.setdefault("short", short.get(sid, sid))
    prev = jload(RAW / "store.json", {}).get("events")
    if prev == json.loads(json.dumps(events, ensure_ascii=False)):
        log(f"변경 없음: 일정 {len(events)}건 그대로 (파일을 다시 쓰지 않아 커밋도 생기지 않음)")
        return
    store = {"updated": NOW.strftime("%Y-%m-%d %H:%M"), "sources": meta, "events": events}
    (RAW / "store.json").write_text(json.dumps(store, ensure_ascii=False, indent=0), "utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    order = ["dart", "kind", "irgo"] + ["tg:" + c for c, _, _ in TG]
    srcs = [meta[s] for s in order if s in meta] + [m for s, m in meta.items() if s not in order]
    OUT.write_text(json.dumps({"generated": NOW.strftime("%Y-%m-%d %H:%M"), "asof": TODAY.isoformat(), "sources": srcs,
                               "industries": INDUSTRY_NAMES, "events": events}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    up = sum(1 for e in events if e["date"] >= TODAY.isoformat())
    log(f"완료: 일정 {len(events)}건 (예정 {up}건) → {OUT.relative_to(ROOT)}")
    for m in srcs:
        log(f"  {m['name']}: {m.get('count', 0)}건 {'정상' if m.get('ok') else '실패'} {m.get('msg', '')}")


if __name__ == "__main__":
    main()
