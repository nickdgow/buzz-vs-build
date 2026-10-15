# Verdict design

Oct 9, 2026 · Week 3 (new scope, approved Oct 8–9) · Approved in conversation;
this file is the record.

Every result answers the page's question, "Is the buzz backed by building?",
for a strategy or innovation lead doing a hype check. The topic is compared
with typical tech topics (the "market"). A verdict appears only when the
topic is more extreme than 9 in 10 of them. Otherwise one muted line says
why there's no verdict.

## Why it works this way

Four findings on the real data (Oct 8–9) shaped the rule:

1. **The start month changes the raw ratio a lot.** Kubernetes' signal-to-code
   was 1.46 from 2017, 0.54 from 2019, and 1.23 from 2023 (Oct 8, before
   automated repos were left out). So the verdict looks across every start
   month instead of one.
2. **Automated repos can reverse results.** They're now left out by default
   (`docs/specs/2026-10-08-automated-repos-design.md`).
3. **"Talk ahead of building" is the normal state.** Across 45 everyday tech
   terms with enough evidence (Jan 2020 – May 2026), the median
   signal-to-code is 1.53, and 67% are above 1. A typical term's GitHub share
   fell 41% while its HN share fell 7%, because GitHub fills with repos whose
   names mention no technology. A raw verdict would call Linux (5.3) and
   Postgres (4.7) hype. So each topic is compared with the market for the
   same start and end, the way a fund is judged against an index.
4. **Counting start months overstates confidence.** Start months overlap
   heavily (Jan and Feb 2020 share 75 of 76 months), so "41 of 41" is one
   observation repeated, not 41 independent ones. A rule of "ahead in at least
   80% of start months" gave a verdict to 33 of 49 typical terms. Thirteen of
   them sat at exactly 0% or 100%. So the verdict borrows the idea behind a
   p-value instead: how often does a typical topic look this extreme? It ranks
   the topic against the market terms themselves, with no independence
   assumption. Reference run, Jan 2020 – May 2026:
   - Linux (94th percentile) reads "talk outpacing building".
   - Blockchain (2nd) reads "building outpacing talk".
   - Docker (88th), TypeScript, Rust, Python, Kubernetes, and Robotics read
     typical.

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

The median and ranking across many terms make any single choice matter
little. The list is meant to be questioned and edited; editing it means
rerunning the build.

**Staleness.** If the reference file is missing, or its recorded build IDs
don't match the current data, search still works. The page shows no verdict
and logs a warning naming `python -m pipeline.build_reference`. This is a
setup problem, not something a visitor can act on.

## The rule (`core/verdict.py`, pure functions)

Inputs: a `SearchResult` and the loaded reference. Let `e` be the result's
end month. For any series with monthly `hn_avg` and GitHub average `g`
(`gh_avg_all` when the result includes automated repos, else `gh_avg`), its
ratio at start `s` is `(hn_avg[e] / hn_avg[s]) / (g[e] / g[s])`.

1. **Candidate start months:** every month `s` in the result's range with at
   least 24 months from `s` to `e` (`MIN_SPAN_MONTHS = 24`; 36 until Oct 15).
   Fewer than 12 candidates (`MIN_STARTS = 12`, so a range under 3 years) gives
   **short range**. Lowered after a stability check: 3 years was as stable as 4
   (see `docs/DATA_NOTES.md`).
2. **Reference missing or stale** gives **no market**.
3. **Evidence gate.** Any of the following gives **not enough evidence**,
   listing every reason that applies:
   - Either index is missing.
   - Fewer than 30 HN stories in the start or end window (`MIN_STORIES`).
   - Fewer than 30 repos in the start or end window (`MIN_REPOS`).
   - The top repo has more than 50% of matched pushes (`CONCENTRATION`).

   These use the same constants and windows as the search notes.
4. **Market at each start.** A reference term is usable at `(s, e)` when two
   things hold:
   - Its HN stories in the 3-month windows ending at `s` and at `e` are each
     at least 30.
   - Its `hn_avg` and `g` are above 0 at both months.

   A candidate start is a market start when at least 20 terms are usable
   there (`MIN_MARKET_TERMS = 20`). The market ratio at `s` is the median of
   the usable terms' ratios.
5. **Topic effect.** A market start is usable for the topic when the topic's
   `hn_avg` and `g` are above 0 at `s` and `e`. Fewer than 12 usable starts
   gives **not enough history**. LLM is the example: no talk before 2022.
   Otherwise:
   - The topic's **effect** is the median, over its usable starts, of
     (topic ratio ÷ market ratio).
   - `ahead` counts the starts where the topic ratio is greater than the
     market's.
