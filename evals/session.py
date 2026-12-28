"""키트 커밋을 설치한 새 프로젝트를 만들고, 그 안에서 하네스 세션을 띄우고 이어 가는 일을 한 곳에서 맡는다.

평가 실행기(run.py)·goalflow·설치 흐름 시험이 같이 쓴다. Claude 와 Codex 의 차이(명령줄, 임시 홈,
훅·프로젝트 신뢰, 네트워크 옵션, 제한 시간)는 두 어댑터(Claude·Codex) 안에만 둔다. 부르는 쪽은 하네스 이름으로 가르지 않는다.

프로젝트:
  kit_checkout(ref, dest)   지정한 커밋의 키트를 깨끗한 checkout 으로 만든다(설치기가 미커밋 키트를 거절하므로)
  worktree_kit(dest)        지금 작업 트리의 키트를 커밋으로 만든다(미커밋 변경을 시험할 때)
  build_project(project, kit, prepare, settings, after_install, author, messages)
                            git init → prepare(출발 상태) → 커밋 → install.sh → 설정 합치기 → 커밋 → after_install
  case_fixture(setup)       평가 사례의 출발 상태(README 한 줄과 사례의 setup.sh)를 만드는 prepare
EVALS_BUDGET_FILE을 명시하면 reserve_run이 최상위 횟수, 모든 세션/검토 CLI와
분류 CLI가 합산 경과시간을 같은 로컬 원장으로 예약한다. 원장 생성은 budget.py가 맡는다.
CLI 자식은 소유한 프로세스 그룹 안에서 정리한다. 원격 취소/금액 한도, 그룹을 벗어난
프로세스, 운영체제의 종료 처리 지연까지 보장하는 장치는 아니다.
세션(HARNESSES[이름](프로젝트)):
  start(prompt, out)        새 세션의 첫 턴                      ┐ 기록은 <out>.jsonl·<out>.err 에 쓰고
  resume(prompt, out)       같은 세션(session_id)을 이어 가는 턴 ┘ Turn(exit_code, log, err, session_id) 를 돌려준다
  fork(prompt, out)         지금까지의 대화를 이어받은 새 세션에 한 번 묻는다. 원래 세션과 다른 갈래에는 남지 않는다
  review(directory, prompt, log)  검토자 세션 한 번(구현자와 다른 새 세션). 종료 코드, 하네스가 없으면 None
  version()                 하네스 버전 한 줄
  close(rollout)            비교용 임시 홈 정리. Codex 는 그 전에 세션 원본 기록을 rollout 에 남긴다
"""
import hashlib, fnmatch, json, os, re, shutil, signal, subprocess, sys, tempfile, time
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import budget
import transcript  # 기록 형식 읽기(세션 id). 이 모듈을 가져오는 쪽은 모두 evals/ 를 모듈 경로에 둔다


def _model_flags(harness):
    """세션을 띄울 때만 모델 고정값(pins.json)을 읽는다. 판정만 하는 모듈(verdict·result)은 고정값에 기대지 않는다."""
    import pins
    return pins.flags(harness)

KIT = Path(__file__).resolve().parents[1]
LIMIT = 1200  # 한 턴의 제한 시간(초)
Turn = namedtuple("Turn", "exit_code log err session_id")


class ProjectError(Exception):
    """프로젝트 준비 실패. step 은 실패한 단계(checkout·prepare·install·settings·after-install)다."""

    def __init__(self, step, detail=""):
        super().__init__(f"{step}: {detail}" if detail else step)
        self.step, self.detail = step, detail


def _git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd).returncode == 0


def _commit(project, message, author):
    name, email = author
    return _git("add", "-A", cwd=project) and _git("-c", f"user.name={name}", "-c", f"user.email={email}", "-c", "commit.gpgsign=false",
                                                   "commit", "-qm", message, cwd=project)


def kit_checkout(ref, dest, source=KIT):
    if not (_git("clone", "-q", str(source), str(dest), cwd=None) and _git("checkout", "-q", ref, cwd=dest)):
        raise ProjectError("checkout", ref)


