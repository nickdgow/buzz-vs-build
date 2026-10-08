# Automated repos design

Oct 8, 2026 · Week 3 (new scope, approved Oct 8) · Approved in conversation;
this file is the record.

Some GitHub repos are pushed by scripts, not people: package indexes, status
pages, proxy lists, mirrors, result dumps. They make up 16% of all pushes in
the index and can reverse a result (Rust's GitHub growth, Jan 2020 – May 2026:
+177% with them, −13% without). By default, search leaves them out of both
the topic's pushes and the GitHub totals. The page says what it left out, and
one toggle puts them back.

Why now: the user's first look at the prototype (Oct 8) found one repo
dominating "simulation". The follow-up test found the cause is systematic,
and any verdict (next session) needs clean numbers. This change adds the
test's findings to `docs/DATA_NOTES.md`.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| What counts as automated? | A repo whose median month (months with pushes) has more than 300 pushes per contributor | Humans don't work this way: 20 famous projects have medians of 1–31; the flagged set is status pages, bots, mirrors, feeds |
| Median, not peak | Yes | LLVM had a 9-month machine burst in 2019 (history import) but a median of 6; it stays in |
| Per repo or per repo-month? | Per repo (`repo_id`), so renamed repos share the flag | Simple to explain ("this repo is automated") and avoids gaps in a repo's series |
| Default | Left out, with a toggle to include | The user expects most people to want the cleaned view |
| HN affected? | No | Leaving a repo out is a GitHub-side change only (a minus term would drop HN stories too) |
| Where computed | At build time, in `pipeline/build_gh_names.py` | No search slowdown; one build ID covers the flag and the automated totals |
| Totals | Keep `gh_totals.parquet`; add the automated pushes per month; cleaned total = total − automated | Including them reproduces today's numbers exactly, by construction. `gh_totals` equals the sum of `gh_repo_month` (checked Oct 8: 164 of 164 months) |

## Data files

Built by `python -m pipeline.build_gh_names`, all stamped with one build ID:

- `gh_repo_names.parquet` gains `automated BOOLEAN`, the same for every name
  of a `repo_id`. The index's (NULL, NULL) repo row is `false`.
- New `gh_automated_month.parquet`: `month DATE`, `pushes BIGINT`, the summed
  pushes of automated repos per month (all of them, not only matches). Months
  with none are absent.
- `gh_name_month.parquet` is unchanged.

The threshold is one constant, `AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300`, in
`pipeline/build_gh_names.py`. A repo's ratio is the median, over its months
with `pushes > 0` and `contributors > 0`, of `pushes / contributors`.

Build-ID check: `BUILD_PAIRS` becomes `BUILD_GROUPS`. The GitHub group is
`gh_repo_names`, `gh_name_month`, `gh_automated_month`; the HN group is
unchanged. Every file in a group must carry one shared build ID. Files from
different builds raise `RuntimeError` naming the rebuild command. Data built
before this change (no `gh_automated_month.parquet`) raises a DuckDB error
when opened, which the page already shows as "The data files can't be read
right now. Try again, or rebuild them." The `build_ids` view's group column
is renamed from `pair` to `file_group`.

## Search

`search(terms, start, end, con=None, include_automated=False)`:

- **Left out (default):** matched names exclude automated repos, and each
  month's GitHub total is `gh_totals.pushes − gh_automated_month.pushes`
  (missing automated month = 0).
- **Included:** every number equals today's `search()` exactly.
- GitHub names are still matched once per search; the automated facts come
  from the same match.
- Everything downstream (monthly rows, tiles, rough and concentration notes,
  what matched) uses whichever set is active.

New `SearchResult` fields describe the matched automated repos in
start..end, whichever mode is active:

- `include_automated: bool`
- `automated_repos: int`, distinct matched automated repos with pushes in
  start..end
- `automated_share: float | None`, their share of all matched pushes
  (automated + not) in start..end; `None` if there are no matched pushes
- `automated_names: tuple[str, ...]`, up to 3 by pushes in start..end, under
  each repo's latest matching name (ties broken by repo ID)

## Page

Shown under the notes only when `automated_repos > 0`:

- Left out: "Left out 3 automated repos (54% of matched pushes), such as
  rust-lang/crates.io-index. These are pushed by scripts, not people."
- Included: "Including 3 automated repos (54% of matched pushes), such as
  rust-lang/crates.io-index. These are pushed by scripts, not people."
- A toggle beside it: "Include automated repos" (off by default). Its value
  is part of the result cache key. The page reads it from session state
  before searching, so the search uses the current value.
- Repo names are escaped like every other displayed name.
- With 1 repo: "1 automated repo".
- "such as" only when more repos were left out than are named; otherwise a
  colon lists them all ("Left out 1 automated repo (54% of matched pushes):
  rust-lang/crates.io-index.").
- A share below 1% reads "under 1%", never "0%".

## Testing

- `tests/test_build_gh_names.py`: a repo with median > 300 is flagged on all
  its names; a repo with one spike month and a low median isn't; the
  automated monthly totals are right; all three files share one build ID.
- `tests/test_search.py`:
  - Default leaves out automated repos from monthly pushes, totals, top repos,
    and repo counts.
  - `include_automated=True` returns the old numbers (the existing tests keep
    passing unchanged, since their fixtures have no automated repos).
  - Automated facts: count, share, and up to 3 names in order.
  - A file pair from different builds still raises, now for the three-file
    group.
- `tests/test_view.py`: the disclosure wording (left out, included, 1 repo,
  escaped names, nothing when there are none).
- `tests/test_app.py`: a sample automated repo produces the disclosure, and
  the toggle switches to the included wording without errors.
- Real data:
  1. Before rebuilding, save the eight benchmark searches' results.
  2. Rebuild.
  3. With `include_automated=True`, they must be identical.
  4. Report the default-mode numbers next to the old ones.
  5. Time the default searches: under about 1 s each on the laptop.

## Out of scope

The verdict (next session), the explain-the-numbers work, a "leave out this
repo" button for real but dominant projects (e.g., `microsoft/onnxruntime`),
and detecting automation spread across many accounts.
