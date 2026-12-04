"""희석 가능 주식: CB(전환사채)·BW(신주인수권부사채)·전환형 조건부자본증권·전환우선주(RCPS 등)·주식매수선택권.

모든 대시보드 회사(docs/*/data/valuation.json)에 공통. 최근 정기보고서(분기·반기·사업보고서) 본문(OpenDART document.xml)의
'미상환 전환사채 발행현황', '미상환 신주인수권부사채 등 발행현황', '미상환 전환형 조건부자본증권 발행현황',
전환주식 현황, '주식매수선택권 부여·행사 현황' 표에서 아직 전환·행사되지 않은 주식 수와 전환(행사)가격을 읽는다.
화면(docs/shared/holdings.js)은 이 주식 수 × 현재가를 시가총액에 더한 '희석 반영 시가총액'을 빨간 글씨로 보여 준다.

회사별로 7일마다 최신 정기보고서 접수번호를 확인하고, 새 보고서일 때만 본문을 받는다(raw/dilution/cache.json).
보안: 키가 들어간 URL은 출력하지 않는다(holdings.Dart.call은 예외 종류만 출력).
사용: python scripts/dilution.py [--max-age 7] [--budget 900] [--codes 000000,...] [--debug]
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
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import holdings as H  # noqa: E402

ROOT = H.ROOT
RAW = ROOT / "raw" / "dilution"
KST = H.KST
CACHE_V = 4   # 4: 대상 주식이 다른 회사 주식인 표(모회사·종속회사 CB, EB) 제외


def latest_report(dart, corp, today):
    j = dart.call("list.json", {"corp_code": corp, "bgn_de": (today - dt.timedelta(days=420)).strftime("%Y%m%d"),
                                "end_de": today.strftime("%Y%m%d"), "pblntf_ty": "A", "page_count": 100})
    if not j:
        return None
    if j.get("status") in ("010", "011", "012", "020", "901"):
        dart.stop = f"DART 응답 {j.get('status')}"
        return None
    items = [i for i in (j.get("list") or []) if re.search(r"(분기|반기|사업)보고서", i.get("report_nm", ""))]
    items.sort(key=lambda i: (i["rcept_dt"], i["rcept_no"]), reverse=True)
    return items[0] if items else {}


def doc_xml(dart, rcept_no):
    b = dart.call("document.xml", {"rcept_no": rcept_no}, raw=True)
    if not b or b[:2] != b"PK":
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(b))
        name = max(z.namelist(), key=lambda nm: z.getinfo(nm).file_size)
        raw = z.read(name)
    except Exception as e:  # noqa: BLE001
        print(f"  문서 해제 실패: {type(e).__name__}", flush=True)
        return None
    x = raw.decode("utf-8", errors="ignore")
    if "보고서" not in x:
        x = raw.decode("euc-kr", errors="ignore")
    return x


# ---------- 표 읽기 ----------
def clean(s):
    s = re.sub(r"(?i)<br\s*/?>|&cr;", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s.replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", s).strip()


def grid(tbl):
    """<TR>/<TH|TD|TE|TU> → 칸 병합(COLSPAN·ROWSPAN)을 펼친 2차원 표, 각 행이 머리글(TH)인지."""
    rows, heads, carry = [], [], {}
    for tr in re.findall(r"(?is)<TR[^>]*>(.*?)</TR>", tbl):
        cells = re.findall(r"(?is)<(TH|TD|TE|TU)([^>]*)>(.*?)</\1>", tr)
        out, col, is_head = [], 0, bool(cells) and all(t.upper() == "TH" for t, _, _ in cells)
        ci = 0
        while ci < len(cells) or col in carry:
            if col in carry:
                txt, left = carry[col]
                out.append(txt)
                if left <= 1:
                    del carry[col]
                else:
                    carry[col] = (txt, left - 1)
                col += 1
                continue
            t, attr, body = cells[ci]
            ci += 1
            cs = int((re.search(r'(?i)COLSPAN="?(\d+)', attr) or [0, 1])[1])
            rs = int((re.search(r'(?i)ROWSPAN="?(\d+)', attr) or [0, 1])[1])
            txt = clean(body)
            for k in range(cs):
                out.append(txt)
                if rs > 1:
                    carry[col] = (txt, rs - 1)
                col += 1
        rows.append(out)
        heads.append(is_head)
    return rows, heads


def num(s):
    s = str(s or "").replace(",", "").replace(" ", "")
    m = re.fullmatch(r"\(?-?\d+(\.\d+)?\)?(주|원)?", s)
    if not m:
        return None
    v = float(re.sub(r"[()주원]", "", s))
    return v


KINDS = [
    ("CB", r"전환사채"),
    ("BW", r"신주인수권"),
    ("CoCo", r"조건부자본증권"),
    ("EB", r"교환사채"),
    ("RCPS", r"(상환)?전환\s*우선주|전환주식|전환상환우선주"),
]


def tables(x):
    """(앞 문맥, 표 HTML) 목록."""
    out = []
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", x):
        ctx = clean(x[max(0, m.start() - 1500): m.start()])[-300:]
        out.append((ctx, m.group(0)))
    return out


def find_col(labels, pats, avoid=None):
    for p in pats:
        for i, l in enumerate(labels):
            if re.search(p, l) and not (avoid and re.search(avoid, l)):
                return i
    return None


def notes_spans(x):
    """재무제표 주석 구간들('3. 연결재무제표 주석', '5. 재무제표 주석'). 주석에는 종속회사 CB·파생상품 표가 섞여 있다."""
    ts = [(m.start(), DL_clean_title(m.group(1))) for m in re.finditer(r"(?is)<TITLE[^>]*>(.*?)</TITLE>", x)]
    out = []
    for i, (pos, t) in enumerate(ts):
        if re.search(r"재무제표\s*주석", t):
            end = ts[i + 1][0] if i + 1 < len(ts) else len(x)
            out.append((pos, end))
    return out


def DL_clean_title(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


def strip_notes(x):
    for a, b in reversed(notes_spans(x)):
        x = x[:a] + x[b:]
    return x


def only_notes(x):
    sp = notes_spans(x)
    return "".join(x[a:b] for a, b in sp) if sp else x


def parse_doc(x, debug=False, own=""):
    items, seen = [], set()
    x = strip_notes(x)
    for ctx, tb in tables(x):
        if re.search(r"종속회사|종속기업|자회사|파생상품", ctx[-250:]):
            continue
        rows, heads = grid(tb)
        if len(rows) < 2:
            continue
        nh = 0
        while nh < len(rows) and heads[nh]:
            nh += 1
        if nh == 0:
            nh = min(2, len(rows) - 1)
        width = max(len(r) for r in rows)
        labels = [" ".join(dict.fromkeys(rows[i][c] for i in range(nh) if c < len(rows[i]))).replace(" ", "")
                  for c in range(width)]
        lab = " ".join(labels)
        # 주식매수선택권
        if re.search("미행사", lab) and not re.search("사채|신주인수권|증권", lab) and re.search("주식매수선택권|스톡옵션|부여", ctx + lab):
            qc = find_col(labels, [r"미행사수량", r"미행사"], avoid=r"권면|사채")
            pc = find_col(labels, [r"행사가격", r"행사가"])
            kind, name_pat, tc = "스톡옵션", None, None
        else:
            qc = find_col(labels, [r"(전환|행사|교환)가능주식수", r"(전환|행사|교환)대상주식수", r"미상환.*주식수", r"가능주식수"])
            if qc is None:
                continue
            pc = find_col(labels, [r"전환가액", r"행사가액", r"교환가액", r"(전환|행사|교환)가격"])
            tc = find_col(labels, [r"대상주식"])
            if not re.search(r"미상환|미행사|미전환", lab + ctx[-300:]):
                continue
            kind = ("CB" if "전환청구" in lab else "BW" if "신주인수권" in lab else "EB" if "교환청구" in lab else None) \
                or next((k for k, p in KINDS if re.search(p, lab)), None) \
                or next((k for k, p in KINDS if re.search(p, ctx[-120:])), None) or "전환증권"
        if qc is None:
            continue
        if debug:
            print(f"    [표] {kind} 머리글={labels} 문맥=…{ctx[-60:]}", flush=True)
        for r in rows[nh:]:
            if qc >= len(r):
                continue
            first = (r[0] if r else "").replace(" ", "")
            if re.fullmatch(r"(합계|계|총계|소계|-|)", first) or re.search(r"^합\s*계|^총\s*계", r[0] or ""):
                continue
            q = num(r[qc])
            if not q or q <= 0:
                continue
            p = num(r[pc]) if pc is not None and pc < len(r) else None
            key = (kind, tuple(r))
            if key in seen:
                continue
            seen.add(key)
            nm = " ".join(dict.fromkeys(c for c in r[:3] if c and not num(c)))[:60]
            tgt = r[tc] if tc is not None and tc < len(r) else ""
            # 대상 주식이 다른 회사 주식이면(모회사·종속회사 CB, 교환사채) 이 회사의 희석이 아님
            if re.search(r"\(주\)|㈜|주식회사", tgt) and not (own and own in tgt.replace(" ", "")):
                if debug:
                    print(f"    [제외] 대상 주식 '{tgt[:30]}'", flush=True)
                continue
            items.append({"kind": kind, "name": nm, "shares": q, "price": p, **({"target": tgt[:30]} if tgt else {})})
    # 같은 표가 보고서에 두 번 나오는 경우(요약·본문) 이름·주식 수가 같으면 한 번만
    uniq, keys = [], set()
    for it in items:
        k = (it["kind"], it["shares"], it["price"])
        if k in keys:
            continue
        keys.add(k)
        uniq.append(it)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=float, default=7)
    ap.add_argument("--budget", type=int, default=900)
    ap.add_argument("--codes", default="")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--debug-first", type=int, default=40, help="처음 N개 회사는 읽은 표 머리글을 로그에 남김(점검용)")
    a = ap.parse_args()
    now = dt.datetime.now(KST)
    today = now.date()
    boards = H.dashboards()
    codes = sorted({c for _, cos in boards for c in cos})
    cache = H.jload(RAW / "cache.json", {}) or {}
    names = {c: re.sub(r"\s|\(주\)|㈜", "", v.get("name", "")) for _, cos in boards for c, v in cos.items()}
    key = os.environ.get("DART_API_KEY", "")
    force = {c.strip() for c in a.codes.split(",") if c.strip()}
    if key:
        dart = H.Dart(key)

        def age(c):
            e = cache.get(c) or {}
            if not e.get("checked") or e.get("v") != CACHE_V:
                return 9e9
            return (now - dt.datetime.fromisoformat(e["checked"])).total_seconds() / 86400
        due = [c for c in codes if c in force or age(c) >= a.max_age]
        due.sort(key=lambda c: (c not in force, -age(c)))
        due = due[: max(a.budget, len(force))]
        cm = H.corp_codes(dart, due)
        print(f"[dilution] 회사 {len(codes)}곳 중 확인 대상 {len(due)}곳", flush=True)
        t0 = time.time()
        for i, c in enumerate(due):
            if c not in cm:
                continue
            if time.time() - t0 > 50 * 60:
                print("[dilution] 시간 예산 초과, 다음 실행에서 이어서", flush=True)
                break
            rep = latest_report(dart, cm[c], today)
            if dart.stop:
                print(f"[dilution] 중단: {dart.stop}", flush=True)
                break
            if rep is None:
                continue
            e = cache.get(c) or {}
            if rep and (rep["rcept_no"] != e.get("rcept_no") or e.get("v") != CACHE_V or c in force):
                x = doc_xml(dart, rep["rcept_no"])
                if x is None:
                    continue
                dbg = a.debug or c in force or i < a.debug_first
                if dbg:
                    print(f"  {c} {rep['report_nm'].strip()}", flush=True)
                e = {"rcept_no": rep["rcept_no"], "report": rep["report_nm"].strip(), "rcept_dt": rep["rcept_dt"],
                     "items": parse_doc(x, debug=dbg, own=names.get(c, ""))}
                time.sleep(0.3)
            elif not rep:
                e = {"rcept_no": None, "report": "", "items": []}
            e["checked"] = now.isoformat(timespec="seconds")
            e["v"] = CACHE_V
            cache[c] = e
            if (i + 1) % 50 == 0:
                print(f"  {i + 1}/{len(due)} (호출 {dart.calls})", flush=True)
                H.jsave(RAW / "cache.json", cache)
        H.jsave(RAW / "cache.json", cache)
        print(f"[dilution] DART 호출 {dart.calls}회", flush=True)
    else:
        print("[dilution] DART_API_KEY 없음 → 캐시로만 출력", flush=True)

    stamp = now.strftime("%Y-%m-%d %H:%M")
    for d, cos in boards:
        out = {"updated": stamp, "companies": {}}
        for c in cos:
            e = cache.get(c)
            if not e or not e.get("checked"):
                continue
            its = e.get("items") or []
            by = {}
            for it in its:
                by[it["kind"]] = by.get(it["kind"], 0) + it["shares"]
            out["companies"][c] = {"report": e.get("report", ""), "rcept_no": e.get("rcept_no"),
                                   "checked": e["checked"][:10], "items": its,
                                   "total": sum(by.values()), "by_kind": by}
        H.jsave(d / "dilution.json", out)
        n = sum(1 for r in out["companies"].values() if r["total"])
        print(f"  {d.relative_to(ROOT)}/dilution.json: {len(out['companies'])}곳 (희석 주식 있음 {n})", flush=True)


if __name__ == "__main__":
    main()
