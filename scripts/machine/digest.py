import json,sys,re
R='/home/user/kcosmetics-dashboard/'
cos={c['code']:c for c in json.load(open(R+'docs/machine/data/companies.json'))['companies']}
Q=json.load(open(R+'docs/machine/data/quotes.json'))['quotes']
N=json.load(open(R+'docs/machine/data/news.json'))['companies']
V=json.load(open(R+'docs/machine/data/valuation.json')).get('companies',{})
grp=sys.argv[1]; lim=int(sys.argv[2]) if len(sys.argv)>2 else 900
cfg=[c for c in json.load(open(R+'config/machine/companies.json')) if c['group']==grp]
def e(v): return '-' if v is None else f"{v/100:,.0f}"
for c in cfg:
    co=cos[c['code']]; q=Q.get(c['code'],{})
    A=co.get('annual') or {}; QQ=co.get('quarterly') or {}
    ys=sorted(A)[-5:]; qs=sorted(QQ)[-5:]
    ttm=[sum((QQ[k].get(f) or 0) for k in sorted(QQ)[-4:]) for f in ('rev','op','ni')] if len(QQ)>=4 else None
    bs=co.get('bs') or {}
    print(f"\n### {c['code']} {c['name']} | 시총 {e(V.get(c['code'],{}).get('mcap'))}억 PER {V.get(c['code'],{}).get('per')} | 가격 {q.get('price')} | 자본 {e(bs.get('equity'))} 현금 {e((bs.get('cash') or 0)+(bs.get('st_fin') or 0))} 차입 {e(bs.get('debt'))}")
    print("연간(매출/영익/순익 억):"," ".join(f"{y}:{e(A[y].get('rev'))}/{e(A[y].get('op'))}/{e(A[y].get('ni'))}" for y in ys))
    print("분기:"," ".join(f"{k}:{e(QQ[k].get('rev'))}/{e(QQ[k].get('op'))}/{e(QQ[k].get('ni'))}" for k in qs), "| TTM", ttm and "/".join(e(x) for x in ttm))
    try:
        d=json.load(open(R+f"raw/machine/dart_docs/{c['code']}.json"))
        b=(d['reports'][0].get('business') or '')
        b=re.sub(r'\s+',' ',b)
        i=b.find('사업의 개요'); b=b[i+6:] if i>=0 else b
        print("사업:",b[:lim])
        m=re.search(r'(주요 ?제품[^.]{0,30}(매출|현황).{0,%d})'%(lim//2),b)
        if m: print("제품:",m.group(1)[:lim//2])
    except Exception as ex: print("사업: 없음",ex)
    for n in (N.get(c['code']) or [])[:3]:
        print(f"뉴스: {n['date']} {n['title']} ({n['office']}) {n['url']} :: {(n.get('summary') or '')[:140]}")
