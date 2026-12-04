"""Claude PR 자동 병합 (scripts/automerge/automerge.py)

.github/workflows/automerge-claude.yml 이 10분마다 실행한다.
대상: 이 저장소 안의 claude/ 로 시작하는 브랜치 → main 으로 올라온 열린 PR.

병합 조건 (하나라도 어긋나면 그 PR은 이번 회차에 건너뜀)
  1. 포크가 아닌 같은 저장소 브랜치, 이름이 claude/ 로 시작, 대상이 main, draft 아님
  2. 설치일(AUTOMERGE_SINCE) 이후 열린 PR, 또는 'automerge' 라벨이 붙은 PR
  3. 'do-not-merge' / '보류' 라벨 없음, 제목이 WIP/[보류] 로 시작하지 않음
  4. 마지막 커밋 뒤 QUIET_MIN 분 지남 (스레드가 아직 커밋 중일 때 병합하지 않도록)
  5. 충돌 없음 (GitHub mergeable == true)
  6. 체크 실패·진행 중 없음
  7. 보호 경로(.github/, scripts/automerge/) 변경 없음 → 이 경우 사람이 직접 병합
  8. 키·비밀값 노출 검사 통과 (추가된 줄 전부, patch가 잘린 큰 파일은 파일 전체)

보안 원칙
  * PR 코드는 절대 실행하지 않는다. 바뀐 내용은 GitHub API로 '글자'로만 받아 검사한다.
  * 비밀값·찾은 문자열은 로그·댓글 어디에도 찍지 않는다. 파일 이름, 줄 번호, 규칙 이름만 남긴다.
  * 병합은 검사한 그 커밋(sha)으로만 한다. 검사 뒤 새 커밋이 올라오면 GitHub가 병합을 거부한다.

GITHUB_TOKEN 으로 병합하면 main push 로 시작되는 워크플로가 자동으로 돌지 않으므로,
바뀐 파일이 paths 에 걸리는 main push 워크플로를 workflow_dispatch 로 대신 실행한다.
"""
import base64
import fnmatch
import json
import os
import re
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
SINCE = os.environ.get("AUTOMERGE_SINCE", "2026-12-04T00:00:00Z")
QUIET_MIN = float(os.environ.get("QUIET_MIN", "5"))
MARK = "<!-- claude-automerge -->"

PROTECTED = [".github/", "scripts/automerge/"]
SKIP_LABELS = {"do-not-merge", "보류", "no-automerge"}
FAIL_CONCL = {"failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale"}


# ───────────────────────── GitHub API ─────────────────────────
def gh(method, path, body=None, raw=False):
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
                if raw:
                    return txt
                return json.loads(txt) if txt else {}
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            # 응답 본문만 짧게 (URL에는 토큰이 없지만 혹시 몰라 경로만 출력)
            msg = e.read()[:300].decode("utf-8", "replace")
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
        if isinstance(items, dict):  # check-runs 같은 감싼 응답
            items = items.get("check_runs") or items.get("workflow_runs") or []
        out += items
        if len(items) < 100:
            return out
        page += 1


# ───────────────────────── 키 노출 검사 ─────────────────────────
def secret_values():
    """저장소 Secrets 실제 값 (워크플로가 env 로 넘겨줌). 값 자체는 절대 출력하지 않는다."""
    vals = []
    for name in ("DART_API_KEY", "KOSIS_API_KEY", "DATA_GO_KR_KEY"):
        v = (os.environ.get(name) or "").strip()
        if len(v) >= 8:
            vals.append((name, v))
            enc = urllib.parse.quote(v, safe="")
            if enc != v:
                vals.append((name + "(URL 인코딩)", enc))
            enc2 = urllib.parse.quote_plus(v)
            if enc2 not in (v, enc):
                vals.append((name + "(URL 인코딩)", enc2))
    return vals


