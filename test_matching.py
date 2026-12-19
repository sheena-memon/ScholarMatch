from datetime import date

import pytest

from data_loader import load_scholarships
from matching import (ANY_DESTINATION, DOMICILE_UNKNOWN, POTENTIAL, UNLIKELY, VERIFY, Profile, assess,
                      evaluate_all, sort_results, validate_profile)

TODAY = date(2026, 12, 20)
RECORDS = {r["id"]: r for r in load_scholarships()[0]}
HEC, CHINA, FUL, DAAD, PEEF, SSESP = (RECORDS[k] for k in (
    "hec_need_based_undergraduate", "china_government_scholarship_2027_28", "usefp_fulbright_2027",
    "daad_stem_masters_2027", "peef_masters_2025_26", "sindh_school_education_scholarship_2026_27"))


def run(s, **kw):
    return assess(s, Profile(**kw), TODAY)


def crit(checks):
    return {c.criterion for c in checks}


# ---- the three statuses -------------------------------------------------
def test_potential_match_china_open_cycle():
    r = run(CHINA, level="Master's", destination="China")
    assert r.status == POTENTIAL and not r.unmet and not r.to_verify
    assert r.availability == "Open" and r.days_to_deadline == 16


def test_potential_match_even_when_cycle_closed_but_availability_reported():
    r = run(SSESP, level="Secondary", destination="Pakistan", domicile="Sindh", institution_type="Partner")
    assert r.status == POTENTIAL and r.availability == "Closed"


def test_needs_verification_when_info_missing_or_cycle_unconfirmed():
    r = run(DAAD, level="Master's", destination="Germany", field="Computer Science")
    assert r.status == VERIFY and not r.unmet
    assert "Provider requirement" in crit(r.to_verify) and "Application cycle" in crit(r.to_verify)


def test_unlikely_when_mandatory_requirement_clearly_fails():
    assert run(DAAD, level="Master's", destination="Germany", field="Business").status == UNLIKELY
    assert run(CHINA, level="Master's", destination="Germany").status == UNLIKELY
    assert run(CHINA, level="Master's", destination="China", nationality="Other").status == UNLIKELY


# ---- nationality (the old app wrongly rejected Pakistanis for DAAD) ----
def test_pakistani_accepted_for_daad_and_other_nationality_needs_checking():
    assert "Nationality" in crit(run(DAAD, level="Master's", destination="Germany", field="Engineering").met)
    r = run(DAAD, nationality="Other", level="Master's", destination="Germany", field="Engineering")
    assert "Nationality" in crit(r.to_verify) and not r.unmet


# ---- CGPA / percentage ---------------------------------------------------
PEEF_BASE = dict(level="Master's", destination="Pakistan", domicile="Punjab", institution_type="Partner",
                 financial_need="Yes", monthly_income=50000)


def test_peef_either_threshold_is_enough():
    assert "Academic result" in crit(run(PEEF, cgpa=2.0, percentage=65, **PEEF_BASE).met)
    assert "Academic result" in crit(run(PEEF, cgpa=3.0, **PEEF_BASE).met)
    assert "Academic result" in crit(run(PEEF, percentage=60, **PEEF_BASE).met)  # boundary is inclusive


def test_peef_fails_only_when_all_provided_results_are_below():
    assert "Academic result" in crit(run(PEEF, cgpa=2.0, percentage=55, **PEEF_BASE).unmet)
    only_low_cgpa = run(PEEF, cgpa=2.0, **PEEF_BASE)  # percentage unknown: could still qualify
    assert "Academic result" in crit(only_low_cgpa.to_verify) and not only_low_cgpa.unmet


def test_missing_grades_are_verification_not_failure():
    r = run(PEEF, **PEEF_BASE)
    assert r.status == VERIFY and not r.unmet


# ---- income, need, domicile, institution --------------------------------
def test_income_and_need_rules():
    assert run(PEEF, cgpa=3, **{**PEEF_BASE, "monthly_income": 60000}).met and "Family income" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "monthly_income": 60000}).met)
    assert "Family income" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "monthly_income": 60001}).unmet)
    assert "Family income" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "monthly_income": None}).to_verify)
    assert "Financial need" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "financial_need": "No"}).unmet)
    assert "Financial need" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "financial_need": "Not sure"}).to_verify)


