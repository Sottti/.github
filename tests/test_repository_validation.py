import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import validate_repository
from validate_repository import (REQUIRED_FILES, parse_yaml, validate_action, validate_cleanup_workflow,
                                 validate_tree, validate_workflow)


class RepositoryValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._workflow_fixture = parse_yaml((ROOT / '.github/workflows/ci.yml').read_text(), 'ci.yml')
        cls._cleanup_fixture = parse_yaml(
            (ROOT / '.github/workflows/branch-cleanup.yml').read_text(), 'branch-cleanup.yml'
        )
        cls._action_fixture = parse_yaml((ROOT / 'actions/branch-cleanup/action.yml').read_text(), 'action.yml')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in REQUIRED_FILES:
            destination = self.root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)

    def test_current_repository_is_valid(self):
        validate_tree(self.root)

    def test_unsafe_and_non_mapping_yaml_is_rejected(self):
        for text, message in (('value: !ruby/object:Object {}\n', 'Invalid YAML in sample.yml'),
                              ('- one\n', 'Expected a YAML mapping in sample.yml'),
                              ('', 'Expected a YAML mapping in sample.yml')):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                parse_yaml(text, 'sample.yml')

    def test_repeated_yaml_runs_ruby_once_and_returns_separate_values(self):
        validate_repository.run_ruby_yaml.cache_clear()
        with mock.patch.object(
            validate_repository, '_query_yaml_worker', wraps=validate_repository._query_yaml_worker
        ) as query:
            parse_yaml('jobs: {verify: {}}\n', 'first.yml')['jobs'].clear()
            self.assertEqual(parse_yaml('jobs: {verify: {}}\n', 'second.yml'), {'jobs': {'verify': {}}})
        self.assertEqual(query.call_count, 1)

    def test_invalid_community_configuration_yaml_is_rejected(self):
        (self.root / '.github/ISSUE_TEMPLATE/config.yml').write_text('blank_issues_enabled: [\n')
        with self.assertRaisesRegex(ValueError, 'Invalid YAML'):
            validate_tree(self.root)

    def test_invalid_issue_template_front_matter_is_rejected(self):
        path = self.root / '.github/ISSUE_TEMPLATE/task.md'
        path.write_text('---\nname: [\n---\n# Task\n')
        with self.assertRaisesRegex(ValueError, 'Invalid YAML'):
            validate_tree(self.root)

    def test_pull_request_gate_is_rejected_in_default_ruleset(self):
        path = self.root / 'branch-protection/ruleset.json'
        policy = json.loads(path.read_text())
        policy['rules'].append({'type': 'pull_request', 'parameters': {'required_approving_review_count': 0}})
        path.write_text(json.dumps(policy))
        with self.assertRaisesRegex(ValueError, 'Unexpected or missing policy rules'):
            validate_tree(self.root)



    def test_required_ci_defaults_are_rejected(self):
        path = self.root / 'branch-protection/ruleset.json'
        original = json.loads(path.read_text())
        for kind in ('required_status_checks', 'workflows'):
            with self.subTest(kind=kind):
                policy = copy.deepcopy(original)
                policy['rules'].append({'type': kind, 'parameters': {}})
                path.write_text(json.dumps(policy))
                with self.assertRaisesRegex(ValueError, 'Unexpected or missing policy rules'):
                    validate_tree(self.root)

    def workflow(self):
        return copy.deepcopy(self._workflow_fixture)

    def test_other_automatic_events_and_indirect_callers_are_rejected(self):
        for event in ('schedule', 'pull_request_target', 'push', 'issue_comment',
                      'pull_request_review', 'pull_request_review_comment', 'merge_group',
                      'workflow_run', 'workflow_call', 'repository_dispatch', 'release',
                      'create', 'page_build', 'check_suite'):
            with self.subTest(event=event):
                workflow = self.workflow()
                workflow['on'][event] = None
                with self.assertRaisesRegex(ValueError, 'Allow only'):
                    validate_workflow(workflow)
        for value in ('push', ['pull_request', 'workflow_dispatch']):
            workflow = self.workflow()
            workflow['on'] = value
            with self.assertRaisesRegex(ValueError, 'Allow only'):
                validate_workflow(workflow)

    def test_pr_filters_and_missing_pr_or_manual_triggers_are_rejected(self):
        for change in ('no-pr', 'no-manual', 'paths', 'branches', 'types'):
            workflow = self.workflow()
            if change == 'no-pr':
                del workflow['on']['pull_request']
            elif change == 'no-manual':
                del workflow['on']['workflow_dispatch']
            else:
                filters = {'paths': ['README.md'], 'branches': ['develop'], 'types': ['opened']}
                workflow['on']['pull_request'] = {change: filters[change]}
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'Allow only'):
                validate_workflow(workflow)

    def test_pr_skipping_and_untrusted_manual_sources_are_rejected(self):
        for condition in ("github.event.pull_request.draft == false", 'true',
                          "github.event_name == 'workflow_dispatch'", ''):
            workflow = self.workflow()
            workflow['jobs']['verify']['if'] = condition
            with self.subTest(condition=condition), self.assertRaisesRegex(ValueError, 'trusted develop'):
                validate_workflow(workflow)

    def test_superseded_runs_cancel_only_within_the_same_pr_or_manual_ref(self):
        for change in ('no-cancellation', 'shared-group', 'ref-only', 'no-concurrency'):
            workflow = self.workflow()
            if change == 'no-cancellation':
                workflow['concurrency']['cancel-in-progress'] = False
            elif change == 'shared-group':
                workflow['concurrency']['group'] = 'validation'
            elif change == 'ref-only':
                workflow['concurrency']['group'] = 'validation-${{ github.ref }}'
            else:
                del workflow['concurrency']
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'Cancel superseded'):
                validate_workflow(workflow)

    def test_retained_coverage_cannot_skip_or_hide_failure(self):
        for change in ('skip-job', 'skip-check', 'hide-failure', 'remove-check', 'swallow-failure'):
            workflow = self.workflow()
            job = workflow['jobs']['verify']
            step = next(s for s in job['steps'] if s.get('run', '').startswith('python3 -m unittest'))
            if change == 'skip-job':
                job['if'] = 'false'
            elif change == 'skip-check':
                step['if'] = 'false'
            elif change == 'hide-failure':
                step['continue-on-error'] = True
            elif change == 'remove-check':
                job['steps'].remove(step)
            else:
                step['run'] += ' || true'
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_workflow(workflow)

    def test_extra_workflow_cannot_reintroduce_automatic_ci(self):
        (self.root / '.github/workflows/legacy.yaml').write_text('on: push\njobs: {}\n')
        with self.assertRaisesRegex(ValueError, 'Unexpected workflow'):
            validate_tree(self.root)

    def test_non_ci_safeguards_remain_required(self):
        path = self.root / 'branch-protection/ruleset.json'
        original = json.loads(path.read_text())
        for kind in ('deletion', 'non_fast_forward', 'required_linear_history'):
            policy = copy.deepcopy(original)
            policy['rules'] = [r for r in policy['rules'] if r['type'] != kind]
            path.write_text(json.dumps(policy))
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                validate_tree(self.root)

    def cleanup(self):
        return copy.deepcopy(self._cleanup_fixture)

    def test_branch_cleanup_workflow_stays_weekly_trusted_and_pinned(self):
        for change in ('pull-request', 'push', 'real-manual', 'any-ref', 'broad-permission', 'unpinned', 'extra-step'):
            workflow = self.cleanup()
            job = workflow['jobs']['cleanup']
            if change == 'pull-request':
                workflow['on']['pull_request'] = None
            elif change == 'push':
                workflow['on'] = {'push': None}
            elif change == 'real-manual':
                workflow['on']['workflow_dispatch']['inputs']['dry_run']['default'] = False
            elif change == 'any-ref':
                job['if'] = "github.repository == 'Sottti/.github'"
            elif change == 'broad-permission':
                job['permissions']['actions'] = 'write'
            elif change == 'unpinned':
                job['steps'][0]['uses'] = 'Sottti/.github/actions/branch-cleanup@develop'
            else:
                job['steps'].append({'run': 'true'})
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_cleanup_workflow(workflow)

    def action(self):
        return copy.deepcopy(self._action_fixture)

    def test_branch_cleanup_actions_are_pinned_by_full_sha(self):
        for reference in ('actions/checkout@v7', 'actions/checkout@develop', 'actions/checkout@3d3c42e'):
            action = self.action()
            next(step for step in action['runs']['steps'] if 'uses' in step)['uses'] = reference
            with self.subTest(reference=reference), self.assertRaisesRegex(ValueError, 'full commit SHA'):
                validate_action(action)

    def test_branch_cleanup_commands_never_expand_inputs_inline(self):
        action = self.action()
        step = next(step for step in action['runs']['steps'] if 'run' in step)
        step['run'] = 'echo "${{ inputs.keep }}"'
        with self.assertRaisesRegex(ValueError, 'through env'):
            validate_action(action)

    def test_branch_cleanup_keeps_its_precheck_and_failures(self):
        for change in ('no-precheck', 'hide-failure', 'other-runtime', 'new-input'):
            action = self.action()
            steps = action['runs']['steps']
            if change == 'no-precheck':
                steps.pop(0)
            elif change == 'hide-failure':
                steps[-1]['continue-on-error'] = True
            elif change == 'other-runtime':
                action['runs']['using'] = 'node24'
            else:
                action['inputs']['branches'] = {'default': ''}
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_action(action)

    def test_parse_yaml_rejects_invalid_untrusted_and_non_mapping_without_breaking_worker(self):
        validate_repository.run_ruby_yaml.cache_clear()
        self.assertEqual(parse_yaml('before: true\n', 'before.yml'), {'before': True})
        worker_pid = validate_repository._yaml_worker.pid

        for label, payload, pattern in (
            ('invalid-yaml', 'key: [\n', 'Invalid YAML'),
            ('untrusted-tag', 'payload: !ruby/object:Object {}\n', 'Invalid YAML'),
            ('sequence', '- one\n- two\n', 'Expected a YAML mapping'),
            ('scalar', 'just-a-string\n', 'Expected a YAML mapping'),
            ('empty', '', 'Expected a YAML mapping'),
        ):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, pattern):
                parse_yaml(payload, f'{label}.yml')

        self.assertEqual(parse_yaml('after: 1\n', 'after.yml'), {'after': 1})
        self.assertEqual(validate_repository._yaml_worker.pid, worker_pid)

    def test_parse_yaml_and_validate_tree_reuse_single_ruby_worker(self):
        validate_repository.run_ruby_yaml.cache_clear()
        validate_repository._close_yaml_worker()
        with mock.patch.object(
            validate_repository.subprocess, 'Popen', wraps=subprocess.Popen
        ) as mock_popen:
            validate_tree(self.root)
            self.assertEqual(parse_yaml('first: 1\n', 'first.yml'), {'first': 1})
            with self.assertRaisesRegex(ValueError, 'Invalid YAML'):
                parse_yaml('broken: [\n', 'broken.yml')
            self.assertEqual(parse_yaml('second: 2\n', 'second.yml'), {'second': 2})
        self.assertEqual(mock_popen.call_count, 1)

    def test_parse_yaml_recovers_after_unexpected_worker_exit(self):
        validate_repository.run_ruby_yaml.cache_clear()
        self.assertEqual(parse_yaml('initial: true\n', 'initial.yml'), {'initial': True})
        old_worker = validate_repository._yaml_worker
        old_worker.terminate()
        old_worker.wait(timeout=5)
        self.assertEqual(parse_yaml('recovered: true\n', 'recovered.yml'), {'recovered': True})
        self.assertIsNot(validate_repository._yaml_worker, old_worker)


if __name__ == '__main__':
    unittest.main()
