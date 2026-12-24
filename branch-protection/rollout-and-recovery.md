# Rollout and manual recovery

Operational runbooks for `Sottti/.github` PR validation and manual recovery, and
for setting up new repositories or updating existing rollouts. See [Branch
protection and CI execution](README.md) for the policy and [Operational
timetables](timetables.md) for approved schedules.

## This repository: PR validation and manual recovery

`.github/workflows/ci.yml` allows only `pull_request` and `workflow_dispatch`.
Every PR, including draft PRs and updates, runs the `verify` job against the
default checkout of its merge revision. Manual runs execute only from trusted
`refs/heads/develop` in `Sottti/.github`. Both paths retain:

```sh
python3 -m unittest discover -s tests
python3 scripts/validate_repository.py
```

The single standard Ubuntu job needs only read access to repository contents.
It uses no secrets or `pull_request_target`, never runs on pushes or after
merge, and has no scheduled trigger. Concurrency groups use the PR number
(or manual ref), cancelling obsolete work for the same PR without cancelling
other PRs. The validator tests enforce these trigger, source, cancellation,
permission and coverage constraints.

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

Use the owner's existing GitHub Actions **Email** and **failed workflows only**
preferences. Verify the actual account's notification routing and workflow
actor: ownership alone does not establish the recipient. Keep mailbox details
private. A controlled manual-failure email proves that path only; a passing
run does not prove failure-email delivery. Do not deliberately fail production
validation to obtain it. No paid notification service is added.

The original restoration in [#9](https://github.com/Sottti/.github/issues/9)
is historical. Its future instructions and existing follow-up must preserve
this policy and timetable; never replay its restoration helper or reinstate
retired PR checks. Preserve completed results and immutable original evidence.

## New repositories and existing rollouts

GitHub does not inherit rulesets or workflows from this personal `.github`
repository. Repository templates copy files and branch contents; default
branch naming does not install protection or validation.

1. Keep the default branch named `develop`. If meaningful checks exist, retain
   them weekly in an owner-approved weekly slot and allow explicit manual
   execution on trusted `develop`. Never add automatic PR/push execution or a
   required status gate; a repository without meaningful checks needs no CI.
2. Import [ruleset.json](ruleset.json) for a new repository, preserving any
   stricter existing non-CI settings:

   ```sh
   gh api --method POST repos/OWNER/REPOSITORY/rulesets \
     --input branch-protection/ruleset.json
   ```

3. Inventory workflow files on the default branch, open PRs and other live
   branches; registered/retired workflows; managed/default-setup integrations;
   effective rulesets; and classic protection. Coordinate stopped writers before
   updating another active branch. Reconcile stale PR definitions and retired
   registrations so a default-branch-only edit cannot leave old CI running.
4. Remove only required CI gates from fresh live settings everywhere enforced.
   Preserve force-push/deletion protection, linear history and unrelated
   security rules; the ruleset requires no pull requests, because changes land
   straight onto `develop` (owner, 10 December 2026). Read back source settings and effective rules on
   every protected branch. Never recreate deleted `main` refs for old scopes.
5. Validate syntax, schedule/manual eligibility and rejection of automatic
   direct/indirect events. Exercise a normal reviewed landing on `develop` with
   the `land` skill and inspect actual Actions runs. Do not bypass unrelated merge gates.
6. Run retained checks locally or manually, recording exact source/outcomes.
   Link the first genuine `schedule` run when available; keep scheduled proof
   explicitly pending until then. Manual verification is not scheduler proof.

These setup defaults do not enable PR validation in other repositories.
The three named repositories use their explicit PR/manual exceptions; all
other repositories retain their approved weekly, manual-only or no-automation policy.

For a later `develop` branch, verify its intended tip locally and through review,
then read back protection after creation. There is no required-check creation
gate to satisfy or bypass. This explicit setup does not automatically roll out
to any other repository.

GitHub references: [workflow schedule syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule),
[rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets),
and [Actions notifications](https://docs.github.com/en/actions/monitoring-and-troubleshooting-workflows/monitoring-workflows/notifications-for-workflow-runs).
