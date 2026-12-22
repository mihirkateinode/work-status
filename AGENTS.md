# Working on work-status

Read `docs/design.md` first: layout, the report steps, the section rules, the cache.

## Hard rules
* Redmine and GitHub are only read: GET requests and read-only `gh` calls. Never add a write.
* Never print, log, hardcode or commit the Redmine API key. It comes from the environment or
  `.env` (git-ignored, chmod 600) and only travels in the `X-Redmine-API-Key` header.
* Never drop a ticket silently, and never show a partial report as complete (exit code 4).
* "Today" is Asia/Kolkata; Redmine and GitHub timestamps are UTC. Compare in UTC.
* Never touch the work diary file.

## Code style
* Python 3.11+, standard library plus `requests`. snake_case functions and variables,
  CAPITAL_STYLE for module constants.
* One job per module, short functions; a module starts with a docstring saying what it is for.
* Raise an error from `errors.py`; only `cli.main()` prints errors and picks exit codes.
* stdout is the report and nothing else; everything else goes to stderr through `console.py`.
* Paths come from `paths.py`, settings from `settings.py`: no hardcoded paths or ids in code.
* Write files with `files.atomic_write`.

## Tests
* `python3 -m pytest -q` must be green before committing. Tests never reach Redmine, GitHub, the
  clipboard or your real folders: use `tests/fakes.py` (`FakeRedmine`, `use_redmine`,
  `freeze_now`); `tests/conftest.py` points folders and the stats file into a temp dir.
* A new rule or option comes with a test, in the test file named after its module.

## Changing behaviour
* New status or heading: `config/sections.toml`, not code.
* New section rule: a function in `rules/sections.py`, added to the list in `classify()`, with
  a reason for `--explain` both when it matches and when it does not.
* Check the result on real data with `work-status --explain <ticket>` and `--time`.

## Commits
* More than one line: what triggered the change, the approach, and the fix.
* Mention any test failure explicitly.
