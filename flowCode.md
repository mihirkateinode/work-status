# work-status: code flow and installation

* **Part 1**: where a run starts, and which files and functions run, in order.
* **Part 2**: how to install it on a colleague's laptop.

Design and decisions: `docs/design.md`. Conventions for changing the code: `AGENTS.md`.

## Part 1: Code flow

In short: `bin/work-status` → `cli.py` `main()` → `run()` → one file in `commands/` →
`redmine/`, `rules/`, `github/`, `output/` → back to `main()` → `sys.exit(code)`.
To follow a run in the code, start at `work_status/cli.py` `run()`, then read the one file in
`commands/` it picks.

### 1. Starting point

```
$ work-status --prs --save
      │
      ▼
~/.bashrc:      work-status() { python3 "<project>/bin/work-status" "$@"; }   (added by scripts/install.sh)
      │
      ▼
bin/work-status         adds the project folder to sys.path, then calls main()   ← first line of our code
      │                 (python3 -m work_status does the same via work_status/__main__.py)
      ▼
work_status/cli.py      main()
                          code = run()                          ← all the work
                          WorkStatusError → "error: ..." on stderr, exit with its code
                          Ctrl-C          → exit 130
                          sys.exit(code)                        ← last line: 0 ok, 1 config, 2 key,
                                                                   3 Redmine, 4 incomplete, 5 GitHub
```

### 2. Choosing the command: `cli.py` `run()`

```
parse_args()                     argparse: --prs, --save, --date, --explain, numbers, ...
--check?                         → commands/check.py           test the setup, stop
explain_numbers()                the numbers of "1161968 --explain" / "--explain 1161968"
load_settings()                  settings.py: config/sections.toml + ~/.config/work-status/config.toml
numbers + --prs                  → commands/explain_pr.py      a PR's history
numbers                          → commands/explain_ticket.py  a ticket's history
otherwise                        → commands/report.py          the daily report
```

### 3. The report: `commands/report.py` `run()`

```
build_window()                window.py           today: 00:00 -> now IST; --date: 00:00 -> 24:00; kept in UTC
connect_redmine()             commands/common.py
  load_credentials()          credentials.py      environment, else .env
  Redmine(url, key)           redmine/client.py   GET only; key in a header; retries
  current_user(), statuses()                      me = my user id; status names
                                                  bad key -> exit 2, VPN off -> exit 3
find_candidates()             redmine/search.py   4 searches: touched by me, assigned to me,
                                                  my open tickets, (today) everything updated
load_histories()              redmine/histories.py
  cache.get()                 redmine/cache.py    same updated_on as the saved copy -> reuse it
  issue_with_journals()                           otherwise download (4 at a time), cache.put()
classify_all()                commands/report.py
  classify()                  rules/sections.py
    build_changes()           rules/timeline.py   journals -> before/after of every change
    state_at(end)             rules/timeline.py   status, assignee, crawling status at the end
    resolved_rule -> rejected_rule -> reassigned_rule -> open_status_rule -> pending_rule
                                                  first match = the ticket's section
my_last_comment()  (--with-comments only)  rules/comments.py   my last public comment that day, per ticket
_checked_prs()  (--prs only)  github/prs.py       gh searches -> select_prs(): review asked of me,
                                                  merged/closed by me in the window
render()                      output/render.py    date, greeting, numbered sections, PRs
_deliver()                    output/deliver.py   print; --save -> reports/; copy -> clip.exe
                                                  a ticket failed to load -> nothing shown, exit 4
_show_timing()  (--time only) timing.py           step table + a row in stats/benchmarks.csv
```

### 4. The other commands

* `work-status 1161968 --explain` (`commands/explain_ticket.py`): window, Redmine login, the same
  searches limited to that ticket (fast), a fresh download, then the timeline, the state at the
  end and each rule's reason from the same `classify()`.
* `work-status 84622 --prs --explain` (`commands/explain_pr.py`): `gh` login, `fetch_pr()` and
  `history()` (`github/pr_history.py`), the three rule checks, the verdict from `select_prs()`.
* `work-status --check` (`commands/check.py`): one small check function per line, in order.

### 5. Layers

```
bin/work-status -> cli.py                        entry, command choice, errors -> exit codes
                -> commands/*                    one file per command: the steps in order
                -> redmine/ github/ rules/ output/     fetch · decide · show
                -> settings credentials window errors paths files console timing   shared basics
```

Each layer only calls the ones below it.

## Part 2: Installing on a colleague's laptop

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

### Day-to-day commands after installing
```
work-status                          today's report, Redmine only
work-status --prs --save             with the PRs checked, saved to reports/
work-status --with-comments          with your last comment of the day under each ticket
work-status --date 2026-12-21        a past day
work-status 1161968 --explain        why a ticket is (or is not) in the report
work-status 84622 --prs --explain    a PR's history
work-status --check                  test the setup
work-status --help                   every option
```
