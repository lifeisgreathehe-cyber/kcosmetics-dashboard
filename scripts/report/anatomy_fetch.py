"""과거 10년 사업보고서 본문을 OpenDART에서 받아 표만 뽑아 둔다 — GitHub Actions(update-anatomy.yml)에서 실행.

넥센타이어 AI 리포트는 '각 연도 사업보고서'에서 공장별 생산능력·가동률, 매출평균가격(ASP), 지역별 매출,
판관비 내역을 10년치로 모았다. 한 해 보고서에는 3개 연도가 있지만 공장·지역 구성이 바뀌므로 해마다 받는다.

  · 회사마다 2016년 이후 사업보고서 목록(list.json) → 아직 안 읽은 해만 document.xml 내려받기
  · 'II. 사업의 내용'은 anatomy.parse(), 연결재무제표 주석은 anatomy.parse_notes()로 읽어 숫자만 저장
  · 원문은 저장하지 않는다(용량). 결과: raw/anat/<코드>.json {"years": {fy: {...}}, "checked": 날짜}
  · 시가총액 큰 회사부터, 한 번에 --max-calls(기본 5000) 호출·--minutes(기본 150분)까지. 다 읽은 회사는 30일 뒤 새 사업보고서만 확인.
키: 환경변수 DART_API_KEY. URL·키는 로그에 찍지 않는다(11/29 사고 재발 방지)."""
import datetime as dt, io, json, os, re, sys, time, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_dart as CD  # noqa: E402
import anatomy as A        # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "raw/anat"
TODAY = dt.date.today()
FIRST = 2016
ARGV = sys.argv[1:]


def arg(n, d=None):
    return ARGV[ARGV.index(n) + 1] if n in ARGV and ARGV.index(n) + 1 < len(ARGV) else d


def log(*a):
    print("[anatomy]", *a, flush=True)


def doc_text(key, rcept):
    body = CD.get("document.xml", {"crtfc_key": key, "rcept_no": rcept}, raw=True)
    if not body or body[:2] != b"PK":
        return ""
    z = zipfile.ZipFile(io.BytesIO(body))
    names = sorted(z.namelist(), key=lambda nm: z.getinfo(nm).file_size, reverse=True)
    raw = z.read(names[0])
    x = raw.decode("utf-8", errors="ignore")
    if "사업" not in x:
        x = raw.decode("euc-kr", errors="ignore")
    return CD._xml_to_text(x)


def annual_list(key, corp):
    j = CD.get("list.json", {"crtfc_key": key, "corp_code": corp, "bgn_de": f"{FIRST + 1}0101",
                             "end_de": TODAY.strftime("%Y%m%d"), "pblntf_ty": "A", "page_count": 100})
    out = {}
    for i in (j or {}).get("list", []):
        nm = i["report_nm"].strip()
        if not ("사업보고서" in nm and not nm.startswith("[첨부")):
            continue
        m = re.search(r"\((\d{4})\.(\d{2})\)", nm)
        if not m:
            continue
        fy = int(m.group(1)) if int(m.group(2)) >= 6 else int(m.group(1)) - 1
        # 정정 보고서가 있으면 최신 접수본
        if fy not in out or i["rcept_dt"] > out[fy]["rcept_dt"]:
            out[fy] = {"rcept_no": i["rcept_no"], "rcept_dt": i["rcept_dt"], "nm": nm}
    return out


API_KEEP = {
    # 타법인출자현황: 법인명, 기말 지분율·장부가, 최근 사업연도 피투자회사 총자산·당기순손익
    "otrCprInvstmntSttus": ("inv_prm", "invstmnt_purps", "trmend_blce_qota_rt", "trmend_blce_acntbk_amount",
                            "recent_bsns_year_fnnr_sttus_tot_assets", "recent_bsns_year_fnnr_sttus_thstrm_ntpf"),
    # 회사채·기업어음·단기사채 미상환 잔액(잔여 만기별)
    "cprndNrdmpBlce": None, "entrprsBilScritsNrdmpBlce": None, "srtpdPsndbtNrdmpBlce": None,
}


