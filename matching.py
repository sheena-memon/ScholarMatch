"""ScholarMatch PK matching engine.

Pure Python, deterministic, no AI. Every scholarship is compared with the
student's profile, criterion by criterion. Each criterion ends up in one of
three buckets:

    met        - the profile satisfies a requirement recorded in the dataset
    unmet      - the profile clearly fails a recorded mandatory requirement
    to_verify  - information is missing, or the requirement cannot be decided
                 from the data we hold

Overall status:
    any unmet            -> "Unlikely match"
    else any to_verify   -> "Needs verification"
    else                 -> "Potential match"

Missing information is never treated as a failure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from data_loader import parse_date

POTENTIAL = "Potential match"
VERIFY = "Needs verification"
UNLIKELY = "Unlikely match"
STATUS_ORDER = {POTENTIAL: 0, VERIFY: 1, UNLIKELY: 2}

ANY_DESTINATION = "Open to any destination"
DOMICILE_UNKNOWN = "Other / not sure"
CLOSING_SOON_DAYS = 30
STALE_AFTER_DAYS = 60

NATIONALITY_ALIASES = {"pakistan": "pakistani"}


@dataclass
class Profile:
    nationality: str = "Pakistani"
    level: str = "Undergraduate"
    destination: str = ANY_DESTINATION
    domicile: str = DOMICILE_UNKNOWN
    institution_type: str = "Any"  # Public / Private / Partner / Any
    field: str = "Other / undecided"
    academic_status: str = "Planning to apply"
    cgpa: float | None = None
    percentage: float | None = None
    monthly_income: int | None = None
    financial_need: str = "Not sure"  # Yes / No / Not sure
    has_english_test: bool = False
    has_gre: bool = False


@dataclass
class Check:
    criterion: str
    text: str


@dataclass
class MatchResult:
    scholarship: dict
    status: str
    met: list[Check] = field(default_factory=list)
    unmet: list[Check] = field(default_factory=list)
    to_verify: list[Check] = field(default_factory=list)
    reminders: list[str] = field(default_factory=list)
    availability: str = "Unconfirmed"  # effective availability label
    days_to_deadline: int | None = None
    deadline_passed: bool = False
    days_since_verified: int | None = None


def validate_profile(p: Profile) -> list[str]:
    """Return human-readable problems with a profile (empty list = fine)."""
    errors = []
    if p.cgpa is not None and not 0 <= p.cgpa <= 4.0:
        errors.append("CGPA must be between 0 and 4.0.")
    if p.percentage is not None and not 0 <= p.percentage <= 100:
        errors.append("Percentage must be between 0 and 100.")
    if p.monthly_income is not None and p.monthly_income < 0:
        errors.append("Family income cannot be negative.")
    if p.financial_need not in ("Yes", "No", "Not sure"):
        errors.append("Choose whether you need financial assistance.")
    return errors


def _join(values) -> str:
    values = list(values)
    if len(values) <= 2:
        return " or ".join(values)
    return ", ".join(values[:-1]) + " or " + values[-1]


# ---------------------------------------------------------------- criteria

def _check_nationality(s, p, met, unmet, verify):
    listed = {NATIONALITY_ALIASES.get(n.strip().lower(), n.strip().lower()) for n in s["nationality"]}
    has_other_group = any(n.startswith("other") for n in listed)
    mine = NATIONALITY_ALIASES.get(p.nationality.strip().lower(), p.nationality.strip().lower())
    if "any" in listed:
        met.append(Check("Nationality", "No nationality restriction."))
    elif mine in listed:
        met.append(Check("Nationality", f"Open to {p.nationality} applicants."))
    elif mine == "other" and has_other_group:
        verify.append(Check("Nationality", "Open to some other nationalities; confirm yours is on the provider's eligible-country list."))
    else:
        named = _join(n for n in s["nationality"] if not n.lower().startswith("other"))
        unmet.append(Check("Nationality", f"Listed for {named} nationals; you selected {p.nationality}."))


def _check_level(s, p, met, unmet, verify):
    if p.level in s["level"]:
        met.append(Check("Education level", f"Offered for {p.level} study."))
    else:
        unmet.append(Check("Education level", f"Offered for {_join(s['level'])} study; you selected {p.level}."))


def _check_destination(s, p, met, unmet, verify):
    dests = s["study_destination"]
    if p.destination == ANY_DESTINATION:
        verify.append(Check("Study destination", f"For study in {_join(dests)}; confirm you are open to this destination."))
    elif p.destination in dests:
        met.append(Check("Study destination", f"Funds study in {p.destination}."))
    else:
        unmet.append(Check("Study destination", f"Funds study in {_join(dests)}; you selected {p.destination}."))


def _check_domicile(s, p, met, unmet, verify):
    listed = s["domicile"]
    if "Any" in listed:
        met.append(Check("Domicile", "No domicile restriction."))
    elif p.domicile in listed:
        met.append(Check("Domicile", f"Your {p.domicile} domicile meets the requirement."))
    elif p.domicile == DOMICILE_UNKNOWN:
        verify.append(Check("Domicile", f"Requires {_join(listed)} domicile; confirm whether you hold one."))
    else:
        unmet.append(Check("Domicile", f"Requires {_join(listed)} domicile; you selected {p.domicile}."))


def _check_institution(s, p, met, unmet, verify):
    cats = s["institution_categories"]
    required = _join(cats)
    if "Any" in cats:
        met.append(Check("Institution type", "No institution-type restriction."))
    elif p.institution_type in cats:
        met.append(Check("Institution type", f"A {p.institution_type.lower()} institution is accepted."))
    elif p.institution_type == "Any":
        verify.append(Check("Institution type", f"Requires a {required.lower()} institution; confirm yours qualifies."))
    elif p.institution_type == "Partner" or "Partner" in cats:
        # Partner status overlaps with public/private, so it cannot be ruled out.
        verify.append(Check("Institution type", f"Requires a {required.lower()} institution; confirm with your institution."))
    else:
        unmet.append(Check("Institution type", f"Requires a {required.lower()} institution; you selected {p.institution_type.lower()}."))


def _check_field(s, p, met, unmet, verify):
    rule = s["field_rule"]
    mode, cats = rule.get("mode", "any"), rule.get("categories", [])
    if mode == "any":
        met.append(Check("Field of study", "No field restriction recorded."))
    elif p.field in ("Other / undecided", "Other", ""):
        verify.append(Check("Field of study", f"Field-specific ({_join(cats)}); choose your field to check."))
    elif mode == "include":
        if p.field in cats:
            met.append(Check("Field of study", f"{p.field} is an eligible field."))
        else:
            unmet.append(Check("Field of study", f"Open to {_join(cats)} only; you selected {p.field}."))
    elif mode == "exclude":
        if p.field in cats:
            unmet.append(Check("Field of study", f"{p.field} is excluded."))
        else:
            met.append(Check("Field of study", f"{p.field} is not excluded."))


def _check_academics(s, p, met, unmet, verify):
    thresholds = []  # (label, student value, minimum, suffix)
    if s["min_cgpa"] is not None:
        thresholds.append(("CGPA", p.cgpa, s["min_cgpa"], ""))
    if s["min_percentage"] is not None:
        thresholds.append(("percentage", p.percentage, s["min_percentage"], "%"))
    if not thresholds:
        return

    def show(v, suf):
        return f"{v:g}{suf}"

    if s["academic_min_logic"] == "either" and len(thresholds) > 1:
        passed = [t for t in thresholds if t[1] is not None and t[1] >= t[2]]
        missing = [t for t in thresholds if t[1] is None]
        wanted = " or ".join(f"{t[0]} {show(t[2], t[3])}" for t in thresholds)
        if passed:
            t = passed[0]
            met.append(Check("Academic result", f"Your {t[0]} of {show(t[1], t[3])} meets the minimum ({wanted}; either is enough)."))
        elif missing:
            names = " or ".join(t[0] for t in missing)
            verify.append(Check("Academic result", f"Minimum is {wanted} (either is enough); enter your {names} to check."))
        else:
            unmet.append(Check("Academic result", f"Your results are below the minimum of {wanted}."))
        return

    for label, value, minimum, suf in thresholds:
        name = f"Academic result ({label})" if len(thresholds) > 1 else "Academic result"
        if value is None:
            verify.append(Check(name, f"Enter your {label} to check the listed minimum of {show(minimum, suf)}."))
        elif value >= minimum:
            met.append(Check(name, f"Your {label} of {show(value, suf)} meets the minimum of {show(minimum, suf)}."))
        else:
            unmet.append(Check(name, f"Your {label} of {show(value, suf)} is below the listed minimum of {show(minimum, suf)}."))


def _check_income(s, p, met, unmet, verify):
    limit = s["max_family_income"]
    if limit is None:
        return
    if p.monthly_income is None:
        verify.append(Check("Family income", f"Enter your family income to check the published limit of Rs. {limit:,} per month."))
    elif p.monthly_income > limit:
        unmet.append(Check("Family income", f"Your reported income of Rs. {p.monthly_income:,} per month is above the published limit of Rs. {limit:,}."))
    else:
        met.append(Check("Family income", f"Your reported income of Rs. {p.monthly_income:,} per month is within the Rs. {limit:,} limit."))


def _check_financial_need(s, p, met, unmet, verify):
    if not s["financial_need"]:
        return
    if p.financial_need == "Yes":
        met.append(Check("Financial need", "Intended for students with financial need; the provider assesses need officially."))
    elif p.financial_need == "No":
        unmet.append(Check("Financial need", "Intended for applicants with financial need."))
    else:
        verify.append(Check("Financial need", "Intended for students with financial need, which the provider assesses; check how it is evaluated."))


def _check_tests(s, p, met, unmet, verify):
    if s["requires_gre"]:
        if p.has_gre:
            met.append(Check("GRE", "You have taken the GRE General Test."))
        else:
            verify.append(Check("GRE", "The GRE General Test is required and you have not marked it as taken."))
    if s["requires_ielts"] is True:
        if p.has_english_test:
            met.append(Check("English test", "You have an English-language test score."))
        else:
            verify.append(Check("English test", "An English-language test is required; check which test and score the provider accepts."))


def _check_availability(s, p, today, verify):
    """Return (effective availability label, deadline_passed, days_to_deadline)."""
    deadline = parse_date(s["deadline"])
    days = (deadline - today).days if deadline else None
    avail = s["availability"]
    if avail == "Open":
        if deadline and days < 0:
            verify.append(Check("Application cycle", f"Recorded as open, but its deadline ({deadline:%d %b %Y}) has passed; check the provider for an extension or the next cycle."))
            return "Deadline passed", True, days
        if not deadline:
            verify.append(Check("Application cycle", "No confirmed deadline is recorded; check the provider's page."))
        return "Open", False, days
    if avail == "Unconfirmed":
        note = f" {s['deadline_note']}" if s["deadline_note"] else ""
        verify.append(Check("Application cycle", f"The current application cycle is not confirmed.{note}"))
        return "Unconfirmed", False, None
    return "Closed", bool(deadline and days < 0), days


def assess(s: dict, p: Profile, today: date | None = None) -> MatchResult:
    """Compare one validated scholarship record with a profile."""
    today = today or date.today()
    met: list[Check] = []
    unmet: list[Check] = []
    verify: list[Check] = []

    for check in (_check_nationality, _check_level, _check_destination, _check_domicile,
                  _check_institution, _check_field, _check_academics, _check_income,
                  _check_financial_need, _check_tests):
        check(s, p, met, unmet, verify)
    availability, passed, days = _check_availability(s, p, today, verify)

    reminders = []
    for mc in s["manual_checks"]:
        if mc.get("levels") and p.level not in mc["levels"]:
            continue
        needs = mc.get("requires_profile")
        if needs and not getattr(p, needs, False):
            continue
        if mc.get("critical"):
            verify.append(Check("Provider requirement", mc["text"]))
        else:
            reminders.append(mc["text"])

    status = UNLIKELY if unmet else VERIFY if verify else POTENTIAL
    verified_on = parse_date(s["last_verified"] or s["source_checked"])
    return MatchResult(
        scholarship=s, status=status, met=met, unmet=unmet, to_verify=verify,
        reminders=reminders, availability=availability, days_to_deadline=days,
        deadline_passed=passed,
        days_since_verified=(today - verified_on).days if verified_on else None,
    )


def evaluate_all(records: list[dict], p: Profile, today: date | None = None) -> list[MatchResult]:
    return [assess(s, p, today) for s in records]


_AVAIL_ORDER = {"Open": 0, "Unconfirmed": 1, "Deadline passed": 2, "Closed": 3}


def sort_results(results: list[MatchResult], mode: str = "Best fit") -> list[MatchResult]:
    """Sort results. 'Best fit' = status, then availability, then nearest deadline."""
    def deadline_key(r):
        d = r.days_to_deadline
        return (0, d) if d is not None and d >= 0 else (1, 0)

    if mode == "Deadline (soonest first)":
        return sorted(results, key=lambda r: (deadline_key(r), STATUS_ORDER[r.status], r.scholarship["name"]))
    if mode == "Name (A to Z)":
        return sorted(results, key=lambda r: r.scholarship["name"].lower())
    return sorted(results, key=lambda r: (STATUS_ORDER[r.status], _AVAIL_ORDER.get(r.availability, 9),
                                         deadline_key(r), r.scholarship["name"]))
