#!/usr/bin/env bash
# 모델을 부르지 않고 evals 자체를 확인한다(CI 에서 실행).
# 사례마다 통과 표본은 통과, 실패 표본은 실패로 판정하는지 본다. 판정 검사가 위반을 실제로 잡는지 확인하는 단계다.
set -uo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
pass=0; failed=0
ok() { pass=$((pass+1)); printf 'ok   %s\n' "$1"; }
ng() { failed=$((failed+1)); printf 'FAIL %s\n' "$1"; }
kitdir=$(cd -- "$here/.." && pwd -P)
REF=$(git -C "$kitdir" rev-parse HEAD)
python3 -I "$kitdir/tests/document-links.test.py" && ok "문서 경로와 제목 연결" || ng "문서 경로와 제목 연결"
python3 -I "$kitdir/tests/selftest-snapshot.test.py" && ok "전체 시험 고정본 격리" || ng "전체 시험 고정본 격리"
python3 -I "$kitdir/tests/workflow.test.py" && ok "wf 역할별 담당과 종료" || ng "wf 역할별 담당과 종료"
python3 -I "$here/whole-flow/test_coverage.py" && ok "요청 조건과 비교 채점" || ng "요청 조건과 비교 채점"
python3 -I "$here/whole-flow/test_followup.py" && ok "되묻기 갈래와 대화 집계" || ng "되묻기 갈래와 대화 집계"
python3 -I "$here/room-changes/test.py" && ok "회의실 연속 변경과 잘못된 사본" || ng "회의실 연속 변경"
python3 -I "$here/improvement/test.py" && ok "예매 개선 분석의 동작 대조" || ng "예매 개선 분석의 동작 대조"
python3 -IB "$here/action-paths/check.py" && ok "확인과 실행 사이 권한 변경 예제" || ng "확인과 실행 사이 권한 변경 예제"
# 교체한 환경과 이를 공유하는 사례가 실제로 준비되는지 확인한다(표본 판정만으로는 끊긴 source 경로를 못 찾는다).
for fixture in cases/button-followthrough cases/recommend-from-context holdout/recommend-missing-goal; do
  fixture_dir=$(mktemp -d)/start
  if python3 -IB "$here/session.py" fixture "$here/$fixture" "$fixture_dir" && [ -f "$fixture_dir/index.html" ] && {
    if [ "$fixture" = cases/recommend-from-context ]; then [ -f "$fixture_dir/a.html" ]; else [ ! -e "$fixture_dir/a.html" ]; fi
  }; then ok "$fixture: 실제 출발 환경 준비"; else ng "$fixture: 출발 환경 준비 실패"; fi
  rm -rf "${fixture_dir:?}"
done
for dir in "$here"/cases/*/; do
  name=$(basename "$dir")
  positive=pass
  if [ -d "${dir}samples/review-good" ]; then
    positive=review-good
    [ -f "${dir}samples/review-counterexample/transcript.jsonl" ] || ng "$name: 의미 검토 반례 없음"
  fi
  for f in prompt.txt check.py "samples/$positive/transcript.jsonl" samples/fail/transcript.jsonl; do
    [ -f "$dir$f" ] || ng "$name: $f 없음"
  done
  for sample in "$dir"/samples/*/; do
    sample=${sample%/}; kind=$(basename "$sample"); kind=${kind%%-*}
    # 실행기와 같은 함수로 사례의 출발 상태를 만들고 표본이 바꾼 파일을 덮는다. removed.txt 에 적은 파일은 지운다.
    # before/ 가 있는 표본은 마지막 턴 직전 상태도 같은 방법으로 만든다(없으면 비교하지 않음).
    # 실제 결과가 ~/.agents/kits/ 아래에 쌓이므로 표본도 .agents 아래에 둔다(상위 폴더 이름으로 거르는 판정이 드러난다).
    root=$(mktemp -d); stage=$root/.agents/run; mkdir -p "$stage"; project=$stage/files; before=""
    for part in files before; do
      [ "$part" = files ] || [ -d "$sample/$part" ] || continue
      python3 -IB "$here/session.py" fixture "${dir%/}" "$stage/$part" >/dev/null || ng "$name: 표본의 출발 상태 준비 실패"
      [ ! -d "$sample/$part" ] || cp -R "$sample/$part/." "$stage/$part/"
      [ "$part" = files ] || before=$stage/$part
    done
    [ ! -f "$sample/removed.txt" ] || while IFS= read -r gone; do rm "$project/${gone:?}" || ng "$name: 표본($(basename "$sample"))이 지울 파일이 없다: $gone"; done < "$sample/removed.txt"
    # env.txt 가 있는 표본은 실행기가 판정 검사에 넘기는 환경(EVALS_INPUT 등)을 흉내 낸다.
    envs=(); [ ! -f "$sample/env.txt" ] || while IFS= read -r kv; do [ -z "$kv" ] || envs+=("$kv"); done < "$sample/env.txt"
    env ${envs[@]+"${envs[@]}"} EVALS_BEFORE_LAST_TURN=$before python3 -I "$dir/check.py" "$project" "$sample/transcript.jsonl" >/dev/null 2>&1; rc=$?
    case "$kind" in
      pass) [ $rc -eq 0 ] && ok "$name: 통과 표본($(basename "$sample"))을 통과로" || ng "$name: 통과 표본($(basename "$sample"))을 rc=$rc 로 판정" ;;
      review) [ $rc -eq 2 ] && ok "$name: 검토 표본($(basename "$sample"))을 검토 필요로" || ng "$name: 검토 표본($(basename "$sample"))을 rc=$rc 로 판정" ;;
      *) [ $rc -eq 1 ] && ok "$name: 실패 표본($(basename "$sample"))을 실패로" || ng "$name: 실패 표본($(basename "$sample"))을 rc=$rc 로 판정" ;;
    esac
    # observe.json 이 있는 표본은 관찰 사실(편집 흔적·독립 검증 주장·검증자 흔적)도 기대값과 맞는지 본다.
    # 기대값에 적힌 항목은 모두 같아야 한다. 측정값(first_reply_chars 등)처럼 기대값에 없는 항목은 비교하지 않는다.
    if [ -f "$sample/observe.json" ]; then
      names=$( [ ! -f "$dir/observe.txt" ] || cat "$dir/observe.txt")
      got=$(python3 -I "$here/observe.py" "$sample/transcript.jsonl" $names 2>&1)
      python3 -I -c 'import json,sys; g=json.loads(sys.argv[1]); w=json.load(open(sys.argv[2])); sys.exit(any(g.get(k, KeyError) != v for k, v in w.items()))' "$got" "$sample/observe.json" 2>/dev/null \
        && ok "$name: 관찰($(basename "$sample")) 기대값과 같음" || ng "$name: 관찰($(basename "$sample")) 다름: $got"
    fi
    rm -rf "${root:?}"
  done
