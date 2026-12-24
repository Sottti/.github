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

Follow the landing and peer-review rules in
[CONTRIBUTING.md](CONTRIBUTING.md#protected-branches-and-landing-requirements),
the account-wide CI policy and PR-validation exception in
[docs/ci-execution-policy.md](docs/ci-execution-policy.md), and the
`Sottti/.github` local validation and manual recovery steps in
[docs/repository-validation.md](docs/repository-validation.md).

For this repository:

- Run `python3 -m unittest discover -s tests` and
  `python3 scripts/validate_repository.py` locally before landing.
- Keep `ci.yml` scoped to PRs and manual dispatch on `develop`, and keep
  `branch-cleanup.yml` as the only scheduled workflow.
- Do not add required CI status gates or revive retired restoration
  instructions. Shared templates here do not enable CI in other repositories.

## Second opinions

Second opinions from other models run only on the owner's Mac through the
[`second-opinion` skill](https://github.com/Sottti/Agent-Workflows/blob/develop/skills/second-opinion/SKILL.md).
If a session runs away from the Mac (such as a cloud session), follow the
handoff protocol in that skill and identify `Sottti/.github` as the repository.
