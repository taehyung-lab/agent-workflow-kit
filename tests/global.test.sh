#!/usr/bin/env bash
# 사용자 홈, 키트, 프로젝트를 각각 분리한다. 네트워크·개인 설정에 의존하지 않는다.
set -euo pipefail
src=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" CODEX_HOME="$tmp/home/.codex"
kit="$tmp/central kit"
mkdir -p "$kit" "$HOME/.claude/skills" "$tmp/app" "$tmp/team"
cp -R "$src/.agents" "$src/AGENTS.md" "$src/CLAUDE.md" "$src/install.sh" "$kit/"
git -C "$kit" init -q
commit() { git -C "$kit" add -A; git -C "$kit" -c user.name=test -c user.email=test@example.org commit -qm test; }
run() { bash "$kit/install.sh" "$@"; }
reject() { if run "$@" >/dev/null 2>&1; then echo "unexpected success: $*"; exit 1; fi; }
commit
git -C "$kit" tag v1.0.0
echo project > "$tmp/app/AGENTS.md"
mkdir "$HOME/.claude/skills/wf-review"
reject --global
test ! -e "$HOME/.agents"
rmdir "$HOME/.claude/skills/wf-review"
# 같은 중앙 폴더에서 v5를 v6로 교체한 직후에는 이전 링크의 대상이 사라진다.
mkdir -p "$HOME/.agents/skills/review"
ln -s "$tmp/app" "$HOME/.claude/skills/improve"
for name in wf-ask restate improve; do
  ln -s "$kit/.agents/skills/$name" "$HOME/.agents/skills/$name"
done
ln -s "$kit/.agents/skills/review" "$HOME/.claude/skills/review"
mkdir "$HOME/.claude/skills/wf-design"
reject --global
test -L "$HOME/.agents/skills/restate"
test ! -L "$HOME/.agents/skills/wf"
rmdir "$HOME/.claude/skills/wf-design"
reject --status "$tmp/app"
run --global
run --global
test -d "$HOME/.agents/skills/review"
test "$HOME/.claude/skills/improve" -ef "$tmp/app"
for name in wf-ask restate improve; do test ! -L "$HOME/.agents/skills/$name"; done
test ! -L "$HOME/.claude/skills/review"
ln -s "$kit/.agents/skills/restate" "$HOME/.agents/skills/restate"
reject --status "$tmp/app"
test -L "$HOME/.agents/skills/restate"
run --global
for tool in .agents .claude; do
  for name in wf wf-define wf-design wf-improve wf-review wf-build wf-verify; do
    test "$HOME/$tool/skills/$name" -ef "$kit/.agents/skills/$name"
  done
done
run --status "$tmp/app" | grep 'global.*v1.0.0'
test ! -e "$tmp/app/.agents"
test "$(cat "$tmp/app/AGENTS.md")" = project
run "$tmp/team"
echo change >> "$kit/.agents/skills/wf-improve/SKILL.md"
commit
git -C "$kit" tag v1.1.0
run --status "$tmp/app" | grep 'global.*v1.1.0'
run --status "$tmp/team" | grep 'project.*v1.0.0'
run --update "$tmp/team"
run --status "$tmp/team" | grep 'project.*v1.1.0'
echo changed >> "$tmp/team/.agents/skills/wf-improve/SKILL.md"
reject --status "$tmp/team"
echo bad > "$tmp/team/.agents/agent-workflow-kit.version"
reject --status "$tmp/team"
unlink "$HOME/.claude/skills/wf-review"
reject --status "$tmp/app"
run --global
test "$HOME/.claude/skills/wf-review" -ef "$kit/.agents/skills/wf-review"
run --status "$tmp/app" | grep 'global.*v1.1.0'
unlink "$HOME/.agents/skills/wf"
reject --status "$tmp/app"
ln -s "$tmp/app" "$HOME/.agents/skills/wf"
reject --global
test "$HOME/.agents/skills/wf" -ef "$tmp/app"
echo 'global, project, update and collision checks passed'
