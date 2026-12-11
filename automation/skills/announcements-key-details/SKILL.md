---
name: announcements-key-details
description: Use when extracting key details from announcements.
version: 1.2.0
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
the NYT is announcing, when, the cost, the products involved, the people
and organizations behind it, and (since v1.1) the running `themes` and the
notable `quotes`, and (since v1.2) the awards data on award-category
records. This is the enrichment step that sits on top of the
`announcements-extraction` skill (which builds and categorizes the
announcements themselves). The enrichment is added IN PLACE to that same
JSON as a `key_details` object per record.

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
- `themes` (v1.1): a small list of topic labels for what the announcement
  is about. Agent-curated for releases about a specific person;
  programmatic (field-derived + light content signals) for the rest.
- `quotes` (v1.1): the notable quoted statements, resolved to VERBATIM
  text from the clean body. Agent-curated for releases about a specific
  person; regex-extracted for the rest. An announcement with no quoted
  span honestly gets `quotes: []` — never invent one.

## The two enrichment passes
### Pass 1 — agent curation (releases about a specific person)
When a set of releases is about one person (e.g. a publisher's speeches,
awards, or statements), read each clean body and curate by hand:
1. Identify the running `themes` — what he/she is talking about across the
   set (e.g. independence, press freedom, A.I.-and-reporting).
2. Select the notable `quotes` — the interesting statements.
3. Resolve each selected quote to VERBATIM text, in this order:
   a. a quoted span that contains (or is contained in) the selection;
   b. else the full sentence in the clean body containing a distinctive
      prefix of the selection;
   c. else — for a multi-sentence selection that appears verbatim in the
      cleaned body — the selection as-is.
   A selection that survives none of the three is UNRESOLVED: report it,
   do not silently ship paraphrase. NOTE: several releases store their
   quotes as HTML entities (`&#8220;`/`&#8221;`) — `html.unescape` the body
   before matching, or the spans will not be found.
### Pass 2 — programmatic (everything else)
- `themes`: derived from `announcement_type` + `topic` + `products` + a
  short list of content signals detected in the body. Field-informed,
  BEST-EFFORT — not a language-model read.
- `quotes`: the quoted-span regex over the clean body (boilerplate cut +
  email redaction as above). Many acquisitions / short company updates
  carry no quoted span at all; `quotes: []` is the honest result.

## Correcting `announcement_type` mislabels
The programmatic `announcement_type` keyword pass can misfire: incidental
words in the body led several award / speech releases to be labelled
`lawsuit` or `acquisition` in the first build. Whenever an agent pass
revisits a record, re-check `announcement_type` against the actual content,
correct obvious mislabels, and flag every correction. (Four were corrected
in the 396-record build; the corrections are reversible from the dump.)

## Awards data (v1.2) — award-category records
Since v1.2, every `category: award` record also carries three TOP-LEVEL
fields for the awards the release says were won. Read each award release's
clean body (boilerplate cut as above) and extract the award content ONLY —
JSON-serializable, no PII:
- `total_awards` — int. The release's own stated total when it gives one
  (even a bulk count like "377 awards"); otherwise the count of named wins;
  `null` when it says "multiple" with no total; `0` when it announces ONLY
  nominations / finalists (a nomination is not a win).
- `award_type` — the awarding program as the release names it ("Emmys",
  "Pulitzer Prize", "Gerald Loeb Awards", "George Polk Awards",
  "Overseas Press Club", ...). `null` when the release spans several
  programs with no single primary, or announces no award at all (a
  product/premiere announcement that merely mentions awards as background).
- `awards` — list of `{award_type, award_name}` items. EACH item carries
  its OWN `award_type` (one release can span programs — an Emmy release
  mixing "News and Documentary Emmy Awards" + "Sports Emmy"); `award_name`
  is the specific category/honor as named. When the release states a total
  but does not name every winner, the list may be shorter than
  `total_awards` — add ONE placeholder item noting the count ("Salute to
  Excellence Award (4, recipients not named in release)"). Never invent a
  name.

Rules learned building it (291-record pass):
- Nominations / finalists / honorable mentions / citations are NOT wins.
- Returned/rescinded awards stay in the data with a "[returned ...]" note
  in award_name — the release announces the win; the update is part of it.
- Year-in-review / ceremony transcripts count the totals the speech itself
  states, per program; they are the only records where total_awards can run
  into the hundreds.
- Per-person "Pulitzer Prize Remarks from <name>" transcripts: map each to
  the year's actual win(s); generic "Pulitzer Prize" when the speech does
  not name a category.
- The announcements JSON stays the same gitignored secret — never commit it.

## Procedure
1. Load the announcements JSON + the releases dump; map each announcement
   to its dump doc by normalized URL (strip the trailing `/`).
2. For each announcement: strip boilerplate + redact emails (above), then
   extract the fields from the clean body.
3. Add `key_details` to the record; leave every existing field intact.
4. GATE the write on verification, and only write when all pass:
   - the email regex matches NOTHING anywhere in the output;
   - every record carries the full `key_details` schema (announcement_type,
     products, people, organizations, money, themes, quotes);
   - no extracted person/org string contains `[` or `@`;
   - every agent-curated quote resolved verbatim (or is reported as
     unresolved — never shipped as paraphrase).

## Honesty / limits (state these when reporting)
- `people` and `organizations` are BEST-EFFORT regex heuristics, not a
  language-model read. Partial coverage by design. Never present them as
  exhaustive or authoritative.
- `products` = brands mentioned, not a ranked key product.
- `money` = dollar figures present, not always a "cost."
- `themes` / `quotes` in Pass 2 are programmatic best-effort; only the
  Pass 1 (agent-curated) records carry a hand read. In the 396-record
  build, 18 releases about one person were agent-curated and the other 378
  were programmatic; 265 of those 378 carry at least one quote and 113
  honestly have no quoted span.
- For an exhaustive, high-precision people/stakeholder read, an agent pass
  over the clean bodies is the upgrade path (heavier; do it in batches).

## Safety
- The output JSON is secret (gitignored). Never commit it.
- This skill .md carries no PII. Run the repo PII ladder before staging.
- Never `git add -A` in this repo — `automation/` holds untracked PII
  dumps and `notebook.py` that must never enter a commit.