"""상장사 전체(raw/universe/listing.json) 중 어느 대시보드에도 없는 회사를 가장 가까운 업종 대시보드에 배정 (2026-12-05)

규칙: DART 표준산업분류(KSIC) 앞자리 → 업종 대시보드. 이름 규칙(로봇·AI·홀딩스·지주)이 먼저 적용된다.
스팩·리츠·인프라펀드는 제외(사업이 없거나 부동산·인프라 펀드).
출력: raw/universe/assignment.json  {code: {name, ksic, mcap_eok, to, why}}
사용: python scripts/universe/assign.py   (요약 표를 출력)
"""
import collections, glob, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

LABEL = {"cosmetics": "화장품", "semi": "반도체", "chem": "화학·정유·소재", "battery": "2차전지", "food": "음식료·담배", "apparel": "의류·섬유",
         "logistics": "물류·운송", "auto": "자동차·부품", "steel": "철강·비철금속", "bio": "바이오·제약·의료기기", "construction": "건설·건자재·부동산",
         "ship": "조선", "energy": "에너지·전력·환경", "internet": "인터넷·게임·엔터·미디어", "finance": "금융", "travel": "여행·레저",
         "machine": "기계·로봇·AI", "software": "소프트웨어·보안", "defense": "방산·항공우주", "electronics": "전기전자·디스플레이·가전",
         "telecom": "통신·통신장비", "retail": "유통·생활소비재", "holdco": "지주회사"}

