"""Claude PR 자동 병합 (scripts/automerge/automerge.py)

.github/workflows/automerge-claude.yml 이 10분마다 실행한다.
대상: 이 저장소 안의 claude/ 로 시작하는 브랜치 → main 으로 올라온 열린 PR.

병합 조건 (하나라도 어긋나거나 확인이 불확실하면 그 PR은 병합하지 않음 = fail-closed)
  1. 포크가 아닌 같은 저장소 브랜치, 이름이 claude/ 로 시작, 대상이 main, draft 아님
  2. 설치일(AUTOMERGE_SINCE) 이후 열린 PR, 또는 'automerge' 라벨이 붙은 PR
  3. 'do-not-merge' / '보류' 라벨 없음, 제목이 WIP/[보류] 로 시작하지 않음
  4. 마지막 커밋 뒤 QUIET_MIN 분 지남 (스레드가 아직 커밋 중일 때 병합하지 않도록)
  5. 체크 실패·진행 중 없음
  6. 보호 경로(.github/, scripts/automerge/)를 바꾸지 않음 → 바꾸면 사람이 직접 병합
  7. 키·비밀값 노출 검사 통과. 저장소가 공개라서 '최종 결과'만이 아니라
     PR 이 main 에 새로 들여오는 모든 커밋의 모든 파일 버전(중간에 넣었다 지운 것 포함)과
     커밋 메시지·PR 제목까지 전부 검사한다.
  8. 충돌:
     - 없으면 GitHub API 로 병합 (검사한 sha 와 다르면 GitHub 가 거부)
     - 충돌 파일이 전부 '자동 생성 데이터'(docs/**.json, raw/**.json|csv)뿐이면
       그 파일만 main 쪽 내용을 쓰고 병합 커밋을 만들어 main 에 올린다
       (데이터는 병합 뒤 정기 갱신 때 새 코드로 다시 계산됨). 이 결과물도 다시 같은 검사를 거친다.
     - 코드 충돌은 손대지 않고 PR 에 한 번 알린다 (매일 Claude 정리 작업이 main 을 받아 푼다).

보안 원칙
  * PR 코드는 절대 실행하지 않는다. git 으로 내용을 '글자'로만 읽는다 (git 은 저장소 안 설정·훅을 실행하지 않음).
  * 비밀값·찾은 문자열은 로그·댓글 어디에도 찍지 않는다. 파일 이름, 줄 번호, 규칙 이름만 남긴다.
  * 저장소 Secret 3종이 하나라도 안 읽히면 그 회차는 아무것도 병합하지 않는다.
  * 검사 중 오류가 나면 그 PR은 병합하지 않는다.

GITHUB_TOKEN 으로 병합하면 main push 로 시작되는 워크플로가 자동으로 돌지 않으므로,
바뀐 파일이 paths 에 걸리는 main push 워크플로를 workflow_dispatch 로 대신 실행한다.
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
REPO = os.environ.get("GITHUB_REPOSITORY", "lifeisgreathehe-cyber/kcosmetics-dashboard")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
DRY = os.environ.get("DRY_RUN", "") == "1"
ONLY_PR = os.environ.get("ONLY_PR", "").strip()
ONLY_BRANCH = os.environ.get("ONLY_BRANCH", "").strip()  # push 로 시작했을 때 그 브랜치의 PR 만
MANUAL = os.environ.get("GITHUB_EVENT_NAME", "") == "workflow_dispatch"  # 사람이 번호를 찍어 돌릴 때만 설치일 조건 면제
SINCE = os.environ.get("AUTOMERGE_SINCE", "2026-12-04T00:00:00Z")
QUIET_MIN = float(os.environ.get("QUIET_MIN", "5"))
REQUIRE_SECRETS = os.environ.get("REQUIRE_SECRETS", "1") == "1"
MARK = "<!-- claude-automerge -->"
FOOT = "\n\n---\n_자동 병합 워크플로 (automerge-claude.yml)_"

PROTECTED = (".github/", "scripts/automerge/")
SKIP_LABELS = {"do-not-merge", "보류", "no-automerge"}
FAIL_CONCL = {"failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale"}
# 충돌 시 main 쪽을 써도 되는 '자동 생성 데이터'
DATA_FILE = re.compile(r"^(docs/.+\.json|raw/.+\.(json|csv))$")


# ───────────────────────── GitHub API ─────────────────────────
def gh(method, path, body=None):
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + TOKEN)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = r.read()
                return json.loads(txt) if txt else {}
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            msg = e.read()[:200].decode("utf-8", "replace")
            raise RuntimeError(f"{method} {urllib.parse.urlparse(url).path} → HTTP {e.code}: {msg}")
        except urllib.error.URLError:
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def paged(path):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        items = gh("GET", f"{path}{sep}per_page=100&page={page}")
        if isinstance(items, dict):
            items = items.get("check_runs") or []
        out += items
        if len(items) < 100:
            return out
        page += 1


# ───────────────────────── git (내용을 읽기만, 실행 없음) ─────────────────────────
def auth_args():
    b64 = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    mask(b64)
    return ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {b64}"]


def git(*args, check=True, auth=False, inp=None):
    cmd = ["git", "-c", "core.hooksPath=/dev/null"] + (auth_args() if auth else []) + list(args)
    r = subprocess.run(cmd, input=inp, capture_output=True)
    if check and r.returncode != 0:
        # 명령줄(인증 헤더 포함)은 찍지 않는다. 하위 명령 이름과 git 오류만.
        raise RuntimeError(f"git {args[0]} 실패: {r.stderr.decode('utf-8', 'replace')[:300]}")
    return r


def fetch(*refspecs):
    git("fetch", "-q", "--no-tags", f"https://github.com/{REPO}.git", *refspecs, auth=True)


def mask(v):
    if v and os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{v}")


# ───────────────────────── 키 노출 검사 ─────────────────────────
SECRET_NAMES = ("DART_API_KEY", "KOSIS_API_KEY", "DATA_GO_KR_KEY")


def secret_values():
    """저장소 Secrets 실제 값(+URL 인코딩 형태). 값은 절대 출력하지 않는다. 로그 가림(mask)도 걸어 둔다."""
    vals, missing = [], []
    for name in SECRET_NAMES:
        v = (os.environ.get(name) or "").strip()
        if len(v) < 8:
            missing.append(name)
            continue
        forms = {v, urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v), urllib.parse.quote(v)}
        for f in forms:
            mask(f)
            vals.append((name, f))
    return vals, missing


PATTERNS = [
    ("개인키(PRIVATE KEY)", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("텔레그램 봇 토큰", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}")),
    ("GitHub 토큰", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API 키", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Anthropic/OpenAI 키", re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{32,}")),
    ("Slack 토큰", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("DART 키(crtfc_key=)", re.compile(r"(?i)crtfc_key[\"']?\s*[=:]\s*[\"']?[0-9a-f]{40}")),
    ("공공데이터 키(serviceKey=)", re.compile(r"(?i)servicekey[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9%+/=]{30,}")),
    ("KOSIS 키(apiKey=)", re.compile(r"(?i)\bapikey[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9%+/=]{20,}")),
    ("키움 appkey/secretkey", re.compile(r"(?i)\b(appkey|secretkey|app_secret|appsecret)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9+/=_-]{16,}[\"']")),
    ("키·토큰 값 직접 기입", re.compile(
        r"(?i)\b(api[_-]?key|secret[_-]?key|client[_-]?secret|access[_-]?token|bot[_-]?token|auth[_-]?token|"
        r"password|passwd|crtfc_key|service[_-]?key|dart[_-]?key|kosis[_-]?key|telegram[_-]?token)\b[\"']?\s*[:=]\s*"
        r"[\"'][A-Za-z0-9+/=_%-]{16,}[\"']")),
]

# 키처럼 보이지만 키가 아닌 것 (규칙 이름, 허용할 '전체 모양'). 찾은 자리가 이 모양 안에 통째로 들어갈 때만 넘긴다.
# 넓게 풀지 말고, 오탐이 확인된 모양만 정확히 적는다.
ALLOW = [
    # quartr 실적 발표 주소: https://quartr.com/events/sk-square-co-ltd-402340-q3-2026_FRDdpMIX (회사 이름이 sk- 로 시작)
    ("Anthropic/OpenAI 키", re.compile(r"https://quartr\.com/events/sk-[a-z0-9]+(?:-[a-z0-9]+)+_[A-Za-z0-9]{4,16}(?![A-Za-z0-9_-])")),
    # 뉴스 기사 주소의 소문자 제목 슬러그: https://www.digitaltoday.co.kr/jp/view/126350/sk-square-q3-operating-profit-up-...
    # 진짜 Anthropic/OpenAI 키는 대소문자가 섞인 난수라 '소문자·숫자 단어를 하이픈으로 이은 주소 경로 한 칸'과 겹치지 않는다.
    ("Anthropic/OpenAI 키", re.compile(r"https?://[A-Za-z0-9.-]+/(?:[^\s\"'?#/]+/)*sk-[a-z0-9]+(?:-[a-z0-9]+)+(?=[/?#\"'\s]|$)")),
]


def _allowed(rule, line, m):
    for name, rx in ALLOW:
        if name != rule:
            continue
        for a in rx.finditer(line):
            if a.start() <= m.start() and m.end() <= a.end():
                return True
    return False


BAD_FILES = re.compile(
    r"(?i)(^|/)(\.env(\..*)?|.*\.pem|.*\.p12|.*\.pfx|.*\.key|id_rsa.*|id_ed25519.*|dart_key.*|.*_key\.txt|"
    r".*token.*\.txt|credentials.*\.json|secrets?\.(json|ya?ml|txt|ini)|.*\.kdbx)$")


def scan_text(text, secrets):
    hits = []
    for i, line in enumerate(text.splitlines(), start=1):
        for name, val in secrets:
            if val in line:
                hits.append((i, f"저장소 Secret 값 {name}"))
        for name, rx in PATTERNS:
            if any(not _allowed(name, line, m) for m in rx.finditer(line)):
                hits.append((i, name))
    return hits


def new_objects(base, tip):
    """base 에 없고 tip 에만 있는 모든 파일 버전 [(blob sha, 경로)] — 중간 커밋 버전 포함."""
    out = git("rev-list", "--objects", f"{base}..{tip}").stdout.decode("utf-8", "replace").splitlines()
    cand = [l.split(" ", 1) for l in out if " " in l]
    if not cand:
        return []
    types = git("cat-file", "--batch-check=%(objecttype)", inp="\n".join(s for s, _ in cand).encode()).stdout.decode().split()
    if len(types) != len(cand):
        raise RuntimeError("개체 종류 확인 개수 불일치")
    return [(s, p) for (s, p), t in zip(cand, types) if t == "blob"]


def read_blobs(shas):
    """git cat-file --batch 로 여러 blob 을 한 번에 읽는다."""
    r = git("cat-file", "--batch", inp=("\n".join(shas) + "\n").encode()).stdout
    out, pos = {}, 0
    for s in shas:
        nl = r.index(b"\n", pos)
        head = r[pos:nl].decode().split()
        if len(head) != 3 or head[1] != "blob":
            raise RuntimeError("blob 읽기 실패")
        size = int(head[2])
        out[s] = r[nl + 1: nl + 1 + size]
        pos = nl + 1 + size + 1
    if len(out) != len(shas):
        raise RuntimeError("blob 개수 불일치")
    return out


def scan_range(base, tip, secrets, extra_texts=()):
    """base..tip 이 새로 들여오는 모든 것 검사. (findings, 건드린 경로 집합, 검사한 버전 수)"""
    objs = new_objects(base, tip)
    findings, all_paths = [], {p for _, p in objs}
    for i in range(0, len(objs), 500):
        chunk = objs[i:i + 500]
        data = read_blobs([s for s, _ in chunk])
        for s, p in chunk:
            for no, rule in scan_text(data[s].decode("utf-8", "replace"), secrets):
                findings.append((p, no, rule))
    for p in all_paths:
        if BAD_FILES.search(p):
            findings.append((p, 0, "비밀 파일 이름(.env·키 파일 등)"))
    msgs = git("log", "--format=%B%n%an %ae%n%cn %ce", f"{base}..{tip}").stdout.decode("utf-8", "replace")
    for no, rule in scan_text(msgs, secrets):
        findings.append(("(커밋 메시지)", no, rule))
    for label, t in extra_texts:
        for no, rule in scan_text(t or "", secrets):
            findings.append((label, no, rule))
    # 보호 경로 판정·후속 워크플로 판단용 '바뀌는 경로' = main 에 실제로 반영될 순변경
    # (중간 버전은 실행되지 않으므로 위의 키 검사만 받는다)
    net = git("diff", "--name-only", f"{base}...{tip}").stdout.decode("utf-8", "replace")
    paths = {c for c in net.split("\n") if c}
    return sorted(set(findings)), paths, len(objs)


# ───────────────────────── main push 워크플로 대신 실행 ─────────────────────────
def glob_match(path, pat):
    rx, i = "", 0
    while i < len(pat):
        if pat[i:i + 3] == "**/":
            rx += "(?:.*/)?"; i += 3
        elif pat[i:i + 2] == "**":
            rx += ".*"; i += 2
        elif pat[i] == "*":
            rx += "[^/]*"; i += 1
        elif pat[i] == "?":
            rx += "[^/]"; i += 1
        else:
            rx += re.escape(pat[i]); i += 1
    return re.fullmatch(rx, path) is not None


def push_workflows_for(changed):
    try:
        import yaml
    except ImportError:
        print("  (PyYAML 없음: main push 워크플로 대신 실행 생략)")
        return []
    hits, wdir = [], ".github/workflows"
    for fn in sorted(os.listdir(wdir)) if os.path.isdir(wdir) else []:
        if not fn.endswith((".yml", ".yaml")) or fn.startswith("automerge"):
            continue
        try:
            d = yaml.safe_load(open(os.path.join(wdir, fn), encoding="utf-8"))
        except Exception:
            print(f"  (워크플로 {fn} 읽기 실패, 대신 실행 판단 생략)")
            continue
        on = d.get(True, d.get("on")) or {}
        if not isinstance(on, dict) or "push" not in on or "workflow_dispatch" not in on:
            continue
        push = on.get("push") or {}
        branches = push.get("branches")
        if branches and not any(glob_match("main", b) for b in branches):
            continue
        paths, ignore = push.get("paths"), push.get("paths-ignore")
        rel = [c for c in changed if not (ignore and any(glob_match(c, p) for p in ignore))]
        if paths:
            rel = [c for c in rel if any(glob_match(c, p) for p in paths)]
        if rel:
            hits.append(fn)
    return hits


def dispatch_after_merge(changed):
    for wf in push_workflows_for(changed):
        try:
            gh("POST", f"/repos/{REPO}/actions/workflows/{wf}/dispatches", {"ref": "main"})
            print(f"    → main push 워크플로 {wf} 실행 요청")
        except RuntimeError as e:
            print(f"    → {wf} 실행 요청 실패: {e}")


# ───────────────────────── PR 판단 ─────────────────────────
def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def comment(num, sha, kind, text):
    """같은 커밋·같은 종류 알림은 한 번만."""
    key = f"{kind}:{sha[:12]}"
    if DRY:
        return
    for c in paged(f"/repos/{REPO}/issues/{num}/comments"):
        if MARK in (c.get("body") or "") and key in c["body"]:
            return
    gh("POST", f"/repos/{REPO}/issues/{num}/comments", {"body": f"{MARK} <!-- {key} -->\n{text}\n\n(검사한 커밋 `{sha[:12]}`){FOOT}"})


def checks_state(sha):
    failed, pending = [], []
    for r in paged(f"/repos/{REPO}/commits/{sha}/check-runs"):
        if r.get("name", "").startswith("automerge"):
            continue
        if r.get("status") != "completed":
            pending.append(r.get("name"))
        elif r.get("conclusion") in FAIL_CONCL:
            failed.append(r.get("name"))
    for s in gh("GET", f"/repos/{REPO}/commits/{sha}/status").get("statuses", []):
        if s.get("state") in ("failure", "error"):
            failed.append(s.get("context"))
        elif s.get("state") == "pending":
            pending.append(s.get("context"))
    return failed, pending


def report_findings(num, sha, findings, tag):
    lines = "\n".join(f"- `{n}`" + (f" {no}번째 줄" if no else "") + f": {rule}" for n, no, rule in findings[:50])
    comment(num, sha, "secret", "🚫 키·비밀값 노출 의심이 있어 자동 병합을 멈췄습니다. (값은 보안상 표시하지 않습니다)\n\n" + lines +
            "\n\n중간 커밋에 들어갔다 지워진 경우도 공개 저장소 이력에 남으므로 막습니다. 해당 커밋을 이력에서 빼거나(새 브랜치로 다시 만들기) "
            "직접 확인해 주세요. 이미 GitHub에 올라간 키는 새로 발급받아 바꾸는 것이 안전합니다.")
    print(f"{tag} 중단: 노출 의심 {len(findings)}건")
    for n, no, rule in findings[:50]:
        print(f"    {n}:{no} {rule}")


def handle(pr, secrets):
    num, head = pr["number"], pr["head"]
    tag = f"#{num} [{head['ref']}]"
    labels = {l["name"] for l in pr.get("labels", [])}

    if (head.get("repo") or {}).get("full_name") != REPO:
        return print(f"{tag} 건너뜀: 포크 PR")
    if not head["ref"].startswith("claude/"):
        return print(f"{tag} 건너뜀: claude/ 브랜치 아님")
    if pr["base"]["ref"] != "main":
        return print(f"{tag} 건너뜀: 대상이 main 아님")
    if pr.get("draft"):
        return print(f"{tag} 건너뜀: draft")
    if labels & SKIP_LABELS:
        return print(f"{tag} 건너뜀: 보류 라벨")
    if re.match(r"(?i)^\s*(\[?wip\]?|\[보류\])", pr.get("title", "")):
        return print(f"{tag} 건너뜀: 제목이 WIP/보류")
    if iso(pr["created_at"]) < iso(SINCE) and "automerge" not in labels and not (MANUAL and ONLY_PR == str(num)):
        return print(f"{tag} 건너뜀: 자동 병합 설치 전 PR ('automerge' 라벨을 붙이면 대상이 됨)")

    sha = head["sha"]
    commit = gh("GET", f"/repos/{REPO}/commits/{sha}")
    age = (datetime.now(timezone.utc) - iso(commit["commit"]["committer"]["date"])).total_seconds() / 60
    if age < QUIET_MIN:
        return print(f"{tag} 대기: 마지막 커밋 {age:.0f}분 전 (조용한 시간 {QUIET_MIN:.0f}분)")

    full = pr
    for _ in range(4):
        full = gh("GET", f"/repos/{REPO}/pulls/{num}")
        if full.get("mergeable") is not None:
            break
        time.sleep(5)
    if full["head"]["sha"] != sha or full["state"] != "open":
        return print(f"{tag} 대기: 확인 중 PR 이 바뀜")
    if full.get("mergeable") is None:
        return print(f"{tag} 대기: GitHub 가 아직 충돌 여부 계산 중")

    failed, pending = checks_state(sha)
    if failed:
        return print(f"{tag} 건너뜀: 실패한 체크 {failed}")
    if pending:
        return print(f"{tag} 대기: 진행 중인 체크 {pending}")

    # 내용 받아오기 (PR 브랜치 이름이 아니라 검사할 그 sha 를 정확히)
    fetch("+refs/heads/main:refs/remotes/am/main", f"+refs/pull/{num}/head:refs/remotes/am/pr{num}")
    got = git("rev-parse", f"refs/remotes/am/pr{num}").stdout.decode().strip()
    if got != sha:
        return print(f"{tag} 대기: 받아온 커밋이 PR 머리와 다름")
    base = "refs/remotes/am/main"

    findings, paths, nobj = scan_range(base, sha, secrets, [("(PR 제목)", full.get("title", ""))])
    prot = sorted(p for p in paths if p.startswith(PROTECTED))
    if prot:
        comment(num, sha, "protected", "⏸️ 워크플로(.github/) 또는 자동 병합 스크립트를 바꾸는 PR이라 보안상 자동 병합하지 않습니다. "
                "직접 확인 후 병합해 주세요.\n\n" + "\n".join(f"- `{p}`" for p in prot[:30]))
        return print(f"{tag} 건너뜀: 보호 경로 변경 {len(prot)}개 (사람이 병합)")
    if findings:
        return report_findings(num, sha, findings, tag)
    print(f"{tag} 키 검사 통과: 새 파일 버전 {nobj}개 + 커밋 메시지")

    if full["mergeable"]:
        return api_merge(pr, sha, tag, paths)
    return resolve_data_conflicts(pr, sha, base, secrets, tag)


def api_merge(pr, sha, tag, paths):
    num, ref = pr["number"], pr["head"]["ref"]
    if DRY:
        return print(f"{tag} (시험 실행) 충돌 없음, 병합 조건 모두 통과 — 실제로는 병합하지 않음")
    try:
        gh("PUT", f"/repos/{REPO}/pulls/{num}/merge",
           {"sha": sha, "merge_method": "merge",
            "commit_title": f"Merge pull request #{num} from {REPO.split('/')[0]}/{ref}",
            "commit_message": pr.get("title", "")})
    except RuntimeError as e:
        return print(f"{tag} 병합 실패: {e}")
    print(f"{tag} ✅ 병합 완료")
    gh("POST", f"/repos/{REPO}/issues/{num}/comments",
       {"body": f"{MARK}\n✅ 충돌 없음·체크 통과·키 노출 검사 통과(커밋 이력 전체)로 자동 병합했습니다. (`{sha[:12]}`){FOOT}"})
    dispatch_after_merge(sorted(paths))


def resolve_data_conflicts(pr, sha, base, secrets, tag):
    num, ref = pr["number"], pr["head"]["ref"]
    git("checkout", "-q", "--detach", base)
    try:
        # Actions 러너에는 git 사용자 정보가 없어 merge 가 충돌 계산 전에 멈춘다 → 봇 이름을 넘김
        r = git("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "merge", "--no-ff", "--no-commit", sha, check=False)
        conflicted = [c for c in git("diff", "--name-only", "--diff-filter=U").stdout.decode("utf-8", "replace").split("\n") if c]
        if r.returncode != 0 and not conflicted:
            return print(f"{tag} 건너뜀: 병합 시도 실패(충돌 목록 없음): {r.stderr.decode('utf-8', 'replace')[:200]}")
        code = [c for c in conflicted if not DATA_FILE.match(c)]
        if code:
            comment(num, sha, "conflict", "⏸️ main 과 코드 충돌이 있어 자동 병합하지 못했습니다. 매일 정리 작업(또는 이 PR 의 스레드)이 main 을 받아 풀면 다시 검사합니다.\n\n"
                    + "\n".join(f"- `{c}`" for c in code[:30]))
            return print(f"{tag} 건너뜀: 코드 충돌 {len(code)}개 → 매일 정리 작업 대상")
        # 데이터 파일만 충돌: main 쪽(ours) 내용 사용
        for c in conflicted:
            git("checkout", "--ours", "--", c)
            if c.endswith(".json"):
                json.loads(open(c, encoding="utf-8").read() or "null")
            git("add", "--", c)
        left = [c for c in git("diff", "--name-only", "--diff-filter=U").stdout.decode().split("\n") if c]
        if left:
            return print(f"{tag} 건너뜀: 충돌 정리 실패")
        msg = (f"Merge pull request #{num} from {REPO.split('/')[0]}/{ref}\n\n{pr.get('title', '')}\n\n"
               f"자동 병합: 자동 생성 데이터 {len(conflicted)}개 충돌은 main 쪽 사용 (정기 갱신 때 다시 계산)")
        git("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-q", "-m", msg)
        # 결과물 다시 검사 (fail-closed)
        findings, paths, nobj = scan_range(base, "HEAD", secrets)
        prot = sorted(p for p in paths if p.startswith(PROTECTED))
        if prot or findings:
            if findings:
                report_findings(num, sha, findings, tag)
            return print(f"{tag} 건너뜀: 충돌 정리 결과 재검사 불통과")
        if DRY:
            return print(f"{tag} (시험 실행) 데이터 충돌 {len(conflicted)}개 main 쪽으로 정리 가능 — 올리지 않음")
        p = git("push", "-q", f"https://github.com/{REPO}.git", "HEAD:refs/heads/main", check=False, auth=True)
        if p.returncode != 0:
            return print(f"{tag} 대기: main 이 그새 바뀌어 올리지 못함 (다음 회차에 다시)")
        print(f"{tag} ✅ 데이터 충돌 {len(conflicted)}개 main 쪽으로 정리 후 병합")
        gh("POST", f"/repos/{REPO}/issues/{num}/comments", {"body":
            f"{MARK}\n✅ 키 노출 검사(커밋 이력 전체) 통과 후 병합했습니다. 자동 생성 데이터 파일 {len(conflicted)}개가 main 과 충돌해 "
            "**main 쪽 내용**을 썼습니다. 이 데이터는 다음 정기 갱신 때 새 코드로 다시 계산됩니다.\n\n"
            + "\n".join(f"- `{c}`" for c in conflicted[:30]) + FOOT})
        dispatch_after_merge(sorted(paths))
    finally:
        git("merge", "--abort", check=False)
        git("checkout", "-q", "-f", "--detach", base, check=False)


def main():
    if not TOKEN:
        sys.exit("GITHUB_TOKEN 없음")
    secrets, missing = secret_values()
    print(f"키 값 대조 {len(secrets)}종 준비 (값은 출력하지 않음), 설치 기준일 {SINCE}, 조용한 시간 {QUIET_MIN:.0f}분"
          + (" [시험 실행]" if DRY else ""))
    if missing and REQUIRE_SECRETS:
        # 실제 키 값과 대조할 수 없으면 검사가 불완전 → 이번 회차는 병합하지 않음
        sys.exit(f"Secret {missing} 을 읽지 못해 이번 회차는 병합하지 않습니다 (fail-closed)")
    if ONLY_PR:
        prs = [p for p in [gh("GET", f"/repos/{REPO}/pulls/{ONLY_PR}")] if p.get("state") == "open"]
    else:
        prs = paged(f"/repos/{REPO}/pulls?state=open&base=main&sort=created&direction=asc")
        if ONLY_BRANCH:
            prs = [p for p in prs if p["head"]["ref"] == ONLY_BRANCH]
    print(f"열린 PR {len(prs)}개")
    for pr in prs:
        try:
            handle(pr, secrets)
        except Exception as e:  # 오류 → 그 PR 은 병합하지 않음
            print(f"#{pr.get('number')} 오류로 병합하지 않음: {str(e)[:300]}")


if __name__ == "__main__":
    main()
