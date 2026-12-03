"""모든 대시보드의 '최근 뉴스와 읽는 법'·'최신 뉴스를 반영한 판단'을 오늘 기준으로 맞춘다 (토큰 없이, Actions에서 하루 6번).

python scripts/news/freshness.py --industry all

하는 일 (reviews.json 을 고친다, 몇 번을 돌려도 결과가 같다)
 1. 자동 수집 뉴스(news.json)에서 사람이 해석하지 않은 최근 21일 기사를 회사마다 최대 5건 골라
    '최근 뉴스와 읽는 법' 목록에 넣고, 기사 종류(실적·수주·증자·주주환원·소송·인허가·증설·인사·주가 등)에 맞춘
    읽는 법을 '[자동 분류]' 표시와 함께 붙인다. 수주 금액은 최근 4개 분기 매출 대비 비율로 바꿔 보여 준다.
    봉사·기부·시상 같은 기사와 같은 사건을 여러 매체가 쓴 중복 기사는 뺀다.
 2. Claude가 매일 쓰는 해석(config/news_reads/<업종>.json)이 있으면 자동 분류보다 우선한다.
 3. '최신 뉴스를 반영한 판단'(take)이 실적 발표 전에 쓴 글(예: '3분기 실적은 11월 중순 발표 예정')이거나
    21일보다 오래됐으면, 최신 실적·최근 뉴스로 앞부분을 새로 쓰고 지난 예고 문장은 지운다.
    원래 글은 take_old 에 남기고 화면에는 '이전 판단(날짜)'로 붙인다.
"""
import glob, json, os, re, sys
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reviews"))
import earnings as E  # noqa: E402

ROOT = E.ROOT
TODAY = dt.datetime.now(E.KST).date()
TODAY_S = TODAY.isoformat()
WINDOW = 21          # 이 기간 안의 기사만 자동 분류
MAX_AUTO = 5         # 회사당 자동 분류 기사 수
STALE_DAYS = 21      # take 가 이보다 오래되면 앞부분을 새로 쓴다
TAG = "[자동 분류] "
PM = {"pos": "+", "neg": "-", "neu": "0"}   # 화면이 +/- 표기를 쓰는 업종


def industries():
    out = ["cosmetics"]
    for d in sorted(glob.glob(os.path.join(ROOT, "docs", "*", "data", "reviews.json"))):
        out.append(d.split(os.sep)[-3])
    return out


norm = lambda s: re.sub(r"[\W_]", "", s or "")


# ---------------------------------------------------------------- 기사 거르기
NOISE = re.compile(r"봉사|기부|후원|성금|나눔|헌혈|캠페인|김장|연탄|장학|시상식|수상|선정|표창|어워드|협약식|업무협약|MOU|"
                   r"\[경제계 인사\]|\[인사\]|\[부고\]|부고|동정|채용|공채|박람회 참가|전시회|체험관|팝업스토어|"
                   r"장중수급포착|수급포착|외국인 순매수|기관 순매수|해커톤|외 \d+개|등 \d+개 종목|\[표\]|\[시황\]|마감시황|오전시황|장 마감|코스피 마감|코스닥 마감")


def toks(title):
    t = re.sub(r"\[[^\]]*\]", " ", title or "")
    return {w for w in re.findall(r"[가-힣A-Za-z]{2,}|\d[\d,.]*", t)}


def same_story(a, b):
    """같은 사건을 다른 매체가 쓴 기사인지(단어 40% 이상 겹침, 또는 같은 금액)."""
    if not a or not b:
        return False
    j = len(a & b) / max(1, min(len(a), len(b)))
    nums = {x for x in a & b if re.match(r"\d", x) and len(x) >= 2}
    return j >= 0.4 or bool(nums)


def story_key(title):
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|…|\.\.\.", " ", title or "")
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t)][:6]
    return " ".join(sorted(words[:4]))


# ---------------------------------------------------------------- 기사 종류별 읽는 법
AMT = re.compile(r"(?:(\d+(?:\.\d+)?)\s*조\s*)?(?:(\d)\s*천\s*)?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)?\s*억")


def amount_eok(text):
    best = None
    for m in AMT.finditer(text or ""):
        jo, ch, eok = m.group(1), m.group(2), m.group(3)
        if not jo and not eok and not ch:
            continue
        v = (float(jo) * 10000 if jo else 0) + (float(ch) * 1000 if ch else 0) + (float(eok.replace(",", "")) if eok else 0)
        best = max(best or 0, v)
    return best


