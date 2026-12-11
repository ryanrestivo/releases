---
name: announcements-key-details
description: Use when extracting key details from announcements.
version: 1.0.0
author: Ryan Restivo <ryan.restivo@gmail.com>
license: MIT
metadata:
  hermes:
    tags: [nyt, announcements, extraction, json, nythiring, releases]
    related_skills: [announcements-extraction]
---

# Announcements key-details extraction

## When to Use
Use when Ryan asks to enrich the non-hiring announcements JSON
(`NYTHiring.announcements.json`) with per-announcement key details — what
the NYT is announcing, when, the cost, the products involved, and the
people and organizations behind it. This is the enrichment step that sits
on top of the `announcements-extraction` skill (which builds and
categorizes the announcements themselves). The enrichment is added IN
PLACE to that same JSON as a `key_details` object per record.

Repo: `/Users/ryanrestivo/Sites/releases` (PUBLIC).

## THE OUTPUT IS SECRET — never commit it
The enriched `NYTHiring.announcements.json` is gitignored (it is derived
from the PII-bearing releases dump). NEVER `git add` or commit it. This
skill .md documents the PROCEDURE only and must itself carry no PII (no
personal names, no emails, no credentials).

## Why you MUST strip boilerplate before extracting
Each release's `releaseText` ends with press-office boilerplate that
carries LIVE PII — a `Contacts:` block of real press / investor-relations
email addresses — plus `forward-looking statements` / SEC legal boilerplate
and nav/footer link farms. Extracting from the raw text both pollutes the
results with footer noise AND risks carrying those emails into the output.
So, per release:
1. Cut the text at the FIRST boilerplate marker: `Contacts:`, `About The
   New York Times Company`, `forward-looking statements`, `Securities and
   Exchange Commission`, `Read more from`, `More from The Times`,
   `Subscribe to`, `Press Contact`, `Media Inquiry`.
2. Redact any email address from the remaining body (belt-and-suspenders).
3. Extract only from the clean body — it ends at the `***` press marker.

## Fields extracted (the `key_details` object)
- `announcement_type`: one of acquisition | lawsuit | fact_check | award |
  speech | company_news — title+body keyword signals, finer-grained than
  the `category`.
- `products`: NYT product/brand names mentioned (Wordle, Cooking,
  Wirecutter, The Athletic, Op-Docs, Games, Letterboxd, ...). These are
  brands MENTIONED in the body, NOT a ranked "the product" — for an
  acquisition the target is usually among them.
- `people`: named individuals carrying a title or a speech verb
  ("X, president ...", "X said/spoke/writes", "under the leadership of
  X, Y and Z"). BEST-EFFORT regex heuristic — multi-word names with
  lowercase particles (von/de/van) can be missed; coverage is partial.
- `organizations`: entities ending in Company / Ltd / LLC / LLP /
  Foundation / University / Association / Awards / Advisors / ... plus a
  few known names. Captures advisers and stakeholders well.
- `money`: every `$X million|billion|thousand` in the body as an int
  (`$330 million` -> `330000000`). For an acquisition this is the purchase
  price; elsewhere it may be a non-cost figure — read it in context.

## Procedure
1. Load the announcements JSON + the releases dump; map each announcement
   to its dump doc by normalized URL (strip the trailing `/`).
2. For each announcement: strip boilerplate + redact emails (above), then
   extract the five fields from the clean body.
3. Add `key_details` to the record; leave every existing field intact.
4. GATE the write on verification, and only write when all pass:
   - the email regex matches NOTHING anywhere in the output;
   - every record has exactly the five-field `key_details` schema;
   - no extracted person/org string contains `[` or `@`.

## Honesty / limits (state these when reporting)
- `people` and `organizations` are BEST-EFFORT regex heuristics, not a
  language-model read. Partial coverage by design (in the 386-record
  build: ~a quarter name a titled/quoted person; most name an org; fewer
  still carry a product or a dollar figure). Never present them as
  exhaustive or authoritative.
- `products` = brands mentioned, not a ranked key product.
- `money` = dollar figures present, not always a "cost."
- For an exhaustive, high-precision people/stakeholder read, an agent pass
  over the clean bodies is the upgrade path (heavier; do it in batches).

## Safety
- The output JSON is secret (gitignored). Never commit it.
- This skill .md carries no PII. Run the repo PII ladder before staging.
- Never `git add -A` in this repo — `automation/` holds untracked PII
  dumps and `notebook.py` that must never enter a commit.