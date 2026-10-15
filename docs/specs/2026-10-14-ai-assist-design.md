# AI search assist design

Oct 14, 2026 · Week 4 (pulled forward, the user's choice) · Approved in
conversation; this file is the record.

A visitor types a fuzzy topic ("small robots that see") and clicks
**✦ Suggest terms**. Claude proposes search terms to include and to
exclude, each with a short reason. Our own data then counts how often each
term matches, and the visitor picks which to keep before searching. The AI
suggests; the data checks; the person decides.

**Done when** (Week 4 bar):

- A vague topic becomes a sensible term list.
- The page works exactly as today with no API key, or when the API fails.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| When does it run? | Only on a click of ✦ Suggest terms | A paid call only when asked; the user stays in control; easy to demo |
| How? | One structured-output call, then a local count per term | One call (~$0.0025, ~1–2 s); counts catch bad terms. A tool-using agent loop was rejected: 2–4 calls and 5–10 s for little gain |
| Model | `claude-sonnet-5-5`, `max_tokens` 4,096, server-side fallbacks on (`fallbacks: "default"`) | Changed from the build plan's Haiku on Oct 14, after a 10-topic side-by-side. Haiku checked broad words by default (`robot`, `android`, `node`); Sonnet gave specific terms (`jetbot`, `pgvector`, `pymatching`). About $0.008 a suggestion against $0.002, and 3–9 s against ~3 s. 1,024 tokens cut 4 of 10 Sonnet replies short because of adaptive thinking. |
| Limits | Console cap $5 a month; 10 suggestions per visitor per hour; 20 per day overall (lowered from 300 after the final review: at Sonnet's ~$0.008, 300 a day could spend the $5 cap in two days); topics over 100 characters aren't sent; cached repeats are free and don't count; every call that reaches the API counts, success or not, because cut-off and refused replies are billed | A misbehaving visitor can't cost more than a coffee |
| No key or a failure | The button is hidden without a key. Any API failure shows one muted line, and plain search keeps working | The build plan's "fall back silently" |

## `core/assist.py`

- `MODEL = "claude-sonnet-5-5"`, `MAX_TOKENS = 4096`, `MAX_INCLUDE = 8`, `MAX_EXCLUDE = 4`. Calls go
  through `client.beta.messages.parse` with the `server-side-fallback-2026-07-01` beta
  and `fallbacks="default"`, so a request the model's safeguards decline reroutes
  instead of failing.
- `SuggestedTerm(term: str, reason: str)` and
  `Suggestion(topic: str, include: tuple[SuggestedTerm, ...], exclude: tuple[SuggestedTerm, ...])`
  (frozen dataclasses).
- `available() -> bool`: true when `ANTHROPIC_API_KEY` is set and not empty.
  The code reads the variable's presence only and never prints it.
- `suggest(topic: str, client) -> Suggestion | None` makes one
  `client.messages.parse` call:
  - It uses the fixed system prompt below and a Pydantic output model
    (`include` and `exclude` lists of `{term, reason}`), with
    `max_tokens = 1024`.
  - It returns `None`, never raising, on: any `anthropic.AnthropicError`
    (API, connection, timeout, credentials), the SDK's `TypeError` when no key
    resolves, `stop_reason` of `refusal` or
    `max_tokens`, a missing parsed output, or no valid include term after
    cleaning.
- **Cleaning.** A term is kept only when `parse_query(term)` gives exactly
  one include term and no exclude term. That excludes commas, a leading
  minus, and anything over 60 characters, and the term is stored in its
  parsed, normalized form. It then:
  - drops duplicates across both lists, keeping the first;
  - drops exclude terms that equal an include term;
  - truncates to `MAX_INCLUDE` and `MAX_EXCLUDE`;
  - trims reasons to 120 characters.
- **System prompt** (fixed text, so it can be cached later). It tells the
  model:
  - Matching is on whole words in Hacker News story titles and GitHub repo
    names (`owner/project`), lowercased.
  - Spaces, hyphens, and underscores are interchangeable, and nothing at all
    between words also matches ("machine learning" matches
    `machinelearning`).
  - Digits and dots are literal, so it should add common version and
    spelling variants (`c++` → `c++20`, `c++17`; `node.js` → `nodejs`).
  - Prefer specific technical terms people actually write in titles and
    repo names; avoid single broad words that match unrelated things
    ("robot" matches vacuum and chat bots).
  - Exclude terms are for filtering out common false matches.
  - Give at most 8 include terms and 4 exclude terms, with a short,
    plain-English reason for each.

## Per-term counts (`core/search.py`)

`term_counts(con, terms, start, end) -> dict[str, tuple[int, int]]` returns,
for each term, the matched HN stories in start..end and the distinct
non-automated GitHub repos with pushes in start..end. Terms are matched with
`parse_query(term).include_pattern`, passed as parameters (`$p0`, `$p1`, …).
Each table is read once for all terms. Target: about 1.5 s for 12 terms on
the laptop.

## Page

- The search row becomes: search box, a **✦ Suggest terms** button (only
  when `assist.available()`), and the range button.
- A click with an empty search box shows "Type a topic first, then ask for
  suggestions." Otherwise the page shows the suggestion panel: bordered, in
  a two-thirds column under the search row.
  - **Header:** "✦ Suggested for *{topic}*: keep the ones that fit".
  - **Include terms:** each is a checkbox, labeled with the term and
    "{stories:,} stories · {repos:,} repos". It's checked unless both counts
    are 0, in which case it's unchecked with the caption "No matches in our
    data".
  - **Exclude terms:** each is a checkbox labeled "−{term}", **unchecked**
    (opt-in), with the model's reason as a caption. (Revised Oct 14 after the
    quality check: the model's excludes sometimes cut out genuine parts of a
    topic, such as "-embedded" for C++.)
  - **Summary:** "{n} terms · ~{stories:,} HN stories · ~{repos:,} repos",
    the sums for the checked include terms (an upper bound, since one story
    can match two terms).
  - **Search with these terms:** writes the checked terms into the search
    box ("a, b, -c") and runs the search. It's disabled when no include term
    is checked.
- The panel belongs to the topic it was made for. Editing the search box
  closes it.
- **Limits:**
  - Suggestions are cached by normalized topic (`st.cache_data`) for 7 days
    of app uptime.
  - Each visitor's uncached calls are timestamped in session state; the 11th
    within an hour shows "You've reached 10 suggestions this hour. Search
    still works as usual."
  - A shared per-day counter (`st.cache_resource`) stops new calls past 300
    with "Suggestions are paused for today. Search still works as usual."
- **Failure:** a `None` from `suggest` shows "Suggestions aren't available
  right now. Search still works as usual." The call isn't counted against
  the visitor.
- All model text shown on the page (terms, reasons) is escaped like other
  displayed text.

## Setup

- Add `anthropic` to `.venv` (the user approves the install) and pin it in
  `requirements.txt`.
- The user puts `ANTHROPIC_API_KEY=...` in `.env`. The app never reads
  `.env`. The README's run command exports it into the environment
  (`set -a; source .env; set +a`) before `python -m streamlit run …`. On the
  server it will be an environment variable (Week 4 deploy).
- The user sets the $5 monthly spend cap in the Anthropic Console.

## Testing

- **`tests/test_assist.py`** uses a stand-in client that returns canned
  parsed replies or raises; no test calls the paid API. It covers:
  - cleaning: an invalid term is dropped, duplicates are removed, an exclude
    equal to an include is dropped, limits apply, and reasons are trimmed;
  - each `None` path: an API error, a refusal, `max_tokens`, no parsed
    output, and no valid include term;
  - `available()` with the key set, empty, and unset.
- **`tests/test_search.py`:** `term_counts` on sample data, covering stories
  and repos in range only, automated repos left out, and a term with no
  matches.
- **`tests/test_app.py`:**
  - The button is hidden without a key.
  - With `core.assist.suggest` monkeypatched, a click shows the panel and
    "Search with these terms" fills the box.
  - The empty-topic message, the per-visitor limit, and the failure line.
- **Quality check (paid, with the user's OK, about $0.03):** run 10 vague
  topics through the real model and show the suggestions and counts for the
  user to judge. The topics include "small robots that see", "AI for chip
  design", "c++", and "node.js".

## Out of scope

- A tool-using agent loop
- Keeping suggestions across app restarts
- Search logging (its own Week 4 item)
- Streaming the reply
