# 작업 도구

설치된 `wf-review/work.py`를 사용한다. 중앙 키트로 작업하면 중앙의 이 파일을 사용하되 작업 폴더는 대상 저장소나 홈에 둔다. 다음 명령의 W는 현재 검사·검토할 작업의 대표 폴더다. 전체 로드맵의 후속 작업은 이 계획의 미확정 요구와 구별하고 같은 원문 출처를 이어 쓴다. 이 폴더의 완료는 해당 요구의 완료이며, 전체 목표의 남은 작업은 별도로 대조한다.

```text
python3 .agents/skills/wf-review/work.py record W --request request.txt --plan plan.json
python3 .agents/skills/wf-review/work.py record W --request answer.txt --proposal offer.txt --plan revised-plan.json
python3 .agents/skills/wf-review/work.py record W --evidence before-failure.txt --evidence observed-result.txt
python3 .agents/skills/wf-review/work.py check W
python3 .agents/skills/wf-review/work.py review W
python3 .agents/skills/wf-review/work.py review W --answer review-answer.txt
```

`record`로 원문만 먼저 남길 수 있다. 최초 요청은 작업 전체에 남는다. 검사할 때는 현재 계획만 보고 모든 후속 발화가 요구의 `source`나 `unchanged`에 연결됐는지 확인한다. 요구에 영향이 없는 질문은 계획에 `"unchanged": {"3":"현재 수량을 묻는 질문으로 판매 기준 유지"}`처럼 원문 번호와 이유를 남길 수 있다. 기존 계획의 재제출만으로 새 원문이 처리되지는 않는다. 선택한 설계와 적용 범위는 해당 요구에 `design`으로 남기고 승인한 원문 번호를 출처에 포함한다. [사용자 결정의 근거](record.md)는 같은 요구에 둔다.

사용자가 앞선 제안을 가리켜 답할 때만 `--proposal`로 실제 제안과 범위를 담은 발췌 원문을 그 답 하나와 함께 보존한다. 사용자 발화 번호는 그대로다. 여러 제안이 섞여 무엇을 승인했는지 모르면 해당 변경은 미정이다. 직접 검토에서는 `verify.py prepare --request request.txt --request answer.txt --proposal 2=offer.txt`처럼 현재 검토의 답 번호를 지정한다. 제안은 검토할 자료이며 사용자 발화나 구현자의 자기평가로 대체하지 않는다.

`record`는 계획만 교체할 수 있다. source는 원문 번호(1부터), base는 시작 커밋이며 상태는 확정·미정·미확인이다. 미정 요구는 다음 계획에서 삭제할 수 없다. 해소할 때는 선택이 생긴 뒤 받은 새 원문을 연결한다. 이전 답도 출처에 보존하되 답으로 정한 결과의 answer_turn은 새 답을 가리킨다. 같은 문장으로 다시 답했다면 `--reply-to Q1`으로 현재 질문을 지정한다. 지정한 경우 해당 질문에만 유효하며 한 답이 여러 선택을 정하면 질문마다 옵션을 반복한다. 답의 의미는 원문 대조와 독립 검토로 확인한다. 철회한 범위도 기대 결과에 남긴다. 검사 명령은 프로젝트 규칙과 요구에서 정한다.

```json
{
  "targets": [{"name": "app", "path": "/actual/project", "base": "실제 시작 커밋"}],
  "requirements": [{"id": "R1", "expect": "입력 → 관찰 장소 → 기대 결과", "source": [1], "state": "확정"}],
  "checks": [{"id": "C1", "target": "app", "requirements": ["R1"], "argv": ["python3", "tests/test_app.py"], "timeout": 300}]
}
```

`check`는 대상별 명령을 실행하고 출력·종료 코드·코드 상태를 보존한다. 미정이면 실행하지 않고 대기한다. 누락된 요구의 검사, 장애, 시간 초과, 검사 중 제품 변경은 미확인이다. 기본은 검사 성공 뒤 검토를 기다린다. 필수 독립 검토 조건에 해당하지 않는 작업은 계획에 review_required: false를 명시할 수 있다. 이 선택의 타당성과 최종 원문 대조는 에이전트가 책임진다.

`work.py review`는 현재 요구·대상·최신 검사와 함께 이전 요구·검사 명령·실패 출력을 기존 검토 핵심에 넘긴다. 과거 실행은 이력이며 현재 PASS를 대신하지 않는다. 별도 재현·관찰 로그는 `record --evidence`로 원문과 구분해 바이트 그대로 보존한다. 증거 추가도 검토 맥락을 바꾸므로 최종 check 전에 기록한다. 생성된 work.md는 읽기용이며 판정 입력이 아니다.

