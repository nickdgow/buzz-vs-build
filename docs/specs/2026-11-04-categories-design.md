# Browse by category design

Nov 4, 2026 · Post-launch UI pass, feature rank 2 · Approved in conversation
Nov 4; this file is the record.

## Why

The audience (corporate strategists and investors who cover a domain) wants to
go a level deeper than one keyword: pick their domain, see which topics in it are
gaining or fading in talk and in building, then open one for the full chart.
Today the page only answers one typed topic at a time, and a new search takes
about 14 s on the server.

Later, the site should learn from its own searches (subtopics chosen and ranked
by what people search). The search log only started Nov 3, so version one is a
hand-picked list, built so search-driven topics can be added later without a
redesign.

## Goals, non-goals, anti-goals

- **Goals:** 9 categories of about 10 topics each; each category shows a ranked
  table that loads instantly; clicking a topic runs its full search.
- **Non-goals (this version):** topics chosen from the search log; AI-generated
  categories; a Frontier tech category (AR/VR, brain-computer interfaces,
  quantum, space: too thin or too ambiguous in our data); a separate page or URL
  per category.
- **Anti-goals:** absurd numbers at the top of a table (the +110,000% problem);
  a "rising" or "fading" label for movement that is normal this year; a table
  that is slow, or unreadable on a phone.

## Research behind it (Nov 4)

Local recon, no paid calls (scripts and output in the session scratchpad):

- Hacker News titles and GitHub repo names, Jun 2021 – May 2026: AI dominates
  (about 7% of all titles say "AI"); the fastest risers on both sites are the
  same (agents, MCP, Claude, RAG, Copilot, vLLM, vibe coding, n8n, local LLMs).
- 115 candidate topics run through `search()` and `verdict()` over 5 and 3
  years. Growth from the start month fails for new topics ("not enough
  evidence", +110,000%), and most established topics read "typical".
- **12-month momentum** works for every topic at least about 15 months old: the
  3-month average share ending in the last month vs the one ending 12 months
  earlier, per platform. Examples: vibe coding talk −42%, building +224%; MCP
  −25% / +89%; stablecoins −47% / +141%; supply-chain security +212% / +110%;
  Zig +57% / −31%.
- **Typical movement is not zero.** Over the same 12 months the 87 reference
  topics' median moved −17% (talk) and −22% (building); deciles: talk −55% …
  +47%, building −41% … +23%. So every label is relative to typical.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Measure | 12-month momentum per platform: avg share for the last 3 months of data vs the same 3 months a year earlier | Works for new topics; easy to say ("talk share up 40% in a year") |
| Baseline | The 87 reference topics' momentum, same months | The verdict's rule: compare with typical, never with zero |
| Window | Fixed to the data's end (Mar–May 2026 vs Mar–May 2025), not the time-range dropdown | One table per category, computed ahead of time |
| Labels | A side is **rising** above the typical topics' 80th percentile and **fading** below the 20th; otherwise **normal** (see Signal below) | Labels only clear outliers, like the verdict |
| Evidence | A topic needs at least 50 HN stories and 50 active repos in the last 12 months for a label; otherwise "Thin data" | The verdict's evidence rule, scaled to 12 months |
| Speed | Built ahead of time into one file; the page only reads it | Instant tables despite 14 s searches |
| Topic click | Puts the topic's terms in the search box and searches with a range that fits the topic (changed by the redesign, call 2) | New topics start from zero over long ranges; the visitor can still change the range |

## Categories (names approved Nov 4)

Each topic has a display label and search terms (the search box syntax). The
builder checks each topic's top matches and may refine terms (for example
adding a minus term) before launch; ambiguous names to check first: Cursor,
Gemini, Llama, Swift, Spark, Rust (also a video game), Solana, ROS-like short
words.

