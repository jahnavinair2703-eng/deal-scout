---
name: deal-scout
description: >
  Source under-the-radar early-stage APAC companies for an investor thesis. The inverse of
  find-vcs (that finds investors for a founder; this finds startups for an investor). Sweeps
  permitted public sources (accelerator cohorts, university spinouts, grant awardees, demo
  days, regional tech media), scores candidates founder-first against a fund's thesis, drops
  anything already funded or already in the portfolio, and outputs a ranked shortlist where
  every row carries a pre-funding signal, a why-it-fits line, and a suggested outreach path.
  Use when the user wants to build deal flow, source startups, find under-the-radar or
  pre-funding companies, or "companies you wouldn't find through the obvious channels" for a
  fund or investor. Defaults to an example fund (climate mode, AU/NZ/SEA + India-tagged). Free â€”
  web search only, no paid API keys. Self-evolving: append every correction to the Feedback Log.
---

# deal-scout

Find early-stage APAC companies an investor probably has not seen yet, and explain why each
one matters. The shortlist is the product; the automation is the leverage.

**Two ways to run.** There is a self-working standalone tool, `deal_scout.py`
(`python deal_scout.py --climate`; `--dry-run` needs no key; see `README.md`), which runs the
whole pipeline from one command. The agentic loop below is the alternative when you want Claude
to drive it inside a session. Both share the same references, sources, exclusions, and rubric.

## Args
- `--climate` (default) | `--generalist` â€” thesis mode
- `--geo <list>` â€” override geography (default: AU,NZ,SEA + India tagged)
- `--n <int>` â€” number to return (default 10)
- `--thesis <file>` â€” use a different `references/thesis_*.md` (default: example)

## Before you start
1. Read `references/thesis_<fund>.md` (default `thesis_example.md`), `references/sources.md`,
   and `references/scoring.md`. These carry the filter, the discovery surface, and the rubric.
2. Read `FEEDBACK_LOG.md` and apply every correction in it. This skill self-evolves.
3. State a time estimate and render the progress-bar block (per user's global CLAUDE.md).

## Run loop
Work in the session scratchpad so a run is resumable and the funnel is visible.

**1. LOAD** â€” thesis config + mode + geo + n.

**2. SWEEP** â€” for each source family in `sources.md` (prioritise families 1â€“6), fill the
query templates for each geo, run WebSearch, WebFetch the promising cohort/awardee/launch
pages, and append every candidate to `scratchpad/candidates.md` as:
`| name | country | source-family | source-url |`
Cast wide here: aim for 40â€“60 raw candidates before filtering.

**3. DEDUPE** â€” collapse by normalised company name + domain.

**4. ENRICH** â€” for each survivor run 1â€“2 targeted searches to fill: founder(s) + why
credible, one-line what-they-do, sector bucket, stage, pre-funding signal, country. If a
company cannot be enriched enough to judge, drop it (don't guess).

**5. EXCLUDE** â€” apply the hard exclusion filter from `scoring.md` (already in portfolio,
already tier-1 funded / priced Series A+, out of geo, wrong stage). India is tagged, not dropped.
When unsure whether a company is already backed by the fund, search `"{company}" the configured fund`.

**6. SCORE** â€” apply the founder-first rubric (35/25/20/15/5). Either reason it inline or,
for reproducibility, write survivors to `scratchpad/candidates.json` and run
`python scorer.py scratchpad/candidates.json` to get sorted scores + a formatted table.

**7. RANK** â€” take the top N by score. If fewer than N clear 55, return fewer and say so.

**8. OUTPUT** â€” write `deal-scout-shortlist.md` with the intro hook line and one row per
company (columns below). Then surface the top few in chat.

**9. LOG** â€” if the user corrects anything (a bad pick, a wrong exclusion, a source that
missed), append it to `FEEDBACK_LOG.md` so the next run inherits it.

## Output format
Intro line (editable): *"APAC early-stage companies matching the fund's {mode} thesis that
are not yet on the obvious radar, ranked, with why each fits and who to talk to."*

Then a table:

`Rank | Score | Company | Country | Sector (bucket) | Founder + why credible | Stage | What they do | Pre-funding signal | Why interesting (fit) | Why non-obvious | Outreach path | Source`

- **Outreach path** = the concrete relationship move (e.g. "intro via Startmate cohort lead",
  "founder is ex-CSIRO, warm path through Main Sequence", "email from demo-day contact").
  This is what turns the list from a database into deal flow.
- Every row must cite its source URL. No uncited companies.

## Guardrails
- Public, permitted sources only. No LinkedIn scraping, no anti-bot bypass, no paid APIs.
- Lead every rationale with the founder, not the product (this rubric scores founder-first).
- Prefer structural pre-funding signals over popularity. Social is a booster on consumer-
  facing companies only, never a primary discovery source.
- Honesty over volume: a short list of real, non-obvious companies beats a padded one.
- If a company's geo is India, it MUST carry the `[EXPANSION: India]` tag and rationale.

