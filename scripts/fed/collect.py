"""연준 위원·한은 총재 새 발언 자동 수집 → docs/fed/data/auto.json

정보원(API 키 없음):
  - Google News RSS: 위원별 한국어·영어 검색어(officials.json q_ko/q_en), 최근 30일
  - federalreserve.gov 연설 RSS(이사·의장 연설)
제목·요약에서 위원 이름(alias)을 찾아 배정하고, 점수는 화면(fed.js)이 lexicon.json으로 계산한다.
기존 항목은 유지하고 새 항목만 더한다(위원별 최근 400건, 400일).

사용: python scripts/fed/collect.py [--limit-officials N] [--backfill]
  --backfill: 최근 360일을 90일 구간 4개로 나눠 한 번 채운다(평소 실행은 최근 30일만)
"""
import argparse, datetime as dt, email.utils, html, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs/fed/data"
UA = "Mozilla/5.0 (kdash fed collector)"
CTX = re.compile(r"연준|연은|연방준비|Fed\b|Federal Reserve|FOMC|총재|이사", re.I)
POLICY = re.compile(r"금리|물가|인플레|긴축|완화|인상|인하|동결|통화정책|경기|고용|성장|유동성|양적|환율|rate|inflation|polic|hike|cut|tighten|eas(e|ing)|econom|labor|jobs|balance sheet|liquidity|repo|tariff|prices", re.I)
FED_RSS = "https://www.federalreserve.gov/feeds/speeches.xml"


def get(url, timeout=20, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(6 * (i + 1))


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def parse_rss(raw):
    out = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        t = clean(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        desc = clean(it.findtext("description"))
        src = clean(it.findtext("source"))
        pd = it.findtext("pubDate")
        try:
            d = email.utils.parsedate_to_datetime(pd).astimezone(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
        except Exception:
            d = dt.date.today().isoformat()
        if src and t.endswith(" - " + src):
            t = t[: -len(src) - 3]
        if desc.startswith(t):  # Google News 요약은 제목 반복 + 출처
            desc = ""
        out.append({"title": t, "link": link, "desc": desc[:400], "source": src, "date": d})
    return out


def gnews(q, lang, window=None):
    if lang == "ko":
        p = "hl=ko&gl=KR&ceid=KR:ko"
    else:
        p = "hl=en-US&gl=US&ceid=US:en"
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + (f" after:{window[0]} before:{window[1]}" if window else " when:30d")) + "&" + p
    return parse_rss(get(url))


def match(off, text):
    hit = any(a.lower() in text.lower() for a in off["alias"])
    if hit and off.get("ctx") and not CTX.search(text):
        return False
    return hit


def norm(t):
    return re.sub(r"[^0-9a-z가-힣]", "", t.lower())[:60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-officials", type=int, default=0)
    ap.add_argument("--backfill", action="store_true")
    a = ap.parse_args()
    offs = json.loads((DATA / "officials.json").read_text(encoding="utf-8"))["officials"]
    if a.limit_officials:
        offs = offs[: a.limit_officials]
    path = DATA / "auto.json"
    store = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": []}
    seen = {norm(x["title"]) for x in store["items"]}
    new, errs = 0, 0

    def add(off, it, lang):
        nonlocal new
        k = norm(it["title"])
        if not k or k in seen:
            return
        seen.add(k)
        store["items"].append({"who": off["id"], "lang": lang, **it})
        new += 1

    today = dt.date.today()
    windows = [None]
    if a.backfill:
        windows = [((today - dt.timedelta(days=90 * (k + 1))).isoformat(), (today - dt.timedelta(days=90 * k - 1)).isoformat()) for k in range(4)]
    jobs = [(off, lang, q, w) for off in offs for lang, q in (("ko", off.get("q_ko")), ("en", off.get("q_en"))) if q for w in windows]
    for off, lang, q, w in jobs:
        if True:
            try:
                items = gnews(q, lang, w)
            except Exception as e:  # URL에 키 없음, 그래도 메시지만 짧게
                errs += 1
                print(f"[warn] {off['id']} {lang}: {type(e).__name__}", file=sys.stderr)
                continue
            for it in items:
                txt = it["title"] + " " + it["desc"]
                if match(off, txt) and POLICY.search(txt):
                    add(off, it, lang)
            time.sleep(1.0)
    # 연준 이사·의장 공식 연설
    try:
        for it in parse_rss(get(FED_RSS)):
            txt = it["title"] + " " + it["desc"]
            for off in offs:
                if off["org"] == "Board" and match(off, txt):
                    it["source"] = "federalreserve.gov"
                    add(off, it, "en")
                    break
    except Exception as e:
        print(f"[warn] fed speeches: {type(e).__name__}", file=sys.stderr)

    cutoff = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    by = {}
    for x in sorted(store["items"], key=lambda x: x["date"], reverse=True):
        if x["date"] < cutoff:
            continue
        by.setdefault(x["who"], []).append(x)
    store["items"] = [x for v in by.values() for x in v[:400]]
    store["items"].sort(key=lambda x: x["date"], reverse=True)
    store["updated"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M KST")
    path.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"new={new} total={len(store['items'])} errors={errs}")


if __name__ == "__main__":
    main()
