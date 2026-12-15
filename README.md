# Agent Workflow Kit

Codex와 Claude Code에서 요구를 확인하고, 설계를 비교하고, 승인한 변경을 구현하고 검증하는 작업 키트입니다. 한 번 전역으로 설치하면 여러 프로젝트에서 쓸 수 있습니다. 팀이 같은 기준을 공유해야 하는 저장소에는 특정 버전을 설치할 수 있습니다.

## 무엇을 요청할까요?

| 원하는 결과 | Codex에 입력할 예시 | 어디까지 진행하나요? |
| --- | --- | --- |
| 기능 구현이나 오류 수정 | `$wf 저장에 실패한 티켓만 다시 보내게 해줘` | 요구 확인과 설계 동의를 거쳐 구현하고 결과를 검증합니다. |
| 요구사항 정의 | `$wf-define 티켓 재전송 업무를 줄이고 싶어. 놓친 부분까지 같이 정리해줘` | 목적과 대안을 살피고 정할 것과 성공 조건을 구분합니다. |
| 이미 정한 문제의 설계 비교 | `$wf-design 재시도할 티켓을 어디서 판단할지 비교해줘` | 원인과 대안을 비교하고 설계 하나를 추천합니다. |
| 개선할 곳부터 찾기 | `$wf-improve 예매 관리에서 먼저 손볼 곳과 방법을 찾아줘` | 변경 근거를 찾아 개선안 또는 현재 유지를 추천합니다. |
| 이미 작성한 변경 검토 | `$wf-review 이번 변경에서 티켓이 중복 전송되는지 확인해줘` | 결함과 영향, 검사 누락, 확인하지 못한 범위를 보고합니다. |

Claude Code에서는 같은 이름을 `/wf`, `/wf-define`, `/wf-design`, `/wf-improve`, `/wf-review`로 호출합니다. 요구 정의·설계·개선·검토는 보고에서 멈춥니다. 구체적인 변경안과 범위에 동의하면 기존 근거를 이어서 구현합니다.

### v5에서 넘어오면

| 이전 호출 | v6 호출 |
| --- | --- |
| `$wf-ask` | `$wf-define` |
| `$restate` | `$wf-design` |
| `$improve` | `$wf-improve` |
| `$wf-improve`로 후보만 받기 | `$wf-improve 개선 후보만 찾아줘` |
| `$review` | `$wf-review` |

