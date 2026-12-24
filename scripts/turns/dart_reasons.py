#!/usr/bin/env python3
"""회사가 DART에 직접 쓴 '실적 변동 사유'와 수주(단일판매·공급계약) 공시를 모든 업종·모든 회사에 대해 모은다.

채진 요청(2026-12-02): '매출·이익이 크게 바뀐 해, 왜 그랬나'가 업종 비교·일반 사건 위주라 알맹이가 없다.
실제 사업상 무엇이 바뀌었는지(고객 증설·수주·제품·인수 등) 사실관계를 적어 달라. 모든 기업, 모든 연도.

여기서 모으는 1차 사실(회사 공시):
  1) 「매출액또는손익구조30%(대규모법인은15%)이상변경」 공시 — 매출·영업이익·순이익이 크게 바뀐 해에 회사가
     반드시 내는 공시로, '변동 주요원인'에 회사가 직접 이유를 적는다(예: "반도체 클린룸 공사 완공에 따른 매출 감소").
  2) 「단일판매ㆍ공급계약체결」 공시 — 수주. 계약 상대방·금액·매출액 대비 비율·계약 내용·기간.
     (2026-12-02 '수주공시 월별 3년치' 스레드가 별도로 최근 3년 월별 차트를 만든다. 여기서는 2016년부터 연도별 원인 설명용.)

출력: docs/<업종>/data/dart_reasons.json (화장품 docs/data/dart_reasons.json)
  {"updated", "companies": {code: {"reasons": {year: [{"d","basis","rev","op","ni","why","u"}]},
                                   "orders": {year: [{"d","what","who","amt","pct","from","to","u"}]}}}}
캐시: raw/causes/dart_cache.json (공시 원문은 한 번만 받는다. 매일 실행해도 새 공시만 받음)
  3) 사업보고서 '사업의 개요'·'매출(및 수주상황)' 절 → raw/causes/biz/<code>.json {사업연도: {overview, sales, u}}
     (3개년 부문별 매출이 실리므로 최신 + 3년 간격 보고서만 받아 2016년부터 부문별 매출을 잇는다. 매일 조사 작업이 읽는다)

DART 키(DART_API_KEY)는 Actions 비밀값으로만 쓰고, 로그에는 URL·키·오류 원문을 절대 찍지 않는다(2026-11-29 키 노출 사고 규칙).
실행: python scripts/turns/dart_reasons.py [--industry food] [--codes 037350,003960] [--max-docs 3000]
"""
import argparse
import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"
CACHE = ROOT / "raw/causes/dart_cache.json"
DART = "https://opendart.fss.or.kr/api"
START = "20160101"
REASON_PAT = re.compile(r"매출액\s*또는\s*손익구조")
ORDER_PAT = re.compile(r"단일판매|공급계약")
PARSER = 2


def log(*a):
    print(*a, flush=True)


def http_get(url, params, raw=False, retries=3):
    full = f"{url}?{urllib.parse.urlencode(params)}"
    for i in range(retries):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": "kcosmetics-dashboard/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            return body if raw else body.decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            # 키가 들어간 URL·오류 원문은 찍지 않는다
            log(f"  GET 실패 ({i + 1}/{retries}) {url.rsplit('/', 1)[-1].split('?')[0]} — {type(e).__name__}")
            time.sleep(2 * (i + 1))
    return None


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def industries(sel=None):
    out = []
    if (DOCS / "data/companies.json").exists():
        out.append(("cosmetics", DOCS / "data"))
    for p in sorted(DOCS.glob("*/data/companies.json")):
        out.append((p.parent.parent.name, p.parent))
    if sel and sel != "all":
        out = [x for x in out if x[0] == sel]
    return out