def worktree_kit(dest):
    """설치에 필요한 키트 파일만 지금 작업 트리에서 복사해 커밋한다(설치기는 커밋된 키트만 설치한다)."""
    dest = Path(dest)
    for rel in ("install.sh", "AGENTS.md", "CLAUDE.md"):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(KIT / rel, dest / rel)
    shutil.copytree(KIT / ".agents" / "skills", dest / ".agents" / "skills", ignore=shutil.ignore_patterns("__pycache__"))
    if not (_git("init", "-q", cwd=dest) and _commit(dest, "kit", ("evals", "evals@invalid"))):
        raise ProjectError("checkout", "작업 트리 키트를 커밋하지 못했다")


def case_fixture(setup=None):
    """평가 사례의 출발 상태: README 한 줄, 그리고 사례의 setup.sh(있으면, EVALS_LANG 을 넘긴다)."""
    def prepare(project):
        (project / "README.md").write_text("# 샘플\n", encoding="utf-8")
        if setup:
            subprocess.run(["bash", str(setup)], cwd=project, check=True, env={**os.environ, "EVALS_LANG": os.environ.get("EVALS_LANG", "")})
    return prepare


def merge_settings(path, add):
    """프로젝트 .claude/settings.json 에 add 를 합친다(맨 위 키 단위, enabledPlugins 는 항목 단위)."""
    path = Path(path)
    cur = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for k, v in add.items():
        cur[k] = {**cur.get(k, {}), **v} if k == "enabledPlugins" and isinstance(v, dict) else v
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def build_project(project, kit, prepare=None, settings=None, after_install=None, author=("evals", "evals@invalid"), messages=("fixture", "kit")):
    """새 프로젝트에 kit(커밋된 키트 checkout)을 설치한다. prepare·after_install 은 프로젝트 폴더를 받는 함수다.
    after_install 은 설치 커밋 뒤에 실행하므로 그 변경은 세션이 보는 작업 트리에만 남는다. 실패하면 ProjectError(단계)."""
    project, kit = Path(project), Path(kit)
    try:
        project.mkdir(parents=True, exist_ok=True)
        ok = _git("init", "-q", cwd=project)
        if ok and prepare:
            prepare(project)
        ok = ok and _commit(project, messages[0], author)
    except (OSError, subprocess.CalledProcessError) as e:
        raise ProjectError("prepare", str(e))
    if not ok:
        raise ProjectError("prepare")
    r = subprocess.run(["bash", str(kit / "install.sh"), str(project)], capture_output=True, text=True)
    if r.returncode != 0:
        raise ProjectError("install", r.stderr)
    if settings is not None:
        try:
            merge_settings(project / ".claude/settings.json", settings)
        except (OSError, ValueError, AttributeError, TypeError) as e:
            raise ProjectError("settings", str(e))
    _commit(project, messages[1], author)
    if after_install:
        try:
            after_install(project)
        except (OSError, subprocess.CalledProcessError) as e:
            raise ProjectError("after-install", str(e))


def reserve_run(prefix):
    """이미 시작했거나 끝난 회차의 원시 증거를 덮어쓰지 않는다."""
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    if any(prefix.parent.glob(prefix.name + '.*')):
        raise FileExistsError(f'기존 평가 기록이 있다: {prefix}. 새 회차 번호나 결과 폴더를 사용한다')
    with Path(str(prefix) + '.started').open('x') as marker:
        marker.write('원시 기록 보존: 이 회차 번호는 다시 쓰지 않는다\n')
        try:
            budget.reserve_run(prefix)
        except budget.BudgetError as error:
            marker.write(str(error)+'\n')
            raise


def stop_path(log):
    name=str(log)
    return Path((name[:-6] if name.endswith('.jsonl') else name)+'.stop.json')


def runtime_stop(log, exit_code=None):
    """CLI가 아닌 실행기가 별도 기록한 통제 중단만 읽는다. 모델 글은 읽지 않는다."""
    try:
        value=json.loads(stop_path(log).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(value,dict) or value.get('source')!='evaluation-runner' or value.get('version')!=1
        or (value.get('reason'),value.get('exit_code')) not in (('budget',125),('timeout',124))
        or (exit_code is not None and value['exit_code']!=exit_code)):
        return None
    return value


def _write_stop(path,reason,exit_code,detail):
    if path:
        Path(path).write_text(json.dumps({'source':'evaluation-runner','version':1,'reason':reason,
                                         'exit_code':exit_code,'detail':detail},ensure_ascii=False),encoding='utf-8')


