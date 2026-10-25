# Back-updating published studies

Status: in use from 2026-10-25.

When Mechanist's `main` changes, every published study is brought up to date. Changes that leave the circuits alone
are applied and published automatically; changes that make or change the circuits produce a candidate that waits for
review. Every update is a new version of the study, so it can be rolled back.

## How a change says what it affects

`src/mechanist/stage_versions.py` holds a number per stage (`STAGE_VERSIONS`, default 1) and one for the page builder
(`SITE_VERSION`). **Bump the number in the same commit that changes what a stage produces** (its prompt, its checks, or
tools in a way that changes its answers), or what a page shows. Each stage output records the number it was made with
(`state.json` → `stage_version`); the page records `site/build.json`. Outputs made before this existed count as 1; a
stage a run never had counts as 0. A run from before an early stage existed (up to the circuits) is not behind on it.

A refactor, a fix that does not change outputs, or a new test needs no bump, and nothing is rerun.

## Lanes

`scripts/backupdate.py plan` shows, per study, what its published run is behind on:

| Lane | When | What happens |
|---|---|---|
| site | only `SITE_VERSION` is newer | the page is rebuilt and republished |
| auto | only stages after the circuits that do not change them (cards, experiment, therapy, novelty) | those stages, from the first one behind, are rerun in a new version (`<run>.vN`, labelled "Mechanist update <commit>: <stages>"), built and published |
| review | a stage in `CIRCUIT_STAGES` (everything up to the circuits, `refine`, `drylab`) | the same, but the version is a candidate (`version.json` `"pending": true`), hidden from the page's version list and not published |

A study can be in both: the automatic update is published first and the candidate is built on top of it. A candidate
already waiting is not made twice.

## The trigger

`githooks/post-commit` and `githooks/post-merge` (enabled with `git config core.hooksPath githooks`) run
`backupdate.py queue` in the background whenever `main` changes, including a fast-forward. `queue` submits one Slurm
job (`mechanist-backupdate`, singleton) only if some study is behind and no update job is already queued. The job
copies the code once (`runs/slurm/code_backupdate_<commit>`), runs every study's plan, and writes the log. A study that
fails (often an account usage limit) leaves the others alone; the job queues itself again in 30 minutes, up to 24
times, and resumes from the stage cache. Set `MECHANIST_NO_BACKUPDATE=1` to commit to `main` without triggering it.
Hook output goes to `runs/updates/hook.log`; job logs to `runs/updates/jobs/`.

## Review and rollback

```
uv run python scripts/backupdate.py status              # every study: lane, its page, waiting candidates, recent updates
uv run python scripts/backupdate.py approve p033        # publish the waiting candidate
uv run python scripts/backupdate.py reject p033         # set it aside (runs/_rolled_back/)
uv run python scripts/backupdate.py rollback p033       # undo the newest published update
```

A candidate's page is at `runs/<candidate>/site/index.html` (the log's `preview`). Rollback of a version moves it to
`runs/_rolled_back/` and republishes the version before it (portal and Box); rollback of a site rebuild restores the
publish backup taken just before it (`publish_site.restore`). Every action is appended to `runs/updates/<study>.jsonl`.
