# Contribution guidance

These shared rules apply to issues and pull requests across Sottti-owned
repositories. Follow the target repository's contribution and verification
guidance as well.

## Issue and pull request titles

An issue title concisely summarizes what that individual issue is about.
A standalone issue has no stack or theme prefix.

When issues form a stack or a coordinated multi-issue goal or implementation,
all issues in that group share the same prefix summarizing the overall theme.
The prefix may contain one or multiple words and is uppercase. Use a colon
followed by a space between the prefix and the individual issue summary:

```text
THEME PREFIX: Individual issue summary
```

For example:

```text
TEST RULES REVIEW: Align local and instrumentation test conventions
```

The uppercase rule applies to the theme prefix, not the individual summary.

An umbrella issue coordinates a group of related issues. Its title must begin
with the literal marker `[U]` followed by one space, before any theme prefix.
Keep the group's existing uppercase theme prefix and colon after the marker:

```text
[U] THEME PREFIX: Umbrella issue summary
```

For example:

```text
[U] TEST RULES REVIEW: Align test conventions across repositories
```

An umbrella whose children split into distinct concerns may group them under
sub-umbrella issues, one per concern. A sub-umbrella is a sub-issue of its
umbrella and coordinates part of the umbrella's group. Its title must begin
with the literal marker `[SU]` followed by one space, before the same theme
prefix:

```text
[SU] THEME PREFIX: Sub-umbrella issue summary
```

For example:

```text
[SU] TEST RULES REVIEW: Align instrumented test conventions
```

Sub-umbrellas are optional. Keep children directly under the umbrella when the
group is small or has a single concern. GitHub allows one parent per issue, so
a sub-umbrella lists any child that already has another parent instead of
holding it as a sub-issue.

Only umbrella issues use `[U]` and only sub-umbrella issues use `[SU]`; other
issues keep the normal title format.

A PR title matches its associated issue title as closely as its scope permits,
preserving the shared uppercase theme prefix when present and omitting the
issue-only `[U]` or `[SU]` marker. Otherwise, use the same title when the issue
and PR scopes match. For a partial or narrower implementation, keep the relevant
group prefix and adjust the descriptive portion to state what the PR delivers.

Without an associated issue, use a concise title summarizing the PR's change.
There is no need to create an issue solely for naming.

## Shared templates and discovery

Use the shared [Bug Report](.github/ISSUE_TEMPLATE/bug_report.md),
[Task](.github/ISSUE_TEMPLATE/task.md) and
[pull request template](.github/pull_request_template.md).
The [README](README.md) explains inheritance and how agents read the current
shared sources through GitHub. Local contribution guidance should link to
these title rules while retaining repository-specific policies.

Templates and this guide provide creation guidance; they do not automatically
enforce title wording or install agent instructions or workflows in other
repositories.

## PR scope and review rounds

If a PR exceeds **1,000 changed lines** (additions plus deletions), or proceeding
requires **more than five completed peer-review rounds**, assess whether it can
be split into coherent, independently testable PRs. Split when practical. If
splitting would be unnatural or inconvenient, record a brief reason in existing
PR Details or a comment and continue. Routine assessments are autonomous.
These are reassessment thresholds, not size or review-round caps.

An issue may span multiple PRs. Keep each correction and its necessary tests
together; preserve work, findings and dependency links when splitting. Count the
current PR diff, including tests and documentation. Failed/interrupted attempts,
cached responses and individual comments are not additional completed rounds.
Preserve history across restarts, rebases and reviewer changes; unavailable
history is not a fictional zero. Normal review acceptance, verification and
merge requirements still apply.

