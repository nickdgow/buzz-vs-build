# Data notes

Known issues in the source data and the decisions made because of them.
The About panel should summarize these for users.

## GitHub (GH Archive), checked Oct 6, 2026

**Decisions**

- The GitHub signal is **pushes only**. Pull requests are not used in charts
  or metrics.
- The GitHub data window ends **May 2026**. Months after that are in
  `data/gh_repo_month.parquet` but `search()` must exclude them.

**Why**

A daily count of all GH Archive events from April 2025 through August 2026
(about $0.22) found no missing days, but three problems:

1. **June 2025 step down (upstream).** Total events fell about 28% in one
   step (median 5.05M per day in May 2025 to 3.65M in June), across all event
   types, and stayed there. Most likely a change in what GitHub reports. Since
   every repo drops together, share-of-activity metrics should mostly cancel
   it out. Verify on the five taxonomies before launch.
2. **Pull request events collapse (upstream).** Median PR events per day:
   345K (May 2025), 211K (Nov 2025), 94K (May 2026), 7K (Jul 2026). The
   missing events cannot be recovered from GH Archive, so PR counts after
   about September 2025 are unusable. Mixing them with pushes would make
   every topic appear to decline.
3. **Index thins out from June 2026 (our pipeline).** The 2+ contributor
   filter counts contributors from pushes and PRs. With PR events gone, repos
   whose collaborators only appear through PRs stop qualifying, and new repos
   have little time to qualify. Repos with 2+ contributors in a month fell from
   about 410K (May 2026) to 90K (Aug 2026), while raw pushes upstream rose.

Through May 2026, new repos (180–250K per month) and repos with 2+
contributors in a month (350–450K) show only normal seasonal variation.

**Possible later fix:** rebuild the index (about $4.50) counting contributors
from pushes only, and extend the window once GH Archive's PR coverage is
understood.
