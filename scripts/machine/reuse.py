"""다른 대시보드와 겹치는 5개사: 그쪽 deep.json·reviews.json·valuation.json을 가져와 기계·로봇 관점 뉴스를 앞에 더한다.
원고 수정은 원래 대시보드(scripts/construction, scripts/bio, scripts/auto, scripts/semi)에서 하면 돼요."""
import copy, json, os

SRC = {"construction": "241560 267270", "bio": "060280", "auto": "092200", "semi": "098460"}
IMP = {"+": "pos", "-": "neg", "0": "neu"}
EXTRA = {}  # {코드: [dict(date,title,url,src,read,impact)]} — news_sector.py가 채운다
try:
    from news_sector import REUSE_EXTRA
    EXTRA.update(REUSE_EXTRA)
except ImportError:
    pass


def load_reuse(root):
    D, R, V = {}, {}, {}
    for ind, codes in SRC.items():
        try:
            dp = json.load(open(os.path.join(root, f"docs/{ind}/data/deep.json"), encoding="utf-8"))["companies"]
            rp = json.load(open(os.path.join(root, f"docs/{ind}/data/reviews.json"), encoding="utf-8"))["companies"]
            vp = json.load(open(os.path.join(root, f"config/{ind}/valuation.json"), encoding="utf-8"))["companies"]
        except (OSError, KeyError):
            continue
        for c in codes.split():
            if c not in dp:
                continue
            ex = EXTRA.get(c, [])
            d = copy.deepcopy(dp[c])
            ts = {n["title"] for n in ex}
            d["news"] = ([dict(n, impact=IMP.get(n["impact"], n["impact"])) for n in ex] + [n for n in d.get("news", []) if n["title"] not in ts])[:8]
            d["reused_from"] = ind
            D[c] = d
            r = copy.deepcopy(rp.get(c) or {})
            if r:
                r["news"] = ex + [n for n in r.get("news", []) if n["title"] not in ts]
            R[c] = r
            if c in vp:
                V[c] = copy.deepcopy(vp[c])
    return D, R, V
