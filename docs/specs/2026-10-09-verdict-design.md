# Verdict design

Oct 9, 2026 · Week 3 (new scope, approved Oct 8–9) · Approved in conversation;
this file is the record.

Every result opens with a plain-language answer to the page's question, "Is
the buzz backed by building?", written for a strategy or innovation lead
doing a hype check. The answer compares the topic with a typical tech topic
(the "market") and counts how often that comparison holds across start
months, so it is neither a single fragile ratio nor a fixed cutoff.

## Why it works this way

Three findings on the real data (Oct 8) shaped the rule:

1. **The start month changes the raw ratio a lot.** Kubernetes' signal-to-code
   was 1.46 from 2017, 0.54 from 2019, and 1.23 from 2023 (Oct 8, before
   automated repos were left out). A verdict from one
   start month would flip with the slider, so the verdict counts across every
   start month instead.
2. **Automated repos can reverse results.** They're now left out by default
   (`docs/specs/2026-10-08-automated-repos-design.md`).
3. **"Talk ahead of building" is the normal state.** Across 45 everyday tech
   terms with enough evidence (Jan 2020 – May 2026), the median
   signal-to-code is 1.53, and 67% are above 1. A typical term's GitHub share
   fell 41% while its HN share fell 7%: GitHub fills with repos whose names
   mention no technology. A raw verdict would call Linux (5.3) and Postgres
   (4.7) hype. So the verdict compares each topic with the market median for
   the same start and end, the way a fund is judged against an index.

## The market (reference set)

`python -m pipeline.build_reference` runs `search()` over the full window
(Jan 2015 – May 2026) for each term in `REFERENCE_TERMS`, in both modes
(automated repos left out and included). It writes
`data/reference_month.parquet` with one row per term per month:

`term VARCHAR, month DATE, hn_stories BIGINT, hn_avg DOUBLE, gh_avg DOUBLE, gh_avg_all DOUBLE`

- `hn_avg` is the 3-month average HN share.
- `gh_avg` is the 3-month average GitHub share with automated repos left out.
- `gh_avg_all` is the same with them included.

The file's Parquet metadata records `hn_build_id` and `gh_build_id`, the
build IDs of the HN and GitHub file groups it was computed from. It runs
locally in about 2 minutes, with no BigQuery.

`REFERENCE_TERMS` (87 search strings) is defined in
`pipeline/build_reference.py`:

- **Languages:** python, javascript, typescript, java, golang, rust, ruby,
  php, kotlin, scala, haskell, elixir, clojure, lua, perl, zig, dart, ocaml
- **Web:** react, vue, angular, svelte, django, flask, rails, laravel,
  "node.js, nodejs", "next.js, nextjs", deno, jquery, wordpress
- **Infrastructure:** docker, kubernetes, terraform, ansible, nginx, linux,
  ubuntu, aws, serverless, git, microservices
- **Data:** "postgres, postgresql", mysql, sqlite, redis, mongodb, kafka,
  spark, elasticsearch, graphql, pandas, jupyter
- **AI:** tensorflow, pytorch, "machine learning", "deep learning",
  "neural network", "computer vision", nlp, chatbot
- **Hardware:** "raspberry pi", arduino, esp32, fpga, "risc-v, riscv",
  robotics, drone, "3d printing"
- **Crypto and security:** blockchain, bitcoin, ethereum, cryptography,
  malware
- **Mobile and desktop:** android, ios, flutter, "react native", electron
- **Tools and graphics:** vim, emacs, vscode, compiler, "webassembly, wasm",
  opengl, vulkan, godot

The median across many terms makes any single choice matter little. The list
is meant to be questioned and edited; editing it means rerunning the build.

**Staleness.** If the reference file is missing, or its recorded build IDs
don't match the current data, search still works and the verdict block
says: "Verdict unavailable: the comparison data is missing or out of date.
Rebuild it: python -m pipeline.build_reference".

## The rule (`core/verdict.py`, pure functions)

Inputs: a `SearchResult` and the loaded reference. Let `e` be the result's
end month.

1. **Candidate start months:** every month `s` in the result's range with at
   least 36 months from `s` to `e` (`MIN_SPAN_MONTHS = 36`). Fewer than 12
   candidates (`MIN_STARTS = 12`, so a range under 4 years) gives
   **short range**.
2. **Reference missing or stale** gives **no market**.
3. **Evidence gate.** Any of the following gives **not enough evidence**,
   listing every reason that applies:
   - Either index is missing.
   - Fewer than 30 HN stories in the start or end window (`MIN_STORIES`).
   - Fewer than 30 repos in the start or end window (`MIN_REPOS`).
   - The top repo has more than 50% of matched pushes (`CONCENTRATION`).

   These use the same constants and windows as the search notes.
