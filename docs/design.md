# work-status: design

How the tool is built and why. For usage, see the README.

## What it does

Builds my daily status for my manager from Redmine (and, with `--prs`, GitHub), in the fixed
format of my diary: date, greeting, numbered tickets per section, then the PRs checked.
Redmine and GitHub are only read.

## Layout

```
bin/work-status            launcher: runs the package from this folder, no install needed
config/sections.toml       team settings (in git): statuses, headings, window, output
config/personal.example.toml   template for ~/.config/work-status/config.toml (personal overrides)
scripts/install.sh         one-time setup per developer
scripts/package.sh         zip for a colleague, without .env / reports / stats data
scripts/benchmark.py       time runs, compare in stats/
stats/                     benchmarks.csv (every --time run), performance.md (findings)
reports/                   saved reports (git-ignored)
docs/design.md             this file
flowCode.md                code flow (file by file) and installing on a colleague's laptop
tests/                     pytest, fake Redmine/GitHub only (fakes.py); one file per module

work_status/
  cli.py                   arguments -> which command; errors -> exit codes (the only place)
  errors.py                exceptions and exit codes
  paths.py                 where files live
  settings.py              shared + personal settings, validated
  credentials.py           Redmine URL and key: environment, else .env
  window.py                the report window (which moments count as "the day")
  console.py               stdout (report) vs stderr (everything else)
  files.py                 atomic_write
  timing.py                --time: step timer and the stats file

  commands/                one module per command; each is the readable "story" of that command
    report.py              the report: login, search, histories, sections, PRs, output
    explain_ticket.py      TICKET --explain
    explain_pr.py          PR --prs --explain
    check.py               --check
    common.py              Redmine login, full-scan default, timeline lines

  redmine/
    client.py              GET-only HTTP client (retries, errors, key in a header, parallel pages)
    search.py              which tickets might be in the report (candidates; searches run in parallel)
    histories.py           load each candidate's history: cache or download
    cache.py               saved histories, reused while updated_on is unchanged

  rules/
    timeline.py            rebuild a ticket's past states from its journals
    sections.py            the section rules (one function per rule) and their reasons
    comments.py            --with-comments: my last public comment of the day

  github/
    gh.py                  running the gh CLI
    prs.py                 PRs checked: search + the rule
    pr_history.py          one PR and its history

  output/
    render.py              the report text
    deliver.py             print, save, copy
    clipboard.py           clip.exe (WSL -> Windows clipboard)
```

Dependencies point one way: `cli -> commands -> (redmine, github, rules, output) -> (errors, window,
settings, files, console)`. The rules know nothing about HTTP; the clients know nothing about sections.

## The report, step by step (`commands/report.py`)

```
 window = today 00:00 -> now   |  past date 00:00 -> 24:00 (IST)
   │
   ├─ 1 Redmine login ........ who am I, status names
   ├─ 2 searches ............. candidates: touched by me / assigned to me since the window
   │                           started, my open tickets, and (today) everything updated since
   ├─ 3 histories ............ issue + journals per candidate; cache when updated_on is unchanged
   ├─ 4 sections ............. rules/sections.classify() per ticket, state at the window end
   ├─ 5 PRs (only --prs) ..... github/prs.checked_prs()
   └─ 6 output ............... print; save with --save; copy unless --no-copy
```

* **Never drop a ticket silently.** A ticket whose history failed to load makes the report
  INCOMPLETE (exit 4): nothing is printed, saved or copied unless `--allow-partial`, and then it is
  marked. A ticket in a status the settings do not know is named in a warning.
* **GitHub is optional.** It runs only with `--prs`; if it fails, the Redmine report still goes out
  with a warning.

## Section rules (`rules/sections.py`)

First match wins, judged at the end of the window from the rebuilt timeline:

1. **Resolved / Rejected**: moved to it in the window, by me or while assigned to me, and still in
   it (or closed from it) at the end.
2. **Reassigned**: taken off me in the window, not back by the end. Shows who it went to from me,
   not who they passed it on to (me -> A -> B: "to A"). Not assigned to me and not
   taken off me: not my ticket, not reported.
3. **In Progress / Started Work**: heading = crawling status. Other open statuses: their name.
4. **Pending**: New.

Each rule is a small function that records why it matched or not; `--explain` prints those
reasons, so the explanation and the report cannot disagree.

**Timeline**: Redmine gives the current values, and per journal the old and new value of each
changed field. Walking the journals backwards from the current values gives the state before and
after every journal, hence the state at any moment.

## History cache (`redmine/cache.py`)

`~/.cache/work-status/journals/<id>.json` holds the issue, its `updated_on`, and when it was
downloaded. The searches (which always run) give each ticket's current `updated_on`; equal ->
the copy is used, different -> downloaded again. Redmine changes `updated_on` on every save.
A copy downloaded within 60 s of its `updated_on` is not trusted (whole-second timestamps), an
unreadable copy is downloaded again, a failed download is never covered by an old copy, and copies
unused for 14 days are deleted. The cache only skips downloads; it never decides what is reported.

## Errors and exit codes (`errors.py`, `cli.py`)

Code raises `ConfigError`, `AuthError`, `RedmineError`, `NetworkError` or `GitHubError`;
`cli.main()` prints `error: ...` and exits with the error's code. Nothing else picks exit codes.

| code | meaning |
|---|---|
| 0 | ok |
| 1 | settings, credentials or arguments wrong; `--check` found a problem |
| 2 | Redmine refused the API key |
| 3 | Redmine unreachable or erroring |
| 4 | report incomplete |
| 5 | GitHub needed (`--prs --explain`) but not available |

## Decisions

* **GET only, key never shown**: the key is in a header, read from the environment or `.env`
  (chmod 600, git-ignored), never printed or logged.
* **Today ends now, past dates end at 24:00**: a report run at 18:30 includes an 18:15 change.
* **PRs only with `--prs`**: GitHub takes about 35 s, so a Redmine-only report skips it.
* **Save only with `--save`**: otherwise a quick plain run would replace a saved `--prs` report.
* **Personal settings**: a second file with only the keys to change, so the shared file stays
  shared; unknown keys are errors, so typos are caught.
