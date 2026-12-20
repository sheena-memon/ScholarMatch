# ScholarMatch PK

A scholarship discovery and matching app for students in Pakistan. A student enters their profile and ScholarMatch PK compares it with a structured scholarship database, then shows what they meet, what they don't, and what still needs checking, together with funding, deadlines, documents and official links.

Matching is **deterministic and rule-based**: no AI model decides eligibility. An optional **AI Scholarship Guidance** feature (Groq) explains the results in plain language. The app works fully without it, there are no user accounts, and no database server is needed.

## Main features
- Guided profile form (nationality, domicile, level, destination, field, institution type, CGPA **and** percentage, family income, financial need, English test, GRE). Optional fields can be left blank.
- Results with three clear statuses: **Potential match**, **Needs verification**, **Unlikely match**.
- Each scholarship card shows provider, destination, levels, availability, deadline, funding, eligibility overview, what matched, what did not, what to verify, documents checklist and official links, with a "View full details" section.
- Summary tiles plus working filters (status, destination, level, availability) and sorting (best fit, deadline, name).
- Optional **AI Scholarship Guidance**: per-scholarship explanation, what to check, application checklist and plain-language summary, plus a question box grounded in the database (see below).
- Weekly **official-source monitoring** (GitHub Actions) that flags changed or unreachable pages for human review.

## Project structure
```
app.py                      Streamlit interface (pages: home, profile form, results)
matching.py                 The matching rules (no Streamlit code)
ai_guidance.py              Optional Groq-powered guidance (prompts, safety checks, API calls)
data_loader.py              Loads and validates scholarships.json
ui.py                       CSS and HTML builders for cards and tiles
scholarships.json           The scholarship database
monitor.py                  Source-page monitoring script (standard library only)
monitoring/                 Created by monitor.py: source_state.json, report.md
.github/workflows/check-scholarships.yml   Weekly + manual monitoring workflow
.streamlit/config.toml      Colour theme
tests/                      Automated tests (pytest)
requirements.txt            App dependencies (streamlit, groq)
.gitignore                  Keeps secrets such as .streamlit/secrets.toml out of GitHub
requirements-dev.txt        Test dependency (pytest)
```

