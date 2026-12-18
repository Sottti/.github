#!/usr/bin/env python3
"""Tests for the shared branch cleanup script."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "actions" / "branch-cleanup"))

import branch_cleanup as cleanup  # noqa: E402

NOW = datetime.datetime(2026, 12, 10, 12, 0, tzinfo=datetime.timezone.utc)
DEFAULT = cleanup.Settings()


def branch(name: str, days: float = 0, **facts: bool) -> cleanup.Branch:
    return cleanup.Branch(name=name, sha="0" * 40, last_commit=NOW - datetime.timedelta(days=days), **facts)


class DeletionReasonTest(unittest.TestCase):
    def test_keeps_the_base_whatever_its_state(self):
        self.assertIsNone(cleanup.deletion_reason(
            branch("develop", days=400, merged=True, content_merged=True, closed_unmerged_at_head=True), NOW, DEFAULT))

    def test_keeps_a_dependabot_branch_only_while_its_pull_request_is_open(self):
        self.assertIsNone(cleanup.deletion_reason(
            branch("dependabot/gradle/foo-1.2", days=400, open_pull_request=True), NOW, DEFAULT))
        self.assertEqual(cleanup.deletion_reason(branch("dependabot/gradle/foo-1.2", days=1 / 24), NOW, DEFAULT),
                         "Dependabot has no open pull request for it")
        self.assertIsNone(cleanup.deletion_reason(branch("dependabot/gradle/just-pushed", days=0.04), NOW, DEFAULT))
        self.assertEqual(cleanup.deletion_reason(branch("dependabot/npm/x", pull_request_merged_at_head=True), NOW,
                                                 DEFAULT), "a pull request merged it at this head")
        self.assertIsNone(cleanup.deletion_reason(branch("sotti/dependabot/x"), NOW, DEFAULT))

    def test_main_is_judged_like_any_other_branch(self):
        self.assertEqual(cleanup.deletion_reason(branch("main", merged=True), NOW, DEFAULT), "already in develop")

    def test_keeps_a_branch_with_an_open_pull_request_whatever_its_state(self):
        self.assertIsNone(cleanup.deletion_reason(
            branch("claude/x", days=400, merged=True, open_pull_request=True), NOW, DEFAULT))

    def test_deletes_a_branch_already_in_develop(self):
        self.assertEqual(cleanup.deletion_reason(branch("sotti/x", merged=True), NOW, DEFAULT), "already in develop")

    def test_deletes_a_branch_whose_merge_changes_nothing(self):
        self.assertEqual(cleanup.deletion_reason(branch("sotti/x", content_merged=True), NOW, DEFAULT),
                         "merging it into develop changes nothing")

    def test_deletes_a_branch_a_pull_request_merged_at_its_head(self):
        self.assertEqual(cleanup.deletion_reason(branch("fix/x", pull_request_merged_at_head=True), NOW, DEFAULT),
                         "a pull request merged it at this head")

    def test_deletes_a_branch_whose_pull_request_was_closed_without_merging(self):
        self.assertEqual(cleanup.deletion_reason(branch("fix/x", closed_unmerged_at_head=True), NOW, DEFAULT),
                         "its pull request was closed without merging")

    def test_deletes_any_branch_once_stale_merged_or_not(self):
        for name in ("claude/x", "codex/x", "test/x", "sotti/x", "fix/x", "move-material-pr5"):
            with self.subTest(name=name):
                self.assertIsNone(cleanup.deletion_reason(branch(name, days=29.9), NOW, DEFAULT))
                self.assertEqual(cleanup.deletion_reason(branch(name, days=30), NOW, DEFAULT), "no commit for 30 days")

    def test_never_deletes_an_always_kept_branch_for_age(self):
        settings = cleanup.Settings(keep=("pr-assets/*",))
        for name in ("develop", "pr-assets/x"):
            with self.subTest(name=name):
                self.assertIsNone(cleanup.deletion_reason(branch(name, days=400), NOW, settings))
        self.assertIsNone(cleanup.deletion_reason(branch("old/x", days=400, open_pull_request=True), NOW, settings))


class SettingsTest(unittest.TestCase):
    def test_defaults_match_the_documented_inputs(self):
        settings = cleanup.settings_from({})
        self.assertEqual(settings, cleanup.Settings(base="develop", keep=(), stale_days=30))

    def test_reads_the_inputs_one_per_line(self):
        settings = cleanup.settings_from({"BASE": "main ", "KEEP": "pr-assets/*\nbackup/*\n",
                                          "STALE_DAYS": "14"})
        self.assertEqual(settings, cleanup.Settings(base="main", keep=("pr-assets/*", "backup/*"), stale_days=14))

    def test_rejects_a_stale_days_that_is_not_a_positive_whole_number(self):
        for value in ("0", "-1", "7.5", "seven"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cleanup.settings_from({"STALE_DAYS": value})

    def test_a_custom_base_and_keep_pattern_always_stay(self):
        settings = cleanup.Settings(base="trunk", keep=("pr-assets/*",))
        for name in ("trunk", "pr-assets/42"):
            with self.subTest(name=name):
                self.assertIsNone(cleanup.deletion_reason(branch(name, days=400, merged=True), NOW, settings))
        self.assertEqual(cleanup.deletion_reason(branch("develop", merged=True), NOW, settings), "already in trunk")
        self.assertEqual(cleanup.deletion_reason(branch("pr-assets", merged=True), NOW, settings), "already in trunk")

    def test_keep_patterns_match_the_whole_name(self):
        settings = cleanup.Settings(keep=("pr-assets/*",))
        self.assertFalse(settings.kept("old/pr-assets/1"))
        self.assertTrue(settings.kept("pr-assets/a/b"))


class PrecheckTest(unittest.TestCase):
    def run_precheck(self, names, environment=None, open_names=frozenset()):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        output = Path(directory.name) / "output"
        environment = {"GITHUB_TOKEN": "token", "GITHUB_REPOSITORY": "Sottti/Example",
                       "GITHUB_OUTPUT": str(output), **(environment or {})}
        with unittest.mock.patch.dict(os.environ, environment, clear=True), \
                unittest.mock.patch.object(cleanup, "branch_names", lambda _repo, _token: iter(names)), \
                unittest.mock.patch.object(cleanup, "open_pull_request_branches",
                                           lambda _repo, _token: set(open_names)), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(cleanup.main(["--precheck"]), 0)
        return output.read_text(), printed.getvalue()

    def test_nothing_to_clean_when_every_branch_always_stays(self):
        written, printed = self.run_precheck(["develop", "dependabot/npm/x", "pr-assets/1", "pr-assets/2"],
                                             {"KEEP": "pr-assets/*"}, open_names={"develop", "dependabot/npm/x"})
        self.assertEqual(written, "needed=false\n")
        self.assertEqual(printed, "Nothing to clean: all 4 branches always stay.\n")

    def test_a_dependabot_branch_without_an_open_pull_request_needs_the_full_check(self):
        written, _ = self.run_precheck(["develop", "dependabot/npm/x"])
        self.assertEqual(written, "needed=true\n")

    def test_branches_of_open_pull_requests_need_no_check(self):
        written, _ = self.run_precheck(["develop", "claude/head", "stack/base"],
                                       open_names={"develop", "claude/head", "stack/base"})
        self.assertEqual(written, "needed=false\n")

    def test_any_other_branch_needs_the_full_check(self):
        written, printed = self.run_precheck(["develop", "claude/x", "feature/y"])
        self.assertEqual(written, "needed=true\n")
        self.assertEqual(printed, "2 of 3 branches to check.\n")


class GitTest(unittest.TestCase):
    """Runs the git parts against a real bare remote and a clone of it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.remote, self.clone = root / "remote.git", root / "clone"
        environment = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                       "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
                       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.run_git(root, "init", "--quiet", "--bare", "--initial-branch=develop", str(self.remote))
        self.run_git(root, "clone", "--quiet", str(self.remote), str(self.clone))
        self.commit("a.txt", "a\n")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:develop")
        previous = Path.cwd()
        os.chdir(self.clone)
        self.addCleanup(os.chdir, previous)

    @staticmethod
    def run_git(directory: Path, *args: str) -> str:
        return subprocess.run(["git", "-C", str(directory), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, path: str, text: str, message: str = "Change") -> str:
        (self.clone / path).write_text(text)
        self.run_git(self.clone, "add", path)
        self.run_git(self.clone, "commit", "--quiet", "-m", message)
        return self.run_git(self.clone, "rev-parse", "HEAD")

    def push_branch(self, name: str, path: str, text: str) -> str:
        self.run_git(self.clone, "checkout", "--quiet", "-B", name, "origin/develop")
        sha = self.commit(path, text)
        self.run_git(self.clone, "push", "--quiet", "origin", f"HEAD:refs/heads/{name}")
        return sha

    def land_on_develop(self, path: str, text: str) -> None:
        """Squash-lands a change onto develop as a new commit, as land does."""
        self.run_git(self.clone, "checkout", "--quiet", "-B", "develop", "origin/develop")
        self.commit(path, text, message="Squashed")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:develop")
        self.run_git(self.clone, "fetch", "--quiet", "origin")

    def test_reads_history_merges_and_content_merges(self):
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/claude/merged")
        self.push_branch("claude/landed", "b.txt", "b\n")
        self.push_branch("claude/open", "c.txt", "c\n")
        self.land_on_develop("b.txt", "b\n")
        self.assertEqual(cleanup.merged_branches("develop"), {"develop", "claude/merged"})
        base_tree = cleanup.git("rev-parse", "refs/remotes/origin/develop^{tree}")
        self.assertTrue(cleanup.merges_to_nothing("claude/landed", "develop", base_tree))
        self.assertFalse(cleanup.merges_to_nothing("claude/open", "develop", base_tree))
        names = {name for name, _, _ in cleanup.remote_branches()}
        self.assertEqual(names, {"develop", "claude/merged", "claude/landed", "claude/open"})

    def test_reads_git_in_english_whatever_the_language_setting(self):
        sha = self.push_branch("claude/es", "es.txt", "es\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        with unittest.mock.patch.dict(os.environ, {"LC_ALL": "es_ES.UTF-8", "LANG": "es_ES.UTF-8"}), \
                unittest.mock.patch.object(cleanup.subprocess, "run", wraps=cleanup.subprocess.run) as run, \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cleanup.delete([("claude/es", sha)], cleanup.git_push), (["claude/es"], []))
        self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")

    def test_a_branch_deleted_since_the_fetch_is_not_a_failure(self):
        sha = self.push_branch("claude/gone", "g.txt", "g\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        self.run_git(self.clone, "push", "--quiet", "origin", ":refs/heads/claude/gone")
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cleanup.delete([("claude/gone", sha)], cleanup.git_push), ([], []))

    def test_an_unrelated_history_is_kept_without_stopping_the_run(self):
        self.run_git(self.clone, "checkout", "--quiet", "--orphan", "data")
        self.commit("data.txt", "data\n")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:refs/heads/data")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        base_tree = cleanup.git("rev-parse", "refs/remotes/origin/develop^{tree}")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertIsNone(cleanup.merges_to_nothing("data", "develop", base_tree))
        self.assertIn("No content check for data", errors.getvalue())

    def test_a_branch_whose_content_check_failed_goes_only_for_its_age(self):
        self.run_git(self.clone, "checkout", "--quiet", "--orphan", "claude/unrelated")
        self.commit("data.txt", "data\n")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:refs/heads/claude/unrelated")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        sha = self.run_git(self.clone, "rev-parse", "refs/remotes/origin/claude/unrelated")
        code, output = self.run_main("--dry-run", facts=(set(), {"claude/unrelated": sha}, set()))
        self.assertEqual(code, 0)
        self.assertNotIn("claude/unrelated", output)
        later = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=31)
        with unittest.mock.patch.object(cleanup.datetime, "datetime", wraps=datetime.datetime) as clock:
            clock.now.return_value = later
            code, output = self.run_main("--dry-run", facts=(set(), {"claude/unrelated": sha}, set()))
        self.assertEqual(code, 0)
        self.assertIn(f"Would delete claude/unrelated at {sha}: no commit for 31 days.", output)

    def test_a_conflicting_branch_is_not_content_merged(self):
        self.push_branch("claude/conflict", "a.txt", "branch\n")
        self.land_on_develop("a.txt", "develop\n")
        base_tree = cleanup.git("rev-parse", "refs/remotes/origin/develop^{tree}")
        self.assertFalse(cleanup.merges_to_nothing("claude/conflict", "develop", base_tree))

    def test_deletes_a_squash_merged_branch_that_now_conflicts_but_not_one_pushed_to_since(self):
        merged = self.push_branch("claude/squashed", "a.txt", "branch\n")
        self.land_on_develop("a.txt", "branch\n")
        self.land_on_develop("a.txt", "develop moved on\n")
        self.push_branch("claude/more-work", "m.txt", "m\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        landed_earlier = self.run_git(self.clone, "rev-parse", "refs/remotes/origin/claude/more-work^")
        facts = (set(), {}, {("claude/squashed", merged), ("claude/more-work", landed_earlier)})
        code, output = self.run_main("--dry-run", facts=facts)
        self.assertEqual(code, 0)
        self.assertEqual(output, f"Would delete claude/squashed at {merged}: a pull request merged it at this head.\n"
                                 "1 of 3 branches to delete.\n")

    def test_a_branch_merged_at_its_head_needs_no_content_check(self):
        merged = self.push_branch("claude/squashed", "s.txt", "s\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        with unittest.mock.patch.object(cleanup, "merges_to_nothing", side_effect=AssertionError("checked")):
            code, output = self.run_main("--dry-run", facts=(set(), {}, {("claude/squashed", merged)}))
        self.assertEqual(code, 0)
        self.assertIn(f"Would delete claude/squashed at {merged}: a pull request merged it at this head.", output)

    def test_deletes_in_batches_and_keeps_a_branch_pushed_to_since_the_fetch(self):
        shas = {name: self.push_branch(name, f"{index}.txt", "x\n")
                for index, name in enumerate(("claude/a", "claude/b", "claude/moved"))}
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        self.commit("later.txt", "later\n")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:refs/heads/claude/moved")
        with unittest.mock.patch.object(cleanup, "BATCH", 2), contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            gone, failed = cleanup.delete(sorted(shas.items()), cleanup.git_push)
        self.assertEqual((gone, failed), (["claude/a", "claude/b"], []))
        self.assertEqual(output.getvalue(), "Kept claude/moved: it moved or went since the check.\n")
        remaining = self.run_git(self.clone, "ls-remote", "--heads", "origin")
        self.assertEqual(re.findall(r"refs/heads/(\S+)", remaining), ["claude/moved", "develop"])

    def test_keeps_a_branch_an_open_pull_request_started_using_since_the_check(self):
        shas = {name: self.push_branch(name, f"{index}.txt", "x\n")
                for index, name in enumerate(("claude/a", "claude/now-a-head", "claude/now-a-base"))}
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        reads = []

        def in_use():
            reads.append(1)
            return {"develop", "claude/now-a-head", "claude/now-a-base"}

        with unittest.mock.patch.object(cleanup, "BATCH", 2), contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            gone, failed = cleanup.delete(sorted(shas.items()), cleanup.git_push, in_use)
        self.assertEqual((gone, failed), (["claude/a"], []))
        self.assertEqual(len(reads), 2, "re-read before every batch")
        self.assertEqual(output.getvalue(), "Kept claude/now-a-base: an open pull request uses it now.\n"
                                            "Kept claude/now-a-head: an open pull request uses it now.\n")
        remaining = self.run_git(self.clone, "ls-remote", "--heads", "origin")
        self.assertEqual(re.findall(r"refs/heads/(\S+)", remaining),
                         ["claude/now-a-base", "claude/now-a-head", "develop"])

    def run_main(self, *arguments, facts=(set(), {}, set())):
        environment = {"GITHUB_TOKEN": "token", "GITHUB_REPOSITORY": "Sottti/Example", "KEEP": "pr-assets/*"}
        with unittest.mock.patch.dict(os.environ, environment), \
                unittest.mock.patch.object(cleanup, "closed_pull_request_facts",
                                           lambda _repo, _token, _base, _heads: (facts[1], facts[2])), \
                unittest.mock.patch.object(cleanup, "open_pull_request_branches", lambda _repo, _token: facts[0]), \
                contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()):
            code = cleanup.main(list(arguments))
        return code, output.getvalue()

    def test_skips_closed_pull_request_api_calls_when_no_unmerged_candidates_remain(self):
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/pr-assets/1")
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/claude/merged")
        self.push_branch("claude/open-pr", "o.txt", "o\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        urls = []

        def fake_api_list(url, _token):
            urls.append(url)
            if "state=open" in url:
                return [{"head": {"ref": "claude/open-pr", "sha": "1", "repo": {"full_name": "Sottti/Example"}},
                         "base": {"ref": "develop"}}]
            raise AssertionError(f"Unexpected API call: {url}")

        environment = {"GITHUB_TOKEN": "token", "GITHUB_REPOSITORY": "Sottti/Example", "KEEP": "pr-assets/*"}
        with unittest.mock.patch.dict(os.environ, environment), \
                unittest.mock.patch.object(cleanup, "api_list", fake_api_list), \
                contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()):
            code = cleanup.main(["--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(urls, ["https://api.github.com/repos/Sottti/Example/pulls?state=open&per_page=100"])
        self.assertIn("Would delete claude/merged", output.getvalue())
        self.assertIn("1 of 4 branches to delete.", output.getvalue())

    def test_queries_closed_pull_requests_only_for_unmerged_candidate_branches(self):
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/pr-assets/1")
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/claude/merged")
        self.push_branch("claude/open-pr", "o.txt", "o\n")
        squashed_sha = self.push_branch("claude/squashed", "a.txt", "branch\n")
        self.land_on_develop("a.txt", "develop moved on\n")
        abandoned_sha = self.push_branch("feature/abandoned+1", "x.txt", "x\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")

        urls = []
        closed_by_head = {
            "Sottti:claude/squashed": [
                {"head": {"ref": "claude/squashed", "sha": squashed_sha, "repo": {"full_name": "Sottti/Example"}},
                 "base": {"ref": "develop"}, "closed_at": "2026-12-01", "merged_at": "2026-12-01"},
            ],
            "Sottti:feature/abandoned+1": [
                {"head": {"ref": "feature/abandoned+1", "sha": abandoned_sha, "repo": {"full_name": "Sottti/Example"}},
                 "base": {"ref": "develop"}, "closed_at": "2026-12-02", "merged_at": None},
            ],
        }

        def fake_api_page(url, _token):
            urls.append(url)
            parsed = cleanup.urllib.parse.urlparse(url)
            params = cleanup.urllib.parse.parse_qs(parsed.query)
            if params.get("state") == ["open"]:
                return [{"head": {"ref": "claude/open-pr", "sha": "1", "repo": {"full_name": "Sottti/Example"}},
                         "base": {"ref": "develop"}}], {}
            if params.get("state") == ["closed"]:
                if "head" not in params:
                    return [], {"next": url + "&page=2", "last": url + "&page=9"}
                return closed_by_head.get(params["head"][0], []), {}
            raise AssertionError(f"Unexpected API call: {url}")

        environment = {"GITHUB_TOKEN": "token", "GITHUB_REPOSITORY": "Sottti/Example", "KEEP": "pr-assets/*"}
        with unittest.mock.patch.dict(os.environ, environment), \
                unittest.mock.patch.object(cleanup, "api_page", fake_api_page), \
                contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()):
            code = cleanup.main(["--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(urls, [
            "https://api.github.com/repos/Sottti/Example/pulls?state=open&per_page=100",
            "https://api.github.com/repos/Sottti/Example/pulls?state=closed&per_page=100",
            "https://api.github.com/repos/Sottti/Example/pulls?state=closed&per_page=100"
            "&head=Sottti%3Aclaude%2Fsquashed",
            "https://api.github.com/repos/Sottti/Example/pulls?state=closed&per_page=100"
            "&head=Sottti%3Afeature%2Fabandoned%2B1",
        ])
        self.assertIn(f"Would delete claude/squashed at {squashed_sha}: a pull request merged it at this head.",
                      output.getvalue())
        self.assertIn(f"Would delete feature/abandoned+1 at {abandoned_sha}: its pull request was closed without merging.",
                      output.getvalue())
        self.assertIn("3 of 6 branches to delete.", output.getvalue())

    def test_a_run_deletes_only_what_its_dry_run_lists(self):
        landed = self.push_branch("claude/landed", "b.txt", "b\n")
        self.push_branch("claude/stacked-base", "s.txt", "s\n")
        self.land_on_develop("b.txt", "b\n")
        self.land_on_develop("s.txt", "s\n")
        self.run_git(self.clone, "push", "--quiet", "origin", "origin/develop:refs/heads/pr-assets/1")
        self.push_branch("sotti/wip", "w.txt", "w\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        facts = ({"develop", "claude/stacked-base"}, {}, set())
        code, output = self.run_main("--dry-run", facts=facts)
        self.assertEqual(code, 0)
        self.assertEqual(output, f"Would delete claude/landed at {landed}: merging it into develop changes nothing.\n"
                                 "1 of 5 branches to delete.\n")
        code, output = self.run_main(facts=facts)
        self.assertEqual(code, 0)
        self.assertEqual(output, f"Deleting claude/landed at {landed}: merging it into develop changes nothing.\n"
                                 "1 of 5 branches deleted.\n")
        remaining = self.run_git(self.clone, "ls-remote", "--heads", "origin")
        self.assertEqual(re.findall(r"refs/heads/(\S+)", remaining),
                         ["claude/stacked-base", "develop", "pr-assets/1", "sotti/wip"])

    def test_the_summary_names_a_branch_that_could_not_be_deleted(self):
        landed = self.push_branch("claude/landed", "b.txt", "b\n")
        self.land_on_develop("b.txt", "b\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        refused = "!\t(delete):refs/heads/claude/landed\t[remote rejected] (protected branch hook declined)\n"
        with unittest.mock.patch.object(cleanup, "git_push", lambda _arguments: refused):
            code, output = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(output, f"Deleting claude/landed at {landed}: merging it into develop changes nothing.\n"
                                 "Could not delete claude/landed.\n"
                                 "0 of 2 branches deleted; 1 could not be deleted.\n")

    def test_judges_against_the_latest_base_not_the_fetched_one(self):
        # The branch's change was on develop when the clone fetched, and develop has reverted it since.
        self.push_branch("claude/reverted", "r.txt", "r\n")
        self.land_on_develop("r.txt", "r\n")
        self.run_git(self.clone, "fetch", "--quiet", "origin")
        stale_base = self.run_git(self.clone, "rev-parse", "refs/remotes/origin/develop")
        self.run_git(self.clone, "checkout", "--quiet", "--detach", stale_base)
        self.run_git(self.clone, "rm", "--quiet", "r.txt")
        self.run_git(self.clone, "commit", "--quiet", "-m", "Revert r")
        self.run_git(self.clone, "push", "--quiet", "origin", "HEAD:refs/heads/develop")
        self.run_git(self.clone, "update-ref", "refs/remotes/origin/develop", stale_base)
        code, output = self.run_main("--dry-run")
        self.assertEqual(code, 0)
        self.assertNotIn("claude/reverted", output)

    def test_a_missing_base_fails_before_judging_anything(self):
        with unittest.mock.patch.dict(os.environ, {"BASE": "trunk"}):
            code, _ = self.run_main("--dry-run")
        self.assertEqual(code, 1)


class PorcelainTest(unittest.TestCase):
    def test_reads_deleted_and_lease_held_refs_and_ignores_the_rest(self):
        output = ("To example\n"
                  "-\t:refs/heads/claude/a\t[deleted]\n"
                  "-\t:refs/heads/claude/odd\u00a0name\t[deleted]\n"
                  "!\t(delete):refs/heads/claude/moved\t[rejected] (stale info)\n"
                  "!\t(delete):refs/heads/claude/ruled\t[remote rejected] (protected branch hook declined)\n"
                  "Done\n")
        self.assertEqual(cleanup.porcelain(output),
                         ({"claude/a", "claude/odd\u00a0name"}, {"claude/moved"}))


class ApiListTest(unittest.TestCase):
    class Reply(io.BytesIO):
        def __init__(self, body, link=""):
            super().__init__(json.dumps(body).encode())
            self.headers = {"Link": link} if link else {}

    def fetch(self, replies):
        urls = []

        def urlopen(request, timeout):
            urls.append(request.full_url)
            return replies[request.full_url]

        with unittest.mock.patch.object(cleanup.urllib.request, "urlopen", urlopen):
            return list(cleanup.api_list("https://api.github.com/x?per_page=100", "token")), urls

    def test_follows_the_next_links_to_the_last_page(self):
        items, urls = self.fetch({
            "https://api.github.com/x?per_page=100": self.Reply(
                [{"n": 1}], '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=3>; rel="last"'),
            "https://api.github.com/x?page=2": self.Reply([{"n": 2}], '<https://api.github.com/x?page=3>; rel="next"'),
            "https://api.github.com/x?page=3": self.Reply([{"n": 3}], '<https://api.github.com/x?page=1>; rel="first"'),
        })
        self.assertEqual(items, [{"n": 1}, {"n": 2}, {"n": 3}])
        self.assertEqual(len(urls), 3)

    def test_many_candidates_reuse_the_first_page_and_follow_the_remaining_history_once(self):
        url = cleanup.pulls_url("Sottti/Web", "closed")
        urls = [url] + [url + f"&page={i}" for i in range(2, 10)]
        replies = [self.Reply([], f'<{following}>; rel="next", <{urls[-1]}>; rel="last"')
                   for following in urls[1:]]
        replies.append(self.Reply([]))
        with unittest.mock.patch.object(cleanup.urllib.request, "urlopen", side_effect=replies) as fetch:
            self.assertEqual(list(cleanup.candidate_pulls("Sottti/Web", "token", [str(i) for i in range(18)])), [])
        self.assertEqual([call.args[0].full_url for call in fetch.call_args_list], urls)

    def test_a_reply_that_is_not_a_list_stops_the_run(self):
        with self.assertRaises(RuntimeError):
            self.fetch({"https://api.github.com/x?per_page=100": self.Reply({"message": "odd"})})


class PullRequestFactsTest(unittest.TestCase):
    @staticmethod
    def pull(ref, closed_at=None, merged=False, sha="1", repo="Sottti/Example", base="develop"):
        return {"head": {"ref": ref, "sha": sha, "repo": {"full_name": repo} if repo else None},
                "base": {"ref": base},
                "closed_at": closed_at, "merged_at": closed_at if merged else None}

    def test_reads_open_heads_and_bases_and_closed_facts_per_candidate_head(self):
        open_pulls = [
            self.pull("claude/open"),
            self.pull("fork", repo="someone/Example"),
            self.pull("claude/stacked", base="claude/base"),
        ]
        closed_by_head = {
            "claude/abandoned": [self.pull("claude/abandoned", "2026-12-01", sha="a")],
            "claude/reopened-and-merged": [
                self.pull("claude/reopened-and-merged", "2026-11-01", sha="b"),
                self.pull("claude/reopened-and-merged", "2026-12-01", merged=True, sha="c"),
            ],
            "claude/fork-closed": [self.pull("claude/fork-closed", "2026-12-01", repo=None)],
            "claude/fork-merged": [
                self.pull("claude/fork-merged", "2026-12-01", merged=True, sha="f", repo="someone/Example"),
            ],
            "claude/stack-child": [
                self.pull("claude/stack-child", "2026-12-01", merged=True, sha="s", base="claude/stack-parent"),
            ],
        }
        queried_heads = []

        def fake_pull_requests(_repo, _token, state, head=None):
            if state == "open":
                self.assertIsNone(head)
                return open_pulls
            self.assertEqual(state, "closed")
            self.assertIsNotNone(head, "must query closed pull requests per branch head")
            queried_heads.append(head)
            return closed_by_head.get(head, [])

        candidate_heads = list(closed_by_head)
        with unittest.mock.patch.object(cleanup, "api_page", return_value=([], {"next": "p2", "last": "?page=9"})), \
                unittest.mock.patch.object(cleanup, "pull_requests", fake_pull_requests):
            self.assertEqual(cleanup.open_pull_request_branches("Sottti/Example", "token"),
                             {"develop", "claude/open", "claude/stacked", "claude/base"})
            abandoned, merged_heads = cleanup.closed_pull_request_facts(
                "Sottti/Example", "token", "develop", candidate_heads)
        self.assertEqual(queried_heads, candidate_heads)
        self.assertEqual(abandoned, {"claude/abandoned": "a"})
        self.assertEqual(merged_heads, {("claude/reopened-and-merged", "c")})

    def test_reuses_first_page_when_scanning_history_costs_less_than_querying_every_head(self):
        url = cleanup.pulls_url("Sottti/Example", "closed")
        first = [self.pull("a", "2026-12-01", sha="old"), self.pull("other", "2026-12-02")]
        second = [self.pull("b", "2026-12-02", merged=True), self.pull("a", "2026-12-03", sha="new")]
        pages = [(first, {"next": url + "&page=2", "last": url + "&page=2"}), (second, {})]
        with unittest.mock.patch.object(cleanup, "api_page", side_effect=pages) as fetch:
            facts = cleanup.closed_pull_request_facts("Sottti/Example", "token", "develop", ["a", "b", "c"])
        self.assertEqual(fetch.call_args_list, [unittest.mock.call(url, "token"),
                                               unittest.mock.call(url + "&page=2", "token")])
        self.assertEqual(facts, ({"a": "new"}, {("b", "1")}))

    def test_single_candidate_follows_filtered_pages_without_querying_all_history(self):
        url = cleanup.pulls_url("Sottti/Example", "closed", "a")
        pages = [([self.pull("a", "2026-12-01")], {"next": url + "&page=2"}),
                 ([self.pull("a", "2026-12-02", merged=True)], {})]
        with unittest.mock.patch.object(cleanup, "api_page", side_effect=pages) as fetch:
            facts = cleanup.closed_pull_request_facts("Sottti/Example", "token", "develop", ["a", "a"])
        self.assertEqual(fetch.call_args_list, [unittest.mock.call(url, "token"),
                                               unittest.mock.call(url + "&page=2", "token")])
        self.assertEqual(facts, ({}, {("a", "1")}))

    def test_closed_pull_request_facts_skips_api_calls_for_empty_candidates(self):
        with unittest.mock.patch.object(cleanup, "api_page", side_effect=AssertionError("called")):
            self.assertEqual(cleanup.closed_pull_request_facts("Sottti/Example", "token", "develop", []),
                             ({}, set()))

    def test_pull_requests_url_encodes_head_branch_names(self):
        urls = []

        def fake_api_list(url, _token):
            urls.append(url)
            return []

        with unittest.mock.patch.object(cleanup, "api_list", fake_api_list):
            list(cleanup.pull_requests("Sottti/Example", "token", "open"))
            list(cleanup.pull_requests("Sottti/Example", "token", "closed", head="feature/a+b #c?d&e%f"))
            list(cleanup.pull_requests("Sottti/Example", "token", "closed", head="claude/odd\u00a0name"))
        self.assertEqual(urls, [
            "https://api.github.com/repos/Sottti/Example/pulls?state=open&per_page=100",
            "https://api.github.com/repos/Sottti/Example/pulls?state=closed&per_page=100"
            "&head=Sottti%3Afeature%2Fa%2Bb%20%23c%3Fd%26e%25f",
            "https://api.github.com/repos/Sottti/Example/pulls?state=closed&per_page=100"
            "&head=Sottti%3Aclaude%2Fodd%C2%A0name",
        ])