def ttm_rev_eok(co):
    q = co.get("quarterly") or {}
    ks = sorted(k for k in q if re.fullmatch(r"20\d\dQ[1-4]", k) and (q[k] or {}).get("rev"))[-4:]
    if len(ks) < 4:
        return None
    return sum(q[k]["rev"] for k in ks) / 100  # 백만원 → 억원


UP = re.compile(r"흑자|최대|사상 최고|급증|증가|개선|상향|호조|성장|돌파|↑|껑충|훨훨|날개")
DOWN = re.compile(r"적자|손실|급감|감소|하향|부진|악화|쇼크|↓|뚝|추락|역성장")

RULES = [
    ("dilution", re.compile(r"유상증자|전환사채|CB 발행|BW|신주인수권|교환사채|EB 발행|메자닌|제3자배정|무상감자|감자"),
     "neg", "주식 수가 늘거나 기존 주주 몫이 줄 수 있는 자금조달이에요. 주당 적정가치에는 부정적이고, 조달한 돈이 증설처럼 이익을 늘리는 곳에 쓰이는지, "
            "운영자금·빚 갚기에 쓰이는지가 핵심이에요. 회사 사정(구조) 요인이에요."),
    ("return", re.compile(r"자사주|자기주식|소각|배당|주주환원|밸류업|기업가치 제고"),
     "pos", "주주환원 기사예요. 자사주 소각은 주당 가치를 바로 올리고, 배당은 현금흐름에 대한 회사의 자신감을 보여 줘요. "
            "다만 한 번의 발표보다 매년 반복되는 정책인지가 중요해요."),
    ("order", re.compile(r"수주|공급계약|공급 계약|단일판매|납품 계약|계약 체결|계약을 체결|따냈|낙찰|우선협상"),
     "pos", "수주·공급계약 기사예요. 수주는 납기에 걸쳐 나눠 매출이 되므로 계약 기간과 이익률을 같이 봐야 해요. "
            "같은 고객에게서 반복되는 수주면 경쟁력(구조) 신호, 업황이 좋아 한꺼번에 몰린 수주면 사이클 신호예요."),
    ("tp", re.compile(r"목표가|목표주가|투자의견|커버리지|리포트|증권\s*\"|매수 유지|비중확대"),
     "neu", "증권사 시각 변화예요. 목표가는 보통 이익 추정치나 배수(PER)를 바꾼 결과라서, 이익 추정이 바뀐 건지 배수만 올린 건지 확인해야 해요. "
            "이 대시보드의 적정가는 업황 평균 이익(정상화 이익) 기준이라 목표가만으로 바꾸지 않아요."),
    ("earn", re.compile(r"실적|영업이?익|영업손실|매출|순이익|순손실|흑자|적자|어닝|잠정|분기 최대"),
     "neu", "실적 기사예요. 위 '최근 4개 분기 리뷰'의 숫자와 같으면 이미 반영된 거예요. 일회성 손익(충당금·환율·성과급)이 섞였는지, "
            "업종 전체가 같이 움직였는지(사이클) 이 회사만 달랐는지(경쟁력)를 리뷰의 동종 비교와 함께 보세요."),
    ("legal", re.compile(r"소송|특허|분쟁|제재|과징금|압수수색|기소|검찰|공정위|리콜|횡령|배임|불성실공시|거래정지|상장폐지|관리종목|감사의견"),
     "neg", "법적·규제 이슈예요. 금액이 확정되기 전에는 숫자로 반영하기 어렵지만, 판매 제한·벌금·평판 손상으로 번질 수 있어 하방 위험으로 봐요. "
            "회사 고유(구조) 요인이에요."),
    ("approval", re.compile(r"허가|승인|FDA|임상\s*[1-3]상|임상 (?:결과|성공|실패|진입|개시|승인)|IND|품목|인증 획득|인증을 획득|CE 인증|식약처|기술수출|기술이전|라이선스"),
     "pos", "인허가·임상·기술이전 기사예요. 허가는 판매를 시작할 자격이 생긴 것이고 실제 매출은 처방·출시 속도에 달려 있어요. "
            "임상·기술이전은 성공 확률과 마일스톤 시점을 함께 봐야 해요. 성공하면 경쟁력(구조) 요인이에요."),
    ("ma", re.compile(r"인수|품는다|품어|합병|M&A|매각|지분 취득|경영권|공개매수|최대주주 변경|분할|지주사 전환"),
     "neu", "지배구조·인수합병 기사예요. 인수 가격이 인수 대상의 이익에 비해 비싼지, 돈을 어떻게 마련하는지(현금·차입·증자)에 따라 "
            "주주가치가 늘 수도 줄 수도 있어요."),
    ("capex", re.compile(r"유형자산|토지·건물|토지 및 건물|부지 매입|증설|신공장|공장 착공|착공|준공|생산능력|캐파|CAPA|설비투자|투자 확대|라인 신설|건립"),
     "neu", "생산능력을 늘리는 투자예요. 수요가 받쳐 주면 2~3년 뒤 매출 증가로, 업황이 꺾이면 고정비 부담으로 돌아와요. "
            "지금이 업황 사이클의 어디쯤인지와 같이 보세요."),
    ("people", re.compile(r"대표이사|신임 대표|CEO|사장 선임|사장 승진|사임|교체|인사 단행|임원 인사|부회장"),
     "neu", "경영진 인사 기사예요. 숫자를 바로 바꾸지는 않지만, 새 경영진이 전략(사업 정리·투자·주주환원)을 바꾸는지 다음 발표에서 확인하세요."),
    ("product", re.compile(r"출시|신제품|론칭|공개|선보|개발 성공|양산|첫 공급|입점|진출"),
     "neu", "신제품·신사업 기사예요. 발표 단계에서는 매출이 아니라 가능성이라, 실제 주문·매출로 이어지는지(다음 분기 실적·수주 공시)를 확인해야 해요. "
            "성공하면 경쟁력(구조) 요인이에요."),
    ("price", re.compile(r"특징주|급등|급락|상한가|하한가|신고가|신저가|주가|강세|약세|들썩|핫종목|애프터마켓"),
     "neu", "주가 움직임 기사예요. 오른·내린 이유가 실적·수주 같은 숫자인지, 테마·수급인지 구분해야 해요. "
            "숫자 근거가 없으면 적정가 판단에는 반영하지 않아요."),
]
DEFAULT = ("other", "neu", "회사가 언급된 업황·일반 기사예요. 실적·수주·증자·주주환원처럼 숫자를 바꾸는 내용은 아니라서 가치 판단에는 반영하지 않았어요. "
                           "업종 전체 이야기라면 사이클 요인으로 보면 돼요.")
