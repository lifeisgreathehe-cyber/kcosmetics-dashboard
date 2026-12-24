"""보유 지분 가치: 상장 자회사·투자회사 시가 + 시총 대비 의미 있는 비상장 지분 추정가치.

모든 대시보드(docs/data, docs/<업종>/data의 valuation.json에 있는 회사)에 공통으로 쓴다.

자료
  - OpenDART 정기보고서 '타법인 출자현황'(otrCprInvstmntSttus): 피출자회사 이름·기말 주식 수·지분율·장부가,
    피출자회사의 최근 사업연도 총자산·당기순이익. 회사별로 7일마다 다시 받는다(raw/holdings/dart.json 캐시).
  - 네이버 금융 전 종목 목록(코스피·코스닥 현재가·시가총액): 상장 여부 판정과 시가 계산.

계산
  - 상장 지분 시가 = 기말 보유 주식 수 × 현재가. 주식 수가 지분율 × 시가총액과 3배 넘게 어긋나면(공시 단위 오류 등)
    지분율 × 시가총액을 쓴다.
  - 비상장 지분 추정가치: 피출자회사가 흑자면 지분율 × 최근 순이익 × 비상장 PER 8배(상장사 평균 PER 약 11~12배에서
    비유동성 할인 약 30%), 적자거나 이익 자료가 없으면 장부가. 추정가치나 장부가가 분석 회사 시가총액의 5% 이상인
    지분만 '의미 있는 비상장 지분'으로 보여 준다.
  - 공시 금액 단위(원·천원·백만원)는 회사마다 달라서 상장 지분의 장부가 ÷ 시가가 1에 가장 가까운 단위를 고르고,
    상장 지분이 없으면 업종 전체에서 가장 많이 나온 단위를 쓴다.
  - 적정가에는 더하지 않는다(연결 자회사는 이익·현금이 이미 연결 실적에 들어 있고, 관계회사는 지분법 이익이 들어 있어
    더하면 두 번 세게 된다). 화면에 '순현금 밖의 보유 지분'으로 참고 표시만 한다.

보안: 키가 들어간 URL은 절대 출력하지 않는다(예외는 종류만 출력).
사용: python scripts/holdings.py [--max-age 7] [--budget 600] [--codes 090430,002790]
"""
import argparse
import datetime as dt
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw" / "holdings"
API = "https://opendart.fss.or.kr/api/"
KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Referer": "https://m.stock.naver.com/"}
REPORT_NAME = {"11011": "사업보고서", "11012": "반기보고서", "11013": "1분기보고서", "11014": "3분기보고서"}
UNLISTED_PER = 8.0
MEANINGFUL = 0.05          # 분석 회사 시가총액 대비
LISTED_SHOW = 12           # 상장 지분은 큰 순서로 이만큼 따로 보여 주고 나머지는 합계로


