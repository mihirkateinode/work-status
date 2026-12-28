# work-status: code flow, diagrams and installation

* **Part 1**: where a run starts, and which files and functions run, in order.
* **Part 2**: diagrams: which function calls which (Mermaid, open with `Ctrl+Shift+V` in VS Code).
* **Part 3**: how to install it on a colleague's laptop.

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
parse_args()                     argparse: --prs, --save, --date, --explain, --with-comments, numbers, ...
--check?                         → commands/check.py           test the setup, stop
explain_numbers()                the numbers of "1161968 --explain" / "--explain 1161968"
load_settings()                  settings.py: config/sections.toml + ~/.config/work-status/config.toml
numbers + --prs                  → commands/explain_pr.py      a PR's history
numbers                          → commands/explain_ticket.py  a ticket's history
otherwise                        → commands/report.py          the daily report
```

### 3. The report: `commands/report.py` `run()`

Each slow step runs inside a loader (`progress.step(...)`, spinner + bar on stderr).

```
build_window()                window.py           today: 00:00 -> now IST; --date: 00:00 -> 24:00; kept in UTC
connect_redmine()             commands/common.py  loader "Connecting to Redmine"
  load_credentials()          credentials.py      environment, else .env
  Redmine(url, key)           redmine/client.py   GET only; key in a header; retries
  current_user(), statuses()                      me = my user id; status names
                                                  bad key -> exit 2, Redmine unreachable -> exit 3
find_candidates()             redmine/search.py   loader "Searching your tickets"; 4 searches AT THE SAME TIME:
                                                  touched by me, assigned to me, my open tickets,
                                                  (today) everything updated; pages `workers` at a time
load_histories()              redmine/histories.py  loader "Reading ticket histories"
  cache.get()                 redmine/cache.py    same updated_on as the saved copy -> reuse it
  issue_with_journals()                           otherwise download (`workers` at a time), cache.put()
classify_all()                commands/report.py
  classify()                  rules/sections.py
    build_changes()           rules/timeline.py   journals -> before/after of every change
    state_at(end)             rules/timeline.py   status, assignee, crawling status at the end
    resolved_rule -> rejected_rule -> reassigned_rule -> open_status_rule -> pending_rule
                                                  first match = the ticket's section
_add_comments()  (--with-comments only)  rules/comments.py  my_last_comment(): my last public comment that day
_checked_prs()  (--prs only)  github/prs.py       loader "Checking your PRs on GitHub"; gh searches ->
                                                  select_prs(): review asked of me, merged/closed by me
render()                      output/render.py    date, greeting, numbered sections, comments, PRs
_deliver()                    output/deliver.py   print; --save -> reports/; copy -> clip.exe
                                                  a ticket failed to load -> nothing shown, exit 4
_show_timing()  (--time only) timing.py           step table + a row in stats/benchmarks.csv (local only)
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
                -> settings credentials window errors paths files console progress timing   shared basics
```

Each layer only calls the ones below it.

## Part 2: Diagrams

### 2.1 From the terminal to a command

```mermaid
flowchart TD
    U["⌨️ work-status ...<br/>(~/.bashrc function)"] --> B["🚀 bin/work-status<br/>adds project to sys.path"]
    B --> M["🎛️ cli.main()"]
    M --> R["🧭 cli.run()"]
    R --> PA["📝 parse_args()"]
    PA --> C{"--check?"}
    C -- yes --> CK["🩺 check.run()"]
    C -- no --> EN["🔢 explain_numbers()"]
    EN --> LS["⚙️ load_settings()<br/>sections.toml + personal config"]
    LS --> D{"numbers?<br/>--prs?"}
    D -- "numbers + --prs" --> EP["🔍 explain_pr.run()"]
    D -- "numbers" --> ET["🔍 explain_ticket.run()"]
    D -- "none" --> RP["📋 report.run()"]
    CK --> X["🏁 sys.exit(code)"]
    EP --> X
    ET --> X
    RP --> X
    M -. "WorkStatusError → error: ... + its exit code<br/>Ctrl-C → 130" .-> X
