"""Load and validate scholarships.json.

Bad records are skipped (and reported) instead of crashing the app.
Optional fields get safe defaults so the rest of the code can rely on them.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

DATA_PATH = Path(__file__).parent / "scholarships.json"

AVAILABILITY_VALUES = {"Open", "Closed", "Unconfirmed"}
VERIFICATION_VALUES = {"verified", "partially_verified", "outdated_cycle", "unconfirmed"}

REQUIRED_TEXT = ("id", "name", "provider", "country", "availability", "official_url")
REQUIRED_LISTS = ("level", "study_destination", "nationality")

# Optional fields and the default used when they are missing.
DEFAULTS = {
    "fields": [],
    "domicile": ["Any"],
    "institution_type": ["Any"],
    "institution_categories": None,  # derived below when missing
    "institution_rule": "",
    "academic_rule": "",
    "field_rule": {"mode": "any"},
    "financial_need": False,
    "min_cgpa": None,
    "min_percentage": None,
    "academic_min_logic": "all",  # "all" = every threshold applies, "either" = one is enough
    "max_family_income": None,
    "requires_ielts": None,
    "requires_gre": False,
    "documents": [],
    "funding": "Funding details not recorded.",
    "deadline": None,
    "deadline_note": "",
    "application_url": "",
    "source_checked": None,
    "last_verified": None,
    "last_updated": None,
    "verification_status": "unconfirmed",
    "source_notes": "",
    "caveats": [],
    "manual_checks": [],
}


def parse_date(value):
    """Return a date for an ISO string (YYYY-MM-DD), else None."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _is_url(value) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def validate_record(raw) -> tuple[dict | None, list[str]]:
    """Validate one record. Returns (clean_record_or_None, problems)."""
    problems: list[str] = []
    if not isinstance(raw, dict):
        return None, ["record is not an object"]
    label = raw.get("id") or raw.get("name") or "unknown record"

    for key in REQUIRED_TEXT:
        if not isinstance(raw.get(key), str) or not raw.get(key).strip():
            problems.append(f"missing required text field '{key}'")
    for key in REQUIRED_LISTS:
        value = raw.get(key)
        if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
            problems.append(f"'{key}' must be a non-empty list of text values")
    if problems:
        return None, [f"{label}: {p}" for p in problems]

    if raw["availability"] not in AVAILABILITY_VALUES:
        return None, [f"{label}: availability must be one of {sorted(AVAILABILITY_VALUES)}"]
    if not _is_url(raw["official_url"]):
        return None, [f"{label}: official_url must start with http:// or https://"]

    record = {**{k: (v.copy() if isinstance(v, (list, dict)) else v) for k, v in DEFAULTS.items()}, **raw}

    # Soft problems: fix the value, keep the record, report it.
    if record["deadline"] and parse_date(record["deadline"]) is None:
        problems.append(f"{label}: deadline '{record['deadline']}' is not YYYY-MM-DD; treated as unpublished")
        record["deadline"] = None
    if record["application_url"] and not _is_url(record["application_url"]):
        problems.append(f"{label}: application_url is not a valid link; ignored")
        record["application_url"] = ""
    if record["verification_status"] not in VERIFICATION_VALUES:
        problems.append(f"{label}: unknown verification_status; treated as 'unconfirmed'")
        record["verification_status"] = "unconfirmed"
    for key in ("documents", "caveats", "fields", "domicile", "institution_type"):
        if not isinstance(record[key], list):
            problems.append(f"{label}: '{key}' should be a list; ignored")
            record[key] = DEFAULTS[key].copy() if isinstance(DEFAULTS[key], list) else []
    if not isinstance(record["field_rule"], dict) or record["field_rule"].get("mode") not in ("any", "include", "exclude"):
        problems.append(f"{label}: invalid field_rule; field of study not checked")
        record["field_rule"] = {"mode": "any"}
    if not isinstance(record["manual_checks"], list):
        record["manual_checks"] = []
    record["manual_checks"] = [
        c for c in record["manual_checks"] if isinstance(c, dict) and isinstance(c.get("text"), str)
    ]
    for key in ("min_cgpa", "min_percentage", "max_family_income"):
        if record[key] is not None and not isinstance(record[key], (int, float)):
            problems.append(f"{label}: '{key}' must be a number; ignored")
            record[key] = None
    if record["academic_min_logic"] not in ("all", "either"):
        record["academic_min_logic"] = "all"
    if not record["institution_categories"]:
        record["institution_categories"] = _guess_institution_categories(record["institution_type"])
        problems.append(f"{label}: institution_categories missing; derived from institution_type")
    return record, problems


def _guess_institution_categories(values: list[str]) -> list[str]:
    cats = []
    for v in values:
        low = v.lower()
        if "any" in low:
            cats.append("Any")
        elif "public" in low:
            cats.append("Public")
        elif "private" in low:
            cats.append("Private")
        elif "partner" in low:
            cats.append("Partner")
    return cats or ["Any"]


def load_scholarships(path: Path | str = DATA_PATH) -> tuple[list[dict], list[str]]:
    """Load the dataset. Always returns (records, problems); never raises."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"Scholarship file not found: {path.name}"]
    except json.JSONDecodeError as exc:
        return [], [f"{path.name} is not valid JSON (line {exc.lineno}, column {exc.colno})"]
    except OSError as exc:
        return [], [f"Could not read {path.name}: {exc}"]
    if not isinstance(raw, list):
        return [], [f"{path.name} must contain a list of scholarship records"]

    records, problems, seen = [], [], set()
    for item in raw:
        record, issues = validate_record(item)
        problems.extend(issues)
        if record is None:
            continue
        if record["id"] in seen:
            problems.append(f"{record['id']}: duplicate id; later record skipped")
            continue
        seen.add(record["id"])
        records.append(record)
    return records, problems


MONITOR_STATE_PATH = Path(__file__).parent / "monitoring" / "source_state.json"


def load_monitor_flags(path: Path | str = MONITOR_STATE_PATH) -> tuple[set[str], str | None]:
    """Read the monitoring state written by monitor.py.

    Returns (ids of scholarships whose source page changed and awaits human
    review, date of the last monitoring run). Missing or broken files give
    (set(), None): monitoring must never stop the app from working.
    """
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        sources = state.get("sources", {})
        flagged = {
            s["record_id"] for s in sources.values()
            if isinstance(s, dict) and s.get("change_pending") is True and s.get("record_id")
        }
        return flagged, state.get("last_run")
    except (OSError, ValueError, AttributeError, TypeError):
        return set(), None