`work.py review`가 낸 prompt_file을 별도 검토자에게 그대로 넘기고 받은 답을 수정 없이 --answer로 준다. 큰 변경은 전체 diff를 읽기 전용 근거 파일로 전달하므로 검토자는 안내된 파일을 끝까지 읽는다. 원문·계획·대상·현재/과거 검사 출력·보존한 추가 증거·전체 변경 근거가 바뀌거나 없어지면 이전 증거는 완료에 쓰지 않는다. 실패는 원인을 고치고 check부터, 반환은 prepare를 다시 만드는 review부터 진행한다. 검토 한도는 기존 verify.py가 관리한다.

대상 수와 기록 형식에 관계없이 내부 구현·검토는 해당 저장소의 적용 기준을 따른다. review는 대상마다 내부 검토 조건을 붙인다. 검토자는 대상의 고정 기준으로 직접 검토하고, 별도 역할·절차가 필수면 그 결과도 확인한다. 기존 검토는 원문·대상 버전·검사와 현재성을 확인할 수 있을 때만 재사용한다. 누락·실패·미확인인 대상 조건을 빼고 전체 완료로 판정할 수 없다. 여러 대상이면 저장소를 잇는 요구도 별도로 대조한다. 이 도구는 파일 소유자의 조작을 막는 보안 장치가 아니며 원문 누락·숨은 미정·검사의 타당성은 독립 검토가 확인한다.

신규 대표 기록은 해당 작업의 계획과 원문만 사용한다. 이전 `work/ask/table.json`으로 진행하던 제품 작업을 옮길 때는 먼저 원본을 보존하고, 미정·미확인·제외를 포함한 모든 장면을 현재 계획에 연결한다. 최초 요청이 잘렸거나 답을 한 파일에 합쳤다면 실제 대화 원문을 턴별로 복구한다. 복구할 수 없으면 미확인으로 남긴다. 작업 폴더의 이전 표는 내용을 대조한 뒤 다른 이름으로 보관한다. 두 방식의 요구가 함께 남아 있으면 검사를 보류한다.

대표 기록 검토는 `journal.jsonl`의 원문을 발화 순서대로 읽는다. 원문을 따로 선택하지 않는다. 직접 검토의 원문이나 지도가 이미 기록 중인 작업에 속하면 `work.py review W`로 진행한다. 직접 검토를 준비한 뒤 그 작업의 기록을 시작하면 이전 검토는 유효하지 않다. 작업 밖에 복사한 발화만으로는 원래 작업과 빠진 요청을 알아낼 수 없다.

직접 검토는 저장소의 `work/<작업명>/` 아래 원문과 지도에서 작업 하나를 식별한다. 서로 다른 작업의 원문은 섞지 않는다. 해당 작업 폴더에서 이전 `ask/table.json` 또는 `work/ask/table.json`을 읽는다. 원문이 맞지 않거나 두 표가 함께 있으면 검토를 멈춘다. 작업별 표가 없으면 예전 저장소 루트 표의 일치 여부를 확인한다. 직접 검토 회차는 `work/review/` 아래 시도별로 분리한다.

기존 지도의 검토에는 verify.py record/prepare/finish가 남아 있다. 새 대표 기록의 완료에는 수동 --check PASS를 쓰지 않고 이 도구의 실제 실행 증거를 사용한다.

## 이미 정해진 계약을 뒤늦게 찾은 경우

잘못 미정으로 분류한 결과는 사용자에게 다시 묻는 대신 기존 독립 검토로 정정한다. 현재 미정은 도구가 만든 resolution-context.md에 있다. 제안 계획에는 해당 계약이 정한 기대값을 적는다.

```text
python3 .agents/skills/wf-review/verify.py prepare --request W/sources/0001.txt --output revised-plan.json --conditions W/resolution-context.md
python3 .agents/skills/wf-review/verify.py finish --round KEPT --check PASS < independent-answer.txt
python3 .agents/skills/wf-review/work.py record W --plan revised-plan.json --resolution-review KEPT
```

새 사용자 원문이 있다면 먼저 record로 보존한다. 현재 원문을 모두 --request로 전달하고, prepare가 만든 prompt_file을 부모 맥락 없는 독립 검토자에게 그대로 넘긴다. 검토자는 제안 계획의 결과가 이미 원문·계약으로 정해졌는지 해당 문장을 인용해 판단한다. 미정이 남으면 사용자에게 묻는다. 도구는 통과한 회차가 현재 원문·현재 미정·같은 제안 계획을 실제로 대조했는지 확인하고, 바뀐 근거의 옛 통과는 사용하지 않는다.