CAT_KO = {"dilution": "자금조달(희석)", "return": "주주환원", "order": "수주·계약", "tp": "증권사 의견", "earn": "실적",
          "legal": "법적·규제", "approval": "인허가·임상", "ma": "인수합병·지배구조", "capex": "증설·투자",
          "people": "경영진 인사", "product": "신제품·신사업", "price": "주가 움직임", "other": "업황·일반"}


def classify(n, co):
    t = n.get("title", "")
    s = n.get("summary", "") or ""
    for key, pat, imp, read in RULES:
        if pat.search(t):
            break
    else:
        key, imp, read = DEFAULT
    if key == "earn":
        if re.search(r"전망|예상|추정|컨센서스|프리뷰|기대", t):
            read = ("실적 전망 기사예요. 실제 발표 숫자가 아니라 추정이라 숫자에는 반영하지 않아요. 발표 뒤 리뷰가 자동으로 다시 쓰여요. "
                    "전망이 계속 올라가는지(내려가는지) 방향이 업황 사이클을 읽는 단서예요.")
        elif DOWN.search(t) and not UP.search(t):
            imp = "neg"
        elif UP.search(t) and not DOWN.search(t):
            imp = "pos"
    elif key == "tp":
        imp = "pos" if re.search(r"상향|올려|높여|↑", t) else ("neg" if re.search(r"하향|내려|낮춰|↓", t) else "neu")
    elif key == "order":
        amt = amount_eok(t + " " + s)
        ttm = ttm_rev_eok(co)
        if amt and ttm and amt < ttm * 20:
            r = amt / ttm * 100
            size = "1~2년 실적을 바꿀 수 있는 큰 규모" if r >= 10 else ("의미 있는 규모" if r >= 3 else "실적 영향은 작은 규모")
            read = f"계약금액 약 {amt:,.0f}억원은 최근 4개 분기 매출({ttm:,.0f}억원)의 {r:.0f}%로 {size}예요. " + read
    elif key == "price":
        imp = "neu"
    elif key == "legal" and re.search(r"승소|무혐의|기각", t):
        imp = "pos"
    return key, imp, TAG + read


