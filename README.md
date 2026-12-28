# deal-scout

![ci](https://github.com/jahnavinair2703-eng/deal-scout/actions/workflows/ci.yml/badge.svg)

Give it an investor thesis; it sweeps permitted public sources, scores early-stage companies
**founder-first**, drops the already-obvious, and returns a ranked shortlist where every row
carries a pre-funding signal, a why-it-fits line, and a way in. It is the inverse of an
investor-finder: that finds investors for a founder; this finds startups for an investor.

## See it work in 30 seconds (no key, no network)

```bash
python deal_scout.py --demo
```

This runs the whole pipeline offline over two bundled sample pages and prints a ranked shortlist.
No API key, no network, nothing to configure. The committed output is in
[`examples/sample-shortlist.md`](examples/sample-shortlist.md): twelve companies in, two tier-1-backed
ones dropped by the exclusion filter, ten scored and ranked.

## How it works

```mermaid
flowchart LR
  A[sources.yaml<br/>hand-checked registry] --> F[fetch + cache]
  S[--search<br/>query templates] -. optional .-> F
  F --> X[extract<br/>LLM or offline rules]
  X --> D[dedupe]
  D --> E[exclude<br/>portfolio + tier-1 backers]
  E --> N[enrich<br/>GitHub + hiring]
  N --> SC[score<br/>founder-first 35/25/20/15/5]
  SC --> R[rank + mark new]
  R --> O[shortlist.md + .csv]
```

Two interchangeable engines run the same pipeline: an LLM engine for best judgment, and a
dependency-free offline engine (free, weaker) that needs no key. A small deterministic scorer
does the weighting and funnel maths, kept separate from the model's judgment so every rank is
reproducible and auditable.

## Run

```bash
pip install -r requirements.txt

python deal_scout.py --demo                 # offline demo on bundled pages (no key, no network)
python deal_scout.py --climate --dry-run    # LIVE pass over the real registry, no key (reachability)
python deal_scout.py --climate              # LIVE + LLM engine (needs a key or `ant auth login`)
python deal_scout.py --climate --geo sea,india --n 10
python deal_scout.py --climate --offline    # LIVE fetch, offline scoring (free, weaker judgment)
python deal_scout.py --climate --search     # 10x the surface via live search (needs a search key)
```

Outputs `deal-scout-shortlist.md` and `.csv`. `SKILL.md` describes the same loop run agentically.

## From specialised to general

deal-scout started specialised: I first built it for one fund's thesis, with that fund's sectors,
geographies and portfolio baked in, as a work sample for a sourcing brief. It worked well enough
that I kept using it, so I pulled the fund-specific parts out into swappable config. What used to
be hard-coded now lives in three editable files:

- `references/thesis_example.md`: the investor filter (stage, sectors, geography, the one-line
  "what interesting means"). Swap it, or pass `--thesis <file>`, to re-point the tool.
- `references/scoring.md`: the founder-first rubric and the exclusion rules.
- `exclusions.txt`: portfolio names and tier-1 backers to drop so the shortlist stays non-obvious.

The config shipped here is a generic early-stage APAC climate/tech example. Replace it with yours.

## Design decisions

Most of the real work was deciding what to leave out. The calls I would stand behind:

- **Only free, public sources.** No LinkedIn, no Crunchbase, nothing paid. The cost is that most
  of the engineering goes into rebuilding founder, stage and signal from messy cohort and grant
  pages rather than reading clean records. Inside a firm that already pays for data, I would layer
  the paid feeds on top of this rather than replace it.
- **A small reliable core, with going wider optional.** The registry is a hand-checked set of
  pages I know are reachable. Behind `--search` it expands query templates into a few hundred
  live searches to cast wider. The default stays small on purpose: a sourcing tool that hands you
  dead links is worse than one that hands you fewer, real names.
- **Founder-first scoring (35/25/20/15/5).** At this stage there is little traction to go on, so
  the founder carries most of the call and timing barely moves the number.
- **Teaching it what is not a company.** Public pages are full of things a naive parser reads as a
  startup: the accelerator's own name, an agency, a region like "Southeast Asia", a co-investor in
  a quote. Stoplists by host, link text, organisation and place-name tokens, plus a person-vs-org
  check on any captured founder, are most of what makes the output trustworthy.
- **The model scores, but it does not do the maths.** The model sets the five sub-scores; a
  separate piece of code does the weighting, dedupe and funnel, so a wrong rank can be read back to
  either the judgment or the arithmetic.
- **Precision over recall on extra signals.** GitHub momentum and hiring attach only when the
  repo or page can be tied to the company's own account. A missing signal is fine; a confident
  wrong one is worse.

## Signals (all permitted and free)

Structural (accelerator cohort, spinout, grant, first customer), GitHub momentum (free API: stars
and commit activity, attached only when the repo ties to the company's own account), hiring
velocity (public careers pages), investor-interest proxy (co-investors named in public press).

## Config

| Env | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API for the LLM engine (or use an `ant auth login` profile) |
| `DEAL_SCOUT_MODEL` | model override (default `claude-sonnet-5-6`; set another current model to trade cost for depth) |
| `GITHUB_TOKEN` | optional; raises the GitHub API limit from 60/hr to 5000/hr |
| `GOOGLE_API_KEY` + `GOOGLE_CSE_ID`, or `BRAVE_API_KEY` | optional; enables `--search` wide discovery |

## Tests

```bash
pytest -q
```

The suite in `tests/` covers the deterministic core: the weighted score, name normalisation, the
junk-name filter, the word-boundary exclusion matching, offline extraction, and the demo fixtures.
CI runs the tests and the `--demo` smoke test on every push (Python 3.10 and 3.12).

## Guardrails

Public, permitted sources only. No LinkedIn scraping, no anti-bot bypass, no paid data APIs.
Founder-first. Excludes already-funded and in-portfolio companies by design.

## License

MIT. See `LICENSE`.
