"""지주회사 대시보드 회사 목록 → config/holdco/companies.json (2026-12-10)

상장 지주회사(공정위 지주회사·사실상 지주·중간지주·지주형 해외 상장사)를 모두 담는다.
- 새로 맡은 78개사: /mnt/project-files/universe/assignment.json 의 to=holdco (전 상장사 대조 결과)
- 다른 업종 대시보드에 이미 있는 지주회사도 함께 싣는다(cross: 원래 업종). 그쪽 실적·원고를 그대로 가져와
  분석이 어긋나지 않게 하고, 이 대시보드에서는 NAV(순자산가치)·지주 할인 관점을 더한다.
- 소프트웨어 스레드와 합의(12/10): 다우기술·아이티센글로벌은 소프트웨어 쪽, DB·아이디스홀딩스는 이쪽.
사용: python scripts/holdco/universe.py <listing.json>
"""
import json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

G1, G2, G3, G4, G5, G6, G7, G8 = ("대기업 지주", "중간지주·사업형 지주", "소재·산업재 지주", "소비재·유통 지주",
                                  "제약·바이오 지주", "IT·전자·게임 지주", "투자형 지주·VC", "해외 상장 지주형")
# (코드, 그룹, 원래 업종 또는 None)
U = [
 # 대기업 지주(그룹 정점)
 ("034730", G1, None), ("003550", G1, None), ("028260", G1, "construction"), ("000880", G1, None), ("001040", G1, None),
 ("078930", G1, "chem"), ("006260", G1, "energy"), ("267250", G1, "chem"), ("004990", G1, None), ("000150", G1, None),
 ("005490", G1, "steel"), ("180640", G1, "logistics"), ("004800", G1, None), ("383800", G1, None), ("012630", G1, None),
 ("000240", G1, "auto"), ("002020", G1, None), ("487570", G1, None), ("005440", G1, None), ("012030", G1, None),
 ("006120", G1, None), ("060980", G1, None), ("016880", G1, None), ("004150", G1, None), ("006840", G1, None),
 ("027410", G1, None), ("034310", G1, None), ("000070", G1, None),
 # 중간지주·사업형 지주
 ("402340", G2, "semi"), ("009540", G2, "ship"), ("010060", G2, "chem"), ("499790", G2, None), ("0220W0", G2, None),
 ("227840", G2, None), ("008060", G2, None), ("0126Z0", G2, "bio"),
 # 소재·산업재 지주
 ("001230", G3, "steel"), ("058650", G3, "steel"), ("003030", G3, "steel"), ("001430", G3, "steel"), ("001940", G3, "steel"),
 ("005810", G3, "steel"), ("036530", G3, None), ("002030", G3, None), ("015860", G3, None), ("003480", G3, "energy"),
 ("016710", G3, "energy"), ("015360", G3, "energy"), ("092230", G3, "chem"), ("107590", G3, "chem"), ("003300", G3, "construction"),
 ("000480", G3, None), ("000320", G3, None), ("100250", G3, None), ("034810", G3, None), ("013570", G3, None),
 ("012320", G3, None), ("000180", G3, None), ("363280", G3, None), ("000590", G3, None), ("039020", G3, None),
 ("221800", G3, None), ("025530", G3, None), ("023440", G3, None), ("010770", G3, None), ("072470", G3, None),
 ("009440", G3, None), ("054620", G3, None),
 # 소비재·유통 지주
 ("006040", G4, "food"), ("001800", G4, "food"), ("005990", G4, "food"), ("000140", G4, "food"), ("003380", G4, "food"),
 ("072710", G4, None), ("084690", G4, None), ("035810", G4, None), ("005740", G4, None), ("007540", G4, None),
 ("006880", G4, None), ("009970", G4, "apparel"), ("016450", G4, "apparel"), ("007700", G4, "apparel"), ("081660", G4, "apparel"),
 ("002790", G4, "cosmetics"), ("024720", G4, "cosmetics"), ("044820", G4, "cosmetics"), ("192400", G4, None), ("121440", G4, None),
 ("004870", G4, "logistics"), ("000700", G4, "logistics"),
 # 제약·바이오 지주
 ("008930", G5, "bio"), ("003090", G5, "bio"), ("000640", G5, "bio"), ("005250", G5, "bio"), ("001630", G5, "bio"),
 ("084110", G5, "bio"), ("096760", G5, "bio"), ("000230", G5, "bio"), ("002620", G5, None), ("290690", G5, None),
 ("051780", G5, None),
 # IT·전자·게임 지주
 ("032190", G6, None), ("036710", G6, None), ("054800", G6, None), ("078070", G6, None), ("030530", G6, "semi"),
 ("036830", G6, "semi"), ("031980", G6, "semi"), ("042420", G6, "internet"), ("063080", G6, "internet"), ("006200", G6, None),
 ("050090", G6, None), ("088390", G6, None),
 # 투자형 지주·VC
 ("035610", G7, None), ("289080", G7, None), ("021880", G7, None),
 # 해외 상장 지주형(중국 등 영업회사를 지배하는 역외 지주회사)
 ("900290", G8, None), ("900140", G8, None), ("900300", G8, None), ("900260", G8, None), ("950250", G8, None),
 ("900270", G8, None), ("900110", G8, None), ("900340", G8, None), ("900250", G8, None), ("900120", G8, None),
 ("900070", G8, None), ("900310", G8, None),
]


def main(listing):
    L = {s["code"]: s for s in json.load(open(listing, encoding="utf-8"))["stocks"]}
    seen, out = set(), []
    for code, g, cross in U:
        assert code not in seen, code
        seen.add(code)
        s = L.get(code)
        assert s, code
        r = {"code": code, "name": s["name"], "group": g, "market": s["market"]}
        if cross:
            r["cross"] = cross
        out.append(r)
    a = json.load(open(os.path.join(os.path.dirname(listing), "assignment.json"), encoding="utf-8"))
    miss = [k for k, v in a.items() if v.get("to") == "holdco" and k not in seen]
    print(len(out), "개사, 배정 누락:", miss)
    json.dump(out, open(os.path.join(ROOT, "config/holdco/companies.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/mnt/project-files/universe/listing.json")