# Popen이 반환한 뒤 원장에 그룹을 등록하기 전에는 실제 CLI를 실행하지 않는다.
# 자식은 같은 PID/그룹에서 exec하며, 부모가 사라져 파이프가 닫히면 실행을 거절한다.
_BUDGET_START_GATE = """import os, sys
fd = int(sys.argv[1])
allowed = os.read(fd, 1)
os.close(fd)
if allowed != b'1':
    sys.exit(125)
os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
"""


def _execute(cmd, stdout, stderr, limit, cwd=None, env=None, stdin=None, stop=None):
    """로컬 CLI 하나를 소유한다. 시간은 공유 예약 후 시작하고 소유한 그룹을 정리한다."""
    if stop: Path(stop).unlink(missing_ok=True)
    environment=dict(os.environ if env is None else env)
    lease=None
    try:
        lease=budget.reserve_time(float(limit),environment)
    except budget.BudgetError as error:
        stderr.write((str(error)+'\n').encode());stderr.flush()
        _write_stop(stop,'budget',125,str(error))
        return 125
    effective=lease['seconds'] if lease else float(limit)
    nested=bool(lease and lease['nested'])
    if lease: environment['EVALS_BUDGET_CALL_ID']=lease['id']
    started=time.monotonic()
    process=None
    gate_read=gate_write=None
    reason='completed';rc=125
    try:
        launch=cmd
        descriptors={}
        if lease and not nested:
            gate_read,gate_write=os.pipe()
            launch=[sys.executable,'-I','-c',_BUDGET_START_GATE,str(gate_read),*cmd]
            descriptors={'pass_fds':(gate_read,)}
        process=subprocess.Popen(launch,cwd=cwd,stdin=stdin,stdout=stdout,stderr=stderr,
                                 env=environment,start_new_session=not nested,**descriptors)
        if gate_read is not None:
            os.close(gate_read);gate_read=None
        try:
            budget.attach(lease,process.pid)
            if time.monotonic()-started>=effective:
                raise subprocess.TimeoutExpired(cmd,effective)
            if gate_write is not None:
                os.write(gate_write,b'1')
                os.close(gate_write);gate_write=None
            rc=process.wait(timeout=max(0,effective-(time.monotonic()-started)))
            rc=rc if rc>=0 else 128-rc
        except subprocess.TimeoutExpired:
            reason='timeout';rc=124
            _write_stop(stop,'timeout',124,f'local CLI time limit {effective:.6f}s')
            stderr.write(f'timeout: local CLI time limit {effective:.6f}s; cleaning owned process group\n'.encode());stderr.flush()
    except BaseException as error:
        reason='interrupted: '+str(error)
        stderr.write((reason+'\n').encode());stderr.flush()
        raise
    finally:
        for descriptor in (gate_read,gate_write):
            if descriptor is not None: os.close(descriptor)
        if process:
            try:
                if nested:
                    if process.poll() is None: process.kill()
                else:
                    os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            process.wait()
        try:
            budget.finish(lease,time.monotonic()-started,reason,rc)
        except budget.BudgetError as error:
            stderr.write((str(error)+'\n').encode());stderr.flush()
            rc=125
            _write_stop(stop,'budget',125,str(error))
    return rc


def _run(cmd, out, limit, cwd=None, env=None, stdin=None):
    """한 턴의 원시 stdout/stderr를 남긴다. 시간 초과 124, 공유 예산 미확인/소진 125."""
    with open(f"{out}.jsonl", "wb") as output, open(f"{out}.err", "wb") as error:
        return _execute(cmd,output,error,limit,cwd=cwd,env=env,stdin=stdin,stop=stop_path(f"{out}.jsonl"))


def _review(cmd, directory, log, env=None):
    """별도 검토도 같은 공유 시간을 사용하며 구현자 세션 표지는 물려주지 않는다."""
    keep={k:v for k,v in os.environ.items() if k not in ('AWK_SESSION_ID','CLAUDE_CODE_SESSION_ID','CODEX_THREAD_ID')}
    with open(log,'wb') as output, open(str(log)+'.err','ab') as error:
        return _execute(cmd,output,error,float(os.environ.get('AWK_VERIFY_TIMEOUT','900')),
                        cwd=directory,env={**keep,**(env or {})},stdin=subprocess.DEVNULL,stop=stop_path(log))