## Run it on your computer
```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
To run the tests: `pip install -r requirements-dev.txt` then `python -m pytest tests -q`.

## Deploy on Streamlit Community Cloud
1. Create a GitHub repository and upload **everything in this folder**, including the hidden `.github` and `.streamlit` folders. (On github.com: *Add file > Upload files*, and drag the whole folder contents in. If hidden folders don't appear in your file picker, use GitHub Desktop or `git`.)
2. Go to share.streamlit.io and sign in with GitHub.
3. Click **Create app**, choose your repository and branch, and set the main file to `app.py`.
4. Click **Deploy**. No secrets are required for the matching app itself. To switch on AI guidance, add your Groq key (next section).
5. In your repository open the **Actions** tab, choose **Check scholarship sources**, and click **Run workflow** once. This records the first baseline (see below). After that it runs every Monday.

If the Actions tab says workflows are disabled, click the button to enable them. The workflow needs permission to write: *Settings > Actions > General > Workflow permissions > Read and write permissions*.

## AI Scholarship Guidance (Groq)
After the results appear, each scholarship card has an **AI Scholarship Guidance** panel. When the student clicks **Generate AI guidance**, the app sends one request to Groq and shows four sections: why the scholarship appeared, what still needs checking, a personalised application checklist, and a plain-language summary. At the bottom of the results is **Ask about these scholarships**, where a student can ask a question about all scholarships or a single one.

**Safety rules built in**
- The rule-based engine alone decides the match status. The AI is given that status and may only explain it.
- The AI receives only the student's profile, the scholarship record and the engine's result, and is told to use nothing else, never to invent dates, amounts, documents or links, and to send students to the official page when something is not in the database. Any link in its answer that is not in the database is removed automatically.
- AI text is always labelled "AI-generated guidance" with a reminder to verify. Verified database details stay on the card.
- Requests are sent only when a student clicks; answers are cached for the session, and each session is limited to 25 AI requests to protect your free quota.
- Clicking sends the student's profile details to Groq. The panel says so.
- If the key is missing, the `groq` package is missing, or Groq returns an error (rate limit, network, timeout), the student sees a short message and the rest of the app keeps working.

**Add your key on Streamlit Community Cloud**
1. Create a free key at console.groq.com (API Keys).
2. Open your app on share.streamlit.io, click **Manage app > Settings > Secrets**.
3. Paste this, with your own key between the quotes, and click **Save**:
   ```toml
   GROQ_API_KEY = "your-key-here"
   ```
4. The app restarts. Open a results page and you should see the **Generate AI guidance** button instead of the "temporarily unavailable" message.

Optional: add `GROQ_MODEL = "model-id"` to the same Secrets box to switch models without changing code. The default is `openai/gpt-oss-120b`, which is on Groq's production model list. Groq retired the older `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` models in August 2026, so do not use those.

**Running locally with AI:** create `.streamlit/secrets.toml` with the same `GROQ_API_KEY = "..."` line. It is listed in `.gitignore`, so it will not be uploaded to GitHub. Never put the key in `app.py` or any other committed file.

## How matching works
Each scholarship is compared with the profile, one criterion at a time: nationality, education level, study destination, domicile, institution type, field of study, CGPA/percentage, family income, financial need, GRE, English test, application cycle, plus provider-specific checks listed in `manual_checks`.

Every criterion lands in one of three lists:
- **Met**: the profile satisfies a recorded requirement.
- **Not met**: the profile clearly fails a recorded mandatory requirement.
- **To verify**: information is missing, or the requirement can't be decided from the data we hold.

Overall status: any "not met" gives **Unlikely match**; otherwise any "to verify" gives **Needs verification**; otherwise **Potential match**. Missing information is never treated as a failure. No match percentage is shown because no defensible formula exists; each card instead shows plain counts ("5 requirements met, 0 not met, 2 to verify").

Details worth knowing:
- **Availability** is shown separately from fit. A closed scholarship can still be a "Potential match" (you'd be eligible when it reopens); the card says it is closed. An *Unconfirmed* cycle always means "Needs verification". A scholarship recorded as *Open* whose deadline has passed is shown as "Deadline passed" and needs verification.
- **PEEF** uses `"academic_min_logic": "either"`: the form says 60% *or* CGPA 2.5, so meeting one is enough.
- Choosing "Other / not sure" for domicile, or "Open to any destination", produces "to verify" items rather than failures.

## How the scholarship database is structured
`scholarships.json` is a list of records. The original fields are unchanged; version 2 **added** these fields:

| Field | Purpose |
|---|---|
| `field_rule` | `{"mode": "any"}`, `{"mode": "include", "categories": [...]}` or `{"mode": "exclude", "categories": [...]}`, using the form's field names |
| `institution_categories` | `["Public"]`, `["Partner"]`, `["Private"]` or `["Any"]` |
| `academic_min_logic` | `"all"` (default) or `"either"` when CGPA and percentage are alternatives |
| `manual_checks` | Provider requirements the engine can't test. Each has `text` and `critical` (critical ones make the status "Needs verification"); optional `levels` and `requires_profile` limit when they apply |
| `last_verified`, `last_updated` | Dates a person last verified / edited the record |
| `verification_status` | `verified`, `partially_verified`, `outdated_cycle` or `unconfirmed` |

Required fields: `id`, `name`, `provider`, `country`, `availability` (`Open`, `Closed`, `Unconfirmed`), `official_url`, and non-empty lists `level`, `study_destination`, `nationality`. Everything else is optional and gets a safe default. Records that fail validation are skipped and listed under "Data notes for maintainers" in the app instead of crashing it.

Notes on the migration: the DAAD record lists nationality as "Pakistan" (not "Pakistani"); the engine treats these as the same. I added "Mathematics" to the field list because DAAD names it separately. `verification_status` values were derived from each record's existing source notes, and `last_verified` was set to the existing `source_checked` date. No deadlines, availability values, eligibility rules or URLs were changed.

## How periodic monitoring works
```
official pages -> weekly check -> fingerprint compare -> flagged for review -> a person updates the record
```
`monitor.py` reads `official_url` and `application_url` from every record, downloads each page, strips scripts/styles/markup, normalises whitespace and case, and stores a SHA-256 fingerprint. It compares that with the **baseline**: the fingerprint from the last time a person reviewed the page.

| Result | Meaning |
|---|---|
| Baseline recorded | First check of that page; nothing to compare yet |
| No change | Same text as the reviewed version |
| Changed | Text differs; **a person must review** (stays flagged until acknowledged) |
| Could not be checked | Page unreachable, blocked or errored; reported, never treated as unchanged |

Outputs: `monitoring/report.md` (table with scholarship, source, check date, result, change detected, manual review required) and `monitoring/source_state.json`. The workflow commits both, adds the report to the run summary, and opens **one** GitHub Issue titled "Scholarship sources need review". It does not create duplicates: if the open issue already describes the same findings it does nothing, if the findings changed it updates the issue, and when nothing needs review any open issue is closed.

**What it can detect:** visible-text changes on reachable pages and PDFs, broken or moved pages, pages that block automated requests.
**What it cannot do:** tell *what* changed or whether a deadline or rule changed (menus, footers and news items also trigger it), verify that a scholarship is open, read pages that need JavaScript or a login (these are reported as failed or "very little text"), or edit your data. It never edits `scholarships.json`.

### Reviewing and updating records
1. Open the issue (or `monitoring/report.md`) and visit each flagged page.
2. If the official page confirms a change, edit the record in `scholarships.json` (deadline, `availability`, links, eligibility). Only set a deadline or `"availability": "Open"` when an official source confirms it; use `Unconfirmed` otherwise.
3. Update `source_checked`, `last_verified`, `last_updated` and `verification_status`.
4. Run `python monitor.py --acknowledge <scholarship id>` (or `all`), which marks the current page version as reviewed.
5. Run `python -m pytest tests -q`, then commit `scholarships.json` and `monitoring/source_state.json`.

Cards show a "page changed since last review" notice while a change is pending, and a "last verified N days ago" notice after 60 days.

## Known limitations
- Six curated records: a starter dataset, not a complete catalogue.
- Several records are unconfirmed or from a past cycle (HEC need-based, DAAD, PEEF 2025–26). They are marked as such and never shown as open.
- Eligibility details that need documents or judgement (years of education, age, language scores, GRE score levels, university participation) are shown as "to verify", not decided.
- Monitoring has not been run against the live official sites from the development environment (they were not reachable there); run the workflow once to confirm each page can be fetched. Some government sites block automated requests and will show as "could not be checked".
- The result pages' appearance was not visually reviewed in a browser during development; check it after deploying.
- AI guidance needs a Groq key and internet access, depends on Groq's free-tier limits, and can still make mistakes despite the safeguards; it has been tested with a simulated client, not live (see the project notes).
- No accounts, saved searches or application submission.
