#!/usr/bin/env python3
"""deal-scout — self-working APAC startup sourcing tool.

Default engine is the Claude API (best quality: real founder pedigree, sharp rationale,
and judgment-based exclusion of already-obvious companies). Pass --offline for a free,
no-key fallback (deterministic extraction + rules-based scoring; weaker judgment).

Pipeline: load registry -> fetch (cached) -> extract -> dedupe -> exclusion ->
enrich (GitHub momentum, hiring velocity) -> score (founder-first) -> rank ->
mark new/returning -> write md + csv.

    python deal_scout.py --climate                 # LLM engine (needs creds), best quality
    python deal_scout.py --climate --geo sea,india
    python deal_scout.py --climate --offline       # free, no key, weaker judgment
    python deal_scout.py --climate --dry-run       # fetch only

LLM creds: ANTHROPIC_API_KEY or an `ant auth login` profile. Model via DEAL_SCOUT_MODEL
(default claude-sonnet-5-6; set another current Claude model to trade cost for depth).
Offline mode is dependency-free (optional `pip install spacy` improves recall).
Optional: GITHUB_TOKEN raises GitHub API limit (60/hr -> 5000/hr).

State (portable, alongside this file): .cache/ (fetched HTML, TTL) · .state/seen.jsonl (memory).
Permitted public sources only. No LinkedIn scraping, no anti-bot bypass, no paid data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

try:
    import yaml
except ImportError:
    sys.exit("Missing dependency: pip install pyyaml")

HERE = Path(__file__).parent
CACHE = HERE / ".cache"
STATE = HERE / ".state"
SEEN = STATE / "seen.jsonl"
DB_PATH = HERE / "deal_scout.db"
CACHE_TTL = 24 * 3600
MODEL = os.environ.get("DEAL_SCOUT_MODEL", "claude-sonnet-5-6")
UA = "Mozilla/5.0 (deal-scout research bot; contact: deal-scout)"
YEAR = datetime.now().year

WEIGHTS = {"founder": 0.35, "fit": 0.25, "nonobvious": 0.20, "traction": 0.15, "timing": 0.05}

# offline extraction stoplists
STOP_HOST = ("linkedin", "twitter", "x.com", "facebook", "instagram", "youtube", "youtu.be",
             "google", "apple", "microsoft", "github.com", "medium.com", "wordpress",
             "mailto", "tel", "gov.au", "gov.sg", "wikipedia", "crunchbase", "pitchbook",
             "tracxn", "dealroom")
STOP_NAME = {"read more", "learn more", "click here", "home", "about", "about us", "contact",
             "contact us", "apply", "apply now", "register", "sign up", "sign in", "subscribe",
             "privacy", "privacy policy", "terms", "menu", "search", "share", "next", "previous",
             "download", "here", "website", "visit", "visit website", "email", "follow", "news",
             "read the", "find out more", "our team", "careers", "jobs", "blog", "log in"}
STOP_TOKENS = {"university", "institute", "ventures", "venture", "capital", "partners", "fund",
               "foundation", "accelerator", "agency", "council", "programme", "program",
               "government", "csiro", "arena", "enterprise", "energylab", "startmate", "antler",
               "cookie", "newsletter", "linkedin", "twitter", "facebook", "challenge",
               # geographies / regions that pages list but are not companies
               "indonesia", "vietnam", "thailand", "philippines", "malaysia", "cambodia",
               "myanmar", "singapore", "australia", "india", "asia", "pacific", "southeast",
               "region", "nations", "corporation"}
# words that mean a captured "founder" is actually an org, not a person
FOUNDER_STOP = ("finance", "corporation", "international", "university", "ventures", "capital",
                "ceo", "company", "agency", "foundation", "institute", "program")
SECTOR_KW = ("energy", "solar", "battery", "hydrogen", "carbon", "ammonia", "grid", "ev ",
             "mobility", "transport", "food", "agri", "material", "cement", "mineral", "waste",
             "emission", "decarbon", "climate", "storage", "methane", "forest", "land",
             "electro", "fuel", "cooling", "heat", "recycl", "hydro")
HOT_KW = ("hydrogen", "ammonia", "battery", "carbon", "critical mineral", "storage",
          "electroly", "grid", "fusion")
PEDIGREE_KW = ("prof", "professor", "dr ", "phd", "ph.d", "ex-", "former", "serial", "repeat",
               "second-time", "founder of", "co-founder", "scientist", "eureka", "pearcey")


def norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def detag(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", html)).strip()


# --------------------------------------------------------------------------- IO
def load_sources(mode: str, geos: list[str]) -> list[dict]:
    data = yaml.safe_load((HERE / "sources.yaml").read_text(encoding="utf-8"))
    return [s for s in data.get("sources", [])
            if s.get("mode") in (mode, "both") and s.get("geo") in geos]


def load_fixtures() -> list[dict]:
    """Bundled sample pages for `--demo`: read from disk, never the network."""
    fdir = HERE / "fixtures"
    return [
        {"name": "GreenLoop Climate Accelerator - 2026 Cohort", "geo": "au_nz", "mode": "climate",
         "url": "fixture://greenloop_cohort_2026.html", "_path": fdir / "greenloop_cohort_2026.html"},
        {"name": "Clean Energy Innovation Grant - 2026 Awardees", "geo": "sea", "mode": "climate",
         "url": "fixture://clean_energy_grant_2026.html", "_path": fdir / "clean_energy_grant_2026.html"},
    ]


def load_themes() -> dict[str, list[str]]:
    f = HERE / "themes.yaml"
    if not f.exists():
        return {}
    return {k: [str(w).lower() for w in v]
            for k, v in (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("themes", {}).items()}


def resolve_theme(arg: str) -> tuple[str, list[str]]:
    """Return (label, keywords). A registered theme name, else free-text keywords."""
    if not arg:
        return ("", [])
    themes = load_themes()
    key = arg.lower().strip()
    if key in themes:
        return (key, themes[key])
    return (arg, [w for w in re.split(r"[,\s]+", key) if w])


def load_exclusions() -> dict[str, list[str]]:
    portfolio: list[str] = []
    tier1: list[str] = []
    bucket = None
    for ln in (HERE / "exclusions.txt").read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith("#"):
            if "----" in s:
                low = s.lower()
                if "portfolio" in low:
                    bucket = portfolio
                elif "tier" in low or "backer" in low:
                    bucket = tier1
            continue
        if bucket is not None:
            bucket.append(s.lower())
    return {"portfolio": portfolio, "tier1": tier1}


def fetch_url(url: str, timeout: int = 25, use_cache: bool = True) -> str | None:
    """Fetch a public page; cache RAW html (TTL). None on failure."""
    CACHE.mkdir(exist_ok=True)
    key = CACHE / (hashlib.md5(url.encode()).hexdigest() + ".html")
    if use_cache and key.exists() and (time.time() - key.stat().st_mtime) < CACHE_TTL:
        return key.read_text(encoding="utf-8", errors="ignore")
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        print(f"  ! fetch failed ({e.__class__.__name__}): {url}", file=sys.stderr)
        return None
    html = r.text[:400000]
    if html:
        key.write_text(html, encoding="utf-8", errors="ignore")
    return html or None


# ----------------------------------------------------- search-driven discovery
def load_queries() -> dict:
    f = HERE / "queries.yaml"
    return yaml.safe_load(f.read_text(encoding="utf-8")) if f.exists() else {}


def search_provider() -> str | None:
    if os.environ.get("GOOGLE_API_KEY") and os.environ.get("GOOGLE_CSE_ID"):
        return "google"
    if os.environ.get("BRAVE_API_KEY"):
        return "brave"
    return None


def search_urls(query: str, k: int = 6) -> list[str]:
    """Return result URLs for a query via Google CSE or Brave. [] on failure/no key."""
    prov = search_provider()
    try:
        if prov == "google":
            r = requests.get("https://www.googleapis.com/customsearch/v1", timeout=20,
                             params={"key": os.environ["GOOGLE_API_KEY"],
                                     "cx": os.environ["GOOGLE_CSE_ID"], "q": query,
                                     "num": min(k, 10)})
            return [it["link"] for it in r.json().get("items", [])] if r.status_code == 200 else []
        if prov == "brave":
            r = requests.get("https://api.search.brave.com/res/v1/web/search", timeout=20,
                             params={"q": query, "count": k},
                             headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"],
                                      "Accept": "application/json"})
            return ([it["url"] for it in r.json().get("web", {}).get("results", [])]
                    if r.status_code == 200 else [])
    except Exception:  # noqa: BLE001
        return []
    return []


def expand_queries(mode: str, geos: list[str], theme_label: str, cfg: dict) -> list[tuple[str, str]]:
    templates = cfg.get("templates", [])
    geo_terms = cfg.get("geo_terms", {})
    theme_terms = cfg.get("theme_terms", {})
    mode_word = "climate" if mode == "climate" else "tech"
    theme_word = theme_terms.get(theme_label, [theme_label])[0] if theme_label else ""
    out = []
    for geo in geos:
        gt = geo_terms.get(geo, geo)
        seeds = list(dict.fromkeys(cfg.get("seeds_common", []) + cfg.get(f"seeds_{geo}", [])))
        for seed in seeds:
            for t in templates:
                q = re.sub(r"\s+", " ", t.format(seed=seed, geo=gt, mode=mode_word,
                                                 theme=theme_word)).strip()
                out.append((q, geo))
    return out


def harvest_search(mode: str, geos: list[str], theme_label: str, budget: int,
                   per_query: int = 6) -> list[dict]:
    cfg = load_queries()
    if not search_provider():
        print("  ! --search needs a key: GOOGLE_API_KEY+GOOGLE_CSE_ID or BRAVE_API_KEY. Skipping.",
              file=sys.stderr)
        return []
    skip = tuple(cfg.get("skip_hosts", []))
    all_q = expand_queries(mode, geos, theme_label, cfg)
    random.shuffle(all_q)
    queries = all_q[:budget]
    print(f"  search ({search_provider()}): {len(queries)} of {len(all_q)} possible queries")
    seen_urls, dyn = set(), []
    for q, geo in queries:
        for url in search_urls(q, per_query):
            host = urlparse(url).netloc.lower()
            if not host or any(s in host for s in skip) or url in seen_urls:
                continue
            seen_urls.add(url)
            dyn.append({"name": f"search: {q[:44]}", "url": url, "mode": mode, "geo": geo})
        time.sleep(0.2)
    print(f"  search harvested {len(dyn)} source URLs")
    return dyn


# --------------------------------------------------------------------- database
def db_open() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS companies(
        key TEXT PRIMARY KEY, name TEXT, country TEXT, geo TEXT, sector TEXT, founder TEXT,
        signal TEXT, score INTEGER, best_score INTEGER, why_nonobvious TEXT, outreach TEXT,
        source TEXT, source_url TEXT, website TEXT, patents TEXT, traction TEXT,
        first_seen TEXT, last_seen TEXT, runs INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS runs(
        run_id TEXT, ts TEXT, mode TEXT, theme TEXT, engine TEXT, geos TEXT, shortlisted INTEGER)""")
    return c


