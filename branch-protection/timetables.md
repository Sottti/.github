# Operational timetables

Shared schedules for monthly dependency updates, weekly validation and weekly
branch cleanup across Sottti's repositories. See [Branch protection and CI
execution](README.md) for the underlying execution policy.

## Monthly dependency updates

Dependabot version updates are enabled only for the nine repositories below.
They check on the first day of each month in Europe/Madrid, independently of
weekly CI. New or changed configuration may also trigger an initial check.

| Repository | Ecosystems | Local time |
| --- | --- | --- |
| .github | GitHub Actions | 03:17 |
| Agent-Workflows | pip checker requirements, GitHub Actions | 03:17 |
| Android-Interview-Practice | npm/pnpm, GitHub Actions | 03:17 |
| Android-App-Template | Gradle, GitHub Actions | 03:17 |
| Morylia | Gradle / GitHub Actions | 08:30 / 09:00 |
| Morylia-Dashboard | GitHub Actions | 03:17 |
| Morylia-Dashboard-Data | GitHub Actions | 03:17 |
| RollerCoasters | Gradle, GitHub Actions | 03:17 |
| Web | Root application npm, GitHub Actions | 03:17 |

Standard-runner Dependabot maintenance is an explicit allowed exception to the
Actions restriction. GitHub does not charge these update jobs against included
Actions minutes. Validation triggered by update PRs follows the repository's
existing policy: public PR-validation exceptions keep their checks, while
private repositories start no PR CI. Keep the CI triggers and weekly slots.

Monthly scheduling applies to routine version updates. Security alerts and
existing automatic security-update settings remain unchanged; security fixes,
where enabled, respond to advisories independently of this monthly schedule.
Preserve existing groups, labels, assignees, PR limits and rebase settings when
changing an existing schedule. New configurations group minor/patch updates per
ecosystem, keep major updates separate, disable automatic rebasing and limit
each ecosystem to five open update PRs. Update PRs still require verification
and review; GitHub auto-merge is not configured.

The profile README repository `Sottti` has no Dependabot configuration. Do not
enable dependency updates for historical repositories, including
`Starling-Android-Interview`, or repositories outside the owner-approved list.

## Weekly timetable

All slots use the IANA timezone **Europe/Madrid**, preserving local time across
DST. The schedule runs the latest default-branch `develop` revision. GitHub
may delay or drop a scheduled event; failure email cannot detect a missing run.
At a DST spring-forward gap, GitHub advances a skipped local time to the next
valid time. Preserve owner-approved local slots; do not restore superseded schedules
or replace them with fixed UTC times.

| Repository | Day | Local time |
| --- | --- | --- |
| .github | Every PR and manual only | — |
| Agent-Workflows | Monday | 00:38 |
| Android-Interview-Practice | 1st and 15th of each month (every two weeks) | 00:38 |
| Android-App-Template | Every PR and manual only | — |
| Morylia | Monday | 00:38 |
| Morylia-Dashboard-Data | Monday | 00:38 |
| Morylia-Dashboard | Monday | 00:38 |
| Milliscope | No automation | — |
| RollerCoasters | Every PR and manual only | — |
| Web | Monday | 00:48 |
| Talk-To-Google-Health | Manual only | — |
| Material-Design-Nav-Drawer | No automation | — |
| OkHttp-Retrofit-Moshi-Picasso | No automation | — |
| OkHttp-Volley-Gson | No automation | — |
| My-Lists | No automation | — |
| Watch | No automation | — |
| SpaceX-Rocket-Launches | No automation | — |

Web runs ten minutes after the others. The 00:38 workflows start about 21
jobs together, above GitHub Free's 20-concurrent-job cap, and Web's eight
visual shards share one 25-minute budget that queueing would consume. Keep
Web offset rather than aligning it with the 00:38 slot.

The seven historical repositories marked **No automation** are exceptions
to the weekly/manual policy: disable GitHub Actions and Dependabot entirely.
They run no scheduled, daily, PR, push or manual CI. Do not reintroduce automated
dependency updates or restore the cancelled Milliscope weekly plan. This covers
the four inactive Medium article companions, the historical personal projects
My-Lists and Watch, and the historical interview project SpaceX-Rocket-Launches.
Their source and local verification commands remain available for reference.
The retired Dependabot demonstration repository has no weekly slot; do not
recreate it or restore its cancelled CI plan.

These are approved target slots, not claims that downstream rollouts or
scheduled runs have completed. Each repository has its own implementation issue
linked from [shared policy #13](https://github.com/Sottti/.github/issues/13).

## Branch cleanup timetable

Cloud sessions can push branches but cannot delete them, so every active
repository runs the shared [branch cleanup](../CONTRIBUTING.md#branch-cleanup)
once a week, outside the validation timetable above and in addition to its
validation policy (owner, 10 December 2026). This includes the PR-and-manual
repositories. Each run is one short job, and a repository with nothing to clean
ends after a few API calls, without a checkout. All of them run together, on
**Sunday at 03:30 Europe/Madrid** (owner, 10 December 2026): nine single jobs
stay well under GitHub's concurrent-job limit and clear of the Monday 00:38
validation. Add a new repository's cleanup to the same slot.

| Repository | Day | Local time |
| --- | --- | --- |
| .github | Sunday | 03:30 |
| Agent-Workflows | Sunday | 03:30 |
| Android-App-Template | Sunday | 03:30 |
| Android-Interview-Practice | Sunday | 03:30 |
| Morylia | Sunday | 03:30 |
| Morylia-Dashboard | Sunday | 03:30 |
| Morylia-Dashboard-Data | Sunday | 03:30 |
| RollerCoasters | Sunday | 03:30 |
| Web | Sunday | 03:30 |

Repositories marked **No automation** above, and other historical
repositories, have no cleanup.
