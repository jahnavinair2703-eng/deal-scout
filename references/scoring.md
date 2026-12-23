# Scoring — founder-first, non-obvious-weighted

Every candidate gets a 0-100 score. Lead the rationale with the founder.

## Weights
| Factor | Weight | 0 = | 100 = |
|---|---|---|---|
| **Founder credibility** | 35 | anonymous / first-time, no domain depth | repeat founder, deep technical/domain pedigree, research or senior-operator background |
| **Thesis fit** | 25 | wrong stage or sector or geo | pre-seed/seed, clean sector-bucket match, core geo |
| **Non-obviousness** | 20 | already covered by tier-1 press/funding | genuine pre-funding structural signal, not yet on anyone's radar |
| **Traction signal** | 15 | nothing concrete | first enterprise customer, paying pilot, grant, competitive cohort |
| **Timing / why now** | 5 | no tailwind | clear regulatory or tech tailwind making now the moment |

Score = weighted sum. Round to integer.

## Hard exclusion filter (apply BEFORE scoring — drop, do not score)
Drop any company that is:
1. **Already in the target fund's own portfolio.** Maintain the portfolio list in `exclusions.txt`
   and cross-check names against it; when in doubt, search `"{company}" {fund}` and drop on a hit.
2. **Already funded by a tier-1 investor** or has raised a priced Series A+. The point is
   under-the-radar; if it is already obvious, it fails the mandate.
   - Rule of thumb: even a seed-stage company is past under-the-radar if it stacks a major
     competition win with multiple named institutional backers. That combination = already networked.
3. **Out of geo.** (If a geo is tagged as expansion rather than core, keep it and tag it, do not drop.)
4. **Wrong stage** (growth / late / public).

## Geo tagging
- Core geo: no tag.
- Expansion geo: keep, tag `[EXPANSION: <geo>]`, attach the expansion rationale line.

## Non-obviousness rule of thumb
A company scores high on non-obviousness only if it was found through a *structural* source
(cohort, grant, spinout, tech-transfer office) rather than a funding announcement. If the only
reason we know about it is a press release about a round, non-obviousness is low by definition.

## Output threshold
Return the top N (default 10) by score. If fewer than N clear a score of 55, return fewer and
say so — a short list of real ones beats a padded one.