```

### 2.2 The daily report: `report.run()` and what it calls

```mermaid
flowchart LR
    RUN["📋 report.run()"] --> W["🕒 build_window()<br/>window.py"]
    RUN --> CR["🔑 connect_redmine()<br/>commands/common.py"]
    CR --> LC["🔐 load_credentials()<br/>credentials.py: env, else .env"]
    CR --> RC["🌐 Redmine(url, key)<br/>redmine/client.py"]
    RC --> CU["👤 current_user()"]
    RC --> ST["🏷️ statuses()"]

    RUN --> FC["🔎 find_candidates()<br/>redmine/search.py"]
    FC -- "4 searches in parallel" --> IS["📄 client.issues() → get_all()<br/>first page, then other pages in parallel"]

    RUN --> LH["📚 load_histories()<br/>redmine/histories.py"]
    LH --> CG["💾 JournalCache.get()<br/>same updated_on → reuse"]
    LH -- "changed / not cached<br/>(workers at a time)" --> IJ["⬇️ client.issue_with_journals()"]
    IJ --> CP["💾 JournalCache.put()"]

    RUN --> CA["🗂️ classify_all()<br/>commands/report.py"]
    CA --> CL["⚖️ sections.classify()<br/>rules/sections.py"]
    CL --> BC["🧾 build_changes()<br/>rules/timeline.py"]
    CL --> SA["📍 state_at(end)<br/>rules/timeline.py"]
    CA --> UM["⚠️ unmapped_status()<br/>unknown status → warning"]

    RUN -. "--with-comments" .-> AC["💬 _add_comments()"]
    AC --> MLC["💬 my_last_comment()<br/>rules/comments.py"]

    RUN -. "--prs" .-> PR["🐙 _checked_prs()"]
    PR --> CPR["🐙 checked_prs()<br/>github/prs.py"]
    CPR --> CL2["👤 current_login()<br/>github/gh.py"]
    CPR --> SR["🔎 _search() → graphql()<br/>gh api graphql"]
    CPR --> SP["✅ select_prs()<br/>review asked of me,<br/>merged/closed by me"]

    RUN --> RD["🖨️ render()<br/>output/render.py"]
    RUN --> DL["📤 _deliver()"]
    DL --> CD["choose_delivery()"]
    DL --> DV["deliver()<br/>output/deliver.py"]
    DV --> CON["🖥️ console.report() → stdout"]
    DV -. "--save" .-> AW["💾 atomic_write()<br/>reports/DD-Month-YYYY.txt"]
    DV -. "copy on" .-> CB["📋 clipboard.copy()<br/>clip.exe"]

    RUN -. "--time" .-> TM["⏱️ _show_timing()<br/>Timer.table(), record()"]
```

### 2.3 The same report run, step by step in time

```mermaid
sequenceDiagram
    autonumber
    actor You as 🧑‍💻 You
    participant CLI as 🎛️ cli.py
    participant REP as 📋 report.py
    participant RM as 🌐 Redmine API
    participant CACHE as 💾 cache (~/.cache)
    participant RULES as ⚖️ rules/
    participant GH as 🐙 GitHub (gh)
    participant OUT as 📤 output/

    You->>CLI: work-status --prs --save
    CLI->>REP: run(args, settings)
    REP->>RM: current_user(), statuses()
    Note over REP,RM: ⠹ Connecting to Redmine
    par 4 searches at the same time
        REP->>RM: touched by me
    and
        REP->>RM: assigned to me
    and
        REP->>RM: my open tickets
    and
        REP->>RM: everything updated (full scan)
    end
    RM-->>REP: candidate tickets (with updated_on)
    loop every candidate
        REP->>CACHE: get(id, updated_on)
        alt unchanged
            CACHE-->>REP: saved history
        else changed or missing
            REP->>RM: issue_with_journals(id)
            REP->>CACHE: put(issue)
        end
    end
    REP->>RULES: classify() each ticket
    RULES-->>REP: entries (sections)
    opt --prs
        REP->>GH: checked_prs() via gh api graphql
        GH-->>REP: PRs checked
    end
    REP->>OUT: render() then deliver()
    OUT-->>You: report on screen, reports/ file, clipboard
    REP-->>CLI: exit code (0, or 4 if incomplete)
```

### 2.4 Which section a ticket goes in: `classify()`

```mermaid
flowchart TD
    I["🎫 ticket + journals"] --> BC["🧾 build_changes()"]
    BC --> SA["📍 state_at(end of window)"]
    SA --> R1{"✅ resolved_rule<br/>moved to Resolved in window<br/>and still there?"}
    R1 -- yes --> S1["Resolved"]
    R1 -- no --> R2{"❌ rejected_rule<br/>moved to Rejected and stayed?"}
    R2 -- yes --> S2["Response issue and escalated"]
    R2 -- no --> R3{"↪️ reassigned_rule<br/>taken off me in window,<br/>not back by the end?"}
    R3 -- yes --> S3["Reassigned (to ...)"]
    R3 -- no --> R4{"🛠️ open_status_rule<br/>In Progress / Started Work /<br/>other open status, mine?"}
    R4 -- yes --> S4["heading = crawling status<br/>(or the status name)"]
    R4 -- no --> R5{"🕓 pending_rule<br/>New, assigned to me?"}
    R5 -- yes --> S5["Pending"]
    R5 -- no --> N["🚫 not in the report"]