6. **Typical topics' effects.** Each reference term's effect is computed the
   same way, over the market starts where it's usable, needing at least 12.
   Fewer than 20 reference effects gives **no market**.
7. **Rank and classify.** `talk_rank` is the share of reference effects
   strictly below the topic's effect. `building_rank` is the share strictly
   above it.
   - `talk_rank` ≥ 0.9 (`EXTREME = 0.9`): **talk ahead**.
   - `building_rank` ≥ 0.9: **building ahead**.
   - Otherwise: **typical**.

The `Verdict` dataclass carries these fields:

- `kind`
- `effect`, `talk_rank`, and `building_rank`
- `ahead` and `usable` (counts of start months)
- `first_start` and `last_start` (the usable starts' range)
- `reasons` (for not enough evidence)
- `market_terms` (the number of terms in the reference file)
- `gh_growth` (shown when only HN is thin)

## Page

**Verdict block** (bordered, at the top of the result, above the tiles), only
for the two verdict kinds:

| Kind | Headline | Detail | What this means |
| --- | --- | --- | --- |
| talk ahead | Talk is outpacing building | Talk has grown faster relative to building than for {talk_rank} of typical tech topics (across {usable} start months, {first} – {last}). | Interest is running ahead of real work more than usual. Before committing budget, look for production use; the repos below show who's building. |
| building ahead | Building is outpacing talk | Building has grown faster relative to talk than for {building_rank} of typical tech topics (across {usable} start months, {first} – {last}). | Developers are adopting this faster than the conversation suggests. That can be an early sign of real adoption. |

Caveat under the block: "Past activity compared with {market_terms} everyday
tech topics; not a forecast. Hacker News leans toward software and startups,
much industrial work happens off GitHub, and mature tools appear less often
in new repo names."

**One muted line** (a caption, same place) for the rest:

| Kind | Line |
| --- | --- |
| typical | Talk and building are moving like a typical tech topic. |
| not enough evidence | No verdict: {reasons, one sentence each}. When too little HN talk is the only reason and GitHub growth exists, add "GitHub building changed {gh_growth}." |
| not enough history | No verdict: too few months have both talk and building to compare. Try a later start month. |
| short range | Pick a range of at least 3 years to see a verdict. |
| no market | Nothing shown; the app logs the rebuild command. |

Reason sentences:
- "Too little Hacker News talk (fewer than 30 stories at the start or end of
  the range)."
- "Too few GitHub repos (fewer than 30 at the start or end of the range)."
- "One repo makes up {share} of matched GitHub pushes ({name})."
- "Talk or building is missing at the start of the range."

Percentages are whole numbers ("94%"), months are formatted like "Jan 2020",
and repo names are escaped. The verdict is computed in the app after the
cached search, because it's cheap (under 10 ms). The reference is loaded once
per data build (cached by build IDs).

## Testing

- `tests/test_verdict.py`, pure, with hand-built results and references:
  - each kind (talk ahead, building ahead, typical, not enough evidence, not
    enough history, short range, no market)
  - ranks of exactly 0.9 on each side
  - the 36-month span and 12-start minimums
  - a reference term dropped for thin HN windows
  - a start dropped for fewer than 20 market terms
  - fewer than 20 reference effects gives no market
  - the toggle switching to `gh_avg_all`
  - ties: an equal ratio isn't "ahead", and an equal effect counts in
    neither rank
- `tests/test_build_reference.py`: on small sample data, it writes one row
  per term per month with both GitHub columns and the two build IDs. Loading
  it against data from another build reports it stale.
- `tests/test_view.py`: the block's wording for both verdict kinds, the muted
  line for the other kinds, the reasons, and the caveat count.
- `tests/test_app.py`: the page shows the muted line (short range or no
  market on the tiny sample) without errors.
- Real data:
  - Build the reference.
  - Report verdicts for the five taxonomies and Linux, Python, TypeScript,
    Docker, Rust, Kubernetes, Blockchain, and LLM over the default range.
    Expect roughly Linux talk ahead, Blockchain building ahead, and the
    others typical or held back.
  - Count how many of the reference terms themselves get a verdict (about
    20% by construction).
  - Time a search plus verdict.

## Out of scope

- "Typical topic: 1.53" next to the signal-to-code tile. The
  explain-the-numbers work will reuse this reference.
- Lead/lag.
- Per-start thinness checks for the topic itself. The topic's evidence gate
  uses the selected range's windows, as the notes do.
- Sampling-noise intervals on the counts.
- A user-editable market.
