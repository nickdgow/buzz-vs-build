"""GitHub owners whose repos are junk for our purposes: test systems and bots.

An owner is the part of the lowercased repo name before "/". Their repos leave
the search files, and their pushes leave the monthly totals
(docs/specs/2026-11-06-taxonomy-v2-design.md, "Cleansing").

Two sources:
- EXCLUDED_OWNERS: hand-checked Nov 6, 2026. Test systems that create
  throwaway repos by the hundred thousand, and bot accounts whose logins
  don't end in "[bot]" (so the index's bot filter missed them).
- The farm rule, for future throwaway-repo farms: an owner with at least
  FARM_MIN_REPOS repos whose median repo has pushes in at most
  FARM_MAX_MONTHS months.

Real products with "bot" in the name (nautobot, turbot) are not on the list, and
neither is `dependabot`: that account is GitHub's team building Dependabot
(dependabot-core: 33 contributors, 110 months). The bot itself pushes as
dependabot[bot], which the index's "[bot]" filter already drops (Nov 6).
"""

from __future__ import annotations

EXCLUDED_OWNERS: tuple[str, ...] = (
    # Test systems
    "redhat-appstudio-qe",
    "pmacik-testing",
    "rhtap-perf-test",
    "redhat-appstudio-appdata-staging",
    "redhat-appstudio-appdata",
    "metadatagittesting",
    "stacklok-minder-tests",
    # Bot accounts
    "renovate-bot",
    "regro-cf-autotick-bot",
    "yoshi-code-bot",
    "eks-distro-pr-bot",
    "security-alliance-bot",
    "openshift-bot",
    "ti-chi-bot",
    "scala-steward-bot",
    "bambootest-bot",
    "weblate-status-bot",
    "unittestbot",
    "angular-robot",
)

FARM_MIN_REPOS = 5000
FARM_MAX_MONTHS = 1
