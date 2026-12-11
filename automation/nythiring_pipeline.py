"""nythiring_pipeline.py — clean, reusable harness for the NYT-hiring extraction
pipeline that `notebook.py` drove ad hoc.

WHAT THIS IS
    The notebook ran a three-stage LLM pipeline over NYT press releases and
    stored the results in the `NYTHiring` Mongo DB (via the data service):

      releases  — one doc per press release  {release, title, pubDate, modDate,
                  releaseText, + the raw model response}
      people    — one doc per person-per-release {person, announced role,
                  undergraduate/graduate degree+college, work experience[],
                  + byline / byline info / search information enrichment}
      biodata   — one doc per person {person, + the raw model readout}

    This script is the NON-LLM half of that pipeline, rebuilt cleanly so an
    AI agent can run the WHOLE process locally, start to finish:

      * LOCAL-ONLY by default — the normal flow (new / prepare / ingest /
        sync-dumps) makes ZERO network calls: the local NYTHiring.*.json
        dumps are the record of what's processed, and the agent does the
        extraction itself
      * no hardcoded credentials — everything comes from the environment
      * no hardcoded resume indices (the notebook's `range(3235, len(df))`)
      * it normalises the schema drift the LLM kept emitting (see
        NORMALIZATION below) instead of storing `ann,ounced role` verbatim
      * ingest produces ALL THREE collections — releases, people, biodata

    The EXTRACTION itself — turning a release's text into the structured
    people/bio JSON — is done by the agent (the model), NOT by an external
    LLM API call. The agent-driven run order:

        prepare  -> find the releases not yet processed (from the LOCAL dump),
                    write each one's text as an "extraction input"
        (agent)  -> the agent reads each input and writes the structured
                    extraction JSON (the contract is below)
        ingest   -> read the agent's JSON, normalise drift, and write the
                    release/people/biodata docs; `ingest --sync` also merges
                    them into the big dumps in the same step
        sync-dumps -> merge the run's docs into the local
                    automation/NYTHiring.*.json dumps. INCREMENTAL (no GET —
                    the file grows by the run's delta, not the whole
                    collection). `--full` is an OPT-IN stale-dump fallback
                    that GETs the entire collection from the data service.

    The data-service API is an OPT-IN extra only (prod writes, `--full`
    sync). The normal agent run never needs it, never touches the network,
    and never needs credentials.

    The full workflow, the extraction contract, and the drift rules live in
    the `nythiring-extraction` skill. This file is the harness; the skill is
    the procedure.

EXTRACTION CONTRACT (what the agent produces per release)
    A JSON list — one entry per person announced in the release, or an EMPTY
    list when the release is not a staff announcement (acquisitions, product
    launches, statements, obituaries of people outside the org, etc.):

    [
      {
        "person": "Full Name",
        "announced role": "the role described in the release",
        "undergraduate degree": "... or null",
        "undergraduate college": "... or null",
        "graduate degree": "... or null",
        "graduate college": "... or null",
        "work experience": [
          {"company": "...", "role": "...", "dates": "... or null"},
          ...                      # prior stops, most-recent first
        ],
        "is_staff_announcement": true
      }
    ]

    Rules the agent follows (from the notebook's prompt, preserved):
      * These are New York Times press releases — for an internal promotion,
        any title WITHOUT a company mention is experience AT the New York
        Times.
      * In "work experience", emphasise the companies they worked for PRIOR
        to the announced role.
      * Never invent a degree/college/date that the release does not state.
      * Only the JSON list — nothing else.

NORMALIZATION (the drift this harness fixes)
    The notebook stored whatever keys the model returned. Profiling the live
    `people` collection found the model inconsistently emitted:
        work_experience / announced_role / graduate_college /
        graduate_degree / undergraduate_college / undergraduate_degree
        (underscore variants), plus malformed keys "ann,ounced role",
        "announced, role", "graduate t college", "graduate,graduate college",
        "graduate, college", and "name" for person.
    `normalize_person_doc()` maps every known variant to the canonical
    space-separated key, leaves unknown keys untouched (never drops data),
    and reports what it changed.

ENVIRONMENT — the DEFAULT agent-driven flow needs NONE of these (it is
local-only, zero network). All of them are opt-in extras for the prod-write
and full-sync paths:
    NYTHiring_DB           database name            (default: NYTHiring)
    NYTHiring_API          data-service URL (OPT-IN: prod write / --full sync
                           only; NO default; the local flow never uses it)
    NYTHiring_VALIDATION   the Validation header value (OPT-IN: required for
                           prod write / --full sync; never hardcode it)
    NYTHiring_INGEST_PROD  set to 1 to ALSO write to the prod DB (default:
                           0 = local only)
    NYTHiring_CSV          the releases CSV — local path or raw URL
                           (default: the repo's nyt_urls_with_paragraphs_removed_duplicates.csv)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from typing import Any, Iterable

# --------------------------------------------------------------------------- #
# Config (all from the environment — no secrets in this file)
# --------------------------------------------------------------------------- #
DB_NAME = os.environ.get("NYTHiring_DB", "NYTHiring")
API_URL = os.environ.get("NYTHiring_API", "").strip()  # env-only; no URL in the code
VALIDATION = os.environ.get("NYTHiring_VALIDATION", "")
INGEST_PROD = os.environ.get("NYTHiring_INGEST_PROD", "0").strip() in ("1", "true", "True", "yes")
CSV_SOURCE = os.environ.get(
    "NYTHiring_CSV",
    os.path.join(os.path.dirname(__file__), "..", "nyt_urls_with_paragraphs_removed_duplicates.csv"),
)

HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS_DIR = os.path.join(HERE, "extraction_inputs")     # gitignored
OUTPUTS_DIR = os.path.join(HERE, "extraction_outputs")   # gitignored

# The three local collection dumps (gitignored — they hold real PII). After a
# run completes, `sync_dumps()` updates these so the next run sees the new
# releases as already-processed and the local state stays current.
COLLECTIONS = ("releases", "people", "biodata")
DUMPS = {c: os.path.join(HERE, f"NYTHiring.{c}.json") for c in COLLECTIONS}
LOCAL_RELEASES_DUMP = DUMPS["releases"]

# The ONE committable artifact of a run: a PII-free manifest of run counts.
# The bulk dumps above are gitignored (real people's data); this manifest is
# deliberately NOT — it holds counts and timestamps only, never release text,
# personal data, or email addresses, so it is safe to commit to the public repo.
MANIFEST = os.path.join(HERE, "run_manifest.json")
MANIFEST_NOTE = (
    "PII-free run trace for the NYTHiring extraction pipeline. Counts and "
    "timestamps only — no release text, no personal data, no email addresses. "
    "The bulk dumps (NYTHiring.*.json) are gitignored because they hold real "
    "people's data; this manifest is the committable record of each run."
)

CANONICAL_PEOPLE_KEYS = (
    "person", "announced role", "undergraduate degree", "undergraduate college",
    "graduate degree", "graduate college", "work experience",
)

# Known drift -> canonical. Keys are lowercased/stripped for matching.
_DRIFT_MAP = {
    "work_experience": "work experience",
    "announced_role": "announced role",
    "ann,ounced role": "announced role",
    "announced, role": "announced role",
    "announcedrole": "announced role",
    "graduate_college": "graduate college",
    "graduate_degree": "graduate degree",
    "undergraduate_college": "undergraduate college",
    "undergraduate_degree": "undergraduate degree",
    "graduate t college": "graduate college",
    "graduate,graduate college": "graduate college",
    "graduate, college": "graduate college",
    "name": "person",
}


# --------------------------------------------------------------------------- #
# Data access
# --------------------------------------------------------------------------- #
def _api_aggregate(collection: str, pipeline: list) -> Any:
    """GET an aggregation from the data service (OPT-IN path). Credentials
    come from env only. Returns the parsed JSON list, or 'Fail' on a non-200 (the
    same fail-soft contract the notebook's data_requests used)."""
    if not API_URL:
        raise RuntimeError(
            "NYTHiring_API is not set — the data-service URL is env-only by design "
            "(no default in the code); set it in the environment, or use the offline "
            "path (the local dump)."
        )
    if not VALIDATION:
        raise RuntimeError(
            "NYTHiring_VALIDATION is not set — refusing to call the data service "
            "without credentials (set it in the environment, never in code)."
        )
    req = urllib.request.Request(
        API_URL,
        headers={
            "Validation": VALIDATION,
            "Content-Type": "application/json",
            "database-name": DB_NAME,
            "collection-name": collection,
            "mongo-query": json.dumps(pipeline),
            "mongo-query-type": "aggregate",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        print(f"[nythiring] aggregate failed for {collection}: {exc}", file=sys.stderr)
        return "Fail"


def _api_put(collection: str, filter_doc: dict, update_task: dict) -> Any:
    """PUT an upsert/update to the data service (OPT-IN path; the notebook's
    dataRequestsPUT contract: body is {mongo-query, update-task})."""
    if not API_URL:
        raise RuntimeError(
            "NYTHiring_API is not set — the data-service URL is env-only by design "
            "(no default in the code); set it in the environment."
        )
    if not VALIDATION:
        raise RuntimeError("NYTHiring_VALIDATION is not set — refusing to write.")
    req = urllib.request.Request(
        API_URL,
        data=json.dumps({"mongo-query": json.dumps(filter_doc), "update-task": update_task}).encode(),
        headers={
            "Validation": VALIDATION,
            "Content-Type": "application/json",
            "database-name": DB_NAME,
            "collection-name": collection,
        },
        method="PUT",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        print(f"[nythiring] put failed for {collection}: {exc}", file=sys.stderr)
        return "Fail"


def load_csv_rows() -> list[dict]:
    """The releases CSV (local path or raw URL) -> list of row dicts."""
    src = CSV_SOURCE
    if src.startswith("http://") or src.startswith("https://"):
        with urllib.request.urlopen(src, timeout=60) as resp:
            text = resp.read().decode()
    else:
        with open(os.path.normpath(src), encoding="utf-8") as fh:
            text = fh.read()
    import csv as _csv
    import io
    rows = list(_csv.DictReader(io.StringIO(text)))
    print(f"[nythiring] loaded {len(rows)} CSV rows from {src}")
    return rows


def load_processed_urls() -> set[str]:
    """Release URLs already in the local releases dump — the source of truth.

    LOCAL-ONLY by design: the agent-driven flow never calls the data service.
    The local dump IS the record of what's processed; there is deliberately no
    API fallback, so a missing/unreadable dump fails loudly instead of silently
    reaching out to a network endpoint.
    """
    if not os.path.exists(LOCAL_RELEASES_DUMP):
        raise RuntimeError(
            f"local releases dump not found ({LOCAL_RELEASES_DUMP}). The "
            "agent-driven flow is local-only and uses this dump as the record "
            "of processed releases; there is no API fallback by design."
        )
    try:
        with open(LOCAL_RELEASES_DUMP, encoding="utf-8") as fh:
            docs = json.load(fh)
    except Exception as exc:
        raise RuntimeError(f"local releases dump unreadable ({exc})") from exc
    urls: set[str] = set()
    for d in docs:
        if isinstance(d, dict) and d.get("release"):
            urls.add(str(d["release"]))
    print(f"[nythiring] {len(urls)} processed urls from local dump")
    return urls


def find_new_releases(rows: Iterable[dict], processed: set[str]) -> list[dict]:
    """CSV rows whose url is not yet in the releases collection."""
    new = [r for r in rows if r.get("urls") and r["urls"] not in processed]
    print(f"[nythiring] {len(new)} new (unprocessed) releases")
    return new


# --------------------------------------------------------------------------- #
# Stage: prepare  (write extraction inputs for the agent)
# --------------------------------------------------------------------------- #
def prepare(new_rows: list[dict], out_dir: str = INPUTS_DIR) -> list[str]:
    """Write one JSON input per new release for the agent to read + extract.

    Returns the list of input file paths (in release order).
    """
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for row in new_rows:
        url = row["urls"]
        slug = re.sub(r"[^a-z0-9]+", "-", url.rsplit("/", 2)[-2].lower()).strip("-")[:80] or "release"
        path = os.path.join(out_dir, f"{slug}.json")
        doc = {
            "release": url,
            "title": row.get("storyTitle"),
            "pubDate": row.get("datePublished"),
            "modDate": row.get("dateModified"),
            "fullText": row.get("fullText"),
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
        written.append(path)
    print(f"[nythiring] wrote {len(written)} extraction inputs to {out_dir}")
    return written


# --------------------------------------------------------------------------- #
# Stage: ingest  (normalise the agent's extraction + write docs)
# --------------------------------------------------------------------------- #
def normalize_person_doc(doc: dict) -> tuple[dict, list[str]]:
    """Map known drift keys to canonical; leave unknown keys untouched.

    Returns (normalized_doc, list_of_changes). Never drops data: on a
    collision the first non-empty value wins.
    """
    out: dict = {}
    changes: list[str] = []
    for key, value in doc.items():
        canonical = _DRIFT_MAP.get(str(key).strip().lower(), key)
        if canonical != key:
            changes.append(f"{key!r} -> {canonical!r}")
        if canonical not in out:
            out[canonical] = value
        elif out[canonical] in (None, "", []) and value not in (None, "", []):
            out[canonical] = value
            changes.append(f"merged duplicate {canonical!r} (kept non-empty value)")
        # else: keep the value already stored — never drop/overwrite data
    return out, changes


def _normalize_work_experience(value: Any) -> list:
    """work experience may be a list of dicts, a list of strings, or a single
    dict/string. Coerce to a list of {company, role, dates} dicts where
    possible; otherwise pass through unchanged (never drop data)."""
    if value is None:
        return []
    if isinstance(value, str):
        return [{"company": value}]
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        out = []
        for item in value:
            if isinstance(item, dict):
                out.append(item)
            elif isinstance(item, str):
                out.append({"company": item})
            else:
                out.append(item)
        return out
    return [value]


def build_release_doc(input_doc: dict, extraction: list) -> dict:
    """The releases collection doc: the release fields + a pointer to the
    extraction (the notebook also stored the raw model response; here the
    agent's structured extraction IS the result, so we store it cleanly)."""
    return {
        "release": input_doc.get("release"),
        "title": input_doc.get("title"),
        "pubDate": input_doc.get("pubDate"),
        "modDate": input_doc.get("modDate"),
        "releaseText": input_doc.get("fullText"),
        "extraction": extraction,
        "extracted_by": "agent",
    }


def build_people_docs(input_doc: dict, extraction: list) -> list[dict]:
    """One people doc per person in the extraction (empty list if the release
    is not a staff announcement)."""
    docs = []
    for person in extraction or []:
        if not isinstance(person, dict):
            continue
        doc, _ = normalize_person_doc(person)
        doc = dict(doc)
        doc["release"] = input_doc.get("release")
        doc["work experience"] = _normalize_work_experience(doc.get("work experience"))
        docs.append(doc)
    return docs


def build_biodata_docs(input_doc: dict, extraction: list) -> list[dict]:
    """One biodata doc per person in the extraction.

    The old flow stored the raw LLM readout per person (response/thinking +
    API-call metadata). The agent-driven equivalent: the person's extraction
    entry IS the readout — stored losslessly under "response" so nothing the
    agent produced is dropped, plus provenance (source release, extracted_by,
    generated_at). One doc per person, matching the old collection's shape
    (sync-dumps dedupes biodata by person).
    """
    docs = []
    for person in extraction or []:
        if not isinstance(person, dict):
            continue
        name = person.get("person") or person.get("name")
        if not name:
            continue
        docs.append({
            "person": name,
            "response": person,
            "source_release": input_doc.get("release"),
            "extracted_by": "agent",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        })
    return docs


def ingest(output_dir: str = OUTPUTS_DIR, write_prod: bool = INGEST_PROD) -> dict:
    """Read the agent's extraction JSON, normalise, and write the docs.

    Expects each file in output_dir to be either:
      * an extraction input with an added "extraction" key (the agent's output), or
      * a bare extraction list tagged with its "release" url.

    Writes locally (release/people/biodata JSON under OUTPUTS_DIR) unless
    write_prod is set, in which case it also PUTs to the prod collections.
    """
    summary = {"releases": 0, "people": 0, "biodata": 0, "skipped": 0, "prod": write_prod, "changes": []}
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    release_docs, people_docs, biodata_docs = [], [], []
    for name in sorted(os.listdir(output_dir)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(output_dir, name), encoding="utf-8") as fh:
            payload = json.load(fh)
        # Skip the collection files this same function writes (releases/people/
        # biodata.json are LISTS of docs) — they live in output_dir alongside the
        # per-release inputs, so a re-run must not try to read them as inputs.
        if not isinstance(payload, dict):
            summary["skipped"] += 1
            continue
        input_doc = payload if "fullText" in payload else payload.get("input", {})
        extraction = payload.get("extraction")
        if extraction is None:
            summary["skipped"] += 1
            continue
        rdoc = build_release_doc(input_doc or payload, extraction)
        release_docs.append(rdoc)
        pdocs = build_people_docs(input_doc or payload, extraction)
        people_docs.extend(pdocs)
        bdocs = build_biodata_docs(input_doc or payload, extraction)
        biodata_docs.extend(bdocs)
        summary["releases"] += 1
        summary["people"] += len(pdocs)
        summary["biodata"] += len(bdocs)

    _write_local("releases", release_docs)
    _write_local("people", people_docs)
    _write_local("biodata", biodata_docs)
    if write_prod:
        _put_prod("releases", release_docs)
        _put_prod("people", people_docs)
        _put_prod("biodata", biodata_docs)
    print(f"[nythiring] ingest: {summary['releases']} releases, {summary['people']} people, "
          f"{summary['biodata']} biodata "
          f"({'PROD' if write_prod else 'local only'})")
    return summary


def _dump_key(collection: str, doc: dict):
    """Dedup key per collection: releases by url, people by (release, person),
    biodata by person. Shared by the local writer and the dump sync so all
    three use one consistent key (people are per release+person, NOT per
    release — keying people by release alone would drop all but the first)."""
    if collection == "releases":
        return doc.get("release")
    if collection == "people":
        return (doc.get("release"), doc.get("person"))
    return doc.get("person")


def _write_local(collection: str, docs: list) -> None:
    path = os.path.join(OUTPUTS_DIR, f"{collection}.json")
    existing = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                existing = json.load(fh)
        except Exception:
            existing = []
    seen = {_dump_key(collection, d) for d in existing if isinstance(d, dict)}
    added = 0
    for d in docs:
        if not isinstance(d, dict):
            continue
        key = _dump_key(collection, d)
        if key not in seen:
            existing.append(d)
            seen.add(key)
            added += 1
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(existing, fh, indent=1, ensure_ascii=False)
    print(f"[nythiring] wrote {added}/{len(docs)} {collection} docs to {path}")


def _put_prod(collection: str, docs: list) -> None:
    if not docs:
        return
    for d in docs:
        if collection == "releases":
            filter_doc = {"release": d.get("release")}
        elif collection == "biodata":
            filter_doc = {"person": d.get("person")}
        else:  # people — keyed per release + person
            filter_doc = {"release": d.get("release"), "person": d.get("person")}
        _api_put(collection, filter_doc, {"$set": d})


# --------------------------------------------------------------------------- #
# Post-run: update the local dumps (the size question)
# --------------------------------------------------------------------------- #
def _read_dump(collection: str) -> list:
    """Load a local dump; on a corrupt/unreadable file, back it up and start
    fresh so a run can continue without losing the old data."""
    path = DUMPS[collection]
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except Exception as exc:
        backup = f"{path}.corrupt-{int(time.time())}"
        try:
            os.replace(path, backup)
            print(f"[nythiring] {collection} dump unreadable ({exc}); backed up "
                  f"to {backup}, starting fresh", file=sys.stderr)
        except Exception:
            pass
        return []


def _write_dump(collection: str, docs: list) -> None:
    with open(DUMPS[collection], "w", encoding="utf-8") as fh:
        json.dump(docs, fh, indent=1, ensure_ascii=False)


def _write_run_manifest(summary: dict) -> None:
    """Append a PII-free run record to the committable manifest.

    Counts and timestamps ONLY — never release text, personal data, or email
    addresses — so this file is safe to commit to the public repo even though
    the bulk dumps it summarises are not. Called by the incremental sync path.
    """
    data: dict = {"note": MANIFEST_NOTE, "runs": [], "last_updated": None}
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    runs = data.get("runs")
    if not isinstance(runs, list):
        runs = []
    record = {
        "date": time.strftime("%Y-%m-%d", time.gmtime()),
        "releases_added": (summary.get("releases") or {}).get("added", 0),
        "people_added": (summary.get("people") or {}).get("added", 0),
        "biodata_added": (summary.get("biodata") or {}).get("added", 0),
        "dump_totals": {c: (summary.get(c) or {}).get("total", 0) for c in COLLECTIONS},
    }
    if summary.get("note"):
        record["note"] = summary["note"]
    runs.append(record)
    data["runs"] = runs
    data["last_updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    print(f"[nythiring] wrote run manifest ({record['releases_added']} releases) "
          f"to {MANIFEST}")


def sync_dumps(from_dir: str = OUTPUTS_DIR, full: bool = False) -> dict:
    """Update the local automation/NYTHiring.*.json dumps after a run.

    Two paths, because of SIZE:

    * full=False (the NORMAL path) — INCREMENTAL merge. The run's new docs are
      already local (extraction_outputs/); merge just those into the dumps,
      deduped by key. NO GET — the local file grows by the run's delta (a few
      MB for ~190 releases), not the whole collection. This sidesteps the
      size concern entirely and is what a completed run should call.

    * full=True — GET the ENTIRE collection from the data service and rewrite
      the dump. This answers "can the dump update be done with GET requests":
      yes — but the response is the whole collection (releases alone is ~96MB),
      which is large, slow, and may exceed the service's response limits (it
      fail-softs to the 'Fail' string, leaving the dump untouched). It exists
      only as a fallback for a stale/corrupt dump; the normal path never needs
      it.

    The dumps are gitignored (real PII) — this is a LOCAL-only operation; it
    never writes to git and never needs credentials for the normal path.
    """
    summary: dict = {}
    for coll in COLLECTIONS:
        if full:
            try:
                docs = _api_aggregate(coll, [{"$match": {}}])
            except Exception as exc:
                print(f"[nythiring] full sync {coll}: {exc} — dump left untouched "
                      f"(the --full path needs NYTHiring_API + NYTHiring_VALIDATION "
                      f"in the env)", file=sys.stderr)
                summary[coll] = f"full-sync failed ({exc.__class__.__name__})"
                continue
            if not isinstance(docs, list):
                print(f"[nythiring] full sync {coll}: service returned "
                      f"{str(docs)[:40]!r} — dump left untouched", file=sys.stderr)
                summary[coll] = "full-sync failed (service 'Fail'/non-list)"
                continue
            _write_dump(coll, docs)
            summary[coll] = {"mode": "full", "total": len(docs)}
            continue
        src = os.path.join(from_dir, f"{coll}.json")
        if not os.path.exists(src):
            continue  # the run didn't produce this collection
        with open(src, encoding="utf-8") as fh:
            new_docs = json.load(fh)
        existing = _read_dump(coll)
        seen = {_dump_key(coll, d) for d in existing if isinstance(d, dict)}
        added = 0
        for d in new_docs:
            if not isinstance(d, dict):
                continue
            k = _dump_key(coll, d)
            if k not in seen:
                existing.append(d)
                seen.add(k)
                added += 1
        _write_dump(coll, existing)
        summary[coll] = {"mode": "incremental", "added": added, "total": len(existing)}
    if not full:
        _write_run_manifest(summary)
    print(f"[nythiring] sync-dumps ({'full' if full else 'incremental'}): {summary}")
    return summary


# --------------------------------------------------------------------------- #
# Maintenance: backfill the biodata gaps (legacy runs wrote people, not biodata)
# --------------------------------------------------------------------------- #
def _agent_doc_empty(doc: dict) -> bool:
    """True if this agent-format biodata doc's response carries no bio content.

    An earlier fill left these empty for people whose people-docs held the bio
    under drift keys; backfill-biodata now REPAIRS them instead of skipping
    anyone who already holds a (empty) biodata doc. Legacy docs (response a
    string, or choices-shaped) are not agent-format and carry their own
    content, so they return False — left alone.
    """
    resp = doc.get("response")
    if not isinstance(resp, dict):
        return False
    for k in ("announced role", "undergraduate degree", "undergraduate college",
              "graduate degree", "graduate college"):
        if str(resp.get(k) or "").strip():
            return False
    we = resp.get("work experience")
    if isinstance(we, list) and we:
        return False
    return True


def build_biodata_backfill(people_docs: list, biodata_docs: list, release_dates: dict | None = None) -> list[dict]:
    """The agent-format biodata docs MISSING or EMPTY in biodata_docs, rebuilt
    from the extractions the people docs already carry.

    Legacy runs wrote a people doc per person-per-release but never the
    matching biodata doc, so the biodata collection can hold far fewer people
    than the people collection. The extraction for those people already exists
    (normalised) in their people docs, so this repackages it into the agent
    biodata shape — no re-extraction, ZERO network calls, no credentials.

    Per person: the people doc with the most populated fields (announced role /
    degrees / colleges / work experience), tie-break by the most recent release
    pubDate (release_dates maps release url -> pubDate). Each people doc is run
    through normalize_person_doc first, so legacy docs stored under drift keys
    (e.g. "name" for person) are visible to the gap computation too. Empty
    strings become null (the contract's "or null"); work-experience "dates"
    survive only where the people doc kept them. is_staff_announcement is set
    true — grounded, not invented: people docs exist only for staff
    announcements (the extraction contract emits [] otherwise) and every people
    doc that carries the key has it true.
    """
    release_dates = release_dates or {}
    # A person whose biodata doc is missing OR empty both need a rebuild; only
    # a populated agent doc (or a legacy doc, which carries its own content)
    # counts as "already done".
    have = {str(d.get("person") or "").strip() for d in biodata_docs
            if isinstance(d, dict) and not _agent_doc_empty(d)}
    by_person: dict[str, list] = {}
    for d in people_docs:
        if not isinstance(d, dict):
            continue
        doc, _ = normalize_person_doc(d)
        name = str(doc.get("person") or "").strip()
        if name and name not in have:
            by_person.setdefault(name, []).append(doc)

    def populated(doc: dict) -> int:
        n = sum(1 for k in CANONICAL_PEOPLE_KEYS[1:6] if str(doc.get(k) or "").strip())
        we = doc.get("work experience")
        if isinstance(we, list) and we:
            n += 1
        return n

    def pick(docs: list) -> dict:
        return max(docs, key=lambda d: (populated(d), release_dates.get(str(d.get("release") or "").rstrip("/"), "")))

    def field(doc: dict, key: str):
        v = str(doc.get(key) or "").strip()
        return v or None

    generated_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    out = []
    for name in sorted(by_person):
        doc = pick(by_person[name])
        if populated(doc) == 0:
            continue  # nothing to repackage — leave any existing doc untouched
        work = []
        for entry in doc.get("work experience") or []:
            if isinstance(entry, dict):
                item = {"company": entry.get("company"), "role": entry.get("role")}
                if "dates" in entry:
                    item["dates"] = entry.get("dates")
                work.append(item)
            else:
                work.append(entry)  # never drop data
        out.append({
            "person": name,
            "response": {
                "person": name,
                "announced role": field(doc, "announced role"),
                "undergraduate degree": field(doc, "undergraduate degree"),
                "undergraduate college": field(doc, "undergraduate college"),
                "graduate degree": field(doc, "graduate degree"),
                "graduate college": field(doc, "graduate college"),
                "work experience": work,
                "is_staff_announcement": True,
            },
            "source_release": doc.get("release"),
            "extracted_by": "agent",
            "generated_at": generated_at,
        })
    return out


def backfill_biodata() -> dict:
    """Close the biodata gaps in the LOCAL dumps: rebuild the agent-format
    biodata docs missing — or left empty — for people whose people docs carry
    the extraction.

    Idempotent (a re-run finds nothing to rebuild and leaves the dump
    untouched), backs the dump up before writing
    (NYTHiring.biodata.json.bak-<ts>, gitignored), and appends a PII-free note
    record to run_manifest.json. Local-only: ZERO network calls, no credentials.
    """
    people_docs = _read_dump("people")
    biodata_docs = _read_dump("biodata")
    release_docs = _read_dump("releases")
    release_dates: dict = {}
    for d in release_docs:
        if isinstance(d, dict) and d.get("release"):
            release_dates[str(d["release"]).rstrip("/")] = d.get("pubDate") or ""
    new_docs = build_biodata_backfill(people_docs, biodata_docs, release_dates)
    if not new_docs:
        have = len({_dump_key("biodata", d) for d in biodata_docs if isinstance(d, dict)})
        print(f"[nythiring] backfill-biodata: no gaps — {have} people already have "
              f"biodata docs; dump untouched")
        return {"added": 0, "total": len(biodata_docs), "gaps": 0}
    src = DUMPS["biodata"]
    if os.path.exists(src):
        backup = f"{src}.bak-{int(time.time())}"
        shutil.copy2(src, backup)
        print(f"[nythiring] backed up biodata dump to {backup}")
    # A rebuilt doc REPLACES the empty doc for the same person (one doc per
    # person) instead of appending a duplicate; people with a populated or
    # legacy doc are never in new_docs, so they survive untouched.
    rebuilt = {d["person"] for d in new_docs}
    kept = [d for d in biodata_docs
            if str(d.get("person") or "").strip() not in rebuilt]
    _write_dump("biodata", kept + new_docs)
    summary = {
        "releases": {"added": 0, "total": len(release_docs)},
        "people": {"added": 0, "total": len(people_docs)},
        "biodata": {"added": len(new_docs), "total": len(kept) + len(new_docs)},
        "note": ("biodata backfill — agent-format docs rebuilt from the existing "
                 "people-doc extractions for people missing or holding an empty "
                 "biodata record (no new releases, zero network calls)"),
    }
    _write_run_manifest(summary)
    print(f"[nythiring] backfill-biodata: rebuilt {len(new_docs)} biodata docs "
          f"(dump total {len(kept) + len(new_docs)})")
    return summary


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "new"
    if cmd == "new":
        rows = load_csv_rows()
        processed = load_processed_urls()
        new = find_new_releases(rows, processed)
        for r in new:
            print("  ", r["urls"])
        return 0
    if cmd == "prepare":
        rows = load_csv_rows()
        processed = load_processed_urls()
        new = find_new_releases(rows, processed)
        prepare(new)
        return 0
    if cmd == "ingest":
        ingest()
        if "--sync" in argv[2:]:
            sync_dumps()  # merge the run into the big dumps in the same step
        return 0
    if cmd == "sync-dumps":
        sync_dumps(full="--full" in argv[2:])
        return 0
    if cmd == "backfill-biodata":
        backfill_biodata()
        return 0
    print(f"usage: {argv[0]} [new|prepare|ingest[--sync]|sync-dumps[--full]|backfill-biodata]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))