#!/usr/bin/env python3
"""Deletes the remote branches whose work is done or abandoned, for a scheduled branch cleanup.

Cloud sessions can push branches but not delete them, so their branches pile up. The Branch cleanup action
(action.yml beside this file) runs it in a clone that has fetched every branch:

    GITHUB_TOKEN=… GITHUB_REPOSITORY=owner/repo python3 branch_cleanup.py [--dry-run]

With --precheck it needs no clone: a few API calls say whether any branch could go at all, so a repository whose
branches all stay skips the checkout and every merge check.

BASE, KEEP, SESSION_PREFIXES and STALE_DAYS in the environment configure it; the action sets them from its inputs.

A branch goes when its work is in the base, by history or by content; when its last pull request was closed
without merging at its current head; or when it is a session branch with no commit for STALE_DAYS. The base,
main, Dependabot's branches, the KEEP patterns and every branch an open pull request uses always stay.
"""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import json
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Iterable

BATCH = 50
ALWAYS_KEEP = ("main", "dependabot/*")
# land squashes a session's work into a new commit on the base, so these branches never look merged by history,
# and once the base moves on most no longer merge cleanly enough for the content check either.
DEFAULT_SESSION_PREFIXES = ("claude/", "codex/", "test/")
DEFAULT_STALE_DAYS = 7


@dataclass(frozen=True)
class Settings:
    base: str = "develop"
    # fnmatch patterns over the whole branch name, so "pr-assets/*" keeps every branch under pr-assets/.
    keep: tuple[str, ...] = ()
    session_prefixes: tuple[str, ...] = DEFAULT_SESSION_PREFIXES
    stale_days: int = DEFAULT_STALE_DAYS
    always_keep: tuple[str, ...] = field(default=ALWAYS_KEEP, repr=False)

    def kept(self, name: str) -> bool:
        return name == self.base or any(fnmatch.fnmatchcase(name, pattern)
                                        for pattern in (*self.always_keep, *self.keep))

    def session(self, name: str) -> bool:
        return any(name.startswith(prefix) for prefix in self.session_prefixes)


def settings_from(environment: dict[str, str]) -> Settings:
    """Reads the settings the action passes. Lists are one entry per line or separated by spaces."""
    def entries(key: str) -> tuple[str, ...] | None:
        value = environment.get(key)
        return None if value is None else tuple(value.split())

    base = (environment.get("BASE") or "").strip() or "develop"
    stale = (environment.get("STALE_DAYS") or "").strip() or str(DEFAULT_STALE_DAYS)
    if not re.fullmatch(r"[1-9][0-9]*", stale):
        raise ValueError(f"STALE_DAYS must be a whole number of days above 0, not {stale!r}.")
    prefixes = entries("SESSION_PREFIXES")
    return Settings(base=base, keep=entries("KEEP") or (),
                    session_prefixes=DEFAULT_SESSION_PREFIXES if prefixes is None else prefixes,
                    stale_days=int(stale))


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str
    last_commit: datetime.datetime
    merged: bool = False
    content_merged: bool = False
    open_pull_request: bool = False
    closed_unmerged_at_head: bool = False


def deletion_reason(branch: Branch, now: datetime.datetime, settings: Settings) -> str | None:
    """Why the branch should go, or None to keep it."""
    if settings.kept(branch.name) or branch.open_pull_request:
        return None
    if branch.merged:
        return f"already in {settings.base}"
    if branch.content_merged:
        return f"merging it into {settings.base} changes nothing"
    if branch.closed_unmerged_at_head:
        return "its pull request was closed without merging"
    days = (now - branch.last_commit).total_seconds() / 86_400
    if settings.session(branch.name) and days >= settings.stale_days:
        return f"no commit for {int(days)} days"
    return None


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def remote_branches() -> list[tuple[str, str, datetime.datetime]]:
    lines = git("for-each-ref", "--format=%(refname:lstrip=3)%09%(objectname)%09%(committerdate:iso-strict)",
                "refs/remotes/origin")
    branches = []
    for line in filter(None, lines.splitlines()):
        name, sha, date = line.split("\t")
        if name != "HEAD":
            branches.append((name, sha, datetime.datetime.fromisoformat(date)))
    return branches


def merged_branches(base: str) -> set[str]:
    names = git("for-each-ref", "--format=%(refname:lstrip=3)", f"--merged=refs/remotes/origin/{base}",
                "refs/remotes/origin").splitlines()
    return {name for name in names if name and name != "HEAD"}


def merges_to_nothing(name: str, base: str, base_tree: str) -> bool:
    """Whether merging the branch into the base leaves the base's tree as it is: its work is already there."""
    result = subprocess.run(["git", "merge-tree", "--write-tree", "--no-messages", f"refs/remotes/origin/{base}",
                             f"refs/remotes/origin/{name}"], capture_output=True, text=True)
    # Exit 1 is a conflict, which proves nothing. Anything else, such as unrelated histories or a failed lazy blob
    # fetch, keeps this one branch rather than stopping every later deletion.
    if result.returncode not in (0, 1):
        print(f"Keeping {name}: git merge-tree failed: {result.stderr.strip()}", file=sys.stderr)
        return False
    return result.returncode == 0 and result.stdout.split("\n", 1)[0].strip() == base_tree


def pull_requests(repository: str, token: str, state: str) -> Iterable[dict]:
    page = 1
    while True:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repository}/pulls?state={state}&per_page=100&page={page}",
            headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                     "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(request, timeout=30) as response:
            pulls = json.load(response)
        yield from pulls
        if len(pulls) < 100:
            return
        page += 1