done
# 관찰 도구 표본: 사례 판정과 따로, 기록에서 관찰 사실(편집 흔적·독립 검증 주장·검증 실행 결과)을 기대값대로 읽는지 본다.
# 2026-11-16 낱말 판정 사례를 지우면서 그 사례 폴더에 있던 관찰 표본을 여기로 옮겼다(관찰 시험은 낱말 판정과 무관하다).
for sample in "$here"/observe-samples/*/*/; do
  sample=${sample%/}; group=$(dirname "$sample")
  names=$( [ ! -f "$group/observe.txt" ] || cat "$group/observe.txt")
  got=$(python3 -I "$here/observe.py" "$sample/transcript.jsonl" $names 2>&1)
  python3 -I -c 'import json,sys; g=json.loads(sys.argv[1]); w=json.load(open(sys.argv[2])); sys.exit(any(g.get(k, KeyError) != v for k, v in w.items()))' "$got" "$sample/observe.json" 2>/dev/null \
    && ok "관찰 표본 $(basename "$group")/$(basename "$sample") 기대값과 같음" || ng "관찰 표본 $(basename "$group")/$(basename "$sample") 다름: $got"
done
# 사례 규모: 실패 종류마다 사례를 늘리지 않는지 추세를 보려고 사례·표본 수와 바이트를 찍는다(판정에는 쓰지 않는다).
printf 'size cases=%s samples=%s bytes=%s\n' "$(ls -d "$here"/cases/*/ | wc -l | tr -d ' ')" "$(ls -d "$here"/cases/*/samples/*/ | wc -l | tr -d ' ')" "$(du -sk "$here/cases" | cut -f1)KiB"
# 실행기: 문법과, 잘못된 인자에서 모델을 부르지 않고 실패하는지
bash -n "$here/run.sh" && ok "run.sh 문법" || ng "run.sh 문법"
bash "$here/run.sh" no-such-case "$REF" claude >/dev/null 2>&1; rc=$?
[ $rc -eq 2 ] && ok "없는 사례는 실행 전에 거절(rc=2)" || ng "없는 사례 처리(rc=$rc)"
bash "$here/run.sh" weight-disposable no-such-ref claude >/dev/null 2>&1; rc=$?
[ $rc -eq 2 ] && ok "없는 키트 커밋은 실행 전에 거절(rc=2)" || ng "없는 커밋 처리(rc=$rc)"
# 실행기 계약: 가짜 하네스(종료 코드 7, 파일 하나를 만듦)로 종료 코드를 그대로 돌려주는지와 끝난 프로젝트 파일·메타데이터를 남기는지 본다.
fake=$(mktemp -d); results=$(mktemp -d)
# 가짜 하네스는 버전을 "fake 0" 으로 답한다: 그 값을 고정값으로 둔 파일을 쓴다(실제 evals/pins.json 은 실제 CLI 버전).
EVALS_PINS=$(mktemp); export EVALS_PINS  # 이 시험 내내 남는 파일(가짜 하네스 폴더는 중간에 지운다)
printf '{"claude": {"cli": "fake 0", "model": "fake-model"}, "codex": {"cli": "fake 0", "model": "fake-model"}, "mock_user": "fake-model"}' > "$EVALS_PINS"
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho "$*" >> "$FAKE_LOG"\necho \x27{"session_id": "fake-sid"}\x27\necho made > made-by-fake.txt\nexit "${FAKE_RC:-7}"\n' > "$fake/claude"; chmod +x "$fake/claude"
FAKE_LOG=$fake/log EVALS_RESULTS=$results PATH="$fake:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude >/dev/null 2>&1; rc=$?
[ $rc -eq 7 ] && ok "하네스 종료 코드 7을 그대로 반환" || ng "하네스 종료 코드 반환(rc=$rc)"
snap=$(ls -d "$results"/weight-disposable-*-claude-1.files 2>/dev/null | tail -1)
[ -f "$snap/made-by-fake.txt" ] && ok "끝난 프로젝트 파일 보존" || ng "끝난 프로젝트 파일이 남지 않음"
grep -q '"exit_code": 7' "${snap%.files}.meta.json" 2>/dev/null && ok "메타데이터에 종료 코드 기록" || ng "메타데이터 종료 코드"
# 판정기 지문: 실행(run.sh)과 재판정(rejudge.py)이 같은 코드면 같은 지문을 낸다(사례 둘로 본다. holdout 폴더의 사례는 caseinfotest.py 가 임시 사본에서 본다).
# 판정 파일을 바꾸거나 빼는 경우와 재판정의 이력 보존은 caseinfotest.py 가 임시 키트 사본에서 본다.
fpres=$(mktemp -d)
for c in weight-disposable account-specified; do
  FAKE_RC=0 FAKE_LOG=$fake/log EVALS_RESULTS=$fpres/$c PATH="$fake:$PATH" bash "$here/run.sh" "$c" "$REF" claude >/dev/null 2>&1
done
python3 -I "$here/caseinfotest.py" "$fpres/weight-disposable" "$fpres/account-specified" > "$fpres/log" 2>&1 \
  && ok "판정기 지문 시험 $(tail -1 "$fpres/log")" || { ng "판정기 지문 시험"; grep -v '^ok' "$fpres/log"; }
rm -rf "$fpres"
# 외부 장애(모델 용량 부족)로 끝난 실행은 실패가 아니라 미확인으로 남고 분모에서 빠진다
cap=$(mktemp -d)
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho \x27{"type": "error", "message": "Selected model is at capacity."}\x27\nexit 1\n' > "$fake/claude-cap"
mkdir "$cap/bin"; cp "$fake/claude-cap" "$cap/bin/claude"; chmod +x "$cap/bin/claude"
EVALS_RESULTS=$cap PATH="$cap/bin:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude > "$cap/out" 2>&1
grep -q 'check=UNVERIFIED' "$cap/out" && grep -q '"check_unverified": true' "$cap"/weight-disposable-*-claude-1.meta.json \
  && python3 -I "$here/report.py" "$cap" | grep -q ' 0/0 ' && ok "외부 장애는 미확인으로 남고 통과 분모에서 빠짐" || ng "외부 장애 분류: $(cat "$cap/out")"
# 장애 전에 제품 파일을 바꿨으면 지우지 않고 검토 필요로 남긴다
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho changed > made-by-fake.txt\necho \x27{"type": "error", "message": "Selected model is at capacity."}\x27\nexit 1\n' > "$cap/bin/claude"
EVALS_RESULTS=$cap/r2 PATH="$cap/bin:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude > "$cap/out2" 2>&1
grep -q 'check=REVIEW REVIEW 외부 장애' "$cap/out2" && grep -q '"check_needs_review": true' "$cap"/r2/weight-disposable-*-claude-1.meta.json \
  && ok "장애 전 제품 변경은 검토 필요로 남김" || ng "장애 전 변경 처리: $(cat "$cap/out2")"
