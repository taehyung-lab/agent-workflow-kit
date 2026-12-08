# tests: 설치기가 약속을 지키는지

`install.sh` 는 다른 사람의 저장소에 파일을 쓰므로 실수하면 프로젝트 내용을 덮어쓸 수 있다. `install.test.sh` 는 그런 일이 없는지 매 push 마다(GitHub CI) 확인한다. 모델은 쓰지 않는다.

```text
bash tests/install.test.sh   # 끝줄: "N passed, 0 failed"
```

작업 트리의 키트를 임시 git 저장소로 복사해 버전 커밋을 몇 개 만들고, 빈 폴더·기존 프로젝트를 흉내 낸 폴더에 설치·업데이트해 본다.

| 확인하는 약속 | 예 |
| --- | --- |
| 처음 설치하면 키트 파일·링크·버전 기록이 생긴다 | `AGENTS.md`, `CLAUDE.md`, `.agents/skills/wf-*`, `.claude/skills` 링크, `.agents/agent-workflow-kit.version` |
| 이미 있는 것은 덮어쓰지 않고 쓰기 전에 멈춘다 | 기존 `AGENTS.md` 가 있으면 "Conflict" 로 멈추고 아무것도 바꾸지 않음 |
| 대상 밖으로 쓰지 않는다 | 처음 설치: `.agents` 가 다른 곳을 가리키는 링크이거나 `.claude` 가 폴더가 아닌 파일이면 거절. 업데이트: `.agents/skills`·`.agents/skills/wf-verify`·`AGENTS.md`·버전 파일이 링크면 거절하고 링크 대상을 건드리지 않음 |
| 업데이트는 키트 몫만 바꾼다 | AGENTS.md 의 키트 표시 영역만 교체하고, 그 아래 「프로젝트 지도」와 프로젝트 역할 스킬은 그대로 |
| 키트 몫을 프로젝트가 고쳤으면 멈춘다 | 같은 버전이어도 로컬 변경이 있으면 "Local change" 로 멈춤 |
| 훅은 Claude 의 정보 훅·요구 독자 훅·쓰기 보류 훅 항목을 하나씩만 둔다 | 처음 설치는 `.claude/settings.json` 의 `SessionStart` 에 `wf-context/context.py hook`(제한 10초), `UserPromptSubmit` 에 `wf-ask/reader.py hook`(제한 360초), `PreToolUse`(Edit·Write·MultiEdit·NotebookEdit·Bash) 에 `wf-ask/reader.py gate`(제한 10초) 항목 하나씩만 더하고 프로젝트 Codex 설정은 만들거나 고치지 않으며, 기존 훅·`permissions`·`enabledPlugins` 는 그대로. 설정 파일이 깨진 JSON 이거나 심링크면 쓰기 전에 멈춤. 권한 설정은 설치하지 않는다 |
| Codex 요구 독자 훅은 전역 설정에 하나만 둔다 | `CODEX_HOME`(기본 `~/.codex`) 폴더가 있으면 `hooks.json` 의 `UserPromptSubmit` 에 입구 파일(`<CODEX_HOME>/agent-workflow-kit/codex_hook.py`, 다시 설치하면 키트 판으로 되돌림)을 부르는 항목 하나만 두고 다른 훅은 그대로, 예전 키트 독자 항목은 바꿔 끼우고, 다시 설치해도 그대로, 심링크인 `hooks.json` 은 링크를 지킨다. 입구는 키트가 없는 저장소·저장소 밖에서 아무것도 내지 않고 0, 남의 저장소에 심은 독자는 Codex 에서 신뢰한 프로젝트(또는 그 저장소의 워크트리)에서만 돈다. `python3` 에 tomllib 이 없으면 걸지 않고 알린다. 시험은 임시 `CODEX_HOME` 만 쓴다 |
| 훅 명령은 막지 않는다 | python3·git·키트 파일이 없으면 아무것도 내지 않고 종료 0, 있으면 정보 JSON 을 내고 종료 0(git 저장소가 아니어도) |
| 요구 독자 훅도 막지 않는다 | python3·키트 파일이 없거나 독자 세션 안이면 아무것도 내지 않고 종료 0. 독자를 돌리지 못하면(claude 없음) 실패 사실을 주 담당자 입력으로 내고 종료 0, 쓰는 곳은 `work/ask` 뿐. 근거 대조·시간 상한·이전 표 보존·갈래별 확정 출처·쓰기 보류(그 말에서 처음 찾은 질문이 있을 때만, `work/` 밖 쓰기와 셸만, 독자가 실패한 말은 막지 않음, 같은 말에서 질문 창으로 답을 받으면 풀림)·질문 창의 질문과 답 읽기는 `tests/reader.test.py` |
| v3.0.0 설치본 업데이트는 관문 훅 항목만 지운다 | 실제 `v3.0.0` 태그로 설치(그 설치기가 훅 등록)한 뒤 업데이트: `approval-gate.py` 항목·파일·바이트코드 캐시만 지우고 정보 훅을 더한다. 포맷터 `PostToolUse` 훅·같은 그룹의 프로젝트 훅·`enabledPlugins`·권한은 그대로. 그 항목이 든 설정이 깨진 JSON 이면 쓰기 전에 멈춤 |
| v3.4.3 설치본 업데이트는 Codex 키트 훅만 지운다 | 실제 `v3.4.3` 태그로 설치한 뒤 업데이트: `.codex/hooks.json` 에서 키트 항목만 지우고 같은 그룹·다른 칸의 프로젝트 훅과 순번·다른 키는 그대로, 키트 항목만 있던 파일은 지움, Claude 정보 훅은 그대로, 다시 실행하면 아무것도 바꾸지 않음 |
| v3.1.0 설치본 업데이트·재실행·훅 제거 경로 | 실제 `v3.1.0` 태그로 설치한 뒤 업데이트하면 정보 훅만 더하고 포맷터 훅·플러그인은 그대로, 다시 실행하면 아무것도 바꾸지 않음(같은 `SessionStart` 의 사용자 훅도 그대로), 정보 도구를 뺀 키트 커밋으로 업데이트하면 키트 항목만 지움. `v3.0.0`·`v3.1.0`·`v3.4.3` 태그가 필요하다(CI 는 `fetch-depth: 0`) |
| 미커밋 키트·오래된 버전으로는 설치하지 않는다 | 커밋하지 않은 키트, 설치된 것보다 오래된 커밋은 거절 |

사용자 전역 설정(`~/.claude`, `~/.codex`)은 설치기도 시험도 건드리지 않는다.
