# 작업 도구

설치된 `wf-verify/work.py` 를 쓴다(중앙 키트로 작업해도 작업 폴더는 대상 저장소나 홈). W 는 이번에 검사·검토할 작업 폴더다. 로드맵의 후속 작업은 이 계획의 미정 요구와 구별하고 같은 원문 출처를 이어 쓴다. W 의 완료는 그 요구의 완료이고, 전체 목표의 남은 일은 따로 대조한다.

```text
python3 .agents/skills/wf-verify/work.py record W --request request.txt --plan plan.json
python3 .agents/skills/wf-verify/work.py record W --request answer.txt --plan revised-plan.json
python3 .agents/skills/wf-verify/work.py record W --evidence before-failure.txt --evidence observed-result.txt
python3 .agents/skills/wf-verify/work.py check W
python3 .agents/skills/wf-verify/work.py review W
python3 .agents/skills/wf-verify/work.py review W --answer review-answer.txt
```

`record` 는 원문만 더하거나 계획만 바꿀 수 있다. source 는 이 작업에 더한 원문 번호(1부터), base 는 시작 커밋, state 는 확정·미정·미확인이다. 기록된 미정은 다음 계획에서 지울 수 없고, 그 선택이 생긴 뒤 받은 새 원문을 출처로 가리켜야 확정된다(같은 원문을 다시 넣어 번호만 늘려서는 안 된다). 새 답이 이전 답과 같은 문장이면 `--reply-to Q1` 로 해소하는 질문을 지정한다. 범위를 철회한 답도 기대 결과에 범위 제외로 남긴다. 검사 명령은 프로젝트 명령과 요구에서 고르며 도구가 추측하지 않는다.

```json
{
  "targets": [{"name": "app", "path": "/actual/project", "base": "실제 시작 커밋"}],
  "requirements": [{"id": "R1", "expect": "입력 → 관찰 장소 → 기대 결과", "source": [1], "state": "확정"}],
  "checks": [{"id": "C1", "target": "app", "requirements": ["R1"], "argv": ["python3", "tests/test_app.py"], "timeout": 300}]
}
```

`check` 는 대상별 명령을 실행해 출력·종료 코드·코드 상태를 보존한다. 미정이 있으면 실행하지 않는다. 검사가 빠진 요구, 장애, 시간 초과, 검사 중 제품 변경은 미확인이다. 기본은 검사 성공 뒤 검토를 기다리며, 필수 독립 검토 조건이 아닌 작업만 계획에 `review_required: false` 를 적을 수 있다(그 타당성은 에이전트 책임).

`review` 는 현재 요구·대상·최신 검사와 이전 요구·검사·실패 출력을 검토에 넘긴다. 과거 실행은 이력이며 현재 PASS 를 대신하지 않는다. 재현·관찰 로그는 최종 check 전에 `record --evidence` 로 바이트 그대로 남긴다. 생성된 work.md 는 읽기용이다. 낸 prompt_file 을 별도 검토자에게 그대로 넘기고(큰 diff 는 읽기 전용 파일로 가니 끝까지 읽게 한다) 받은 답을 고치지 않고 `--answer` 로 준다. 원문·계획·대상·검사 출력·증거·변경이 바뀌면 이전 증거로 완료하지 않는다. 실패는 원인을 고쳐 check 부터, 반환은 review 부터 다시 한다.

내부 구현·검토는 대상마다 그 저장소의 적용 기준을 따른다. 검토자는 대상의 고정 기준으로 직접 보고, 필수 역할·절차가 있으면 그 결과도 확인한다. 기존 검토는 원문·대상 버전·검사의 현재성이 확인될 때만 재사용한다. 누락·실패·미확인 대상을 빼고 전체 완료라 하지 않으며, 여러 대상이면 저장소 사이 요구도 따로 대조한다. 이 도구는 보안 장치가 아니며 원문 누락·숨은 미정·검사의 타당성은 독립 검토가 본다. 기존 지도의 검토는 verify.py record/prepare/finish 를 쓰고, 새 대표 기록의 완료에는 수동 `--check PASS` 대신 이 도구의 실행 증거를 쓴다.

## 이미 정해진 계약을 뒤늦게 찾은 경우

잘못 미정으로 둔 결과는 다시 묻지 않고 독립 검토로 정정한다. 현재 미정은 도구가 만든 resolution-context.md 에 있고, 제안 계획에는 그 계약이 정한 기대값을 적는다.

```text
python3 .agents/skills/wf-verify/verify.py prepare --request W/sources/0001.txt --output revised-plan.json --conditions W/resolution-context.md
python3 .agents/skills/wf-verify/verify.py finish --round KEPT --check PASS < independent-answer.txt
python3 .agents/skills/wf-verify/work.py record W --plan revised-plan.json --resolution-review KEPT
```

새 원문이 있으면 먼저 record 로 남기고, 현재 원문을 모두 `--request` 로 넘긴다. prompt_file 은 부모 맥락 없는 검토자에게 그대로 넘기고, 검토자는 그 결과가 이미 원문·계약으로 정해졌는지 문장을 인용해 판단한다. 미정이 남으면 사용자에게 묻는다. 도구는 통과한 회차가 현재 원문·미정·같은 제안 계획을 대조했는지 확인하고, 근거가 바뀐 옛 통과는 쓰지 않는다.
