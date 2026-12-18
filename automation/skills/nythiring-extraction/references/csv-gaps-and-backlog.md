# CSV data flow, backlog verification, and date-coverage audits

## The two CSVs (who writes what)
`main.py` (the scraper) rewrites BOTH tracked CSVs on every run:
- `nyt_urls_with_paragraphs.csv` — raw accumulation: `concat([existing, scraped])`
  then full-row `drop_duplicates()`, sorted by `datePublished` desc.
- `nyt_urls_with_paragraphs_removed_duplicates.csv` — the pipeline's actual input
  (`CSV_SOURCE`): raw sorted by `dateModified` desc, then
  `drop_duplicates(subset='storyTitle', keep='first')`.

Consequences:
- The dedup key is **storyTitle, not url** — two different urls with the same
  title collapse to one row, and the pipeline therefore never sees the dropped
  one. This is a proven LOSS mechanism, not benign dedup: NYT reuses generic
  titles for different releases (e.g. "New Hires in Video" exists as -2…-7 for
  different hires; "New Hire in Newsroom Operations" ×3), and `keep='first'`
  by dateModified keeps only the newest — the rest are real staff announcements
  whose people are missing from the people dump. Classify title-dupes per the
  ladder below; the durable fix is deduping by `url`, not `storyTitle`.
- A run can change the raw CSV (timestamp/reorder churn) while the deduped CSV
  stays byte-identical. "CSV changed" ≠ "new releases".
- Both CSVs are tracked and committable (unlike the PII dumps).

## The scraper's printed count is NOT a backlog signal
`get_new_page()` prints "N new press releases on this run!" where N = articles
found on page one of the announcements page — most are already in the CSV and
get removed by `drop_duplicates` seconds later. Never infer "there is new work"
or "the scrape found X new releases" from that number; measure the actual
delta (checks below).

## Before concluding "nothing to run" — the verification ladder
`new` reporting `0 new` is necessary but not sufficient. Run all three:
1. Pipeline check: `python3 automation/nythiring_pipeline.py new`.
2. Stale-input check: regenerate the deduped CSV **in memory** using main.py's
   exact logic (sort by `dateModified` desc, keep first per `storyTitle`) from
   the current raw CSV, and diff its url set against (a) the tracked deduped
   CSV and (b) the dump's urls. If (a) differs, the tracked deduped CSV is
   stale and is hiding releases — regenerate it (it is a tracked file; commit
   the change). If (b) shows urls not in the dump, those are candidates.
3. Raw-vs-dump diff: unique urls in the raw CSV minus unique urls in
   `NYTHiring.releases.json`. Classify every extra url before dismissing it:
   - **Error-page scrape**: empty `storyTitle` AND empty `datePublished` AND
     `fullText` contains a cache error (e.g. "Service Unavailable" / Varnish
     boilerplate) → the scraper saved an HTTP error page, there is no release
     content to extract. Never feed these to extraction; they can be cleaned
     out of the raw CSV on request.
   - **Title-duplicate — MUST be split, never blanket-skipped**: its
     `storyTitle` matches a kept release, but that means either (a) a true
     re-scrape of the SAME release (harmless to drop) or (b) a GENUINELY
     DISTINCT release that reused a generic title (real loss). Tell them
     apart: a `-N` slug variant, a different `datePublished`, or different
     release content ⇒ distinct release whose people are MISSING from the
     people dump — flag it as a gap (and name the dedup-key fix), don't skip.
   - Anything else is a genuine release — process it.
Only after all three come back empty is "backlog 0, nothing to run" a fact.

## Never fabricate motion
If the ladder shows no genuine new releases, say so with the evidence. Do not
run empty extraction batches, do not add `run_manifest.json` entries for a run
that extracted nothing (fake provenance), and do not commit dump changes that
never happened.

## Date-coverage audit ("are there gaps?")
Recipe when Ryan asks whether a period is missing (e.g. after a long pause in
running the scraper):
- Parse `datePublished` (regex `YYYY-MM`) for every raw CSV row; build a
  monthly histogram; list the min/max month.
- Enumerate every month in the span: **zero-release months** = real gaps;
  **thin months (<=5)** = suspicious; partial current month = expected, not a
  gap (check today's date before calling it thin).
- Interpretation rules:
  - The CSV accumulates (`concat` + dedup), so a pause in running the scraper
    does NOT delete history — it only risks missing releases published during
    the pause IF they scrolled off the scraped page before the next run. The
    data settles this: healthy counts in the pause window ⇒ nothing was lost.
  - The earliest years (2013–2014) are sparse/zero in places by design — the
    scraper "couldn't do anything historic" then; that is a known limitation,
    not recent data loss.
  - Continuity is provable from the CSV; absolute completeness against NYT's
    true total is not — offer an external spot-check (live site count for one
    month vs CSV count) when Ryan needs certainty, don't overclaim.

## Live-page ground-truth audit ("are ALL releases from <window> covered? / are the new hires in the people file? / are the bios thorough?")
The CSVs cannot answer completeness questions alone — audit against the live
source (this is the external check the section above only offers):

1. Fetch `https://www.nytco.com/press/all-announcements/` — stdlib `urllib`
   with a browser User-Agent plus regex over the HTML is sufficient; do not
   depend on the scraper's venv (pandas/bs4 may not be installed locally).
   The page is a rolling window (~190 articles, roughly the last 6 months).
2. Parse EACH `<article class="press-post">` block by its ATTRIBUTES, not its
   visible text (text matching is unreliable): `data-press_type`
   (staff_announcement | company_update | award | feature | speech |
   fact_check — the authoritative type), `data-topic` (desk), `data-date`
   (YYYY-MM-DD), the `/press/<slug>/` href, and the title in
   `<span class="basis-auto">`.
3. Coverage: live urls minus CSV urls = missing releases. Publications dated
   the same day are expected misses (published after the last scheduled run) —
   report them as timing, not bugs.
4. People capture: for every `staff_announcement` in the window, look for
   people-dump docs with `release == url` (one release can announce several
   people, so counts differ). Give each uncaptured release a root cause:
   (a) in raw CSV but NOT in the deduped CSV ⇒ storyTitle-collision loss;
   (b) in the deduped CSV + releases dump but `response` is null ⇒ never
   extracted. Both are fixable gaps — a retirement or cohort announcement that
   names people still counts as a gap.
5. Bio thoroughness: for the captured people, pull the bio from whichever
   biodata shape the doc uses (agent `response` / OpenAI
   `choices[0].message.content` / Ollama `response`) and sanity-check the
   content for degree/college/work-experience markers. Non-empty ≠ valid —
   some legacy enrichments returned off-topic boilerplate (generic "how to
   evaluate sources" text) instead of a biography; flag those for re-enrichment.
6. Report diagnosis first; fixes (the dedup-key change in `main.py`, re-running
   extraction for dropped/never-extracted releases, re-enriching garbage bios)
   touch tracked code and/or PII dumps — propose them, get Ryan's go-ahead.