def corp_codes(key):
    body = http_get(f"{DART}/corpCode.xml", {"crtfc_key": key}, raw=True)
    if not body or body[:2] != b"PK":
        return {}
    z = zipfile.ZipFile(io.BytesIO(body))
    root = ET.fromstring(z.read(z.namelist()[0]))
    m = {}
    for el in root.iter("list"):
        sc = (el.findtext("stock_code") or "").strip()
        if sc:
            m[sc] = el.findtext("corp_code")
    return m


def disclosures(key, corp, bgn):
    """거래소 공시(I) 목록 중 손익구조 변경·단일판매 공시."""
    out, page = [], 1
    while True:
        txt = http_get(f"{DART}/list.json", {"crtfc_key": key, "corp_code": corp, "bgn_de": bgn,
                                             "end_de": dt.date.today().strftime("%Y%m%d"), "pblntf_ty": "I",
                                             "page_no": page, "page_count": 100})
        try:
            j = json.loads(txt or "{}")
        except json.JSONDecodeError:
            break
        if j.get("status") not in ("000", None):
            if j.get("status") != "013":  # 013 = 조회 결과 없음
                log(f"  list 상태 {j.get('status')}")
            break
        for r in j.get("list") or []:
            nm = r.get("report_nm", "")
            if REASON_PAT.search(nm) or ORDER_PAT.search(nm):
                out.append({"rcept_no": r["rcept_no"], "d": r["rcept_dt"], "nm": re.sub(r"\s+", " ", nm).strip()})
        if page >= int(j.get("total_page") or 1):
            break
        page += 1
        time.sleep(0.15)
    return out


def xml_to_text(x):
    x = re.sub(r"(?is)<(script|style).*?</\1>", "", x)
    x = re.sub(r"(?i)</?TR[^>]*>", "\n", x)
    x = re.sub(r"(?i)<(TD|TH|TE|TU)[^>]*>", " | ", x)
    x = re.sub(r"(?i)<(P|BR|TITLE|SECTION-\d)[^>]*>", "\n", x)
    x = re.sub(r"<[^>]+>", "", x)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&cr;", "\n")):
        x = x.replace(a, b)
    x = re.sub(r"[ \t ]+", " ", x)
    x = re.sub(r"\n\s*\n+", "\n", x)
    return x.strip()


def doc_text(key, rcept_no):
    body = http_get(f"{DART}/document.xml", {"crtfc_key": key, "rcept_no": rcept_no}, raw=True)
    if not body or body[:2] != b"PK":
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(body))
        name = max(z.namelist(), key=lambda nm: z.getinfo(nm).file_size)
        raw = z.read(name)
        x = raw.decode("utf-8", errors="ignore")
        if "계약" not in x and "매출" not in x:
            x = raw.decode("euc-kr", errors="ignore")
        return xml_to_text(x)
    except Exception as e:  # noqa: BLE001
        log(f"  문서 해제 실패 — {type(e).__name__}")
        return None


# ---------------------------------------------------------------- 파싱
NUM = re.compile(r"-?\(?[\d,]{1,}\)?(?:\.\d+)?")


def _nums(line):
    out = []
    for t in NUM.findall(line):
        neg = t.startswith("-") or t.startswith("(")
        v = t.strip("-()").replace(",", "")
        if not v or not re.fullmatch(r"\d+(\.\d+)?", v):
            continue
        out.append(-float(v) if neg else float(v))
    return out


def _row(text, label):
    """'- 매출액 | 당해 | 직전 | 증감 | 증감비율' 행 → (당해, 직전, 증감률%)."""
    for line in text.split("\n"):
        if re.search(label, line):
            n = _nums(re.sub(label, "", line))
            if len(n) >= 2:
                cur, prev = n[0], n[1]
                rate = n[3] if len(n) >= 4 else None
                return {"cur": cur, "prev": prev, "rate": rate}
    return None


