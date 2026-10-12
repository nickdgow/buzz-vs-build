# Streamlit prototype design

Oct 7, 2026 · Week 3 work pulled forward (user's choice) · Approved in
conversation; this file is the record.

A bare-bones Streamlit app on the laptop that shows one search's result in a
browser. The goal is a first look at whether results make sense to a human,
before the full Week 3 app and the 3-person test. It is not the final demo.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Scope | Core page plus the what-matched lists | The lists show when one project drives a result (the Edge AI lesson); the data already exists |
| Structure | `app/streamlit_app.py` (page; not `app/app.py`, which would clash with the `app` package on import) plus `app/view.py` (plain helper functions) | Formatting and chart data get pytest tests; the page file stays short |
| Default range | Jan 2020 – May 2026 | Matches the taxonomy check, so results are comparable |
| `core/` changes | None | `search()` already returns everything the page shows |

## Page, top to bottom

1. **Title** and a one-line subtitle ("Is a topic hype or real? Hacker News
   talk vs GitHub code, month by month").
2. **Search box.** Before the first search, a hint shows an example
   (`robotics, ros`) and the syntax (commas for OR, a leading minus to exclude).
3. **Month-range slider**, Jan 2015 to May 2026 (`FIRST_MONTH`..`LAST_MONTH`
   from `core/search.py`), labeled like "Jan 2020", default Jan 2020 – May 2026.
4. **Three tiles:**
   - HN growth, as a signed percent (`+42%`, `−14%`).
   - GitHub growth, the same way.
   - Signal-to-code, as `1.15×`, captioned "above 1 = talk outpacing code".
   - Any tile whose value is `None` shows "—"; the notes explain why.
5. **Notes.** Each string in `SearchResult.notes` is shown as a warning box,
   as written by `search()`.
6. **Buzz vs. code chart** (Plotly): `hn_index` and `gh_index` by month as two
   lines on one axis, with a dashed reference line at 100. If either index is
   `None`, the chart is skipped (the notes already say why).
7. **What matched**, two columns:
   - Top HN stories: title linked to the HN discussion, with points and date.
   - Top repos: name linked to GitHub, with pushes in the range.
   - Empty lists show "No matches".

## How it connects

- `view.py` functions take a `SearchResult` (or one of its values) and return
  display-ready values: formatted tile strings, the chart's DataFrame, and the
  rows for each what-matched list. No Streamlit calls inside, so they test
  without a browser.
- `streamlit_app.py` opens the data once with `open_data()` (cached with
  `st.cache_resource`) and runs each search on its own cursor of that
  connection.
- Results are cached with `st.cache_data`, keyed by the search text, start,
  end, and the four build IDs read from the `build_ids` view. A data rebuild
  changes the key, so stale results are never served (search spec carry-over).
- The data folder is `data/` unless the `BUZZ_VS_BUILD_DATA_DIR` environment
  variable says otherwise. The smoke test points it at sample data; this
  variable holds a folder path, not a secret.

## Errors

The page never shows a raw crash screen.

| Error | Shown as |
| --- | --- |
| `ValueError` (bad terms or range) | Warning box with `search()`'s own message |
| `RuntimeError` (files from different builds) | Error box with the message, which names the rebuild command |
| `duckdb.Error` (file missing or half-copied) | Error box: "The data files can't be read right now. Try again, or rebuild them." |

## Testing

- `tests/test_view.py`: tile formatting (positive, negative, zero, `None`),
  chart data (two series, right months, skipped when an index is `None`), and
  what-matched rows (links, empty lists).
- One smoke test with Streamlit's built-in `AppTest`: run `app/streamlit_app.py` on
  small sample data (the `write_parquet` fixture), enter a search, and check
  there's no exception and three tiles appear. A second run with a bad term
  checks the warning appears instead of a crash.
- Manual check on the laptop: the five taxonomies, an empty result, and a
  bad range; each search under about 2 seconds.

## Libraries

Install `streamlit` and `plotly` into `.venv` (Streamlit brings pandas). Record
exact versions in a new `requirements.txt` so the Week 4 server installs the
same ones. Installing needs the user's approval at that step.

## Out of scope

Try chips, the signal-to-code chart, raw-volume bars, the About panel,
styling, URL state, hosting, the AI assist, and search logging. All but URL
state are in the Week 3–4 plan; URL state is post-launch.