`$wf`는 그대로입니다. 구현과 최종 검증은 각각 `wf-build`와 `wf-verify`가 담당합니다. 같은 중앙 폴더에서 [버전을 갱신](#버전-관리)하고 전역 설치를 다시 실행하면 두 도구 모두 이 키트의 이전 명령 링크만 정리합니다. 예전 명령을 사용하는 개인 지침도 새 이름으로 바꾸세요. 이전 버전에 고정된 프로젝트에서는 그 버전의 명령을 사용하세요.

## 처음 설치하기

Git, Bash, Python 3이 있는 macOS 또는 Linux에서 실행합니다. [정식 버전 목록](https://github.com/taehyung-lab/agent-workflow-kit/releases)에서 사용할 태그를 고릅니다. 아래 예시는 v6.0.0 기준입니다. 이미 키트가 있으면 [버전 관리](#버전-관리)로 이동하세요.

```bash
kit="$HOME/.agents/kits/agent-workflow-kit"
git clone --branch v6.0.0 https://github.com/taehyung-lab/agent-workflow-kit.git "$kit"
```

### 개인이 여러 프로젝트에서 쓰기

```bash
bash "$kit/install.sh" --global
```

이 명령은 Codex의 `~/.agents/skills`와 Claude Code의 `~/.claude/skills`에 중앙 키트를 가리키는 링크를 만듭니다. 프로젝트 파일과 개인 지침은 그대로 둡니다. 중앙 키트 폴더를 유지하세요. 동명의 개인 스킬이 있으면 변경 전에 멈춥니다.

작업할 프로젝트에서 새 세션을 열고 `$wf-improve 최근 변경한 곳에서 개선할 점을 찾아줘`처럼 요청합니다. 명령 없이 일반 요청에도 적용하려면 [전역 지침 설정](entry.md)을 한 번 추가하세요.

### 프로젝트 고정판에서 전역 설치로 전환하기

기존 프로젝트가 특정 버전을 공유한다면 팀과 먼저 전환 범위를 정하세요. 전환 후 각 개발자는 위의 전역 설치를 한 번 실행해야 합니다. 전역 설치만 실행하면 기존 프로젝트 고정판은 그대로 남습니다.

1. 프로젝트 최상위에서 새 브랜치를 만들고 `bash "$kit/install.sh" --status "$PWD"`로 설치 상태를 확인합니다. `global`이면 이미 전환된 상태입니다. 오류가 나면 먼저 로컬 변경을 확인하세요.
2. `pin=$(cat .agents/agent-workflow-kit.version)`으로 기존 커밋을 기록합니다. `git -C "$kit" ls-tree -r --name-only "$pin" -- .agents/skills`로 **그 버전이 설치한 파일**을 확인하고 내용이 일치하는 파일만 제거합니다. 프로젝트 역할 스킬과 공용 폴더는 유지합니다.
3. `AGENTS.md`에서 `agent-workflow-kit:begin`부터 `agent-workflow-kit:end`까지의 표시 영역만 제거합니다. 프로젝트 지도와 검사 명령, 이를 읽는 `CLAUDE.md`의 `@AGENTS.md`는 유지합니다. 프로젝트의 Claude·Codex 설정에서 키트 전용 훅만 정리하고 로컬 스킬을 가리키던 문서와 검사도 확인합니다.
4. `.agents/agent-workflow-kit.version`을 제거하고 같은 상태 확인 명령으로 `global`과 버전을 확인합니다. 변경 내역과 프로젝트 검사를 확인한 뒤 새 세션에서 명령이 한 번씩 표시되는지 확인하세요. 다른 브랜치나 작업 사본에는 해당 변경을 반영해야 적용됩니다.

### 팀 프로젝트에 특정 버전 설치하기

```bash
project="/path/to/project"  # 실제 프로젝트 최상위 경로로 변경
bash "$kit/install.sh" "$project"
```

먼저 프로젝트의 기존 변경을 보존하세요. 첫 설치는 기존 AGENTS.md 등과 충돌하면 중단합니다. 설치기가 만든 변경을 검토하고 팀 저장소에 커밋하면 전역 설치 없이도 같은 기준을 공유할 수 있습니다. 소유 파일과 훅은 [설치 계약](tests/README.md)에서 확인하세요.

## 어느 버전을 쓰고 있나요?

프로젝트 최상위 폴더에서 실행합니다. 이 명령은 파일을 변경하지 않습니다.

```bash
bash "$HOME/.agents/kits/agent-workflow-kit/install.sh" --status "$PWD"
```

| 결과 예시 | 적용 기준 | 중앙 키트 갱신 후 |
| --- | --- | --- |
| `global v6.0.0` | 개인 전역 링크가 가리키는 중앙 키트 | 새 세션에서 중앙 버전을 사용합니다. |
| `project v5.4.0` | 저장소의 `.agents/agent-workflow-kit.version`에 기록한 커밋 | 명시적으로 갱신할 때까지 v5.4.0을 유지합니다. |

버전 뒤에는 실제 커밋이 표시됩니다. 태그가 없으면 커밋으로 구분합니다. 프로젝트 설치가 있으면 그 버전으로 작업합니다. 예를 들어 전역에만 있는 새 명령이 목록에 보여도 예전 프로젝트 단계와 섞지 않습니다. 버전 파일이나 설치 파일이 손상된 경우 원래 설치를 확인합니다.

## 버전 관리

새 릴리스 발행만으로 기존 설치가 바뀌지는 않습니다. 아래 명령은 같은 중앙 폴더에서 사용할 버전을 선택합니다. 이미 설치한 버전으로 돌아갈 때도 원하는 태그를 지정합니다.

```bash
kit="$HOME/.agents/kits/agent-workflow-kit"
git -C "$kit" fetch origin --tags
git -C "$kit" switch --detach v6.0.0
bash "$kit/install.sh" --global  # 전역 사용 시에만
```

프로젝트 고정판도 갱신하려면 해당 프로젝트 최상위에서 다음을 실행합니다.

```bash
bash "$kit/install.sh" --update "$PWD"
bash "$kit/install.sh" --status "$PWD"
```

프로젝트 규칙과 고유 스킬이 유지되는지 확인하고 프로젝트 검사를 실행하세요. 갱신만 별도 커밋으로 남기면 문제가 생겼을 때 해당 커밋을 되돌릴 수 있습니다. `--update`는 현재 설치 커밋에서 이어지는 버전만 지원합니다. 저장소를 옮길 때마다 적용 버전을 다시 확인합니다.

## 역할과 작업 흐름

[wf](.agents/skills/wf/SKILL.md)가 필요한 역할을 연결합니다. 이미 확보한 답과 근거는 재사용합니다.

| 역할 | 담당하는 판단과 결과 |
| --- | --- |
| [wf-define](.agents/skills/wf-define/SKILL.md) | 사용자에게 필요한 결과와 지킬 동작을 확인하고 사용자만 결정할 차이를 묻습니다. |
| [wf-improve](.agents/skills/wf-improve/SKILL.md) | 실제 변경과 재시도를 따라 개선할 곳을 찾고 설계 비교까지 연결합니다. 후보만 요청하면 근거와 영향에서 멈춥니다. |
| [wf-design](.agents/skills/wf-design/SKILL.md) | 같은 사례로 대안을 비교하고 추천 이유와 변경 범위, 검증 방법을 제시합니다. |
| [wf-build](.agents/skills/wf-build/SKILL.md) | 승인된 범위에서 구현하고 실제 사용 결과와 검사 증거를 남깁니다. |
| [wf-verify](.agents/skills/wf-verify/SKILL.md) | 원래 요청과 실행 증거를 대조하고 필요한 독립 검토를 거쳐 완료 여부를 판단합니다. |
| [wf-review](.agents/skills/wf-review/SKILL.md) | 이미 작성된 변경에 독립 검토 절차를 적용해 보고합니다. 직접 수정하지 않습니다. |

예를 들어 티켓 두 장 중 한 장만 저장됐다면, 그대로 재시도하는 경우와 성공한 티켓을 다시 수정하는 경우를 비교합니다. `wf-design`은 어느 시점의 값과 비교할지 추천하고, `wf-build`는 실제 요청 목록을 확인하며, `wf-verify`는 누락된 보장까지 점검합니다.

[wf-context](.agents/skills/wf-context/context.py)는 작업 위치와 커밋, 설치 상태를 읽는 보조 도구입니다. 여러 저장소가 관련되면 요청과 결정은 [대표 기록](.agents/skills/wf-define/map.md)에 모으고 각 프로젝트의 규칙과 검사를 따릅니다. 중앙 도구를 사용해도 작업 기록은 대상 프로젝트나 작업을 시작한 홈에 둡니다.

## 더 알아보기

- [변경 기록](CHANGELOG.md) · [작업 기준](AGENTS.md) · [작업 도구 사용법](.agents/skills/wf-verify/work.md)
- [설계 방향](docs/direction.md) · [실측과 한계](docs/measurements.md) · [행동 평가](evals/goalflow/README.md)

설치와 연결 검사는 모델의 판단 품질과 구분합니다. 개발자는 다음 명령으로 설치와 도구를 검사할 수 있습니다.

```bash
bash tests/global.test.sh
bash tests/install.test.sh
python3 tests/work.test.py
bash evals/selftest.sh
```
