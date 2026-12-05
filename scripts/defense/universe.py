"""방산·항공우주 대시보드 회사 목록 → config/defense/companies.json (2026-12-05)

상장사 전체 배정표(/mnt/project-files/universe/assignment.json, 기계·로봇 스레드 작성)에서 'defense'로 온 회사와
다른 업종 스레드와 합의해 가져온 회사(한화시스템·제노코·아이쓰리시스템·코츠테크놀로지·AP위성·휴니드·컨텍·스피어).
빠진 회사: 풍산(비철 → 철강 대시보드, 사용자 지시), 인텔리안테크·LIG아큐버·기산텔레콤(통신), 파이버프로·우주일렉트로(전기전자),
SNT다이내믹스(자동차), STX엔진·한화엔진·한화오션(조선), 이녹스(지주), 다이나맥(자동차 부품).
"""
import json, os
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SYS, ELEC, DRIVE, AERO, SPACE = "체계·종합 방산", "방산 전자·유도", "방산 구동·방호", "항공기 부품", "우주·위성"
U = [
    ("012450", "한화에어로스페이스", SYS, "KOSPI", ["한화에어로스페이스", "K9 자주포", "레드백"]),
    ("047810", "한국항공우주", SYS, "KOSPI", ["한국항공우주", "KAI", "KF-21"]),
    ("079550", "LIG디펜스앤에어로스페이스", SYS, "KOSPI", ["LIG디펜스앤에어로스페이스", "LIG넥스원", "천궁"]),
    ("064350", "현대로템", SYS, "KOSPI", ["현대로템", "K2 전차"]),
    ("272210", "한화시스템", SYS, "KOSPI", ["한화시스템"]),
    ("010820", "퍼스텍", ELEC, "KOSPI", ["퍼스텍"]),
    ("065450", "빅텍", ELEC, "KOSDAQ", ["빅텍"]),
    ("005870", "휴니드테크놀러지스", ELEC, "KOSPI", ["휴니드"]),
    ("361390", "제노코", ELEC, "KOSDAQ", ["제노코"]),
    ("214430", "아이쓰리시스템", ELEC, "KOSDAQ", ["아이쓰리시스템"]),
    ("448710", "코츠테크놀로지", ELEC, "KOSDAQ", ["코츠테크놀로지"]),
    ("266690", "덕산넵코어스", ELEC, "KOSDAQ", ["덕산넵코어스"]),
    ("484870", "엠앤씨솔루션", DRIVE, "KOSPI", ["엠앤씨솔루션"]),
    ("484590", "삼양컴텍", DRIVE, "KOSDAQ", ["삼양컴텍"]),
    ("067390", "아스트", AERO, "KOSDAQ", ["아스트 항공"]),
    ("221840", "하이즈항공", AERO, "KOSDAQ", ["하이즈항공"]),
    ("274090", "켄코아에어로스페이스", AERO, "KOSDAQ", ["켄코아에어로스페이스", "켄코아"]),
    ("288180", "케이피항공산업", AERO, "KOSDAQ", ["케이피항공산업"]),
    ("271160", "하나에어로", AERO, "KOSDAQ", ["하나에어로"]),
    ("488900", "비츠로넥스텍", AERO, "KOSDAQ", ["비츠로넥스텍"]),
    ("099320", "쎄트렉아이", SPACE, "KOSDAQ", ["쎄트렉아이"]),
    ("462350", "이노스페이스", SPACE, "KOSDAQ", ["이노스페이스", "한빛-나노"]),
    ("478340", "나라스페이스테크놀로지", SPACE, "KOSDAQ", ["나라스페이스"]),
    ("474170", "루미르", SPACE, "KOSDAQ", ["루미르 위성"]),
    ("211270", "AP위성", SPACE, "KOSDAQ", ["AP위성"]),
    ("451760", "컨텍", SPACE, "KOSDAQ", ["컨텍 위성"]),
    ("347700", "스피어", SPACE, "KOSDAQ", ["스피어 스페이스X", "스피어코리아"]),
]
if __name__ == "__main__":
    out = [dict(code=c, name=n, group=g, market=m, news_kw=k) for c, n, g, m, k in U]
    json.dump(out, open(os.path.join(ROOT, "config/defense/companies.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(out))
