#!/usr/bin/env python3
"""IR 일정 대시보드의 '회사 이름 → IR 자료' 목록을 만든다 (표준 라이브러리만, 키 없음).

정보원
  1) IRGO 회사별 IR 자료 목록 m.irgo.co.kr/IR-COMP/<종목코드> → 상세 페이지에서 발표자료 PDF 원본 링크(file.irgo.co.kr)
  2) 업종 대시보드가 이미 모아 둔 docs/*/data/ir_web.json (같은 IRGO 자료, PDF 링크 포함)

IR 일정(docs/ir/data/ir_events.json)에 나오는 회사만, 일정이 가까운 회사부터 본다.
회사 목록은 하루에 한 번, 일정이 ±3일 안에 있으면 매 실행마다 다시 본다(발표 당일·다음날 올라오는 자료를 잡기 위해).
PDF 파일은 저장소에 올리지 않고 원본 링크만 저장한다.

  python scripts/ir/materials.py              # 기본: 한 번에 최대 260개 회사 목록
  python scripts/ir/materials.py --max 50
출력: docs/ir/data/ir_docs.json  {generated, companies:{코드:[{id,date,title,kind,page,pdf}]}}
캐시: raw/ir_schedule/materials.json
"""
import argparse
import datetime as dt
import glob
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "docs" / "ir" / "data" / "ir_events.json"
OUT = ROOT / "docs" / "ir" / "data" / "ir_docs.json"
CACHE = ROOT / "raw" / "ir_schedule" / "materials.json"
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
TODAY = NOW.date()
IRGO = "https://m.irgo.co.kr"
UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
      "Referer": IRGO + "/", "Accept-Language": "ko-KR,ko;q=0.9"}

ap = argparse.ArgumentParser()
ap.add_argument("--max", type=int, default=260, help="한 번에 새로 볼 회사 목록 수")
ap.add_argument("--detail", type=int, default=3, help="회사마다 PDF 링크를 찾을 최근 자료 수")
ap.add_argument("--budget", type=int, default=1500, help="이번 실행에서 쓸 최대 초")
A, _ = ap.parse_known_args()
T0 = time.time()


def log(*a):
    print(*a, flush=True)


def get(url, tries=2):
    p = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(urllib.parse.unquote(p.path), safe="/")))
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001  (IRGO 주소에는 키가 없어 그대로 찍어도 안전)
            log(f"  실패({i + 1}/{tries}) {urllib.parse.unquote(url)[:80]} — {e}")
            if getattr(e, "code", 0) in (403, 404, 410):
                return None
            time.sleep(2 * (i + 1))
    return None


def jload(p, d):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return d


def normdate(s):
    s = (s or "").strip()
    m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", s)
    if m:
        return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.search(r"(\d+)\s*일\s*전", s)
    if m:
        return (TODAY - dt.timedelta(days=int(m[1]))).isoformat()
    if "어제" in s:
        return (TODAY - dt.timedelta(days=1)).isoformat()
    if re.search(r"(시간|분|초)\s*전|방금|오늘", s):
        return TODAY.isoformat()
    m = re.search(r"(\d+)\s*(주|개월|달)\s*전", s)
    if m:
        return (TODAY - dt.timedelta(days=int(m[1]) * (7 if m[2] == "주" else 30))).isoformat()
    return ""


def items(h):
    """IRGO 회사 페이지의 IR 자료·회사 실적자료 목록 (증권사 리포트는 뺀다)."""
    out, seen = [], set()
    for m in re.finditer(r'data-href="(https://m\.irgo\.co\.kr/(IR자료|리포트)/(\d+)/[^"]+)">(.*?)</li>', h, re.S):
        url, kind, iid, body = m.groups()
        t = re.search(r"<h3[^>]*>(.*?)</h3>", body, re.S)
        tail = re.search(r"tail_txt[^>]*>(.*?)</em>", body, re.S)
        who, _, date = html.unescape(tail.group(1)).partition("I") if tail else ("", "", "")
        if kind == "리포트" and "IR팀" not in who:
            continue
        if iid in seen:
            continue
        seen.add(iid)
        out.append({"id": iid, "kind": "IR자료" if kind == "IR자료" else "실적자료", "date": normdate(date),
                    "title": html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else "", "page": url})
    return sorted(out, key=lambda x: x["date"], reverse=True)