def parse_reason(t):
    basis = "연결" if re.search(r"재무제표의\s*종류\s*\|?\s*연결", t) else ("별도" if re.search(r"재무제표의\s*종류\s*\|?\s*(별도|개별)", t) else "")
    unit = 1.0
    um = re.search(r"\(단위\s*:\s*(천원|백만원|원)\)", t)
    if um:
        unit = {"원": 1e-6, "천원": 1e-3, "백만원": 1.0}[um.group(1)]
    def eok(r):
        if not r:
            return None
        return {"cur": round(r["cur"] * unit / 100), "prev": round(r["prev"] * unit / 100), "rate": r["rate"]}
    rev = eok(_row(t, r"매\s*출\s*액(?!\s*또는)(?!\s*대비)"))
    op = eok(_row(t, r"영\s*업\s*이\s*익|영업손익"))
    ni = eok(_row(t, r"당\s*기\s*순\s*이\s*익|당기순손익"))
    m = re.search(r"변\s*동\s*(?:의\s*)?주\s*요\s*원\s*인\s*\|?(.*?)(?=\n\s*\d{1,2}\s*\.\s*(?:이사회|감사|기타|공시|재무)|이사회\s*결의|감사의견|※\s*관련\s*공시|\Z)", t, re.S)
    why = ""
    if m:
        why = re.sub(r"\s*\|\s*", " ", m.group(1))
        why = re.sub(r"\s+", " ", why).strip(" -:|")
        why = re.sub(r"\s*\d{1,2}\s*\.?\s*$", "", why).strip(" -:|")     # 다음 항목 번호 꼬리("5.") 제거
        # 같은 문장이 두 번 실린 경우(표 칸 중복) 한 번만
        half = len(why) // 2
        if half > 20 and why[:half].strip() == why[half:].strip():
            why = why[:half].strip()
        parts = []
        for seg in re.split(r"(?=\s-\s)|(?=\s\d\)\s)", why):
            if seg.strip(" -") and seg.strip(" -") not in [x.strip(" -") for x in parts]:
                parts.append(seg)
        why = "".join(parts).strip(" -")
    return {"basis": basis, "rev": rev, "op": op, "ni": ni, "why": why[:900]}


def _field(t, pats, maxlen=160):
    for p in pats:
        m = re.search(p + r"\s*\|?\s*([^\n|]{1,%d})" % maxlen, t)
        if m and m.group(1).strip(" -"):
            return re.sub(r"\s+", " ", m.group(1)).strip(" -")
    return ""


def parse_order(t):
    what = _field(t, [r"판매\s*[ㆍ·]?\s*공급\s*계약\s*(?:내용|구분)\s*(?:\|\s*-\s*체결계약명)?", r"체결\s*계약명", r"계약\s*내용"])
    who = _field(t, [r"계약\s*상대(?:방)?\s*(?:\|\s*-?\s*회사명)?", r"계약상대"])
    amt = None
    m = re.search(r"계약\s*금액[^\n]{0,40}?([\d,]{7,})", t) or re.search(r"계약\s*금액(?:.|\n){0,200}?([\d,]{7,})", t)
    if m:
        try:
            amt = round(float(m.group(1).replace(",", "")) / 1e8, 1)  # 원 → 억원
        except ValueError:
            pass
    pct = None
    m = re.search(r"매출액\s*대비\s*\(?%?\)?\s*\|?\s*([\d.,]+)", t)
    if m:
        try:
            pct = float(m.group(1).replace(",", ""))
        except ValueError:
            pass
    d0 = _field(t, [r"계약\s*기간\s*\|?\s*시작일"], 20)
    d1 = _field(t, [r"종료일"], 20)
    return {"what": what, "who": who, "amt": amt, "pct": pct, "from": d0[:10], "to": d1[:10]}


