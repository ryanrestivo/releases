# NYTHiring extraction — research methodology

How the `NYTHiring` dataset is produced: reading New York Times press releases
and turning them into structured hiring and biographical data. This covers the
end-to-end method, the part the language model plays, and how each research
question is answered. The harness is `nythiring_pipeline.py`; this file is the
narrative that goes with it.

## The research questions

Every release is treated as a source document and interrogated for a fixed set
of questions. The first one classifies the document; the rest are asked only if
it turns out to be a personnel announcement:

1. **Is this a staff announcement?** — or an acquisition, product launch,
   statement, event, award, or an obituary of someone outside the org?
   Non-announcements contribute no people.
2. **Who is announced?**
3. **What role are they announced in?** — the title, desk, or position.
4. **What is their undergraduate degree, and from which college?**
5. **What is their graduate degree, and from which college?**
6. **What did they do before this role?** — prior employers, positions, dates.

Every answer is drawn **only** from the release text. Nothing is inferred beyond
what the document states; anything it does not state is left null rather than
guessed.

## The data source

The releases are collected into a CSV of release URLs plus scraped body text
(`nyt_urls_with_paragraphs*.csv` at the repo root). A normal run works from that
CSV and makes no network calls.

## The method, top to bottom

The run is a short pipeline of explicit commands. Only one step requires
intelligence — the extraction — and that step is the agent's (next section):

```text
new          list releases not yet processed (the backlog); writes nothing
prepare      write one input per unprocessed release (url, title, dates, full
             text) into extraction_inputs/
(agent)      read each input, answer the research questions, and write the
             structured JSON into extraction_outputs/   <- the research step
ingest       read that JSON, normalise key drift, and emit the releases /
             people / biodata documents
sync-dumps   fold the run's documents into the local dumps so the next run sees
             them as already processed
```

`new`, `prepare`, `ingest`, and `sync-dumps` are deterministic. The reasoning —
reading a release and answering the questions — is performed by the agent.

## How the LLM is involved

The defining design choice: **the language-model agent *is* the extractor.**
There is no external LLM API in the loop. The ad-hoc `notebook.py` this replaced
called out to external language-model services to do the reading; here that
reasoning happens directly in the agent running the pipeline:

- the agent reads a release's full text;
- it classifies the release and, when it is a staff announcement, answers the
  questions above from the text alone;
- it writes the answer as a small JSON object per person — the *extraction
  contract* below.

Because the agent is the extractor, the process is reproducible by any model that
can follow the contract, and a normal run needs no model credentials or service
endpoints.

## The extraction contract — how each question is answered

Per release the agent produces a JSON **list**: one entry per person announced,
or an empty list `[]` when the release is not a staff announcement. Each entry
answers the questions with exactly these keys:

```json
{
  "person": "...",
  "announced role": "...",
  "undergraduate degree": "... or null",
  "undergraduate college": "... or null",
  "graduate degree": "... or null",
  "graduate college": "... or null",
  "work experience": [
    {"company": "...", "role": "...", "dates": "... or null"}
  ],
  "is_staff_announcement": true
}
```

Rules that make the answers trustworthy:

- **Never invent** a degree, college, or date the release does not state. A gap
  is `null`, not a guess — nulls are correct extraction, not under-extraction.
- A place is not an institution: if the text only says where someone studied,
  the college stays null rather than being guessed as a university.
- These are NYT releases: for an internal promotion, a title with **no** company
  attached is experience **at the New York Times**.
- In `work experience`, list the roles held **before** the announced one,
  most-recent first.
- Emit **only** the JSON list — no prose.

`automation/samples/` holds synthetic, invented-name examples of each document
shape (release, people, biodata, and the drift normalisation).

## Normalisation — cleaning the old model's drift

The earlier flow stored whatever keys the model happened to return, so the data
accumulated drift: `work_experience` versus `work experience`, `announced_role`,
and malformed keys such as `ann,ounced role` or `graduate t college`. `ingest`
runs `normalize_person_doc()`, which maps every known variant to the canonical
space-separated key, leaves unknown keys untouched (never drops data), and keeps
the first non-empty value on a collision.

## What stays out of git

This repository is public and the extracted data describes real people, so the
bulk data never enters git:

- the three collection dumps (`NYTHiring.releases/people/biodata.json`) and the
  working directories (`extraction_inputs/`, `extraction_outputs/`) are
  gitignored — they hold real names, colleges, and email addresses;
- no credentials and no service URLs appear in code; the opt-in production paths
  read whatever they need from the environment;
- only the harness, small **synthetic** samples, and the PII-free run manifest
  are committed.

## Provenance

Each incremental run appends a counts-and-timestamps-only record to
`run_manifest.json` — a committable, PII-free trace of what each run added, so
the growth of the dataset is auditable without exposing personal data.