Agent-Workflows owns the [full procedure and shared tooling](https://github.com/Sottti/Agent-Workflows/blob/develop/docs/pr-scope.md).
Templates supply author guidance; the shared agent workflow performs the check.
No new reporting section, CI workflow or schedule is required.

## Protected branches and landing requirements

Follow the [common branch protection policy](branch-protection/README.md).
Day-to-day changes integrate directly onto `develop` (the default branch) as a single linear commit using the shared `land` skill (`skills/land/scripts/land.py` in `Sottti/Agent-Workflows`) and each active repository's `.land.json`. Before landing, run the repository's verification checks on the exact candidate rebased onto `origin/develop` and obtain one local fresh-agent peer review. Never open a pull request (owner, 10 December 2026): if work is blocked or incomplete, stop and tell the owner instead. The only exceptions are pull requests that Dependabot opens itself, which may still be reviewed and merged, one the owner explicitly asks for, and a route a repository's own `AGENTS.md` documents, such as Morylia-Dashboard-Data's readiness pull request.

Hosted Codex review is disabled, so the independent review is one local peer
review: before landing (or merging a Dependabot PR), a fresh agent that did not write the change reviews the
diff and commit message, and its findings are addressed. One review is enough. When the
fixes change logic, one fresh agent checks only the changes since the review;
fixes to docs or tests, and a clean rebase onto the base, need no check. Self-review
does not count.

Apply the policy when setting up a new repository: GitHub does not inherit
branch rules from this defaults repository or from an app template.

### Cloud sessions

Cloud agent sessions (for example Claude Code in the cloud) can push branches and land
on `develop` with the `land` skill. They can also open, update and close pull requests,
but must not open one unless the owner asks for it or a documented exception applies.
Their proxy blocks deleting remote branches (through git or the API), pushing refs
outside `refs/heads/` (such as `refs/land/*`) and posting commit statuses, so plan work
without those. Where a repository has a scheduled branch cleanup it removes stale
branches; elsewhere, list leftover branches for the owner to delete. Work in the cloud
whenever a cloud route exists. Use the owner's Mac only when it is the only option.

### Branch cleanup

Every active repository runs the shared
[Branch cleanup action](actions/branch-cleanup/action.yml) weekly. A fix to the
rules is made once, there. It deletes a branch when:

1. its head is already in the base branch;
2. merging it into the base changes nothing, which is how a branch that `land`
   squashed looks;
3. a pull request merged it into the base at its current head, which is how a squash- or
   rebase-merged branch looks once the base has moved on (owner, 10 December 2026);
4. its latest pull request was closed without merging, at its current head;
5. it is a `dependabot/` branch with no open pull request, whatever its age
   beyond the hour Dependabot may take to open one (owner, 10 December 2026); or
6. it has had no commit for 30 days, merged or not, whatever its name (owner,
   10 December 2026).

The base, the repository's extra keep patterns, if any, and every
branch an open pull request uses, as head or as base, always stay. The run judges
against the latest base, fetched just before the check. A branch whose content
check fails, such as one with unrelated history, can then go only for its age or a
pull request merged at its head. Each deletion leases the head it was judged at, so
a branch that moved since the check stays, and the open pull requests are read again
just before each batch of deletions, so a branch one started using since the check
stays too. The log names each deleted branch's SHA: `git push origin
<sha>:refs/heads/<name>` restores it, as does the Restore branch button on its pull
request. A restored branch has the same head and age, so the next run deletes it
again unless it gets a new commit, an open pull request or a `keep` pattern.

The action first lists the branches and open pull requests through the API.
When every branch always stays, it ends there, without a checkout. Otherwise it checks out every branch
without blobs, which needs the default credentials because the deletions push.

| Input | Default | Meaning |
| --- | --- | --- |
| `base` | `develop` | The branch that work lands on |
| `keep` | none | Extra patterns that always stay, one per line, such as `release/*` |
| `stale-days` | `30` | Days without a commit before any branch that does not always stay goes |
| `dry-run` | `false` | `true` lists what would go and deletes nothing |
| `token` | `github.token` | Reads pull requests and pushes the deletions |

Each repository keeps a short caller workflow with what cannot be shared: its
shared `schedule` slot from the [branch cleanup timetable](branch-protection/README.md#branch-cleanup-timetable),
a `workflow_dispatch` whose `dry_run` defaults to `true`, its repository guard,
`contents: write` and `pull-requests: read`, `timeout-minutes: 10`, a
`branch-cleanup` concurrency group that does not cancel a running cleanup, and
its own inputs, if any, such as a `keep` pattern. No repository keeps one now. Pin the action
by full commit SHA with a `# develop` comment. Dependabot's `github-actions`
updates should propose a newer SHA; after a change to the action, check that
they do, and otherwise bump each caller's pin by hand. The caller has no
checkout step of its own.

```yaml
      - uses: Sottti/.github/actions/branch-cleanup@<full SHA> # develop
        with:
          dry-run: ${{ inputs.dry_run || false }}
```

Before the first scheduled run in a new repository, run the script locally as a
dry run in a fresh clone, with the same inputs as environment variables (`BASE`,
`KEEP`, `STALE_DAYS`), and check its list:

```sh
git clone --filter=blob:none https://github.com/Sottti/<repository> && cd <repository>
GITHUB_TOKEN=$(gh auth token) GITHUB_REPOSITORY=Sottti/<repository> KEEP='<keep patterns>' \
  python3 <.github checkout>/actions/branch-cleanup/branch_cleanup.py --dry-run
```

## Merging

Pull requests are not the default (owner, 10 December 2026): day-to-day changes land
straight on `develop` with the `land` skill, as
[Protected branches and landing requirements](#protected-branches-and-landing-requirements)
says. This section covers the pull requests that still exist: Dependabot's, a
documented repository exception such as Morylia-Dashboard-Data's readiness
pull request, and any the owner explicitly asks for.

When a pull request you opened meets every merge requirement in this guide,
merge it yourself without asking. That means applicable local verification
passed on the current head and base; in a PR-validation exception repository,
the actual PR check passed on the current head; the fresh-agent peer review is
done, its findings are addressed and any required follow-up check is done; all
review threads and top-level comments are handled; and the branch is up to date
with no conflicts. Any deploy that the merge triggers automatically in that
repository is approved.

Ask the owner first only when something is genuinely open: a failing, pending,
cancelled, skipped or unrun check; an unresolved finding; a design, copy or
artwork choice the owner has not made; scope that drifted from the request; or
a change to CI workflows, hosting or deploy configuration, live branch
protection or repository settings. This permission covers only pull requests
you opened, not Dependabot or other contributors' pull requests.

## CI execution

The owner-approved policy is zero automatic Actions or CI on PR creation,
updates, pushes or merges, including comment, merge-group, workflow-run and
automatic reusable-workflow caller chains. Retain useful coverage weekly in
the [approved timetable](branch-protection/README.md#weekly-timetable), or on
explicit manual dispatch. Do not add CI where no meaningful check exists.

**PR-validation exceptions: `Sottti/.github`, `Sottti/Android-App-Template`
and `Sottti/RollerCoasters`.** These public repositories run their existing
validation on every PR and allow manual dispatch from `develop`. They cancel
superseded PR runs and have no weekly or post-merge CI. Android App Template
also runs its existing advanced CodeQL analysis on PRs. Dependabot version
updates use the separate [monthly maintenance policy](branch-protection/README.md#monthly-dependency-updates). These exceptions do not enable
PR CI in other repositories that use the shared templates.

There are no required per-PR CI status gates. For weekly-only repositories,
do not wait for nonexistent PR checks. For the approved PR-validation exceptions, inspect the actual PR
check results. Do not create dummy successful jobs or restore retired CI
requirements.
Local verification and independent review remain required; weekly failures
can first reveal regressions after merge. A weekly or manual result proves
only its recorded source revision, not an individual PR. Report skipped,
cancelled, failed and runner/billing admission failures distinctly.

For this repository, run `python3 -m unittest discover -s tests` and
`python3 scripts/validate_repository.py` locally. Hosted validation retains
both commands on the PR merge revision, or trusted `develop` for explicit
manual dispatch. Local and manual results apply only to the tested revision;
neither substitutes for the actual PR check result.
