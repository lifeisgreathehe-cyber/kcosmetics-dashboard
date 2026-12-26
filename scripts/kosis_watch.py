"""KOSIS 수집 감시 — 문제가 있을 때만 GitHub 이슈로 알려요(저장소 주인에게 메일·앱 알림이 가요).

매일 한 번(.github/workflows/kosis-watch.yml) 실행:
  1) 시험 조회: KOSIS에 아주 작은 표(경기선행지수 최근 몇 달)를 직접 물어봐요.
     브라우저 이름표(User-Agent)와 update.py 이름표로 각각 물어봐서, 한쪽만 막히는지도 알 수 있어요.
  2) 실행 기록 읽기: KOSIS를 쓰는 워크플로(update-data·update-travel·apparel-signals·update-trends)의
     최근 3일치 로그를 읽어요. 이 워크플로들은 KOSIS가 실패해도 '성공'으로 끝나게 되어 있어서
     (continue-on-error, `|| true`) 실행 결과 색깔만으로는 문제를 알 수 없어요.
  3) 판정
     - 키 문제(인증키 누락·만료, 호출 건수·행 수·사용자 제한) → 바로 이슈 '키 문제: 새 키 신청 필요'
     - 접속 실패(응답 없음·시간 초과)가 3일 연속 → 이슈 '3일 넘게 접속 실패(키 문제 아님)'
       하루이틀 끊기는 것은 KOSIS 서버 쪽 일시 장애가 흔해서 알리지 않아요.
     - 정상으로 돌아오면 열려 있던 이슈를 닫아요.
     - 통계표 없음·필수 변수 누락 같은 '설정' 오류는 키와 무관해서 요약에만 적어요.

보안: 키나 키가 든 주소는 어디에도 출력하지 않아요. KOSIS 응답 문구도 키 문자열을 *** 로 가린 뒤에만 적어요.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile

REPO = os.environ.get("GITHUB_REPOSITORY", "lifeisgreathehe-cyber/kcosmetics-dashboard")
KEY = os.environ.get("KOSIS_API_KEY", "")
OWNER = REPO.split("/")[0]
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(dt.timezone.utc)
DAYS = 3                      # 접속 실패가 이만큼 연속이면 알림
WORKFLOWS = ["update-data.yml", "update-travel.yml", "apparel-signals.yml", "update-trends.yml"]
TITLE_KEY = "[KOSIS 점검] 키 문제: 새 키 신청 필요"
TITLE_NET = "[KOSIS 점검] 3일 넘게 접속 실패 (키 문제 아님)"
PREFIX = "[KOSIS 점검]"

KOSIS = "https://kosis.kr/openapi/Param/statisticsParameterData.do"
UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
UA_UPDATE = "kcosmetics-dashboard/1.0"      # scripts/update.py 가 쓰는 이름표
# KOSIS 오류 코드: 10 인증키 누락, 11 인증키 기간 만료, 40 호출 가능 건수 제한, 41 호출 가능 행 수 제한, 42 사용자별 이용 제한
KEY_CODES = {"10", "11", "40", "41", "42"}
KEY_WORDS = ("인증", "만료", "이용 제한", "이용제한", "건수 제한", "건수제한")


def mask(s) -> str:
    s = str(s)
    return s.replace(KEY, "***") if KEY else s


def log(*a):
    print("[kosis-watch]", *(mask(x) for x in a), flush=True)


def is_key_err(code: str, msg: str) -> bool:
    return code in KEY_CODES or any(w in msg for w in KEY_WORDS)


# ------------------------------------------------------------------ 1) 시험 조회
def probe(ua: str) -> dict:
    """{'kind': ok|key|other|net|nokey, 'code', 'msg'}"""
    if not KEY:
        return {"kind": "nokey", "code": "", "msg": "KOSIS_API_KEY 시크릿이 비어 있어요"}
    m = NOW.astimezone(KST)
    start = (m.replace(day=1) - dt.timedelta(days=150)).strftime("%Y%m")
    p = {"method": "getList", "apiKey": KEY, "format": "json", "jsonVD": "Y", "orgId": "101", "tblId": "DT_1C8015",
         "itmId": "T1", "objL1": "A03", "prdSe": "M", "startPrdDe": start, "endPrdDe": m.strftime("%Y%m")}
    url = KOSIS + "?" + urllib.parse.urlencode(p)
    last = ""
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=40) as r:
                txt = r.read().decode("utf-8", "replace")
            try:
                rows = json.loads(txt)
            except json.JSONDecodeError:
                return {"kind": "other", "code": "", "msg": "JSON이 아닌 응답: " + mask(txt[:120])}
            if isinstance(rows, list):
                return {"kind": "ok", "code": "", "msg": f"{len(rows)}행 받음"}
            code, msg = str(rows.get("err", "")), mask(rows.get("errMsg", ""))
            if code == "30":            # 조회 결과 없음 = 키는 정상
                return {"kind": "ok", "code": code, "msg": msg}
            return {"kind": "key" if is_key_err(code, msg) else "other", "code": code, "msg": msg}
        except Exception as e:  # noqa: BLE001 — 오류문에 주소가 섞일 수 있어 종류만 남김
            last = type(e).__name__
            time.sleep(10 * (i + 1))
    return {"kind": "net", "code": "", "msg": f"응답 없음 ({last}, 3회 시도)"}


# ------------------------------------------------------------------ 2) 실행 기록 읽기
def gh(*args: str, raw: bool = False):
    out = subprocess.run(["gh", "api", *args], capture_output=True, check=True).stdout
    return out if raw else json.loads(out or b"null")


RE_ERR = re.compile(r"KOSIS[^\n]*?\{'err': '(\d+)', 'errMsg': '([^']*)'")
RE_NET_UPD = re.compile(r"\(3/3\): https://kosis\.kr")                     # update.py: 같은 표 3번 다 실패
RE_NET_TR = re.compile(r"KOSIS (?:장기 )?실패 .*(urlopen error|timed out|Timeout|Errno|Connection|Remote|URLError)")
RE_STEP_TIMEOUT = re.compile(r"The action '[^']*KOSIS[^']*' has timed out")


def scan_logs() -> tuple[list[dict], dict]:
    """최근 DAYS일 실행별 결과 목록과 날짜(KST)별 접속 실패 수."""
    since = NOW - dt.timedelta(days=DAYS, hours=2)
    runs, net_by_day = [], {}
    for wf in WORKFLOWS:
        try:
            data = gh(f"repos/{REPO}/actions/workflows/{wf}/runs?per_page=30&status=completed")
        except subprocess.CalledProcessError:
            log("실행 목록 못 읽음:", wf)
            continue
        for r in data.get("workflow_runs", []):
            t = dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
            if t < since or r.get("conclusion") == "skipped":
                continue
            try:
                z = zipfile.ZipFile(io.BytesIO(gh(f"repos/{REPO}/actions/runs/{r['id']}/logs", raw=True)))
            except Exception:  # noqa: BLE001
                log("로그 못 읽음:", wf, r["id"])
                continue
            text = "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".txt"))
            key_errs, other_errs = [], []
            for code, msg in RE_ERR.findall(text):
                (key_errs if is_key_err(code, msg) else other_errs).append(f"{code} {mask(msg)}")
            net = len(RE_NET_UPD.findall(text)) + len(RE_NET_TR.findall(text)) + len(RE_STEP_TIMEOUT.findall(text))
            day = t.astimezone(KST).date().isoformat()
            if net:
                net_by_day[day] = net_by_day.get(day, 0) + net
            runs.append({"wf": wf, "id": r["id"], "day": day, "time": t.astimezone(KST).strftime("%m/%d %H:%M"),
                         "url": r["html_url"], "net": net, "key": sorted(set(key_errs)), "other": sorted(set(other_errs))})
    return runs, net_by_day


def net_streak(net_by_day: dict, probe_net: bool) -> int:
    today = NOW.astimezone(KST).date()
    bad = set(net_by_day)
    if probe_net:
        bad.add(today.isoformat())
    n, d = 0, today
    while d.isoformat() in bad:
        n, d = n + 1, d - dt.timedelta(days=1)
    return n


# ------------------------------------------------------------------ 3) 이슈로 알리기
def open_issues() -> dict:
    try:
        lst = gh(f"repos/{REPO}/issues?state=open&per_page=100")
    except subprocess.CalledProcessError:
        return {}
    return {i["title"]: i["number"] for i in lst if i["title"].startswith(PREFIX) and "pull_request" not in i}


def upsert(title: str, body: str, existing: dict):
    if os.getenv("DRY_RUN"):
        log("(시험 실행) 이슈 열기/갱신 생략:", title)
        return
    if title in existing:        # 본문만 조용히 갱신(매일 메일이 가지 않게)
        gh("-X", "PATCH", f"repos/{REPO}/issues/{existing[title]}", "-f", f"body={body}")
        log("이슈 갱신:", existing[title])
    else:
        n = gh("-X", "POST", f"repos/{REPO}/issues", "-f", f"title={title}", "-f", f"body={body}")["number"]
        log("이슈 새로 열림:", n)


def close(title: str, existing: dict, note: str):
    if os.getenv("DRY_RUN"):
        return
    if title in existing:
        n = existing[title]
        gh("-X", "POST", f"repos/{REPO}/issues/{n}/comments", "-f", f"body={note}")
        gh("-X", "PATCH", f"repos/{REPO}/issues/{n}", "-f", "state=closed")
        log("이슈 닫음:", n)


def run_table(runs: list[dict]) -> str:
    rows = ["| 실행(KST) | 워크플로 | 접속 실패 | 키 오류 | 설정 오류 |", "|---|---|---|---|---|"]
    for r in sorted(runs, key=lambda x: x["time"], reverse=True):
        rows.append(f"| [{r['time']}]({r['url']}) | {r['wf']} | {r['net']} | {', '.join(r['key']) or '-'} | "
                    f"{', '.join(r['other'])[:120] or '-'} |")
    return "\n".join(rows)


def main():
    pb, pu = probe(UA_BROWSER), probe(UA_UPDATE)
    log("시험 조회(브라우저 이름표):", pb["kind"], pb["code"], pb["msg"])
    log("시험 조회(update.py 이름표):", pu["kind"], pu["code"], pu["msg"])
    runs, net_by_day = scan_logs()
    log_key = sorted({e for r in runs for e in r["key"]})
    key_bad = pb["kind"] in ("key", "nokey") or pu["kind"] in ("key", "nokey") or bool(log_key)
    probe_net = pb["kind"] == "net" or pu["kind"] == "net"
    streak = net_streak(net_by_day, probe_net)
    now_kst = NOW.astimezone(KST).strftime("%Y-%m-%d %H:%M")
    probes = (f"- 시험 조회(브라우저 이름표): **{pb['kind']}** {pb['code']} {pb['msg']}\n"
              f"- 시험 조회(update.py 이름표): **{pu['kind']}** {pu['code']} {pu['msg']}\n")
    table = run_table(runs)
    summary = (f"## KOSIS 수집 점검 ({now_kst} KST)\n\n{probes}- 키 오류: {', '.join(log_key) or '없음'}\n"
               f"- 접속 실패 연속 일수: {streak}일 (날짜별 실패 수: {json.dumps(net_by_day, ensure_ascii=False)})\n\n{table}\n")
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary)

    existing = open_issues()
    secrets = f"https://github.com/{REPO}/settings/secrets/actions"
    if key_bad:
        reason = "; ".join(filter(None, [f"{p['code']} {p['msg']}" for p in (pb, pu) if p["kind"] in ("key", "nokey")]
                                  + log_key))
        upsert(TITLE_KEY, (
            f"@{OWNER} KOSIS가 **키 문제**로 통계를 주지 않아요. 새 키가 필요해요.\n\n"
            f"- KOSIS가 보낸 오류: {reason}\n- 확인 시각: {now_kst} KST\n\n"
            "**할 일**\n1. KOSIS 공유서비스 Q&A 게시판에 키 재발급을 요청해요: "
            "https://kosis.kr/openapi/community/community_02List.do\n"
            f"2. 새 키를 받으면 저장소 Secrets의 `KOSIS_API_KEY`를 새 값으로 바꿔요: {secrets}\n"
            "3. 다음 날 점검에서 정상이면 이 이슈는 자동으로 닫혀요.\n\n"
            "_키 값은 이 이슈나 채팅에 붙여 넣지 마세요._\n\n" + probes + "\n" + table), existing)
    else:
        close(TITLE_KEY, existing, f"{now_kst} KST 점검에서 키가 정상으로 확인돼서 닫아요.")

    if streak >= DAYS and not key_bad:
        hint = ""
        if pb["kind"] == "ok" and pu["kind"] == "net":
            hint = ("\n브라우저 이름표로는 답이 오고 update.py 이름표로는 답이 없어요. KOSIS가 프로그램 이름표를 "
                    "막는 것으로 보여요. update.py의 User-Agent를 브라우저 이름표로 바꾸면 풀릴 가능성이 높아요.\n")
        upsert(TITLE_NET, (
            f"@{OWNER} KOSIS 수집이 **{streak}일째 접속 실패**하고 있어요. 키 오류 문구는 없어서 **키 문제는 아니에요** "
            "(새 키를 신청해도 해결되지 않아요).\n\n"
            f"- 확인 시각: {now_kst} KST\n- 이미 받아 둔 숫자는 대시보드에 그대로 남아 있어요.\n{hint}\n"
            + probes + "\n" + table), existing)
    elif streak == 0:
        close(TITLE_NET, existing, f"{now_kst} KST 점검에서 접속이 정상으로 돌아와서 닫아요.")


if __name__ == "__main__":
    main()