def annual_reports(key, corp):
    """정기공시(A) 중 사업보고서 목록(정정 포함 최신만)."""
    out, page = {}, 1
    while True:
        txt = http_get(f"{DART}/list.json", {"crtfc_key": key, "corp_code": corp, "bgn_de": START,
                                             "end_de": dt.date.today().strftime("%Y%m%d"), "pblntf_ty": "A",
                                             "page_no": page, "page_count": 100})
        try:
            j = json.loads(txt or "{}")
        except json.JSONDecodeError:
            break
        for r in j.get("list") or []:
            m = re.search(r"사업보고서\s*\((\d{4})\.(\d{2})\)", r.get("report_nm", ""))
            if m:
                fy = m.group(1)
                if fy not in out or r["rcept_dt"] > out[fy]["d"]:
                    out[fy] = {"rcept_no": r["rcept_no"], "d": r["rcept_dt"]}
        if page >= int(j.get("total_page") or 1):
            break
        page += 1
        time.sleep(0.15)
    return out


def biz_sections(t):
    """사업보고서 본문에서 '사업의 개요'(앞부분)와 '매출(및 수주상황)' 절만 잘라 낸다."""
    def cut(start, end, n):
        m = re.search(start, t)
        if not m:
            return ""
        rest = t[m.start():]
        e = re.search(end, rest[200:])
        return rest[: (e.start() + 200) if e else n][:n]
    ov = cut(r"1\.\s*사업의\s*개요", r"\n\s*2\.\s*주요\s*제품", 3500)
    sales = cut(r"\n\s*\d\.\s*매출\s*(?:및\s*수주\s*상황|에\s*관한\s*사항)?", r"\n\s*\d\.\s*(?:위험\s*관리|파생|시장\s*위험|주요\s*계약|연구\s*개발)", 14000)
    # 2026-12-11: 기업 설명 보강(config/biz)용 — 주요 제품 매출 비중 표와 원재료 절
    prod = cut(r"\n\s*2\.\s*주요\s*제품", r"\n\s*3\.\s*(?:주요\s*)?원재료", 5000)
    mat = cut(r"\n\s*3\.\s*(?:주요\s*)?원재료", r"\n\s*4\.\s*매출", 4000)
    return {"overview": ov, "sales": sales, "products": prod, "materials": mat}


