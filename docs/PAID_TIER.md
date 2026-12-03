# Paid usage tier: working notes

Status: **idea, not scheduled.** Post-launch backlog item 7 in `docs/BUILD_PLAN.md`.
Started Nov 3, 2026 from a planning chat. Add to this file as the plan takes shape.

## Decision so far

Launch free. A sign-up or paywall would block the visitors the site is
for. Hosting ($12–24/month on Lightsail) is treated as a project cost.

## Preconditions, in order

1. **Demand.** Unproven. Free alternatives exist (Google Trends, OSS Insight).
   Cheap tests: ask "would you pay for this, and how much?" in user tests;
   watch the search log for repeat or business-style use; later, a "Pro"
   button that only counts clicks.
2. **Data rights.** Unclear, not forbidden (checked Nov 3, 2026; not legal advice):
   - GitHub's [Acceptable Use Policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies):
     reselling "any portion of the Service" needs written permission (section 6);
     selling personal information is banned (section 7). The app shows
     monthly counts and repo names, not personal data.
   - [GH Archive](https://www.gharchive.org/), the [HN API](https://github.com/HackerNews/API),
     and the [Algolia HN API](https://hn.algolia.com/api) state no terms for commercial use.
   - Safer framing: charge for features (analysis, AI, alerts), not for data.
   - Before charging: email GitHub and Y Combinator, or get a short legal read.
3. **Fresh data.** GitHub data ends May 2026 (`docs/DATA_NOTES.md`). Paying
   users would expect monthly updates: rebuild the index with push-only
   contributor counts, then backlog item 2 (monthly auto-refresh).
   **Blocker found Dec 3, 2026:** GH Archive has recorded only a few percent of
   GitHub events since about Aug 2026, pushes included (`docs/DATA_NOTES.md`,
   "Why GH Archive lost events"). Fresh data needs a fixed GH Archive, another
   mirror, or our own collector.

## Candidate tiers (draft)

| Free | Paid |
| --- | --- |
| A few searches a day | Unlimited searches |
| Verdict, chart, what matched | Unlimited ✦ Suggest terms (AI assist) |
| Limited AI suggestions | Compare two topics side by side |
| | Exportable one-page brief per topic |
| | Alerts when a topic's verdict changes |
| | Monthly fresh data; CSV export |

Compare, briefs, and alerts come from the Oct 14 concept mockups (backlog item 6).

Match quality (backlog item 8, Nov 23): the badge itself should stay free
because it's a trust feature. A paid add-on could be "fix my search", where ✦
Suggest terms is tuned to raise a Weak match to Strong. Scope:
`docs/specs/2026-11-23-match-quality-idea.md`.

## Economics (known numbers)

- AI suggestion: about $0.008 each (Sonnet 5.5, measured Oct 14).
- Hosting: $12 (2 GB) or $24 (4 GB) a month, AWS Lightsail (Oct 30).
- Monthly data refresh: BigQuery cost not yet estimated (the one-time index build was about $4.50).
- Break-even on hosting: about 3 subscribers at $5/month, after payment fees.

## Likely buyers (hypotheses to test)

Businesses more than individuals: VC investors scouting trends, product
marketers at developer-tool companies, tech analysts, and journalists.

## Build pieces (rough: 25–40 hours)

Login; Stripe payments and a plan check on each search; usage limits per
account (the app already limits AI calls per visitor); terms, privacy, and
refund pages; sales tax; support.

## Open questions

- Which single paid feature would a tester value most?
- Price per month vs. per brief?
- Does the case study include a "how I'd monetize this" section? (Likely yes.)
