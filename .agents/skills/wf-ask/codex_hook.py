"""Codex 전역 훅의 입구: 열린 저장소에 키트 요구 독자가 있고, 사용자가 Codex 에서 그 저장소를 신뢰했을 때만 독자 훅을 돌린다.

설치기가 이 파일을 Codex 설정 폴더(<CODEX_HOME>/agent-workflow-kit/codex_hook.py)에 복사하고, 전역 hooks.json 의
UserPromptSubmit 에 이 파일 하나를 부르는 명령을 둔다.
왜 저장소가 아니라 Codex 설정 폴더에 두는가: 훅은 모든 저장소에서 돈다. 신뢰 확인을 저장소 안 파일이 하면, 독자 파일을 심어 둔
남의 저장소를 열었을 때 그 코드가 확인 없이 돈다. 확인은 사용자 폴더의 이 파일이 하고, 통과한 뒤에만 저장소의 reader.py 를 실행한다.
Codex 는 명령 글자에 신뢰를 묶으므로 명령은 저장소마다 같고, 이 파일이 바뀌어도(키트 갱신) 다시 승인하지 않아도 된다.
훅은 세션을 막지 않는다: 어떤 경우에도 종료 0 이다.
"""
import os
import subprocess
import sys
import tomllib

CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.toml")  # 이 파일이 놓인 Codex 설정 폴더
READER = ".agents/skills/wf-ask/reader.py"


def trusted(root):
    """root 가 Codex config.toml 에서 trust_level = "trusted" 인 프로젝트이거나 그 아래 폴더인가."""
    try:
        with open(CONFIG, "rb") as f:
            projects = tomllib.load(f).get("projects", {})
    except (OSError, tomllib.TOMLDecodeError):
        return False
    inside = os.path.realpath(root) + "/"
    return any(isinstance(v, dict) and v.get("trust_level") == "trusted" and inside.startswith(os.path.realpath(k).rstrip("/") + "/")
               for k, v in projects.items())


def main():
    # 워크트리는 원래 저장소(공용 .git 폴더의 상위)를 신뢰했으면 같은 저장소로 본다: 워크트리마다 신뢰를 따로 받지 않게
    top = subprocess.run(["git", "rev-parse", "--show-toplevel", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True)
    if top.returncode:
        return 0
    root, common = top.stdout.splitlines()[:2]
    reader = os.path.join(root, READER)
    if not os.path.isfile(reader) or not (trusted(root) or trusted(os.path.dirname(common))):
        return 0
    subprocess.run([sys.executable, "-I", reader, "hook", "codex"], stdin=sys.stdin, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
