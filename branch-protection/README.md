# Branch protection

The common policy protects the default branch and `develop`, including a
`develop` branch created later. It blocks branch deletion and force pushes,
requires linear history, and has no bypass actors, including administrators.
Pull requests are optional rather than required by the ruleset; see
[CONTRIBUTING.md](../CONTRIBUTING.md#protected-branches-and-landing-requirements)
for the landing, peer-review, and pull-request rules, and
[CONTRIBUTING.md#merging](../CONTRIBUTING.md#merging) for merge authority.
Preserve unrelated security rules and stricter non-CI protections. GitHub's
conversation rule enforces resolved inline threads only.

Related policies live in their own documents:

- [CI execution policy](../docs/ci-execution-policy.md) — zero-PR-CI policy,
  PR-validation and deploy exceptions, monthly Dependabot schedule, weekly
  validation timetable, and branch cleanup timetable.
- [Repository validation](../docs/repository-validation.md) — `Sottti/.github`
  local and hosted PR validation, manual recovery, and notification routing.

## New repositories and existing rollouts

GitHub does not inherit rulesets or workflows from this personal `.github`
repository. Repository templates copy files and branch contents; default
branch naming does not install protection or validation.

1. Keep the default branch named `develop`. Follow the
   [CI execution policy](../docs/ci-execution-policy.md) when deciding whether
   the repository has weekly/manual checks or no CI, and never add a required
   status gate.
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
   security rules; the ruleset requires no pull requests (see
   [CONTRIBUTING.md](../CONTRIBUTING.md#protected-branches-and-landing-requirements)).
   Read back source settings and effective rules on every protected branch.
   Never recreate deleted `main` refs for old scopes.
5. Validate syntax, schedule/manual eligibility and rejection of automatic
   direct/indirect events. Exercise a normal reviewed landing on `develop` with
   the `land` skill and inspect actual Actions runs. Do not bypass unrelated
   merge gates.
6. Run retained checks locally or manually, recording exact source/outcomes.
   Link the first genuine `schedule` run when available; keep scheduled proof
   explicitly pending until then. Manual verification is not scheduler proof.

These setup defaults do not enable PR validation in other repositories; see
[docs/ci-execution-policy.md](../docs/ci-execution-policy.md) for the approved
exceptions and per-repository schedules.

For a later `develop` branch, verify its intended tip locally and through review,
then read back protection after creation. There is no required-check creation
gate to satisfy or bypass. This explicit setup does not automatically roll out
to any other repository.

GitHub reference:
[rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets).
