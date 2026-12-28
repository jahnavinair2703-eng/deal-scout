"""Tests for deal-scout's deterministic core.

These cover the parts that must behave the same on every run, independent of any model or
network: the weighted score, name normalisation, the junk-name filter, the word-boundary
exclusion matching, offline extraction (including the cross-sentence name-bleed fix), and the
bundled demo fixtures. Run:  pytest -q
"""
import deal_scout as ds
import scorer


# --- scoring ---------------------------------------------------------------
def test_weighted_score_bounds():
    assert scorer.weighted({k: 100 for k in ds.WEIGHTS}) == 100
    assert scorer.weighted({k: 0 for k in ds.WEIGHTS}) == 0
    assert ds.WEIGHTS and round(sum(ds.WEIGHTS.values()), 6) == 1.0


def test_weighted_is_a_true_weighted_sum():
    scores = {"founder": 80, "fit": 60, "nonobvious": 40, "traction": 20, "timing": 0}
    expected = round(80 * .35 + 60 * .25 + 40 * .20 + 20 * .15 + 0 * .05)
    assert scorer.weighted(scores) == expected


# --- name normalisation ----------------------------------------------------
def test_norm_name():
    assert ds.norm_name("Helios Grid!") == "heliosgrid"
    assert ds.norm_name("  A.P. Møller  ") == "apmller"
    assert ds.norm_name("") == ""


# --- junk-name filter ------------------------------------------------------
def test_bad_name_rejects_noise_and_orgs():
    for junk in ("Read more", "Learn More", "Southeast Asia", "Singapore",
                 "Startmate", "About Us", "x"):
        assert ds._bad_name(junk), junk


def test_bad_name_accepts_real_company():
    assert not ds._bad_name("Helios Grid")
    assert not ds._bad_name("Pumalaya Hydrogen")


# --- exclusion matching (word-boundary) ------------------------------------
def test_exclusion_tier1_matches_backer():
    excl = {"portfolio": [], "tier1": ["accel", "sequoia"]}
    assert ds.excluded({"backers_mentioned": "seed round backed by Accel"}, excl) == ("tier1-backer", "accel")


def test_exclusion_word_boundary_does_not_overmatch():
    # 'accel' must NOT fire on 'accelerator' — the classic bug this guards.
    excl = {"portfolio": [], "tier1": ["accel"]}
    assert ds.excluded({"backers_mentioned": "graduated from an accelerator"}, excl) is None


def test_exclusion_portfolio_matches_name():
    excl = {"portfolio": ["foobar"], "tier1": []}
    assert ds.excluded({"name": "FooBar Labs", "backers_mentioned": ""}, excl) == ("portfolio", "foobar")


# --- offline extraction ----------------------------------------------------
SRC = {"name": "Demo Accelerator Cohort", "geo": "au_nz", "url": "http://example.com/x"}


def test_extract_offline_finds_company_and_founder():
    html = ("<p>Our teams span Australia and New Zealand. "
            "Helios Grid \u2014 builds grid-scale thermal storage, founded by Dr Anika Rao, "
            "a former CSIRO researcher, established in 2024.</p>")
    got = ds.extract_offline(html, SRC)
    names = [c["name"] for c in got]
    assert "Helios Grid" in names
    hg = next(c for c in got if c["name"] == "Helios Grid")
    assert hg.get("founder") == "Dr Anika Rao"
    assert hg.get("founded_year") == "2024"


def test_extract_offline_no_cross_sentence_bleed():
    # The name must not absorb "New Zealand." from the previous sentence.
    html = ("<p>across Australia and New Zealand. "
            "Helios Grid \u2014 builds batteries for remote sites.</p>")
    names = [c["name"] for c in ds.extract_offline(html, SRC)]
    assert "Helios Grid" in names
    assert not any("New Zealand" in n for n in names)


def test_score_offline_in_range():
    cand = {"name": "Helios Grid", "founder": "Dr Anika Rao", "signal": "grant",
            "what": "grid storage battery", "sector": "storage", "source_geo": "au_nz",
            "founded_year": "2024", "traction_evidence": "paid pilot"}
    ds.score_offline([cand], "climate", ["au_nz"])
    assert 0 <= cand["_score"] <= 100
    assert set(cand["_sub"]) == set(ds.WEIGHTS)


# --- bundled demo fixtures -------------------------------------------------
def test_demo_fixtures_present():
    srcs = ds.load_fixtures()
    assert len(srcs) >= 2
    for s in srcs:
        assert s["_path"].exists(), s["_path"]
