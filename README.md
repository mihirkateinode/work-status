# work-status

Prints my daily work status from Redmine, ready to send to my manager, with the PRs I checked
on GitHub when asked. Redmine and GitHub are only read.
Code flow and installation: `flowCode.md`. Design: `docs/design.md`. Conventions: `AGENTS.md`.

## Setup on a new laptop (for a colleague)

### What they need
| | how to check | if missing |
|---|---|---|
| Windows with WSL + Ubuntu 24.04 | `wsl -l -v` in PowerShell | `wsl --install -d Ubuntu-24.04` (PowerShell as admin), restart |
| Python 3.11+ (24.04 has 3.12) | `python3 --version` | Ubuntu 22.04 has 3.10, which is too old: use 24.04 |
| `requests` | `python3 -c "import requests"` | `sudo apt install python3-requests` |
| Office VPN connected | Redmine opens in the browser | |
| Their own Redmine API key | Redmine > My account > API access key > Show | |
| GitHub CLI, only for `--prs` | `gh auth status` | `sudo apt install gh` (or `sudo snap install gh`), then `gh auth login` |

### Steps
1. **You** make a zip without your secrets or data (no `.env`, no reports, no stats data):
   ```bash
   ~/work-status/scripts/package.sh            # -> ~/work-status.zip
   ```
   Send `work-status.zip` (Teams, mail). Never send your `.env`: it holds your API key.
   (Once the project is in a git repo, `git clone <repo> ~/work-status` replaces steps 1–2.)
2. **They** copy it into their WSL home and unzip it, in the Ubuntu terminal:
   ```bash
   cp /mnt/c/Users/<windows-user>/Downloads/work-status.zip ~/
   cd ~ && python3 -m zipfile -e work-status.zip . && cd ~/work-status
   ```
3. **They** run the installer and paste their own API key when asked (the typing is hidden):
   ```bash
   bash scripts/install.sh
   ```
   It can be run again safely. It:
   - checks Python and `requests`;
   - creates `.env` with their key, `chmod 600`, git-ignored;
   - checks `gh`;
   - adds the `work-status` command to `~/.bashrc`, with a backup first and never twice;
   - ends with `work-status --check`.
4. **They** open a new terminal (or `source ~/.bashrc`) and check:
   ```bash
   work-status --check        # every line ✔ ("!" lines are only notes)
   work-status --no-copy      # their first report
   ```
5. Optional, **personal settings** without touching the shared file: create
   `~/.config/work-status/config.toml` with only the keys to change (see
   `config/personal.example.toml`), e.g. `greeting = "Hello Ma'am,"`. On a machine without WSL
   (no `clip.exe`), set `clipboard = false`.

The report is built for the Redmine user that owns the key, so each person gets their own.

| `--check` says | fix |
|---|---|
| ✘ key ... credentials missing | run `bash scripts/install.sh` again, or put `REDMINE_API_KEY=...` in `.env` |
| ✘ redmine ... HTTP 401 | wrong key in `.env`: copy it again from Redmine > My account |
| ✘ redmine ... is the VPN connected? | connect the VPN |
| ! github ... gh auth login | only needed for `--prs`: run `gh auth login` |
| ✘ statuses ... not in config | a new Redmine status: add its id to `config/sections.toml` |

Code flow, file by file: `flowCode.md`.

## Usage

```
work-status                          today's report, Redmine only (00:00 -> now IST)
work-status --prs                    ... plus the PRs checked section (about 35 s more)
work-status --prs --save             ... and save it to reports/DD-Month-YYYY.txt
work-status --with-comments          ... with your last comment of the day under each ticket
work-status --date 2026-12-21        a past day (00:00 -> 23:59); add --full-scan to be thorough
work-status 1161968 --explain        why a ticket is (or is not) in the report, from its history
work-status 84622 --prs --explain    a PR's history, and whether it is in PRs checked
work-status --check                  test the setup and say what to fix
work-status --time                   after the report: time per step, kept in stats/benchmarks.csv
work-status --help                   all options
```

* The report is copied to the Windows clipboard (`--no-copy` to skip) and saved only with
  `--save` (it replaces that day's file, so a plain run never overwrites a saved `--prs` report).
* `--explain` takes several numbers, and `--date` for another day. `--explain 1161968` works too.
* Titles are printed with tabs and repeated spaces squeezed (Redmine is not changed).
* An incomplete report (a ticket failed to load) is not printed, saved or copied unless
  `--allow-partial`, and then it is marked INCOMPLETE.

Exit codes: 0 ok, 1 settings/arguments (or `--check` failed), 2 bad API key, 3 Redmine
unreachable, 4 incomplete, 5 GitHub not available for `--prs --explain`.
If GitHub or the clipboard fails during a report, it is still printed, with a warning.

## What goes where

Each ticket goes in the first section that matches, judged at the end of the window:

1. **Resolved / Rejected**: moved to that status that day, by me or while assigned to me, and
   still in it at the end, even if reassigned afterwards. Resolved -> Closed the same day still
   counts as Resolved.
2. **Reassigned**: taken off me that day, and not back with me by the end.
3. **In Progress / Started Work** assigned to me: heading = the crawling status (empty or
   "Unknown" -> "In Progress - needs review"). Other open statuses (On Hold, ...): their name.
4. **Pending**: New, assigned to me.

Resolved/Rejected tickets that did not change that day, and closed tickets, are left out.
**PRs checked** (`--prs`): PRs by others where my review was requested and that I merged or
closed that day. Statuses and headings live in `config/sections.toml`.

## Speed

Each ticket's history is cached in `~/.cache/work-status/journals/` and downloaded again only when
the ticket changed (`--no-cache` to skip). `work-status --time` shows where the time goes and
records it; `python3 scripts/benchmark.py summary` compares runs. Findings: `stats/performance.md`.

## Scheduling

Call the script directly; `~/.bashrc` is not needed. Use `--no-copy` so a scheduled run does not
replace your clipboard. The WSL clock is UTC (19:00 IST = 13:30 UTC):

```
30 13 * * 1-5 /usr/bin/python3 /home/mihir/work-status/bin/work-status --prs --save --no-copy >> /home/mihir/work-status/reports/cron.log 2>&1
```

## Tests

```
python3 -m pytest -q
```
