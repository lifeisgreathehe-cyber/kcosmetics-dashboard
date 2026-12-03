"""국제 원자재 월별 가격(FRED, 키 불필요) → docs/shared/commodities.json
- 북미 프로판(EIA 몽벨비우 현물, DPROPANEMBTX, 달러/갤런 → ×521.6 = 달러/톤)
- IMF 1차상품: 대두유 PSOILUSDM, 팜유 PPOILUSDM, 어분 PFISHUSDM, 대두 PSOYBUSDM (달러/톤)
실패하면 기존 파일을 그대로 둔다. GitHub Actions(update-trends.yml)에서 매일 실행.
"""
import csv, io, json, pathlib, urllib.request, datetime as dt

OUT = pathlib.Path(__file__).resolve().parents[2] / "docs/shared/commodities.json"
SER = [  # (fred id, item, label, 톤 환산 배수, 월평균 필요)
    ("DPROPANEMBTX", "프로판(북미 몽벨비우)", "북미 프로판(몽벨비우, 달러/톤)", 521.6, True),
    ("PSOILUSDM", "대두유(국제)", "국제 대두유 가격(달러/톤)", 1, False),
    ("PPOILUSDM", "팜유(국제)", "국제 팜유 가격(달러/톤)", 1, False),
    ("PFISHUSDM", "어분(국제)", "국제 어분 가격(달러/톤)", 1, False),
    ("PSOYBUSDM", "대두(국제)", "국제 대두 가격(달러/톤)", 1, False),
]


def get(fid, monthly):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fid}&cosd=2008-01-01" + ("&fq=Monthly&fam=avg" if monthly else "")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; dashboard-bot)"})
    txt = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
    out = {}
    for row in csv.reader(io.StringIO(txt)):
        if len(row) < 2 or not row[0][:4].isdigit():
            continue
        try:
            out[row[0][:7]] = float(row[1])
        except ValueError:
            pass
    return out


def main():
    old = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"series": {}, "meta": {}}
    data, meta = {}, {}
    for fid, item, label, k, mon in SER:
        try:
            d = get(fid, mon)
            if len(d) < 24:
                raise ValueError("too short")
            data[item] = {m: round(v * k, 1) for m, v in d.items()}
            print(fid, len(d), "개월")
        except Exception as e:  # 실패 시 기존 값 유지
            print(fid, "실패:", type(e).__name__)
            if item in old.get("series", {}):
                data[item] = {m: v for m, v in zip(old["months"], old["series"][item]) if v is not None}
        meta[item] = {"label": label, "fred": fid, **({"to_t": k} if k != 1 else {})}
    months = sorted({m for d in data.values() for m in d})
    out = {"title": "국제 원자재 가격(월평균, 달러/톤)",
           "source": "FRED(세인트루이스 연준): 미국 EIA 몽벨비우 프로판 현물(DPROPANEMBTX, 달러/갤런→톤 환산 ×521.6), IMF 1차상품가격(대두유 PSOILUSDM·팜유 PPOILUSDM·어분 PFISHUSDM·대두 PSOYBUSDM, 달러/톤)",
           "updated": dt.date.today().isoformat(), "months": months,
           "series": {it: [d.get(m) for m in months] for it, d in data.items()}, "meta": meta}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")


if __name__ == "__main__":
    main()
