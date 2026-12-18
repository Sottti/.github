#!/usr/bin/env python3
"""Deletes the remote branches whose work is done or abandoned, for a scheduled branch cleanup.

Cloud sessions can push branches but not delete them, so their branches pile up. The Branch cleanup action
(action.yml beside this file) runs it in a clone that has fetched every branch:

    GITHUB_TOKEN=… GITHUB_REPOSITORY=owner/repo python3 branch_cleanup.py [--dry-run]

With --precheck it needs no clone: a few API calls say whether any branch could go at all, so a repository whose
branches all stay skips the checkout and every merge check.

BASE, KEEP and STALE_DAYS in the environment configure it; the action sets them from its inputs.

A branch goes when its work is in the base, by history or by content; when a pull request merged it at its
current head; when its last pull request was closed without merging at its current head; or when it has had no
commit for STALE_DAYS, merged or not. A Dependabot branch goes as soon as no pull request is open for it. The base,
the KEEP patterns and every branch an open pull request uses always stay.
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
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Iterable

BATCH = 50
# Dependabot opens a pull request with each branch it pushes, so one without an open pull request is done with
# (owner, 10 December 2026).
DEPENDABOT_PREFIX = "dependabot/"
# Dependabot pushes a branch moments before it opens the pull request, so a branch this new may just not have one yet.
DEPENDABOT_GRACE = datetime.timedelta(hours=1)
# Any branch that does not always stay goes after this many days without a commit, merged or not (owner, 10 December
# 2026).
DEFAULT_STALE_DAYS = 30


@dataclass(frozen=True)
class Settings:
    base: str = "develop"
    # fnmatch patterns over the whole branch name, so "pr-assets/*" keeps every branch under pr-assets/.
    keep: tuple[str, ...] = ()
    stale_days: int = DEFAULT_STALE_DAYS

    def kept(self, name: str) -> bool:
        return name == self.base or any(fnmatch.fnmatchcase(name, pattern) for pattern in self.keep)


def settings_from(environment: dict[str, str]) -> Settings:
    """Reads the settings the action passes. KEEP is one pattern per line or separated by spaces."""
    base = (environment.get("BASE") or "").strip() or "develop"
    stale = (environment.get("STALE_DAYS") or "").strip() or str(DEFAULT_STALE_DAYS)
    if not re.fullmatch(r"[1-9][0-9]*", stale):
        raise ValueError(f"STALE_DAYS must be a whole number of days above 0, not {stale!r}.")
    return Settings(base=base, keep=tuple((environment.get("KEEP") or "").split()), stale_days=int(stale))


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str
    last_commit: datetime.datetime
    merged: bool = False
    content_merged: bool = False
    pull_request_merged_at_head: bool = False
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
    if branch.pull_request_merged_at_head:
        return "a pull request merged it at this head"
    if branch.closed_unmerged_at_head:
        return "its pull request was closed without merging"
    if branch.name.startswith(DEPENDABOT_PREFIX) and now - branch.last_commit >= DEPENDABOT_GRACE:
        return "Dependabot has no open pull request for it"
    days = (now - branch.last_commit).total_seconds() / 86_400
    if days >= settings.stale_days:
        return f"no commit for {int(days)} days"
    return None


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def remote_branches() -> list[tuple[str, str, datetime.datetime]]:
    lines = git("for-each-ref", "--format=%(refname:lstrip=3)%09%(objectname)%09%(committerdate:iso-strict)",
                "refs/remotes/origin")
    branches = []
    for line in filter(None, lines.split("\n")):
        name, sha, date = line.split("\t")
        if name != "HEAD":
            branches.append((name, sha, datetime.datetime.fromisoformat(date)))
    return branches


def merged_branches(base: str) -> set[str]:
    names = git("for-each-ref", "--format=%(refname:lstrip=3)", f"--merged=refs/remotes/origin/{base}",
                "refs/remotes/origin").split("\n")
    return {name for name in names if name and name != "HEAD"}


def merges_to_nothing(name: str, base: str, base_tree: str) -> bool | None:
    """Whether merging the branch into the base leaves the base's tree as it is: its work is already there.

    None when the check itself failed: the caller then judges that branch by its age alone.
    """
    result = subprocess.run(["git", "merge-tree", "--write-tree", "--no-messages", f"refs/remotes/origin/{base}",
                             f"refs/remotes/origin/{name}"], capture_output=True, text=True)
    # Exit 1 is a conflict, which proves nothing. Anything else, such as unrelated histories or a failed lazy blob
    # fetch, leaves this one branch to the age rule rather than stopping every later deletion.
    if result.returncode not in (0, 1):
        print(f"No content check for {name}: git merge-tree failed: {result.stderr.strip()}", file=sys.stderr)
        return None
    return result.returncode == 0 and result.stdout.split("\n", 1)[0].strip() == base_tree


def api_page(url: str, token: str) -> tuple[list[dict], dict[str, str]]:
    """Do not treat an invalid response as empty: that could remove an open pull request's protection."""
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "Authorization": f"Bearer {token}",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=30) as response:
        items = json.load(response)
        links = response.headers.get("Link") or ""
    if not isinstance(items, list):
        raise RuntimeError(f"Expected a list from {url}, got {type(items).__name__}.")
    return items, {rel: href for href, rel in re.findall(r'<([^>]+)>;\s*rel="(next|last)"', links)}


