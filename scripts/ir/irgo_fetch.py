"""IRGO(m.irgo.co.kr) 회사별 IR 자료를 GitHub Actions에서 수집한다.
- 목록: m.irgo.co.kr/IR-COMP/<코드> → raw/<업종>/irgo/<코드>.html
- 상세: IR자료/<id>/TB/... 와 '해당기업 IR팀' 리포트 페이지 → 첨부 PDF 원본 링크(file.irgo.co.kr)
- 텍스트: raw/<업종>/ir_text/<코드>_<날짜>_<id>.txt (pypdf)
- 목록 JSON: docs/<업종>/data/ir_web.json {fetched, source, companies:{code:[{date,title,kind,page,pdf,text,kb,pages}]}}"""
import json, os, re, sys, time, argparse, html, urllib.request, urllib.parse
ap = argparse.ArgumentParser()
ap.add_argument("--industry", default=""); ap.add_argument("--codes", default="")
ap.add_argument("--pdf", type=int, default=6, help="회사당 PDF 내려받을 최근 자료 수")
ap.add_argument("--probe", action="store_true", help="상세 페이지 HTML만 저장")
ap.add_argument("--retext", action="store_true", help="본문이 비정상적으로 짧은 기존 자료를 다시 추출(OCR)")
ap.add_argument("--figs", type=int, default=40, help="최신 IR 자료에 그림이 없는 회사를 이번 실행에서 몇 곳까지 다시 받아 그림을 만들지")
a = ap.parse_args()
ind = a.industry
cfg = f"config/{ind}/companies.json" if ind else "config/companies.json"
cj = json.load(open(cfg, encoding="utf-8")); L = cj if isinstance(cj, list) else cj.get("companies", cj)
codes = a.codes.split(",") if a.codes else [c["code"] for c in L]
RAW = f"raw/{ind}" if ind else "raw"; DOC = f"docs/{ind}" if ind else "docs"
os.makedirs(f"{RAW}/irgo", exist_ok=True); os.makedirs(f"{RAW}/ir_text", exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
      "Referer": "https://m.irgo.co.kr/"}
def get(u, binary=False):
    p = urllib.parse.urlsplit(u); u = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(p.path)))
    b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read()
    return b if binary else b.decode("utf-8", "replace")
