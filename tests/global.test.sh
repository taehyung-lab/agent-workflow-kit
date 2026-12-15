#!/usr/bin/env bash
# 사용자 홈, 키트, 프로젝트를 각각 분리한다. 네트워크·개인 설정에 의존하지 않는다.
set -euo pipefail
src=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d)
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
mkdir "$HOME/.claude/skills/review"
reject --global
test ! -e "$HOME/.agents"
rmdir "$HOME/.claude/skills/review"
reject --status "$tmp/app"
run --global
run --global
for tool in .agents .claude; do
  for name in wf restate improve review wf-improve wf-ask wf-build wf-verify; do
    test "$HOME/$tool/skills/$name" -ef "$kit/.agents/skills/$name"
  done
done
run --status "$tmp/app" | grep 'global.*v1.0.0'
test ! -e "$tmp/app/.agents"
test "$(cat "$tmp/app/AGENTS.md")" = project
run "$tmp/team"
echo change >> "$kit/.agents/skills/improve/SKILL.md"
commit
git -C "$kit" tag v1.1.0
run --status "$tmp/app" | grep 'global.*v1.1.0'
run --status "$tmp/team" | grep 'project.*v1.0.0'
run --update "$tmp/team"
run --status "$tmp/team" | grep 'project.*v1.1.0'
echo changed >> "$tmp/team/.agents/skills/improve/SKILL.md"
reject --status "$tmp/team"
echo bad > "$tmp/team/.agents/agent-workflow-kit.version"
reject --status "$tmp/team"
unlink "$HOME/.claude/skills/review"
reject --status "$tmp/app"
run --global
test "$HOME/.claude/skills/review" -ef "$kit/.agents/skills/review"
run --status "$tmp/app" | grep 'global.*v1.1.0'
unlink "$HOME/.agents/skills/wf"
reject --status "$tmp/app"
ln -s "$tmp/app" "$HOME/.agents/skills/wf"
reject --global
test "$HOME/.agents/skills/wf" -ef "$tmp/app"
echo 'global, project, update and collision checks passed'
