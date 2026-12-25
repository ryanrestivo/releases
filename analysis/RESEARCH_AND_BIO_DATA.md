# NYT hiring pipelines — the research, and what our own bio data shows

This PR does two things, in the order Ryan asked for them:

1. **Summarizes the published research** on where New York Times staffers come
   from (school + prior employers), grounded in the two sources Ryan linked —
   not in the AI summary that seeded the request.
2. **Analyzes our own bio data** — the gitignored `NYTHiring` people dump — and
   breaks it down by school and by past outlet, as aggregate CSVs.

Everything in the committed CSVs is a **count of people per school / per
employer**. There is no per-person row anywhere in this PR: this repo is
public and the dump carries real journalists' PII (names, ~3,800 email
addresses, colleges, hometowns). The raw dump stays gitignored; only group
levels are committed — the same class of number Nieman Lab published.

---

## 1. The research (what the sources actually say)

### Nieman Lab — "Is The New York Times' newsroom just a bunch of Ivy
### Leaguers? (Kinda, sorta.)" (Joshua Benton, Feb 28 2024)

Method: read all **460** expanded byline bios, pulled every college mention
(**331** listed at least one alma mater), then chased LinkedIn / personal
sites / book jackets until accurate university info was found for **all but 11
of the 460**. US undergrad only (non-US stripped; transfers counted): **393**
known undergraduate alma maters.

- **Ivy League: 107 of 393 = 27.2%** ("more than a quarter are literal Ivy
  Leaguers"; roughly three-quarters are *not*). Top feeders: **Yale 26,
  Columbia 21** (incl. 5 Barnard), **Harvard 20**, then Brown / Cornell /
  Princeton 10 each, Penn 8, Dartmouth 2. Six of the eight most-common schools
  are Ivy; the two non-Ivies are **Northwestern and UC Berkeley**.
- **Ivy Plus** (Benton's definition: other privates in the top 25 of U.S. News
  national-universities rankings): another **51 of 393 = ~13%** — Northwestern
  14, Georgetown 8, Stanford 8, Duke 7, UChicago 5, Emory 4, Notre Dame 2, MIT
  1, Vanderbilt 1, Washington University 1.
- **Public flagships** (state flagships + some "Public Ivies"): another
  **100 of 393 = 25.4%** — UC Berkeley 13, UNC 7, Michigan 6, Texas 6, Penn
  State 4, Maryland 4, Missouri 4, Virginia 4, Wisconsin 4, William & Mary 3,
  … The three groups together are ~two-thirds of all alma maters, while
  accounting for <10% of national college enrollment.
- **Graduate degrees are rarer than expected:** of 451 staffers with ≥1 alma
  mater, only **175 (~39%)** listed any graduate education; almost all
  master's, only 16 doctoral/professional. Among the 165 master's, **Columbia
  is the clear No. 1 with 61 — more than a third of the total** (NYU 15, UC
  Berkeley 9, Oxford 7, LSE 5, Northwestern 5, …).
- HBCUs: 6 staffers (Howard 2, Florida A&M 2, Grambling State 1, Fort Valley
  State 1).
- Context: Theodore Kim's (then director of newsroom fellowships) 2019
  "most productive candidates" list — Best: **Columbia, Northwestern, UC
  Berkeley, Yale** — "lines up pretty well with who the Times actually hires."

### The Intercept — "Graduates of Elite Universities Dominate the New York
### Times and Wall Street Journal, Study Finds" (Zaid Jilani, May 6 2018)

Reporting on a **Journal of Expertise** study by **Jonathan Wai** (research
fellow, Geisinger Health System) and **Kaja Perina** (editor-in-chief,
*Psychology Today*): a sample of **1,979 employees** at the NYT and WSJ during
2016, pulled from LinkedIn profiles, using school selectivity as a proxy for
cognitive ability.

- **~44% of Times employees** attended elite schools (≈50% of WSJ). Among
  **staff writers**: almost **52% at the Times**, 54% at the WSJ.
- The top 1% of cognitive ability is overrepresented **~50-to-1**.
- **~20% of all employees, 28% of editors/writers** attended Ivy League
  schools.
- "Elite" = the 29 U.S. universities with the highest median combined SAT +
  the top 12 law/business schools + top foreign schools (QS rankings).
- Benchmarks from the same study: House members 20.6%, federal judges 40.9%,
  Fortune 500 CEOs 41.0%, **Senators 41.0%**, **NYT editors/writers 43.9%**,
  WSJ editors/writers 49.8%, New Republic editors/writers 64.2%.
- Smaller outlets skew higher: New Republic 64.2% of 91 editorial staffers
  (2014); The Intercept itself 33% of 49.

### Audit of the seeded AI summary — what holds, what doesn't

The request seeded an AI-generated summary. Checked line-by-line against the
two sources above:

| Claim | Verdict |
|---|---|
| ~27% Ivy undergrad, led by Yale/Columbia/Harvard | **Supported** (27.2%; Yale 26, Columbia 21, Harvard 20) |
| ~25% from top public flagships, led by UC Berkeley | **Supported** (25.4%; Berkeley 13) |
| ~13% "Ivy Plus" like Northwestern, Stanford, **and NYU** | **Partly wrong** — 13% Ivy Plus is right, but **NYU is not in the article's Ivy Plus list** (it's counted separately as a "larger private campus") |
| ~39% with graduate degrees; Columbia J-School the single largest feeder "by a wide margin" | **Supported** (175/451 ≈ 39%; Columbia 61, "more than a third") |
| Wai & Perina, *Journal of Expertise*, ~2,000 employees, NYT + WSJ | **Supported** (1,979) — but the article does **not** give the study's full title, and does **not** call them "psychologists" (Wai: Geisinger research fellow; Perina: *Psychology Today* editor) |
| ~44% of Times staffers / ~52% of writers attended elite schools, above Senators & Fortune 500 CEOs | **Supported** (44% / ~52%; Senators 41%, CEOs 41%) |
| AAJA VOICES: 75% of interns from the top 13% most-selective universities | **Not in either source.** Unverified — not repeated as fact here |
| Tow Center / Reuters Institute: Times recruits mid-career from metro papers, wires, digital-native outlets | **Not in either source.** Unverified as attributed (though our own bio data is *consistent* with the outlet list — see §2) |
| Tech-to-media pipeline: product/UX/data hires from Google, Meta, Spotify | **Not in either source.** Unverified |

