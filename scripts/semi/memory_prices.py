"""D램·낸드 고정거래가격(DRAMeXchange, 월평균, 달러) — 언론 보도에서 확인한 값만 기록.
값 없는 달은 None(보도에서 확인 못 함). imp=True는 '전월과 같다'는 표현으로 추정한 값.
새 달이 나오면 ROWS에 한 줄 추가 후: python scripts/semi/memory_prices.py
"""
import json, os
# (월, DDR4 8Gb, 낸드 128Gb MLC, 출처 URL, 추정여부)
ROWS = [
 ("2020-10",2.85,None,"https://www.inews24.com/view/1354581",True),
 ("2020-11",2.85,4.2,"https://www.inews24.com/view/1354581",False),
 ("2020-12",2.85,4.2,"https://www.inews24.com/view/1354581",False),
 ("2021-01",3.00,4.2,"https://www.inews24.com/view/1354581",False),
 ("2021-02",3.00,4.2,"https://www.inews24.com/view/1354581",True),
 ("2021-03",3.00,4.2,"https://www.inews24.com/view/1354581",False),
 ("2021-04",3.80,4.56,"https://www.inews24.com/view/1363369",False),
 ("2021-05",3.80,4.56,"https://www.ddaily.co.kr/page/view/2021053114534485148",False),
 ("2021-07",4.10,None,"https://www.inews24.com/view/1447689",False),
 ("2021-10",3.71,None,"https://www.inews24.com/view/1544253",False),
 ("2022-01",3.41,4.81,"https://www.inews24.com/view/1447689",False),
 ("2022-02",3.41,4.81,"https://www.inews24.com/view/1455837",False),
 ("2022-04",3.41,4.81,"https://dailian.co.kr/news/view/1119101",True),
 ("2022-05",3.35,4.81,"https://dailian.co.kr/news/view/1119101",False),
 ("2022-08",2.85,None,"https://www.ddaily.co.kr/page/view/2022093014594033269",True),
 ("2022-09",2.85,4.30,"https://www.ddaily.co.kr/page/view/2022093014594033269",False),
 ("2022-10",2.21,4.14,"https://www.inews24.com/view/1544253",True),
 ("2022-11",2.21,4.14,"https://www.inews24.com/view/1544253",False),
 ("2023-01",1.81,4.14,"https://www.metroseoul.co.kr/article/20230228500385",True),
 ("2023-02",1.81,4.14,"https://www.metroseoul.co.kr/article/20230228500385",False),
 ("2024-04",2.1,4.9,"https://biz.sbs.co.kr/amp/article/20000169815",False),
 ("2024-11",1.35,2.16,"https://www.segye.com/newsView/20241129509986",False),
 ("2025-03",1.35,2.51,"https://www.newsis.com/view/NISX20250401_0003121277",False),
 ("2025-04",1.65,None,None,False),
 ("2025-06",2.6,3.1,None,False),
 ("2025-09",6.3,3.79,"https://v.daum.net/v/20250930184717578",False),
 ("2025-10",7.0,None,"https://www.fnnews.com/news/202511011055424273",False),
 ("2025-11",8.1,5.19,"https://biz.heraldcorp.com/article/2025112801383248503",False),
 ("2026-02",13.0,None,None,False),
 ("2026-03",13.0,17.73,"https://www.segye.com/newsView/20260430518350",False),
 ("2026-04",16.0,24.16,"https://www.segye.com/newsView/20260430518350",False),
 ("2026-05",20.0,26.5,"https://www.asiae.co.kr/article/2026052917261871195",False),
 ("2026-06",21.0,28.8,"https://biz.sbs.co.kr/article/20000320036",False),
 ("2026-07",24.0,30.1,"https://biz.sbs.co.kr/article/20000326267",False),
 ("2026-08",25.0,30.5,"https://biz.sbs.co.kr/article/20000331933",False),
 ("2026-09",26.0,30.61,"https://www.kita.net/board/totalTradeNews/totalTradeNewsDetail.do?no=105023",False),
 ("2026-10",27.5,30.61,"https://www.thelec.kr/news/articleView.html?idxno=64634",False),
 ("2026-11",28.0,28.2,"https://news.jkn.co.kr/post/1134725",False),
 ("2026-12",28.0,24.25,"https://www.fnnews.com/news/202612311934450724",False),
]
READ = [
 ("D램 상승이 9개월 만에 멈췄어요", "DDR4 8Gb 고정가는 2025년 3월 1.35달러에서 2026년 11월 28달러로 약 20배가 된 뒤, 12월에는 28달러로 그대로였어요(1년 전 9.3달러). 더 비싼 DDR5 16Gb 칩은 51달러에서 46달러로 9.8% 내렸어요. 트렌드포스는 노트북 판매 부진으로 PC 업체 D램 재고가 4분기 초 7~10주에서 12~15주로 늘었다며, 2027년 1분기 PC D램 가격 상승률 전망을 3~8%에서 0~5%로 낮췄어요."),
 ("낸드는 두 달 연속 내렸어요", "낸드 128Gb MLC는 9~10월 30.61달러 → 11월 28.2달러 → 12월 24.25달러로 두 달 새 약 21% 떨어져 4월 수준으로 돌아갔어요. 과거 사이클도 횡보 → 하락 순서였어요(2021년 7월 D램 4.1달러 고점 → 2023년 1.81달러)."),
 ("어떻게 판단할까요", "① 낸드가 먼저 내리고 D램이 멈춘 지금은 업황 정점을 지나는 신호가 뚜렷해진 단계예요. ② 메모리 회사 이익은 가격을 2~3개월 늦게 따라가서 4분기·내년 1분기 실적은 아직 좋게 나올 수 있어요. ③ 주가는 가격 정점보다 먼저 꺾였어요(코스피는 9천을 넘었다가 5177.8로 2026년을 마쳤고, 삼성전자·SK하이닉스는 연중 최고가의 절반 아래). 이 대시보드의 적정가는 지금 이익이 아니라 사이클 평균 이익으로 계산하고, 메모리 회사들을 '호황 정점권'으로 두고 있어요."),
 ("어느 회사에 영향이 큰가요", "D램 가격은 삼성전자·SK하이닉스 이익에 직접 연결되고, 증설 장비(한미반도체·주성·원익IPS 등)와 소재 주문에도 시차를 두고 이어져요. 다만 12월에도 SK하이닉스가 ASML 노광장비 9.3조원, 피에스케이·브이엠·유니테스트 등에 장비를 발주해 HBM 증설은 계속되고 있어요. 낸드 비중이 높은 장비·소재와 범용·저용량 메모리 회사(제주반도체 등)가 가격 하락에 먼저 노출돼요."),
]
out = {"source":"DRAMeXchange(트렌드포스) 월평균 고정거래가격, 언론 보도 인용","unit":"달러","updated":ROWS[-1][0],
       "rows":[{"m":m,"dram":d,"nand":n,"url":u,"imp":i} for m,d,n,u,i in ROWS],"read":READ,
       "note":"보도에서 숫자를 확인한 달만 넣었어요. 빈 달은 보도에서 확인하지 못한 달이에요. 표의 *는 '전월과 같다'는 표현으로 정한 값이에요. 2026년 9~10월 일부 값은 기사마다 조금씩 달라 가장 많이 인용된 값을 썼어요."}
p = os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","docs","semi","data","memory_prices.json")
json.dump(out, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(ROWS))