| Category | Topics |
| --- | --- |
| Agentic AI | AI agents (`ai agent, ai agents, agentic`), MCP, Copilot, Cursor, vibe coding, RAG, LangChain, n8n |
| AI Models | ChatGPT, OpenAI, Claude, Gemini, DeepSeek, Mistral, Llama, multimodal, Whisper |
| AI infrastructure | GPUs (`gpu, gpus`), Nvidia, CUDA, inference, vLLM, Ollama, llama.cpp (`llama.cpp, llamacpp`), fine-tuning (`fine tuning, finetuning`), embeddings (`embedding, embeddings`), Hugging Face (`hugging face, huggingface`) |
| Cloud & DevOps | Kubernetes, Docker, Terraform, AWS, Azure, serverless, observability, OpenTelemetry, GitHub Actions |
| Data & databases | Postgres (`postgres, postgresql`), SQLite, DuckDB, ClickHouse, Snowflake, Kafka, Spark, Redis, MongoDB, Iceberg |
| Cyber Security | Supply chain, vulnerabilities (`vulnerability, vulnerabilities`), malware, phishing, prompt injection, post-quantum (`post quantum`), zero trust, passkeys (`passkey, passkeys`), ransomware |
| Crypto & fintech | Bitcoin, Ethereum, stablecoins (`stablecoin, stablecoins`), Solana, zero-knowledge (`zero knowledge, zk`), DeFi, blockchain, web3, payments |
| Robotics & hardware | Robotics (`robotics, robot, robots`), drones (`drone, drones`), humanoid robots (`humanoid`), self-driving (`self driving, autonomous vehicle, autonomous vehicles`), ESP32, Raspberry Pi, RISC-V (`risc-v, riscv`), FPGA, 3D printing |
| Languages & runtimes | Rust, Python, TypeScript, Zig, Bun, WebAssembly (`webassembly, wasm`), Swift, Kotlin, Elixir |

## The page

On the Search tab, a **Browse by category** row of chips sits under the Try
chips. Choosing one shows that category's table in the space where results go;
the chips stay, so another category is one click away.

```
Browse by category:  [Agentic AI] [AI Models] [AI infrastructure] [Cloud & DevOps] ...

Agentic AI · change in share over 12 months (Mar–May 2026 vs a year earlier)
Typical topic: talk −17%, building −22%

 Topic          Talk      Building   Signal
 Vibe coding    −42%      +224%      Building rising
 MCP            −25%      +89%       Building rising
 AI agents      +246%     +317%      Rising on both
 Copilot        +43%      +352%      Rising on both
 ...
 Click a topic to see its full chart and verdict.
```

- **Columns:** Topic · Talk (12 mo) · Building (12 mo) · Signal · Stories (12
  mo) as the evidence column. Sorted by Signal strength, strongest first.
- **Signal:** from the two sides' rising/normal/fading states: *Rising on both*,
  *Talk rising* (building normal or fading), *Building rising* (talk normal or
  fading), *Fading on both*, *Talk fading*, *Building fading*, *Typical*
  (both normal), or *Thin data*. Text labels, not color alone.
- **Hover:** the row under the pointer gets an outline before it's clicked, so
  it's clear each row is clickable (requested Nov 4).
- **Click a topic:** its search runs (spinner as usual); the table hides and the
  normal result shows; the category chip stays selected so the table comes back
  with one click. The search log records these as source `category`.
- **Phone:** the table must fit 390 px without sideways scrolling (Topic, Talk,
  Building, Signal; the evidence column may drop on narrow screens).
- An "About these numbers" line links to the Our data tab, which gains a short
  section on 12-month momentum.

## Data build

- `pipeline/categories.py`: the category list (names, labels, terms).
- `pipeline/build_categories.py` (like `build_reference`): runs each topic and
  the 87 reference topics locally, writes `data/category_topics.parquet` with
  each topic's momentum, 12-month counts, and signal, plus the typical medians
  and percentile cut-offs, and records the HN and GitHub build IDs. A stale or
  missing file hides the Browse row (never shows wrong numbers). About 3
  minutes, local only. The file is copied to the server like the other data.

## Checks before launch

- Spike the thresholds on real data (80th/20th percentile, 50/50 evidence) and
  look at every category's table before shipping; adjust if most rows read
  *Typical* or most read *Rising*.
- Check each topic's top matched stories and repos for ambiguity; fix terms.
- Tests: momentum math, signal labels, stale-file hiding, topic click runs the
  search and logs `category`.

## Settled during review (Claude's calls, not discussed)

1. **Sort order:** by how far the stronger side sits from typical, as a
   percentile among the 87 typical topics (furthest first); Thin data rows last.
2. **New topics:** if a side's share a year earlier was zero, that cell reads
   "New" and the Signal reads *New this year*.
3. **Huge changes:** shown as "> +999%" rather than a long number.
4. **Automated repos:** left out, as in a default search.
5. **Thin data rows** still show their numbers, in muted text, so nothing is hidden.
6. **Choosing a category chip** clears the search box and shows the table;
   clicking a topic fills the box and runs the search; typing a new search also
   hides the table.

## Left to the builder

Exact chip widget, table widget and column formatting, sort tie-breaks, the
wording of captions, and file layout inside `pipeline/` and `app/`.