def api_extra(key, corp, fy):
    """정형 공시 API — 사업보고서(11011) 기준. 해외 법인 손익·사채 만기를 주석 없이도 얻는다."""
    out = {"fy": fy}
    for ep, keep in API_KEEP.items():
        j = CD.get(ep + ".json", {"crtfc_key": key, "corp_code": corp, "bsns_year": str(fy), "reprt_code": "11011"})
        rows = (j or {}).get("list") or []
        if not rows:
            continue
        if keep:
            rows = [{k: r.get(k) for k in keep} for r in rows]
        else:
            rows = [{k: v for k, v in r.items() if k not in ("rcept_no", "corp_cls", "corp_code", "corp_name")} for r in rows]
        out[ep] = rows[:80]
    return out


def order(cos):
    try:
        val = {}
        for p in ROOT.glob("docs/*/data/valuation.json"):
            j = json.load(open(p, encoding="utf-8"))
            for c, v in (j.get("companies") or j).items() if isinstance(j, dict) else []:
                if isinstance(v, dict) and v.get("mcap"):
                    val[c] = v["mcap"]
        return sorted(cos, key=lambda c: -(val.get(c["code"]) or 0))
    except Exception:  # noqa: BLE001
        return cos


def main():
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        log("DART_API_KEY 없음"); return 1
    OUT.mkdir(parents=True, exist_ok=True)
    cos = order(CD.companies())
    max_calls = int(arg("--max-calls", 5000)); t_end = time.time() + 60 * int(arg("--minutes", 150))
    codes = CD.corp_codes(key)
    done = 0
    for c in cos:
        if time.time() > t_end or CD.CALLS > max_calls:
            break
        corp = codes.get(c["code"])
        if not corp:
            continue
        p = OUT / f"{c['code']}.json"
        rec = json.load(open(p, encoding="utf-8")) if p.exists() else {"code": c["code"], "years": {}}
        if rec.get("checked") and (TODAY - dt.date.fromisoformat(rec["checked"])).days < 30 and "--force" not in ARGV:
            continue
        try:
            lst = annual_list(key, corp)
            changed = False
            for fy in sorted(lst, reverse=True):
                if str(fy) in rec["years"] and rec["years"][str(fy)].get("rcept_no") == lst[fy]["rcept_no"]:
                    continue
                if time.time() > t_end or CD.CALLS > max_calls:
                    break
                t = doc_text(key, lst[fy]["rcept_no"])
                if not t:
                    continue
                biz = CD._sec(t, r"II\.\s*사업의\s*내용", r"\n\s*III\.\s*재무에\s*관한\s*사항", 60000)
                pr = A.parse(biz, fy)
                ni = max(t.rfind("연결재무제표 주석"), t.rfind("재무제표 주석"))
                if ni > 0:
                    pr.update(A.parse_notes(t[ni: ni + 600000], fy))
                pr["rcept_no"] = lst[fy]["rcept_no"]
                pr["src"] = {"nm": lst[fy]["nm"], "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={lst[fy]['rcept_no']}", "fy": fy}
                for k in ("capacity", "production"):
                    if k in pr:
                        pr[k].pop("_rows", None)
                rec["years"][str(fy)] = pr
                changed = True
            if lst and (changed or not rec.get("api")) and time.time() < t_end and CD.CALLS < max_calls:
                try:
                    rec["api"] = api_extra(key, corp, max(lst))
                except CD.LimitExceeded:
                    raise
                except Exception as e:  # noqa: BLE001
                    log("API 실패", c["code"], type(e).__name__)
            if all(str(fy) in rec["years"] for fy in lst):
                rec["checked"] = TODAY.isoformat()
            json.dump(rec, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            done += 1
            log(c["code"], c.get("name", ""), f"{len(rec['years'])}개 연도", "갱신" if changed else "")
        except CD.LimitExceeded:
            log("DART 일일 한도 — 내일 이어서"); break
        except Exception as e:  # noqa: BLE001
            log("실패", c["code"], type(e).__name__)
    log(f"{done}개사, DART 호출 {CD.CALLS}회")
    return 0


if __name__ == "__main__":
    sys.exit(main())
