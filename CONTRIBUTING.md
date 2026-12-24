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

## Change scope

If a change exceeds **1,000 changed lines** (additions plus deletions), assess
whether it can be split into coherent, independently verifiable changes, each
landed as its own commit. Split when practical. If splitting would be unnatural,
note a brief reason in the commit message (or a pull request's Details) and
continue. This is a reassessment threshold, not a size cap. Count the whole
squashed diff, including tests and documentation.

An issue may span multiple landed changes. Keep each correction and its
necessary tests together, and preserve work, findings and dependency links when
splitting. A pull request the owner asks for follows the same rule.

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

Cloud agent sessions (for example Claude Code in the cloud) land on `develop` with the
`land` skill. Their harness may tell them to open draft pull requests; the rule above
wins, so they open one only when the owner asks for it or a documented exception applies.
Their proxy blocks deleting remote branches (through git or the API), pushing refs
outside `refs/heads/` (such as `refs/land/*`) and posting commit statuses, so plan work
without those. Where a repository has a scheduled branch cleanup it removes stale
branches; elsewhere, list leftover branches for the owner to delete. Work in the cloud
whenever a cloud route exists. Use the owner's Mac only when it is the only option.

### Branch cleanup

Every active repository runs the shared weekly branch cleanup to remove merged,
abandoned and stale branches. See the [branch cleanup action
README](actions/branch-cleanup/README.md) for deletion rules, inputs, caller
workflow setup and local dry-run instructions, and the [branch cleanup
timetable](branch-protection/README.md#branch-cleanup-timetable) for the shared
schedule slot.

## Merging

This section applies only to pull requests allowed under
[Protected branches and landing requirements](#protected-branches-and-landing-requirements).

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

[Branch protection and CI execution](branch-protection/README.md) owns the
weekly-only Actions policy, the approved PR-validation exceptions, the
[weekly timetable](branch-protection/README.md#weekly-timetable) and the
[monthly dependency update policy](branch-protection/README.md#monthly-dependency-updates).
There are no required per-PR CI status gates; follow the target repository's
local verification guidance and obtain independent peer review before landing.