def branch_names(repository: str, token: str) -> Iterable[str]:
    page = 1
    while True:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repository}/branches?per_page=100&page={page}",
            headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                     "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(request, timeout=30) as response:
            branches = json.load(response)
        yield from (branch["name"] for branch in branches)
        if len(branches) < 100:
            return
        page += 1


def open_pull_request_branches(repository: str, token: str) -> set[str]:
    """The heads (this repository's own) and bases of open pull requests, which always stay."""
    names: set[str] = set()
    for pull in pull_requests(repository, token, "open"):
        names.add(pull["base"]["ref"])
        if (pull["head"].get("repo") or {}).get("full_name") == repository:
            names.add(pull["head"]["ref"])
    return names


def candidates(names: Iterable[str], settings: Settings, open_names: set[str]) -> list[str]:
    """The branches the full check has to judge: every one that is not always kept."""
    return [name for name in names if not settings.kept(name) and name not in open_names]


def pull_request_facts(repository: str, token: str) -> tuple[set[str], dict[str, str]]:
    """The branches an open pull request uses, and for each other branch the head of its latest closed, unmerged one.

    Only this repository's own branches count: a fork's branch of the same name is not ours to judge. An open pull
    request's base stays too, because deleting it closes that pull request instead of retargeting it.
    """
    own = lambda pull: (pull["head"].get("repo") or {}).get("full_name") == repository  # noqa: E731
    open_names = open_pull_request_branches(repository, token)
    abandoned: dict[str, tuple[str, str]] = {}
    for pull in pull_requests(repository, token, "closed"):
        if not own(pull):
            continue
        ref, closed_at = pull["head"]["ref"], pull["closed_at"] or ""
        latest = abandoned.get(ref)
        if latest is None or closed_at > latest[0]:
            abandoned[ref] = (closed_at, "" if pull["merged_at"] else pull["head"]["sha"])
    return open_names, {ref: sha for ref, (_, sha) in abandoned.items() if sha}


def delete(names_and_shas: list[tuple[str, str]], push: Callable[[list[str]], str]) -> list[str]:
    """Deletes the branches in batches and returns the ones that could not go.

    Each deletion leases the head it was judged at, so a branch pushed to or deleted since the fetch is left as it
    is, which is not a failure. Without --atomic the remote applies every ref it can, and --porcelain reports each
    ref, so one stale ref holds back only itself.
    """
    failed = []
    for start in range(0, len(names_and_shas), BATCH):
        batch = names_and_shas[start:start + BATCH]
        arguments = [f"--force-with-lease=refs/heads/{name}:{sha}" for name, sha in batch]
        arguments += [f":refs/heads/{name}" for name, _ in batch]
        output = push(arguments)
        deleted = {match.group(1) for match in re.finditer(r"^-\t:refs/heads/(\S+)\t\[deleted\]$", output, re.M)}
        stale = set(re.findall(r"^!\t\(delete\):refs/heads/(\S+)\t\[rejected\] \(stale info\)$", output, re.M))
        for name, _ in batch:
            if name in stale:
                print(f"Kept {name}: it moved or went since the check.")
            elif name not in deleted:
                failed.append(name)
    return failed


def git_push(arguments: list[str]) -> str:
    result = subprocess.run(["git", "push", "--porcelain", "origin", *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr.strip(), file=sys.stderr)
    return result.stdout


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="List the branches it would delete, and keep them.")
    parser.add_argument("--precheck", action="store_true",
                        help="Without a clone, write needed=true or false to GITHUB_OUTPUT and stop.")
    arguments = parser.parse_args(argv)
    dry_run = arguments.dry_run or os.environ.get("DRY_RUN") == "true"
    token, repository = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repository:
        print("Set GITHUB_TOKEN and GITHUB_REPOSITORY.", file=sys.stderr)
        return 1
    try:
        settings = settings_from(dict(os.environ))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if arguments.precheck:
        names = list(branch_names(repository, token))
        found = candidates(names, settings, open_pull_request_branches(repository, token))
        print(f"{len(found)} of {len(names)} branches to check." if found
              else f"Nothing to clean: all {len(names)} branches always stay.")
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as output:
            output.write(f"needed={'true' if found else 'false'}\n")
        return 0
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{settings.base}"],
                      capture_output=True).returncode != 0:
        print(f"No origin/{settings.base}: check out every branch with fetch-depth: 0.", file=sys.stderr)
        return 1

    open_names, abandoned = pull_request_facts(repository, token)
    merged = merged_branches(settings.base)
    base_tree = git("rev-parse", f"refs/remotes/origin/{settings.base}^{{tree}}")
    now = datetime.datetime.now(datetime.timezone.utc)
    doomed: list[tuple[str, str]] = []
    branches = remote_branches()
    for name, sha, last_commit in branches:
        protected = settings.kept(name) or name in open_names
        branch = Branch(
            name=name, sha=sha, last_commit=last_commit, merged=name in merged,
            # The content check is the slow one, so it runs only where its answer could matter.
            content_merged=not protected and name not in merged and merges_to_nothing(name, settings.base,
                                                                                         base_tree),
            open_pull_request=name in open_names, closed_unmerged_at_head=abandoned.get(name) == sha)
        reason = deletion_reason(branch, now, settings)
        if reason:
            print(f"{'Would delete' if dry_run else 'Deleting'} {name}: {reason}.")
            doomed.append((name, sha))

    failed = [] if dry_run else delete(doomed, git_push)
    for name in failed:
        print(f"Could not delete {name}.", file=sys.stderr)
    verb = "to delete" if dry_run else "deleted"
    print(f"{len(doomed) - len(failed)} of {len(branches)} branches {verb}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
