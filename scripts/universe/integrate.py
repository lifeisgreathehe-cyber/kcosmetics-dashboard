"""빠진 상장사(raw/universe/assignment.json)를 가장 가까운 기존 대시보드 config/<업종>/companies.json 에 넣는다.

- 그룹은 표준산업분류(KSIC) 코드의 가장 긴 앞자리가 맞는 규칙으로 고르고, 맞는 규칙이 없으면 업종별 기본 그룹에 넣는다.
- 새로 넣은 회사에는 "added": "universe-YYYY-MM-DD" 표시를 남긴다(나중에 원고 작성 대상 찾기용).
- 소프트웨어·보안(software)과 지주회사(holdco)는 각 스레드가 대시보드를 만들고 있어 건드리지 않는다.
- 제지·포장(retail로 배정됐던 22개사)은 제지 대시보드(paper) 스레드가 가져갔으므로 넣지 않는다.

python scripts/universe/integrate.py [--dry]
"""
import datetime, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DASH = {"software", "holdco"}

# 업종별 (KSIC 앞자리 → 그룹), 기본 그룹
RULES = {
    "apparel": ({"13": "섬유·소재·가죽", "15": "섬유·소재·가죽", "14": "캐주얼·여성·속옷·잡화"}, "캐주얼·여성·속옷·잡화"),
    "auto": ({"301": "완성차", "302": "차체·섀시", "3031": "파워트레인·구동", "3032": "차체·섀시", "30331": "파워트레인·구동",
              "30332": "전장·자율주행", "30391": "차체·섀시", "30392": "차체·섀시", "30393": "내외장", "45": "유통·렌탈",
              "221": "타이어·고무"}, "모듈·핵심부품"),
    "battery": ({"282": "부품·케이스", "29": "장비"}, "부품·케이스"),
    "bio": ({"2110": "중견 제약·일반약", "21102": "바이오의약품·CDMO", "212": "중견 제약·일반약", "213": "의료기기·AI 의료",
             "27": "의료기기·AI 의료", "701": "플랫폼·기술수출", "72": "진단·유전체", "73": "진단·유전체", "46": "중견 제약·일반약"},
            "중견 제약·일반약"),
    "chem": ({"192": "윤활유·석유유통", "20111": "석유화학(NCC·대형)", "20112": "석유화학(NCC·대형)", "203": "비료·농화학",
              "2042": "도료·건자재", "205": "합성섬유·필름", "222": "합성섬유·필름"}, "정밀·스페셜티"),
    "construction": ({"41": "중견 건설", "42": "전문건설·설비", "681": "지방 주택", "721": "플랜트·엔지니어링·CM", "233": "시멘트·레미콘",
                      "16": "인테리어·가구·주택설비", "32": "인테리어·가구·주택설비"}, "건자재"),
    "cosmetics": ({"20411": "원료·소재", "2049": "원료·소재", "222": "부자재·용기", "46": "유통·수출"}, "브랜드"),
    "electronics": ({"265": "가전·IT기기", "264": "계측·특수 전자장비"}, "계측·특수 전자장비"),
    "energy": ({"352": "가스·LPG·도시가스", "283": "전선·케이블", "38": "발전 정비·플랜트 기자재", "716": "ESS·전력IT·충전"},
               "전력기기(변압기·차단기)"),
    "finance": ({"6612": "증권", "642": "벤처캐피탈·투자", "64209": "벤처캐피탈·투자", "75993": "결제·핀테크·신용정보"},
                "카드·캐피탈·저축은행"),
    "food": ({"03": "수산", "101": "육류·사료", "102": "수산", "105": "유가공", "106": "소재(제분·제당·전분)", "1071": "제과·빙과·제빵",
              "1072": "소재(제분·제당·전분)", "1073": "라면", "109": "육류·사료", "11": "음료·주류", "12": "담배·인삼"}, "종합식품"),
    "internet": ({"58": "애니·캐릭터·웹툰", "5821": "게임(중소형)", "591": "드라마·영화·극장", "592": "엔터·음악", "60": "방송·언론",
                  "63": "포털·플랫폼", "713": "광고·마케팅", "90": "엔터·음악"}, "광고·마케팅"),
    "logistics": ({"49": "육운·물류설비", "52": "항만·하역·포워딩"}, "택배·종합물류"),
    "retail": ({}, "서비스·기타"),
    "semi": ({"2927": "전공정 장비", "26112": "파운드리·팹리스", "465": "클린룸·유통"}, "소재·부품"),
    "ship": ({}, "블록·의장·해양구조물"),
    "steel": ({"2411": "고로·일관제철", "2419": "특수강·합금철", "24121": "판재(냉연·도금·컬러·STS)", "24122": "판재(냉연·도금·컬러·STS)",
               "24123": "선재·와이어", "2413": "강관·주철관", "2421": "비철 제련", "2422": "동·알루미늄 가공", "243": "단조·내화물·원료"},
              "유통·가공·피팅"),
    "telecom": ({"465": "단말 부품·홈네트워크·차량 기기"}, "단말 부품·홈네트워크·차량 기기"),
    "travel": ({"911": "호텔·리조트"}, "호텔·리조트"),
}
# 회사별 예외(배정 대시보드·그룹을 사람이 확인해 고친 것)
FIX = {
    "340450": ("bio", "진단·유전체"),          # 지씨지놈: 유전체 검사
    "033790": ("battery", "리튬·원료·재활용"),  # 피노: 리튬 원료
    "073570": ("battery", "리튬·원료·재활용"),  # 리튬포어스
    "302430": ("battery", "장비"), "378340": ("battery", "장비"), "412540": ("battery", "장비"), "452450": ("battery", "장비"),
    "044960": ("bio", "백신·동물약품"),        # 이글벳: 동물약품
    "086060": ("bio", "백신·동물약품"),        # 진바이오텍: 동물용 사료첨가제
    "065660": ("bio", "세포·유전자치료"),      # 안트로젠: 줄기세포
    "354200": ("bio", "진단·유전체"), "188260": ("bio", "진단·유전체"), "950200": ("bio", "진단·유전체"),
    "359090": ("bio", "플랫폼·기술수출"),      # 씨엔알리서치: 임상 CRO
    "140070": ("semi", "클린룸·유통"), "142210": ("semi", "클린룸·유통"),
    "012700": ("finance", "카드·캐피탈·저축은행"),
}