```

### 2.5 Explaining a ticket or a PR

```mermaid
flowchart LR
    subgraph T["🔍 work-status 1161968 --explain"]
        ET["explain_ticket.run()"] --> W1["build_window()"]
        ET --> CR1["connect_redmine()"]
        ET --> FC1["find_candidates(only_ids)"]
        ET --> IJ1["issue_with_journals()<br/>always fresh"]
        ET --> EX1["explain()"]
        EX1 --> BC1["build_changes()"]
        EX1 --> TL["_timeline()"]
        EX1 --> SA1["state_at()"]
        EX1 --> CL1["classify(trace=Trace())<br/>each rule's reason"]
        EX1 --> RS["_result()"]
    end
    subgraph P["🔍 work-status 84622 --prs --explain"]
        EP["explain_pr.run()"] --> W2["build_window()"]
        EP --> FG["find_gh()"]
        EP --> LG["current_login()"]
        EP --> FP["fetch_pr()<br/>github/pr_history.py"]
        EP --> EX2["explain()"]
        EX2 --> HI["history()"]
        EX2 --> RL["_rule_lines()<br/>authored_by, review_requested_from,<br/>my_action_in_window"]
        EX2 --> SP2["select_prs() → verdict"]
    end
```

### 2.6 `work-status --check`

```mermaid
flowchart LR
    CR["🩺 check.run()"] --> RC["run_checks()"]
    RC --> A["🐍 check_python"] --> B["⚙️ check_settings"] --> C["🔐 check_credentials"]
    C --> D["🌐 check_redmine"] --> E["🏷️ check_statuses"] --> F["🕷️ check_crawling_field"]
    F --> G["🐙 check_github"] --> H["📁 check_folders"] --> I["📋 check_clipboard"] --> J["🐚 check_shell"]
    J --> O["✔ / ✘ / ! per line<br/>exit 1 if any ✘"]
```

### 2.7 Layers: who may call whom

```mermaid
flowchart TD
    E["🚀 bin/work-status, cli.py"] --> CMD["🧭 commands/<br/>report · explain_ticket · explain_pr · check · common"]
    CMD --> RM["🌐 redmine/<br/>client · search · histories · cache"]
    CMD --> GH["🐙 github/<br/>gh · prs · pr_history"]
    CMD --> RU["⚖️ rules/<br/>timeline · sections · comments"]
    CMD --> OU["📤 output/<br/>render · deliver · clipboard"]
    RM --> BASE["🧱 shared basics<br/>settings · credentials · window · errors · paths<br/>files · console · progress · timing"]
    GH --> BASE
    RU --> BASE
    OU --> BASE
    CMD --> BASE
```

## Part 3: Installing on a colleague's laptop (Windows + WSL Ubuntu)

You need their own Redmine API key (Redmine > My account > API access key > Show) and access to
the private GitHub repository. No VPN is needed.

1. **Install WSL Ubuntu** (skip if they have it): in PowerShell as administrator, then restart.
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
2. **In the Ubuntu terminal** (not cmd or PowerShell):
   ```bash
   sudo apt update && sudo apt install -y git python3 python3-requests gh
   gh auth login
   cd ~ && gh repo clone mihirkateinode/work-status && cd ~/work-status
   bash scripts/install.sh       # asks for the API key (hidden), creates .env, adds the work-status command
   ```
   `install.sh` can be run again safely. It checks Python and `requests`, creates `.env`
   (`chmod 600`, git-ignored), checks `gh`, adds the `work-status` command to `~/.bashrc` (backup
   first, never twice) and ends with `work-status --check`.
3. **In a new terminal:**
   ```bash
   work-status --check        # every line ✔ ("!" lines are only notes)
   work-status                # their first report
   ```
4. Optional, **personal settings** without touching the shared file:
   `~/.config/work-status/config.toml` with only the keys to change (see
   `config/personal.example.toml`), e.g. `greeting = "Hello Ma'am,"`.

Without GitHub access: `scripts/package.sh` makes `~/work-status.zip` (no `.env`, no `reports/`,
no `stats/`); they unzip it in their WSL home and continue at `bash scripts/install.sh`.

The report is built for the Redmine user that owns the key, so each person gets their own.

| `--check` says | fix |
|---|---|
| ✘ key ... credentials missing | run `bash scripts/install.sh` again, or put `REDMINE_API_KEY=...` in `.env` |
| ✘ key ... is wrong: it has N characters | the key is not exactly 40 hex characters: copy it again from Redmine into `.env` (or fix the `REDMINE_API_KEY` environment variable) |
| ✘ redmine ... HTTP 401 | wrong key in `.env`: copy it again from Redmine > My account |
| ✘ redmine ... check your internet connection | check the internet; open Redmine in the browser |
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
