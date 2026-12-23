# work-status

Prints your daily work status from Redmine, ready to send to your manager.

## Installation (Windows + WSL Ubuntu)

You need your Redmine API key (Redmine > My account > API access key > Show) and access to this
private GitHub repository. No VPN is needed.

**1. Install WSL Ubuntu** (skip if you have it): in PowerShell as administrator, then restart.
```powershell
wsl --install -d Ubuntu-24.04
```

**2. In the Ubuntu terminal** (not cmd or PowerShell):
```bash
# packages
sudo apt update && sudo apt install -y git python3 python3-requests gh

# GitHub login and clone
gh auth login
cd ~ && gh repo clone mihirkateinode/work-status && cd ~/work-status

# find your Redmine key, if you already have it in ~/.bashrc (this shows it on your screen)
grep -i "redmine" ~/.bashrc

# installer: uses the key from ~/.bashrc, or asks for it (hidden), adds the work-status command
bash scripts/install.sh

# load the work-status command into this terminal (new terminals have it already)
source ~/.bashrc

# check and run
work-status --check
work-status
```

Update later with `cd ~/work-status && git pull`. More: `flowCode.md` and `work-status --help`.

### USAGE 

"""work-status: my daily work status from Redmine (and, with --prs, GitHub).

    work-status                         today's report: Redmine tickets only
    work-status --prs                   ... plus the PRs checked section
    work-status --prs --save            ... and save it to reports/
    work-status --with-comments         ... with your last comment of the day under each ticket
    work-status --date 2026-12-21       a past day
    work-status 1161968 --explain       why a ticket is (or is not) in the report
    work-status 84622 --prs --explain   a PR's history, and whether it is in PRs checked
    work-status --check                 test the setup
    work-status --time                  how long each step took (kept in stats/)

The report goes to stdout; warnings and progress to stderr.
"""
