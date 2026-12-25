#!/usr/bin/env python3
"""Build the NYT hiring-pipeline breakdown CSVs from the (secret, gitignored)
NYTHiring people dump.

WHAT THIS DOES
    Reads automation/NYTHiring.people.json — one doc per (release, person),
    carrying each announced hire's undergraduate college, graduate college and
    work experience — and writes THREE AGGREGATE csvs:

        analysis/nyt_hiring_undergrad_colleges.csv   college, count
        analysis/nyt_hiring_grad_colleges.csv        college, count
        analysis/nyt_hiring_prior_employers.csv      employer, count

    Each row is a COUNT OF PEOPLE (de-duplicated per person), never a person.
    This repo is PUBLIC and the dump carries real journalists' PII (names,
    ~3,800 email addresses, colleges, hometowns). Only group-level aggregates
    are ever written to a committed file — the same class of number Nieman
    Lab published. The raw dump stays gitignored.

DE-DUPLICATION
    People docs are per (release, person), so a hire announced in two releases
    appears twice. We group by a normalised person-name key and keep, per
    person, the single most-populated doc (most non-empty college / work-exp /
    degree fields), tie-break = first occurrence. Same keying idea as the
    pipeline's backfill-biodata. Name-key imperfection (same-name people,
    spelling drift) is a known, documented limitation.

NORMALISATION (documented, conservative)
    * Keys: the dump's known drift variants are folded to canonical fields
      (undergraduate college / undergraduate_college, graduate college /
      "graduate t college" / graduate_college, work experience /
      work_experience, person / name).
    * College strings: trimmed + internal whitespace collapsed. Placeholder
      values ("Not specified", "N/A", "None", "null", "") are EXCLUDED from
      the school csvs (they are not schools); the excluded count is reported.
    * Employers: trimmed; a company whose name contains "New York Times"
      (case-insensitive) is NYT-internal experience and is EXCLUDED from the
      prior-employers csv (it is the current employer, not a "past outlet");
      the excluded count is reported. Near-duplicate outlets that are NOT
      merged (kept honest as-is): Bloomberg / Bloomberg News,
      BuzzFeed / BuzzFeed News.

NO network, NO credentials, stdlib only.

USAGE
    python3 analysis/build_hiring_pipelines.py [PEOPLE_DUMP] [OUT_DIR]
    # defaults: ~/Sites/releases/automation/NYTHiring.people.json
    #           <repo>/analysis
"""
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

DEFAULT_DUMP = os.path.expanduser(
    "~/Sites/releases/automation/NYTHiring.people.json")

# Placeholder college values that are not schools.
PLACEHOLDERS = {"not specified", "n/a", "na", "none", "null", "", "-"}

# Canonical field lookup: try each known drift variant in order.
UG_COLLEGE_KEYS = ("undergraduate college", "undergraduate_college")
GR_COLLEGE_KEYS = ("graduate college", "graduate t college", "graduate_college")
WE_KEYS = ("work experience", "work_experience")
PERSON_KEYS = ("person", "name")


def _first(d, keys):
    """First non-empty value among the drift-variant keys."""
    for k in keys:
        v = d.get(k)
        if v not in (None, "", []):
            return v
    return None


def _norm_name(name):
    """Normalised person-name key for de-duplication (trim, collapse, fold)."""
    if not name:
        return ""
    return re.sub(r"\s+", " ", str(name)).strip().casefold()


def _clean_college(v):
    """Trim + collapse whitespace; return '' for placeholders."""
    if v is None:
        return ""
    s = re.sub(r"\s+", " ", str(v)).strip()
    if s.casefold() in PLACEHOLDERS:
        return ""
    return s


def _is_nyt_internal(company):
    return "new york times" in str(company).casefold()


