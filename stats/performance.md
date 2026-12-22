# work-status speed: before and after the ticket history cache

Measured 22/12/2026, 20:40–21:10 IST, on the same machine and network, one run after another.
Raw rows: `stats/benchmarks.csv`. Re-print the table: `python3 scripts/benchmark.py summary`.
Timed with `scripts/benchmark.py` (wall-clock time of the whole command). "before" is the code as it
was this morning (no cache, no per-step timing); the "after" runs used `--no-save --no-copy`.

| run | runs | average s | min s | max s | tickets | downloaded | from cache | searches s | histories s | PRs s |
|---|---|---|---|---|---|---|---|---|---|---|
| before: today (no cache) | 4 | 94.5 | 69.8 | 143.7 | 344 | 344 | 0 | - | - | - |
| before: past date 21/12 (no cache) | 2 | 49.8 | 47.4 | 52.3 | 51 | 51 | 0 | - | - | - |
| after: today, --no-cache | 2 | 97.8 | 90.4 | 105.2 | 344 | 344 | 0 | 26.2 | 38.0 | 33.5 |
| after: today, empty cache (1st run) | 1 | 119.7 | 119.7 | 119.7 | 345 | 345 | 0 | 39.4 | 46.5 | 33.6 |
| after: today, cache warm (repeat run) | 3 | 69.7 | 60.4 | 77.3 | 345 | 0 | 345 | 35.7 | 0.0 | 33.9 |
| after: past date 21/12, --no-cache | 1 | 59.8 | 59.8 | 59.8 | 51 | 51 | 0 | 13.9 | 12.2 | 33.5 |
| after: past date 21/12, 1st run | 1 | 41.5 | 41.5 | 41.5 | 51 | 10 | 41 | 6.6 | 1.2 | 33.5 |
| after: past date 21/12, cache warm | 2 | 51.8 | 48.9 | 54.8 | 51 | 0 | 51 | 17.2 | 0.0 | 34.4 |

A normal run afterwards (21:04 IST, 8 tickets changed since the last run):
90.7 s = searches 52.0 s + histories 3.9 s (8 downloaded, 339 from cache) + PRs 34.8 s.

## What it shows

* **The cache removes the history step.** Today: 33–46 s of downloading 344 histories becomes
  0.0 s when nothing changed, about 4 s when a few tickets changed. Past date: 12 s becomes 0 s.
* **Whole runs: about 25–30 % faster for a repeat run** (today: about 94–98 s down to about 70 s),
  not the "3–5 s" estimated before measuring. Two other steps take most of the time now:
  * **Redmine searches**: 14–52 s, and very uneven this evening (the same searches took a few
    seconds this morning, when a whole run took about 30 s). The cache does not touch them; they
    run every time, on purpose, because they decide which tickets are in the report.
  * **GitHub PR lookup**: about 34 s every run, the same with or without the cache.
* Timings swing a lot with Redmine's load (the same "before" command took 70 s and 144 s), so
  compare averages over several runs, measured close together.

## Next steps that would help (not done)

1. Run the GitHub PR lookup at the same time as the Redmine work, not after it: it does not depend
   on Redmine, so the run would take about max(Redmine, 34 s) instead of the sum. Expected: a warm
   repeat run of about 35–45 s this evening.
2. Run the 3–4 Redmine searches at the same time instead of one after another.
3. Find why the PR lookup takes 34 s (number of pages and timeline items fetched).

---

# v2: PRs only with --prs (22/12/2026, about 21:50 IST)

| run | runs | average s | min s | max s | tickets | downloaded | from cache | searches s | histories s | PRs s |
|---|---|---|---|---|---|---|---|---|---|---|
| v2: today, Redmine only (`work-status`) | 3 | 70.9 | 63.6 | 84.2 | 352 | 1 | 351 | 65.3 | 3.1 | - |
| v2: today, `--prs` | 2 | 90.4 | 87.5 | 93.3 | 352 | 0 | 352 | 53.4 | 0.0 | 33.8 |

* Leaving GitHub out saves its ~34 s on every plain run (20 s on average here, because Redmine was
  even slower this hour: the searches alone took 53–65 s).
* The searches are now nearly all of the time. Timed one by one (same hour):

  | search | tickets | seconds |
  |---|---|---|
  | touched by me since 00:00 | 42 | 3.5 |
  | assigned to me, updated since 00:00 | 19 | 2.5 |
  | my open tickets | 69 | 4.4 |
  | full scan: every ticket updated since 00:00 (4 pages of 100) | 352 | 32.0 |

  The full scan (today only; it catches tickets someone else took off me without my touching them)
  costs about 8 s per page of 100.

## Next steps that would help (not done)

1. Fetch the pages of a search at the same time (the first page gives the total), and run the four
   searches at the same time: the searches would take about as long as the slowest single page
   (~8–16 s instead of ~40–65 s). Still GET only.
2. For a quick look, `work-status --no-full-scan` skips the full scan (misses only tickets taken
   off you that you never touched).