def fiscal_year(d):
    """손익구조 변경 공시 접수일 → 대상 사업연도(대부분 다음 해 1~3월 제출)."""
    y, m = int(d[:4]), int(d[4:6])
    return str(y - 1 if m <= 6 else y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--industry", default="all")
    ap.add_argument("--codes", default="")
    ap.add_argument("--max-docs", type=int, default=3000, help="한 번 실행에 받을 공시 원문 최대 건수(DART 하루 한도 보호)")
    ap.add_argument("--orders", type=int, default=0, help="1이면 수주 공시 원문도 받음(기본 끔: 수주는 update-orders.yml 의 orders.json 이 정정 사슬까지 반영해 2016년부터 수집)")
    ap.add_argument("--biz", type=int, default=1, help="1이면 사업보고서 '매출·수주' 절도 받음(raw/causes/biz/<code>.json)")
    a = ap.parse_args()
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        log("DART_API_KEY 없음 — 건너뜀")
        return
    cache = jload(CACHE, {}) or {}
    cache.setdefault("lists", {})
    cache.setdefault("docs", {})
    if cache.get("parser") != PARSER:      # 파서가 바뀌면 원문을 다시 받아 다시 읽는다
        cache["docs"] = {}
        cache["parser"] = PARSER
    cc = corp_codes(key)
    log(f"corp 코드 {len(cc)}개")
    if not cc:
        return
    want = {c.strip() for c in a.codes.split(",") if c.strip()}
    today = dt.date.today().strftime("%Y%m%d")
    docs_left = a.max_docs
    for ind, data in industries(a.industry):
        cos = (jload(data / "companies.json", {}) or {}).get("companies") or []
        res = (jload(data / "dart_reasons.json", {}) or {}).get("companies") or {}
        n_new = 0
        for c in cos:
            code = c["code"]
            if want and code not in want:
                continue
            corp = cc.get(code)
            if not corp:
                continue
            L = cache["lists"].get(code) or {"upto": None, "items": []}
            bgn = L["upto"] or START
            if L["upto"] != today:
                new = disclosures(key, corp, bgn)
                have = {x["rcept_no"] for x in L["items"]}
                L["items"] += [x for x in new if x["rcept_no"] not in have]
                L["upto"] = today
                cache["lists"][code] = L
            reasons, orders = {}, {}
            for x in L["items"]:
                is_reason = bool(REASON_PAT.search(x["nm"]))
                if not is_reason and not a.orders:
                    continue
                if "정정" in x["nm"] and not is_reason:
                    pass
                D = cache["docs"].get(x["rcept_no"])
                if D is None and docs_left > 0:
                    t = doc_text(key, x["rcept_no"])
                    docs_left -= 1
                    time.sleep(0.15)
                    if t is None:
                        continue
                    D = parse_reason(t) if is_reason else parse_order(t)
                    cache["docs"][x["rcept_no"]] = D
                    n_new += 1
                if D is None:
                    continue
                u = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={x['rcept_no']}"
                d = f"{x['d'][:4]}-{x['d'][4:6]}-{x['d'][6:]}"
                if is_reason:
                    reasons.setdefault(fiscal_year(x["d"]), []).append(dict(D, d=d, u=u, nm=x["nm"]))
                else:
                    if "해지" in x["nm"] or "취소" in x["nm"]:
                        D = dict(D, cancel=True)
                    orders.setdefault(x["d"][:4], []).append(dict(D, d=d, u=u, nm=x["nm"]))
            # 같은 해 정정 공시가 여럿이면 가장 늦은 것(정정 반영) 하나만
            for y, v in reasons.items():
                v.sort(key=lambda z: z["d"])
                best = {}
                for z in v:
                    best[z.get("basis") or "-"] = z
                reasons[y] = list(best.values())
            # 사업보고서 '매출(및 수주상황)' 절: 3개년 부문별 매출이 실리므로 3년 간격(+최신)으로 받으면 2016년부터 이어진다
            if a.biz:
                B = cache.setdefault("biz_list", {}).get(code)
                if not B or B.get("upto", "")[:6] != today[:6]:
                    B = {"upto": today, "reports": annual_reports(key, corp)}
                    cache["biz_list"][code] = B
                fys = sorted(B["reports"])
                if fys:
                    pick = {fys[-1]} | {f for f in fys if (int(fys[-1]) - int(f)) % 3 == 0}
                    bdir = ROOT / "raw/causes/biz"
                    bdir.mkdir(parents=True, exist_ok=True)
                    bf = bdir / f"{code}.json"
                    bj = jload(bf, {}) or {}
                    for fy in sorted(pick):
                        rn = B["reports"][fy]["rcept_no"]
                        have = bj.get(fy) or {}
                        # 최신 보고서는 주요 제품·원재료 절까지 있어야 함(12/11 추가 전 캐시는 한 번 다시 받음)
                        if (have.get("rcept_no") == rn and ("products" in have or fy != fys[-1])) or docs_left <= 0:
                            continue
                        t = doc_text(key, rn)
                        docs_left -= 1
                        time.sleep(0.15)
                        if t:
                            bj[fy] = dict(biz_sections(t), rcept_no=rn, u=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rn}")
                            n_new += 1
                    if bj:
                        bf.write_text(json.dumps(bj, ensure_ascii=False, indent=0), encoding="utf-8")
            if reasons or orders:
                res[code] = {"reasons": reasons, "orders": orders}
            if docs_left <= 0:
                log("  공시 원문 한도 도달 — 나머지는 다음 실행에")
                break
        (data / "dart_reasons.json").write_text(json.dumps({"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                                            "note": "회사 DART 공시: 손익구조 30%(15%) 이상 변경 사유 + 단일판매·공급계약(수주)",
                                                            "companies": res}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        log(f"{ind}: {len(res)}개사 (새 원문 {n_new}건)")
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        if docs_left <= 0:
            break


if __name__ == "__main__":
    main()