def classify(cmd, directory, limit=300):
    """모의 사용자 분류의 stdout/stderr도 같은 시간 예약과 프로세스 정리를 거친다."""
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as error:
        rc=_execute(cmd,output,error,limit,cwd=directory,stdin=subprocess.DEVNULL)
        output.seek(0);error.seek(0)
        return subprocess.CompletedProcess(cmd,rc,output.read().decode('utf-8',errors='replace'),
                                           error.read().decode('utf-8',errors='replace'))


CENTRAL_KIT = "~/.agents/kits/agent-workflow-kit"  # entry.md 의 <중앙 키트> 자리에 넣는 경로(사례의 판정 검사가 이 경로를 본다)


def entry_text(kit):
    """키트 checkout 의 entry.md 에서 전역 지침으로 넣을 문단(```markdown 울타리 안)을 꺼낸다. 파일이나 울타리가 없으면 None.
    전역 진입 문장의 약속을 재는 사례는 실행한 사람의 개인 전역 지침이 아니라 그 커밋의 이 문단을 받아야 한다."""
    path = Path(kit) / "entry.md"
    if not path.is_file():
        return None
    m = re.search(r"```markdown\n(.*?)\n```", path.read_text(encoding="utf-8"), re.S)
    return m.group(1).replace("<중앙 키트>", CENTRAL_KIT).strip() if m else None


