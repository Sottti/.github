# Branch protection and CI execution

The common policy protects the default branch and `develop`, including a
`develop` branch created later. It blocks branch deletion and force pushes,
requires linear history, and has no bypass actors, including administrators.
Preserve unrelated security rules and stricter non-CI protections.

For day-to-day direct landing, pull request exceptions, local verification,
independent review and merging rules, follow
[CONTRIBUTING.md](../CONTRIBUTING.md#protected-branches-and-landing-requirements).
GitHub's conversation rule enforces resolved inline threads only.

## Default weekly-only Actions policy

No Actions or CI starts automatically on PR creation, updates, pushes or merges.
Remove direct and indirect PR/push/tag/release/comment/merge-group/workflow-run
triggers and automatic caller chains, including managed workflows, CodeQL
default setup and legacy publishing paths where applicable. Keep useful
existing checks, thresholds, failure semantics, summaries and reports in the
approved weekly slot or explicit manual execution. Add no meaningless CI.
Talk-To-Google-Health publishes manually only. The owner-approved exceptions
are `Sottti/.github`, `Sottti/Android-App-Template` and `Sottti/RollerCoasters`:
their existing validation runs on every PR and on manual dispatch, cancelling
superseded PR runs, without weekly or post-merge CI. Android App Template
retains advanced CodeQL analysis. `Sottti/Web` has the deploy exception
described below. Dependabot follows the separate
[monthly maintenance policy](#monthly-dependency-updates). Other repositories
do not inherit this execution policy from the shared templates.

`Sottti/Web` has an owner-approved deploy exception (19 November and 10 December
2026): each push to `develop` runs its readiness check (`tools/readiness_check.sh lite`)
and then deploys to Firebase; a failed check stops the deploy. Its weekly run calls
readiness full. It adds no required status check.

Do not require CI status checks on protected branches: weekly results do not
validate each PR. For weekly-only repositories, do not wait for nonexistent PR
checks; for the approved PR-validation exceptions, inspect the actual PR check
results. Remove overlapping CI requirements from every effective
ruleset and classic protection. Preserve all other live rules, conditions,
enforcement and bypass settings using fresh reads and minimal changes, rather
than replacing current settings from this example or a historical snapshot.
No dummy successful PR job, temporary bypass or automatic retry loop is used.

Weekly validation can discover a regression after merge. A weekly or manual
result proves only its recorded source revision, not an individual PR.
Contributors must run applicable local checks and complete independent review
before merging; report the exact tested SHA, any remaining limitations, and
skipped, cancelled, failed or runner/billing admission failures distinctly.

## Monthly dependency updates

See [timetables.md#monthly-dependency-updates](timetables.md#monthly-dependency-updates)
for the nine approved repositories, ecosystems, schedules and maintenance rules.

## Weekly timetable

See [timetables.md#weekly-timetable](timetables.md#weekly-timetable) for the
approved Europe/Madrid validation slots, the `Web` offset and the **No
automation** historical exceptions.

## Branch cleanup timetable

See [timetables.md#branch-cleanup-timetable](timetables.md#branch-cleanup-timetable)
for the shared Sunday 03:30 Europe/Madrid cleanup schedule across active
repositories.

## Rollout and recovery

See [rollout-and-recovery.md](rollout-and-recovery.md) for `Sottti/.github` PR
validation and manual recovery procedures, new-repository ruleset setup using
[ruleset.json](ruleset.json), and existing-repository rollout steps.
