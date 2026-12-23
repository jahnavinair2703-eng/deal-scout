#!/usr/bin/env python3
"""deal-scout scorer — deterministic dedupe + weighted score + table.

Input: a JSON list of candidate dicts. Each candidate:
  {
    "name": str, "country": str, "sector": str, "founder": str,
    "stage": str, "what": str, "signal": str, "why_fit": str,
    "why_nonobvious": str, "outreach": str, "source": str,
    "scores": {                      # 0-100 each, set by the enrichment step
        "founder": int, "fit": int, "nonobvious": int,
        "traction": int, "timing": int
    },
    "excluded": bool | null          # true if hard-filter drops it
  }

Usage:  python scorer.py scratchpad/candidates.json [--n 10] [--min 55]
Prints a ranked Markdown table to stdout. No third-party deps.
"""
import json
import sys

WEIGHTS = {"founder": 0.35, "fit": 0.25, "nonobvious": 0.20,
           "traction": 0.15, "timing": 0.05}

COLS = ["Rank", "Score", "Company", "Country", "Sector", "Founder", "Stage",
        "What they do", "Signal", "Why fit", "Why non-obvious", "Outreach", "Source"]


def weighted(scores):
    return round(sum(scores.get(k, 0) * w for k, w in WEIGHTS.items()))


def norm(name):
    return "".join(c.lower() for c in name if c.isalnum())


def cell(v):
    return str(v or "").replace("|", "\\|").replace("\n", " ").strip()


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit("usage: python scorer.py candidates.json [--n 10] [--min 55]")
    path = args[0]
    n = int(args[args.index("--n") + 1]) if "--n" in args else 10
    minscore = int(args[args.index("--min") + 1]) if "--min" in args else 55

    with open(path, encoding="utf-8") as f:
        cands = json.load(f)

    # dedupe by normalised name (first occurrence wins)
    seen, deduped = set(), []
    for c in cands:
        k = norm(c.get("name", ""))
        if k and k not in seen:
            seen.add(k)
            deduped.append(c)

    # drop hard-excluded, score the rest
    scored = []
    for c in deduped:
        if c.get("excluded"):
            continue
        c["_score"] = weighted(c.get("scores", {}))
        scored.append(c)

    scored.sort(key=lambda c: c["_score"], reverse=True)
    kept = [c for c in scored if c["_score"] >= minscore][:n]

    print(f"| {' | '.join(COLS)} |")
    print("|" + "|".join(["---"] * len(COLS)) + "|")
    for i, c in enumerate(kept, 1):
        row = [i, c["_score"], c.get("name"), c.get("country"), c.get("sector"),
               c.get("founder"), c.get("stage"), c.get("what"), c.get("signal"),
               c.get("why_fit"), c.get("why_nonobvious"), c.get("outreach"),
               c.get("source")]
        print("| " + " | ".join(cell(v) for v in row) + " |")

    dropped = len(scored) - len(kept)
    if dropped > 0:
        print(f"\n_{dropped} candidate(s) scored below {minscore} and were withheld._")
    print(f"\n_Funnel: {len(cands)} raw -> {len(deduped)} deduped -> "
          f"{len(scored)} in-thesis -> {len(kept)} shortlisted._")


if __name__ == "__main__":
    main()