def db_seen(c: sqlite3.Connection) -> set[str]:
    return {r["key"] for r in c.execute("SELECT key FROM companies")}


def db_upsert(c: sqlite3.Connection, cand: dict, ts: str) -> None:
    key = norm_name(cand["name"])
    if not key:
        return
    score = cand.get("_score", 0)
    row = c.execute("SELECT runs, best_score, first_seen FROM companies WHERE key=?", (key,)).fetchone()
    if row:
        runs, best, first = row["runs"] + 1, max(row["best_score"], score), row["first_seen"]
    else:
        runs, best, first = 1, score, ts
    c.execute("INSERT OR REPLACE INTO companies VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        key, cand.get("name", ""), cand.get("country", ""), cand.get("source_geo", ""),
        cand.get("sector", ""), cand.get("founder", ""), cand.get("signal", ""), score, best,
        cand.get("why_nonobvious", ""), cand.get("outreach", ""), cand.get("source", ""),
        cand.get("source_url", ""), cand.get("website", ""), cand.get("patents", ""),
        cand.get("traction_evidence", ""), first, ts, runs))


def db_record_run(c, run_id, ts, mode, theme, engine, geos, n):
    c.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)",
              (run_id, ts, mode, theme, engine, ",".join(geos), n))


def db_dump() -> None:
    if not DB_PATH.exists():
        print("no database yet — run deal_scout first.")
        return
    c = db_open()
    tot = c.execute("SELECT COUNT(*) n FROM companies").fetchone()["n"]
    print(f"deal_scout.db · {tot} companies · "
          f"{c.execute('SELECT COUNT(*) n FROM runs').fetchone()['n']} runs\n")
    print(f"{'best':>4}  {'seen':>4}  {'geo':<6} company")
    for r in c.execute("SELECT * FROM companies ORDER BY best_score DESC LIMIT 40"):
        print(f"{r['best_score']:>4}  {r['runs']:>4}  {r['geo']:<6} {r['name']}  — {r['signal']}")
    c.close()


