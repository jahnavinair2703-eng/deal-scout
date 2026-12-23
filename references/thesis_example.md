# Thesis config — Example (early-stage APAC climate/tech)

This file is the investor filter. deal-scout scores every candidate against what is written
here. Swap it (or pass `--thesis <file>`) to re-point the tool at any fund or thesis.

This is a worked EXAMPLE, not a real fund. Replace the specifics with your own.

## Fund (example)
- **Name:** Example Ventures
- **Focus:** early-stage APAC (AU/NZ, Southeast Asia, India tagged as expansion)
- **Model:** pre-seed to Series A

## Stage
- **Target:** Pre-seed to Series A
- **Sweet spot:** pre-seed / seed, ideally pre- or just-post first institutional round
- **Check size:** example ~US$100K to US$500K

## Two modes
### `--climate` (default) — score against six climate sectors
1. **Energy** — electrification, new fuels, storage, grid
2. **Buildings & Cities** — retrofit, efficiency, materials
3. **Food & Agriculture** — sustainable production, waste, agritech
4. **Transport** — next-gen mobility, EV, logistics decarbonisation
5. **Industry** — resource extraction, manufacturing, industrial process
6. **Land & Forest Use** — ecosystem protection, carbon, measurement/reporting/verification

### `--generalist` — broad tech
Fintech, logistics, healthtech, materials science, deep tech, SaaS.

## Geography
- **Core (on-thesis):** Australia, New Zealand, Southeast Asia (Singapore, Indonesia, Vietnam,
  Philippines, Malaysia, Thailand)
- **Expansion (tag, do not drop):** India. Include but label `[EXPANSION: India]`.
- **Out of scope:** Europe, North America (this example is for APAC deal flow).

## What "interesting" means (the one-line filter)
> An APAC-anchored (AU/NZ/SEA, India tagged) company at pre-seed to Series A, with a strong
> founding team, showing a pre-funding or just-post-funding structural signal (accelerator,
> research commercialisation, grant, first enterprise customer, spinout), in a climate or
> generalist-tech bucket, that is not yet on the obvious radar.

## Founder-first note
Founder credibility is the single heaviest factor (see `scoring.md`). Lead every rationale with
the founder, not the product.
