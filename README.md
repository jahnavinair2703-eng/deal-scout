# deal-scout

A self-working startup-sourcing tool. Give it an investor thesis; it sweeps permitted public
sources, scores companies **founder-first**, drops the already-obvious, and outputs a ranked
shortlist where every row carries a signal, a why-it-fits line, and an outreach path. It is the
inverse of an investor-finder: that finds investors for a founder; this finds startups for an
investor.

## From specialised to general

deal-scout started out specialised. I first built it for one fund's thesis, with that fund's
sectors, geographies and portfolio baked in, as a work sample for a sourcing brief. It worked
well enough that I kept using it, and over time I pulled the fund-specific parts out into a
swappable config so it can run against any thesis. What used to be hard-coded now lives in three
editable files:

- `references/thesis_example.md` — the investor filter (stage, sectors, geography, and the
  one-line "what interesting means"). Swap it, or pass `--thesis <file>`, to re-point the tool.
- `references/scoring.md` — the founder-first rubric and the exclusion rules.
- `exclusions.txt` — the portfolio names and tier-1 backers to drop so the shortlist stays
  non-obvious.

The config shipped here is a generic early-stage APAC climate/tech example. Replace it with yours.

## Run
```bash
pip install -r requirements.txt

# default engine (best quality; needs an Anthropic key or `ant auth login`):
python deal_scout.py --climate
python deal_scout.py --climate --geo sea,india --n 10

# free / no-key fallback (deterministic; weaker judgment):
python deal_scout.py --climate --offline

# reachability check only, no scoring:
python deal_scout.py --climate --dry-run
```
Outputs `deal-scout-shortlist.md` + `.csv`. `SKILL.md` describes the same loop run agentically.

## How it works
Pipeline: load registry → fetch (cached) → extract → dedupe → exclude → enrich
(GitHub momentum, hiring velocity) → score (founder-first) → rank → mark new/returning →
write md + csv. Two interchangeable engines: an LLM engine (best judgment) and a dependency-free
offline engine (free, weaker). A small deterministic scorer does the weighting and funnel maths,
kept separate from the model's judgment so every rank is reproducible.

## Signals (all permitted + free)
Structural (accelerator cohort, spinout, grant, first customer) · GitHub momentum (free API:
stars and commit activity, attached only when the repo can be tied to the company's own account) ·
hiring velocity (public careers pages) · investor-interest proxy (co-investors named in public press).

## Config
| Env | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API (or use an `ant auth login` profile) |
| `DEAL_SCOUT_MODEL` | model override (a cheaper model for wide, rough passes) |
| `GITHUB_TOKEN` | optional; raises the GitHub API limit 60/hr → 5000/hr |
| `GOOGLE_API_KEY` + `GOOGLE_CSE_ID`, or `BRAVE_API_KEY` | optional; enables `--search` wide discovery |

## Guardrails
Public, permitted sources only. No LinkedIn scraping, no anti-bot bypass, no paid data APIs.
Founder-first. Excludes already-funded / in-portfolio companies by design.

## License
MIT. See `LICENSE`.