# ----------------------------------------------------------------------- memory
def load_seen() -> set[str]:
    if not SEEN.exists():
        return set()
    keys = set()
    for ln in SEEN.read_text(encoding="utf-8").splitlines():
        try:
            keys.add(json.loads(ln)["key"])
        except Exception:  # noqa: BLE001
            pass
    return keys


def save_seen(cands: list[dict]) -> None:
    STATE.mkdir(exist_ok=True)
    with SEEN.open("a", encoding="utf-8") as f:
        for c in cands:
            f.write(json.dumps({"key": norm_name(c["name"]), "name": c["name"],
                                "first_seen": now_iso()}) + "\n")


# ------------------------------------------------------------- offline extraction
def _bad_name(label: str) -> bool:
    low = label.lower().strip()
    if low in STOP_NAME or len(label) < 2 or len(label) > 45:
        return True
    if not re.search(r"[A-Za-z]", label) or not label[0].isupper():
        return True
    if re.search(r"(?i)\b(read|learn|click|apply|sign|contact|share|download|subscribe|"
                 r"follow|more|here|website|visit|email|menu|policy|"
                 # non-company noun-phrases seen in verification loops
                 r"according|competition|challenge|award|awards|prize|programme|program|"
                 r"portal|summit|finalist|winner|cohort|report|overview)\b", low):
        return True
    toks = set(re.findall(r"[a-z]+", low))
    return bool(toks & STOP_TOKENS)


