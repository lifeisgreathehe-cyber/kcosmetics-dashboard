# 제지·펄프·포장 대시보드 대상 기업(2026-12-11). config/paper/companies.json 을 이 목록으로 만든다.
# 표준산업분류 17(펄프·종이·종이제품) 상장사 + 종이·PET 포장 용기 회사. 유통·생활소비재 배정표에서 '제지·포장(사용자 요청)'으로 묶였던 22개사를
# 제지 전용 대시보드로 옮겼어요(유통 대시보드에서는 빼기로 함). 한솔홀딩스는 지주회사 대시보드, 한솔테크닉스는 전자, 율촌화학은 화학에서 다뤄요.
GROUPS = [
 ("인쇄용지·특수지", "213500 한솔제지 009580 무림P&P 009200 무림페이퍼 001810 무림SP 027970 한국제지 078130 에스엠국일"),
 ("백판지·포장용지", "009460 한창제지 001020 페이퍼코리아"),
 ("골판지 원지·상자", "002310 아세아제지 016590 신대양제지 011280 태림포장 023600 삼보판지 014160 대영포장 002200 한국수출포장 017650 대림제지 006740 블루산업개발"),
 ("위생용지·생활용품", "004540 깨끗한나라 009770 삼정펄프 012690 모나리자"),
 ("종이·PET 포장용기", "014970 삼륭물산 037230 한국팩키지 272550 삼양패키징"),
]
MARKET = {"001810": "KOSDAQ", "023600": "KOSDAQ", "014970": "KOSDAQ", "037230": "KOSDAQ", "017650": "KOSDAQ", "078130": "KOSDAQ"}
NEWS_KW = {"213500": ["한솔제지"], "009580": ["무림P&P", "무림피앤피"], "009200": ["무림페이퍼"], "002310": ["아세아제지"],
           "016590": ["신대양제지"], "011280": ["태림포장"], "004540": ["깨끗한나라"], "272550": ["삼양패키징"], "027970": ["한국제지"]}


def rows():
    out = []
    for g, s in GROUPS:
        t = s.split()
        for i in range(0, len(t), 2):
            out.append((t[i], t[i + 1].replace("_", " "), g))
    return out


if __name__ == "__main__":
    import json, os
    ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    out = []
    for code, name, g in rows():
        r = {"code": code, "name": name, "group": g, "market": MARKET.get(code, "KOSPI")}
        if code in NEWS_KW:
            r["news_kw"] = NEWS_KW[code]
        out.append(r)
    assert len({r["code"] for r in out}) == len(out)
    json.dump(out, open(os.path.join(ROOT, "config/paper/companies.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # DART 수집 전 자리(채우기: fill-gaps.yml이 10년치를 받아요)
    dp = os.path.join(ROOT, "docs/paper/data/companies.json")
    if not os.path.exists(dp):
        import datetime
        json.dump({"updated": datetime.date.today().isoformat(),
                   "companies": [dict(r, annual={}, quarterly={}, source="pending") for r in out]},
                  open(dp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(out), "companies")
