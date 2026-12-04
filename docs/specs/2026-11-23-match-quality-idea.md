# Match quality badge: scope (idea, not scheduled)

Status: **scoped Nov 23, 2026; not scheduled.** Post-launch backlog item 8 in
`docs/BUILD_PLAN.md`. Spike it on real data before building (step 1 below).

## The problem

The tool compares the change in each side's share, so the two sides can differ
in volume. They must match in **meaning**, and nothing checks that today.
Three ways a search goes wrong:

| Problem | Example | Caught today? |
| --- | --- | --- |
| Too little evidence on one side | autoware: 0 HN stories, 158 repos | Yes: Thin data flags and the building-only view |
| Same word, different crowds | humanoid: HN is Figure 03 and Tesla Bot launches; GitHub is university robot clubs (humanoid-purdue, mcgill-robotics) | No |
| Concept built under other names, or a second meaning | robotaxi code lives in autoware and openpilot repos; "triton" is several unrelated projects | No |

The terms that work best are **named technologies** (CUDA, PyTorch, Rust,
lidar): words used both in headlines and in repo names. Concepts (humanoid,
robotaxi) are too high; components (autoware_msgs) are too low. That's the
same rule the 168 category topics follow.

## What it does

Each result shows one badge: **Strong match**, **Partial match**, or **Weak
match**, with a one-line reason. For example: "Partial: stories are about
commercial humanoid robots; repos are mostly student robotics projects." It
combines two checks:

1. **Evidence (free, no AI):** 50+ stories and 50+ repos in the last 12 months,
   the rule the category tables already use. Failing it caps the badge at Weak.
2. **Same thing on both sides (AI):** do the top story titles and the top repo
   names describe the same technology, for the same crowd, with no second
   meaning?

## How (decided so far)

- **Typed searches: no new AI call.** The topic overview call
  (`core/overview.py`) already sends the top 10 story titles and top 10 repo
  names to Claude. Add two fields to its reply: a rating (`same`, `partly`,
  `different`) and a short reason. Cost: a few dozen more output tokens per
  call, inside the existing 20-a-day limit.
- **Category topics: rated once, offline,** the way `pipeline.build_overviews`
  drafted their overviews (paid, about $1.35 then). Reviewed by hand and stored
  with the overviews, so the 168 topics cost nothing per search.
- **Warn, never block.** The chart still shows; the badge sits by the chart
  title and links to "What matched" so people can judge for themselves.
- **Explained in How this works,** like the other notes.

## Build steps (about 5–6 hours)

1. **Spike first (about 1 hour, paid, under $2, to confirm before running):**
   rate the 168 category topics plus known problem searches (humanoid,
   robotaxi, triton, self-driving, cuda). Hand-check the ratings. Go ahead
   only if they mostly agree with a human read and the "typical" topics come
   out Strong.
2. Prompt and reply changes in `core/overview.py`, with tests (1–2 hours).
3. Offline ratings for category topics, reviewed (1 hour).
4. Badge, reason line, and How this works text in the app (1–2 hours).

## Limits

- The AI sees repo **names** only. Repo descriptions and topic tags (backlog
  item 3, repo metadata upgrade) would make the check sharper.
- A rating describes the top 10 matches, not every match.
- When the overview call fails or hits its limit, show only the free
  evidence check and say so.

## Anti-goals

- No second paid AI call per search.
- No verdict: the badge rates the search, not the technology.
- Never hide or blur a result because of its rating.

## Open questions (decide when scheduled)

- Placement: by the chart title (recommended) or in the tiles?
- Free or paid? Recommended: the badge stays free because it's a trust
  feature. A paid add-on could be "fix my search": ✦ Suggest terms tuned to
  raise a Weak match to Strong (see `docs/PAID_TIER.md`).
- Show the badge on the category tables too, or only on the topic page?