def _spacy_orgs(text: str) -> list[str]:
    try:
        import spacy
        nlp = getattr(_spacy_orgs, "_nlp", None) or spacy.load("en_core_web_sm")
        _spacy_orgs._nlp = nlp
        return [e.text.strip() for e in nlp(text[:100000]).ents if e.label_ == "ORG"]
    except Exception:  # noqa: BLE001
        return []


def _context(text: str, name: str) -> str:
    m = re.search(r"[^.!?]*\b" + re.escape(name) + r"\b[^.!?]*[.!?]", text)
    return m.group(0) if m else ""


def _enrich_fields(cand: dict, ctx: str) -> None:
    if not ctx:
        return
    m = re.search(r"(?i)(?:co-?founded by|founded by|founder[s]?[:,]?|led by)\s+"
                  r"([A-Z][a-z]+(?:\s+[A-Z][a-z.'-]+){0,2})", ctx)
    if not m:
        m = re.search(r"\b((?:Dr|Prof|Professor)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", ctx)
    if m and not any(w in m.group(1).lower() for w in FOUNDER_STOP):
        cand.setdefault("founder", m.group(1).strip())
    y = re.search(r"(?i)(?:founded|established|incorporated|launched)\D{0,14}(20[0-2]\d)", ctx)
    if y:
        cand.setdefault("founded_year", y.group(1))
    p = re.search(r"(?i)\b(patent(?:ed|s)?|proprietary|spin-?out|IP)\b", ctx)
    if p:
        cand.setdefault("patents", p.group(1))
    t = re.search(r"(?i)\b(pilot|first customer|enterprise customer|launched|deployed|"
                  r"commercial|grant|revenue|contract|A?\$\s?\d)", ctx)
    if t:
        cand.setdefault("traction_evidence", t.group(0))
    b = re.search(r"(?i)(?:backed by|raised .{0,30}?from|investors? include[s]?|led by)\s+"
                  r"([A-Z][\w&.,\- ]{2,50})", ctx)
    if b:
        cand.setdefault("backers_mentioned", b.group(1).strip())


def extract_offline(html: str, source: dict) -> list[dict]:
    text = detag(html)
    src_host = urlparse(source["url"]).netloc.lower()
    found: dict[str, dict] = {}

    def add(name: str, website: str = ""):
        name = re.sub(r"\s+", " ", name).strip(" .,-–—|")
        if ". " in name:  # drop a leading fragment captured from the previous sentence
            name = name.split(". ")[-1].strip()
        if _bad_name(name):
            return
        k = norm_name(name)
        if not k or k in found:
            if website and k in found and not found[k].get("website"):
                found[k]["website"] = website
            return
        found[k] = {"name": name, "website": website}

    # 1. anchors to external company domains (also yields website)
    for m in re.finditer(r'(?is)<a\s[^>]*href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>', html):
        href, label = m.group(1), detag(m.group(2))
        host = urlparse(href).netloc.lower()
        if not host or host == src_host or any(s in host for s in STOP_HOST):
            continue
        if 1 <= len(label.split()) <= 5 and not _bad_name(label):
            add(label, f"{urlparse(href).scheme}://{host}")

    # 2. "Name — description" / "Name, which builds/develops ..." list patterns
    for m in re.finditer(r"([A-Z][\w&.\-]*(?:\s+[A-Z0-9][\w&.\-]*){0,3})\s*[—–]\s+[a-z]", text):
        add(m.group(1))
    for m in re.finditer(r"\b([A-Z][\w&.\-]*(?:\s+[A-Z0-9][\w&.\-]*){0,3}),?\s+"
                         r"(?:which|a startup|develops|builds|makes|is developing|has developed)\b", text):
        add(m.group(1))

    # 3. optional spaCy ORG boost
    for org in _spacy_orgs(text):
        add(org)

    # enrich each with context + source-derived signal
    fam = source["name"].lower()
    signal = ("accelerator cohort" if any(w in fam for w in ("accelerator", "cohort", "startmate",
              "energylab", "antler")) else "grant" if "grant" in fam or "arena" in fam
              else "spinout" if any(w in fam for w in ("csiro", "spinout", "university"))
              else "competition" if any(w in fam for w in ("challenge", "competition", "prize"))
              else "portfolio/announcement")
    out = []
    for c in found.values():
        _enrich_fields(c, _context(text, c["name"]))
        c["signal"] = signal
        c["what"] = _context(text, c["name"])[:160]
        c["country"] = ""
        c["sector"] = c.get("what", "")
        c["source"] = source["name"]
        c["source_geo"] = source["geo"]
        c["source_url"] = source["url"]
        c["fetched_at"] = now_iso()
        out.append(c)
    return out


