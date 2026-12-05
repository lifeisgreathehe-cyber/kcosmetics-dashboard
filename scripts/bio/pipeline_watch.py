"""임상 후보 '다시 볼 것' 목록 — 뉴스 수집(update.py --industry bio --only news) 뒤에 자동 실행.

scripts/bio/pipeline.py의 후보마다
  ① 결과·결정 예정 월(rd)이 지났는데 분석 확인일(checked) 이후 고쳐지지 않았으면 '발표 예정일 지남'
  ② 확인일 이후 나온 그 회사 뉴스 제목·요약에 후보 검색어(kw)가 있으면 '새 소식'
을 docs/bio/data/news.json의 "pipeline_watch" 칸에 적는다(뉴스 파일과 함께 커밋되도록). 화면은 회사 리포트 카드와
'내재가치' 탭의 임상 일정 표에 표시하고, 사람이(또는 예약된 Claude 작업이) 결과를 읽고 pipeline.py를 고친다.
네트워크·키를 쓰지 않는다.
"""
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)


def main():
    from pipeline import PIPE
    path = os.path.join(ROOT, "docs/bio/data/news.json")
    try:
        news = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return
    today = datetime.date.today()
    ym = today.strftime("%Y-%m")
    out = []
    for code, assets in PIPE.items():
        items = (news.get("companies") or {}).get(code) or []
        for a in assets:
            if a.get("status") == "중단":
                continue
            kw = [k for k in a.get("kw") or [] if k]
            hits = [dict(date=x["date"], title=x["title"], url=x.get("url", ""))
                    for x in items if x.get("date", "") > a["checked"] and any(k in x.get("title", "") + x.get("summary", "") for k in kw)]
            overdue = bool(a.get("rd")) and a["rd"] < ym
            if hits or overdue:
                out.append(dict(code=code, asset=a["name"], rd=a.get("rd"), overdue=overdue, checked=a["checked"], hits=hits[:5]))
    news["pipeline_watch"] = {"updated": today.isoformat(), "items": out}
    json.dump(news, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"임상 점검: 다시 볼 후보 {len(out)}개(발표 예정일 지남 {sum(o['overdue'] for o in out)}, 새 소식 {sum(bool(o['hits']) for o in out)})")


if __name__ == "__main__":
    main()