class Harness:
    """한 프로젝트에서 도는 구현자 세션 하나. project 없이 만들면 검토자 세션(review)과 version 만 쓴다.
    entry: 이 세션의 전역 지침으로 쓸 글. 주면 실행한 사람의 개인 전역 지침은 이 세션에서만 빼고 이 글을 넣는다(개인 파일은 건드리지 않는다)."""
    name = ""

    def __init__(self, project=None, entry=None, profile="personal"):
        if profile not in ("personal", "comparison"):
            raise ValueError("알 수 없는 세션 구성: " + profile)
        self.profile = profile
        self.project = project
        self.entry = entry
        self.session_id = ""
        self.branch_ids = []  # fork 로 갈라진 세션. 하위 에이전트와 구분한다
        self.project_trusted = False  # 임시 홈에 이 프로젝트 신뢰를 더했는가(Codex 만)

    def version(self):
        try:
            out = subprocess.run([self.name, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
        except OSError:
            return ""
        return out.split("\n")[0]

    def _turn(self, cmd, out, limit=LIMIT, **how):
        environment = {**os.environ, **how.pop('env', {})}
        if self.profile == 'comparison':
            for key in ('CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_PLUGIN_DIRS', 'CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID', 'CODEX_SESSION_ID', 'CLAUDE_CODE_CHILD_SESSION', 'AWK_SESSION_ID'):
                environment.pop(key, None)
            limit = 1800
        rc = _run(cmd, out, limit, env=environment, **how)
        # 다음 턴이 이어 갈 세션 id 를 기록에서 읽는다(찾을 때까지 턴마다).
        if not self.session_id:
            self.session_id = transcript.session_id(f"{out}.jsonl")
        return Turn(rc, f"{out}.jsonl", f"{out}.err", self.session_id)

    def _branch(self, cmd, out, **how):
        """원래 세션 번호를 그대로 두고, 갈라진 세션의 번호를 돌려준다. 갈라지지 않았으면 결과로 쓰지 않는다."""
        turn = self._turn(cmd, out, **how)
        branch = transcript.session_id(turn.log)
        if turn.exit_code == 0 and (not branch or branch == self.session_id or branch in self.branch_ids):
            raise RuntimeError(f"세션이 갈라지지 않았다: {branch or '번호 없음'}")
        if branch:
            self.branch_ids.append(branch)
        return turn._replace(session_id=branch)

    def instruction_context(self):
        """비교에서 실제 적용한 설정. 모르는 개인 지침을 빈 지침으로 표시하지 않는다."""
        if self.profile != 'comparison':
            return None
        context = {'profile': self.profile, 'settings': 'project-only'}
        if self.name == 'codex':
            config = Path(self.home) / 'config.toml'
            context['config_sha256'] = hashlib.sha256(config.read_bytes() if config.is_file() else b'').hexdigest()
        return context

    def close(self, rollout=None):
        pass


def _home_access(cli, project):
    """비교 세션이 실제 홈에서 열 수 있는 자리 {경로: 'read'·'write'}. 프로그램이 있는 폴더(PATH)와 프로젝트뿐이고, 나머지는 막는다.
    PATH 의 폴더를 막으면 그 안의 명령이 다음 폴더로 넘어가지 않고 실패한다(Claude Code 가 앞에 두는 삭제 안전장치 rm).
    임시 홈만으로는 모델이 /Users/*/.agents/USER.md 처럼 실제 경로를 찾아 여는 것을 막지 못한다."""
    home = Path.home().resolve()
    programs = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    programs += [Path(os.path.realpath(found)).parent.parent for name in (cli, "node") if (found := shutil.which(name))]
    personal = [home / name for name in (".agents", ".claude", ".codex")]
    access = {}
    for place in map(lambda p: p.resolve(), programs):
        if home in place.parents and place.is_dir() and not any(place == p or place in p.parents for p in personal):
            access[str(place)] = "read"
    place = Path(project).resolve()
    if home in place.parents:
        access[str(place)] = "write"
    return str(home), access


def outside_real_home(cmd, project, session_home):
    """macOS 에서 명령을 실제 홈에 닿지 못하게 실행한다. 로그인 키체인만 이어 준다. 다른 운영체제에서는 임시 홈만 적용된다."""
    if sys.platform != "darwin":
        return cmd
    home, access = _home_access(cmd[0], project)
    path = lambda p: "(subpath " + json.dumps(p, ensure_ascii=False) + ")"
    rules = ["(version 1)", "(allow default)",
             f"(deny file-read-data {path('/private/tmp')} {path(str(Path(tempfile.gettempdir()).resolve()))})",
             f"(deny file-read-data {path(home)})",
             f"(allow file-read-data {path(home + '/Library/Keychains')})"]
    rules += [f"(allow file-read-data {path(p)})" for p in access]
    # 공유 임시 경로와 다른 세션은 쓰기 대상에서 제외한다. 심볼릭 링크도 실제 경로로 판정한다.
    rules += ["(deny file-write*)", '(allow file-write-data (literal "/dev/null"))']
    if executable := shutil.which(cmd[0]):
        rules.append(f"(allow file-read-data (literal {json.dumps(str(Path(executable).resolve()), ensure_ascii=False)}))")
    for directory in (project, session_home):
        rules.append(f"(allow file-read-data file-write* {path(str(Path(directory).resolve()))})")
    return ["/usr/bin/sandbox-exec", "-p", "\n".join(rules), *cmd]


def claude_environment(home):
    env = {"HOME": home}
    if sys.platform == "darwin":
        scratch = Path(home) / "tmp"
        scratch.mkdir(exist_ok=True)
        env.update(CLAUDE_CODE_TMPDIR=str(scratch), TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
    return env


def claude_home():
    """비교용 임시 홈. 개인 지침(~/.agents·~/.claude)은 없고 로그인만 이어진다. 인증 정보는 복사하지 않고 원래 자리를 가리킨다."""
    home = Path(tempfile.mkdtemp())
    for rel in ("Library/Keychains",) if sys.platform == "darwin" else (".claude/.credentials.json",):
        source = Path.home() / rel
        if source.exists():
            (home / rel).parent.mkdir(parents=True, exist_ok=True)
            (home / rel).symlink_to(source)
    return str(home)


class Claude(Harness):
    """Claude Code. 평소에는 사용자 홈(~/.claude)을 그대로 쓰고(전역 지침·플러그인·훅이 함께 돈다), 비교에서는 세션마다 임시 홈을 쓰고 실제 홈과 계정에 연결된 메일·일정 도구를 끊는다."""
    name = "claude"
    FLAGS = ["--output-format", "stream-json", "--verbose", "--dangerously-skip-permissions", "--max-turns", "30"]

    def __init__(self, project=None, entry=None, profile="personal"):
        super().__init__(project, entry, profile)
        self.home = claude_home() if project is not None and profile == "comparison" else None

    def _turn(self, cmd, out, limit=LIMIT, **how):
        if self.home:
            how["env"] = {**how.get("env", {}), **claude_environment(self.home)}
            cmd = outside_real_home(cmd, self.project, self.home)
        return super()._turn(cmd, out, limit, **how)

    def _flags(self):
        # entry 가 있으면 사용자 설정(~/.claude 의 CLAUDE.md·플러그인)을 이 세션에서만 읽지 않게 하고 그 글을 시스템 지침 끝에 넣는다.
        if self.profile == 'comparison':
            return ["--output-format", "stream-json", "--verbose", "--dangerously-skip-permissions",
                    "--max-turns", "80", "--setting-sources", "project", "--strict-mcp-config", *_model_flags("claude")]
        return self.FLAGS + _model_flags("claude") + (["--setting-sources", "project,local", "--append-system-prompt", self.entry] if self.entry else [])

    def start(self, prompt, out):
        return self._turn(["claude", "-p", prompt, *self._flags()], out, cwd=self.project, stdin=subprocess.DEVNULL if self.profile == 'comparison' else None)

    def resume(self, prompt, out, from_runner=False):
        """from_runner: 사용자 턴이 아닌 실행기의 반환 턴(제한 시간이 짧다)."""
        return self._turn(["claude", "-p", prompt, "--resume", self.session_id, *self._flags()], out, limit=900 if from_runner else LIMIT,
                          cwd=self.project, stdin=subprocess.DEVNULL if self.profile == 'comparison' else None)

    def fork(self, prompt, out):
        # 갈래끼리 같은 프로젝트 폴더를 쓰므로 자동 기억으로 서로의 답을 알 수 없게 한다.
        return self._branch(["claude", "-p", prompt, "--resume", self.session_id, "--fork-session", *self._flags()], out,
                            cwd=self.project, stdin=subprocess.DEVNULL, env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})

    def review(self, directory, prompt, log):
        exe = shutil.which("claude")
        return exe and _review([exe, "-p", prompt, "--output-format", "stream-json", "--verbose", "--allowedTools", "Read,Grep,Glob,Bash", "--max-turns", "30", *_model_flags("claude")],
                               directory, log)

    def close(self, rollout=None):
        if self.home:
            shutil.rmtree(self.home, ignore_errors=True)  # 링크는 끊기만 하고 가리키는 폴더는 지우지 않는다


def _codex_home(entry=None, isolated=None):
    """Codex 는 전역 지침을 CODEX_HOME 에서 읽는다. 실제 설정(인증·config·AGENTS.md)만 복사한 임시 홈을 쓴다(사용자 전역 설정은 건드리지 않는다).
    entry 를 주면 임시 홈의 AGENTS.md 를 사용자의 것 대신 그 글로 쓴다.
    isolated: 비교할 프로젝트. 개인 도구 설정을 빼고, 명령이 실제 홈을 읽지 못하는 권한을 쓴다."""
    home = tempfile.mkdtemp()
    for f in ("auth.json", "config.toml") + (() if entry or isolated else ("AGENTS.md",)):
        src = Path.home() / ".codex" / f
        if src.is_file():
            shutil.copy(src, home)
    if isolated:
        config = Path(home) / 'config.toml'
        kept = re.split(r'^\[', config.read_text(), maxsplit=1, flags=re.M)[0] if config.is_file() else ''
        kept = re.sub(r'^\s*(sandbox_mode|default_permissions)\s*=.*\n?', '', kept, flags=re.M)  # sandbox_mode 가 있으면 권한 설정이 적용되지 않는다
        real, access = _home_access("codex", isolated)
        rules = [f'{json.dumps(p, ensure_ascii=False)} = "{mode}"' for p, mode in {real: "deny", **access}.items()]
        config.write_text("\n".join([kept.rstrip(), 'default_permissions = "comparison"', '[permissions.comparison]', 'extends = ":workspace"',
                                     '[permissions.comparison.filesystem]', *rules, '']))
    if entry:
        (Path(home) / "AGENTS.md").write_text(entry + "\n", encoding="utf-8")
    return home


class Codex(Harness):
    """Codex. 임시 홈을 세션이 끝날 때(close)까지 두어 같은 세션을 이어 간다."""
    name = "codex"
    sandbox = ["-c", 'sandbox_mode="workspace-write"']

    def __init__(self, project=None, entry=None, profile="personal"):
        super().__init__(project, entry, profile)
        self.home, self.flags = None, []  # 사용자 턴에만 주는 옵션(네트워크·훅 신뢰). 고정 모델은 턴마다 따로 넣는다
        if project is None:
            return
        self.home = _codex_home(entry, isolated=project if profile == "comparison" else None)
        # 비교에서는 임시 홈의 권한 설정이 쓰기 범위까지 정한다. sandbox_mode 를 함께 주면 Codex 가 그 설정을 무시한다.
        if profile == "comparison":
            self.sandbox = []
        # EVALS_CODEX_NETWORK=1 이면 작업 공간에 네트워크를 허용한다(세션 안에서 다른 세션을 띄우는 후보를 시험할 때).
        if self.profile == "personal" and os.environ.get("EVALS_CODEX_NETWORK") == "1":
            self.flags += ["-c", "sandbox_workspace_write.network_access=true"]
        # Codex 는 프로젝트 훅을 사용자가 한 번 신뢰해야 실행한다. 프로젝트에 .codex/hooks.json 이 있을 때만(정보 훅이 있던 v3.2~v3.4 커밋)
        # 그 신뢰를 대신한다.
        hooks = Path(project) / ".codex/hooks.json"
        if self.profile == "personal" and hooks.is_file():
            self.flags.append("--dangerously-bypass-hook-trust")
        # v3.2~v3.4 의 세션 시작 정보 훅(wf-context)은 Codex 가 프로젝트를 신뢰해야(trust_level) 읽힌다. 프로젝트를 신뢰한 사용자를 재현하려고
        # 임시 홈의 config.toml 에만 이 프로젝트 신뢰를 더한다.
        if self.profile == "personal" and hooks.is_file() and re.search(r"wf-context/context.py", hooks.read_text(encoding="utf-8", errors="replace")):
            config = Path(self.home) / "config.toml"
            for pdir in (str(project), os.path.realpath(project)):
                entry = f'[projects."{pdir}"]'
                if not (config.is_file() and entry.encode() in config.read_bytes()):
                    with open(config, "ab") as f:
                        f.write(f'\n{entry}\ntrust_level = "trusted"\n'.encode())
            self.project_trusted = True

    def environment(self):
        return {"CODEX_HOME": self.home, **({"HOME": self.home} if self.profile == "comparison" else {})}

    def start(self, prompt, out):
        return self._turn(["codex", "exec", "--json", "--skip-git-repo-check", *self.sandbox, *_model_flags("codex"), *self.flags, "-C", str(self.project), prompt],
                          out, env=self.environment(), stdin=subprocess.DEVNULL)

    def resume(self, prompt, out, from_runner=False):
        """from_runner: 사용자 턴이 아닌 실행기의 반환 턴(네트워크·훅 신뢰 옵션은 주지 않는다)."""
        return self._turn(["codex", "exec", "resume", "--json", "--skip-git-repo-check", *self.sandbox,
                           *_model_flags("codex"), *([] if from_runner else self.flags), self.session_id, prompt], out, cwd=self.project, stdin=subprocess.DEVNULL,
                          env=self.environment())

    def fork(self, prompt, out):
        return self._branch(["codex", "exec", "fork", "--json", "--skip-git-repo-check", *self.sandbox,
                             *_model_flags("codex"), *self.flags, self.session_id, prompt], out, cwd=self.project, stdin=subprocess.DEVNULL,
                            env=self.environment())

    def review(self, directory, prompt, log):
        exe = shutil.which("codex")
        if not exe:
            return None
        home = _codex_home()  # 검토자는 구현자와 홈을 나눠 쓰지 않는다
        try:
            return _review([exe, "exec", "--json", "--skip-git-repo-check", "--sandbox", "workspace-write", *_model_flags("codex"), "-C", str(directory), prompt],
                           directory, log, {"CODEX_HOME": home})
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def close(self, rollout=None):
        """exec 기록(--json)에는 하위 에이전트 생성(spawn_agent)이 남지 않는다. 관찰용으로 이 세션의 원본 기록을 rollout 에 남기고 임시 홈을 지운다."""
        if rollout and self.session_id:
            with open(rollout, "wb") as out:
                for root, _, files in os.walk(Path(self.home) / "sessions"):
                    for f in files:
                        if fnmatch.fnmatchcase(f, f"rollout-*{self.session_id}.jsonl"):
                            out.write((Path(root) / f).read_bytes())
            # 하위 에이전트(독자·검토자)는 다른 세션 파일에 남는다. 그 명령을 볼 수 있게 함께 보존한다.
            others = sorted(p for p in (Path(self.home) / "sessions").rglob("rollout-*.jsonl") if self.session_id not in p.name)
            branches = [p for i in self.branch_ids for p in others if i in p.name]
            others = [p for p in others if p not in branches]
            if branches:
                Path(str(rollout) + ".branches").write_bytes(b"".join(p.read_bytes() for p in branches))
            if others:
                with open(str(rollout) + ".subagents", "wb") as out:
                    for p in others:
                        out.write(json.dumps({"subagent_rollout": p.name}).encode() + b"\n" + p.read_bytes())
        if self.home:
            shutil.rmtree(self.home, ignore_errors=True)


HARNESSES = {"claude": Claude, "codex": Codex}


def review_command(args):
    from verdict import _verify, EXIT
    final_answer = transcript.final_answer
    opt = lambda name: args[args.index(name) + 1] if name in args[:-1] else None
    tool, harness, log = opt("--tool"), opt("--harness"), opt("--log")
    rest, skip = [], {"--tool", "--harness", "--log"}
    it = iter(args)
    for a in it:
        if a in skip:
            next(it, None)
        else:
            rest.append(a)
    unverified = lambda reason, **more: print(json.dumps({"state": "unverified", "reason": reason, "completion": "unverified", **more}, ensure_ascii=False)) or EXIT["unverified"]
    if "--map" not in rest:
        maps = sorted(str(p) for p in Path("work").glob("*/work.md") if p.is_file() and _verify.criteria_text(p.read_text(encoding="utf-8", errors="replace")))
        if len(maps) > 1:
            return unverified("작업 지도가 여러 개라 검토할 지도를 정할 수 없다: " + ", ".join(maps))
        rest += ["--map", maps[0]] if maps else []
    r = subprocess.run([sys.executable, "-I", tool, "prepare", *rest], capture_output=True, text=True)
    sys.stderr.write(r.stderr)
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    if out.get("state") != "ready":  # 한도·근거 불완전 등으로 prepare 가 최종 결과를 냈다
        print(json.dumps(out, ensure_ascii=False)); return r.returncode
    keep = Path(out["kept"]); vlog = keep / "verify.jsonl"
    # 검토자 세션을 판정 대상 폴더에서 띄운다. 종료 코드, 하네스가 없으면 None.
    rc = HARNESSES[harness]().review(out["target_dir"], Path(out["prompt_file"]).read_text(encoding="utf-8"), vlog) if harness in HARNESSES else None
    if log:  # --log 는 최신 회차 기록의 복사본(원시 기록은 회차 폴더에 그대로 있다)
        for src, dst in ((vlog, Path(log)), (Path(str(vlog) + ".err"), Path(log + ".err"))):
            if src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
    seen = {"round": out.get("round"), "kept": str(keep), "log": str(vlog), "verifier_exit_code": rc}
    if rc is None:
        return unverified(f"검토 하네스({harness})를 찾지 못했다. 설치·로그인된 하네스가 있으면 다시 실행한다", **seen)
    if rc != 0:
        return unverified(f"검토자 하네스 종료 코드 {rc}. 재개 조건: 검토자를 띄울 수 있는 환경에서 prepare 부터 다시 실행한다", **seen)
    f = subprocess.run([sys.executable, "-I", tool, "finish", "--round", str(keep)], input=final_answer(vlog), capture_output=True, text=True)
    sys.stderr.write(f.stderr)
    res = json.loads(f.stdout.strip().splitlines()[-1]) if f.stdout.strip() else {"state": "unverified", "reason": "finish 결과 없음"}
    res.update(log=str(vlog), verifier_exit_code=rc)
    print(json.dumps(res, ensure_ascii=False))
    return f.returncode


def snapshot(project):
    """지금 작업 트리(추적 파일과 무시되지 않은 새 파일)를 가지·index 를 건드리지 않고 커밋 하나로 남긴다. 검토의 기준 커밋(--base)으로 쓴다."""
    index = Path(tempfile.mkdtemp()) / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    git = lambda *a: subprocess.run(["git", "-c", "user.name=evals", "-c", "user.email=evals@invalid", "-c", "commit.gpgsign=false", *a],
                                    cwd=project, env=env, capture_output=True, text=True, check=True).stdout.strip()
    try:
        git("add", "-A")
        return git("commit-tree", git("write-tree"), "-m", "evals: 작업 시작 상태")
    finally:
        shutil.rmtree(index.parent, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["review"]:
        sys.exit(review_command(sys.argv[2:]))
    raise SystemExit("사용: session.py review --tool <verify.py> --harness claude|codex <prepare 인자>")