# ---------------------------------------------------------------- offline scoring
def score_offline(cands: list[dict], mode: str, geos: list[str]) -> list[dict]:
    """Transparent rules-based founder-first scoring — no model, no API."""
    for c in cands:
        blob = " ".join(str(c.get(k, "")) for k in
                        ("name", "what", "signal", "founder", "sector", "traction_evidence")).lower()

        founder = 30
        if c.get("founder"):
            founder += 25
        if any(k in blob for k in PEDIGREE_KW):
            founder += 25
        if c.get("patents"):
            founder += 20

        fit = 20
        fit += 30 if c.get("source_geo") in ("au_nz", "sea") else 20 if c.get("source_geo") == "india" else 0
        if mode == "climate" and any(k in blob for k in SECTOR_KW):
            fit += 30
        elif mode == "generalist":
            fit += 20
        yr = c.get("founded_year", "")
        if yr.isdigit() and int(yr) >= YEAR - 3:
            fit += 20

        sig = c.get("signal", "")
        nonobvious = {"grant": 82, "spinout": 82, "accelerator cohort": 78,
                      "competition": 70}.get(sig, 58)
        if c.get("backers_mentioned"):
            nonobvious -= 20

        traction = 20
        if c.get("traction_evidence"):
            traction += 30
        if "grant" in blob:
            traction += 20
        gh = c.get("github")
        if gh and (gh.get("stars", 0) >= 50 or (gh.get("commit_accel") or 0) >= 1.2):
            traction += 30
        if c.get("hiring"):
            traction += 15

        timing = 75 if mode == "climate" else 60
        if any(k in blob for k in HOT_KW):
            timing += 15

        sub = {"founder": min(founder, 100), "fit": min(fit, 100),
               "nonobvious": max(min(nonobvious, 100), 0), "traction": min(traction, 100),
               "timing": min(timing, 100)}
        c["_score"] = round(sum(sub[k] * w for k, w in WEIGHTS.items()))
        c["_sub"] = sub
        c["excluded_by_llm"] = False
        c["why_fit"] = f"{mode} thesis, geo={c.get('source_geo')}, signal={sig}"
        c["why_nonobvious"] = f"{sig}; " + ("has named backers" if c.get("backers_mentioned")
                                            else "no institutional round surfaced")
        c["outreach"] = "via " + c.get("source", "source") + " network"
    return cands