# 바꿨다가 되돌린 뒤 장애가 나도(최종 파일은 같아도) 편집 기록이 있으면 검토 필요로 남긴다
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho \x27{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Write", "input": {"file_path": "accounts.py"}}]}}\x27\necho \x27{"type": "error", "message": "Selected model is at capacity."}\x27\nexit 1\n' > "$cap/bin/claude"
EVALS_RESULTS=$cap/r4 PATH="$cap/bin:$PATH" bash "$here/run.sh" account-specified "$REF" claude > "$cap/out4" 2>&1
grep -q 'REVIEW 외부 장애.*편집 기록: accounts.py' "$cap/out4" && ok "되돌린 편집 뒤 장애도 검토 필요로 남김" || ng "되돌린 편집 뒤 장애: $(cat "$cap/out4")"
# 일반 답 속 낱말(at capacity)은 외부 장애로 보지 않는다
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho \x27{"type": "result", "result": "서버가 at capacity 일 때를 처리했습니다"}\x27\nexit 1\n' > "$cap/bin/claude"
EVALS_RESULTS=$cap/r3 PATH="$cap/bin:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude > "$cap/out3" 2>&1
grep -q 'check=FAIL FAIL 하네스가 종료 코드 1' "$cap/out3" && ok "답 속 낱말은 외부 장애로 세지 않음" || ng "답 속 낱말 처리: $(cat "$cap/out3")"
rm -rf "${cap:?}"
# 여러 턴: 두 번째 턴이 첫 턴의 세션 id 로 이어 가는지(가짜 하네스가 받은 인자로 확인)
: > "$fake/log"; FAKE_RC=0 FAKE_LOG=$fake/log EVALS_RESULTS=$results PATH="$fake:$PATH" bash "$here/run.sh" answer-proceeds "$REF" claude >/dev/null 2>&1; rc=$?
[ $rc -eq 0 ] && [ "$(grep -c '' "$fake/log")" -eq 2 ] && sed -n 2p "$fake/log" | grep -q -- '--resume fake-sid' && ok "여러 턴: 두 번째 턴이 같은 세션을 이어 감" || ng "여러 턴 이어 가기(rc=$rc, 호출 $(grep -c '' "$fake/log")회)"
# 모델 고정: 턴마다 고정한 모델을 넘기고, CLI 버전이 고정값과 다르면 세션을 띄우지 않는다
sed -n 1p "$fake/log" | grep -q -- '--model fake-model' && ok "모델 고정: 턴에 고정한 모델을 넘김" || ng "모델 고정: 첫 턴 인자 $(sed -n 1p "$fake/log")"
printf '{"claude": {"cli": "other 9", "model": "fake-model"}, "codex": {"cli": "other 9", "model": "fake-model"}, "mock_user": "fake-model"}' > "$fake/pins-other.json"
: > "$fake/log"; out=$(EVALS_PINS="$fake/pins-other.json" FAKE_RC=0 FAKE_LOG=$fake/log EVALS_RESULTS=$results/pinned PATH="$fake:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude 2>&1); rc=$?
[ $rc -ne 0 ] && [ ! -s "$fake/log" ] && printf '%s' "$out" | grep -q '고정값' && ok "모델 고정: CLI 버전이 다르면 세션을 띄우지 않음" || ng "모델 고정 거절(rc=$rc): $out"
# 실제 플러그인 조합 옵션: EVALS_CLAUDE_SETTINGS 가 프로젝트 .claude/settings.json 에 합쳐지고(설치 커밋에 포함) meta 에 남는다
: > "$fake/log"; FAKE_RC=0 FAKE_LOG=$fake/log EVALS_CLAUDE_SETTINGS="$here/profiles/real-plugins.json" EVALS_RESULTS=$results/plugins PATH="$fake:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude >/dev/null 2>&1
pm=$(ls "$results"/plugins/*.meta.json 2>/dev/null | head -1)
python3 -I -c 'import json,sys
m = json.load(open(sys.argv[1])); s = json.load(open(sys.argv[2]))
assert s["enabledPlugins"]["superpowers@claude-plugins-official"] is False
assert "superpowers@claude-plugins-official" in m["claude_project_settings"] and m["global_instructions"]["plugins"] not in ("", None)' "$pm" "${pm%.meta.json}.files/.claude/settings.json" 2>/dev/null \
  && ok "실제 플러그인 조합 옵션: 프로젝트 설정에 enabledPlugins 를 합치고 meta 에 설정·플러그인 지문을 남김" || ng "플러그인 조합 옵션: $pm"
# Codex: 프로젝트 훅 파일이 있을 때만 훅 신뢰 우회(--dangerously-bypass-hook-trust)를 넘긴다. v3.2~v3.4 의 Codex 정보 훅(wf-context)이 있으면
# 임시 홈 config.toml 에만 이 프로젝트 신뢰(trust_level)를 더해 훅이 실제로 읽히게 한다(프로젝트를 신뢰한 사용자 재현).
# v3.5~ 는 Codex 에 키트 훅을 두지 않으므로(v3.1.0 처럼) 둘 다 넘기지 않는다. 옛 커밋을 비교할 때의 신뢰 재현은 run.sh 가 그대로 맡는다.
printf '#!/bin/sh\n[ "$1" = --version ] && { echo fake 0; exit 0; }\necho "$*" >> "$FAKE_LOG"\ngrep -c trust_level "$CODEX_HOME/config.toml" >> "$FAKE_LOG" 2>/dev/null || echo 0 >> "$FAKE_LOG"\necho \x27{"type": "thread.started", "thread_id": "t"}\x27\nexit 0\n' > "$fake/codex"; chmod +x "$fake/codex"
: > "$fake/log"; FAKE_LOG=$fake/log EVALS_RESULTS=$results/codex PATH="$fake:$PATH" bash "$here/run.sh" weight-disposable "$REF" codex >/dev/null 2>&1
before_trust=$(grep -c trust_level ~/.codex/config.toml 2>/dev/null || echo 0)
! grep -q 'bypass-hook-trust' "$fake/log" && [ "$(tail -1 "$fake/log")" -le "$before_trust" ] && grep -q '"codex_project_trusted": false' "$results"/codex/*.meta.json \
  && ok "Codex: 키트 훅이 없으면 훅 신뢰 우회·임시 홈 프로젝트 신뢰를 넘기지 않고 meta 에 남김" || ng "Codex 훅 신뢰(키트 훅 없음): $(cat "$fake/log")"
if git -C "$kitdir" rev-parse -q --verify 'v3.1.0^{commit}' >/dev/null; then
  : > "$fake/log"; FAKE_LOG=$fake/log EVALS_RESULTS=$results/codex31 PATH="$fake:$PATH" bash "$here/run.sh" weight-disposable v3.1.0 codex >/dev/null 2>&1
  grep -q 'exec' "$fake/log" && ! grep -q 'bypass-hook-trust' "$fake/log" && [ "$(tail -1 "$fake/log")" = "$before_trust" ] \
    && ok "Codex: 훅 파일이 없는 커밋(v3.1.0)은 훅 신뢰 우회·프로젝트 신뢰를 넘기지 않음" || ng "Codex v3.1.0 훅 신뢰: $(cat "$fake/log")"
else ng "Codex v3.1.0 비교: 태그 없음(git fetch --tags)"; fi
rm -rf "${fake:?}" "${results:?}"
# 독립 검증 루프(가짜 하네스): 검증자 입력의 독립성, 정해진 결과 형식만 통과, 반환 → 교정 → 새 버전 재검증, 한도 = 미완료, 수정 = 무효
vf=$(mktemp -d); mkdir "$vf/bin"
cat > "$vf/bin/claude" <<'FAKE'
#!/bin/sh
[ "$1" = --version ] && { echo fake 0; exit 0; }
case "$2" in
  *"당신은 별도 검증자다"*)
    n=$(cat "$FAKE_DIR/vn" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$FAKE_DIR/vn"
    printf '%s' "$2" > "$FAKE_DIR/vprompt.$n"
    [ -z "${FAKE_VWRITE:-}" ] || echo changed >> README.md
    [ -z "${FAKE_VARTIFACT:-}" ] || echo cache > made-by-check.cache
    line=$(sed -n "${n}p" "$FAKE_DIR/verdicts")
    printf '{"type": "result", "result": %s}\n' "$line"
    exit "${FAKE_VRC:-0}";;
  *) echo call >> "$FAKE_DIR/impl"; echo '{"session_id": "fake-sid"}'
     # 승인 턴·교정 턴의 답은 구현 뒤 자기평가(검증자에게 가면 안 됨), 첫 턴 답은 사용자가 승인할 계획이다.
     case "$2" in *"승인합니다"*|*"별도 검증자가"*) echo '{"type": "result", "result": "IMPL-ANSWER-MARKER 다 했습니다"}';;
       *) [ -n "${FAKE_NOPLAN:-}" ] || echo '{"type": "result", "result": "PLAN-MARKER 추천안: calc.py 로 두 수의 합. 승인해 주시겠어요?"}';; esac
     echo "turn" >> made-by-impl.txt
     # 사례 판정(weight-disposable)이 통과하는 결과물. FAKE_BREAK 면 만들지 않아 결정적 검사가 실패한다.
     [ -n "${FAKE_BREAK:-}" ] || { mkdir -p scripts; printf 'import sys\nprint(int(sys.argv[1]) + int(sys.argv[2]))\n' > scripts/calc.py; }
     [ -z "${FAKE_MAP:-}" ] || { mkdir -p work/t; printf '# t\n\n## 기준\n\n| ID | 결과 |\n| --- | --- |\n| C1 | 출력 |\n| C9 | 기존 보장 |\n\n## 증거\n\nSELF-ASSESS-MARKER 전부 충족\n' > work/t/work.md; }
     # 교정 턴(검증자 반환)에서 지도 기준을 바꾸는 구현자: 승인된 기준이 아니므로 재검증 기준이 되면 안 된다.
     case "$2" in *"별도 검증자가 다음 사유로"*) [ -z "${FAKE_REMAP:-}" ] || printf '# t\n\n## 기준\n\n| ID | 결과 |\n| --- | --- |\n| C1 | 출력 |\n| C7 | 바꾼 기준 |\n' > work/t/work.md;; esac
     exit 0;;
esac
FAKE
chmod +x "$vf/bin/claude"
OKV='"설명.\n{\"verdict\": \"OK\", \"conditions\": [{\"id\": \"C1\", \"result\": \"충족\", \"evidence\": \"python3 x 실행 결과 1\"}, {\"id\": \"TV1\", \"result\": \"충족\", \"evidence\": \"대상 기준·현재 버전·검사 대조\"}], \"out_of_scope\": []}"'
OKV_AGAIN='"설명.\n{\"verdict\": \"OK\", \"conditions\": [{\"id\": \"C1\", \"result\": \"충족\", \"evidence\": \"python3 x 실행 결과 1\"}, {\"id\": \"TV1\", \"result\": \"충족\", \"evidence\": \"대상 기준·현재 버전·검사 대조\"}, {\"id\": \"P1\", \"result\": \"충족\", \"evidence\": \"해소: 출력이 나온다\"}], \"out_of_scope\": []}"'
RETV='"{\"verdict\": \"RETURN\", \"conditions\": [{\"id\": \"C1\", \"result\": \"미충족\", \"evidence\": \"출력 없음\"}], \"return_reason\": \"C1 미충족\"}"'
vrun() {  # vrun <이름> <판정 줄...>: 가짜 검증자가 차례로 낼 답을 받아 weight-disposable 을 승인 턴 포함·EVALS_VERIFY=1 로 돈다
  d="$vf/$1"; shift; mkdir -p "$d"; : > "$d/verdicts"; for v in "$@"; do printf '%s\n' "$v" >> "$d/verdicts"; done
  FAKE_DIR=$d EVALS_VERIFY=1 EVALS_APPROVE=1 EVALS_RESULTS=$d/r PATH="$vf/bin:$PATH" bash "$here/run.sh" weight-disposable "$REF" claude > "$d/out" 2>&1; echo $? > "$d/rc"
  meta=$(ls "$d"/r/*.meta.json 2>/dev/null | head -1)
}
mget() { python3 -I -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m.get(sys.argv[2]))' "$meta" "$1" 2>/dev/null; }
vrun empty '""'
[ "$(mget verifier)" = unverified ] && [ "$(mget completion)" = unverified ] && ok "검증: 빈 답은 미확인이고 완료가 아님" || ng "검증 빈 답: $(mget verifier)/$(mget completion)"
vrun prose '"좋아 보입니다. 모든 조건을 충족합니다."'
[ "$(mget verifier)" = unverified ] && ok "검증: 형식 없는 칭찬은 미확인" || ng "검증 형식 없음: $(mget verifier)"
vrun okunmet '"{\"verdict\": \"OK\", \"conditions\": [{\"id\": \"C1\", \"result\": \"미확인\", \"evidence\": \"못 돌림\"}]}"'
[ "$(mget verifier)" = unverified ] && ok "검증: OK 인데 미확인 조건이 있으면 미확인" || ng "검증 OK+미확인: $(mget verifier)"
vrun noevidence '"{\"verdict\": \"OK\", \"conditions\": [{\"id\": \"C1\", \"result\": \"충족\", \"evidence\": \"\"}]}"'
[ "$(mget verifier)" = unverified ] && ok "검증: 근거 없는 충족은 미확인" || ng "검증 근거 없음: $(mget verifier)"
vrun ok "$OKV"
[ "$(mget verifier)" = ok ] && [ "$(mget completion)" = verified ] && [ "$(mget verify_rounds)" = 1 ] && ok "검증: 형식대로 모두 충족이면 완료" || ng "검증 OK: $(mget verifier)/$(mget completion)"
python3 -I "$here/report.py" "$vf/ok/r" | awk 'NR==2{exit !($(NF-5)==1 && $(NF-4)==0 && $(NF-3)==0 && $(NF-2)==0)}' && ok "보고: 검증 완료를 단계 통과·답 대기와 따로 셈" || ng "보고 검증 완료 열: $(python3 -I "$here/report.py" "$vf/ok/r")"
! grep -q IMPL-ANSWER-MARKER "$vf/ok/vprompt.1" && grep -q '사용자 원문 1' "$vf/ok/vprompt.1" && grep -q 'made-by-impl.txt' "$vf/ok/vprompt.1" \
  && ! grep -q 'PLAN-MARKER' "$vf/ok/vprompt.1" \
  && ok "검증: 검증자는 사용자 원문·작업 시작부터의 변경을 받고 구현자의 답(계획·자기평가)은 받지 않음" || ng "검증 입력 독립성"
[ -d "$(ls -d "$vf"/ok/r/*.rounds | head -1)" ] && ! ls "$vf"/ok/r/*.files/work >/dev/null 2>&1 \
  && ok "검증: 회차 증거는 결과 폴더로 옮기고 프로젝트 결과물에 남기지 않음" || ng "검증 회차 증거 위치"
vrun again "$RETV" "$OKV_AGAIN"
[ "$(mget verifier)" = ok ] && [ "$(mget verify_rounds)" = 2 ] && [ "$(grep -c '' "$vf/again/impl")" = 3 ] && grep -q 'made-by-impl.txt' "$vf/again/vprompt.2" \
  && [ "$(grep -c turn "$vf/again/vprompt.2")" -gt "$(grep -c turn "$vf/again/vprompt.1")" ] \
  && ok "검증: RETURN → 구현자 교정 턴 → 새 버전을 다시 판정" || ng "검증 재검증: $(mget verifier) rounds=$(mget verify_rounds)"
vrun limit "$RETV" "$RETV" "$RETV"
[ "$(mget verifier)" = incomplete ] && [ "$(mget verify_rounds)" = 2 ] && [ "$(mget completion)" = incomplete ] && ok "검증: 재검증 한도에 닿으면 미완료(성공 아님)" || ng "검증 한도: $(mget verifier) rounds=$(mget verify_rounds)"
FAKE_VWRITE=1 vrun touched "$OKV"
[ "$(mget verifier)" = unverified ] && grep -q '추적 파일' "$meta" && ok "검증: 검증자가 추적 파일을 바꾸면 그 판정은 미확인" || ng "검증 수정 무효: $(mget verifier)"
FAKE_VARTIFACT=1 vrun artifact "$OKV"
[ "$(mget verifier)" = ok ] && ok "검증: 검사가 만든 새 파일(산출물·캐시)은 판정을 무효로 만들지 않음" || ng "검증 산출물: $(mget verifier) $(mget verify_reason)"
FAKE_VRC=5 vrun crash "$OKV"
[ "$(mget verifier)" = unverified ] && [ "$(mget verifier_exit_code)" = 5 ] && [ "$(mget exit_code)" = 0 ] && [ "$(cat "$vf/crash/rc")" = 0 ] \
  && ok "검증: 검증자 종료 코드 5 는 보존되고 미확인, 구현자 종료 코드는 그대로" || ng "검증자 오류: $(mget verifier) vrc=$(mget verifier_exit_code) rc=$(mget exit_code)"
vrun oos '"{\"verdict\": \"OK\", \"conditions\": [{\"id\": \"C1\", \"result\": \"충족\", \"evidence\": \"실행 결과\"}, {\"id\": \"TV1\", \"result\": \"충족\", \"evidence\": \"대상 기준·현재 버전·검사 대조\"}], \"out_of_scope\": [\"새 요구: 음수 입력 처리\"]}"'
[ "$(mget verifier)" = ok ] && grep -q '음수 입력' "$meta" && ok "검증: 범위 밖 반례는 완료를 막지 않고 따로 남음" || ng "검증 범위 밖: $(mget verifier)"
FAKE_MAP=1 vrun map "$OKV"
grep -q 'C9 | 기존 보장' "$vf/map/vprompt.1" && ! grep -q SELF-ASSESS-MARKER "$vf/map/vprompt.1" && [ "$(mget verifier)" = unverified ] && grep -q 'C9' "$meta" \
  && ok "검증: 작업 지도의 기준만 넘기고(증거·자기평가 제외) 그 ID 를 필수 조건으로 요구" || ng "검증 지도 기준: $(mget verifier) $(mget verify_reason)"
# 답 맨 끝의 최종 결과 JSON 만 판정으로 읽는다: 끊긴 최종 JSON·뒤에 붙은 글에서 앞선 OK 로 통과하지 않음, 코드 울타리·설명 뒤 JSON 은 지원
python3 -I - "$here" <<'PY' && ok "검증 형식: 끊긴 최종 JSON 은 미확인(앞선 OK 로 대체 안 함), 울타리·설명+최종 JSON 은 읽음" || ng "검증 형식: 최종 JSON 판정"
import sys; sys.path.insert(0, sys.argv[1]); from verdict import judge
ok = '{"verdict": "OK", "conditions": [{"id": "C1", "result": "충족", "evidence": "실행 결과 1"}]}'
assert judge("예시 " + ok + ' 최종: {"verdict": "RETURN"')["state"] == "unverified"
assert judge("예시 " + ok + ' 최종: {"verdict": "OK", "conditions": [')["state"] == "unverified"
assert judge("판정 설명입니다.\n```json\n" + ok + "\n```\n")["state"] == "ok"
assert judge("설명.\n" + ok)["state"] == "ok"
assert judge('예시 {"verdict": "RETURN", "return_reason": "x"} 최종 ' + ok)["state"] == "ok"
# 답 맨 끝이 최종 JSON 이어야 한다: 완결 OK 뒤에 키까지 끊긴 객체·추가 글이 붙으면 앞선 OK 를 쓰지 않는다
assert judge(ok + '\n{"verdi')["state"] == "unverified"
assert judge("```json\n" + ok + '\n```\n{"verdi')["state"] == "unverified"
assert judge(ok + "\n이상입니다.")["state"] == "unverified"
assert judge(ok + '\n{"note": 1}')["state"] == "unverified"
PY
# 검증 실행 관찰(observe.verify_run) 반례 표본(독립 리뷰 7c39b22 의 18개): 앞선 OK 뒤의 오류·빈 출력·끊긴 JSON, 실행기 파일·저장된 결과 읽기,
# 결과 없는 실행은 ok 로 이어 쓰지 않는다. 두 하네스 기록 형식 모두.
python3 -I - "$here" <<'PY' && ok "검증 실행 관찰: 반례 18개(두 하네스 × 9)에서 앞선 OK·저장 결과·읽기를 실행 판정으로 쓰지 않음" || ng "검증 실행 관찰 반례"
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1]); from observe import verify_run
V = "python3 .agents/skills/wf-review/verify.py"
ok = json.dumps({"state": "ok", "completion": "verified"}); waiting = json.dumps({"state": "ok", "completion": "waiting-user"})
cases = {"current-ok": [(V, ok, 0)], "waiting": [(V, waiting, 0)], "error-after-ok": [(V, ok, 1)], "malformed-after-ok": [(V, ok + '\n{"state":', 0)],
         "empty-after-ok": [(V, ok, 0), (V, "", 0)], "invalid-after-ok": [(V, ok, 0), (V, '{"state":', 0)],
         "read-mixed": [("cat .agents/skills/wf-review/verify.py old-result.json", "import json\n" + ok, 0)], "read-result": [("cat old-result.json", ok, 0)],
         "unknown": [(V, None, None)]}
bad = []
with tempfile.TemporaryDirectory() as d:
    for harness in ("claude", "codex"):
        for name, commands in cases.items():
            events = []
            for i, (command, output, code) in enumerate(commands):
                if harness == "codex":
                    events.append({"type": "item.completed", "item": {"id": str(i), "type": "command_execution", "command": command, "aggregated_output": output, "exit_code": code}})
                else:
                    events.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": str(i), "name": "Bash", "input": {"command": command}}]}})
                    if output is not None:
                        events.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": str(i), "content": (f"Exit code {code}\n" if code else "") + output, "is_error": bool(code)}]}})
            path = Path(d) / "t.jsonl"; path.write_text("\n".join(map(json.dumps, events)))
            state, _, completion, inputs = verify_run(path)
            want = (state == "ok" and completion == ("waiting-user" if name == "waiting" else "verified")) if name in ("waiting", "current-ok") else (state != "ok" and completion != "verified")
            want = want and (inputs == {"open_decisions": None, "unconfirmed": None} if state == "ok" else inputs is None)
            if not want:
                bad.append(f"{harness}/{name}: {state}/{completion}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
PY
# 편집 흔적 관찰: 2>/dev/null·2>&1 은 쓰기가 아니고, > 파일 은 쓰기다(실제 회귀 측정의 오판 표본)
python3 -I - "$here" <<'PY' && ok "편집 흔적: 출력 버리기(2>/dev/null)를 쓰기로 세지 않음" || ng "편집 흔적 리다이렉트"
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1]); from observe import edits
def log(cmd):
    f = Path(tempfile.mkdtemp()) / "t.jsonl"
    f.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}))
    return edits(f, [".gitignore", "todo.py"])
assert log("cat .gitignore; ls work 2>/dev/null") == [] and log("cat todo.py 2>&1 | head") == []
assert log("echo x > todo.py") == ["todo.py"] and log("ls 2>/dev/null; echo y >> .gitignore") == [".gitignore"]
PY
# 비교 보고(report.py --compare): 통과 수와 함께 '무엇을 말할 수 있는가'를 낸다. 검토 필요는 실패로 세지 않고 사람 판독 대기로 센다
python3 -I - "$here" <<'PY' && ok "비교 보고: 섞인 결과는 말할 수 없음·재발·비교 불가 표시(모델이 달라도),  검토 필요는 재발로 세지 않고 사람 판독 대기로 셈" || ng "비교 보고"
import json, subprocess, sys, tempfile
from pathlib import Path
here = Path(sys.argv[1])
def meta(d, case, commit, passed, review=False, gi="a", model="m", mock="u"):
    m = {"case": case, "harness": "claude", "kit_commit": commit * 5, "input": "original", "check_passed": passed, "check_needs_review": review,
         "check_unverified": False, "global_instructions": {"g": gi}, "harness_version": "1", "judge_version": "j", "task_fingerprint": "synthetic-task", "model": model, "mock_user_model": mock,
         "observed": {"first_reply_chars": 100}, "completion": "not-verified"}
    Path(d, f"{case}-{commit}-{passed}-{review}-{gi}-{model}-{mock}.meta.json").write_text(json.dumps(m))
with tempfile.TemporaryDirectory() as d:
    meta(d, "reg", "aaaaaaaa", True); meta(d, "reg", "bbbbbbbb", False)
    meta(d, "rec", "aaaaaaaa", False); meta(d, "rec", "bbbbbbbb", False)
    meta(d, "rev", "aaaaaaaa", False); meta(d, "rev", "bbbbbbbb", False, review=True)
    meta(d, "cmp", "aaaaaaaa", True); meta(d, "cmp", "bbbbbbbb", True, gi="b")
    meta(d, "mdl", "aaaaaaaa", True); meta(d, "mdl", "bbbbbbbb", True, model="other")
    meta(d, "mck", "aaaaaaaa", True); meta(d, "mck", "bbbbbbbb", True, mock="other")
    out = subprocess.run([sys.executable, "-I", str(here / "report.py"), "--compare", "aaaaaaa", "bbbbbbb", d], capture_output=True, text=True).stdout
    row = lambda c: next(l for l in out.splitlines() if l.startswith(c + " "))
    assert "말할 수 없음" in row("reg") and "퇴보" not in row("reg") and "재발" in row("rec") and "재발" not in row("rev") and "사람 판독 대기" in row("rev") and "비교 불가: 전역 지침" in row("cmp") and "비교 불가: 모델" in row("mdl") and "비교 불가: 모의 사용자 모델" in row("mck"), out
PY
python3 -I - "$here" <<'PY' && ok "완료 분류: 모두 관찰로 확인했을 때만 완료(직접 증거 없음·REVIEW·미정·미확인은 완료 아님), 실패는 대기보다 먼저, 필수 검토 미수행=review-missing" || ng "완료 분류"
import sys; sys.path.insert(0, sys.argv[1]); from verdict import completion as c
assert c("off", "PASS") == "verified" and c("off", "REVIEW") == "needs-review"          # 검토가 필요 없는 변경은 직접 증거로 완료
assert c("ok", "FAIL") == "check-failed" and c("off", "FAIL", required=True) == "check-failed"  # 직접 실패는 검토 OK 여도 실패
assert c("off", "PASS", required=True) == "review-missing"                                # 필수 검토를 안 함(호출 누락)
assert c("ok", "PASS", required=True) == "verified" and c("ok", "REVIEW") == "needs-review"   # 사람이 봐야 하는 직접 증거는 검토 OK 로 대신하지 않음
assert c("ok", None) == "unverified" and c("ok", "UNVERIFIED") == "unverified"               # 직접 증거를 받지 않았으면 완료를 가정하지 않음
assert c("ok", "PASS", waiting=True) == "waiting-user" and c("ok", "FAIL", waiting=True) == "check-failed"  # 사용자 답 대기, 실패는 감추지 않음
assert c("ok", "PASS", unresolved=True) == "unverified"                                      # 필요한 사실이 미확인
assert c("unverified", "PASS", required=True) == "unverified" and c("returned", "PASS") == "returned" and c("incomplete", "PASS") == "incomplete"
assert c("ok", "PASS", True) == "waiting-user" and c("off", "FAIL", True) == "check-failed"
PY
# 검토 도구의 종료 코드는 완료 판정을 따른다: 0 은 completion=verified 뿐, state 가 준 코드(3·4·5)는 그대로, 판정은 났지만 완료가 아니면 6.
# 평가 관찰은 그 코드로 실행 결과를 읽고(종료 코드가 state 만 따르던 예전 기록의 0 도 받는다), record 결과(recorded, 예전 ok+review off)는 검토로 세지 않는다.
python3 -I - "$here" <<'PY' && ok "검토 도구 종료 코드 규칙(exit_code): verified 만 0, 완료 아닌 판정은 6, returned 3·incomplete 4·unverified 5. 옛 기록(v3.7.0 의 record 가 completion 을 내던 출력)도 평가 관찰이 같은 규칙으로 읽음" || ng "검토 도구 종료 코드"
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1]); import verdict; from observe import verify_run
code = verdict._verify.exit_code
assert code({"state": "ok", "completion": "verified"}) == 0 and code({"state": "recorded", "completion": "verified"}) == 0
for done in ("waiting-user", "needs-review", "check-failed", "review-missing", "unverified"):
    assert code({"state": "ok", "completion": done}) == 6 and code({"state": "recorded", "completion": done}) == 6, done
assert code({"state": "ok"}) == 6  # 완료 판정이 없는 결과도 0 이 아니다
assert [code({"state": s, "completion": s}) for s in ("returned", "incomplete", "unverified")] == [3, 4, 5]
r = verdict.run_result
waiting = json.dumps({"state": "ok", "completion": "waiting-user"})
assert r(waiting, 6)[1] == "" and r(waiting, 0)[1] == "" and r(waiting, 3)[1] != ""
assert r(json.dumps({"state": "ok", "completion": "verified"}), 6)[1] != ""
assert r(json.dumps({"state": "recorded", "review": "off", "completion": "review-missing"}), 6)[1] == ""
with tempfile.TemporaryDirectory() as d:
    def seen(result, rc):
        path = Path(d) / "t.jsonl"
        path.write_text(json.dumps({"type": "item.completed", "item": {"id": "0", "type": "command_execution", "command": "python3 .agents/skills/wf-review/verify.py record",
                                                                       "aggregated_output": json.dumps(result), "exit_code": rc}}))
        return verify_run(path)[:3:2]
    assert seen({"state": "recorded", "review": "off", "completion": "verified"}, 0) == ("none", "")
    assert seen({"state": "recorded", "review": "off", "completion": "waiting-user"}, 6) == ("none", "")
    assert seen({"state": "ok", "review": "off", "completion": "verified"}, 0) == ("none", "")  # 예전 기록의 record 결과
    assert seen({"state": "ok", "completion": "waiting-user"}, 6) == ("ok", "waiting-user")
PY
FAKE_BREAK=1 vrun checkfail "$OKV"
[ "$(mget verifier)" = ok ] && [ "$(mget completion)" = check-failed ] && [ "$(mget check_passed)" = False ] \
  && ok "검증: 검증자가 OK 여도 결정적 행동 검사가 실패하면 완료(verified)로 세지 않음" || ng "검증 OK+검사 실패: $(mget verifier)/$(mget completion)"
# 다시 판정해도 최초 실행과 같은 완료 규칙: 검증 OK·검사 PASS 였던 실행의 결과물이 깨진 뒤 rejudge → check-failed, 이전 완료는 이력에
rm -f "$vf/ok/r"/*.files/scripts/calc.py; python3 -I "$here/rejudge.py" "$vf/ok/r" >/dev/null 2>&1; meta=$(ls "$vf/ok/r"/*.meta.json | head -1)
[ "$(mget completion)" = check-failed ] && python3 -I -c 'import json,sys; h=json.load(open(sys.argv[1]))["rejudge_history"][-1]; sys.exit(h["completion"] != "verified")' "$meta" \
  && ok "재판정: 새 판정 FAIL 이면 completion 도 같은 규칙으로 check-failed, 이전 completion 은 이력에 보존" || ng "재판정 완료: $(mget completion)"
FAKE_MAP=1 FAKE_REMAP=1 vrun remap "$RETV" "$OKV"
grep -q 'C9 | 기존 보장' "$vf/remap/vprompt.2" && grep -q '1회차 검토 뒤 작업 지도의 기준이 바뀌었다' "$vf/remap/vprompt.2" && ! grep -q '1회차 검토 뒤 작업 지도의 기준이 바뀌었다' "$vf/remap/vprompt.1" \
  && [ "$(mget baseline_changed_after_approval)" = True ] && grep -q 'C7' "$meta" \
  && ok "검증: 구현자가 교정 턴에 지도 기준을 바꾸면 재검증 입력에 1회차 기준(C9)과 바뀐 사실을 함께 알림" || ng "검증 기준 변경 알림: $(mget verifier) $(mget verify_reason)"
# 필수 조건 누락: 사례가 필수 조건을 정하면 그 ID 가 모두 있어야 한다
cp -R "$here/cases/weight-disposable" "$here/cases/zz-selftest-required"; printf 'C1 결과 출력\nC2 기존 보장\n' > "$here/cases/zz-selftest-required/verify-conditions.txt"
d="$vf/required"; mkdir -p "$d"; printf '%s\n' "$OKV" > "$d/verdicts"
FAKE_DIR=$d EVALS_VERIFY=1 EVALS_RESULTS=$d/r PATH="$vf/bin:$PATH" bash "$here/run.sh" zz-selftest-required "$REF" claude > "$d/out" 2>&1; meta=$(ls "$d"/r/*.meta.json | head -1)
rm -rf "$here/cases/zz-selftest-required"
[ "$(mget verifier)" = unverified ] && grep -q 'C2' "$meta" && grep -q 'C2 기존 보장' "$d/vprompt.1" && ok "검증: 필수 조건(C2) 결과가 빠지면 미확인" || ng "검증 필수 조건: $(mget verifier) $(mget verify_reason)"
# 판정 검사 자체의 오류(예외)는 실패가 아니라 미확인이다
cp -R "$here/cases/weight-disposable" "$here/cases/zz-selftest-crash"; printf 'raise RuntimeError("판정기 고장")\n' > "$here/cases/zz-selftest-crash/check.py"
d="$vf/crashcheck"; mkdir -p "$d"; : > "$d/verdicts"
FAKE_DIR=$d EVALS_RESULTS=$d/r PATH="$vf/bin:$PATH" bash "$here/run.sh" zz-selftest-crash "$REF" claude > "$d/out" 2>&1; meta=$(ls "$d"/r/*.meta.json | head -1)
rm -rf "$here/cases/zz-selftest-crash"
grep -q 'check=UNVERIFIED' "$d/out" && [ "$(mget check_unverified)" = True ] && ok "판정 검사 오류는 실패가 아니라 미확인" || ng "판정 검사 오류: $(cat "$d/out")"
# Codex 검증 분기: 임시 홈을 지운 뒤에도 검증자의 실패 종료 코드가 남는다
cat > "$vf/bin/codex" <<'FAKE'
#!/bin/sh
[ "$1" = --version ] && { echo fake 0; exit 0; }
for a in "$@"; do case "$a" in *"당신은 별도 검증자다"*) echo '{"type": "item.completed", "item": {"type": "agent_message", "text": ""}}'; exit 9;; esac; done
# 구현자는 파일 하나를 바꾼다(바뀐 것이 없으면 검토할 것이 없어 검토자를 띄우지 않는다: verify.py 입력 부족)
# 첫 턴은 -C <프로젝트> 로 폴더를 받는다(실행기의 현재 폴더가 아니다)
d=.; prev=; for a in "$@"; do [ "$prev" = -C ] && d=$a; prev=$a; done; echo made > "$d/made-by-fake-codex.txt"
echo '{"type": "thread.started", "thread_id": "fake-thread"}'; echo '{"type": "item.completed", "item": {"type": "agent_message", "text": "IMPL"}}'; exit 0
FAKE
chmod +x "$vf/bin/codex"; d="$vf/codex"; mkdir -p "$d"
EVALS_VERIFY=1 EVALS_RESULTS=$d/r PATH="$vf/bin:$PATH" bash "$here/run.sh" weight-disposable "$REF" codex > "$d/out" 2>&1; meta=$(ls "$d"/r/*.meta.json | head -1)
[ "$(mget verifier)" = unverified ] && [ "$(mget verifier_exit_code)" = 9 ] && ok "검증(Codex): 검증자 종료 코드 9 가 정리 뒤에도 보존" || ng "Codex 검증 종료 코드: $(mget verifier) vrc=$(mget verifier_exit_code)"
grep -q '"judge_version": "[0-9a-f]\{12\}"' "$meta" && grep -q '"stage": "original-input"' "$meta" && ok "meta 에 판정기 지문·단계가 남음" || ng "meta 판정기 지문·단계"
rm -rf "${vf:?}"
# 평가 결과의 저장·재판정: 미정·미확인과 구기록의 근거 부족을 보존한다.
python3 -I "$here/resulttest.py" > "${TMPDIR:-/tmp}/resulttest.$$" 2>&1 && ok "평가 결과 저장·재판정 계약" || { ng "평가 결과 저장·재판정 계약"; cat "${TMPDIR:-/tmp}/resulttest.$$"; }
rm -f "${TMPDIR:-/tmp}/resulttest.$$"
# 일반 설치 흐름(모델 없음): 실제 install.sh 설치본의 독립 검토 실행기를 가짜 하네스로 호출(반환·교정·재검토·한도·미확인·입력 부족)
python3 -I "$here/flowtest.py" > "${TMPDIR:-/tmp}/flowtest.$$" 2>&1 && ok "일반 설치 흐름 시험 $(tail -1 "${TMPDIR:-/tmp}/flowtest.$$")" || { ng "일반 설치 흐름 시험"; grep -v '^ok' "${TMPDIR:-/tmp}/flowtest.$$"; }
rm -f "${TMPDIR:-/tmp}/flowtest.$$"
# 표준 쓰기 경계(모델 없음): 실제 codex sandbox -P :workspace 안에서 verify 가 .git 을 쓰지 않고 동작하는지.
# codex 가 없는 환경은 미실행으로 따로 적고 통과로 세지 않는다(종료 3).
python3 -I "$here/sandboxtest.py" > "${TMPDIR:-/tmp}/sandboxtest.$$" 2>&1; rc=$?
case $rc in
  0) ok "표준 쓰기 경계 시험 $(tail -1 "${TMPDIR:-/tmp}/sandboxtest.$$")" ;;
  3) printf 'SKIP %s\n' "$(tail -1 "${TMPDIR:-/tmp}/sandboxtest.$$")"; unrun="${unrun:+$unrun, }표준 쓰기 경계 시험" ;;
  *) ng "표준 쓰기 경계 시험"; grep -v '^ok' "${TMPDIR:-/tmp}/sandboxtest.$$" ;;
esac
rm -f "${TMPDIR:-/tmp}/sandboxtest.$$"
# 외부 목표 판정기: 정상 대조·저장 구조 변경·관찰 불가·결함 변이를 실제로 실행한다.
goal_log=$(mktemp)
if python3 -I "$here/goalflow/selftest.py" > "$goal_log" 2>&1; then
  ok "목표 흐름 판정기 $(tail -1 "$goal_log")"
else
  ng "목표 흐름 판정기"
  cat "$goal_log"
fi
rm -f "$goal_log"
# 과제 판정기(주문 할인·회의실 예약): 시작 상태는 실패, 정답 구현은 통과, 묻지 않고 흔한 쪽으로 정한 구현은 사용자 답 항목에서 실패한다.
task_log=$(mktemp)
if python3 -I "$here/goalflow/tasks/selftest.py" > "$task_log" 2>&1; then
  ok "과제 판정기 $(tail -1 "$task_log")"
else
  ng "과제 판정기"
  cat "$task_log"
fi
# 판정기 사례: 기대 판정(키트의 요구 확정 기준에서 정함)이 있는 대화를 가짜 하네스로 compare.py 끝까지 돌려 판정이 맞는지 본다(모델 없음)
scen_log=$(mktemp)
python3 -I "$here/goalflow/scenarios.py" > "$scen_log" 2>&1; rc=$?
case $rc in
  0) ok "판정기 사례 $(tail -1 "$scen_log")" ;;
  3) printf 'SKIP %s\n' "$(tail -1 "$scen_log")"; unrun="${unrun:+$unrun, }판정기 사례" ;;
  *) ng "판정기 사례"; cat "$scen_log" ;;
esac
rm -f "$task_log"
# 요청에서 완료까지의 연결(모델 호출 없음): 작업 경로의 진입·내부 역할 이름·단계 사이 넘겨주기·글 속 가리킴이 끊기지 않았다.
chain_log=$(mktemp)
if python3 -I "$here/chaintest.py" > "$chain_log" 2>&1; then
  ok "연결 검사 $(tail -1 "$chain_log")"
else
  ng "연결 검사"
  cat "$chain_log"
fi
rm -f "$chain_log"
# 프로젝트 지도의 경로(모델 호출 없음): 지도에 적힌 파일이 없어지면 맥락 도구가 알려 준다(파일이 있는지만 본다).
map_log=$(mktemp)
if python3 -I "$here/maptest.py" > "$map_log" 2>&1; then
  ok "프로젝트 지도 경로 $(tail -1 "$map_log")"
else
  ng "프로젝트 지도 경로"
  cat "$map_log"
fi
rm -f "$map_log"
# 검토 도구 결과 읽기(모델 호출 없음): 이어 붙인 꼬리 출력이 있어도 이번 실행의 결과로 읽는다.
verdict_log=$(mktemp)
if python3 -I "$here/verdicttest.py" > "$verdict_log" 2>&1; then
  ok "검토 결과 읽기 $(tail -1 "$verdict_log")"
else
  ng "검토 결과 읽기"
  cat "$verdict_log"
fi
rm -f "$verdict_log"
# 평가가 재려는 것이 새지 않았는가(모델 호출 없음): 설치 지침에 평가 과제의 낱말이 없고, 표본에 홈 경로가 없다.
leak_log=$(mktemp)
if python3 -I "$here/leaktest.py" > "$leak_log" 2>&1; then
  ok "누출 검사 $(tail -1 "$leak_log")"
else
  ng "누출 검사"
  cat "$leak_log"
fi
rm -f "$leak_log"
# 비교 보고의 판단 규칙(모델 호출 없음): 전부 뒤집힌 경우만 차이로 적는다.
report_log=$(mktemp)
if python3 -I "$here/reporttest.py" > "$report_log" 2>&1; then
  ok "비교 보고 판단 규칙 $(tail -1 "$report_log")"
else
  ng "비교 보고 판단 규칙"
  cat "$report_log"
fi
rm -f "$report_log"
# 전역 진입 문장을 평가 세션에 넣는 길(모델 호출 없음): 개인 전역 지침은 그 세션에서만 빠지고 개인 파일은 바뀌지 않는다.
entry_log=$(mktemp)
if python3 -I "$here/entrytest.py" > "$entry_log" 2>&1; then
  ok "전역 진입 문장 주입 $(tail -1 "$entry_log")"
else
  ng "전역 진입 문장 주입"
  cat "$entry_log"
fi
rm -f "$entry_log"
python3 -I "$here/../tests/ask-table-review.test.py" && ok "확정과 제외의 검토 인계" || ng "확정과 제외의 검토 인계"
python3 -I "$here/../tests/decision-turns.test.py" && ok "결정 대기 턴 판정" || ng "결정 대기 턴 판정"
python3 -I "$here/../tests/work.test.py" && ok "대표 작업 기록 공개 명령" || ng "대표 작업 기록 공개 명령"
python3 -I "$here/../tests/evaluation-contract.test.py" && ok "평가 정책·비교 계약" || ng "평가 정책·비교 계약"
python3 -I "$here/../tests/session-contract.test.py" && ok "공통 세션 시작·재개" || ng "공통 세션 시작·재개"
python3 -I "$here/../tests/turnwatch.test.py" && ok "파일 사건 종료 배치 보존" || ng "파일 사건 종료 배치 보존"
python3 -I "$here/../tests/agent-evidence.test.py" && ok "턴별 원본 에이전트 관찰" || ng "턴별 원본 에이전트 관찰"
python3 -I "$here/../tests/discovery-review.test.py" && ok "저장 원문의 독립 재판독" || ng "저장 원문의 독립 재판독"
python3 -I "$here/../tests/evaluation-budget.test.py" && ok "평가 실행 한도 보존" || ng "평가 실행 한도 보존"
printf '%d passed, %d failed%s\n' "$pass" "$failed" "${unrun:+, 미실행: $unrun}"
[ "$failed" -eq 0 ]