# ---------------------------------------------------------------- take(최신 뉴스를 반영한 판단) 다시 쓰기
PRE = re.compile(r"(발표 예정|나올 예정|에 나와요|분기보고서로 나와|실적은 \d+월|발표돼요|공시돼요|공시되면|발표되면|발표 전|아직 발표|초에 발표|말에 발표)")


def split_sents(t):
    return [x for x in re.split(r"(?<=[.요다])\s+", (t or "").strip()) if x]


def new_take(r, auto_items, old, old_asof):
    lead = []
    basis = r.get("basis")
    if basis and r.get("title"):
        lead.append(f"{basis[:4]}년 {basis[-1]}분기 실적이 나왔어요: {r['title'].rstrip('.')}.")
    ev = r.get("eval") or ""
    ev1 = split_sents(re.sub(r"<[^>]+>", "", ev.split("<br>")[0]))
    if ev1:
        lead.append(ev1[0])
    if auto_items:
        cats = {}
        for n in auto_items:
            cats.setdefault(n["_cat"], []).append(n)
        parts = []
        for k, v in sorted(cats.items(), key=lambda kv: -len(kv[1])):
            pn = sum(1 for n in v if n["_imp"] == "pos")
            nn = sum(1 for n in v if n["_imp"] == "neg")
            tone = "호재" if pn > nn else ("악재" if nn > pn else "")
            parts.append(f"{CAT_KO[k]} {len(v)}건" + (f"({tone})" if tone else ""))
        lead.append(f"최근 {WINDOW}일 새 기사는 {', '.join(parts)}이에요. 기사별 읽는 법은 아래 '최근 뉴스와 읽는 법'에 있어요.")
    keep = [s for s in split_sents(old) if not PRE.search(s)]
    if keep:
        lead.append(f"<br><span class=\"sub\">이전 판단({old_asof}) 중 아직 유효한 내용</span> " + " ".join(keep))
    return " ".join(lead)


def take_stale(r, take, asof):
    if not take:
        return False
    basis = r.get("basis") or ""
    pre = any(PRE.search(s) for s in split_sents(take))
    if pre and basis and basis >= E.expected_quarter():
        return True
    try:
        return (TODAY - dt.date.fromisoformat(asof[:10])).days > STALE_DAYS
    except Exception:
        return False