def _populated_score(d):
    """How much useful bio signal a doc carries (for the per-person pick)."""
    score = 0
    if _clean_college(_first(d, UG_COLLEGE_KEYS)):
        score += 2
    if _clean_college(_first(d, GR_COLLEGE_KEYS)):
        score += 2
    we = _first(d, WE_KEYS)
    if isinstance(we, list) and any(
            isinstance(w, dict) and (w.get("company") or w.get("Company"))
            for w in we):
        score += 3
    if _first(d, ("undergraduate degree", "undergraduate_degree")):
        score += 1
    if _first(d, ("graduate degree", "graduate_degree")):
        score += 1
    return score


def main():
    dump_path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
        "NYTHiring_PEOPLE_DUMP", DEFAULT_DUMP)
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.environ.get(
        "NYTHiring_OUT_DIR",
        os.path.join(os.path.dirname(os.path.abspath(__file__))))

    if not os.path.exists(dump_path):
        sys.exit(f"people dump not found: {dump_path}")
    docs = json.load(open(dump_path))
    if not isinstance(docs, list):
        sys.exit("people dump is not a JSON list")

    # --- de-duplicate per person: keep the most-populated doc -------------
    by_person = defaultdict(list)
    for i, d in enumerate(docs):
        if not isinstance(d, dict):
            continue
        by_person[_norm_name(_first(d, PERSON_KEYS))].append((i, d))

    people = []
    for key, occurrences in by_person.items():
        # most-populated doc; tie-break = first occurrence (stable)
        best = min(occurrences, key=lambda t: (-_populated_score(t[1]), t[0]))
        people.append(best[1])

    # --- aggregate ---------------------------------------------------------
    ug = Counter()
    gr = Counter()
    emp = Counter()
    ug_excluded = gr_excluded = emp_nyt_excluded = 0
    people_with_ug = people_with_gr = people_with_emp = 0

    for d in people:
        u = _clean_college(_first(d, UG_COLLEGE_KEYS))
        g = _clean_college(_first(d, GR_COLLEGE_KEYS))
        if u:
            ug[u] += 1
            people_with_ug += 1
        elif _first(d, UG_COLLEGE_KEYS):
            ug_excluded += 1  # present but a placeholder
        if g:
            gr[g] += 1
            people_with_gr += 1
        elif _first(d, GR_COLLEGE_KEYS):
            gr_excluded += 1

        we = _first(d, WE_KEYS)
        if isinstance(we, list):
            seen_company = False
            for w in we:
                if not isinstance(w, dict):
                    continue
                c = w.get("company") or w.get("Company")
                if not c:
                    continue
                cs = re.sub(r"\s+", " ", str(c)).strip()
                if not cs:
                    continue
                if _is_nyt_internal(cs):
                    emp_nyt_excluded += 1
                    continue
                emp[cs] += 1
                seen_company = True
            if seen_company:
                people_with_emp += 1

    os.makedirs(out_dir, exist_ok=True)

    def write_csv(name, counter):
        path = os.path.join(out_dir, name)
        with open(path, "w", newline="") as f:
            wtr = csv.writer(f)
            wtr.writerow(["name", "count"])
            for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])):
                wtr.writerow([k, v])
        return path

    p1 = write_csv("nyt_hiring_undergrad_colleges.csv", ug)
    p2 = write_csv("nyt_hiring_grad_colleges.csv", gr)
    p3 = write_csv("nyt_hiring_prior_employers.csv", emp)

    # --- report (NO person-level data) ------------------------------------
    print(f"people docs:            {len(docs)}")
    print(f"distinct people:        {len(people)}")
    print(f"people w/ undergrad:    {people_with_ug}  (placeholder excluded: {ug_excluded})")
    print(f"people w/ grad:         {people_with_gr}  (placeholder excluded: {gr_excluded})")
    print(f"people w/ prior emp:    {people_with_emp}  (NYT-internal rows excluded: {emp_nyt_excluded})")
    print(f"distinct undergrad colleges: {len(ug)}")
    print(f"distinct grad colleges:      {len(gr)}")
    print(f"distinct prior employers:    {len(emp)}")
    print("wrote:")
    for p in (p1, p2, p3):
        print("  ", p)


if __name__ == "__main__":
    main()