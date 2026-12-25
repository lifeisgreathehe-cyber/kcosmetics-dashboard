"""증권사 애널리스트 리포트 목록(네이버페이 증권 리서치) → docs/report/data/research/<코드>.json

채진 요청(2026-12-07, 12/25 재실행): "해당 기업의 애널리스트 리포트를 가져와서 읽을 수 있게".
네이버 금융 리서치(finance.naver.com/research)는 2026-12 stock.naver.com으로 옮겨져 옛 목록 주소가
리다이렉트만 돌려준다. 새 사이트가 쓰는 공개 JSON(키 불필요)을 읽는다.

저작권: 저장소와 사이트가 공개라 리포트 본문·PDF는 복사하지 않는다. 날짜·증권사·제목·투자의견·목표주가와
요지 한 줄(증권사가 붙인 굵은 제목 문장)만 저장하고, 원문은 네이버 리서치 페이지와 증권사 PDF 링크로 연다.

저장 형식: {"code","updated","total","items":[{"nid","d","t","b","op","tp","ptp","px","lead","pdf"}]}
  d 작성일, t 제목, b 증권사, op 투자의견, tp 목표주가, ptp 직전 목표주가, px 작성일 주가,
  lead 요지 한 줄, pdf 원문 PDF 주소(상세 조회 전이면 키 없음, 없으면 "").
실행(GitHub Actions, update-consensus.yml이 fetch_consensus.py 끝에서 부름):
  python scripts/report/fetch_research.py [--codes 005930,000660] [--budget 분]
매 실행: ① 최신 목록을 이미 본 리포트 번호까지 거슬러 새 리포트 추가 ② 아직 안 받은 회사는 3년치(최대 150건)
받기(시총순, 시간 예산 안에서) ③ 최근 1년 리포트의 PDF 주소·직전 목표주가를 상세 조회로 채움.
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIST = ROOT / "docs" / "report" / "data" / "list.json"
OUT = ROOT / "docs" / "report" / "data" / "research"
STATE = OUT / "_state.json"
API = "https://stock.naver.com/api/stockSecurity/researches/v2"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
      "Referer": "https://stock.naver.com/research/company", "Accept": "application/json"}
KEEP = 150          # 회사당 보관 건수
YEARS = 3           # 보관 기간
DETAIL_DAYS = 365   # PDF 주소를 채울 기간
KST = dt.timezone(dt.timedelta(hours=9))


def get(path, params=None):
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(1 + i * 2)
    print("  요청 실패:", path, type(err).__name__, flush=True)
    return None


def num(s):
    try:
        return int(float(str(s).replace(",", "")))
    except Exception:  # noqa: BLE001
        return None


def lead_of(content):
    """증권사가 요약 맨 앞에 굵게 붙인 한 문장만(본문은 저장하지 않음)."""
    if not content:
        return ""
    m = re.search(r"<strong>(.*?)</strong>", content, re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1) if m else "")).strip()
    t = re.sub(r"\s+", " ", t)
    return t[:90] + ("…" if len(t) > 90 else "")


def slim(a):
    return {"nid": str(a.get("nid") or a.get("researchId") or ""), "d": a.get("writeDate") or "",
            "t": html.unescape(a.get("title") or "").strip(), "b": a.get("brokerName") or "",
            "op": a.get("opinionText") or "", "tp": num(a.get("goalPrice")), "lead": lead_of(a.get("content"))}


def jload(p, d):
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return d


def save(code, name, items, total=None):
    cut = (dt.date.today() - dt.timedelta(days=365 * YEARS)).isoformat()
    items = sorted({x["nid"]: x for x in items if x["nid"]}.values(), key=lambda x: (x["d"], int(x["nid"])), reverse=True)
    items = [x for x in items if x["d"] >= cut][:KEEP]
    p = OUT / f"{code}.json"
    old = jload(p, {})
    doc = {"code": code, "name": name, "updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
           "total": total if total is not None else old.get("total"), "items": items}
    if old.get("items") == items and old.get("total") == doc["total"]:
        return False
    p.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return True


def main():
    budget = float(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 25.0
    t_end = time.time() + budget * 60
    L = jload(LIST, {}).get("companies") or []
    names = {c["code"]: c.get("name", "") for c in L}
    order = list(dict.fromkeys(c["code"] for c in sorted(L, key=lambda x: -(x.get("mcap") or 0))))
    if "--codes" in sys.argv:
        order = sys.argv[sys.argv.index("--codes") + 1].split(",")
    OUT.mkdir(parents=True, exist_ok=True)
    st = jload(STATE, {"max_nid": 0, "filled": {}})
    cur = {}  # code -> items (읽은 것만)

    def items_of(code):
        if code not in cur:
            cur[code] = jload(OUT / f"{code}.json", {}).get("items") or []
        return cur[code]

    changed = set()
    # ① 최신 목록: 이미 본 리포트 번호까지
    max_nid = int(st.get("max_nid") or 0)
    new_max, n_new = max_nid, 0
    if max_nid:
        for page in range(60):
            d = get("company", {"size": 50, "index": page})
            its = (d or {}).get("items") or []
            if not its:
                break
            stop = False
            for a in its:
                nid = int(a.get("nid") or 0)
                new_max = max(new_max, nid)
                if nid <= max_nid:
                    stop = True
                    continue
                code = a.get("itemCode")
                if code in names:
                    lst = items_of(code)
                    if not any(x["nid"] == str(nid) for x in lst):
                        lst.append(slim(a))
                        changed.add(code)
                        n_new += 1
            if stop or not d.get("hasNext"):
                break
            time.sleep(0.2)
    print(f"[research] 새 리포트 {n_new}건 (번호 {max_nid}→{new_max})", flush=True)

    # ② 아직 안 받은 회사 3년치
    cut = (dt.date.today() - dt.timedelta(days=365 * YEARS)).isoformat()
    n_fill = 0
    totals = {}
    for code in order:
        if time.time() > t_end - budget * 60 * 0.3:   # 시간의 70%까지만 채우기에 씀
            break
        if code in st["filled"] and "--codes" not in sys.argv:
            continue
        got, total = [], None
        for page in range(KEEP // 50):
            d = get("company", {"itemCodes": code, "size": 50, "index": page})
            if d is None:
                got = None
                break
            its = d.get("items") or []
            total = num(d.get("totalCount"))
            got += [slim(a) for a in its]
            if not d.get("hasNext") or not its or (its[-1].get("writeDate") or "") < cut:
                break
            time.sleep(0.15)
        if got is None:
            continue
        old = {x["nid"]: x for x in items_of(code)}
        for x in got:   # 상세 조회로 채운 칸은 유지
            if x["nid"] in old:
                x.update({k: v for k, v in old[x["nid"]].items() if k in ("pdf", "ptp", "px")})
        cur[code] = list({**old, **{x["nid"]: x for x in got}}.values())
        totals[code] = total
        st["filled"][code] = dt.date.today().isoformat()
        changed.add(code)
        n_fill += 1
        if n_fill % 100 == 0:
            print(f"  3년치 {n_fill}개사…", flush=True)
        time.sleep(0.1)
    if not max_nid:
        d = get("company", {"size": 1, "index": 0})
        its = (d or {}).get("items") or []
        new_max = max([new_max] + [int(a.get("nid") or 0) for a in its])
    print(f"[research] 3년치 새로 받은 회사 {n_fill}개 (누적 {len(st['filled'])}/{len(order)})", flush=True)

    # ③ 최근 1년 리포트의 PDF 주소·직전 목표주가
    dcut = (dt.date.today() - dt.timedelta(days=DETAIL_DAYS)).isoformat()
    n_det = 0
    for code, lim in [(c, 5) for c in order] + [(c, KEEP) for c in order]:   # 회사마다 최신 5건 먼저, 그다음 나머지
        if time.time() > t_end:
            break
        p = OUT / f"{code}.json"
        if code not in cur and not p.exists():
            continue
        lst = sorted(items_of(code), key=lambda x: x["d"], reverse=True)[:lim]
        for x in lst:
            if time.time() > t_end:
                break
            if x["d"] < dcut or "pdf" in x:
                continue
            a = get(f"company/{x['nid']}")
            if not a:
                continue
            u = a.get("attachUrl") or ""
            x["pdf"] = u if u.startswith("https://") else ""
            if num(a.get("prevGoalPrice")):
                x["ptp"] = num(a.get("prevGoalPrice"))
            if num(a.get("priceAtWriteDate")):
                x["px"] = num(a.get("priceAtWriteDate"))
            if not x.get("lead"):
                x["lead"] = lead_of(a.get("content"))
            changed.add(code)
            n_det += 1
            time.sleep(0.1)
    print(f"[research] PDF 주소 채움 {n_det}건", flush=True)

    n_saved = sum(1 for code in changed if save(code, names.get(code, ""), cur.get(code) or [], totals.get(code)))
    st["max_nid"] = new_max
    st["updated"] = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    STATE.write_text(json.dumps(st, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"[research] 파일 저장 {n_saved}개사", flush=True)


if __name__ == "__main__":
    main()
