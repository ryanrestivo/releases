---
name: nythiring-extraction
description: Use when extracting NYT hiring releases to NYTHiring data.
version: 1.2.0
author: Ryan Restivo <ryan.restivo@gmail.com>
license: MIT
metadata:
  hermes:
    tags: [nyt, scraping, llm-extraction, mongodb, nythiring, releases]
    related_skills: []
---

# NYT-hiring extraction (agent-driven, NYTHiring collections)

## When to Use
Use when Ryan asks to process NYT press releases into the `NYTHiring` data
("add the newer releases", "extract the hiring announcements", "build more
people/biodata", "run the NYTHiring pipeline"), or to extend/fix the
`automation/nythiring_pipeline.py` harness. Also the reference for the
release->people->biodata document shapes and the extraction contract.

Repo: `/Users/ryanrestivo/Sites/releases` (PUBLIC). Harness: `automation/nythiring_pipeline.py`.
Replaces the ad-hoc `automation/notebook.py` (which is gitignored — it carries two live credentials).

## What it does
Turns NYT press releases into structured hiring/bio data in the `NYTHiring` Mongo DB
(via the data service), three collections:
- `releases` — one doc per release `{release, title, pubDate, modDate, releaseText, extraction, extracted_by}`
- `people`   — one doc per person-per-release `{person, announced role, undergraduate/graduate degree+college, work experience[], is_staff_announcement}` (+ `byline`/`byline info`/`search information` enrichment)
- `biodata`  — one doc per person. Agent-format docs are
  `{person, response, source_release, extracted_by, generated_at}` (the agent's
  extraction entry IS the readout), but the local dump is HETEROGENEOUS: legacy
  docs store the bio in `choices[0].message.content` (OpenAI-style) or in
  `response` beside API-metadata keys (Ollama-style). Any bio reader must
  handle all three shapes — and non-empty ≠ valid: some legacy enrichments
  returned off-topic boilerplate instead of a bio, so sanity-check content for
  degree/work-experience markers before trusting it.

## THE KEY DESIGN: the agent IS the extractor
The notebook called external LLM APIs (Ollama `qwen3.6` via `generate_text`, and
an external LLM service via `shot_taker`). **Ryan's directive (120926): the agent
(model) does the extraction itself — those API calls are replaced, not re-pointed.**
So the pipeline is a three-step harness; the reasoning step is you:

1. `python3 automation/nythiring_pipeline.py prepare` — finds releases in the
   CSV whose url is NOT yet in `releases`, writes each one's text to
   `automation/extraction_inputs/<slug>.json` (gitignored).
2. **YOU extract**: read each input's `fullText`, produce the structured JSON
   below, write it back into the payload as an `extraction` key under
   `automation/extraction_outputs/<slug>.json` (gitignored).
3. `python3 automation/nythiring_pipeline.py ingest` — reads the outputs,
   normalises drift, writes `releases.json` + `people.json` + `biodata.json`
   LOCALLY (`automation/extraction_outputs/`, gitignored) by default.
   `ingest --sync` also merges the run into the big dumps in the same step.
4. `python3 automation/nythiring_pipeline.py sync-dumps` — once the run is
   complete, INCREMENTALLY merge the new docs into the local
   `automation/NYTHiring.*.json` dumps (dedup by key; NO GET — the file grows
   by the run's delta, a few MB, not the ~96MB collection). `sync-dumps --full`
   GETs the entire collection as a stale/corrupt-dump fallback (large + slow;
   fail-soft per collection without `NYTHiring_API`/`NYTHiring_VALIDATION`).
   Run sync-dumps after every run so the next `prepare`/`new` sees the new
   releases as already-processed.

`new` lists the unprocessed backlog without writing anything. `prepare`/`ingest`
are the only two write paths.

## Extraction contract (what YOU produce per release)
A JSON list — one entry per person announced, or **`[]` when the release is NOT
a staff announcement** (acquisitions, product launches, statements, D&I data,
remarks — e.g. the Letterboxd acquisition correctly yields `[]`):
```json
[{"person": "Full Name",
  "announced role": "the role described in the release",
  "undergraduate degree": "... or null",
  "undergraduate college": "... or null",
  "graduate degree": "... or null",
  "graduate college": "... or null",
  "work experience": [{"company": "...", "role": "...", "dates": "... or null"}],
  "is_staff_announcement": true}]
```
Rules (from the notebook prompt, preserved):
- NYT press releases — for an internal promotion, any title WITHOUT a company
  mention is experience AT the New York Times.
- In `work experience`, emphasise companies worked for PRIOR to the announced
  role; most-recent first.
- **Never invent a degree/college/date the release does not state.** "studied X
  in Padua" names a city, not an institution → leave `undergraduate college`
  null (or note the gap); do NOT guess "University of Padua". Nulls are correct
  extraction, not under-extraction.
- Only the JSON list — nothing else.

## Normalisation (the drift the harness fixes)
The live `people` collection shows the old LLM inconsistently emitted
`work_experience`, `announced_role`, `graduate_college`, `undergraduate_degree`,
underscore variants, and malformed keys `ann,ounced role` / `announced, role` /
`graduate t college` / `graduate,graduate college` / `graduate, college` / `name`.
`normalize_person_doc()` maps every known variant to the canonical space-separated
key, **preserves unknown keys untouched (never drops data)**, and on a collision
keeps the first non-empty value. `people.drift.synthetic.json` in
`automation/samples/` demonstrates it; verify with a quick import + call before
trusting a batch.

## SAFETY (non-negotiable — this repo is PUBLIC)
- **No credentials AND no service URLs in code.** Everything reads the env with
  NO hardcoded defaults: `NYTHiring_DB`, `NYTHiring_API` (the data-service URL —
  env-only, empty default), `NYTHiring_VALIDATION` (REQUIRED for any API
  read/write), `NYTHiring_CSV`, `NYTHiring_INGEST_PROD`. The notebook's
  hardcoded live credentials must NEVER be committed. The repo is PUBLIC — a
  descriptive comment NAMING a credential or endpoint is STILL a leak;
  generalize ("live credentials hardcoded"), never name the value or service.
  After making a value env-only, verify BOTH paths: the offline path (local
  dump) still works with the env unset, and the API path fails with a clear
  message.
- **The 145MB dumps + notebook are gitignored** (`.gitignore`): they hold
  ~3,800 real email addresses + names/colleges/hometowns (PII of real NYT
  journalists). Only the harness + SMALL SYNTHETIC samples (`automation/samples/`,
  invented names) get committed. Never commit a real extracted doc to git.
- **Local by default.** `ingest` writes local files; a prod write happens ONLY
  with `NYTHiring_INGEST_PROD=1` (and `NYTHiring_VALIDATION` set). Real extracted
  data stays in the gitignored `extraction_outputs/`.
- No hardcoded resume indices (the notebook's `range(3235, len(df))`); the
  backlog is computed from the CSV vs the `releases` collection.

## Run commands
```
cd /Users/ryanrestivo/Sites/releases
python3 automation/nythiring_pipeline.py new       # list the unprocessed backlog
python3 automation/nythiring_pipeline.py prepare   # write extraction inputs
# ...agent extracts each input -> extraction_outputs/<slug>.json ...
python3 automation/nythiring_pipeline.py ingest    # normalise + write local docs (add --sync to also merge into the dumps)
python3 automation/nythiring_pipeline.py sync-dumps # merge new docs into the local dumps
python3 automation/nythiring_pipeline.py backfill-biodata # rebuild missing/empty agent-format biodata docs from the people dump (idempotent, local-only)
# prod write (explicit opt-in, needs NYTHiring_VALIDATION):
NYTHiring_INGEST_PROD=1 NYTHiring_VALIDATION=*** python3 automation/nythiring_pipeline.py ingest
```
`load_processed_urls()` is LOCAL-ONLY — it reads the local dump
`automation/NYTHiring.releases.json` (the source of truth) with NO API fallback;
a missing/unreadable dump fails loudly instead of reaching a network endpoint.
The normal flow (new/prepare/ingest/sync-dumps) makes ZERO network calls. The
CSV default is the repo's `nyt_urls_with_paragraphs_removed_duplicates.csv`.

## Biodata backfill (closing gaps + repairing empty docs)
Legacy runs wrote a `people` doc per person-per-release but never the matching
`biodata` doc, so the biodata collection can hold far fewer people than the
people collection. An earlier manual fill also left some agent-format biodata
docs EMPTY where the person's bio sat in the people doc under drift keys.
`backfill-biodata` repackages the extraction that already exists in the people
docs into the agent biodata shape — no re-extraction, ZERO network calls, no
credentials:
- Rebuild target: a person whose agent-format biodata doc is MISSING or EMPTY
  (`_agent_doc_empty` — a response dict with no role/degree/college/work-exp).
  Populated agent docs and legacy docs (response a string, or choices-shaped)
  are never touched.
- Per person: the people doc with the most populated fields (announced role /
  degrees / colleges / work experience), tie-break by the most recent release
  pubDate. Each people doc is run through `normalize_person_doc` first, so
  legacy docs stored under drift keys (e.g. `name` for person, `work_experience`)
  are visible to the gap computation too.
- A rebuilt doc REPLACES the empty doc for the same person (one doc per person,
  no duplicate). People whose people doc has nothing to repackage (no role,
  degree, college, or work experience) are skipped and left untouched.
- `is_staff_announcement: true` is grounded, not invented: people docs exist
  only for staff announcements (the extraction contract emits [] otherwise) and
  every people doc that carries the key has it true.
- Empty strings become null (the contract's "or null"); work-experience `dates`
  survive only where the people doc kept them.
- Idempotent (a re-run finds nothing to rebuild + leaves the dump byte-identical);
  backs the dump up (`NYTHiring.biodata.json.bak-<ts>`, gitignored) before
  writing; appends a PII-free note record to run_manifest.json.
- Caveat: the drift-resilient gap computation can surface NON-PERSON names that
  leaked into the person field (e.g. the form label "Other (if applicable)"
  stored under `name`). Those are pre-existing data-quality issues in the people
  dump — flag them and remove the junk doc, never silently backfill a non-person.

## Pitfalls (learned building this)
- `new` saying "0 new" is not proof there is nothing to run — the pipeline reads
  the storyTitle-deduped CSV, which can be stale or hide title-dupes/error-page
  scrapes; and storyTitle dedup is a proven LOSS mechanism (NYT reuses generic
  titles for different people), so "title-dup" exclusions must be classified,
  never blanket-skipped. Run the full verification ladder
  (references/csv-gaps-and-backlog.md) before reporting "backlog complete", and
  never add manifest entries or extraction batches for a run that found nothing.
- "Pull main into this branch" means **merge** `origin/main` into the PR branch
  (history-preserving, fast-forward push, no force) — never rebase, which
  rewrites the open PR's pushed history and needs explicit approval first.
- The data service returns the bare string `'Fail'` on non-200 — every reader
  must `_as_list`/isinstance-guard before iterating (the notebook 500'd on this).
- Dump-mutating logic (`sync-dumps`, `ingest`) — exercise it against a
  throwaway fixture (import the module, monkeypatch its `DUMPS`/`OUTPUTS_DIR`
  paths to a temp dir), NEVER against the real multi-MB dumps; prove merge +
  dedup, idempotent re-run, corrupt-dump backup, and the fail-soft paths.
- `people` keys are per `(release, person)`; a release can announce several
  people (the extraction is a LIST). `_write_local` and `sync_dumps` dedup via
  the shared `_dump_key` helper — keying people by release ALONE would silently
  drop all but the first person per release (a real bug, fixed 120926).
- Enrichment stages the notebook also ran (byline-bio via `shot_taker`, and
  `serper_search` web-search for people missing a college) are OUT of this
  harness's scope — `serper_search` was never even defined in the notebook.
  Re-add them as separate agent-driven stages if needed.
- Branch/PR rules as always: branch off main `MMDDYY-feature`, commit as
  `Ryan Restivo <ryan.restivo@gmail.com>`, open a PR, NEVER merge.