def pdf_link(h):
    c = re.findall(r'(?:href|src|data-src|data-url)="([^"]+?\.pdf[^"]*)"', h, re.I)
    c += re.findall(r"'(https?://[^']+?\.pdf[^']*)'", h, re.I)
    c = [html.unescape(x) if x.startswith("http") else urllib.parse.urljoin(IRGO + "/", html.unescape(x)) for x in c]
    c.sort(key=lambda u: 0 if "file.irgo.co.kr" in u else 1)
    return c[0] if c else ""


def main():
    ev = jload(EVENTS, {}).get("events", [])
    cache = jload(CACHE, {})
    # 업종 대시보드가 이미 모은 IRGO 자료로 먼저 채운다
    for f in glob.glob(str(ROOT / "docs" / "*" / "data" / "ir_web.json")) + [str(ROOT / "docs" / "data" / "ir_web.json")]:
        for code, lst in (jload(f, {}).get("companies") or {}).items():
            c = cache.setdefault(code, {"fetched": "", "items": []})
            have = {x["id"]: x for x in c["items"]}
            for x in lst:
                if x.get("pdf") and not (have.get(x["id"]) or {}).get("pdf"):
                    have[x["id"]] = {k: x.get(k, "") for k in ("id", "date", "title", "kind", "page", "pdf")}
            c["items"] = sorted(have.values(), key=lambda x: x["date"], reverse=True)
    # 일정이 오늘과 가까운 회사부터
    near = {}
    for e in ev:
        if not e.get("code") or not re.fullmatch(r"[0-9A-Z]{6}", e["code"]):
            continue
        d = abs((dt.date.fromisoformat(e["date"]) - TODAY).days)
        near[e["code"]] = min(near.get(e["code"], 999), d)
    order = sorted(near, key=lambda c: (near[c], c))
    done = 0
    for code in order:
        if done >= A.max or time.time() - T0 > A.budget:
            break
        c = cache.setdefault(code, {"fetched": "", "items": []})
        last = c.get("fetched", "")
        hot = near[code] <= 3
        if last and ((hot and last >= (NOW - dt.timedelta(hours=6)).strftime("%Y-%m-%d %H:%M"))
                     or (not hot and last[:10] >= (TODAY - dt.timedelta(days=0 if near[code] <= 14 else 6)).isoformat())):
            continue
        h = get(f"{IRGO}/IR-COMP/{code}")
        done += 1
        if h is None:
            continue
        its = items(h)
        have = {x["id"]: x for x in c["items"]}
        for n, it in enumerate(its[:20]):
            old = have.get(it["id"], {})
            it["pdf"] = old.get("pdf", "")
            if not it["pdf"] and n < A.detail and time.time() - T0 < A.budget:
                d = get(it["page"])
                it["pdf"] = pdf_link(d or "")
                time.sleep(0.4)
            have[it["id"]] = it
        c["items"] = sorted(have.values(), key=lambda x: x["date"], reverse=True)[:20]
        c["fetched"] = NOW.strftime("%Y-%m-%d %H:%M")
        time.sleep(0.4)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), "utf-8")
    want = set(near)
    out = {k: [{kk: x.get(kk, "") for kk in ("id", "date", "title", "kind", "page", "pdf")} for x in v["items"][:10]]
           for k, v in cache.items() if k in want and v.get("items")}
    old = jload(OUT, {}).get("companies")
    if old != out:
        OUT.write_text(json.dumps({"generated": NOW.strftime("%Y-%m-%d %H:%M"), "source": "IRGO 회사별 IR 자료(발표자료 PDF 원본 링크)",
                                   "companies": out}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    log(f"IR 자료: 회사 목록 {done}곳 새로 봄, 자료가 있는 회사 {len(out)}곳 / 일정 회사 {len(want)}곳 ({int(time.time() - T0)}초)")


if __name__ == "__main__":
    main()
