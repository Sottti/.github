"""Validate the shared files and the documented protected-branch contract."""

import atexit
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess


REQUIRED_FILES = [
    'README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'CLAUDE.md', '.github/pull_request_template.md',
    '.github/ISSUE_TEMPLATE/bug_report.md', '.github/ISSUE_TEMPLATE/task.md',
    '.github/ISSUE_TEMPLATE/config.yml', 'branch-protection/README.md',
    'branch-protection/ruleset.json', '.github/workflows/ci.yml', '.github/workflows/branch-cleanup.yml',
    'actions/branch-cleanup/action.yml', 'actions/branch-cleanup/branch_cleanup.py',
    'actions/branch-cleanup/README.md',
]
BRANCH_CLEANUP_INPUTS = {'base', 'keep', 'stale-days', 'dry-run', 'token'}

_YAML_WORKER_SCRIPT = """
STDOUT.sync = true
STDIN.each_line do |line|
  begin
    value = YAML.safe_load(JSON.parse(line))
    STDOUT.puts(JSON.generate({ ok: true, value: value }))
  rescue Psych::SyntaxError, StandardError => e
    STDOUT.puts(JSON.generate({ ok: false, error: e.message }))
  end
end
"""
_yaml_worker = None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _close_yaml_worker():
    global _yaml_worker
    worker = _yaml_worker
    _yaml_worker = None
    if worker is None:
        return
    try:
        if worker.stdin is not None:
            try:
                worker.stdin.close()
            except OSError:
                pass
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()
    finally:
        for stream in (worker.stdout, worker.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


atexit.register(_close_yaml_worker)


def _get_yaml_worker():
    global _yaml_worker
    if _yaml_worker is None or _yaml_worker.poll() is not None:
        if _yaml_worker is not None:
            _close_yaml_worker()
        _yaml_worker = subprocess.Popen(
            ['ruby', '-ryaml', '-rjson', '-e', _YAML_WORKER_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
        )
    return _yaml_worker


def _query_yaml_worker(text):
    payload = json.dumps(text) + '\n'
    last_error = ''
    for attempt in range(2):
        worker = _get_yaml_worker()
        try:
            worker.stdin.write(payload)
            worker.stdin.flush()
            response_line = worker.stdout.readline()
        except (BrokenPipeError, OSError) as exc:
            last_error = str(exc)
            _close_yaml_worker()
            if attempt == 0:
                continue
            raise RuntimeError(last_error) from exc
        if response_line:
            return response_line
        stderr = worker.stderr.read().strip() if worker.stderr is not None else ''
        last_error = stderr or 'YAML worker exited unexpectedly'
        _close_yaml_worker()
        if attempt == 0:
            continue
    raise RuntimeError(last_error)


@lru_cache(maxsize=None)
def run_ruby_yaml(text):
    # Ruby/Psych is available in the standard GitHub-hosted Ubuntu image.
    # Safe loading rejects malformed YAML and untrusted object tags.
    # Starting Ruby is slow and the tests parse the same files many times,
    # so reuse one persistent worker and cache its JSON response per text.
    return _query_yaml_worker(text)


def parse_yaml(text, name):
    try:
        response = json.loads(run_ruby_yaml(text))
    except RuntimeError as exc:
        raise ValueError(f'Invalid YAML in {name}: {exc}') from exc
    require(response.get('ok'), f"Invalid YAML in {name}: {str(response.get('error', '')).strip()}")
    value = response.get('value')
    require(isinstance(value, dict), f'Expected a YAML mapping in {name}')
    return value


def validate_policy(policy):
    require(policy.get('name') == 'Common branch protection', 'Unexpected ruleset name')
    require(policy.get('target') == 'branch', 'Ruleset must target branches')
    require(policy.get('enforcement') == 'active', 'Ruleset must be active')
    require(policy.get('bypass_actors') == [], 'Bypass actors must be empty')
    require(policy.get('conditions') == {'ref_name': {
        'include': ['~DEFAULT_BRANCH', 'refs/heads/develop'], 'exclude': []}},
        'Protect the default branch and develop without exclusions')
    rules = {rule['type']: rule for rule in policy['rules']}
    require(len(rules) == len(policy['rules']), 'Duplicate rule types')
    require(set(rules) == {'deletion', 'non_fast_forward', 'required_linear_history'},
            'Unexpected or missing policy rules')


TRUSTED_JOB = """github.repository == 'Sottti/.github' &&
(github.event_name == 'pull_request' ||
(github.ref == 'refs/heads/develop' && github.event_name == 'workflow_dispatch'))"""
RETAINED_COMMANDS = (
    'python3 -m unittest discover -s tests',
    'python3 scripts/validate_repository.py',
)


def validate_workflow(workflow):
    require(workflow.get('on') == {
        'pull_request': None,
        'workflow_dispatch': None,
    }, 'Allow only unfiltered pull requests and explicit manual dispatch; no schedule')
    require(workflow.get('permissions') == {'contents': 'read'},
            'Validation needs only read access')
    require(workflow.get('concurrency') == {
        'group': 'validation-${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}',
        'cancel-in-progress': True,
    }, 'Cancel superseded runs within each PR or manual ref without cancelling other PRs')
    require(set(workflow.get('jobs', {})) == {'verify'}, 'Retain the verify job inventory')
    job = workflow['jobs']['verify']
    require(' '.join(str(job.get('if', '')).split()) == ' '.join(TRUSTED_JOB.split()),
            'Run PR validation or manual validation on trusted develop')
    require(job.get('runs-on') == 'ubuntu-latest' and job.get('timeout-minutes') == 10,
            'Preserve the validation runner and timeout')
    require('uses' not in job and not job.get('continue-on-error'),
            'Retain local job execution and failure semantics')
    steps = job.get('steps', [])
    require(isinstance(steps, list), 'Expected validation steps')
    for command in RETAINED_COMMANDS:
        checks = [step for step in steps if step.get('run') == command]
        require(len(checks) == 1 and 'if' not in checks[0]
                and not checks[0].get('continue-on-error'),
                'Retain unconditional failing validation: ' + command)
    checkouts = [step for step in steps if str(step.get('uses', '')).startswith('actions/checkout@')]
    require(len(checkouts) == 1 and 'if' not in checkouts[0]
            and checkouts[0].get('with') == {'persist-credentials': False},
            'Check out the event source without credentials or source overrides')
    require(not any(step.get('continue-on-error') for step in steps),
            'Do not hide validation failures')


def validate_action(action):
    """Every repository runs the shared branch cleanup with write access, so keep it small and closed."""
    require(set(action.get('inputs', {})) == BRANCH_CLEANUP_INPUTS,
            'Change the branch cleanup inputs together with the table in its README.md')
    runs = action.get('runs', {})
    require(runs.get('using') == 'composite', 'The branch cleanup is a composite action')
    steps = runs.get('steps', [])
    require(isinstance(steps, list) and steps, 'Expected branch cleanup steps')
    for step in steps:
        require(not step.get('continue-on-error'), 'Do not hide branch cleanup failures')
        if 'uses' in step:
            require(re.fullmatch(r'[\w.-]+/[\w./-]+@[0-9a-f]{40}', str(step['uses'])) is not None,
                    'Pin every action the branch cleanup uses by full commit SHA: ' + str(step['uses']))
        else:
            command = str(step.get('run', ''))
            require(step.get('shell') == 'bash' and command,
                    'Each branch cleanup command runs in bash')
            require('${{' not in command,
                    'Pass inputs to branch cleanup commands through env, never inside the command')
    commands = [str(step.get('run', '')) for step in steps]
    require(any('"$GITHUB_ACTION_PATH/branch_cleanup.py" --precheck' in command for command in commands),
            'Keep the branch cleanup precheck, which skips repositories with nothing to clean')


CLEANUP_JOB = "github.repository == 'Sottti/.github' && github.ref == 'refs/heads/develop'"


def validate_cleanup_workflow(workflow):
    """The weekly branch cleanup is the one scheduled workflow, and it runs no validation."""
    events = workflow.get('on') or {}
    require(set(events) == {'schedule', 'workflow_dispatch'},
            'Branch cleanup runs only on its weekly schedule or by hand')
    require(events['schedule'] == [{'cron': '30 3 * * 0', 'timezone': 'Europe/Madrid'}],
            'Keep the branch cleanup in its timetable slot')
    dispatch = events.get('workflow_dispatch') or {}
    require(dispatch.get('inputs', {}).get('dry_run', {}).get('default') is True,
            'A manual branch cleanup is a dry run by default')
    require(workflow.get('permissions') == {}, 'Branch cleanup grants access only to its job')
    require(set(workflow.get('jobs', {})) == {'cleanup'}, 'Expected one branch cleanup job')
    job = workflow['jobs']['cleanup']
    require(job.get('if') == CLEANUP_JOB, 'Run the branch cleanup only on trusted develop here')
    require(job.get('permissions') == {'contents': 'write', 'pull-requests': 'read'},
            'Branch cleanup needs only contents write and pull requests read')
    steps = job.get('steps', [])
    require(len(steps) == 1 and re.fullmatch(r'Sottti/\.github/actions/branch-cleanup@[0-9a-f]{40}',
                                             str(steps[0].get('uses', ''))) is not None,
            'Branch cleanup calls only the shared action, pinned by full commit SHA')


def validate_tree(root):
    root = Path(root)
    for name in REQUIRED_FILES:
        require((root / name).read_text(encoding='utf-8').strip(), f'Empty shared file: {name}')
    parse_yaml((root / '.github/ISSUE_TEMPLATE/config.yml').read_text(), 'config.yml')
    for path in (root / '.github/ISSUE_TEMPLATE').glob('*.md'):
        match = re.match(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)', path.read_text(), re.S)
        require(match is not None, f'Missing YAML front matter in {path}')
        metadata = parse_yaml(match.group(1), str(path))
        require(all(isinstance(metadata.get(key), str) and metadata[key].strip()
                    for key in ['name', 'about']), f'Missing template name or about in {path}')
    validate_policy(json.loads((root / 'branch-protection/ruleset.json').read_text()))
    workflows = sorted(path.relative_to(root).as_posix()
                       for path in (root / '.github/workflows').rglob('*')
                       if path.is_file() and path.suffix in ('.yml', '.yaml'))
    require(workflows == ['.github/workflows/branch-cleanup.yml', '.github/workflows/ci.yml'],
            'Unexpected workflow: audit every automatic or reusable caller before adding coverage')
    validate_workflow(parse_yaml((root / '.github/workflows/ci.yml').read_text(), 'ci.yml'))
    validate_cleanup_workflow(parse_yaml((root / '.github/workflows/branch-cleanup.yml').read_text(),
                                         'branch-cleanup.yml'))
    validate_action(parse_yaml((root / 'actions/branch-cleanup/action.yml').read_text(), 'action.yml'))


if __name__ == '__main__':
    validate_tree(Path(__file__).resolve().parents[1])
    print('Shared files, PR/manual workflow, branch cleanup action and branch policy are valid')
