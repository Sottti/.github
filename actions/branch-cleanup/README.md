# Branch cleanup action

Every active repository runs the shared [branch cleanup action](action.yml)
weekly. A fix to the rules is made once, here.

## Deletion rules

The action deletes a branch when:

1. its head is already in the base branch;
2. merging it into the base changes nothing, which is how a branch that `land`
   squashed looks;
3. a pull request merged it into the base at its current head, which is how a
   squash- or rebase-merged branch looks once the base has moved on (owner,
   10 December 2026);
4. its latest pull request was closed without merging, at its current head;
5. it is a `dependabot/` branch with no open pull request, whatever its age
   beyond the hour Dependabot may take to open one (owner, 10 December 2026); or
6. it has had no commit for 30 days, merged or not, whatever its name (owner,
   10 December 2026).

The base, the repository's extra keep patterns, if any, and every branch an open
pull request uses, as head or as base, always stay. The run judges against the
latest base, fetched just before the check. A branch whose content check fails,
such as one with unrelated history, can then go only for its age or a pull
request merged at its head. Each deletion leases the head it was judged at, so a
branch that moved since the check stays, and the open pull requests are read
again just before each batch of deletions, so a branch one started using since
the check stays too. The log names each deleted branch's SHA:
`git push origin <sha>:refs/heads/<name>` restores it, as does the Restore
branch button on its pull request. A restored branch has the same head and age,
so the next run deletes it again unless it gets a new commit, an open pull
request or a `keep` pattern.

The action first lists the branches and open pull requests through the API. When
every branch always stays, it ends there, without a checkout. Otherwise it
checks out every branch without blobs, which needs the default credentials
because the deletions push.

## Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| `base` | `develop` | The branch that work lands on |
| `keep` | none | Extra patterns that always stay, one per line, such as `release/*` |
| `stale-days` | `30` | Days without a commit before any branch that does not always stay goes |
| `dry-run` | `false` | `true` lists what would go and deletes nothing |
| `token` | `github.token` | Reads pull requests and pushes the deletions |

## Caller workflow

Each repository keeps a short caller workflow with what cannot be shared: its
shared `schedule` slot from the
[branch cleanup timetable](../../docs/ci-execution-policy.md#branch-cleanup-timetable),
a `workflow_dispatch` whose `dry_run` defaults to `true`, its repository guard,
`contents: write` and `pull-requests: read`, `timeout-minutes: 10`, a
`branch-cleanup` concurrency group that does not cancel a running cleanup, and
its own inputs, if any, such as a `keep` pattern. No repository keeps one now.
Pin the action by full commit SHA with a `# develop` comment. Dependabot's
`github-actions` updates should propose a newer SHA; after a change to the
action, check that they do, and otherwise bump each caller's pin by hand. The
caller has no checkout step of its own.

```yaml
      - uses: Sottti/.github/actions/branch-cleanup@<full SHA> # develop
        with:
          dry-run: ${{ inputs.dry_run || false }}
```

## Dry run before enabling

Before the first scheduled run in a new repository, run the script locally as a
dry run in a fresh clone, with the same inputs as environment variables (`BASE`,
`KEEP`, `STALE_DAYS`), and check its list:

```sh
git clone --filter=blob:none https://github.com/Sottti/<repository> && cd <repository>
GITHUB_TOKEN=$(gh auth token) GITHUB_REPOSITORY=Sottti/<repository> KEEP='<keep patterns>' \
  python3 <.github checkout>/actions/branch-cleanup/branch_cleanup.py --dry-run
```