PATTERNS = [
    ("개인키(PRIVATE KEY)", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("텔레그램 봇 토큰", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}")),
    ("GitHub 토큰", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API 키", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Anthropic/OpenAI 키", re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{32,}")),
    ("Slack 토큰", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("DART 키(crtfc_key=)", re.compile(r"crtfc_key=[0-9a-fA-F]{40}")),
    ("공공데이터 키(serviceKey=)", re.compile(r"(?i)servicekey=[A-Za-z0-9%+/=]{30,}")),
    ("KOSIS 키(apiKey=)", re.compile(r"(?i)\bapikey=[A-Za-z0-9%+/=]{20,}")),
    ("키움 appkey/secretkey", re.compile(r"(?i)\b(appkey|secretkey|app_secret|appsecret)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9+/=_-]{16,}[\"']")),
    ("키·토큰 값 직접 기입", re.compile(
        r"(?i)\b(api[_-]?key|secret[_-]?key|client[_-]?secret|access[_-]?token|bot[_-]?token|auth[_-]?token|"
        r"password|passwd|crtfc_key|service[_-]?key|dart[_-]?key|kosis[_-]?key|telegram[_-]?token)\b[\"']?\s*[:=]\s*"
        r"[\"'][A-Za-z0-9+/=_%-]{16,}[\"']")),
]

BAD_FILES = re.compile(
    r"(?i)(^|/)(\.env(\..*)?|.*\.pem|.*\.p12|.*\.pfx|.*\.key|id_rsa.*|id_ed25519.*|dart_key.*|.*_key\.txt|"
    r".*token.*\.txt|credentials.*\.json|secrets?\.(json|ya?ml|txt|ini)|.*\.kdbx)$")


def scan_text(text, secrets, start_line=1, only_lines=None):
    """text 안의 노출 의심 (줄 번호, 규칙 이름). only_lines 가 있으면 그 줄만 본다."""
    hits = []
    for i, line in enumerate(text.splitlines(), start=start_line):
        if only_lines is not None and i not in only_lines:
            continue
        for name, val in secrets:
            if val in line:
                hits.append((i, f"저장소 Secret 값 {name}"))
        for name, rx in PATTERNS:
            if rx.search(line):
                hits.append((i, name))
    return hits


def added_lines(patch):
    """unified diff patch → {새 파일 줄 번호: 내용} (추가된 줄만)"""
    out, new_no = {}, 0
    for ln in patch.splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", ln)
        if m:
            new_no = int(m.group(1))
            continue
        if ln.startswith("+") and not ln.startswith("+++"):
            out[new_no] = ln[1:]
            new_no += 1
        elif ln.startswith("-"):
            continue
        else:
            new_no += 1
    return out


def scan_pr_files(files, secrets):
    findings = []
    for f in files:
        name, status = f["filename"], f.get("status")
        if status == "removed":
            continue
        if BAD_FILES.search(name):
            findings.append((name, 0, "비밀 파일 이름(.env·키 파일 등)"))
        patch = f.get("patch")
        if patch is not None:
            adds = added_lines(patch)
            for no, line in adds.items():
                for _, rule in scan_text(line, secrets):
                    findings.append((name, no, rule))
        elif f.get("sha"):
            # patch 가 안 오는 큰 파일·바이너리: 파일 전체를 받아 검사
            blob = gh("GET", f"/repos/{REPO}/git/blobs/{f['sha']}")
            try:
                content = base64.b64decode(blob.get("content", "")).decode("utf-8", "replace")
            except Exception:
                content = ""
            for no, rule in scan_text(content, secrets):
                findings.append((name, no, rule))
    # 같은 (파일, 줄, 규칙) 중복 제거
    return sorted(set(findings))


# ───────────────────────── main push 워크플로 대신 실행 ─────────────────────────
def glob_match(path, pat):
    rx = ""
    i = 0
    while i < len(pat):
        if pat[i:i + 3] == "**/":
            rx += "(?:.*/)?"
            i += 3
        elif pat[i:i + 2] == "**":
            rx += ".*"
            i += 2
        elif pat[i] == "*":
            rx += "[^/]*"
            i += 1
        elif pat[i] == "?":
            rx += "[^/]"
            i += 1
        else:
            rx += re.escape(pat[i])
            i += 1
    return re.fullmatch(rx, path) is not None


def push_workflows_for(changed):
    try:
        import yaml
    except ImportError:
        print("  (PyYAML 없음: main push 워크플로 대신 실행 생략)")
        return []
    hits = []
    wdir = ".github/workflows"
    for fn in sorted(os.listdir(wdir)) if os.path.isdir(wdir) else []:
        if not fn.endswith((".yml", ".yaml")) or fn.startswith("automerge"):
            continue
        try:
            d = yaml.safe_load(open(os.path.join(wdir, fn), encoding="utf-8"))
        except Exception:
            # PyYAML 이 GitHub 보다 엄격해 못 읽는 파일: 단순 텍스트로 대충 판단하지 않고 건너뜀
            print(f"  (워크플로 {fn} 읽기 실패, 대신 실행 판단 생략)")
            continue
        on = d.get(True, d.get("on")) or {}
        if not isinstance(on, dict) or "push" not in on or "workflow_dispatch" not in on:
            continue
        push = on.get("push") or {}
        branches = push.get("branches")
        if branches and not any(glob_match("main", b) for b in branches):
            continue
        paths = push.get("paths")
        ignore = push.get("paths-ignore")
        rel = [c for c in changed if not (ignore and any(glob_match(c, p) for p in ignore))]
        if paths:
            rel = [c for c in rel if any(glob_match(c, p) for p in paths)]
        if rel:
            hits.append(fn)
    return hits


# ───────────────────────── PR 판단 ─────────────────────────
def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def already_commented(num, sha):
    for c in paged(f"/repos/{REPO}/issues/{num}/comments"):
        b = c.get("body") or ""
        if MARK in b and sha[:12] in b:
            return True
    return False


def comment(num, sha, text):
    if DRY or already_commented(num, sha):
        return
    gh("POST", f"/repos/{REPO}/issues/{num}/comments",
       {"body": f"{MARK}\n{text}\n\n(검사한 커밋 `{sha[:12]}`)\n\n---\n_자동 병합 워크플로 (automerge-claude.yml)_"})


def checks_state(sha):
    runs = paged(f"/repos/{REPO}/commits/{sha}/check-runs")
    failed, pending = [], []
    for r in runs:
        if r.get("name", "").startswith("automerge"):
            continue
        if r.get("status") != "completed":
            pending.append(r.get("name"))
        elif r.get("conclusion") in FAIL_CONCL:
            failed.append(r.get("name"))
    st = gh("GET", f"/repos/{REPO}/commits/{sha}/status")
    for s in st.get("statuses", []):
        if s.get("state") in ("failure", "error"):
            failed.append(s.get("context"))
        elif s.get("state") == "pending":
            pending.append(s.get("context"))
    return failed, pending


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
    if iso(pr["created_at"]) < iso(SINCE) and "automerge" not in labels and ONLY_PR != str(num):
        return print(f"{tag} 건너뜀: 자동 병합 설치 전 PR ('automerge' 라벨을 붙이면 대상이 됨)")

    sha = head["sha"]
    commit = gh("GET", f"/repos/{REPO}/commits/{sha}")
    when = iso(commit["commit"]["committer"]["date"])
    age = (datetime.now(timezone.utc) - when).total_seconds() / 60
    if age < QUIET_MIN:
        return print(f"{tag} 대기: 마지막 커밋 {age:.0f}분 전 (조용한 시간 {QUIET_MIN:.0f}분)")

    # mergeable 은 GitHub 가 뒤에서 계산 → 비어 있으면 잠깐 기다렸다 다시 본다
    full = pr
    for _ in range(4):
        full = gh("GET", f"/repos/{REPO}/pulls/{num}")
        if full.get("mergeable") is not None:
            break
        time.sleep(5)
    if full["head"]["sha"] != sha:
        return print(f"{tag} 대기: 검사 중 새 커밋이 올라옴")
    if full.get("mergeable") is None:
        return print(f"{tag} 대기: GitHub 가 아직 충돌 여부 계산 중")
    if not full["mergeable"]:
        return print(f"{tag} 건너뜀: main 과 충돌 (스레드가 main 을 받아 풀어야 함)")

    failed, pending = checks_state(sha)
    if failed:
        return print(f"{tag} 건너뜀: 실패한 체크 {failed}")
    if pending:
        return print(f"{tag} 대기: 진행 중인 체크 {pending}")

    files = paged(f"/repos/{REPO}/pulls/{num}/files")
    if len(files) >= 3000:
        comment(num, sha, "⏸️ 바뀐 파일이 3000개 이상이라 전부 검사할 수 없어 자동 병합하지 않았습니다. 직접 확인 후 병합해 주세요.")
        return print(f"{tag} 건너뜀: 파일 3000개 이상")
    prot = sorted({f["filename"] for f in files if any(f["filename"].startswith(p) for p in PROTECTED)})
    if prot:
        comment(num, sha, "⏸️ 워크플로(.github/) 또는 자동 병합 스크립트를 바꾸는 PR이라 보안상 자동 병합하지 않습니다. "
                          "직접 확인 후 병합해 주세요.\n\n" + "\n".join(f"- `{p}`" for p in prot))
        return print(f"{tag} 건너뜀: 보호 경로 변경 {len(prot)}개 (사람이 병합)")

    findings = scan_pr_files(files, secrets)
    if findings:
        lines = "\n".join(f"- `{n}`" + (f" {no}번째 줄" if no else "") + f": {rule}" for n, no, rule in findings[:50])
        comment(num, sha, "🚫 키·비밀값 노출 의심이 있어 자동 병합을 멈췄습니다. (값은 보안상 표시하지 않습니다)\n\n" + lines +
                "\n\n해당 줄을 지우고 새 커밋을 올리면 다시 검사합니다. 이미 GitHub에 올라간 키는 새로 발급받아 바꾸는 것이 안전합니다.")
        print(f"{tag} 중단: 노출 의심 {len(findings)}건")
        for n, no, rule in findings[:50]:
            print(f"    {n}:{no} {rule}")
        return

    if DRY:
        return print(f"{tag} (시험 실행) 병합 조건 모두 통과 — 실제로는 병합하지 않음")

    try:
        gh("PUT", f"/repos/{REPO}/pulls/{num}/merge",
           {"sha": sha, "merge_method": "merge",
            "commit_title": f"Merge pull request #{num} from {REPO.split('/')[0]}/{head['ref']}",
            "commit_message": pr.get("title", "")})
    except RuntimeError as e:
        return print(f"{tag} 병합 실패: {e}")
    print(f"{tag} ✅ 병합 완료 (파일 {len(files)}개 검사, 노출 의심 0건)")
    gh("POST", f"/repos/{REPO}/issues/{num}/comments",
       {"body": f"{MARK}\n✅ 충돌 없음·체크 통과·키 노출 검사 통과(파일 {len(files)}개)로 자동 병합했습니다. (`{sha[:12]}`)"
                "\n\n---\n_자동 병합 워크플로 (automerge-claude.yml)_"})

    # GITHUB_TOKEN 병합은 main push 워크플로를 깨우지 않으므로 직접 실행
    for wf in push_workflows_for([f["filename"] for f in files]):
        try:
            gh("POST", f"/repos/{REPO}/actions/workflows/{wf}/dispatches", {"ref": "main"})
            print(f"    → main push 워크플로 {wf} 실행 요청")
        except RuntimeError as e:
            print(f"    → {wf} 실행 요청 실패: {e}")


def main():
    if not TOKEN:
        sys.exit("GITHUB_TOKEN 없음")
    secrets = secret_values()
    print(f"키 값 대조 {len(secrets)}종 준비 (값은 출력하지 않음), 설치 기준일 {SINCE}, 조용한 시간 {QUIET_MIN:.0f}분"
          + (" [시험 실행]" if DRY else ""))
    if ONLY_PR:
        prs = [gh("GET", f"/repos/{REPO}/pulls/{ONLY_PR}")]
        prs = [p for p in prs if p.get("state") == "open"]
    else:
        prs = paged(f"/repos/{REPO}/pulls?state=open&base=main&sort=created&direction=asc")
    print(f"열린 PR {len(prs)}개")
    for pr in prs:
        try:
            handle(pr, secrets)
        except Exception as e:  # 한 PR 오류가 다른 PR 을 막지 않도록
            print(f"#{pr.get('number')} 오류: {str(e)[:300]}")


if __name__ == "__main__":
    main()
