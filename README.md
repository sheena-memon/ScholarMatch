# ScholarMatch PK — Prototype v3

A Streamlit scholarship discovery and preliminary matching prototype for students.

## What it does
- Collects a student profile (nationality, level, destination, domicile, institution type, field, academic details, financial need and test status).
- Compares the profile against structured scholarship records using transparent Python rules.
- Shows match status, reasons, missing information, funding summary, deadline/availability labels, documents checklist and official links.
- Keeps source notes and caveats visible so users can verify details.

## Run locally
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud
1. Create a GitHub repository and upload `app.py`, `scholarships.json`, and `requirements.txt`.
2. Sign in to Streamlit Community Cloud with GitHub.
3. Create an app, select the repository/branch, and set `app.py` as the main file.
4. Deploy.

No API key is required. The core matching engine is deterministic and works without an AI API.

## Important limitations
- This is a hackathon prototype, not an exhaustive or authoritative scholarship database.
- Records were checked on 19 Dec 2026 against the official sources listed in `scholarships.json`. Deadlines/status can change.
- The Chinese Government Scholarship 2027–28 record currently shows an HEC deadline of 5 Jan 2027; verify immediately on HEC before relying on it.
- HEC Need-Based eligibility depends on participating universities and institutional financial-need assessment.
- DAAD Pakistan eligibility must be confirmed in the DAAD country selector/database.
- PEEF record refers to the 2025–26 Master's form only; it is not proof that a 2026–27 cycle is open.
- Match labels are preliminary and must never be presented as guaranteed eligibility or award.
- No automatic live status checker, login, user accounts, file upload, or application submission is implemented yet.

## Updating the database
Edit `scholarships.json`. Each record includes:
- `official_url`, `application_url`
- `source_checked`, `source_notes`
- `availability`, `deadline`, `deadline_note`
- eligibility fields and `caveats`

Only set a deadline or `availability: Open` when confirmed on an official provider source. Use `Unconfirmed` when the provider has not published a current cycle or the evidence is incomplete.
