# Repository validation (`Sottti/.github`)

`Sottti/.github` is one of the owner-approved PR-validation exceptions listed in
[ci-execution-policy.md](ci-execution-policy.md). This document owns its local
and hosted PR validation commands, manual recovery steps, and notification
routing.

## Local and hosted PR validation

`.github/workflows/ci.yml` allows only `pull_request` and `workflow_dispatch`.
Every PR, including draft PRs and updates, runs the `verify` job against the
default checkout of its merge revision. Manual runs execute only from trusted
`refs/heads/develop` in `Sottti/.github`. Run both commands locally before
landing, and hosted validation retains both commands on the PR merge revision or
trusted `develop` for explicit manual dispatch:

```sh
python3 -m unittest discover -s tests
python3 scripts/validate_repository.py
```

Local and manual results apply only to the tested revision; neither substitutes
for the actual PR check result.

The single standard Ubuntu job needs only read access to repository contents. It
uses no secrets or `pull_request_target`, never runs on pushes or after merge,
and has no scheduled trigger. Concurrency groups use the PR number (or manual
ref), cancelling obsolete work for the same PR without cancelling other PRs. The
validator tests enforce these trigger, source, cancellation, permission and
coverage constraints.

## Manual recovery

To recover explicitly, select **Repository validation → Run workflow → develop**
in GitHub, or run:

```sh
gh workflow run ci.yml --repo Sottti/.github --ref develop
```

Record the actual source SHA, event, actor, executed jobs and result from the
run. Non-develop manual dispatch skips the trusted job and is not a pass.
Inspect job logs to distinguish an executed test failure from skipped work,
cancellation, or runner/billing rejection before startup. Keep explicit manual
recovery; do not create an automatic retry loop.

## Notification routing

Use the owner's existing GitHub Actions **Email** and **failed workflows only**
preferences. Verify the actual account's notification routing and workflow
actor: ownership alone does not establish the recipient. Keep mailbox details
private. A controlled manual-failure email proves that path only; a passing run
does not prove failure-email delivery. Do not deliberately fail production
validation to obtain it. No paid notification service is added.

## Historical restoration note

The original restoration in [#9](https://github.com/Sottti/.github/issues/9) is
historical. Its future instructions and existing follow-up must preserve this
policy and timetable; never replay its restoration helper or reinstate retired
PR checks. Preserve completed results and immutable original evidence.

GitHub reference:
[Actions notifications](https://docs.github.com/en/actions/monitoring-and-troubleshooting-workflows/monitoring-workflows/notifications-for-workflow-runs).
