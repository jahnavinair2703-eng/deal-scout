<!-- Committed sample output. Regenerate any time with:  python deal_scout.py --demo  -->
# Sample output

A real run of `python deal_scout.py --demo`: the full pipeline (extract, dedupe, exclude, score,
rank) over two bundled sample pages, offline, with no API key and no network. The two
tier-1-backed companies on the pages (one backed by SoftBank, one by Sequoia and Accel) are
dropped by the exclusion filter before scoring, which is why the funnel reads 12, then 2 excluded,
then 10. Companies, people and figures in the sample pages are fictional.

# deal-scout shortlist: climate mode · offline · (sample run)

_Funnel: 12 raw -> 12 deduped -> 2 excluded -> 10 shortlisted (>= 50); 10 new since last run._

| Rank | Score | New | Company | Geo | Founded | Founder | Signal | GitHub | Hiring | Why non-obvious | Outreach | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 91 | NEW | Pumalaya Hydrogen | sea | 2024 | Dr Nguyen Thanh | grant |  |  | grant; no institutional round surfaced | via Clean Energy Innovation Grant - 2026 Awardees network | Clean Energy Innovation Grant - 2026 Awardees |
| 2 | 91 | NEW | Terrafil | sea | 2025 | Professor Mei Lin | grant |  |  | grant; no institutional round surfaced | via Clean Energy Innovation Grant - 2026 Awardees network | Clean Energy Innovation Grant - 2026 Awardees |
| 3 | 88 | NEW | Helios Grid | au_nz | 2024 | Dr Anika Rao | accelerator cohort |  |  | accelerator cohort; no institutional round surfaced | via GreenLoop Climate Accelerator - 2026 Cohort network | GreenLoop Climate Accelerator - 2026 Cohort |
| 4 | 84 | NEW | Suryavolt | sea | 2025 | Dr Rohan Mehta | grant |  |  | grant; no institutional round surfaced | via Clean Energy Innovation Grant - 2026 Awardees network | Clean Energy Innovation Grant - 2026 Awardees |
| 5 | 84 | NEW | Rantau Reef | sea | 2025 | Siti Rahman | grant |  |  | grant; no institutional round surfaced | via Clean Energy Innovation Grant - 2026 Awardees network | Clean Energy Innovation Grant - 2026 Awardees |
| 6 | 84 | NEW | Bayani Power | sea | 2024 | Carlos Reyes | grant |  |  | grant; no institutional round surfaced | via Clean Energy Innovation Grant - 2026 Awardees network | Clean Energy Innovation Grant - 2026 Awardees |
| 7 | 83 | NEW | Kelpline | au_nz | 2025 | Dr Sarah Quinn | accelerator cohort |  |  | accelerator cohort; no institutional round surfaced | via GreenLoop Climate Accelerator - 2026 Cohort network | GreenLoop Climate Accelerator - 2026 Cohort |
| 8 | 81 | NEW | Fernic Materials | au_nz | 2025 | Professor Liam Chen | accelerator cohort |  |  | accelerator cohort; no institutional round surfaced | via GreenLoop Climate Accelerator - 2026 Cohort network | GreenLoop Climate Accelerator - 2026 Cohort |
| 9 | 81 | NEW | Tanglewood Soil | au_nz | 2024 | Priya Nair | accelerator cohort |  |  | accelerator cohort; no institutional round surfaced | via GreenLoop Climate Accelerator - 2026 Cohort network | GreenLoop Climate Accelerator - 2026 Cohort |
| 10 | 68 | NEW | Emberwatch | au_nz | 2024 | Dr Tom Fraser | accelerator cohort |  |  | accelerator cohort; no institutional round surfaced | via GreenLoop Climate Accelerator - 2026 Cohort network | GreenLoop Climate Accelerator - 2026 Cohort |