The two linked articles are about **education** (alma maters + elite-school
concentration). Neither covers internship audits, career-mobility/network
analysis, or tech hiring — so those three summary sections are flagged, not
carried forward.

---

## 2. Our own bio data — what the dump shows

Source: `automation/NYTHiring.people.json` (gitignored; one doc per
release-per-person, extracted from NYT press releases by the
`nythiring_pipeline` harness). De-duplicated to **1,778 distinct people**
from 2,331 docs (a hire announced in two releases counts once; the
most-populated doc per person is kept).

- **674** people have a known undergraduate college (10 placeholder rows
  excluded); **363** a known graduate college (29 placeholders excluded);
  **1,246** have at least one prior (non-NYT) employer (1,205 NYT-internal
  work-experience rows excluded — those are the current employer, not a "past
  outlet").

### Undergraduate schools — top feeders (full list: `nyt_hiring_undergrad_colleges.csv`)

Yale 28 · Harvard 22 · New York University 20 · Columbia University 18 · UC
Berkeley 17 · Northwestern 16 · University of Pennsylvania 14 · Brown 12 ·
Cornell 12 · UT Austin 11 · Maryland 10 · UChicago 9 · Virginia 9 · Boston
University 8 · Duke 8. (286 distinct schools.)

**Ivy League concentration (token-match approximation, method below): 130 of
674 = 19.3%** — Yale 30, Harvard 25, Columbia 20, Penn 15, Brown 14, Cornell
13, Princeton 8, Dartmouth 5.

### Graduate schools — Columbia is king again (full list: `nyt_hiring_grad_colleges.csv`)

**Columbia University is the single largest graduate feeder by a wide
margin — 82 of 363 in the cleaned CSV** (the main spellings folded; see
"Data cleaning" in §4), independently confirming Nieman's finding from a
different dataset. Counting **every** Columbia-related spelling — including
the long tail the CSV keeps separate — it is **106 of 363 = 29.2%**. Then:
NYU 12, UC Berkeley 11, University of Oxford 9, Northwestern 6, American
University 5, LSE 5, Stanford 5. (186 distinct schools after the fold. The
long-tail Columbia spellings — "Columbia Graduate School of Journalism",
"Columbia University's Graduate School of Journalism", two composites that
join Columbia to a second school — are kept separate, not force-folded.)

### Prior outlets — where they came from (full list: `nyt_hiring_prior_employers.csv`)

Washington Post 182 · Wall Street Journal 127 · Boston Globe 52 · Associated
Press 40 · Los Angeles Times 40 · Reuters 38 · New York magazine 34 · The
Atlantic 34 · Bloomberg 33 · Guardian 29 · CNN 27 · Politico 27 · BuzzFeed
News 22 · The New Yorker 21 · NPR 20. (1,577 distinct employers.)

This is the empirical shape behind the summary's unverified "career
mobility" claim: the prior-employer list is exactly metro papers (WaPo, Globe,
LA Times), wires (AP, Reuters), and digital-native outlets (BuzzFeed News,
Vox, Quartz) — consistent with the claim, though the claim's attribution to
Tow Center / Reuters Institute researchers is not in the sources we read.

