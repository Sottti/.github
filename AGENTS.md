# Agent guidance

## Creating GitHub issues

Before composing an issue title or body, read the current
[shared contribution guide](https://github.com/Sottti/.github/blob/develop/CONTRIBUTING.md)
and the appropriate template from `Sottti/.github` on `develop`:

```sh
gh api 'repos/Sottti/.github/contents/CONTRIBUTING.md?ref=develop' -H 'Accept: application/vnd.github.raw+json'
# For a bug report:
gh api 'repos/Sottti/.github/contents/.github/ISSUE_TEMPLATE/bug_report.md?ref=develop' -H 'Accept: application/vnd.github.raw+json'
# For other issues:
gh api 'repos/Sottti/.github/contents/.github/ISSUE_TEMPLATE/task.md?ref=develop' -H 'Accept: application/vnd.github.raw+json'
```

Apply the shared title rules and fill the selected template before submitting.
Raw API creation does not populate templates automatically. Preserve applicable
repository-specific metadata, contribution and verification policies, and read
back the stored title and body after creation. If a shared source cannot be
read, report that limitation instead of silently assuming a local copy is current.

## Validation and delivery

Read the shared CI policy in `CONTRIBUTING.md` and
`branch-protection/README.md`. This repository is an owner-approved exception:
run its existing validation on every PR and on explicit manual dispatch from
`develop`, cancel superseded PR runs, and use no weekly or post-merge run.
The weekly branch cleanup is not validation and is the one scheduled workflow.

Run both local verification commands before landing changes:

```sh
python3 -m unittest discover -s tests
python3 scripts/validate_repository.py
```

Hosted validation retains both commands on the PR merge revision, or trusted
`develop` for explicit manual dispatch; local and manual results apply only to
the tested revision and neither substitutes for the actual PR check result.

Follow the direct-landing, independent-review and pull-request-exception rules in
[CONTRIBUTING.md](CONTRIBUTING.md#protected-branches-and-landing-requirements).
Do not add required CI status gates or revive retired restoration instructions.
Other repositories retain their own approved PR, weekly, manual-only or
no-automation policy; shared templates do not enable their CI.

## Second opinions

Follow the [`second-opinion` skill](https://github.com/Sottti/Agent-Workflows/blob/develop/skills/second-opinion/SKILL.md)
(including its Away from the Mac handoff when running outside the owner's Mac),
naming `Sottti/.github` in the brief.
