"""실제 가짜 CLI를 통해 두 평가 방식의 재개·격리·기록 보존을 확인한다."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'evals'))
import subprocess
from session import HARNESSES
import run
from types import SimpleNamespace


class SessionContract(unittest.TestCase):
    def test_comparison_claude_does_not_inherit_parent_input(self):
        session = HARNESSES['claude']('/project', profile='comparison')
        with patch.object(session, '_turn') as turn:
            session.start('request', '/out')
            self.assertEqual(turn.call_args.kwargs.get('stdin'), subprocess.DEVNULL)
            session.session_id = 'session'
            session.resume('answer', '/out')
            self.assertEqual(turn.call_args.kwargs.get('stdin'), subprocess.DEVNULL)

    def test_repeat_comparison_respects_existing_run_offset(self):
        calls = []
        def fake(command, **kwargs):
            if 'env' in kwargs:
                calls.append(kwargs['env']['EVALS_RUN_OFFSET'])
            return SimpleNamespace(returncode=0)
        with patch.dict(os.environ, {'EVALS_RUN_OFFSET': '1'}), patch.object(run, 'resolve', side_effect=lambda r: r), patch.object(run.subprocess, 'run', side_effect=fake):
            run.compare('case', 'base..target', 'codex', 2)
        self.assertEqual(calls, ['1', '1', '2', '2'])

    def test_existing_result_is_rejected_before_checkout_or_model_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / 'case-abcdefg-codex-1.jsonl'
            evidence.write_text('previous raw evidence')
            with patch.object(run.session, 'kit_checkout', side_effect=RuntimeError('must not checkout')), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    run.run_once('case', root, 'ref', 'abcdefg', 'codex', 1, str(root), {})
            self.assertEqual(evidence.read_text(), 'previous raw evidence')

    def test_comparison_uses_shared_start_resume_and_preserves_rollout(self):
        for name in ('claude', 'codex'):
            with self.subTest(harness=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                project = root / 'project'
                project.mkdir()
                fake = root / name
                fake.write_text('#!' + sys.executable + '\n' + '''import json, os, sys
from pathlib import Path
print(json.dumps({'session_id':'shared-id', 'thread_id':'shared-id'}))
print(json.dumps({'args':sys.argv[1:],'parent':os.environ.get('CODEX_THREAD_ID'),
                  'home':os.environ.get('HOME'),'codex_home':os.environ.get('CODEX_HOME'),'plugins':os.environ.get('CLAUDE_CODE_PLUGIN_DIRS')}))
if os.environ.get('CODEX_HOME'):
    p=Path(os.environ['CODEX_HOME'])/'sessions';p.mkdir(exist_ok=True)
    (p/'rollout-shared-id.jsonl').write_text('raw rollout')
''')
                fake.chmod(0o755)
                with patch.dict(os.environ, {'PATH':str(root)+os.pathsep+os.environ['PATH'],
                                             'CODEX_THREAD_ID':'parent-session', 'CLAUDE_CODE_PLUGIN_DIRS':'/personal/plugin'}):
                    session = HARNESSES[name](project, profile='comparison')
                    try:
                        first = session.start('first request', root / 'first')
                        second = session.resume('user answer', root / 'second')
                        self.assertEqual(first.session_id, 'shared-id')
                        self.assertEqual(second.exit_code, 0)
                        record = json.loads(Path(second.log).read_text().splitlines()[1])
                        self.assertIn('shared-id', record['args'])
                        self.assertIsNone(record['parent'])
                        self.assertTrue(Path(second.err).exists())
                        self.assertNotEqual(record['home'], str(Path.home()))
                        if name == 'claude':
                            self.assertIn('project', record['args'])
                            self.assertIn('80', record['args'])
                            self.assertIn('--strict-mcp-config', record['args'])
                            self.assertIsNone(record['plugins'])
                    finally:
                        session.close(root / 'saved-rollout.jsonl')
                    if name == 'codex':
                        self.assertEqual((root / 'saved-rollout.jsonl').read_text(), 'raw rollout')
                        self.assertFalse(Path(record['codex_home']).exists())


    def test_comparison_cannot_reach_personal_instructions(self):
        marker = '개인 기준 표식'
        for name in ('claude', 'codex'):
            with self.subTest(harness=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                home, project = root / 'home', root / 'project'
                project.mkdir()
                for rel in ('.agents/USER.md', '.claude/CLAUDE.md', '.codex/AGENTS.md', '.claude/skills/mine/SKILL.md'):
                    (home / rel).parent.mkdir(parents=True, exist_ok=True)
                    (home / rel).write_text(marker)
                (home / 'Library/Keychains').mkdir(parents=True)
                (home / 'Library/Keychains/login').write_text('keep')
                fake = root / name
                fake.write_text('#!/bin/sh\necho \'{"session_id":"one","thread_id":"one"}\'\n'
                                'cat ~/.agents/USER.md ~/.claude/CLAUDE.md ~/.codex/AGENTS.md ~/.claude/skills/mine/SKILL.md\necho "home $HOME"\nexit 0\n')
                fake.chmod(0o755)
                with patch.dict(os.environ, {'PATH': str(root) + os.pathsep + os.environ['PATH'], 'HOME': str(home), 'COUNT': str(root / 'count'),
                                             'CLAUDE_CONFIG_DIR': str(home / '.claude'), 'CODEX_HOME': str(home / '.codex')}):
                    session = HARNESSES[name](project, profile='comparison')
                    turns = [session.start('request', root / 'first'), session.resume('again', root / 'again')]
                    homes = {Path(t.log).read_text().rsplit('home ', 1)[1].strip() for t in turns}
                    session.close(root / 'rollout')
                    for turn in turns:
                        self.assertNotIn(marker, Path(turn.log).read_text())
                    self.assertEqual(len(homes), 1)  # 이어 가는 턴도 같은 홈을 쓴다
                    self.assertFalse(Path(homes.pop()).exists())
                    self.assertEqual((home / 'Library/Keychains/login').read_text(), 'keep')
                    if name == 'claude':  # 평소 세션은 사용자의 홈을 그대로 쓴다
                        personal = HARNESSES[name](project)
                        self.assertIn(marker, Path(personal.start('request', root / 'personal').log).read_text())

    def test_forks_keep_the_first_answer_as_their_shared_start(self):
        for name in ('claude', 'codex'):
            with self.subTest(harness=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                project = root / 'project'
                project.mkdir()
                fake = root / name
                fake.write_text('#!' + sys.executable + '\n' + '''import json, os, sys
from pathlib import Path
args = sys.argv[1:]
forked = 'fork' in args or '--fork-session' in args
new = not {'lost', 'repeat', 'nameless', 'broken'} & set(args) and forked
sid = 'first-id'
if new:
    with open(os.environ['COUNT']) as f: n = len(f.readlines())
    with open(os.environ['COUNT'], 'a') as f: f.write('x\\n')
    sid = f'fork-{n + 1}'
if 'repeat' in args: sid = 'fork-1'
print(json.dumps({} if {'nameless', 'broken'} & set(args) else {'session_id': sid, 'thread_id': sid}))
if 'broken' in args: sys.exit(1)
print(json.dumps({'args': args, 'memory_off': os.environ.get('CLAUDE_CODE_DISABLE_AUTO_MEMORY'), 'cwd': os.getcwd(),
                  'home': os.environ.get('HOME'), 'codex_home': os.environ.get('CODEX_HOME'), 'parent': os.environ.get('CODEX_THREAD_ID')}))
if os.environ.get('CODEX_HOME'):
    p = Path(os.environ['CODEX_HOME']) / 'sessions'; p.mkdir(exist_ok=True)
    (p / f'rollout-{sid}.jsonl').write_text(sid)
''')
                fake.chmod(0o755)
                with patch.dict(os.environ, {'PATH': str(root) + os.pathsep + os.environ['PATH'], 'COUNT': str(root / 'count'), 'CODEX_THREAD_ID': 'parent-session'}):
                    (root / 'count').touch()
                    session = HARNESSES[name](project, profile='comparison')
                    first = session.start('request', root / 'first')
                    resumed = session.resume('again', root / 'again')
                    forks = [session.fork(q, root / q) for q in ('one', 'two')]
                    self.assertEqual([f.session_id for f in forks], ['fork-1', 'fork-2'])
                    for fork in forks:
                        args = json.loads(Path(fork.log).read_text().splitlines()[1])['args']
                        self.assertIn('first-id', args)
                        self.assertNotIn('fork-1', args)
                        if name == 'claude':
                            self.assertEqual(json.loads(Path(fork.log).read_text().splitlines()[1])['memory_off'], '1')
                    # 대화를 잇는 인자와 질문을 빼면 모델·개인 설정·권한·턴 한도·환경이 첫 답과 같다
                    def conditions(turn, *own):
                        record = json.loads(Path(turn.log).read_text().splitlines()[1])
                        record.pop('memory_off')
                        args = record.pop('args')
                        for part in own:
                            at = next(i for i in range(len(args)) if args[i:i + len(part)] == part)
                            del args[at:at + len(part)]
                        return args, record
                    if name == 'claude':
                        same = conditions(first, ['request'])
                        self.assertEqual(conditions(resumed, ['again'], ['--resume', 'first-id']), same)
                        for q, fork in zip(('one', 'two'), forks):
                            self.assertEqual(conditions(fork, [q], ['--resume', 'first-id'], ['--fork-session']), same)
                        self.assertIn('--model', same[0])
                    else:
                        same = conditions(first, ['request'], ['--sandbox', 'workspace-write'], ['-C', str(project)])
                        same[1]['cwd'] = str(project.resolve())  # 첫 답은 -C 로, 이어진 턴은 작업 폴더로 같은 프로젝트를 연다
                        sandbox = ['-c', 'sandbox_mode="workspace-write"']
                        self.assertEqual(conditions(resumed, ['again'], ['resume'], ['first-id'], sandbox), same)
                        for q, fork in zip(('one', 'two'), forks):
                            self.assertEqual(conditions(fork, [q], ['fork'], ['first-id'], sandbox), same)
                        self.assertNotEqual(same[1]['home'], str(Path.home()))
                        self.assertIn('-m', same[0])
                    self.assertIsNone(same[1]['parent'])
                    self.assertEqual(session.session_id, 'first-id')
                    # 원래 세션, 앞선 갈래, 번호 없는 세션은 갈래로 쓰지 않는다. 실행 오류는 종료 코드로 남긴다
                    for bad in ('lost', 'repeat', 'nameless'):
                        with self.subTest(bad), self.assertRaises(RuntimeError):
                            session.fork(bad, root / bad)
                    self.assertEqual(session.fork('broken', root / 'broken').exit_code, 1)
                    session.close(root / 'saved')
                if name == 'codex':
                    self.assertEqual((root / 'saved').read_text(), 'first-id')
                    self.assertEqual((root / 'saved.branches').read_text(), 'fork-1fork-2')
                    self.assertFalse((root / 'saved.subagents').exists())


if __name__ == '__main__':
    unittest.main()