def cfg_path(d):
    return ROOT / ("config/companies.json" if d == "cosmetics" else f"config/{d}/companies.json")


def group_for(d, ksic):
    rules, default = RULES[d]
    best = ""
    for p in rules:
        if ksic.startswith(p) and len(p) > len(best):
            best = p
    return rules[best] if best else default


def main(dry=False):
    a = json.loads((ROOT / "raw/universe/assignment.json").read_text(encoding="utf-8"))
    tag = "universe-" + datetime.date.today().isoformat()
    plan = {}
    for code, r in a.items():
        d, g = FIX.get(code, (r["to"], None))
        if d in SKIP_DASH or (d == "retail" and "제지" in r.get("why", "")) or d not in RULES:
            continue
        plan.setdefault(d, []).append({"code": code, "name": r["name"], "group": g or group_for(d, r.get("ksic") or ""),
                                       "market": r.get("market", ""), "added": tag})
    total = 0
    for d, rows in sorted(plan.items()):
        p = cfg_path(d)
        raw = p.read_text(encoding="utf-8")
        cur = json.loads(raw)
        lst = cur if isinstance(cur, list) else cur["companies"]
        groups = {c.get("group") for c in lst}
        have = {c["code"] for c in lst}
        new = [r for r in rows if r["code"] not in have]
        bad = {r["group"] for r in new} - groups
        if bad:
            raise SystemExit(f"{d}: 없는 그룹 {bad}")
        total += len(new)
        print(f"{d}\t+{len(new)}")
        if not dry and new:
            body = raw.rstrip()
            assert body.endswith("]") and isinstance(cur, list), d
            add = ",\n".join(" " + json.dumps(r, ensure_ascii=False, indent=1).replace("\n", "\n ") for r in new)
            out = body[:-1].rstrip() + ",\n" + add + "\n]" + ("\n" if raw.endswith("\n") else "")
            json.loads(out)
            p.write_text(out, encoding="utf-8")
    print("합계", total)


if __name__ == "__main__":
    main("--dry" in sys.argv)