def normdate(s):
    """'2026-08-12', '2026.08.12', '2일전', '3시간전', '어제', '방금' → YYYY-MM-DD (KST 기준)"""
    import datetime as dt
    s = (s or "").strip(); now = dt.datetime.utcnow() + dt.timedelta(hours=9)
    m = re.search(r'(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})', s)
    if m: return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.search(r'(\d+)\s*일\s*전', s)
    if m: return (now - dt.timedelta(days=int(m[1]))).strftime("%Y-%m-%d")
    if "어제" in s: return (now - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    if re.search(r'(시간|분|초)\s*전|방금|오늘', s): return now.strftime("%Y-%m-%d")
    m = re.search(r'(\d+)\s*(주|개월|달)\s*전', s)
    if m: return (now - dt.timedelta(days=int(m[1]) * (7 if m[2] == "주" else 30))).strftime("%Y-%m-%d")
    return ""
def items(h):
    out = []
    for m in re.finditer(r'data-href="(https://m\.irgo\.co\.kr/(IR자료|리포트)/(\d+)/[^"]+)">(.*?)</li>', h, re.S):
        url, kind, iid, body = m.groups()
        t = re.search(r'<h3[^>]*>(.*?)</h3>', body, re.S); tail = re.search(r'tail_txt[^>]*>(.*?)</em>', body, re.S)
        title = html.unescape(re.sub(r'<[^>]+>', '', t.group(1))).strip() if t else ""
        who, _, date = (html.unescape(tail.group(1)).partition("I") if tail else ("", "", ""))
        who, date = who.strip(), normdate(date)
        if kind == "리포트" and "IR팀" not in who: continue   # 증권사 리포트는 제외, 회사가 낸 실적자료만
        fn = re.search(r'\[A\d{6}\][^&<]*?\.pdf', body)
        out.append({"id": iid, "kind": "IR자료" if kind == "IR자료" else "실적자료", "date": date, "title": title,
                    "page": url, "file": fn.group(0) if fn else ""})
    seen, res = set(), []
    for i in sorted(out, key=lambda x: x["date"], reverse=True):
        if i["id"] in seen: continue
        seen.add(i["id"]); res.append(i)
    return res
def pdf_links(h):
    c = re.findall(r'(?:href|src|data-src|data-url)="([^"]+?\.pdf[^"]*)"', h, re.I)
    c += re.findall(r'(https?://[^"\'\s<>]+?(?:download|fileDown|FileDown|attach)[^"\'\s<>]*)', h)
    c += re.findall(r"'(https?://[^']+?\.pdf[^']*)'", h, re.I)
    return [html.unescape(x) if x.startswith("http") else urllib.parse.urljoin("https://m.irgo.co.kr/", html.unescape(x)) for x in c]
def extract(b):
    """pypdf → (짧으면) pdftotext → (그래도 짧으면) tesseract OCR(kor+eng). (text, pages)"""
    import io, subprocess, tempfile, shutil
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(b)); n = len(r.pages)
    txt = "\n\n".join(f"[p{i+1}]\n" + (p.extract_text() or "") for i, p in enumerate(r.pages))
    good = lambda s: len(re.sub(r"\s|\[p\d+\]|•", "", s)) > 150 * max(1, n) * 0.5
    if good(txt): return txt, n
    d = tempfile.mkdtemp(); f = os.path.join(d, "a.pdf"); open(f, "wb").write(b)
    try:
        if shutil.which("pdftotext"):
            pages = []
            for i in range(1, n + 1):
                o = subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), f, "-"], capture_output=True, text=True).stdout
                pages.append(f"[p{i}]\n{o}")
            t2 = "\n\n".join(pages)
            if good(t2): return t2, n
        if shutil.which("tesseract") and shutil.which("pdftoppm") and n <= 60:
            pages = []
            for i in range(1, n + 1):
                subprocess.run(["pdftoppm", "-r", "150", "-gray", "-f", str(i), "-l", str(i), "-png", f, os.path.join(d, "pg")], check=False)
                png = sorted(x for x in os.listdir(d) if x.startswith("pg"))
                o = subprocess.run(["tesseract", os.path.join(d, png[-1]), "-", "-l", "kor+eng", "--psm", "3"], capture_output=True, text=True).stdout if png else ""
                for x in png: os.remove(os.path.join(d, x))
                pages.append(f"[p{i}] (OCR)\n{o}")
            return "\n\n".join(pages), n
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return txt, n
# ---- IR 자료 그림(넥센타이어 리포트식: 본문 설명 옆에 'IR 자료 N쪽' 그림) — 채진 12/26
FIG_TOPICS = [
    ("가이던스·목표", r"가이던스|Guidance|GUIDANCE|목표|Target|전망\s*\(|연간\s*계획|사업\s*계획"),
    ("지역별 매출", r"지역별|Region|북미|미주|유럽|Europe|중국|China|해외\s*매출"),
    ("원재료·원가", r"원재료|원자재|Raw\s*Material|원가\s*(동향|추이)|가격\s*추이|국제\s*가격|스프레드"),
    ("운임·물류", r"운임|SCFI|Freight|물류비|해상"),
    ("생산능력·공장", r"생산\s*능력|CAPA|Capa|가동률|증설|공장|Plant|FAB"),
    ("제품·수주·고객", r"신제품|신규\s*(공급|수주|고객)|수주|OE\s*공급|라인업|Pipeline|파이프라인|출시"),
    ("성장 전략", r"전략|Strategy|STRATEGY|중장기|로드맵|Roadmap|성장\s*동력"),
    ("실적 요약", r"Highlights|하이라이트|실적\s*(요약|개요)|Summary|경영\s*실적|분기\s*실적"),
]
SKIP = re.compile(r"Disclaimer|유의\s*사항|면책|본\s*자료는|Appendix\s*$|감사합니다|Thank\s*you|목차|Contents|CONTENTS")
def figures(c, it, b, txt, nmax=3):
    """최신 IR PDF에서 주제별로 가장 맞는 쪽을 골라 JPEG로 저장(쪽당 40~60KB, 회사당 최대 3쪽, 이전 그림은 지운다)."""
    import subprocess, tempfile, shutil, glob as G
    if not shutil.which("pdftoppm"): return []
    pages = {int(m.group(1)): m.group(2) for m in re.finditer(r"\[p(\d+)\][^\n]*\n(.*?)(?=\n\n\[p\d+\]|\Z)", txt, re.S)}
    chosen, used = [], set()
    for topic, rx in FIG_TOPICS:
        best = None
        for pn, t in pages.items():
            if pn == 1 or pn in used or SKIP.search(t[:300]): continue
            head = t[:220]
            sc = 3 * len(re.findall(rx, head)) + len(re.findall(rx, t))
            if re.search(r"\d", t) is None: sc -= 1
            if sc >= 4 and (not best or sc > best[0]): best = (sc, pn)
        if best:
            chosen.append((best[1], topic)); used.add(best[1])
        if len(chosen) >= nmax: break
    if not chosen: return []
    od = f"{DOC}/data/irfig/{c}"; os.makedirs(od, exist_ok=True)
    for f in G.glob(f"{od}/*.jpg"): os.remove(f)
    d = tempfile.mkdtemp(); f = os.path.join(d, "a.pdf"); open(f, "wb").write(b); out = []
    try:
        for pn, topic in sorted(chosen):
            base = os.path.join(d, f"p{pn}")
            subprocess.run(["pdftoppm", "-jpeg", "-jpegopt", "quality=58", "-scale-to-x", "820", "-scale-to-y", "-1",
                            "-f", str(pn), "-l", str(pn), "-singlefile", f, base], check=False, timeout=60)
            if not os.path.exists(base + ".jpg"): continue
            fn = f"{it['date']}_p{pn}.jpg"; shutil.move(base + ".jpg", f"{od}/{fn}")
            lines = [re.sub(r"\s+", " ", x).strip() for x in pages.get(pn, "").splitlines()]
            title = next((x for x in lines if 4 <= len(x) <= 60 and not re.fullmatch(r"[\d\s./%-]+", x)), "")
            out.append({"p": pn, "topic": topic, "title": title[:60], "img": f"data/irfig/{c}/{fn}"})
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return out
fig_budget = [a.figs]
path = f"{DOC}/data/ir_web.json"
db = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"companies": {}}
for c in codes:
    try:
        h = get("https://m.irgo.co.kr/IR-COMP/" + c)
    except Exception as e:
        print(c, "목록 실패", e); continue
    open(f"{RAW}/irgo/{c}.html", "w", encoding="utf-8").write(h)
    its = items(h); print(c, "자료", len(its))
    prev = {i["id"]: i for i in db["companies"].get(c, [])}
    # 최근 N건 + 과거 비교용으로 직전 3개 연도 각각에서 가장 늦은 자료 1건
    pick = set(range(min(a.pdf, len(its))))
    if its:
        y0 = next((int(i["date"][:4]) for i in its if i["date"][:4].isdigit()), 0)
        for y in (y0 - 1, y0 - 2, y0 - 3):
            k = next((n for n, i in enumerate(its) if i["date"].startswith(str(y))), None)
            if k is not None: pick.add(k)
    # 중장기 목표가 담긴 자료(기업가치제고계획·Investor Day·전략 설명)는 위치와 상관없이 최근 3건 포함
    KEY = re.compile(r"기업가치|밸류업|Value-?up|Investor Day|인베스터|중장기|비전|Vision|전략")
    for n in [n for n, i in enumerate(its) if KEY.search(i["title"])][:3]: pick.add(n)
    for n, it in enumerate(its):
        if it["id"] in prev and prev[it["id"]].get("pdf"):
            it.update({k: prev[it["id"]][k] for k in ("pdf", "text", "kb", "pages", "figs") if k in prev[it["id"]]})
            tp = it.get("text")
            short = tp and os.path.exists(tp) and len(re.sub(r"\s|\[p\d+\]|•", "", open(tp, encoding="utf-8").read())) < 75 * max(1, it.get("pages") or 1)
            if a.retext and short:
                try:
                    txt, it["pages"] = extract(get(it["pdf"], binary=True)); open(tp, "w", encoding="utf-8").write(txt); print("  재추출", c, it["date"], len(txt))
                except Exception as e:
                    print("  재추출 실패", e)
            continue
        if n not in pick: continue
        try:
            d = get(it["page"]); time.sleep(0.7)
        except Exception as e:
            print("  상세 실패", it["page"], e); continue
        if a.probe:
            open(f"{RAW}/irgo/{c}_{it['id']}.html", "w", encoding="utf-8").write(d); continue
        for u in pdf_links(d):
            try:
                b = get(u, binary=True)
            except Exception as e:
                print("  PDF 실패", u, e); continue
            if not b.startswith(b"%PDF"): continue
            # 원문 PDF는 저장소에 올리지 않고(용량) IRGO 원본 링크로 연결, 텍스트만 저장
            it["pdf"] = u; it["kb"] = len(b) // 1024
            try:
                txt, it["pages"] = extract(b)
                tp = f"{RAW}/ir_text/{c}_{it['date']}_{it['id']}.txt"; open(tp, "w", encoding="utf-8").write(txt); it["text"] = tp
                if not any(j.get("figs") for j in its[:n]) and not any(j.get("pdf") for j in its[:n]):
                    try:
                        it["figs"] = figures(c, it, b, txt); print("  그림", len(it["figs"]))
                    except Exception as e:
                        print("  그림 실패", e)
            except Exception as e:
                print("  텍스트 실패", e)
            print("  PDF", it["date"], it["title"][:30], it["kb"], "KB"); break
        else:
            print("  PDF 링크 없음", it["page"])
    top = next((i for i in its if i.get("pdf")), None)
    if top and "figs" not in top and fig_budget[0] > 0 and top.get("text") and os.path.exists(top["text"]):
        fig_budget[0] -= 1
        try:
            b = get(top["pdf"], binary=True)
            if b.startswith(b"%PDF"):
                top["figs"] = figures(c, top, b, open(top["text"], encoding="utf-8").read()); print("  그림(보충)", len(top["figs"]))
        except Exception as e:
            print("  그림 보충 실패", e)
    db["companies"][c] = [i for n, i in enumerate(its) if n < 30 or i.get("pdf")]
    time.sleep(1)
if not a.probe:
    db.update({"source": "IRGO (m.irgo.co.kr) · 상장사 IR 자료", "fetched": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())})
    os.makedirs(f"{DOC}/data", exist_ok=True); json.dump(db, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
