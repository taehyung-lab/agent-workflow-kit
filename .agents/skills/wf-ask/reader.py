"""요구 독자: 사용자 말이 들어올 때마다, 주 담당자가 답을 쓰기 전에 읽기 전용 독자(reader.md)를 돌리고
근거 줄이 실제 파일과 글자 그대로 맞는 사실·상황만 주 담당자 입력에 넣는다.

왜 지침이 아니라 실행 구조가 돌리는가: 독자를 부를지 주 담당자가 고르게 두면, 설명 요청으로 분류한 말이나
급한 첫 답에서 독자를 건너뛰고 가리킨 기준 판을 열지 않은 채 물었다. 같은 장면에 조사된 사실(파일:줄)만 먼저
넣어 주자 필요한 질문이 늘고 자료로 알 수 있는 질문이 줄었다. 그래서 조사는 매 말 앞에서 늘 돌고,
근거 대조는 모델이 아니라 이 코드가 한다.

  python3 .agents/skills/wf-ask/reader.py hook [claude|codex]
      사용자 말 훅(UserPromptSubmit). 키트 설치기가 Claude 는 프로젝트 .claude/settings.json 에 건다. Codex 는 사용자 전역
      hooks.json 의 항목이 입구 파일(codex_hook.py)을 부르고, 입구 파일이 신뢰한 저장소에서만 이 명령을 실행한다.
      표준 입력은 훅 JSON. 독자는 그 말을 받은 도구와 같은 도구로 돌린다(Codex 판을 재면 Codex 만 쓰게).
  python3 .agents/skills/wf-ask/reader.py gate
      쓰기 훅(Claude PreToolUse, Edit·Write·MultiEdit·NotebookEdit·Bash). 이번 말의 조사가 처음 찾은 "사용자만 정할 것"이 있으면
      사용자가 그 질문을 보기 전이므로 프로젝트 파일 쓰기와 셸 명령을 거부한다(work/ 아래 키트 기록은 쓴다). 같은 말에서 질문 창(AskUserQuestion)으로
      답을 받았거나 다음 말이 오면 막지 않는다.

처리 순서: 훅 입력 → 대화 기록에서 사용자 말과 그 뒤 보낸 글 → 독자 입력 조립(지시문·판 목록·이전 표·대화)
→ claude -p 또는 codex exec 읽기 전용(시간 상한) → 출력의 마지막 JSON → 표 모양 읽기 → 근거 대조(줄·인용·이전 표 보존) → work/ask/reader.json
→ 주 담당자 입력(additionalContext)·work/ask/gate.json(이번 말에 처음 생긴 질문). 어느 단계가 실패해도 세션을 막지 않고
실패 사실을 넣는다(늘 종료 0).
왜 쓰기를 막는가: 실측(봉인 장면 15개, Claude)에서 독자가 찾은 사용자 결정 5개를 주 담당자가 "요청이 정했다"고 보고 묻지 않은 채
같은 말에서 파일을 고쳤다. 질문을 목록으로 넣어 주는 것만으로는 쓰기 전에 묻는 순서가 지켜지지 않았다.
실행마다 독자 원문·시간·토큰을 work/ask/reader-runs/ 에 남긴다.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True  # 훅은 제품 저장소 안에서 돈다: 키트 폴더에 __pycache__ 를 남기면 사용자 변경처럼 보인다
import situations  # noqa: E402  인용 대조·이전 표 보존·질문 목록은 주 담당자의 표와 같은 규칙을 쓴다

# 비용 상한: 말 한 번마다 독자 세션이 하나 더 돈다. 차례(모델이 도구를 부르는 횟수의 묶음)와 시간을 묶어 둔다.
# 설치기가 거는 훅 제한 시간(install.sh 의 reader_hook_seconds)은 READ_SECONDS 보다 길어야 실패 사실을 넣을 수 있다.
READ_TURNS = 24
READ_SECONDS = 300
READER_MODEL = "sonnet"  # Claude: 읽기만 하는 일이라 주 담당자보다 싼 모델로 충분하고, 말마다 돌므로 비용을 고정해 둔다
# Codex 는 주 담당자 모델(훅 입력의 model)을 그대로 쓴다: 차례 상한 옵션이 없어 시간 상한만 둔다.
GUARD = "AGENT_WORKFLOW_KIT_READER"  # 독자 세션도 같은 프로젝트 설정을 읽으므로, 그 안에서 이 훅이 다시 돌지 않게 한다
# git tag·branch 는 지우기·만들기도 하므로 주지 않는다: 판 이름은 revisions() 가 독자 입력에 넣는다.
READ_TOOLS = ["Read", "Grep", "Glob", "Bash(git show:*)", "Bash(git grep:*)", "Bash(git log:*)", "Bash(git ls-tree:*)",
              "Bash(git rev-parse:*)"]
WRITE_TOOLS = ["Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent"]
WORKTREE = "worktree"  # 근거 줄의 rev 가 이 값이면 커밋이 아니라 지금 작업 트리의 파일이다
SENT_CHARS = 2000  # 보낸 글은 출처가 아니라 무엇을 물었는지 알리는 맥락이라 앞부분만 넘긴다
REVISIONS_SHOWN = 60
# 상황의 갈래(scope). 결정 출처의 종류(decided_by.kind)와 이름을 나눈다: 둘 다 kind 였을 때 독자가 갈래 칸에 '답'을 적었다
# (실측: 화면 장면 Claude). 사용자 말이 이름 댄 대상(요청) 밖의 세 갈래는 사용자가 말하지 않은 범위다: 요청 인용이나 기준 관찰은
# 그 범위를 정하지 못하고, 사용자 답이나 합의 문서만 정한다. 실측(봉인 장면, Claude·Codex)에서 묻지 않고 정한 결정은 거의 모두
# 이 세 갈래였다: 같은 문제가 있는 다른 화면, 바꾼 뒤 사라지는 값, 기준 판에 없던 구조.
ASKED_SCOPE = "요청"
OUTSIDE_SCOPES = ("같은 모양", "사라지는 것", "기준에 없음")
GATE_FILE = "gate.json"  # work/ask 아래: 이번 말에 처음 생긴 질문. hook 이 쓰고 gate 가 읽는다


class ReaderFailed(Exception):
    """독자를 돌리지 못했거나 쓸 수 있는 결과가 없다. 사유는 주 담당자 입력에 그대로 들어간다."""


def message_of(event):
    """대화 기록 한 줄에서 대화 메시지(role, content)만 꺼낸다. 두 도구의 기록 형식이 다르다.
    Claude: {"type": "user"|"assistant", "message": {...}}. 같은 기록의 API 요청 사본(type api-request-blob 등)도
            role user 로 남아 말을 두 번 세게 되므로 type 으로 거른다.
    Codex:  사용자 말은 {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "UserMessage", ...}}}.
            같은 말이 response_item(role user) 로도 남지만, 그 줄에는 Codex 가 넣은 AGENTS.md 전문·환경 정보도 같은 role 로
            섞여 있어 쓰지 않는다. 보낸 글은 {"type": "response_item", "payload": {"role": "assistant", ...}}.
            훅이 넣은 글은 role developer 라 빠진다."""
    if event.get("isMeta"):
        return None
    if event.get("type") in ("user", "assistant"):
        return event.get("message")
    payload = event.get("payload") or {}
    item = payload.get("item") or {}
    if event.get("type") == "event_msg" and payload.get("type") == "item_completed" and item.get("type") == "UserMessage":
        return {"role": "user", "content": item.get("content")}
    if event.get("type") == "response_item" and payload.get("role") == "assistant":
        return payload
    return None


ASK_TOOL = "AskUserQuestion"  # Claude 질문 창: 질문은 도구 호출, 답은 그 도구의 결과로 기록된다


def asked_in(content):
    """보낸 글 한 묶음에서 질문 창으로 보인 질문(도구 호출 id, 질문 글들)."""
    return [(p.get("id"), [str(q.get("question") or "") for q in (p.get("input") or {}).get("questions") or [] if isinstance(q, dict)])
            for p in content or [] if isinstance(p, dict) and p.get("type") == "tool_use" and p.get("name") == ASK_TOOL]


def answered_in(content, asked_ids):
    """사용자 묶음에서 질문 창의 답 글. 다른 도구의 결과(파일 내용 등)는 사용자가 쓴 글이 아니라 뺀다."""
    texts = []
    for p in content or []:
        if isinstance(p, dict) and p.get("type") == "tool_result" and p.get("tool_use_id") in asked_ids:
            body = p.get("content")
            texts.append(body if isinstance(body, str) else "\n".join(str(b.get("text", "")) for b in body or [] if isinstance(b, dict)))
    return "\n".join(t for t in texts if t).strip()


def transcript_events(transcript_path):
    """대화 기록의 대화 메시지 목록. 기록이 없으면 빈 목록, 읽지 못하면 OSError."""
    try:
        lines = Path(transcript_path).read_text(encoding="utf-8", errors="replace").splitlines() if transcript_path else []
    except FileNotFoundError:
        lines = []
    messages = []
    for line in lines:
        event = json_or_none(line)  # 쓰는 중인 마지막 줄은 아직 JSON 이 아닐 수 있다
        message = message_of(event) if event else None
        if message and message.get("role") in ("user", "assistant"):
            messages.append(message)
    return messages


def conversation(transcript_path, prompt):
    """대화 기록에서 사용자 말(출처 번호 순서)과 각 말 뒤에 보낸 글을 뽑고, 이번 말을 마지막 사용자 말로 붙인다.
    도구 결과·환경 정보처럼 사용자가 쓰지 않은 user 항목(< 로 시작하는 글)은 뺀다. 질문 창은 예외다: 그 질문은 보낸 글,
    그 답은 사용자 말이다(빼면 이미 답한 선택을 말마다 다시 묻는다).
    기록이 없으면(경로가 비었거나 파일이 아직 없다) 첫 말이다. 있는데 읽지 못하면 실패다: 앞선 말 없이 조사하면 이미 답한 선택을
    다시 묻게 된다."""
    turns, sent, asked_ids = [], [], set()
    try:
        messages = transcript_events(transcript_path)
    except OSError as exc:
        raise ReaderFailed(f"대화 기록을 읽지 못했다({exc.__class__.__name__})")
    for message in messages:
        content = message.get("content")
        parts = [content] if isinstance(content, str) else [p.get("text", "") for p in content or [] if isinstance(p, dict)
                                                            and p.get("type") in ("text", "input_text", "output_text")]
        text = "\n".join(p for p in parts if p and not p.lstrip().startswith("<")).strip()
        if message["role"] == "user":
            text = text or answered_in(content if isinstance(content, list) else [], asked_ids)
            if text:
                turns.append(text)
                sent.append("")
            continue
        asks = asked_in(content if isinstance(content, list) else [])
        asked_ids.update(i for i, _ in asks)
        text = "\n".join([text] + [q for _, qs in asks for q in qs]).strip()
        if text and sent:
            sent[-1] = (sent[-1] + "\n" + text).strip()
    if not turns or turns[-1] != prompt.strip():
        turns.append(prompt.strip())
        sent.append("")
    return turns, sent


def answered_after_prompt(transcript_path):
    """마지막 사용자 말(직접 쓴 글) 뒤에 질문 창의 답을 받았는가. 받았으면 이번 말의 질문은 사용자가 봤다."""
    asked_ids, answered = set(), False
    for message in transcript_events(transcript_path):
        content = message.get("content")
        if message["role"] == "assistant":
            asked_ids.update(i for i, _ in asked_in(content if isinstance(content, list) else []))
        elif isinstance(content, str) or any(isinstance(p, dict) and p.get("type") == "text" and not str(p.get("text", "")).lstrip().startswith("<")
                                             for p in content or []):
            answered = False  # 새 사용자 말: 그 뒤의 답만 센다
        elif answered_in(content, asked_ids):
            answered = True
    return answered


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def revisions(root):
    """사용자가 '예전 판'·'그 가지'처럼 가리킨 기준을 독자가 실제 이름으로 옮길 수 있게 판 이름을 넘긴다."""
    head = git(root, "log", "-1", "--format=%h %s").stdout.strip()
    tags = git(root, "tag", "--sort=-creatordate").stdout.split()[:REVISIONS_SHOWN]
    branches = git(root, "branch", "-a", "--format=%(refname:short)").stdout.split()[:REVISIONS_SHOWN]
    return f"지금 판(HEAD): {head or '없음'}\n태그(최근 순): {' '.join(tags) or '없음'}\n가지: {' '.join(branches) or '없음'}"


def previous_table(root, turns):
    """같은 대화의 앞선 독자 표. 저장된 사용자 말이 이번 대화의 앞부분과 같을 때만 같은 대화로 본다."""
    path = root / "work/ask/reader.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    before = saved.get("turns") if isinstance(saved, dict) else None
    if isinstance(before, list) and before and before == turns[: len(before)] and len(before) < len(turns):
        return saved.get("table")
    return None


def reader_task(turns, sent, revision_text, previous):
    brief = (HERE / "reader.md").read_text(encoding="utf-8").replace("{READ_TURNS}", str(READ_TURNS))
    talk = []
    for n, (said, reply) in enumerate(zip(turns, sent), 1):
        talk.append(f"### 사용자 말 {n}\n{said}")
        if reply:
            talk.append(f"### 보낸 글(말 {n} 뒤, 출처 아님)\n{reply[:SENT_CHARS]}")
    prior = json.dumps(previous, ensure_ascii=False) if previous else "없음(이 대화의 첫 조사)"
    return f"{brief}\n\n## 판 목록\n{revision_text}\n\n## 이전 표\n{prior}\n\n## 대화\n" + "\n\n".join(talk) + "\n"


def new_run(started):
    """reader-runs 기록 한 건. 두 도구가 같은 칸을 쓴다: tokens 는 캐시에서 읽은 몫을 포함한 입력+출력, cached 는 그 캐시 몫."""
    return {"started": started, "seconds": None, "turns": None, "tokens": None, "cached": None,
            "kept_facts": None, "dropped": [], "denied": [], "error": None}


def run_reader(task, root, host="claude", model=None, timeout=READ_SECONDS):
    """독자를 말을 받은 도구로 읽기 전용 실행하고 (응답 글, {turns, tokens, cached})를 낸다."""
    if host == "codex":
        return run_codex_reader(task, root, model, timeout)
    return run_claude_reader(task, root, timeout)


def run_claude_reader(task, root, timeout):
    """claude -p. 사용자 전역 설정(다른 훅·명령 바꾸기)은 읽지 않아 허용한 읽기 명령이 그대로 돈다."""
    cmd = ["claude", "-p", "--output-format", "json", "--model", READER_MODEL, "--max-turns", str(READ_TURNS),
           "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
           "--permission-mode", "dontAsk", "--allowedTools", *READ_TOOLS, "--disallowedTools", *WRITE_TOOLS]
    try:
        done = subprocess.run(cmd, cwd=root, input=task, capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, GUARD: "1"})
    except FileNotFoundError:
        raise ReaderFailed("claude 명령을 찾지 못했다")
    except subprocess.TimeoutExpired:
        raise ReaderFailed(f"{timeout}초 안에 끝나지 않아 멈췄다")
    try:
        out = json.loads(done.stdout)
    except ValueError:
        raise ReaderFailed(f"독자 출력이 JSON 이 아니다(종료 {done.returncode}): {(done.stderr or done.stdout)[-300:]}")
    usage = out.get("usage") or {}
    if out.get("is_error") or out.get("subtype") != "success":
        raise ReaderFailed(f"독자가 끝내지 못했다({out.get('subtype')}, {out.get('num_turns')}차례)")
    # 거부된 명령을 남긴다: 실측에서 독자가 "git show 가 거부됐다"고만 적어, 허용 목록의 어느 모양이 막았는지 알 수 없었다
    denied = [f"{d.get('tool_name')}: {(d.get('tool_input') or {}).get('command') or json.dumps(d.get('tool_input'), ensure_ascii=False)}"
              for d in out.get("permission_denials") or [] if isinstance(d, dict)]
    return str(out.get("result") or ""), {"turns": out.get("num_turns"), "cached": usage.get("cache_read_input_tokens", 0), "denied": denied,
                                          "tokens": sum(v for k, v in usage.items() if k.endswith("tokens") and isinstance(v, int))}


def run_codex_reader(task, root, model, timeout):
    """codex exec 읽기 전용 모래상자. 훅을 끄고(--disable hooks) 대화 목록에 남기지 않는다(--ephemeral).
    토큰은 --json 의 turn.completed 사용량을 더한다. Codex 의 input_tokens 는 캐시에서 읽은 몫(cached_input_tokens)을 포함한다."""
    with tempfile.TemporaryDirectory() as tmp:
        reply = Path(tmp) / "reply.md"
        cmd = ["codex", "exec", "--ephemeral", "--disable", "hooks", "-s", "read-only", "--skip-git-repo-check",
               "--json", "-o", str(reply), *(["-m", model] if model else []), "-"]
        try:
            done = subprocess.run(cmd, cwd=root, input=task, capture_output=True, text=True, timeout=timeout,
                                  env={**os.environ, GUARD: "1"})
        except FileNotFoundError:
            raise ReaderFailed("codex 명령을 찾지 못했다")
        except subprocess.TimeoutExpired:
            raise ReaderFailed(f"{timeout}초 안에 끝나지 않아 멈췄다")
        text = reply.read_text(encoding="utf-8", errors="replace") if reply.is_file() else ""
    if done.returncode or not text.strip():
        raise ReaderFailed(f"독자가 끝내지 못했다(종료 {done.returncode}): {done.stderr[-300:]}")
    usage = [e.get("usage") or {} for e in map(json_or_none, done.stdout.splitlines()) if e and e.get("type") == "turn.completed"]
    return text, {"turns": len(usage), "tokens": sum(u.get("input_tokens", 0) + u.get("output_tokens", 0) for u in usage),
                  "cached": sum(u.get("cached_input_tokens", 0) for u in usage)}


def json_or_none(line):
    try:
        found = json.loads(line)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def last_json(text):
    """독자 응답에서 표("situations" 칸이 있는 객체)인 마지막 JSON. 도구마다 코드 표시(```json)를 붙이기도 안 붙이기도 하고,
    표 안에도 작은 객체(근거 줄)가 있으므로 뒤에서부터 { 자리마다 JSON 파서로 읽어 표인 첫 객체를 고른다."""
    decoder = json.JSONDecoder()
    for start in reversed([i for i, ch in enumerate(text) if ch == "{"]):
        try:
            found = decoder.raw_decode(text[start:])[0]
        except ValueError:
            continue
        if isinstance(found, dict) and "situations" in found:
            return found
    raise ReaderFailed("독자 응답에 표 JSON 이 없다")


def read_table(found):
    """독자 표를 한 번 읽어 모양을 정하고 (표, 뺀 근거 줄 사유)를 낸다: facts·situations 는 객체 배열, 각 evidence 는
    {rev, file, line, text} 배열, changes·not_found 는 객체만. facts·situations 배열 자리가 틀리면 표를 쓸 수 없어 실패다.
    모양이 틀린 근거 줄은 여기서 빼고 사유를 남긴다(근거가 비면 그 사실은 대조에서 빠진다). 이 뒤의 코드는 모양을 다시 검사하지 않는다."""
    table, dropped = json.loads(json.dumps(found)), []
    for key in ("facts", "situations", "changes"):
        table[key] = table.get(key) or []
        if not isinstance(table[key], list) or not all(isinstance(x, dict) for x in table[key]):
            raise ReaderFailed(f"독자 표의 {key} 는 객체 배열이어야 한다")
        for item in table[key]:
            evidence = item.get("evidence") or []
            lines = [(ev, evidence_line(ev)) for ev in (evidence if isinstance(evidence, list) else [evidence])]
            item["evidence"] = [line for _, line in lines if line]
            name = item.get("fact") or item.get("id") or item.get("what")
            dropped += [f"{name} 근거 {str(ev)[:60]}: 판·파일·줄 번호·충분한 글자 가운데 빠진 것이 있다" for ev, line in lines if not line]
    table["not_found"] = [m for m in table.get("not_found") or [] if isinstance(m, dict)]
    return table, dropped


def evidence_line(ev):
    """근거 줄 하나 → {rev, file, line, text}. 판·파일·줄 번호·충분한 글자 가운데 빠진 것이 있으면 None."""
    if not isinstance(ev, dict):
        return None
    line = {"rev": str(ev.get("rev") or WORKTREE), "file": str(ev.get("file") or ""), "line": ev.get("line"), "text": str(ev.get("text") or "")}
    if not line["file"] or not isinstance(line["line"], int) or line["line"] < 1 or len(situations._plain(line["text"])) < situations.MIN_QUOTE:
        return None
    return line


def line_problem(root, ev):
    """근거 줄 하나(evidence_line 모양)를 그 판의 그 파일에서 글자로 대조한다(공백 차이만 무시). 맞으면 None, 아니면 사유."""
    rev, rel, text, line = ev["rev"], ev["file"], ev["text"], ev["line"]
    if rev == WORKTREE:
        path = (root / rel).resolve()
        if root.resolve() not in path.parents or not path.is_file():
            return f"{rel} 가 작업 트리에 없다"
        body = path.read_text(encoding="utf-8", errors="replace")
    else:
        shown = git(root, "show", "--end-of-options", f"{rev}:{rel}")  # 독자가 댄 판 이름을 옵션(--output= 등)으로 읽지 않게
        if shown.returncode:
            return f"{rev}:{rel} 를 읽지 못했다"
        body = shown.stdout
    span = body.splitlines()[line - 1: line + text.count("\n")]
    if situations._plain(text) not in situations._plain("".join(span)):
        return f"{cite(ev)} 의 글자가 인용과 다르다"
    return None


def cite(ev):
    return f"{'' if ev['rev'] == WORKTREE else ev['rev'] + ':'}{ev['file']}:{ev['line']}"


def checked(table, root, turns, previous, sent=()):
    """독자 표를 코드로 대조한다. 입력은 바꾸지 않는다. 틀린 줄만 빼거나 고치고 표 전체를 버리지 않는다.
    - 사실: 근거 줄이 하나 이상이고 모두 맞을 때만 남는다.
    - 상황: 맞지 않는 근거 줄은 뺀다. 기준·합의로 확정한 줄은 맞는 근거 줄이 없으면 미정으로 내린다. results 에 없는 기본값은 기본값만 뺀다.
      인용(요청·답·기준·합의)은 situations.classify 가 사용자 말·문서와 대조한다.
    - 확정은 갈래가 허락한 출처일 때만 남는다: 갈래가 없으면 미정, 요청 밖 세 갈래는 답·합의일 때만(OUTSIDE_SCOPES).
    - 답은 사용자가 그 질문을 받은 뒤의 말일 때만 답이다(answer_problem). sent 는 말마다 그 뒤에 보낸 글이다.
    - 이전 표가 있으면 그 줄을 코드가 잇는다(carry_previous).
    반환: (대조한 표, classify 결과, 뺀 주장 목록). 표 모양(facts·situations 배열)이 틀렸으면 ReaderFailed."""
    table, dropped = read_table(table)
    earlier = {r.get("id"): r for r in (previous or {}).get("situations") or [] if isinstance(r, dict)}
    facts = []
    for fact in table["facts"]:
        problems = [p for p in (line_problem(root, ev) for ev in fact["evidence"]) if p]
        if fact["evidence"] and not problems:
            facts.append(fact)
        else:
            dropped.append(f"사실 \"{fact.get('fact')}\": {'; '.join(problems) or '근거 줄이 없다'}")
    table["facts"] = facts
    for item in table["situations"]:
        kept = []
        for ev in item["evidence"]:
            problem = line_problem(root, ev)
            if problem:
                dropped.append(f"{item.get('id')} 근거: {problem}")
            else:
                kept.append(ev)
        item["evidence"] = kept
        kind = (item.get("decided_by") or {}).get("kind")
        if item.get("state") == "확정" and kind in ("기준", "합의") and not kept:
            item["state"] = "미정"
            item.pop("decided_by", None)
            dropped.append(f"{item.get('id')}: {kind}로 정했다는 근거 줄이 대조를 통과하지 못해 미정으로 내렸다")
        reason = answer_problem(item, earlier.get(item.get("id")), len(turns), sent) or settle_problem(item)
        if reason:
            item["state"] = "미정"
            item.pop("decided_by", None)
            dropped.append(f"{item.get('id')}: {reason}")
        if "default" in item and item["default"] not in (item.get("results") or []):
            dropped.append(f"{item.get('id')}: 기본값 '{item.pop('default')}' 이 고를 결과(results)에 없어 기본값만 뺐다")
            item.pop("default_by", None)
    if previous:
        dropped += carry_previous(table, previous, turns, root, sent)
    result = situations.classify(table["situations"], turns, [root])
    dropped += [f"{d['id']}: {d['reason']}" for d in result["demoted"]]
    by_id = {i["id"]: i for i in result["settled"] + result["open"]}
    table["situations"] = [by_id[i["id"]] for i in table["situations"] if i.get("id") in by_id]
    return table, result, dropped


def settle_problem(item):
    """확정 줄의 출처가 그 줄의 갈래에 맞지 않으면 사유. 맞으면(또는 미정이면) None."""
    if item.get("state") != "확정":
        return None
    scope, by = item.get("scope"), (item.get("decided_by") or {}).get("kind")
    if scope != ASKED_SCOPE and scope not in OUTSIDE_SCOPES:
        return f"갈래(scope: {ASKED_SCOPE}·{'·'.join(OUTSIDE_SCOPES)})가 없어 무엇이 정할 수 있는지 알 수 없다"
    if scope in OUTSIDE_SCOPES and by not in ("답", "합의"):
        return f"{scope} 갈래는 사용자가 말하지 않은 범위라 사용자 답이나 합의 문서로만 정해진다({by}로 정했다)"
    return None


def answer_problem(item, earlier, turn, sent):
    """'답'으로 정한 줄이 실제 답이 아니면 사유. 답은 그 줄의 질문을 그대로 보낸 글 뒤의 사용자 말이거나, 앞선 표가 미정으로
    남긴 줄에 이번 말이 답한 것이다(보낸 글이 질문을 다른 말로 옮겼어도 사용자는 그 질문을 받았다). 질문을 받기 전의 말은
    요청이다: 출처를 요청으로 고쳐 적고 갈래 규칙(settle_problem)에 맡긴다. 그래서 요청 갈래는 그대로 정해지고, 요청 밖 갈래는
    이름만 '답'인 요청 인용으로 닫히지 않는다. '진행' 같은 일반 승인은 결과를 말하지 않으므로, 보낸 글에 그 질문이 그대로
    있었고 고른 결과가 그 기본값일 때만 답이다."""
    by = item.get("decided_by") or {}
    if item.get("state") != "확정" or by.get("kind") != "답":
        return None
    earlier = earlier or {}
    shown = situations._asked_before(item, earlier.get("ask") or item.get("ask") or "", list(sent))
    if situations._generic(by.get("quote", "")):
        default = earlier.get("default", item.get("default"))
        if not shown or item.get("chosen") != default:
            return "일반 승인('진행' 등)은 그대로 보낸 질문의 기본값만 정한다"
        return None
    answered_open = earlier.get("state") == "미정" and item.get("source") == [turn]  # 인용이 이번 말에만 있어야 이번 말의 답이다
    if not (shown or answered_open):
        by["kind"] = "요청"  # item 은 read_table 이 만든 사본이다
    return None


def carry_previous(table, previous, turns, root, sent=()):
    """같은 대화의 앞선 표를 코드가 잇는다. 독자에게 앞선 줄을 글자 그대로 다시 쓰게 하면, 이름 하나만 달라도 표 전체를 버리게 되어
    둘째 말부터 새 결정이 전달되지 않았다(실측: Claude 둘째 말 이후 조사 19번 중 8번). 그래서 독자 표는 바뀐 줄만 담으면 되고,
    - 독자가 뺀 상태·명령·상황은 앞선 표의 것을 그대로 둔다.
    - 앞선 표가 사용자 몫(미정)으로 남긴 줄은 사용자 답(kind 답)으로만 정해진다. '진행' 같은 일반 승인은 바로 앞 보낸 글에
      그 줄의 질문이 그대로 있었을 때만 답이다(answer_problem). 아니면 앞선 줄을 둔다.
    - 앞선 표가 정한 줄을 다시 미정으로 돌리는 것은 그 근거(reopened_by 인용)가 사용자 말에 있을 때만이다.
    표를 바꾸고, 앞선 줄을 지킨 사유 목록을 낸다."""
    notes = []
    have = {c.get("id") for c in table["changes"]}
    table["changes"] += [c for c in previous.get("changes") or [] if isinstance(c, dict) and c.get("id") not in have]
    new = {i.get("id"): i for i in table["situations"]}
    rows = []
    for old in previous.get("situations") or []:  # 앞선 줄을 앞선 순서대로, 새 번호 줄은 그 뒤에
        if not isinstance(old, dict):
            continue
        row = new.pop(old.get("id"), old)
        closed_without_answer = old.get("state") == "미정" and row.get("state") == "확정" and (row.get("decided_by") or {}).get("kind") != "답"
        reopened_without_reason = old.get("state") == "확정" and row.get("state") == "미정" and (
            not row.get("reopened_by") or situations._quote_found({"decided_by": row["reopened_by"], "source": row.get("source")}, turns, [root]))
        if closed_without_answer or reopened_without_reason:
            row = old
            notes.append(f"{old.get('id')}: 이전 표에서 {'사용자 몫으로 남긴 줄을 사용자 답 없이 정해' if closed_without_answer else '정한 줄을 근거 없이 미정으로 돌려'} 이전 표의 줄을 그대로 둔다")
        rows.append(row)
    table["situations"] = rows + list(new.values())
    return notes


def brief_for_reply(table, result, dropped, run):
    """주 담당자가 답을 쓰기 전에 받는 글. 질문은 마지막 목록에서만 나온다."""
    lines = [f"[요구 조사 결과] 키트 훅이 이 말에 답하기 전에 읽기 전용 독자를 돌렸다({run.get('seconds')}초, {run.get('turns')}차례). "
             "아래 근거 줄은 코드가 실제 파일과 글자로 대조해 통과했다. 표: work/ask/reader.json",
             "", "확인된 사실(사용자에게 묻지 않는다. 답에 쓸 때 근거를 함께 적는다):"]
    lines += [f"- {f.get('fact')} ({', '.join(cite(ev) for ev in f['evidence'])})" for f in table["facts"]] or ["- 없음"]
    lines += ["", "정해진 상황(근거가 결과를 골랐다):"]
    for item in result["settled"]:
        by = item.get("decided_by") or {}
        where = ", ".join(cite(ev) for ev in item["evidence"])
        lines.append(f"- {item.get('expect')} → {item.get('chosen')} ({by.get('kind')} \"{by.get('quote')}\"{'; ' + where if where else ''})")
    if not result["settled"]:
        lines.append("- 없음")
    asks = situations.compose(result, table)
    lines += ["", "사용자만 정할 것(질문은 이 목록에서만 낸다. 비었으면 묻지 않고 이어 간다):"]
    lines += [f"{n}. {a}" for n, a in enumerate(asks, 1)] or ["- 없음"]
    missing = table["not_found"]
    if missing:
        lines += ["", "찾지 못한 자료:"] + [f"- {m.get('what')} (찾아본 곳: {m.get('searched')})" for m in missing]
    if dropped:
        lines += ["", "대조를 통과하지 못해 뺀 주장(직접 열어 확인하기 전에는 사실로 쓰지 않는다):"] + [f"- {d}" for d in dropped]
    return "\n".join(lines)


def failure_note(reason):
    return (f"[요구 조사 결과] 이번 말의 조사를 끝내지 못했다: {reason}. 조사 결과 없이 답한다. "
            "사용자가 가리킨 자료와 지금 코드를 직접 읽어 확인하기 전에는 그 내용을 묻지도, 사실로 말하지도 않는다.")


def save(root, name, record):
    """work/ask 아래에 쓴다(설치기가 /work/ 를 .gitignore 에 둔다: 제품 파일이 아니다). 읽는 쪽이 반쯤 쓴 파일을 보지 않게 바꿔 끼운다."""
    target = root / "work/ask" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, target)


def hook(host):
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    if os.environ.get(GUARD):
        return 0
    root = HERE.parents[2]  # 설치 위치: <프로젝트>/.agents/skills/wf-ask/reader.py
    session = str(event.get("session_id") or "")
    try:
        save(root, GATE_FILE, {"session": session, "asks": []})  # 이 말의 쓰기 보류는 이 말의 조사만 정한다: 앞 말의 목록을 먼저 지운다
    except OSError:
        pass
    prompt = str(event.get("prompt") or "").strip()
    if not prompt:
        return 0
    started = time.time()
    run, raw, turns, asks = new_run(started), "", [prompt], []
    try:
        turns, sent = conversation(event.get("transcript_path"), prompt)
        previous = previous_table(root, turns)
        raw, usage = run_reader(reader_task(turns, sent, revisions(root), previous), root, host, event.get("model"))
        run.update(usage)
        table, result, dropped = checked(last_json(raw), root, turns, previous, sent)
        run["seconds"] = round(time.time() - started)
        text = brief_for_reply(table, result, dropped, run)
        asks = situations.compose({"settled": [], "open": [i for i in result["open"] if not seen_before(i, previous, sent)]}, table)
        save(root, "reader.json", {"turns": turns, "table": table})
        run.update(kept_facts=len(table["facts"]), dropped=dropped)
    except Exception as exc:  # 독자 표는 모델 출력이라 모양을 다 막을 수 없다: 어떤 오류든 주 담당자에게 실패 사실로 넣는다
        run["seconds"] = round(time.time() - started)
        run["error"] = str(exc)
        text = failure_note(exc)
    try:
        save(root, GATE_FILE, {"session": session, "asks": asks})  # 조사가 실패한 말은 빈 목록: 앞 말의 질문으로 이번 말의 쓰기를 막지 않는다
        save(root, f"reader-runs/{int(started)}-{len(turns)}.json", {"run": run, "turns": turns, "raw": raw})
    except OSError:
        pass  # 기록을 남기지 못해도 주 담당자 입력은 넣는다
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}, ensure_ascii=False))
    return 0


def seen_before(item, previous, sent):
    """사용자가 이 질문을 이미 받았는가: 앞선 표가 같은 줄을 미정으로 남겼거나(그 말의 답에 실렸다), 보낸 글에 질문이 그대로 있다.
    둘 중 하나로 보는 까닭: 앞선 표와의 연결은 슬래시 명령·대화 압축으로 끊길 수 있고, 보낸 글은 질문을 다른 말로 옮길 수 있다."""
    if any(isinstance(r, dict) and r.get("id") == item.get("id") and r.get("state") == "미정" for r in (previous or {}).get("situations") or []):
        return True
    ask = situations._plain(str(item.get("ask") or ""))
    return bool(ask) and any(ask in situations._plain(text) for text in sent)


def gate():
    """파일 쓰기 훅. 이번 말에 처음 생긴 질문이 있으면 프로젝트 파일(work/ 밖) 쓰기를 거부하고 그 질문을 사유로 돌려준다."""
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    root = HERE.parents[2]
    tool_input = event.get("tool_input") if isinstance(event, dict) else None
    if os.environ.get(GUARD) or not isinstance(tool_input, dict):
        return 0
    if event.get("tool_name") != "Bash":  # 셸은 무엇을 쓰는지 글자로 가를 수 없어 통째로 막는다(읽기는 Read·Grep·Glob)
        target = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        path = (root / target).resolve()
        if not target or root.resolve() not in path.parents or (root / "work").resolve() in path.parents:
            return 0
    try:
        record = json.loads((root / "work/ask" / GATE_FILE).read_text(encoding="utf-8"))
        asks = record.get("asks") or [] if record.get("session") == str(event.get("session_id") or "") else []  # 다른 세션의 조사는 이 세션을 막지 않는다
    except (OSError, ValueError, AttributeError):
        return 0
    if asks:
        try:
            if answered_after_prompt(event.get("transcript_path")):  # 같은 말 안에서 질문 창으로 묻고 답을 받았다
                return 0
        except OSError:
            pass
        reason = ("이번 말의 요구 조사가 사용자만 정할 것을 찾았고 사용자는 아직 보지 못했다. 이 말에서는 파일 쓰기와 셸 명령을 막는다"
                  "(읽기는 Read·Grep·Glob). 이 목록을 사용자의 화면·장면 말로 풀어 질문 창으로 묻는다. 답을 받으면 이 말에서도 풀린다:\n" + "\n".join(f"{n}. {a}" for n, a in enumerate(asks, 1)))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}, ensure_ascii=False))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hook").add_argument("host", nargs="?", choices=("claude", "codex"), default="claude")
    sub.add_parser("gate")
    args = parser.parse_args()
    return gate() if args.command == "gate" else hook(args.host)


if __name__ == "__main__":
    sys.exit(main())