def test_domicile_rules():
    assert "Domicile" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "domicile": "Sindh"}).unmet)
    assert "Domicile" in crit(run(PEEF, cgpa=3, **{**PEEF_BASE, "domicile": DOMICILE_UNKNOWN}).to_verify)


def test_institution_rules_for_hec():
    base = dict(level="Undergraduate", destination="Pakistan", financial_need="Yes")
    assert "Institution type" in crit(run(HEC, institution_type="Private", **base).unmet)
    assert "Institution type" in crit(run(HEC, institution_type="Public", **base).met)
    assert "Institution type" in crit(run(HEC, institution_type="Any", **base).to_verify)
    assert run(HEC, institution_type="Public", **base).status == VERIFY  # cycle unconfirmed, participation to confirm


# ---- tests, field ---------------------------------------------------------
def test_gre_and_field_rules_for_fulbright():
    base = dict(level="Master's", destination="United States")
    assert "GRE" in crit(run(FUL, field="Computer Science", **base).to_verify)
    with_gre = run(FUL, field="Computer Science", has_gre=True, **base)
    assert "GRE" in crit(with_gre.met) and with_gre.status == VERIFY  # years of education / scores to confirm
    assert "Field of study" in crit(run(FUL, field="Medicine", has_gre=True, **base).unmet)


def test_undecided_field_is_not_a_failure():
    r = run(DAAD, level="Master's", destination="Germany", field="Other / undecided")
    assert "Field of study" in crit(r.to_verify) and not r.unmet


def test_open_destination_needs_checking_not_failure():
    r = run(CHINA, level="Master's", destination=ANY_DESTINATION)
    assert not r.unmet and "Study destination" in crit(r.to_verify)


def test_level_mismatch():
    assert "Education level" in crit(run(SSESP, level="Undergraduate", destination="Pakistan", domicile="Sindh").unmet)


def test_blank_profile_never_crashes_and_never_fails_on_missing_data():
    for r in evaluate_all(list(RECORDS.values()), Profile(), TODAY):
        assert r.status in (POTENTIAL, VERIFY, UNLIKELY)
    r = run(PEEF)  # only level mismatch etc., but no failure from missing numbers
    assert "Academic result" not in crit(r.unmet) and "Family income" not in crit(r.unmet)


# ---- deadlines / availability --------------------------------------------
def test_open_cycle_with_passed_deadline_is_not_treated_as_open():
    r = assess(CHINA, Profile(level="Master's", destination="China"), date(2027, 1, 6))
    assert r.availability == "Deadline passed" and r.status == VERIFY


def test_unconfirmed_availability_and_no_invented_deadline():
    r = run(DAAD, level="Master's", destination="Germany", field="Engineering")
    assert r.availability == "Unconfirmed" and r.days_to_deadline is None


# ---- sorting & validation -------------------------------------------------
def test_sorting_best_fit_and_deadline():
    results = evaluate_all(list(RECORDS.values()), Profile(level="Master's", destination="China"), TODAY)
    best = sort_results(results)
    assert best[0].scholarship["id"] == CHINA["id"]
    assert [r.status for r in best] == sorted((r.status for r in best), key=lambda s: {POTENTIAL: 0, VERIFY: 1, UNLIKELY: 2}[s])
    assert sort_results(results, "Deadline (soonest first)")[0].scholarship["id"] == CHINA["id"]
    names = [r.scholarship["name"].lower() for r in sort_results(results, "Name (A to Z)")]
    assert names == sorted(names)


@pytest.mark.parametrize("kw", [dict(cgpa=4.5), dict(percentage=101), dict(monthly_income=-1), dict(financial_need="Maybe")])
def test_profile_validation_rejects_bad_values(kw):
    assert validate_profile(Profile(**kw))


def test_profile_validation_accepts_good_and_empty_optional_values():
    assert validate_profile(Profile(cgpa=3.2, percentage=70, monthly_income=40000)) == []
    assert validate_profile(Profile()) == []