def api_list(url: str, token: str) -> Iterable[dict]:
    """Every item of a paginated REST list, following GitHub's rel="next" links."""
    while url:
        items, links = api_page(url, token)
        yield from items
        url = links.get("next", "")


def pulls_url(repository: str, state: str, head: str | None = None) -> str:
    params = {"state": state, "per_page": "100"}
    if head is not None:
        owner = repository.split("/", 1)[0]
        params["head"] = f"{owner}:{head}"
    query = urllib.parse.urlencode(params, safe="", quote_via=urllib.parse.quote)
    return f"https://api.github.com/repos/{repository}/pulls?{query}"


def pull_requests(repository: str, token: str, state: str, head: str | None = None) -> Iterable[dict]:
    return api_list(pulls_url(repository, state, head), token)


def candidate_pulls(repository: str, token: str, heads: list[str]) -> Iterable[dict]:
    """Skip closed history for zero candidates and query a single candidate directly.

    For multiple candidates the first page tells us how many pages remain. Reuse it and finish the
    scan when that takes at most one more request per candidate. A reused head may itself have many
    pages, so always follow next links on filtered queries too.
    """
    if len(heads) > 1:
        first, links = api_page(pulls_url(repository, "closed"), token)
        last = urllib.parse.parse_qs(urllib.parse.urlsplit(links.get("last", "")).query).get("page", [""])[0]
        if "next" not in links or (last.isdecimal() and int(last) - 1 <= len(heads)):
            yield from first
            yield from api_list(links.get("next", ""), token)
            return
    for head in heads:
        yield from pull_requests(repository, token, "closed", head=head)


def branch_names(repository: str, token: str) -> Iterable[str]:
    return (branch["name"] for branch in api_list(f"https://api.github.com/repos/{repository}/branches?per_page=100",
                                                  token))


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


def closed_pull_request_facts(repository: str, token: str, base: str,
                              heads: Iterable[str]) -> tuple[dict[str, str], set[tuple[str, str]]]:
    """For each candidate branch, the head of its latest closed, unmerged pull request, and every branch and head
    a pull request merged into the base.

    A squash or rebase merge puts new commits on the base, so the branch never looks merged by history, and once the
    base moves on it rarely merges cleanly enough for the content check either. A merged head is the work that landed.

    Only this repository's own branches count: a fork's branch of the same name is not ours to judge.
    """
    own = lambda pull: (pull["head"].get("repo") or {}).get("full_name") == repository  # noqa: E731
    abandoned: dict[str, tuple[str, str]] = {}
    merged_heads: set[tuple[str, str]] = set()
    candidates_by_name = dict.fromkeys(heads)
    for pull in candidate_pulls(repository, token, list(candidates_by_name)):
        if not own(pull) or pull["head"]["ref"] not in candidates_by_name:
            continue
        ref, closed_at = pull["head"]["ref"], pull["closed_at"] or ""
        if pull["merged_at"] and pull["base"]["ref"] == base:
            merged_heads.add((ref, pull["head"]["sha"]))
        latest = abandoned.get(ref)
        if latest is None or closed_at > latest[0]:
            abandoned[ref] = (closed_at, "" if pull["merged_at"] else pull["head"]["sha"])
    return {ref: sha for ref, (_, sha) in abandoned.items() if sha}, merged_heads