# --------------------------------------------------------------- signal enrichers
def github_momentum(name: str, website: str = "") -> dict | None:
    hdrs = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        hdrs["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    key = norm_name(name)
    domain = ""
    if website:
        domain = urlparse(website).netloc.replace("www.", "").split(".")[0].lower()
    try:
        q = requests.get("https://api.github.com/search/repositories",
                         params={"q": f"{name} in:name,description", "sort": "stars", "per_page": 3},
                         headers=hdrs, timeout=20)
        if q.status_code != 200 or not q.json().get("items"):
            return None
        repo = None
        for cand in q.json()["items"]:
            owner = norm_name(cand["full_name"].split("/")[0])
            repo_name = norm_name(cand.get("name") or "")
            desc = norm_name(cand.get("description") or "")
            home = urlparse(cand.get("homepage") or "").netloc.replace("www.", "").split(".")[0].lower()
            # Only attach a repo we can tie to the COMPANY's own account, not a namesake org or a
            # third party's repo that merely mentions the company. Two accepted signals:
            #  (a) the owner account IS the company (exact, distinctive >=5 chars) AND the repo name
            #      or its description references the company (kills same-named orgs, e.g. a namesake
            #      library whose owner collides with the company name);
            #  (b) the repo's declared homepage domain matches the company's own website.
            owner_is_company = len(key) >= 5 and owner == key and (key in repo_name or key in desc)
            home_matches = (bool(domain) and len(domain) > 3 and bool(home)
                            and (domain == home or domain in home or home in domain))
            if owner_is_company or home_matches:
                repo = cand
                break
        if repo is None:
            return None
        act = requests.get(f"{repo['url']}/stats/commit_activity", headers=hdrs, timeout=20)
        recent = prior = 0
        if act.status_code == 200 and isinstance(act.json(), list) and len(act.json()) >= 8:
            weeks = act.json()
            recent = sum(w["total"] for w in weeks[-4:])
            prior = sum(w["total"] for w in weeks[-8:-4]) or 1
        return {"repo": repo["full_name"], "stars": repo["stargazers_count"],
                "commits_4w": recent, "commit_accel": round(recent / prior, 1) if prior else None}
    except Exception:  # noqa: BLE001
        return None


def hiring_velocity(website: str) -> dict | None:
    if not website:
        return None
    base = website.rstrip("/")
    for path in ("/careers", "/jobs", "/careers/", "/company/careers"):
        html = fetch_url(base + path, timeout=15)
        if not html:
            continue
        text = detag(html)
        hits = len(re.findall(
            r"(?i)\b(engineer|manager|lead|scientist|designer|developer|analyst)\b", text))
        if hits:
            return {"careers_url": base + path, "role_mentions": hits}
    return None


def excluded(cand: dict, excl: dict[str, list[str]]) -> tuple[str, str] | None:
    name = (cand.get("name") or "").lower()
    backers = str(cand.get("backers_mentioned") or "").lower()
    for term in excl["portfolio"]:
        if re.search(r"\b" + re.escape(term) + r"\b", name):
            return ("portfolio", term)
    for term in excl["tier1"]:
        if re.search(r"\b" + re.escape(term) + r"\b", backers):
            return ("tier1-backer", term)
    return None


# ------------------------------------------------------------------ LLM (opt-in)
_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()
    return _client


def llm_json(prompt: str, max_tokens: int = 4000):
    resp = client().messages.create(
        model=MODEL, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    m = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    try:
        return json.loads(m.group(1)) if m else None
    except json.JSONDecodeError:
        return None


def extract_llm(html: str, source: dict) -> list[dict]:
    text = detag(html)
    chunks = [text[i:i + 16000] for i in range(0, min(len(text), 48000), 16000)] or [text]
    out: list[dict] = []
    for chunk in chunks:
        prompt = (
            "Extract EARLY-STAGE startup companies (not funds/universities/corporates). JSON array; "
            "each: {name, country, what, founder, sector, signal, founded_year, patents, "
            "traction_evidence, backers_mentioned, website}. Only companies clearly in the text.\n\n"
            f"Source: {source['name']} ({source['geo']}).\n\nPAGE:\n{chunk}")
        out.extend(llm_json(prompt) or [])
    for c in out:
        c.update({"source": source["name"], "source_geo": source["geo"],
                  "source_url": source["url"], "fetched_at": now_iso()})
    return out


def score_llm(cands: list[dict], thesis: str, chunk: int = 20) -> list[dict]:
    for i in range(0, len(cands), chunk):
        grp = cands[i:i + chunk]
        payload = [{k: c.get(k, "") for k in ("name", "country", "what", "founder", "sector",
                    "signal", "founded_year", "patents", "traction_evidence", "backers_mentioned",
                    "github", "hiring")} for c in grp]
        schema = ("Return a JSON array: {name, scores:{founder,fit,nonobvious,traction,timing}, "
                  "excluded, why_fit, why_nonobvious, outreach}.")
        prompt = (
            "Founder-first venture analyst. Score each 0-100 on founder, fit, nonobvious, "
            "traction, timing. Set excluded=true if already tier-1 funded / past under-the-radar. "
            "Give why_fit, why_nonobvious, outreach. " + schema
            + "\n\nTHESIS:\n" + thesis
            + "\n\nCOMPANIES:\n" + json.dumps(payload, ensure_ascii=False))
        scored = llm_json(prompt, 8000) or []
        by = {s.get("name", "").lower(): s for s in scored}
        for c in grp:
            s = by.get(c["name"].lower(), {})
            sub = s.get("scores", {})
            c["_score"] = round(sum(sub.get(k, 0) * w for k, w in WEIGHTS.items()))
            c["excluded_by_llm"] = bool(s.get("excluded"))
            c["why_fit"] = s.get("why_fit", "")
            c["why_nonobvious"] = s.get("why_nonobvious", "")
            c["outreach"] = s.get("outreach", "")
    return cands


# ------------------------------------------------------------------------ output
def write_outputs(kept: list[dict], mode: str, funnel: str, engine: str):
    md = HERE / "deal-scout-shortlist.md"
    cols = ["Rank", "Score", "New", "Company", "Geo", "Founded", "Founder", "Signal",
            "GitHub", "Hiring", "Why non-obvious", "Outreach", "Source"]
    lines = [f"# deal-scout shortlist: {mode} mode · {engine} · {now_iso()}", "", funnel, "",
             "| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for i, c in enumerate(kept, 1):
        gh = f"{c['github']['repo']} ({c['github']['stars']}★,{c['github'].get('commit_accel') or '?'}x)" if c.get("github") else ""
        hr = f"{c['hiring']['role_mentions']} roles" if c.get("hiring") else ""
        row = [i, c["_score"], "NEW" if c.get("is_new") else "", c["name"], c.get("source_geo", ""),
               c.get("founded_year", ""), c.get("founder", ""), c.get("signal", ""), gh, hr,
               c.get("why_nonobvious", ""), c.get("outreach", ""), c.get("source", "")]
        lines.append("| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |")
    md.write_text("\n".join(lines), encoding="utf-8")

    csv_path = HERE / "deal-scout-shortlist.csv"
    extra = ["What", "Patents", "Traction", "Backers", "Website", "Source URL", "Fetched", "Subscores"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols + extra)
        for i, c in enumerate(kept, 1):
            gh = c["github"]["repo"] if c.get("github") else ""
            hr = c["hiring"]["role_mentions"] if c.get("hiring") else ""
            w.writerow([i, c["_score"], "new" if c.get("is_new") else "returning", c["name"],
                        c.get("source_geo", ""), c.get("founded_year", ""), c.get("founder", ""),
                        c.get("signal", ""), gh, hr, c.get("why_nonobvious", ""),
                        c.get("outreach", ""), c.get("source", ""), c.get("what", ""),
                        c.get("patents", ""), c.get("traction_evidence", ""),
                        c.get("backers_mentioned", ""), c.get("website", ""),
                        c.get("source_url", ""), c.get("fetched_at", ""),
                        json.dumps(c.get("_sub", {}))])
    print(f"\nWrote {md.name} and {csv_path.name}")


# -------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="deal-scout: self-working APAC startup sourcing")
    ap.add_argument("--climate", action="store_true")
    ap.add_argument("--generalist", action="store_true")
    ap.add_argument("--geo", default="au_nz,sea,india")
    ap.add_argument("--theme", default="", help="narrow to one thesis slice (e.g. green-hydrogen, "
                    "critical-minerals) or free-text keywords; see themes.yaml")
    ap.add_argument("--search", action="store_true",
                    help="10x sources via Google/Brave search (needs GOOGLE_API_KEY+GOOGLE_CSE_ID or BRAVE_API_KEY)")
    ap.add_argument("--max-searches", type=int, default=40, help="search query budget (free-tier friendly)")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--min", type=int, default=50)
    ap.add_argument("--offline", action="store_true", help="free/no-API fallback (weaker judgment); default uses the Claude API")
    ap.add_argument("--demo", action="store_true", help="zero-setup demo: run the full pipeline offline on bundled sample pages (no API key, no network)")
    ap.add_argument("--dry-run", action="store_true", help="fetch only")
    ap.add_argument("--no-github", action="store_true")
    ap.add_argument("--no-hiring", action="store_true")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--no-db", action="store_true", help="don't persist to the SQLite database")
    ap.add_argument("--db-dump", action="store_true", help="print the accumulated database and exit")
    args = ap.parse_args()

    if args.db_dump:
        db_dump()
        return

    if args.demo:  # zero-setup: fully offline over bundled fixtures, no key, no network
        args.offline = args.no_db = args.no_github = args.no_hiring = True
        print("deal-scout --demo · offline engine · bundled sample pages · no API key, no network\n")

    mode = "generalist" if args.generalist else "climate"
    geos = [g.strip() for g in args.geo.split(",")]
    engine = "offline" if args.offline else "llm"
    theme_label, theme_kws = resolve_theme(args.theme)
    excl = load_exclusions()
    sources = load_fixtures() if args.demo else load_sources(mode, geos)
    if args.search and not args.demo:
        have = {s["url"] for s in sources}
        for d in harvest_search(mode, geos, theme_label, args.max_searches):
            if d["url"] not in have:
                have.add(d["url"])
                sources.append(d)
    use_db = not args.no_db
    conn = db_open() if use_db else None
    seen_before = db_seen(conn) if use_db else load_seen()
    print(f"deal-scout · {mode}{'/' + theme_label if theme_label else ''} · {engine} · "
          f"geos={geos} · {len(sources)} sources · {len(seen_before)} in db")

    if engine == "llm" and not args.dry_run:
        try:  # free auth ping — validates creds before any paid work / traceback
            client().messages.count_tokens(
                model=MODEL, messages=[{"role": "user", "content": "ping"}])
        except Exception as e:  # noqa: BLE001
            sys.exit(
                "\nLLM engine needs Claude API creds (ANTHROPIC_API_KEY, or `ant auth login`).\n"
                f"  {e.__class__.__name__}: {str(e)[:110]}\n"
                f"  Fix:  export ANTHROPIC_API_KEY=sk-ant-...   (get one at console.anthropic.com)\n"
                f"  Or run free now:  python deal_scout.py --{mode} --offline")

    cands: list[dict] = []
    for s in sources:
        print(f"- {s['name']}")
        if s.get("_path"):  # --demo: bundled fixture, read from disk (no network)
            html = Path(s["_path"]).read_text(encoding="utf-8", errors="ignore")
        else:
            html = fetch_url(s["url"], use_cache=not args.no_cache)
        if not html:
            continue
        if args.dry_run:
            print(f"    fetched {len(html)} chars")
            continue
        got = extract_offline(html, s) if args.offline else extract_llm(html, s)
        print(f"    extracted {len(got)}")
        cands.extend(got)

    if args.dry_run:
        print(f"\nDry run: {len(sources)} sources reachable-checked.")
        return

    # dedupe
    keys, deduped = set(), []
    for c in cands:
        k = norm_name(c.get("name", ""))
        if k and k not in keys:
            keys.add(k)
            deduped.append(c)

    # exclusion
    survivors, dropped = [], []
    for c in deduped:
        hit = excluded(c, excl)
        (dropped if hit else survivors).append(c)

    # theme filter (optional) — narrow a broad mode to one thesis slice
    off_theme = 0
    if theme_kws:
        on = []
        for c in survivors:
            blob = " ".join(str(c.get(k, "")) for k in ("name", "what", "sector")).lower()
            if any(k in blob for k in theme_kws):
                on.append(c)
        off_theme = len(survivors) - len(on)
        survivors = on
        print(f"  theme '{theme_label}': kept {len(survivors)} on-theme, dropped {off_theme}")

    # enrich
    for c in survivors:
        if not args.no_github:
            gh = github_momentum(c["name"], c.get("website", ""))
            if gh:
                c["github"] = gh
        if not args.no_hiring and c.get("website"):
            hv = hiring_velocity(c["website"])
            if hv:
                c["hiring"] = hv

    # score
    if args.offline:
        score_offline(survivors, mode, geos)
    else:
        thesis = (HERE / "references" / "thesis_example.md").read_text(encoding="utf-8")[:4000]
        if theme_label:
            thesis = f"FOCUS THEME: {theme_label} (prioritise: {', '.join(theme_kws)}).\n" + thesis
        score_llm(survivors, thesis)
    survivors = [c for c in survivors if not c.get("excluded_by_llm")]

    # rank + mark new
    survivors.sort(key=lambda c: c.get("_score", 0), reverse=True)
    kept = [c for c in survivors if c.get("_score", 0) >= args.min][:args.n]
    for c in kept:
        c["is_new"] = norm_name(c["name"]) not in seen_before

    new_count = sum(1 for c in kept if c.get("is_new"))
    theme_bit = f" -> {off_theme} off-theme" if theme_kws else ""
    funnel = (f"_Funnel{' · theme=' + theme_label if theme_label else ''}: {len(cands)} raw -> "
              f"{len(deduped)} deduped -> {len(dropped)} excluded{theme_bit} -> {len(kept)} "
              f"shortlisted (>= {args.min}); {new_count} new since last run._")
    print("\n" + funnel)
    write_outputs(kept, mode, funnel, engine)
    if use_db:
        ts = now_iso()
        for c in kept:
            db_upsert(conn, c, ts)
        db_record_run(conn, uuid.uuid4().hex[:8], ts, mode, theme_label, engine, geos, len(kept))
        conn.commit()
        total = conn.execute("SELECT COUNT(*) n FROM companies").fetchone()["n"]
        conn.close()
        print(f"DB: {DB_PATH.name} now holds {total} companies (this run added/updated {len(kept)}). "
              f"View: python deal_scout.py --db-dump")
    else:
        save_seen(kept)  # legacy jsonl memory when DB disabled


if __name__ == "__main__":
    main()