### When the past employers are important (full list: `nyt_hiring_past_employer_timing.csv`)

The work-experience date fields are messy (word-based ranges, "Not
specified"), so this is a **best-effort, low-coverage signal**: of 3,340
past-employer (non-NYT) rows, only **227 (7%) yield a 4-digit year**. Those
227 span 38 years and cluster hard in the recent past — **2019 is the peak
(42)**, then 2015 (24), 2018 (17), 2014 (15), 2016 (14), 2017 (13); 2008–2023
dominates and the pre-2000 years are sparse (1–3 each). Read honestly: where
the dates *do* resolve, past-employer stints are a **2010s–early-2020s**
phenomenon — mid-career hires leaving metro papers / wires / digital outlets
in that window, not people whose last job was decades ago. The 7% coverage
makes the shape indicative, not a census; it is reported as a signal, and the
coverage is stated wherever the number is used.

### Comparison to the research — honest about the differences

- **Both datasets agree** on the two headline shapes: elite schools dominate
  the feeder list, and **Columbia is the runaway No. 1 graduate feeder**.
- Our undergrad Ivy share (**19.3%**) is *lower* than Nieman's (**27.2%**).
  That is not a contradiction — the populations differ: Nieman read 460
  *expanded byline bios* (disproportionately reporters), while ours is every
  person announced in a press release (1,778), which includes more
  non-newsroom and regional hires. The two numbers are not directly
  comparable; both are reported as-is.

---

## 3. The committed CSVs (and why they are aggregates only)

| File | Columns | Rows |
|---|---|---|
| `analysis/nyt_hiring_undergrad_colleges.csv` | name, count | 286 |
| `analysis/nyt_hiring_grad_colleges.csv` | name, count | 186 |
| `analysis/nyt_hiring_prior_employers.csv` | name, count | 1,577 |
| `analysis/nyt_hiring_past_employer_timing.csv` | year, count | 38 |

Every row is a count — `school/employer, number-of-people` for the three
breakdown CSVs, `year, number-of-stints` for the timing CSV. Reproduce with:

```
python3 analysis/build_hiring_pipelines.py [PEOPLE_DUMP] [OUT_DIR]
```

(stdlib only, no network, no credentials; defaults to the local gitignored
dump.)

**PII constraint, stated plainly:** the dump holds real journalists' names,
emails, colleges and hometowns, and this repo is public. A per-person
"name → college → prior employer" CSV would be a live PII leak, so it is not
built and not committed. Group-level counts are the same class of number
Nieman Lab published and are safe to commit. If a per-person view is wanted,
it belongs in a private artifact, not this repo.

---

## 4. Method, limitations, honest gaps

- **De-dup key** is a normalized person-name; same-name people and spelling
  drift can merge or split (same limitation as the pipeline's
  backfill-biodata). Counts are per person, not per doc.
- **College strings are trimmed, then run through a documented, conservative,
  EXACT-MATCH canonicalisation map** (the builder's `SCHOOL_CANON`): the main
  Columbia spellings fold to "Columbia University", "Oxford University" to
  "University of Oxford". Exact-match only — a "Columbia College Chicago",
  "University of British Columbia", or "University of Missouri-Columbia" is a
  *different institution* and is correctly NOT folded, and composite strings
  that join two schools ("Oxford, Harvard") are left as extracted. The
  long-tail Columbia spellings (18 rows) stay separate rather than be
  force-folded. Placeholders ("Not specified", "N/A", …) are excluded from the
  school CSVs and their counts reported by the script. Near-duplicate
  *employers* are **not** merged (Bloomberg / Bloomberg News, BuzzFeed /
  BuzzFeed News stay separate) — that is a corporate-structure judgment,
  named for Ryan, not forced here.
- **Past-employer timing is a low-coverage best-effort signal** (7% of
  past-employer rows yield a year; the date fields are messy word-based
  ranges). It is reported as a signal, not a census, and the coverage is
  stated wherever the number is used.
- **Ivy concentration** uses a documented token match over the undergrad
  strings (Yale, Harvard, Cornell, Princeton, Brown University, Dartmouth,
  Columbia, University of Pennsylvania); "Penn State" correctly does not
  match. It is an approximation, labelled as such.
- **Employer "past outlet"** = any work-experience company whose name does
  not contain "New York Times". Non-outlet entries that are not NYT (e.g.
  "Freelance") are kept as extracted and named here rather than silently
  dropped.
- **The seeded AI summary's** internship / career-mobility / tech-hiring
  sections are **not** in the two sources and are flagged in §1, not carried
  forward as fact.
- Out of scope: the biodata dump (same fields, heterogeneous shapes) — the
  people dump is the cleaner source for colleges and employers; the
  announcements collection; any live API reads (this is a local, offline
  analysis).