4. **Usable start months.** A start `s` is usable when both of these hold:
   - The topic's `hn_avg` and `gh_avg` are above 0 at both `s` and `e`.
   - At least 20 reference terms are usable at that `(s, e)`
     (`MIN_MARKET_TERMS = 20`). A reference term is usable when its HN
     stories in the 3-month windows ending at `s` and at `e` are each at
     least 30, and its `hn_avg` and its GitHub average are above 0 at both
     months.

   Fewer than 12 usable starts gives **not enough history**. LLM is the
   example: no talk before 2022.
5. **Compare.** For each usable `s`:
   - The topic ratio is `(hn_avg[e] / hn_avg[s]) / (gh_avg[e] / gh_avg[s])`.
   - The market ratio is the median of that ratio over the usable reference
     terms.
   - The topic is "talk ahead" at `s` when its ratio is greater than the
     market's.
   - The GitHub average is `gh_avg_all` when the result includes automated
     repos, else `gh_avg`.
6. **Classify** by the share of usable starts that are talk ahead:
   - At least 80% (`LEAD_SHARE = 0.8`): **talk ahead**.
   - At most 20%: **building ahead**.
   - Otherwise: **no clear lead**.

The `Verdict` dataclass carries these fields:

- `kind`
- `ahead` and `usable` (counts of start months)
- `first_start` and `last_start` (the usable starts' range)
- `reasons` (for not enough evidence)
- `market_terms` (the number of terms in the reference file)
- `gh_growth` (shown when HN is thin)

## Page

A bordered block at the top of each result, above the tiles. The headline is
bold; the detail and "what this means" lines follow; a small caveat ends it.

| Kind | Headline | Detail | What this means |
| --- | --- | --- | --- |
| talk ahead | Talk is outpacing building | Compared with a typical tech topic, Hacker News talk grew faster than GitHub building in {ahead} of {usable} start months ({first} – {last}). | Interest is running ahead of real work more than usual. Before committing budget, look for production use; the repos below show who's building. |
| building ahead | Building is outpacing talk | Compared with a typical tech topic, GitHub building grew faster than Hacker News talk in {usable − ahead} of {usable} start months ({first} – {last}). | Developers are adopting this faster than the conversation suggests. That can be an early sign of real adoption. |
| no clear lead | No clear lead | Compared with a typical tech topic, talk grew faster in {ahead} of {usable} start months ({first} – {last}). | Neither talk nor building consistently leads. Try a different range or more specific terms. |
| not enough evidence | Not enough evidence for a verdict | One sentence per reason, e.g., "Too little Hacker News talk (fewer than 30 stories at the start or end of the range)." When the only HN problem is thin talk and GitHub growth exists: "GitHub building changed {gh_growth}." | — |
| not enough history | Not enough history for a verdict | Too few months have both talk and building to compare. Try a later start month. | — |
| short range | Pick a range of at least 4 years for a verdict. | — | — |
| no market | Verdict unavailable | The comparison data is missing or out of date. Rebuild it: python -m pipeline.build_reference | — |

Caveat, under the three verdict kinds: "Past activity compared with
{market_terms} everyday tech topics; not a forecast. Hacker News leans toward
software and startups, and much industrial work happens off GitHub."

- Months are formatted like "Jan 2020".
- The other reasons read: "Too few GitHub repos (fewer than 30 at the start
  or end of the range)." and "One repo makes up {share} of matched GitHub
  pushes ({name})."
- Repo names are escaped.

The verdict is computed in the app after the cached search, because it's
cheap (under 10 ms). The reference is loaded once per data build (cached by
build IDs).

## Testing

- `tests/test_verdict.py`, pure, with hand-built results and references:
  - each of the seven kinds
  - exactly 80% and exactly 20%
  - the 36-month span and 12-start minimums
  - a reference term dropped for thin HN windows
  - a start dropped for fewer than 20 market terms
  - the toggle switching to `gh_avg_all`
  - market ties: equal ratios are not "talk ahead"
- `tests/test_build_reference.py`: on small sample data, it writes one row
  per term per month with both GitHub columns and the two build IDs. Loading
  it against data from another build reports it stale.
- `tests/test_view.py`: the wording for each kind, the reasons, and the
  caveat count.
- `tests/test_app.py`: the page shows a verdict block for a search
  (short-range or no-market on the tiny sample) without errors.
- Real data:
  - Build the reference.
  - Report verdicts for the five taxonomies and Linux, Python, TypeScript,
    Docker, Rust, Kubernetes, Blockchain, and LLM over the default range.
    Linux, Python, and TypeScript should no longer read "talk ahead" by
    default.
  - Time a search plus verdict.

## Out of scope

"Typical topic: 1.53" next to the signal-to-code tile (the explain-the-numbers
work will reuse this reference). Lead/lag. Per-start thinness checks for the
topic itself: the topic's evidence gate uses the selected range's windows, as
the notes do. A user-editable market.