# KSIC 접두어 → 대시보드 (가장 긴 접두어 우선)
KSIC = {
    "01": "food", "02": "construction", "03": "food", "05": "energy", "06": "energy", "07": "steel", "08": "construction",
    "10": "food", "11": "food", "12": "food", "13": "apparel", "14": "apparel", "15": "apparel", "16": "construction",
    "17": "chem", "18": "retail", "19": "chem", "20": "chem", "204": "cosmetics", "21": "bio", "22": "chem", "23": "construction",
    "231": "electronics", "24": "steel", "25": "steel", "252": "defense",
    "26": "electronics", "261": "semi", "2612": "electronics", "262": "electronics", "263": "electronics", "264": "telecom",
    "2641": "telecom", "2642": "telecom", "26429": "electronics", "265": "electronics", "266": "electronics",
    "27": "bio", "272": "electronics", "27211": "defense", "273": "electronics", "274": "electronics",
    "28": "energy", "282": "battery", "284": "electronics", "285": "electronics",
    "29": "machine", "29271": "semi", "29272": "electronics", "2927": "semi",
    "30": "auto", "31": "defense", "311": "ship", "3199": "retail", "32": "retail", "33": "retail",
    "34": "machine", "35": "energy", "36": "energy", "37": "energy", "38": "energy", "39": "energy",
    "41": "construction", "42": "construction", "45": "auto", "46": "retail", "47": "retail",
    "49": "logistics", "50": "logistics", "51": "logistics", "52": "logistics", "55": "travel", "56": "food",
    "58": "software", "581": "retail", "5821": "internet", "59": "internet", "60": "internet", "61": "telecom",
    "62": "software", "63": "software", "631": "internet", "639": "software",
    "64": "finance", "649": "holdco", "64992": "holdco", "65": "finance", "66": "finance", "68": "construction",
    "70": "bio", "71": "retail", "713": "internet", "714": "internet", "715": "holdco", "716": "retail",
    "72": "construction", "73": "retail", "74": "construction", "75": "retail", "752": "travel", "76": "retail",
    "85": "retail", "86": "bio", "90": "internet", "91": "travel", "95": "retail", "96": "retail",
}
NAME_RULES = [  # (정규식, 대시보드, 이유)
    (r"로보|로봇|ROBOT", "machine", "회사 이름·사업이 로봇"),
    (r"(^|[^A-Z])AI($|[^A-Z])|AX$|에이아이", "machine", "AI 모델·AX 회사(소프트웨어 스레드와 경계 합의)"),
    (r"홀딩스|지주$|^SK$|^LG$|^CJ$|^GS$|^LS$|^HDC$|^DB$|^코오롱$|^효성$|^HS효성$|^한화$|^두산$|^롯데지주$", "holdco", "지주회사"),
]
# 업종 스레드와 합의한 개별 예외 (코드: (대시보드, 이유))
OVERRIDE = {
    "058610": ("machine", "로봇 감속기(에스피지)"), "160190": ("machine", "로봇 감속기·액추에이터"), "153890": ("machine", "리니어모터·정밀 스테이지"),
    "437730": ("machine", "로봇·모빌리티 구동 모터·액추에이터"), "059270": ("machine", "로봇 감속기(해성에어로보틱스)"),
    "0004V0": ("machine", "로봇 감속기(엔비알모션)"), "396300": ("machine", "물류 로봇"), "396470": ("machine", "로봇 자동화"),
    "270660": ("machine", "가정용 로봇청소기"), "019210": ("machine", "절삭공구(공작기계 소모품)"),
    "140670": ("machine", "서보·모션 제어(로봇 핵심부품)"), "092200": ("machine", "감속기·기어"),
    "065710": ("machine", "항만 크레인 제어"), "060280": ("machine", "수술 로봇"),
    "002230": ("energy", "전력량계"), "322510": ("machine", "의료 AI(소프트웨어 스레드와 합의)"),
    "150900": ("software", "문서보안(소프트웨어 스레드와 합의)"), "025620": ("bio", "의료 AI·헬스케어"), "041910": ("bio", "제약"),
    "171090": ("electronics", "OLED 증착 장비"), "068790": ("electronics", "디스플레이 장비"), "137080": ("electronics", "디스플레이 장비"),
    "320000": ("semi", "반도체 장비"), "323350": ("semi", "반도체 후공정 장비"), "420770": ("semi", "PCB·패키지 검사 장비"),
    "302430": ("battery", "2차전지 X선 검사 장비"), "378340": ("battery", "2차전지 장비"), "452450": ("battery", "2차전지 검사 장비"),
    "412540": ("battery", "2차전지 믹서 장비"), "484870": ("defense", "방산 구동·유압 장치"),
    # 방산 스레드 합의(12/5)
    "272210": ("defense", "방산 전자(한화시스템)"), "361390": ("defense", "방산 전자·커넥터"), "214430": ("defense", "군용 적외선 검출기"),
    "448710": ("defense", "방산 전자"), "211270": ("defense", "위성 제조(통신 스레드와 합의)"), "005870": ("defense", "군 통신장비(통신 스레드와 합의)"),
    "451760": ("defense", "위성 지상국"), "088390": ("holdco", "IT 소재 지주(방산 스레드 합의)"), "000040": ("auto", "냉간단조 자동차 부품(방산 스레드 합의)"),
    # 통신 스레드 합의(12/5)
    "189300": ("telecom", "위성통신 안테나"), "327260": ("telecom", "RF 패키지"), "122990": ("telecom", "RF 필터"), "088280": ("telecom", "RF 필터"),
    "095270": ("telecom", "RF 증폭기"), "036630": ("telecom", "유선통신"), "053210": ("telecom", "유료방송"), "037560": ("telecom", "유료방송"),
    "066790": ("telecom", "유료방송"), "078000": ("telecom", "통신 SW"), "072130": ("telecom", "통신 SW"), "069410": ("telecom", "통신 SW"),
    "065440": ("telecom", "통신 SW"), "039290": ("telecom", "메시징"), "058850": ("telecom", "KT 고객센터"), "058860": ("telecom", "KT 유통"),
    "042500": ("telecom", "네트워크 구축"), "038680": ("telecom", "네트워크 구축"), "010170": ("telecom", "광섬유·광케이블"),
    "046970": ("telecom", "광통신 부품"), "380540": ("telecom", "광트랜시버"), "066570": ("electronics", "가전"),
    "039420": ("telecom", "통신 스레드 합의"), "012750": ("software", "물리보안(유통 스레드 합의)"), "347700": ("defense", "방산 스레드 합의"), "489790": ("software", "영상보안(소프트웨어·통신 스레드 합의)"), "170790": ("software", "네트워크 보안"), "236200": ("software", "생체인증 보안"),
    "094840": ("software", "생체인증 보안"),
    # 유통 스레드 합의(12/5): 제지·포장은 유통, 그 밖은 아래 업종으로
    "001020": ("retail", "제지·포장(사용자 요청)"), "001810": ("retail", "제지·포장(사용자 요청)"), "002200": ("retail", "제지·포장(사용자 요청)"), "002310": ("retail", "제지·포장(사용자 요청)"), "004540": ("retail", "제지·포장(사용자 요청)"), "006740": ("retail", "제지·포장(사용자 요청)"), "009200": ("retail", "제지·포장(사용자 요청)"), "009460": ("retail", "제지·포장(사용자 요청)"), "009580": ("retail", "제지·포장(사용자 요청)"), "009770": ("retail", "제지·포장(사용자 요청)"), "011280": ("retail", "제지·포장(사용자 요청)"), "012690": ("retail", "제지·포장(사용자 요청)"), "014160": ("retail", "제지·포장(사용자 요청)"), "014970": ("retail", "제지·포장(사용자 요청)"), "016590": ("retail", "제지·포장(사용자 요청)"), "017650": ("retail", "제지·포장(사용자 요청)"), "023600": ("retail", "제지·포장(사용자 요청)"), "027970": ("retail", "제지·포장(사용자 요청)"), "037230": ("retail", "제지·포장(사용자 요청)"), "078130": ("retail", "제지·포장(사용자 요청)"), "213500": ("retail", "제지·포장(사용자 요청)"), "272550": ("retail", "제지·포장(사용자 요청)"),
    "052020": ("bio", "유통 스레드 경계 조정"), "340440": ("bio", "유통 스레드 경계 조정"), "065660": ("bio", "유통 스레드 경계 조정"), "115450": ("bio", "유통 스레드 경계 조정"), "950200": ("bio", "유통 스레드 경계 조정"), "347740": ("bio", "유통 스레드 경계 조정"), "359090": ("bio", "유통 스레드 경계 조정"), "246250": ("bio", "유통 스레드 경계 조정"), "354200": ("bio", "유통 스레드 경계 조정"), "188260": ("bio", "유통 스레드 경계 조정"), "086060": ("bio", "유통 스레드 경계 조정"), "044960": ("bio", "유통 스레드 경계 조정"), "109960": ("bio", "유통 스레드 경계 조정"),
    "034950": ("finance", "유통 스레드 경계 조정"), "130580": ("finance", "유통 스레드 경계 조정"), "012700": ("finance", "유통 스레드 경계 조정"),
    "0015S0": ("software", "유통 스레드 경계 조정"), "263800": ("software", "유통 스레드 경계 조정"), "094280": ("software", "유통 스레드 경계 조정"), "039740": ("software", "유통 스레드 경계 조정"), "045510": ("software", "유통 스레드 경계 조정"),
    "032190": ("holdco", "유통 스레드 경계 조정"),
    "142210": ("semi", "유통 스레드 경계 조정"), "140070": ("semi", "유통 스레드 경계 조정"), "119830": ("semi", "유통 스레드 경계 조정"),
    "046970": ("telecom", "유통 스레드 경계 조정"), "115160": ("telecom", "유통 스레드 경계 조정"), "064240": ("telecom", "유통 스레드 경계 조정"),
    "285490": ("electronics", "유통 스레드 경계 조정"), "080420": ("electronics", "유통 스레드 경계 조정"),
    "448280": ("energy", "유통 스레드 경계 조정"),
    "073570": ("battery", "유통 스레드 경계 조정"),
}
SKIP_CODES = {"0120X0", "0106J0"}  # 펀드(유통 스레드 합의)
SKIP = re.compile(r"스팩|기업인수목적|리츠|REIT|인프라|맥쿼리|선박투자")


