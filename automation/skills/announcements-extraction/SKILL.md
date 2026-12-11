---
name: announcements-extraction
description: Use when building the non-hiring announcements JSON.
version: 1.0.0
author: Ryan Restivo <ryan.restivo@gmail.com>
license: MIT
metadata:
  hermes:
    tags: [nyt, announcements, scraping, json, nythiring, releases]
    related_skills: [nythiring-extraction]
---

# Non-hiring announcements extraction (NYTHiring.announcements.json)

## When to Use
Use when Ryan asks to build or refresh the categorized NON-hiring
announcements JSON (`automation/NYTHiring.announcements.json`) — the
acquisitions / awards / lawsuits / fact-checks / speeches / company-update
side of the press-release corpus, as distinct from the hiring
(staff_announcement) tracking that the `nythiring-extraction` skill covers.

Repo: `/Users/ryanrestivo/Sites/releases` (PUBLIC).

## THE OUTPUT IS SECRET — never commit it
`automation/NYTHiring.announcements.json` is gitignored (same treatment as
the three NYTHiring dumps) because it is derived from the PII-bearing
releases dump. NEVER `git add` it and NEVER commit it. This skill .md
documents the PROCEDURE only and must itself carry no PII (no personal
names, no emails, no credentials).

## What it does
Builds one JSON record per non-hiring press announcement by combining two
category sources:
- the AUTHORITATIVE `press_type` from the live nytco.com all-announcements
  page (recent window only), and
- a title-signal INFERRED category for older releases the live page no
  longer lists,
plus a lead-paragraph `description` and structured `details` (e.g.
`purchase_price` for an acquisition).

## Data sources
1. `automation/NYTHiring.releases.json` (gitignored dump) — per-doc fields
   `title`, `pubDate`, `release` (URL), `releaseText` (full body),
   `modDate`, `created_at`. ~3,522 docs spanning 2013 to present.
2. Live `https://www.nytco.com/press/all-announcements/` — every `<article>`
   element carries `data-press_type`, `data-topic`, `data-date` plus an
   `<a href>` to the release.
   COVERAGE CEILING: that page lists only the ~183 MOST RECENT announcements
   (~6 months). It has NO pagination, and its `?press_type=` filters are
   CLIENT-SIDE (every filter URL returns the identical page). Authoritative
   categories therefore exist only for the recent window — nothing older.

## Procedure
1. Fetch the live all-announcements page. Parse each `<article>` block into
   `{url: {press_type, topic, date}}`. Read the `<a href>` from INSIDE the
   same article element — do NOT use a fixed-size text window around
   `data-press_type`, which mis-associates neighbouring URLs.
2. Load the releases dump; normalise URLs by stripping the trailing `/`.
3. AUTHORITATIVE tier — dump docs whose URL is in the live map AND whose
   `press_type != "staff_announcement"`: `category` = the live press_type,
   `category_source` = `live_press_type`.
4. INFERRED tier — older docs (URL absent from the live map) whose TITLE
   matches a strong non-hiring signal: `category_source` = `inferred`.
   - company_update: `acquir|acquisition|merge|merger|sues|lawsuit`
   - fact_check: `fact-check|false claims|misinformation`
   - award: `award|honored|honour|prize|pulitzer`
   - speech: `remarks|state of the times|keynote`
5. `description` — strip the dateline (`CITY - Mon. D, YYYY -`), take the
   first sentence of the lead, cap ~320 chars at a word boundary.
6. `details.purchase_price` (int) — for an acquisition, regex the first
   `$X million|billion|thousand` in `releaseText` and convert it
   (`$330 million` -> `330000000`). The figure must literally appear; never
   invent or round one.
7. DEDUPE by URL — the dump carries duplicate releases (a known storyTitle
   artifact). Keep the most complete record; `live_press_type` wins ties.
8. Backfill an empty `date` only from an explicit body phrase
   (`Speech delivered on <Month D, YYYY>`); never fabricate one.
9. Sort: authoritative tier, then inferred tier, each newest-first.

## Output shape
A single JSON array; each record:
`{title, date, url, category, category_source, topic?, description, details?}`
`category_source` is always present — `live_press_type` (authoritative) or
`inferred` (best-effort) — so any reader can filter by trust.

## Coverage limit (state it honestly)
Authoritative `press_type` covers only the recent ~6-month live window.
Everything older has NO category source anywhere; its category is inferred
from title signals and flagged as such. Never present an inferred category
as authoritative.

## Landmines
- `response == null` is NOT a non-hiring signal. Most non-hiring docs have a
  non-null `response`; the nulls are largely unprocessed hiring docs.
- Title-pattern classification is UNRELIABLE alone — it mislabels obvious
  hires. Use the live `press_type` wherever it exists.
- Unit conversion: `$330 million` = `330000000`. Drop no digit.
- The live page's `?press_type=` filters do NOT widen coverage (client-side).
- Dedupe by URL, not by title (the dump has duplicate URLs).

## Safety
- The output JSON is secret (gitignored). Never commit it.
- This skill .md carries no PII: no personal names, no emails, no
  credentials. Run the repo PII ladder before staging anything here.
- Never `git add -A` in this repo — `automation/` holds untracked PII dumps
  and `notebook.py` that must never enter a commit.