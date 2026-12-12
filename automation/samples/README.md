# NYTHiring extraction — synthetic samples

These files demonstrate the **document shapes** the pipeline writes to the
three `NYTHiring` collections. They are **synthetic** — invented names,
schools, and companies — so this PUBLIC repo carries no real people's data.
The real dumps (`NYTHiring.releases.json`, `NYTHiring.people.json`,
`NYTHiring.biodata.json`) and the secrets-bearing `notebook.py` are
gitignored on purpose.

- `release.synthetic.json`  — one `releases` collection doc (release fields +
  the agent's `extraction`).
- `people.synthetic.json`   — one `people` collection doc (canonical keys).
- `people.drift.synthetic.json` — the SAME person as the LLM would *actually*
  have emitted with schema drift (`announced_role`, `work_experience`,
  `ann,ounced role`, …). `nythiring_pipeline.normalize_person_doc()` maps
  every one of those back to the canonical keys in `people.synthetic.json`
  and preserves any unknown key untouched.
- `biodata.synthetic.json`  — one `biodata` collection doc.

The procedure (how the agent produces the extraction, the full contract, and
the run commands) lives in the `nythiring-extraction` skill and in the
docstring of `nythiring_pipeline.py`.