def covered():
    out = {}
    for f in [ROOT / "config/companies.json"] + sorted(Path(p) for p in glob.glob(str(ROOT / "config/*/companies.json"))):
        ind = "cosmetics" if f.parent.name == "config" else f.parent.name
        rows = json.loads(f.read_text("utf-8"))
        if isinstance(rows, dict):  # config/global 같은 해외·특수 목록은 국내 상장사 명단이 아니다
            continue
        for c in rows:
            if isinstance(c, dict) and c.get("code"):
                out.setdefault(c["code"], ind)
    return out


def machine_codes():
    import importlib.util
    sp = importlib.util.spec_from_file_location("mu", ROOT / "scripts/machine/universe.py")
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return {c: g for c, _, g in m.rows()}


MACHINE = machine_codes()


def target(r):
    if r["code"] in MACHINE:
        return "machine", "기계·로봇·AI: " + MACHINE[r["code"]]
    if r["code"] in OVERRIDE:
        return OVERRIDE[r["code"]]
    for pat, to, why in NAME_RULES:
        if re.search(pat, r["name"]):
            return to, why
    k = r.get("ksic") or ""
    for n in range(len(k), 0, -1):
        if k[:n] in KSIC:
            return KSIC[k[:n]], f"표준산업분류 {k}"
    return "retail", "분류 없음(기타)"