# ---------------------------------------------------------------- 업종 하나
def run(ind):
    dd = E.data_dir(ind)
    rp = os.path.join(dd, "reviews.json")
    rv = E.load(rp)
    if not rv or not isinstance(rv.get("companies"), dict):
        return
    news = (E.load(os.path.join(dd, "news.json"), {}) or {}).get("companies", {})
    cos = {c["code"]: c for c in (E.load(os.path.join(dd, "companies.json"), {}) or {}).get("companies", [])}
    ctx = (E.load(os.path.join(dd, "context.json"), {}) or {}).get("companies", {})
    over = E.load(os.path.join(ROOT, "config", "news_reads", f"{ind}.json"), {}) or {}
    # 화면 표기: +/-/0 를 쓰는 업종인지
    imps = [n.get("impact") for r in rv["companies"].values() for n in (r.get("news") or []) if isinstance(n, dict)]
    plus = sum(1 for i in imps if i in ("+", "-", "0")) > sum(1 for i in imps if i in ("pos", "neg", "neu", "mix"))
    since = (TODAY - dt.timedelta(days=WINDOW)).isoformat()
    n_auto = n_take = n_over = 0
    for code, r in rv["companies"].items():
        co = cos.get(code, {})
        name = co.get("name") or ""
        cur = [n for n in (r.get("news") or []) if isinstance(n, dict)
               and not n.get("auto") and not (n.get("read") or "").startswith(TAG)]
        # Claude가 쓴 해석(오버레이)
        ov = (over.get("companies") or {}).get(code) or {}
        for it in ov.get("items", []):
            it = dict(it, by="claude")
            if plus and it.get("impact") in PM:
                it["impact"] = PM[it["impact"]]
            cur = [n for n in cur if norm(n.get("title"))[:16] != norm(it.get("title"))[:16]
                   and (not n.get("url") or n.get("url") != it.get("url"))]
            cur.append(it)
            n_over += 1
        seen_t = {norm(n.get("title"))[:16] for n in cur}
        seen_u = {n.get("url") for n in cur if n.get("url")}
        seen_s = {story_key(n.get("title")) for n in cur}
        seen_k = [toks(n.get("title")) for n in cur]
        add = []
        pool = list(news.get(code) or [])
        # 입체 분석(구글 뉴스)에서 이 회사 자신을 다룬 기사도 후보로 (네이버 검색에 안 잡힌 기사 보완)
        for g in (ctx.get(code) or {}).get("signals") or []:
            if g.get("rel") == "self" and g.get("title"):
                pool.append({"date": g.get("date"), "time": "", "title": g["title"], "office": g.get("office"), "url": g.get("url")})
        for n in sorted(pool, key=lambda x: (x.get("date", ""), x.get("time", "")), reverse=True):
            t = n.get("title", "")
            if (n.get("date") or "") < since or NOISE.search(t):
                continue
            if name and len(name) >= 2 and name not in t and name.replace(" ", "") not in t.replace(" ", ""):
                continue
            k = story_key(t)
            tk = toks(t)
            if norm(t)[:16] in seen_t or n.get("url") in seen_u or k in seen_s or any(same_story(tk, x) for x in seen_k):
                continue
            cat, imp, read = classify(n, co)
            if cat in ("other", "price") and sum(1 for x in add if x["_cat"] == cat) >= (2 if cat == "other" else 1):
                continue
            seen_t.add(norm(t)[:16]); seen_s.add(k); seen_k.append(tk)
            add.append({"date": n.get("date"), "src": n.get("office") or "", "title": t, "url": n.get("url"),
                        "impact": PM[imp] if plus else imp, "read": read, "auto": True, "_cat": cat, "_imp": imp})
            if len(add) >= MAX_AUTO:
                break
        n_auto += len(add)
        allnews = sorted(cur + add, key=lambda n: n.get("date") or "", reverse=True)
        r["news"] = [{k: v for k, v in n.items() if not k.startswith("_")} for n in allnews]
        dates = [n.get("date") for n in allnews if n.get("date") and re.match(r"20\d\d-\d\d-\d\d", n.get("date"))]
        r["news_list_asof"] = max(dates) if dates else None

        # take
        if ov.get("take"):
            if r.get("take") and not r.get("take_by") == "claude":
                r.setdefault("take_old", r.get("take")); r.setdefault("take_old_asof", r.get("news_asof"))
            r["take"], r["news_asof"], r["take_by"] = ov["take"], ov.get("asof", TODAY_S), "claude"
        else:
            # 이전에 자동으로 바꾼 적이 있으면 원래 글로 되돌린 뒤 다시 판단(멱등)
            if r.get("take_by") == "auto" and r.get("take_old"):
                r["take"], r["news_asof"] = r["take_old"], r.get("take_old_asof")
            if take_stale(r, r.get("take"), r.get("news_asof") or ""):
                old, oa = r.get("take"), r.get("news_asof") or ""
                r["take_old"], r["take_old_asof"] = old, oa
                r["take"] = new_take(r, add, old, oa)
                r["news_asof"] = TODAY_S
                r["take_by"] = "auto"
                n_take += 1
            elif r.get("take_by") == "auto":
                r.pop("take_by", None); r.pop("take_old", None); r.pop("take_old_asof", None)
    alld = [n.get("date") for r in rv["companies"].values() for n in (r.get("news") or [])
            if isinstance(n, dict) and re.match(r"20\d\d-\d\d-\d\d", n.get("date") or "")]
    if rv.get("news_asof") and not rv.get("news_manual_asof"):
        rv["news_manual_asof"] = rv["news_asof"]
    rv["news_asof"] = max(alld) if alld else rv.get("news_asof")
    rv["freshness"] = {"run": dt.datetime.now(E.KST).strftime("%Y-%m-%d %H:%M"), "auto_items": n_auto,
                       "claude_items": n_over, "take_rewritten": n_take}
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(rv, f, ensure_ascii=False, indent=1)
    print(f"[{ind}] 뉴스 최신화: 자동 분류 {n_auto}건 · Claude 해석 {n_over}건 · 판단 새로 씀 {n_take}개사")
    # 원인 단어(운임·환율·유가·원재료…) 뒤에 실제 지표 숫자, 평가 끝에 영업이익 영향 추정 (scripts/reviews/evidence.py)
    try:
        import evidence
        evidence.run(ind)
    except Exception as e:  # noqa: BLE001
        print(f"[{ind}] 원인 수치 근거 실패: {e}")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    ind = argv[argv.index("--industry") + 1] if "--industry" in argv else "all"
    for i in (industries() if ind == "all" else [ind]):
        try:
            run(i)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print(f"[{i}] 뉴스 최신화 실패: {e}")


if __name__ == "__main__":
    main()