def delete(names_and_shas: list[tuple[str, str]], push: Callable[[list[str]], str],
           in_use: Callable[[], set[str]] = set) -> tuple[list[str], list[str]]:
    """Deletes the branches in batches and returns the ones it deleted and the ones that could not go.

    Each deletion leases the head it was judged at, so a branch pushed to or deleted since the fetch is left as it
    is, which is not a failure. Without --atomic the remote applies every ref it can, and --porcelain reports each
    ref, so one stale ref holds back only itself. A lease cannot see pull requests, so in_use re-reads the branches
    open pull requests use just before each batch, and a branch one started using since the check stays.
    """
    gone, failed = [], []
    for start in range(0, len(names_and_shas), BATCH):
        protected = in_use()
        batch = []
        for name, sha in names_and_shas[start:start + BATCH]:
            if name in protected:
                print(f"Kept {name}: an open pull request uses it now.")
            else:
                batch.append((name, sha))
        if not batch:
            continue
        arguments = [f"--force-with-lease=refs/heads/{name}:{sha}" for name, sha in batch]
        arguments += [f":refs/heads/{name}" for name, _ in batch]
        deleted, stale = porcelain(push(arguments))
        for name, _ in batch:
            if name in deleted:
                gone.append(name)
            elif name in stale:
                print(f"Kept {name}: it moved or went since the check.")
            else:
                failed.append(name)
    return gone, failed


def porcelain(output: str) -> tuple[set[str], set[str]]:
    """The branches git push --porcelain reports deleted, and those its lease held back.

    Each ref line is flag, tab, from:to, tab, summary; splitting on the tabs keeps any character Git allows in a name.
    """
    deleted, stale = set(), set()
    for line in output.split("\n"):
        fields = line.split("\t")
        if len(fields) < 3 or ":refs/heads/" not in fields[1]:
            continue
        name = fields[1].split(":refs/heads/", 1)[1]
        if fields[0] == "-" and fields[2] == "[deleted]":
            deleted.add(name)
        elif fields[0] == "!" and fields[2] == "[rejected] (stale info)":
            stale.add(name)
    return deleted, stale


def git_push(arguments: list[str]) -> str:
    # porcelain() reads git's English status words, so a run on a machine set to another language must not translate them.
    result = subprocess.run(["git", "push", "--porcelain", "origin", *arguments], capture_output=True, text=True,
                            env={**os.environ, "LC_ALL": "C"})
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

    # Checkout resets the base's remote ref to the commit that started the run, which a re-run of an old run would
    # compare against. Judge every branch against the base as it is now.
    refresh = subprocess.run(["git", "fetch", "--quiet", "--no-tags", "origin",
                              f"+refs/heads/{settings.base}:refs/remotes/origin/{settings.base}"],
                             capture_output=True, text=True)
    if refresh.returncode != 0:
        print(f"Could not fetch the latest {settings.base}: {refresh.stderr.strip()}", file=sys.stderr)
        return 1
    branches = remote_branches()
    merged = merged_branches(settings.base)
    open_names = open_pull_request_branches(repository, token)
    unmerged_candidates = [
        name for name in candidates((name for name, _, _ in branches), settings, open_names)
        if name not in merged
    ]
    abandoned, merged_heads = closed_pull_request_facts(repository, token, settings.base, unmerged_candidates)
    base_tree = git("rev-parse", f"refs/remotes/origin/{settings.base}^{{tree}}")
    now = datetime.datetime.now(datetime.timezone.utc)
    doomed: list[tuple[str, str]] = []
    for name, sha, last_commit in branches:
        protected = settings.kept(name) or name in open_names
        # The content check is the slow one, so it runs only where its answer could matter.
        content_merged = (not protected and name not in merged and (name, sha) not in merged_heads
                          and merges_to_nothing(name, settings.base, base_tree))
        # A failed check proves nothing about the branch's content, so only its age can still judge it.
        checked = content_merged is not None
        branch = Branch(
            name=name, sha=sha, last_commit=last_commit, merged=name in merged, content_merged=bool(content_merged),
            pull_request_merged_at_head=(name, sha) in merged_heads,
            open_pull_request=name in open_names, closed_unmerged_at_head=checked and abandoned.get(name) == sha)
        reason = deletion_reason(branch, now, settings)
        if reason:
            # The SHA restores the branch if it should not have gone: git push origin <sha>:refs/heads/<name>.
            print(f"{'Would delete' if dry_run else 'Deleting'} {name} at {sha}: {reason}.")
            doomed.append((name, sha))

    if dry_run:
        print(f"{len(doomed)} of {len(branches)} branches to delete.")
        return 0
    gone, failed = delete(doomed, git_push, lambda: open_pull_request_branches(repository, token))
    for name in failed:
        # Standard output goes to the run's step summary, so the failures are named where the run is read first.
        print(f"Could not delete {name}.")
    kept = len(doomed) - len(gone) - len(failed)
    print(f"{len(gone)} of {len(branches)} branches deleted" + (f"; {kept} kept since the check" if kept else "")
          + (f"; {len(failed)} could not be deleted" if failed else "") + ".")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