def main():
    L = json.loads((ROOT / "raw/universe/listing.json").read_text("utf-8"))["stocks"]
    cov = covered()
    res, skip = {}, []
    for r in L:
        if r["type"] != "stock" or not r["code"].endswith("0"):
            continue
        if SKIP.search(r["name"]) or r["code"] in SKIP_CODES:
            skip.append(r["name"])
            continue
        if r["code"] in cov:
            continue
        to, why = target(r)
        res[r["code"]] = {"name": r["name"], "market": r["market"], "ksic": r.get("ksic"), "mcap_eok": r.get("mcap_eok"), "to": to, "why": why}
    (ROOT / "raw/universe/assignment.json").write_text(json.dumps(res, ensure_ascii=False, indent=0), "utf-8")
    c = collections.Counter(v["to"] for v in res.values())
    print("이미 대시보드에 있음", len(cov), "/ 빠진 회사", len(res), "/ 제외(스팩·리츠)", len(skip))
    for k, n in c.most_common():
        print(f"{LABEL.get(k, k)}\t{n}")
    g = collections.defaultdict(list)
    for k, v in res.items():
        g[v["to"]].append((-(v["mcap_eok"] or 0), v["name"], k))
    md = ["# 대시보드에 없는 상장사와 배정 업종", "", "- 출처: 네이버 증권 KOSPI·KOSDAQ 전 종목 + OpenDART 표준산업분류(KSIC). 우선주·스팩·리츠·펀드 제외.",
          "- 이미 config/<업종>/companies.json 에 들어간 회사는 빠진 목록에서 제외(기계·로봇·AI는 config/machine).",
          "- 경계 조정: scripts/universe/assign.py OVERRIDE", "", f"빠진 회사 {len(res)}개", ""]
    for k, v in sorted(g.items(), key=lambda x: -len(x[1])):
        v.sort()
        md += [f"## {LABEL.get(k, k)} ({k}) {len(v)}개", ", ".join(f"{n}({c})" for _, n, c in v), ""]
    (ROOT / "raw/universe/missing_by_dashboard.md").write_text("\n".join(md), "utf-8")


if __name__ == "__main__":
    main()