def jload(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return d


def jsave(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").replace("+", "").replace("%", "").strip()
    if s in ("", "-", "−"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


# ---------- OpenDART ----------
class Dart:
    def __init__(self, key):
        self.key = key
        self.calls = 0
        self.stop = None

    def call(self, name, params, raw=False):
        url = API + name + "?" + urllib.parse.urlencode({"crtfc_key": self.key, **params})
        for i in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                    b = r.read()
                self.calls += 1
                return b if raw else json.loads(b.decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                print(f"  {name} 재시도 {i + 1}: {type(e).__name__}", flush=True)   # URL(키 포함)은 출력하지 않음
                time.sleep(2 + 3 * i)
        return None


def corp_codes(dart, need):
    """종목코드 → DART 고유번호. 필요한 것만 캐시."""
    p = RAW / "corp_codes.json"
    cm = jload(p, {}) or {}
    if all(c in cm for c in need) or not dart:
        return cm
    b = dart.call("corpCode.xml", {}, raw=True)
    if not b:
        print("[dart] corpCode 실패", flush=True)
        return cm
    try:
        x = zipfile.ZipFile(io.BytesIO(b)).read("CORPCODE.xml").decode("utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"[dart] corpCode 해석 실패: {type(e).__name__}", flush=True)
        return cm
    full = {}
    for blk in re.findall(r"<list>(.*?)</list>", x, re.S):
        sc = re.search(r"<stock_code>\s*(\d{6})\s*</stock_code>", blk)
        cc = re.search(r"<corp_code>(\d+)</corp_code>", blk)
        if sc and cc:
            full[sc.group(1)] = cc.group(1)
    cm.update({c: full[c] for c in need if c in full})
    jsave(p, dict(sorted(cm.items())))
    return cm


def candidates(today):
    """최근 보고서부터(제출 기한이 지난 것만). 타법인 출자현황은 사업·반기보고서에 주로 있고 분기보고서엔 없는 경우가 많다."""
    out = []
    for yy in (today.year, today.year - 1):
        for rc, (m, d) in (("11011", (3, 10)), ("11014", (11, 10)), ("11012", (8, 10)), ("11013", (5, 10))):
            if dt.date(yy + 1 if rc == "11011" else yy, m, d) <= today:
                out.append((yy, rc))
    return out


def fetch_one(dart, corp, today):
    for yy, rc in candidates(today):
        j = dart.call("otrCprInvstmntSttus.json", {"corp_code": corp, "bsns_year": str(yy), "reprt_code": rc})
        if j is None:
            return None
        st = j.get("status")
        if st == "000" and parse_rows(j.get("list") or []):   # 분기보고서는 '-' 한 줄만 있는 경우가 많아 다음 보고서로
            return {"bsns_year": yy, "reprt_code": rc, "rows": j["list"]}
        if st in ("010", "011", "012", "020", "901"):
            dart.stop = f"DART 응답 {st}: {j.get('message', '')}"
            return None
    return {"bsns_year": None, "reprt_code": None, "rows": []}


# ---------- 네이버 시세 ----------
def naver_get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001
            time.sleep(1 + i)
    return None


def market_list():
    out = {}
    for m in ("KOSPI", "KOSDAQ"):
        page = 1
        while page < 60:
            j = naver_get(f"https://m.stock.naver.com/api/stocks/marketValue/{m}?page={page}&pageSize=100")
            if not j or not j.get("stocks"):
                break
            for x in j["stocks"]:
                if x.get("stockEndType") not in (None, "stock"):
                    continue
                price = num(x.get("closePriceRaw") or x.get("closePrice"))
                mv = num(x.get("marketValueRaw"))
                if price:
                    out[x["itemCode"]] = {"name": x.get("stockName", ""), "price": price, "mcap": mv, "market": m}
            if len(j["stocks"]) < 100:
                break
            page += 1
    return out


def norm(s):
    s = str(s or "")
    s = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사|\(株\)", "", s)
    s = re.sub(r"(?i)\b(co\.?,?\s*ltd\.?|inc\.?|corp(oration)?\.?|limited)\b", "", s)
    s = re.sub(r"[\s·.,\-_'\"()&]", "", s).lower()
    return s


LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split()))


def hangul_letters(name):
    """영문 대문자 약자를 한글 읽기로: 'HK이노엔' → '에이치케이이노엔', 'SK하이닉스' → '에스케이하이닉스'."""
    return re.sub(r"[A-Z]+", lambda m: "".join(LETTERS[ch] for ch in m.group(0)), str(name))


# ---------- 계산 ----------
UNITS = (1, 1e3, 1e6)
QS = (1, 1e-3, 1e-6)
CACHE_V = 2   # 2: 분기보고서가 비어 있으면 반기·사업보고서까지 내려가 조회


def match_code(name, name2code, mkt):
    """피출자회사 이름 → (상장 종목코드, 우선주 여부). '(보통주)'·'(우선주)' 꼬리표 처리."""
    nm = str(name)
    pref = bool(re.search(r"우선주|\(우\)", nm))
    base = re.sub(r"[(（]?\s*(보통주|우선주|의결권\s*있는\s*주식|의결권\s*없는\s*주식)\s*[)）]?", "", nm)
    c = name2code.get(norm(base))
    if not c or c not in mkt:
        return None, False
    if pref:
        cands = [k for k, q in mkt.items() if k[:5] == c[:5] and k != c and norm(q["name"]).startswith(norm(mkt[c]["name"]))]
        if cands:
            return sorted(cands)[0], True
        return None, False
    return c, False


def best_unit(pairs):
    """pairs: [(장부가 원자료, 시가 원)] → 장부가×u ÷ 시가가 1에 가장 가까운 u(로그 거리 중앙값)."""
    import math
    if not pairs:
        return None
    best, bd = None, 9e9
    for u in UNITS:
        ds = [abs(math.log(b * u / m)) for b, m in pairs if b and b > 0 and m and m > 0]
        if not ds:
            continue
        d = statistics.median(ds)
        if d < bd:
            best, bd = u, d
    return best if bd < math.log(30) else None


def kind_of(stake, purpose):
    p = str(purpose or "")
    if stake is not None and stake > 50:
        return "자회사(연결)"
    if stake is not None and stake >= 20:
        return "관계회사"
    if "경영" in p and stake is not None and stake >= 15:
        return "관계회사"
    return "투자 지분"


def parse_rows(rows):
    out = []
    for r in rows:
        name = str(r.get("inv_prm") or "").strip()
        if not name or re.fullmatch(r"(합\s*계|계|소\s*계|총\s*계|-)", name):
            continue
        out.append({
            "name": name,
            "qty": num(r.get("trmend_blce_qy")),
            "stake": num(r.get("trmend_blce_qota_rt")),
            "book": num(r.get("trmend_blce_acntbk_amount")),
            "purpose": str(r.get("invstmnt_purps") or "").strip(),
            "ta": num(r.get("recent_bsns_year_fnnr_sttus_tot_assets")),
            "ni": num(r.get("recent_bsns_year_fnnr_sttus_thstrm_ntpf")),
        })
    return out


def evaluate(code, entry, mkt, name2code, mcap_won, unit_default, equity_won=None, full=False):
    rows = parse_rows(entry.get("rows") or [])
    if not rows:
        return None
    import math
    lg = lambda x, y: abs(math.log(x / y)) if x and y and x > 0 and y > 0 else 9e9   # noqa: E731
    # 1) 상장 여부 판정
    hits = []
    for r in rows:
        lc, pref = match_code(r["name"], name2code, mkt)
        if lc and lc != code:
            hits.append((r, lc, pref))
    # 2) 주식 수 단위: DART가 금액 단위(천·백만)를 주식 수 칸에도 곱해 내려주는 경우가 있어, 지분율 × 시총과 맞춰 고른다
    votes = {}
    for r, lc, _ in hits:
        q = mkt[lc]
        if r["stake"] and r["qty"] and q.get("mcap"):
            T = r["stake"] / 100 * q["mcap"]
            sb = min(QS, key=lambda s: lg(r["qty"] * s * q["price"], T))
            if lg(r["qty"] * sb * q["price"], T) < math.log(2):
                votes[sb] = votes.get(sb, 0) + 1
    s_co = max(votes, key=votes.get) if votes else None
    if s_co is None and hits:   # 지분율이 없으면 장부가와 맞춰 (주식 수 단위, 금액 단위) 쌍을 고르되 금액은 원 우선
        best = None
        for u in UNITS:
            for sc in QS:
                ds = [lg((r["qty"] or 0) * sc * mkt[lc]["price"], (r["book"] or 0) * u) for r, lc, _ in hits]
                ds = [d for d in ds if d < 9e9]
                if ds:
                    d = statistics.median(ds)
                    if best is None or d < best[0] - 0.7:
                        best = (d, sc)
        s_co = best[1] if best and best[0] < math.log(30) else 1
    listed, pairs = [], []
    for r, lc, pref in hits:
        q = mkt[lc]
        T = r["stake"] / 100 * q["mcap"] if r["stake"] and q.get("mcap") else None
        qty = r["qty"] * s_co if r["qty"] else None
        v, how = (qty * q["price"], "주식 수 × 현재가") if qty else (None, "")
        if T and (not v or lg(v, T) > math.log(2)):
            v, how, qty = T, "지분율 × 시가총액", (T / q["price"] if q["price"] else qty)
        if v and v > 0:
            st = r["stake"] if r["stake"] else (round(v / q["mcap"] * 100, 2) if q.get("mcap") else None)
            listed.append({**r, "qty": qty, "stake": st, "code": lc, "price": q["price"], "value_won": v, "how": how,
                           "pref": pref})
            pairs.append((r["book"], v))
    u = best_unit(pairs) or unit_default   # 상장 지분이 없으면 다수 단위(원). 틀려도 과소 표시 쪽이라 안전
    unl, allu = [], []
    for r in rows:
        if any(x["name"] == r["name"] for x in listed):
            continue
        book = r["book"] * u if r["book"] is not None else None
        ni = r["ni"] * u if r["ni"] is not None else None
        st = r["stake"]
        if ni is not None and ni > 0 and st:
            est, how = st / 100 * ni * UNLISTED_PER, f"지분율 × 최근 순이익 × PER {UNLISTED_PER:.0f}배(비상장 할인)"
            ta = r["ta"] * u if r["ta"] else None
            if ta and est > st / 100 * ta:   # 일회성 이익으로 부풀지 않게 지분율 × 총자산을 넘지 않게
                est, how = st / 100 * ta, "지분율 × 총자산(이익 기준 값이 총자산보다 커서 낮춤)"
        elif book:
            est, how = book, ("적자라 장부가" if ni is not None and ni < 0 else "이익 자료가 없어 장부가")
        else:
            continue
        if equity_won and book and book > 2 * equity_won:   # 회사 자본의 2배 넘는 장부가는 공시 단위 오류로 보고 뺀다
            continue
        big = max(est or 0, book or 0)
        allu.append(est or 0)
        if mcap_won and mcap_won > 1e9 and (big >= MEANINGFUL * mcap_won or (full and big >= 0.005 * mcap_won)):
            unl.append({**r, "book_won": book, "ni_won": ni, "value_won": est, "how": how})
    E = lambda w: None if w is None else round(w / 1e8, 1)   # noqa: E731  원 → 억원
    listed.sort(key=lambda x: -x["value_won"])
    unl.sort(key=lambda x: -x["value_won"])
    lt = sum(x["value_won"] for x in listed)
    lb = sum((x["book"] or 0) * u for x in listed)
    ut = sum(x["value_won"] for x in unl)
    rec = {
        "report": f"{entry['bsns_year']} {REPORT_NAME.get(entry['reprt_code'], '')}".strip(),
        "unit": {1: "원", 1e3: "천원", 1e6: "백만원"}[u],
        "listed": [{"name": x["name"], "code": x["code"], "stake": x["stake"], "qty": x["qty"], "price": x["price"],
                    "value": E(x["value_won"]), "book": E((x["book"] or 0) * u) if x["book"] is not None else None,
                    "kind": kind_of(x["stake"], x["purpose"]) + (" · 우선주" if x.get("pref") else ""), "purpose": x["purpose"], "how": x["how"],
                    "pct_mcap": round(x["value_won"] / mcap_won * 100, 1) if mcap_won else None}
                   for x in listed[:LISTED_SHOW]],
        "listed_more": len(listed) - min(len(listed), LISTED_SHOW),
        "listed_more_value": E(sum(x["value_won"] for x in listed[LISTED_SHOW:])),
        "listed_total": E(lt), "listed_book": E(lb), "listed_count": len(listed),
        "listed_parent": E(sum(x["value_won"] for x in listed if (x["stake"] or 0) > 50)),
        "unlisted": [{"name": x["name"], "stake": x["stake"], "value": E(x["value_won"]), "book": E(x["book_won"]),
                      "ni": E(x["ni_won"]), "ta": E(x["ta"] * u) if x["ta"] is not None else None,
                      "kind": kind_of(x["stake"], x["purpose"]), "purpose": x["purpose"], "how": x["how"],
                      "pct_mcap": round(x["value_won"] / mcap_won * 100, 1) if mcap_won else None} for x in unl[:10]],
        "unlisted_total": E(ut),
        "unlisted_all_total": E(sum(allu)), "unlisted_all_count": len(allu),
        "mcap": E(mcap_won),
        "rows": len(rows),
    }
    if full:   # 지주회사 NAV(scripts/holdco/nav.py): 상장 지분 전부(월말 할인율 이력용)와 표시 개수 늘림
        rec["listed_all"] = [[x["code"], x["qty"], x["price"]] for x in listed]
    if not rec["listed"] and not rec["unlisted"]:
        rec["none"] = True
    return rec, (u if pairs else None)


# ---------- 메인 ----------
def dashboards():
    out = []
    for p in sorted((ROOT / "docs").glob("**/data/valuation.json")):
        if "backtest" in p.parts or "picks" in p.parts or "report" in p.parts:
            continue
        v = jload(p, {}) or {}
        cos = v.get("companies") or {}
        if cos:
            out.append((p.parent, cos))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=float, default=7, help="일. 이보다 오래된 회사만 DART 다시 조회")
    ap.add_argument("--budget", type=int, default=600, help="이번 실행에서 DART를 조회할 최대 회사 수")
    ap.add_argument("--codes", default="", help="쉼표로 구분한 종목코드만 강제 재조회")
    a = ap.parse_args()

    now = dt.datetime.now(KST)
    today = now.date()
    boards = dashboards()
    codes = sorted({c for _, cos in boards for c in cos})
    print(f"[holdings] 대시보드 {len(boards)}개, 회사 {len(codes)}곳", flush=True)

    cache = jload(RAW / "dart.json", {}) or {}
    key = os.environ.get("DART_API_KEY", "")
    dart = Dart(key) if key else None
    if dart:
        force = {c.strip() for c in a.codes.split(",") if c.strip()}
        def age(c):
            f = (cache.get(c) or {}).get("fetched")
            if not f or (cache.get(c) or {}).get("v") != CACHE_V:
                return 9e9
            return (now - dt.datetime.fromisoformat(f)).total_seconds() / 86400
        due = [c for c in codes if c in force or age(c) >= a.max_age]
        due.sort(key=lambda c: (c not in force, -age(c)))
        due = due[: max(a.budget, len(force))]
        cm = corp_codes(dart, due)
        print(f"[dart] 조회 대상 {len(due)}곳 (고유번호 {sum(c in cm for c in due)}곳)", flush=True)
        for i, c in enumerate(due):
            if c not in cm:
                continue
            e = fetch_one(dart, cm[c], today)
            if dart.stop:
                print(f"[dart] 중단: {dart.stop}", flush=True)
                break
            if e is None:
                continue
            e["fetched"] = now.isoformat(timespec="seconds")
            e["v"] = CACHE_V
            cache[c] = e
            if (i + 1) % 50 == 0:
                print(f"  {i + 1}/{len(due)} (호출 {dart.calls})", flush=True)
                jsave(RAW / "dart.json", cache)
            time.sleep(0.15)
        jsave(RAW / "dart.json", cache)
        print(f"[dart] 호출 {dart.calls}회", flush=True)
        # 지주회사 대시보드: 별도 재무(순차입금·배당금수익·상표권 수익)를 30일마다 (scripts/holdco/nav.py)
        hold = [c for d, cos in boards if d.parent.name == "holdco" for c in cos]
        if hold and not dart.stop:
            try:
                sys.path.insert(0, str(ROOT / "scripts" / "holdco"))
                import nav as holdnav
                ofs = jload(RAW / "ofs.json", {}) or {}
                old = lambda c: (now - dt.datetime.fromisoformat(ofs[c]["fetched"])).days if c in ofs else 9e9   # noqa: E731
                due2 = sorted([c for c in hold if c in force or old(c) >= 30], key=lambda c: -old(c))[:200]
                cm2 = corp_codes(dart, due2)
                for c in due2:
                    if c not in cm2:
                        continue
                    e = holdnav.fetch_ofs(dart, cm2[c], today)
                    if dart.stop:
                        print(f"[ofs] 중단: {dart.stop}", flush=True)
                        break
                    if e is not None:
                        e["fetched"] = now.isoformat(timespec="seconds")
                        ofs[c] = e
                    time.sleep(0.15)
                jsave(RAW / "ofs.json", ofs)
                print(f"[ofs] 별도 재무 {len(due2)}곳 조회, 호출 누계 {dart.calls}회", flush=True)
            except Exception as ex:  # noqa: BLE001
                print(f"[ofs] 실패: {type(ex).__name__}", flush=True)
    else:
        print("[dart] DART_API_KEY 없음 → 캐시로만 계산", flush=True)

    mkt = market_list()
    print(f"[naver] 상장 종목 {len(mkt)}개", flush=True)
    if len(mkt) < 1500:
        sys.exit("네이버 종목 목록을 충분히 못 받아서 이전 결과를 유지합니다.")
    name2code = {}
    for nm, c in (jload(ROOT / "raw" / "ir_schedule" / "corp_names.json", {}) or {}).items():
        if c in mkt:
            name2code.setdefault(norm(nm), c)
    for c, q in mkt.items():
        if c.endswith("0"):              # 보통주 우선
            name2code[norm(q["name"])] = c
            k = hangul_letters(q["name"])  # HK이노엔 ↔ 에이치케이이노엔처럼 영문 약자를 한글로 적은 공시명
            if k != q["name"]:
                name2code.setdefault(norm(k), c)
    manual = jload(ROOT / "config" / "holdings_names.json", {}) or {}
    for nm, c in (manual.get("aliases") or {}).items():
        name2code[norm(nm)] = c

    # 1차: 상장 지분이 있는 회사로 금액 단위 다수결
    votes = {}
    for c in codes:
        e = cache.get(c)
        if not e or not e.get("rows"):
            continue
        r = evaluate(c, e, mkt, name2code, None, 1e6)
        if r and r[1]:
            votes[r[1]] = votes.get(r[1], 0) + 1
    unit_default = max(votes, key=votes.get) if votes else 1e6
    print(f"[unit] 단위 투표 {({ {1: '원', 1e3: '천원', 1e6: '백만원'}[k]: n for k, n in votes.items()})} → 기본 {unit_default:g}", flush=True)

    stamp = now.strftime("%Y-%m-%d %H:%M")
    for d, cos in boards:
        out = {"updated": stamp, "threshold_pct": MEANINGFUL * 100, "unlisted_per": UNLISTED_PER, "companies": {}}
        for c, v in cos.items():
            e = cache.get(c)
            if not e:
                continue
            mc = (v.get("mcap") or 0) * 1e6 or None          # valuation.json은 백만원
            if c in mkt and mkt[c].get("mcap"):
                mc = mc or mkt[c]["mcap"]
            eq = (v.get("equity") or 0) * 1e6 or None
            isH = d.parent.name == "holdco"
            r = evaluate(c, e, mkt, name2code, mc, unit_default, eq, full=isH)
            if r:
                rec = r[0]
                rec["fetched"] = (e.get("fetched") or "")[:10]
                if isH:
                    try:
                        sys.path.insert(0, str(ROOT / "scripts" / "holdco"))
                        import nav as holdnav
                        ofs_all = jload(RAW / "ofs.json", {}) or {}
                        extra = (jload(ROOT / "config" / "holdco" / "nav_extra.json", {}) or {}).get(c)
                        hist = (jload(d / "stock_hist.json", {}) or {}).get("series") or {}
                        me = (v.get("mcap_eff") or v.get("mcap") or 0) / 100 or (mc or 0) / 1e8
                        price = (mkt.get(c) or {}).get("price") or v.get("price")
                        if v.get("price") and price and v.get("mcap_eff"):
                            me = v["mcap_eff"] / 100 * price / v["price"]   # 지금 시세로 맞춤
                        nr = holdnav.build(rec, holdnav.summarize(ofs_all.get(c)), me, extra)
                        h = holdnav.history(nr, rec.get("listed_all") or [], hist, c, price)
                        if h:
                            nr["hist"] = h
                        rec["nav"] = nr
                    except Exception as ex:  # noqa: BLE001
                        print(f"  [nav] {c} 실패: {type(ex).__name__}: {ex}", flush=True)
                out["companies"][c] = rec
            elif e.get("fetched"):
                out["companies"][c] = {"none": True, "fetched": e["fetched"][:10],
                                       "report": f"{e.get('bsns_year') or ''} {REPORT_NAME.get(e.get('reprt_code') or '', '')}".strip()}
        jsave(d / "holdings.json", out)
        n = sum(1 for x in out["companies"].values() if not x.get("none"))
        print(f"  {d.relative_to(ROOT)}/holdings.json: {len(out['companies'])}곳 (표시할 지분 있음 {n})", flush=True)


if __name__ == "__main__":
    main()
